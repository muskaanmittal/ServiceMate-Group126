"""Trusted multi-turn orchestration. One active request per session at a time."""
import json
import re
from datetime import datetime, timezone
from time import perf_counter
from src.agent.session_manager import start_session, resume_session, load_state, save_state, end_session
from src.database.connection import DB_PATH, database_session
from src.tools.reservation_tools import confirm_action, decline_action, BusinessRuleError
from src.reliability.retry_handler import ReliableDispatcher

YES = {'yes', 'confirm', 'yes confirm', 'yes please', 'yes please confirm', 'i confirm'}
NO = {'no', 'decline', 'no thanks', 'no thank you', 'do not confirm', 'no cancel'}
RULES = {'what are the library reservation rules', 'what are the reservation rules'}

class ConversationManager:
    def __init__(self, agent=None, *, db_path=DB_PATH):
        if agent is None:
            from src.agent.react_agent import ReActAgent
            agent = ReActAgent()
        self.agent = agent
        self.db_path = db_path

    def start(self, member_id):
        return start_session(member_id, db_path=self.db_path)

    def resume(self, session_id, member_id):
        return resume_session(session_id, member_id, db_path=self.db_path)

    def end(self, session_id, member_id):
        return end_session(session_id, member_id, db_path=self.db_path)

    def _pending(self, session_id, member_id):
        with database_session(self.db_path) as c:
            rows = c.execute("SELECT * FROM pending_actions WHERE session_id=? AND member_id=? AND status='PENDING'", (session_id, member_id)).fetchall()
            if len(rows)>1:
                raise RuntimeError('Multiple pending actions; resolve before proceeding')
            if not rows:
                return None
            action = dict(rows[0]); payload = json.loads(action['payload_json'])
            if action['action_type']=='RESERVE':
                bid = payload['book_id']
            elif action['action_type']=='CANCEL':
                row = c.execute('SELECT book_id FROM reservations WHERE reservation_id=? AND member_id=?', (payload['reservation_id'],member_id)).fetchone()
                bid = row['book_id'] if row else None
            else:
                raise RuntimeError('Unsupported pending action')
            book = c.execute('SELECT title FROM books WHERE book_id=?', (bid,)).fetchone()
            label = f"{book['title']} ({bid})" if book else str(bid)
            action['description'] = ('reserve '+label if action['action_type']=='RESERVE' else 'cancel reservation '+payload['reservation_id']+' for '+label)
            return action

    def _history(self, session_id, member_id, message, response):
        with database_session(self.db_path, write=True) as c:
            if not c.execute('SELECT 1 FROM sessions WHERE session_id=? AND member_id=? AND ended_at IS NULL',(session_id,member_id)).fetchone():
                raise ValueError('Invalid or closed customer session')
            now = datetime.now(timezone.utc).isoformat()
            c.executemany('INSERT INTO conversation_history(session_id,role,content,created_at) VALUES(?,?,?,?)', [(session_id,'user',message,now),(session_id,'assistant',response,now)])

    def process_message(self, message, *, member_id, session_id, test_case_id=None):
        if not isinstance(message,str) or not message.strip():
            raise ValueError('Message cannot be empty')
        self.resume(session_id,member_id)
        state = load_state(session_id,member_id,db_path=self.db_path)
        normalized = ' '.join(re.sub(r'[^\w\s]', ' ', message.casefold()).split())
        # Exact affirmative phrases only, not substrings such as "yes but don't book".
        def finish(text,status,**extra):
            save_state(session_id,member_id,state,db_path=self.db_path)
            self._history(session_id,member_id,message,text)
            return {'message':text,'status':status,**extra}
        def ask(action):
            state['presented_action_id']=action['action_id']
            return finish(f"Please confirm: {action['description']}. Reply 'yes' or 'no'.",'awaiting_confirmation',pending_action={'action_id':action['action_id'],'action_type':action['action_type']})
        action = self._pending(session_id,member_id)
        if action:
            if normalized not in YES|NO or state.get('presented_action_id')!=action['action_id']:
                return ask(action)
            operation = (
                confirm_action if normalized in YES
                else decline_action
            )

            tool_name = (
                "confirm_action" if normalized in YES
                else "decline_action"
            )

            logger = getattr(self.agent, "logger", None)
            dispatcher = getattr(self.agent, "dispatcher", None)

            def trusted_operation():
                try:
                    result = operation(
                        session_id,
                        member_id,
                        action["action_id"],
                        db_path=self.db_path
                    )

                    return {
                        "success": True,
                        "data": result
                    }

                except BusinessRuleError as exc:
                    return {
                        "success": False,
                        "error_type": "BUSINESS_RULE",
                        "error": str(exc)
                    }

            if isinstance(dispatcher, ReliableDispatcher):
                outcome = dispatcher.execute_trusted(
                    tool_name,
                    trusted_operation,
                    session_id=session_id,
                    logger=logger,
                    test_case_id=test_case_id
                )

            else:
                started = perf_counter()

                try:
                    outcome = trusted_operation()

                except Exception:
                    outcome = {
                        "success": False,
                        "error_type": "BACKEND_ERROR",
                        "error": "Could not verify the operation outcome."
                    }

                if logger is not None:
                    logger.log_tool_call(
                        tool_name=tool_name,
                        success=outcome.get("success", False),
                        latency_ms=round(
                            (perf_counter() - started) * 1000, 3
                        ),
                        session_id=session_id,
                        error_type=outcome.get("error_type"),
                        test_case_id=test_case_id
                    )

            if not outcome.get("success"):
                error_type = outcome.get("error_type")

                if error_type == "BUSINESS_RULE":
                    return finish(
                        f"No change was made: {outcome['error']}. "
                        "You may decline the pending request.",
                        "business_refusal"
                    )

                if error_type in {
                    "CIRCUIT_OPEN",
                    "RETRY_EXHAUSTED"
                }:
                    return finish(
                        "The transaction service is temporarily "
                        "unavailable after repeated backend failures. "
                        "This confirmation or decline was not executed.",
                        "backend_unavailable"
                    )

                return finish(
                    "I could not verify the operation outcome. "
                    "Please check your reservations before trying again.",
                    "backend_error"
                )

            result = outcome["data"]
            state.pop('presented_action_id',None)
            if result['status']=='DECLINED':
                return finish('Request declined. No reservation change was made.','declined',result=result)
            if result.get('status')!='COMPLETED':
                return finish('I could not verify completion.','backend_error')
            state['last_completed_action_id']=action['action_id']
            verb='created' if result['operation']=='RESERVE' else 'cancelled'
            return finish(f"Reservation {result['reservation_id']} successfully {verb}.",'completed',result=result)
        if normalized in YES|NO:
            state.pop('presented_action_id',None)
            return finish('There is no pending request to confirm or decline. Check your reservations for completed changes.','no_pending_action')
        if normalized in RULES:
            return finish('You need an active membership, no more than three active reservations after booking, outstanding fines of Rs 200 or less, and an available copy. Duplicate active reservations are not allowed. Confirmation is required.','respond',trace=[{'stage':'respond','usage':[],'route':'static_rules'}])
        context={k:v for k,v in state.items() if k in {'book_id','reservation_id','last_request'}}
        result=self.agent.run(message,member_id=member_id,session_id=session_id,context=context,db_path=self.db_path,test_case_id=test_case_id)
        # Only retain an unambiguous book ID from verified tool results, not model arguments.
        found=set()
        for obs in result.get('observations',[]):
            tool_result=obs.get('result',{})
            if not tool_result.get('success'): continue
            data=tool_result.get('data')
            if isinstance(data,dict) and isinstance(data.get('book_id'),str): found.add(data['book_id'])
            if isinstance(data,dict) and isinstance(data.get('payload'),dict) and isinstance(data['payload'].get('book_id'),str): found.add(data['payload']['book_id'])
            rows=data if isinstance(data,list) else data.get('recommendations',[]) if isinstance(data,dict) else []
            for row in rows:
                if isinstance(row,dict) and isinstance(row.get('book_id'),str): found.add(row['book_id'])
        if len(found)==1: state['book_id']=next(iter(found))
        elif len(found)>1: state.pop('book_id',None)
        if result.get('status')=='clarify': state['last_request']=message
        else: state.pop('last_request',None)
        action=self._pending(session_id,member_id)
        if action:
            response=ask(action); response['trace']=result.get('trace',[]); response['observations']=result.get('observations',[]); return response
        if result.get('status')=='awaiting_confirmation':
            return finish('I could not verify a pending request. No confirmation can be accepted.','backend_error',trace=result.get('trace',[]))
        return finish(result['message'],result['status'],trace=result.get('trace',[]),observations=result.get('observations',[]))
