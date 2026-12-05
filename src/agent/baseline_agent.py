"""Single-decision, single-tool baseline. No iterative planning or LLM repair.
Confirmation is handled by the shared ConversationManager, not by this agent.
"""
from src.database.connection import DB_PATH
from src.tools.tool_registry import execute_tool
from src.utils.execution_logger import ExecutionLogger


class BaselineAgent:
    def __init__(self, prompt_manager=None, logger=None, dispatcher=None):
        self.logger = logger or ExecutionLogger()
        if prompt_manager is None:
            from src.agent.prompt_manager import PromptManager
            prompt_manager = PromptManager(max_retries=0)
        self.prompt_manager = prompt_manager
        self.prompt_manager.llm.logger = self.logger
        self.dispatcher = dispatcher or execute_tool

    def run(self, customer_message, *, member_id, session_id, context=None,
            db_path=DB_PATH, test_case_id=None):
        trace, observations = [], []
        def stage(name):
            self.logger.log_lifecycle(stage=name, session_id=session_id,
                                      test_case_id=test_case_id)
        def finish(message, status, pending=None):
            stage('respond')
            trace.append({'stage':'respond', 'message':message})
            return dict(message=message, status=status, trace=trace,
                        observations=observations, pending_action=pending,
                        steps=len(observations))
        stage('understand')
        stage('plan')
        result = self.prompt_manager.get_decision(
            customer_message, context=context or {}, observations=[],
            session_id=session_id, test_case_id=test_case_id, stage='understand')
        decision = result['decision']
        trace.append(dict(stage='understand', step=1, decision=decision,
                          usage=result.get('usage', [])))
        if not result['success']:
            return finish(decision['message'], 'llm_error')
        if decision['action'] != 'call_tool':
            return finish(decision['message'], decision['action'])
        name, args = decision['tool_name'], decision['arguments']
        stage('act')
        trace.append(dict(stage='act', step=1, tool=name, arguments=args))
        try:
            output = self.dispatcher(name, args, member_id=member_id,
                session_id=session_id, db_path=db_path, logger=self.logger,
                test_case_id=test_case_id)
        except Exception as exc:
            output = dict(success=False, tool=name, error_type=type(exc).__name__,
                          error='The backend operation failed.')
        stage('observe')
        observations.append(dict(tool=name, arguments=args, result=output))
        trace.append(dict(stage='observe', step=1, result=output))
        if not output.get('success'):
            return finish('I could not complete the requested operation.', 'backend_error')
        data = output.get('data')
        if name in {'request_reservation','request_cancellation'}:
            if isinstance(data,dict) and data.get('status')=='PENDING' and data.get('confirmation_required'):
                return finish('Please confirm the proposed action.', 'awaiting_confirmation', data)
            return finish('No pending action could be verified.', 'backend_error')
        return finish(self.render(name, data), 'respond')

    @staticmethod
    def render(name, data):
        """Deterministic rendering, grounded in the single tool result."""
        if name=='check_fines':
            amount=data['total_outstanding_paise']
            return 'You have no outstanding fines.' if amount==0 else f'Your outstanding fines total Rs {amount/100:.2f}.'
        if name in {'search_books','recommend_books'}:
            rows=data if isinstance(data,list) else data.get('recommendations',[])
            if not rows: return 'No matching books found.'
            return 'Matching books:\n'+'\n'.join(f"{r['title']} ({r['book_id']}): {r.get('available_copies','unknown')} available" for r in rows)
        if name=='check_availability':
            return f"Book {data.get('book_id')}: {data.get('available_copies','unknown')} copies available."
        if name=='get_book_details':
            return f"{data.get('title')} ({data.get('book_id')}) by {data.get('authors')}."
        if name=='check_membership':
            return f"Membership status: {data.get('membership_status')}; expiry: {data.get('expiry_date')}."
        if name=='check_reservation_eligibility':
            return 'Eligible for reservation; no reservation has been prepared.' if data.get('eligible') else 'Not eligible for reservation.'
        if name=='get_reservations':
            return 'No reservations found.' if not data else '\n'.join(f"{r.get('reservation_id')}: {r.get('book_id')} — {r.get('status')}" for r in data)
        if name=='get_inquiry_history':
            return 'No inquiry history available.' if not data else '\n'.join(f"{r.get('book_id')}: {r.get('outcome')}" for r in data)
        return 'The tool returned a result, but this baseline cannot render it.'
