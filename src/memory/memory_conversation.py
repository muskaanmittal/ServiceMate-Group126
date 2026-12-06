"""Drop-in ConversationManager subclass with explicit consent routes."""
import re
from src.agent.conversation_manager import ConversationManager, YES, NO
from src.agent.session_manager import load_state, save_state
from src.memory.memory_manager import MemoryManager
from src.database.connection import DB_PATH


class _ContextAgent:
    def __init__(self,agent,memory,strategy,retrieval,budget):
        self.agent=agent; self.memory=memory; self.strategy=strategy; self.retrieval=retrieval; self.budget=budget
    @property
    def logger(self): return getattr(self.agent,'logger',None)
    def run(self,message,**kw):
        kw['context']=self.memory.context(kw['member_id'],kw['session_id'],message,kw.get('context') or {},strategy=self.strategy,retrieval=self.retrieval,budget=self.budget)
        return self.agent.run(message,**kw)
    @property
    def dispatcher(self):
        return getattr(self.agent, "dispatcher", None)


class MemoryConversationManager(ConversationManager):
    def __init__(self,agent=None,*,db_path=DB_PATH,strategy='state_recent',retrieval='relevance',budget=1600):
        super().__init__(agent,db_path=db_path)
        self.memory=MemoryManager(db_path)
        self.agent=_ContextAgent(self.agent,self.memory,strategy,retrieval,budget)

    def process_message(self,message,*,member_id,session_id,test_case_id=None):
        if not isinstance(message,str) or not message.strip(): raise ValueError('Message cannot be empty')
        self.resume(session_id,member_id)
        state=load_state(session_id,member_id,db_path=self.db_path)
        def answer(text,status='respond'): return {'message':text,'status':status,'trace':[{'stage':'respond','route':'memory','usage':[]}]}
        def save(): save_state(session_id,member_id,state,db_path=self.db_path)
        normalized=' '.join(re.sub(r'[^\w\s]',' ',message.casefold()).split())
        # Transaction confirmations have priority over memory actions.
        if self._pending(session_id,member_id):
            return super().process_message(message,member_id=member_id,session_id=session_id,test_case_id=test_case_id)
        proposal=state.get('memory_proposal')
        if proposal:
            if normalized not in YES|NO: return answer('Please reply yes or no to the pending memory request.','memory_confirmation')
            state.pop('memory_proposal'); save()
            if normalized in NO: return answer('Memory request declined. Nothing was changed.')
            try:
                if proposal['kind']=='preference':
                    value=self.memory.save_preference(member_id,proposal['value'],confirmed=True)
                    return answer(f'I saved your preferred genre: {value}.')
                if proposal['kind']=='inquiry':
                    value=self.memory.save_inquiry(member_id,proposal['value'],confirmed=True)
                    return answer(f'I saved your inquiry about {value}.')
                self.memory.forget(member_id,confirmed=True)
                return answer('Saved preferences, inquiry history and conversational context removed. Reservations and fines were retained.')
            except ValueError as exc: return answer(str(exc),'business_refusal')
        if normalized in {'what do you remember about me','show my memory','what have you remembered about me'}:
            rows=self.memory.recall(member_id,limit=100000)
            if not rows: return answer('I have no saved preferences or inquiries about you.')
            lines=[]
            for row in rows:
                if row['kind']=='preference': lines.append(f"Preferred {row['key']}: {row['value']}")
                else: lines.append(f"Inquiry: {row['title']} ({row['book_id']}), previous outcome {row['past_outcome']}; current available copies: {row['current_available_copies']}")
            return answer('\n'.join(lines))
        if normalized in {'forget me','forget everything about me','forget my preferences and inquiries','forget my memory','delete my memory'}:
            state['memory_proposal']={'kind':'forget'}; save(); return answer('Delete all saved preferences, inquiries and conversation context? Reply yes or no.','memory_confirmation')
        match=re.fullmatch(r'(?:i prefer|remember (?:that )?i (?:prefer|like)|save my preference(?: as)?|change my preference to)\s+(.+?)[.!]?',message.strip(),re.I)
        if match:
            state['memory_proposal']={'kind':'preference','value':match[1].strip()}; save()
            return answer(f"May I save '{match[1].strip()}' as your preferred genre? Reply yes or no.",'memory_confirmation')
        match=re.fullmatch(r'(?:remember|save) (?:my |this )?inquiry(?: (?:about|for) (B\d+))?[.!]?',message.strip(),re.I)
        if match:
            book=(match[1] or state.get('book_id') or '').upper()
            if not book: return answer('Which book ID should I remember? Say: save my inquiry about B000004.','clarify')
            state['memory_proposal']={'kind':'inquiry','value':book}; save()
            return answer(f'May I save your inquiry about {book}? Reply yes or no.','memory_confirmation')
        return super().process_message(message,member_id=member_id,session_id=session_id,test_case_id=test_case_id)
