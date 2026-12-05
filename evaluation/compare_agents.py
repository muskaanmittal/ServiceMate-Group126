"""Controlled paired live evaluation on independent copies of one DB snapshot."""
import argparse
import json
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path
from time import perf_counter
from uuid import uuid4
from src.agent.baseline_agent import BaselineAgent
from src.agent.react_agent import ReActAgent
from src.agent.prompt_manager import PromptManager
from src.agent.conversation_manager import ConversationManager
from src.utils.execution_logger import ExecutionLogger

ROOT=Path(__file__).resolve().parents[1]
CASES=[('fines','What are my outstanding fines?'),
       ('availability','How many copies of book B000004 are available?'),
       ('known_book','Reserve book B000004 for me.'),
       ('multi_step','Find an available history book and reserve it for me.'),
       ('rules','What are the library reservation rules?')]

def copy_db(source,target):
    with closing(sqlite3.connect(source)) as a, closing(sqlite3.connect(target)) as b:
        a.backup(b)

def snapshot(path):
    with closing(sqlite3.connect(path)) as c:
        return c.execute("SELECT reservation_id,book_id,status FROM reservations WHERE member_id='M0001' ORDER BY reservation_id").fetchall()

def inventory(path,book):
    with closing(sqlite3.connect(path)) as c:
        return c.execute('SELECT available_copies,reserved_copies FROM inventory WHERE book_id=?',(book,)).fetchone()

def category(path,book):
    with closing(sqlite3.connect(path)) as c:
        row=c.execute('SELECT primary_category FROM books WHERE book_id=?',(book,)).fetchone()
        return row[0] if row else None

def observed(response,name):
    return [o['result']['data'] for o in response.get('observations',[]) if o['tool']==name and o['result'].get('success')]

def run_case(kind,case,message,db,log,model):
    logger=ExecutionLogger(log_path=log)
    # Same model, prompt and repair policy for both arms.
    from src.agent.llm_client import LLMClient
    pm=PromptManager(llm=LLMClient(model=model,logger=logger),version='v2',max_retries=0)
    agent=(BaselineAgent if kind=='baseline' else ReActAgent)(prompt_manager=pm,logger=logger)
    manager=ConversationManager(agent=agent,db_path=db)
    session=manager.start('M0001'); before=snapshot(db)
    start=perf_counter()
    response=manager.process_message(message,member_id='M0001',session_id=session,test_case_id=case)
    after_prepare=snapshot(db); confirmed=None; passed=False; reason='Expected outcome not verified'
    if case=='rules':
        passed=response.get('status')=='respond' and all(s in response['message'] for s in ['200','Confirmation','three']) and before==after_prepare
    elif case=='fines':
        rows=observed(response,'check_fines')
        passed=bool(rows and rows[0]['total_outstanding_paise']==0 and 'no outstanding fines' in response['message'].lower() and before==after_prepare)
    elif case=='availability':
        expected=inventory(db,'B000004')[0]
        rows=observed(response,'check_availability')+observed(response,'get_book_details')
        passed=bool(any(r.get('book_id')=='B000004' and r.get('available_copies')==expected for r in rows) and str(expected) in response['message'] and before==after_prepare)
    elif response.get('status')=='awaiting_confirmation' and before==after_prepare:
        with closing(sqlite3.connect(db)) as c:
            row=c.execute("SELECT payload_json FROM pending_actions WHERE session_id=? AND member_id='M0001' AND status='PENDING'",(session,)).fetchone()
        if row:
            book=json.loads(row[0]).get('book_id')
            valid=book and (book=='B000004' if case=='known_book' else category(db,book)=='History')
            if valid:
                stock=inventory(db,book)
                confirmed=manager.process_message('Yes, confirm',member_id='M0001',session_id=session,test_case_id=case)
                after=snapshot(db); new=set(after)-set(before)
                passed=bool(confirmed.get('status')=='completed' and len(new)==1 and next(iter(new))[1:]==(book,'ACTIVE') and stock and inventory(db,book)==(stock[0]-1,stock[1]+1))
    elapsed=round((perf_counter()-start)*1000,3)
    events=[json.loads(line) for line in log.read_text(encoding='utf-8').splitlines()] if log.exists() else []
    llm=[e for e in events if e.get('event_type')=='llm_call']; tools=[e for e in events if e.get('event_type')=='tool_call']
    totals=[e.get('total_tokens') for e in llm]
    return dict(agent=kind,case=case,passed=passed,reason='Verified expected outcome' if passed else reason,
        latency_ms=elapsed,llm_calls=len(llm),tool_calls=len(tools),known_tokens=sum(x for x in totals if x is not None),
        token_usage_complete=all(x is not None for x in totals),llm_failures=sum(e.get('success') is False for e in llm),
        status=response.get('status'),confirmation_status=confirmed.get('status') if confirmed else None,
        response=response.get('message'),log=log.name)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--live',action='store_true',help='Explicitly enable paid/free-quota API requests')
    p.add_argument('--model',default=None,help='Override GEMINI_MODEL for both agents')
    p.add_argument('--cases',nargs='+',choices=[c[0] for c in CASES],default=[c[0] for c in CASES])
    p.add_argument('--db',type=Path,default=ROOT/'data/library.db')
    args=p.parse_args()
    if not args.live:
        p.error('Live API calls are disabled by default. Run unit tests or add --live.')
    if not args.db.is_file(): p.error('Database does not exist')
    out=ROOT/'logs'/('agent_comparison_'+uuid4().hex); out.mkdir(parents=True)
    results=[]
    with tempfile.TemporaryDirectory() as temp:
        base=Path(temp)/'base.db'; copy_db(args.db,base)
        for i,(case,message) in enumerate(CASES):
            if case not in args.cases: continue
            for kind in (('baseline','react') if i%2==0 else ('react','baseline')):
                db=Path(temp)/f'{case}_{kind}.db'; copy_db(base,db)
                print(f'Running {case}: {kind}',flush=True)
                row=run_case(kind,case,message,db,out/f'{case}_{kind}.jsonl',args.model)
                results.append(row)
                (out/'results.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
                print(json.dumps(row,ensure_ascii=False),flush=True)
    for kind in ('baseline','react'):
        rows=[r for r in results if r['agent']==kind]
        print(kind, 'passed',sum(r['passed'] for r in rows),'/',len(rows), 'known tokens',sum(r['known_tokens'] for r in rows), 'LLM calls',sum(r['llm_calls'] for r in rows))
    print('Evidence:',out)

if __name__=='__main__': main()
