"""Local synthetic-library demonstration. Run: streamlit run streamlit_app.py."""
from contextlib import closing
from pathlib import Path
import sqlite3
import streamlit as st
from src.database.connection import DB_PATH, database_session
from src.agent.react_agent import ReActAgent
from src.agent.optimized_agent import OptimizedAgent
from src.agent.baseline_agent import BaselineAgent
from src.memory.memory_conversation import MemoryConversationManager
from src.reliability.retry_handler import ReliableDispatcher
from src.reliability.failure_simulator import FailureSimulator

DEMO_DB = Path(DB_PATH).with_name('ui_demo.db')
st.set_page_config(page_title='ServiceMate | Library', page_icon='📚', layout='centered')
st.title('📚 ServiceMate')
st.caption('Group 126 · V19 · Library service assistant')
st.info('Local demonstration with synthetic member identities. Not an authenticated production service. Changes affect ui_demo.db only.')
if not Path(DB_PATH).is_file():
    st.error('Initialize data/library.db before launching.'); st.stop()
if not DEMO_DB.exists():
    with closing(sqlite3.connect(Path(DB_PATH).resolve().as_uri()+'?mode=ro',uri=True)) as source:
        with closing(sqlite3.connect(DEMO_DB)) as target:
            source.backup(target)
with database_session(DEMO_DB) as conn:
    members = [r[0] for r in conn.execute('SELECT member_id FROM members ORDER BY member_id')]
if not members:
    st.error('No members in demo database.'); st.stop()
with st.sidebar:
    st.header('Session settings')
    member = st.selectbox('Synthetic member',members)
    engine = st.selectbox('Agent',['ReAct','Optimized ReAct','Baseline'])
    unreliable = st.checkbox(
    'Simulate 20% backend failures',
    value=True
)
    strategy = st.selectbox('Short-term memory',['state_recent','window'])
    retrieval = st.selectbox('Memory ranking',['relevance','recency'])
    budget = st.select_slider('Context budget (bytes, not tokens)', options=[256,800,1600,3200], value=1600)
    st.caption(
    'Failure simulation protects ReAct tool calls and '
    'trusted confirmation transactions. Failed tools are '
    'blocked after three consecutive failures. '
    'Baseline uses its normal dispatcher.'
)
    if st.button('Reset simulated circuit breakers'):
        st.session_state.pop('dispatcher',None)
        st.session_state.pop('agent',None)
    st.divider()
    st.markdown('**Try a request**')
    st.code('What are my outstanding fines?\nHow many copies of book B000004 are available?\nFind an available history book and reserve it for me.\nI prefer History\nWhat do you remember about me?\nForget my memory',language=None)
if st.session_state.get('member') != member:
    for k in ['session','latest','agent','dispatcher']:
        st.session_state.pop(k,None)
    st.session_state.member = member
config = (member,engine,unreliable)
if st.session_state.get('config') != config or 'agent' not in st.session_state:
    try:
        dispatcher = ReliableDispatcher(simulator=FailureSimulator(probability=0.2 if unreliable else 0.0))
        agent = BaselineAgent() if engine=='Baseline' else (OptimizedAgent if engine=='Optimized ReAct' else ReActAgent)(dispatcher=dispatcher)
        st.session_state.agent = agent
        st.session_state.dispatcher = dispatcher
        st.session_state.config = config
    except Exception:
        st.error('Agent setup failed. Check your local .env, dependencies and model configuration.'); st.stop()
manager = MemoryConversationManager(st.session_state.agent,db_path=DEMO_DB,strategy=strategy,retrieval=retrieval,budget=budget)
with database_session(DEMO_DB) as conn:
    sessions = [r[0] for r in conn.execute('SELECT session_id FROM sessions WHERE member_id=? AND ended_at IS NULL ORDER BY started_at DESC',(member,))]
with st.sidebar:
    choice = st.selectbox('Resume open session', ['New session']+sessions, key='resume_'+member)
    if st.button('Start / resume selected session'):
        st.session_state.pop('latest',None)
        st.session_state.session = manager.start(member) if choice=='New session' else choice
        st.rerun()
    if st.session_state.get('session') and st.button('End current session'):
        manager.end(st.session_state.session,member)
        st.session_state.pop('session',None); st.session_state.pop('latest',None)
        st.rerun()
if not st.session_state.get('session'):
    st.write('Start or resume a session from the sidebar.'); st.stop()
session = st.session_state.session
manager.resume(session,member)
st.caption('Active member: '+member+' · Session: '+session)
def process(message):
    st.session_state.pop('latest',None)
    try:
        with st.spinner('Processing request…'):
            result=manager.process_message(message,member_id=member,session_id=session)
        # Store only the latest user-facing response, never full tool payloads.
        st.session_state.latest=(session,result.get('message','No response received.'),result.get('status','unknown'))
    except Exception:
        st.session_state.latest=(session,'Unable to verify the request. Check your reservations before retrying a write.','error')
    st.rerun()
for item in manager.memory.history(member,session):
    with st.chat_message(item['role']): st.text(item['content'])
latest=st.session_state.get('latest')
if latest and latest[0]==session:
    # Memory-only responses may not be present in the stored transcript.
    history=manager.memory.history(member,session)
    if not history or history[-1]['content']!=latest[1]:
        with st.chat_message('assistant'): st.text(latest[1])
    st.caption('Latest status: '+latest[2])
from src.agent.session_manager import load_state
state=load_state(session,member,db_path=DEMO_DB)
pending=manager._pending(session,member)
if pending and state.get('presented_action_id')==pending['action_id']:
    st.warning('Confirm: '+pending['description'])
    a,b=st.columns(2)
    if a.button('Confirm transaction'): process('yes')
    if b.button('Decline transaction'): process('no')
elif state.get('memory_proposal') and not pending:
    proposal=state['memory_proposal']
    st.warning('Memory request: '+proposal['kind']+' '+str(proposal.get('value','')))
    a,b=st.columns(2)
    if a.button('Approve memory request'): process('yes')
    if b.button('Decline memory request'): process('no')
message=st.chat_input('Ask about books, reservations, fines or memory')
if message: process(message)
