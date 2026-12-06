"""Capture independent live cases for human grading; do not invent semantic passes."""
import json
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path
from time import perf_counter

DOMAIN=('reservations','inventory','fines','members','member_preferences','inquiry_history','memory_consent')

def snapshot(db):
    # Full table fingerprints for detecting unexpected writes, without storing private rows.
    import hashlib
    with closing(sqlite3.connect(db)) as c:
        result={}
        for name in DOMAIN:
            h=hashlib.sha256(); n=0
            for row in c.execute(f'SELECT * FROM {name} ORDER BY rowid'):
                h.update(json.dumps(row,default=str).encode()); n+=1
            result[name]={'count':n,'sha256':h.hexdigest()}
        return result

def run_batch(cases,rows,source,out,ids,max_live):
    from src.agent.react_agent import ReActAgent
    from src.memory.memory_conversation import MemoryConversationManager
    from src.utils.execution_logger import ExecutionLogger
    if max_live<1: raise ValueError('max-live must be positive')
    index={r['id']:r for r in rows}; selected=0
    for case in cases:
        cid=case['id']
        if ids and cid not in ids: continue
        if selected>=max_live: break
        # Do not run special fixtures or stateful chains without their specific harness.
        if cid in {f'TC{i:02d}' for i in range(35,56)} or case.get('fixture') or case.get('chain') or case.get('reset_before') is False: continue
        if not all(isinstance(t,str) for t in case.get('turns',[])) or not case.get('turns'): continue
        selected+=1; row=index[cid]; print('Live case',cid,flush=True)
        path=out/(cid+'_review.json'); result={'case':case,'turns':[]}; start=perf_counter()
        try:
            with tempfile.TemporaryDirectory() as td:
                db=Path(td)/'case.db'
                with closing(sqlite3.connect(source.as_uri()+'?mode=ro',uri=True)) as a, closing(sqlite3.connect(db)) as b: a.backup(b)
                logger=ExecutionLogger(log_path=out/(cid+'.jsonl'))
                manager=MemoryConversationManager(ReActAgent(logger=logger),db_path=db)
                member=case['member_id']; session=manager.start(member)
                result['before']=snapshot(db)
                for message in case['turns']:
                    response=manager.process_message(message,member_id=member,session_id=session,test_case_id=cid)
                    result['turns'].append({'customer':message,'response':response,'domain_after':snapshot(db)})
                manager.end(session,member)
            row.update(status='REVIEW_REQUIRED',reason='Compare actual response, tool trace and state with frozen case expectations')
        except Exception as exc:
            result['exception_type']=type(exc).__name__; row.update(status='EXECUTION_ERROR',reason=type(exc).__name__)
        result['latency_ms']=round((perf_counter()-start)*1000,3)
        path.write_text(json.dumps(result,indent=2,ensure_ascii=False,default=str),encoding='utf-8')
        row['evidence']=str(path)
