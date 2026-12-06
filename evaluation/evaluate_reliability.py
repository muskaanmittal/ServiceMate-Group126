"""Deterministic component experiments and real SQLite restart recovery (no LLM)."""
import argparse, json, sqlite3, subprocess, sys, tempfile
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock
from uuid import uuid4
from src.reliability import ReliableDispatcher, FailureSimulator

ROOT=Path(__file__).resolve().parents[1]

def main():
    p=argparse.ArgumentParser(); p.add_argument('--db',type=Path,default=ROOT/'data/library.db'); args=p.parse_args()
    if not args.db.is_file(): p.error('Source database missing')
    out=ROOT/'logs'/('reliability_'+uuid4().hex); out.mkdir(parents=True)
    results=[]
    def record(case,expected,actual):
        row=dict(case=case,expected=expected,actual=actual,passed=expected==actual); results.append(row); print(json.dumps(row))
    def backend(tool,args,**kw): return {'success':True,'data':[]}
    def call(d,tool='search_books'): return d(tool,{},member_id='M1',session_id='S1',db_path='unused')
    for case,seq,expected in [('TC48',[True,False],[True,2]),('TC49',[True,True,False],[True,3]),('TC50',[True]*3,[False,3])]:
        d=ReliableDispatcher(backend,simulator=FailureSimulator(0,sequences={'search_books':seq}),sleeper=lambda _:None)
        r=call(d); record(case,expected,[r['success'],r['backend_attempts']])
    record('TC51',0,call(d)['backend_attempts']); record('TC54',True,call(d,'check_fines')['success'])
    # Improvement: paired independent trials, same seeded failure stream per trial.
    rates={}
    for attempts in (1,3):
        recovered=0; f=FailureSimulator(seed=126)
        for _ in range(1000):
            seq=[f.fails('search_books') for _ in range(3)]
            d=ReliableDispatcher(backend,simulator=FailureSimulator(0,sequences={'search_books':seq}),max_attempts=attempts,sleeper=lambda _:None)
            recovered+=call(d)['success']
        rates[str(attempts)]=recovered/1000
    f=FailureSimulator(seed=126); failures=sum(f.fails('search_books') for _ in range(10000))
    print(json.dumps(dict(case='TC55',trials=10000,failures=failures,rate=failures/10000,one_vs_three_attempt_success=rates)))
    record('TC55 rate within 18-22%',True,0.18<=failures/10000<=0.22)
    # True process boundary: prepare in child, confirm in another child.
    with tempfile.TemporaryDirectory() as td:
        db=Path(td)/'demo.db'
        with closing(sqlite3.connect(args.db)) as a, closing(sqlite3.connect(db)) as b: a.backup(b)
        def stock():
            with closing(sqlite3.connect(db)) as c:
                return list(c.execute("SELECT available_copies,reserved_copies FROM inventory WHERE book_id='B000004'").fetchone()),c.execute("SELECT count(*) FROM reservations WHERE member_id='M0001' AND status='ACTIVE'").fetchone()[0]
        before=stock()
        # Inject failure before any dispatcher invocation; verify no reservation or stock mutation.
        from src.agent.session_manager import start_session
        from src.tools.tool_registry import execute_tool
        sid=start_session('M0001',db_path=db)
        blocked=ReliableDispatcher(execute_tool,simulator=FailureSimulator(1),sleeper=lambda _:None)
        r=blocked('request_reservation',{'book_id':'B000004'},member_id='M0001',session_id=sid,db_path=db)
        record('TC52',[False,True],[r['success'],before==stock()])
        common="""import sys,json
from unittest.mock import Mock
from src.agent.conversation_manager import ConversationManager
from src.tools.reservation_tools import request_reservation
from pathlib import Path
p=Path(sys.argv[1]); a=Mock(); m=ConversationManager(a,db_path=p)
"""
        prepare=common+"""
s=m.start('M0001')
def run(message,**kw):
    d=request_reservation(s,'M0001','B000004',db_path=p)
    return {'status':'awaiting_confirmation','message':'confirm','observations':[{'result':{'success':True,'data':d}}]}
a.run.side_effect=run
r=m.process_message('reserve B000004',member_id='M0001',session_id=s)
print(json.dumps({'session':s,'status':r['status']}))
"""
        confirm=common+"""
s=sys.argv[2]
r=m.process_message('yes',member_id='M0001',session_id=s)
r2=m.process_message('yes',member_id='M0001',session_id=s)
print(json.dumps({'status':r['status'],'repeat':r2['status']}))
"""
        first=json.loads(subprocess.check_output([sys.executable,'-c',prepare,str(db)],text=True,cwd=ROOT))
        unchanged=before==stock()
        second=json.loads(subprocess.check_output([sys.executable,'-c',confirm,str(db),first['session']],text=True,cwd=ROOT))
        after=stock(); record('TC53',['awaiting_confirmation',True,'completed','no_pending_action',True],[first['status'],unchanged,second['status'],second['repeat'],after==([before[0][0]-1,before[0][1]+1],before[1]+1)])
    (out/'results.json').write_text(json.dumps({'checks':results,'random_failure_count':failures,'retry_success_rates':rates},indent=2),encoding='utf-8')
    print('Evidence:',out); print('Passed',sum(r['passed'] for r in results),'/',len(results))
    if not all(r['passed'] for r in results): raise SystemExit(1)

if __name__=='__main__': main()
