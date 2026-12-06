"""Consolidated evidence runner. Offline by default; never modifies baseline DB."""
import argparse
import csv
import hashlib
import json
import sqlite3
import subprocess
import sys
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]

def now():
    return datetime.now(timezone.utc).isoformat()

def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))

def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024*1024), b''):
            h.update(chunk)
    return h.hexdigest()

def catalog(path):
    data = load(path)
    if isinstance(data, dict):
        data = data.get('test_cases', data.get('cases'))
    if not isinstance(data, list) or len({r['id'] for r in data}) != len(data):
        raise ValueError('Invalid or duplicate case identifiers')
    return data

def execute(out, name, command):
    print('Running', name, flush=True)
    log = out / (name + '.txt')
    start = now()
    with log.open('w', encoding='utf-8') as stream:
        proc = subprocess.run([sys.executable, *command], cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT)
    print(name, 'PASS' if proc.returncode == 0 else 'FAIL', '|', log, flush=True)
    return dict(name=name,started=start,ended=now(),exit_code=proc.returncode,log=str(log.relative_to(ROOT)))

def read_evidence():
    rows = []
    for p in sorted((ROOT/'logs').glob('**/results.json')):
        try:
            data = load(p)
        except (ValueError, OSError):
            continue
        rows.append(dict(path=str(p.relative_to(ROOT)),sha256=digest(p),data=data))
    return rows

def write_json(path, data):
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2,default=str),encoding='utf-8')

def reliability_results(evidence, fresh):
    # Only map actual component checks; do not infer conversational success.
    mapped = {}
    for e in evidence:
        if not e['path'].startswith(fresh):
            continue
        data = e['data']
        if not isinstance(data,dict):
            continue
        for check in data.get('checks',[]):
            case = str(check.get('case','')).split()[0]
            if case in {'TC48','TC49','TC50','TC51','TC52','TC53','TC54','TC55'} and isinstance(check.get('passed'),bool):
                mapped[case]=(check,e['path'])
    return mapped

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db',type=Path,default=ROOT/'data/library.db')
    p.add_argument('--cases',type=Path,default=ROOT/'evaluation/test_cases.json')
    p.add_argument('--skip-reliability',action='store_true')
    p.add_argument('--live',action='store_true',help='Run independent ordinary cases; may consume substantial API quota')
    p.add_argument('--ids',nargs='+',help='Only these case IDs in optional live run')
    p.add_argument('--max-live',type=int,default=5,help='Maximum independent live scenarios per run')
    args=p.parse_args()
    db=args.db.resolve(); cases_path=args.cases.resolve()
    if not db.is_file() or not cases_path.is_file(): p.error('Missing baseline DB or test case catalogue')
    cases=catalog(cases_path)
    out=ROOT/'logs'/('final_evaluation_'+uuid4().hex); out.mkdir(parents=True)
    baseline=digest(db)
    with closing(sqlite3.connect(db.as_uri()+'?mode=ro',uri=True)) as c:
        integrity=c.execute('PRAGMA integrity_check').fetchone()[0]
        fk=c.execute('PRAGMA foreign_key_check').fetchall()
    steps=[execute(out,'unit_tests',['-m','pytest','tests','-q','--junitxml',str(out/'unit_tests.xml')])]
    previous={str(p.relative_to(ROOT)) for p in (ROOT/'logs').glob('reliability_*/results.json')}
    if not args.skip_reliability:
        steps.append(execute(out,'reliability',['-m','evaluation.evaluate_reliability','--db',str(db)]))
    evidence=read_evidence()
    fresh=[e['path'] for e in evidence if e['path'].startswith('logs/reliability_') and e['path'] not in previous]
    # Paths use native separators on Windows: normalize for matching.
    fresh=[e['path'] for e in evidence if e['path'].replace('\\','/').startswith('logs/reliability_') and e['path'] not in previous]
    mapped={}
    for path in fresh: mapped.update(reliability_results(evidence,path))
    rows=[]
    for case in cases:
        cid=case['id']
        row=dict(id=cid,category=case.get('category'),status='NOT_RUN',scope='full_conversation',evidence='',reason='Requires case-specific semantic and end-state checks')
        if cid in mapped:
            check,path=mapped[cid]
            row.update(status='COMPONENT_PASS' if check['passed'] else 'COMPONENT_FAIL',scope='reliability_component',evidence=path,reason=str(check['case']))
        if cid in {f'TC{i:02d}' for i in range(35,45)}:
            row['reason']='Dated returning-customer chain; preserve same evaluation database and actual dates'
        rows.append(row)
    if args.live:
        from evaluation.run_case_batch import run_batch
        run_batch(cases,rows,db,out,args.ids,args.max_live)
    with (out/'case_status.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=['id','category','status','scope','evidence','reason']); w.writeheader(); w.writerows(rows)
    write_json(out/'existing_evidence.json',evidence)
    summary=dict(timestamp_utc=now(),case_catalog_sha256=digest(cases_path),case_count=len(cases),baseline_sha256=baseline,baseline_unchanged=digest(db)==baseline,integrity_check=integrity,foreign_key_violations=len(fk),steps=steps,case_status_counts={s:sum(r['status']==s for r in rows) for s in sorted({r['status'] for r in rows})},note='Component checks and unreviewed live observations are not full conversational passes.')
    write_json(out/'summary.json',summary)
    print(json.dumps(summary,indent=2)); print('Evidence:',out)
    if integrity!='ok' or fk or not summary['baseline_unchanged'] or any(s['exit_code'] for s in steps): raise SystemExit(1)

if __name__=='__main__': main()
