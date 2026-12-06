"""Model and routing comparison on the same cases and independent DB copies."""
import argparse
import json
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path
from time import perf_counter
from uuid import uuid4
from src.agent.optimized_agent import OptimizedAgent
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
    agent=(OptimizedAgent if kind=='optimized' else ReActAgent)(prompt_manager=pm,logger=logger)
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
    return dict(agent=kind,model=model,case=case,passed=passed,reason='Verified expected outcome' if passed else reason,
        latency_ms=elapsed,llm_calls=len(llm),tool_calls=len(tools),known_tokens=sum(x for x in totals if x is not None),
        token_usage_complete=all(x is not None for x in totals),llm_failures=sum(e.get('success') is False for e in llm),
        input_tokens=sum(e.get('input_tokens') or 0 for e in llm),
        billed_output_proxy=sum((e['total_tokens']-e['input_tokens']) for e in llm if isinstance(e.get('total_tokens'),int) and isinstance(e.get('input_tokens'),int)),
        cost_usage_complete=all(isinstance(e.get('input_tokens'),int) and isinstance(e.get('total_tokens'),int) and e['total_tokens']>=e['input_tokens'] for e in llm),
        status=response.get('status'),confirmation_status=confirmed.get('status') if confirmed else None,
        response=response.get('message'),log=log.name)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--live',action='store_true')
    p.add_argument('--model-a',default='gemini-3.5-flash-lite')
    p.add_argument('--model-b',default='gemini-4-hydrogen')
    p.add_argument('--cases',nargs='+',choices=[c[0] for c in CASES],default=['fines','availability','multi_step'])
    p.add_argument('--db',type=Path,default=ROOT/'data/library.db')
    p.add_argument('--repeats',type=int,default=1)
    args=p.parse_args()
    if not args.live: p.error('Add --live to allow Gemini requests.')
    if not args.db.is_file(): p.error('Database does not exist.')
    if args.model_a==args.model_b: p.error('Select two distinct models.')
    if args.repeats<1: p.error('Repeats must be positive.')
    arms=[('model_a','react',args.model_a),('model_b','react',args.model_b),('optimized','optimized',args.model_a)]
    out=ROOT/'logs'/('model_comparison_'+uuid4().hex); out.mkdir(parents=True)
    results=[]
    with tempfile.TemporaryDirectory() as temp:
        base=Path(temp)/'base.db'; copy_db(args.db,base)
        for repeat in range(args.repeats):
            for i,(case,message) in enumerate(CASES):
                if case not in args.cases: continue
                offset=(i+repeat)%len(arms)
                for arm,kind,model in arms[offset:]+arms[:offset]:
                    key=f'{repeat}_{case}_{arm}'
                    db=Path(temp)/f'{key}.db'; copy_db(base,db)
                    print(f'Running {case}: {arm} ({model})',flush=True)
                    try:
                        row=run_case(kind,case,message,db,out/f'{key}.jsonl',model)
                    except Exception as exc:
                        # Preserve the failed trial rather than silently dropping it.
                        row=dict(agent=kind,model=model,case=case,passed=False,
                            reason=type(exc).__name__,latency_ms=None,known_tokens=0,
                            token_usage_complete=False,cost_usage_complete=False,
                            input_tokens=0,billed_output_proxy=0,llm_calls=None,tool_calls=None,
                            log=f'{key}.jsonl')
                    row.update(arm=arm,repeat=repeat)
                    results.append(row)
                    (out/'results.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
                    print(json.dumps(row,ensure_ascii=False),flush=True)
    from evaluation.cost_analysis import summarize
    print(json.dumps(summarize(results),indent=2))
    print('Evidence:',out)

if __name__=='__main__': main()
