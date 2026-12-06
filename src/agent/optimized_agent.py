"""Narrow read-only routing optimisation; all other requests use ReAct."""
import re
from src.agent.react_agent import ReActAgent
from src.database.connection import DB_PATH


def select_fast_route(message):
    text = message.strip().casefold().rstrip('?').strip()
    if text == 'what are my outstanding fines':
        return 'check_fines', {}
    match = re.fullmatch(r'how many copies of book (b\d{6}) are available', text)
    if match:
        return 'check_availability', {'book_id': match.group(1).upper()}
    return None


class OptimizedAgent(ReActAgent):
    def run(self, customer_message, *, member_id, session_id, context=None,
            db_path=DB_PATH, test_case_id=None):
        # Do not bypass contextual interpretation or a pending clarification.
        route = select_fast_route(customer_message) if not (context or {}).get('last_request') else None
        if route is None:
            return super().run(customer_message, member_id=member_id,
                session_id=session_id, context=context, db_path=db_path,
                test_case_id=test_case_id)
        name, args = route
        trace = []
        def stage(s, **fields):
            self.logger.log_lifecycle(stage=s, session_id=session_id, test_case_id=test_case_id)
            trace.append(dict(stage=s, **fields))
        stage('understand', route='exact_read_only')
        stage('plan', tool=name)
        stage('act', tool=name, arguments=args)
        try:
            result = self.dispatcher(name, args, member_id=member_id,
                session_id=session_id, db_path=db_path, logger=self.logger,
                test_case_id=test_case_id)
        except Exception as exc:
            result = dict(success=False, tool=name, error_type=type(exc).__name__)
        stage('observe', result=result)
        status = 'backend_error'
        message = 'I could not verify the requested information.'
        if result.get('success'):
            data = result.get('data', {})
            if name == 'check_fines' and isinstance(data.get('total_outstanding_paise'), int):
                amount = data['total_outstanding_paise']
                message = 'You have no outstanding fines.' if amount == 0 else f'Your outstanding fines total Rs {amount/100:.2f}.'
                status = 'respond'
            elif name == 'check_availability' and isinstance(data.get('available_copies'), int) and data.get('book_id') == args['book_id']:
                message = f"Book {data['book_id']}: {data['available_copies']} copies available."
                if isinstance(data.get('total_copies'), int):
                    message += f" Total copies: {data['total_copies']}."
                status = 'respond'
        stage('respond', message=message)
        return dict(status=status, message=message, trace=trace,
            observations=[dict(tool=name, arguments=args, result=result)],
            pending_action=None, steps=1)
