"""Read-only validation of ServiceMate's exported baseline."""
import argparse
import hashlib
import json
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
KEYS = {'books':'book_id','inventory':'book_id','members':'member_id',
        'reservations':'reservation_id','inquiry_history':'inquiry_id',
        'fines':'fine_id','member_preferences':'preference_id'}

def require(condition, message):
    if not condition:
        raise ValueError(message)

def validate_tables(t):
    for name,key in KEYS.items():
        s=t[name][key]
        require(s.notna().all() and s.is_unique and s.astype(str).str.strip().ne('').all(), f'{name}: invalid primary key')
    for name,df in t.items():
        for key,parent in [('book_id','books'),('member_id','members')]:
            if key in df and name != parent:
                require(df[key].notna().all() and df[key].isin(t[parent][key]).all(),f'{name}: invalid {key} foreign key')
    inv=t['inventory'].set_index('book_id')
    require(set(inv.index)==set(t['books'].book_id),'Inventory must cover entire catalogue')
    cols=['total_copies','available_copies','borrowed_copies','reserved_copies']
    stock=inv[cols].apply(pd.to_numeric,errors='coerce')
    require(stock.notna().all().all() and stock.ge(0).all().all() and stock.mod(1).eq(0).all().all(),'Invalid inventory counts')
    require(stock.total_copies.eq(stock.available_copies+stock.borrowed_copies+stock.reserved_copies).all(),'Inventory balance mismatch')
    r=t['reservations']; require(r.status.isin(['ACTIVE','CANCELLED']).all(),'Invalid reservation status')
    a=r[r.status.eq('ACTIVE')]
    require(not a.duplicated(['member_id','book_id']).any(),'Duplicate active reservation')
    require(a.groupby('member_id').size().le(3).all(),'Reservation limit exceeded')
    require(stock.reserved_copies.eq(a.groupby('book_id').size().reindex(inv.index,fill_value=0)).all(),'Reserved copies mismatch')
    f=t['fines']; amounts=pd.to_numeric(f.amount_paise,errors='coerce')
    require(amounts.notna().all() and amounts.ge(0).all() and amounts.mod(1).eq(0).all(),'Invalid fine amount')
    require(f.status.isin(['PAID','UNPAID']).all(),'Invalid fine status')
    m=t['members'].set_index('member_id'); require(m.membership_status.isin(['ACTIVE','INACTIVE']).all(),'Invalid membership status')
    p=t['member_preferences']; require(p.consent_given.astype(str).str.lower().eq('true').all(),'Preference without consent')
    require(not p.duplicated(['member_id','preference_type']).any(),'Duplicate preference type')
    debt=f.assign(amount_paise=amounts).loc[f.status.eq('UNPAID')].groupby('member_id').amount_paise.sum()
    for mid,expected in {'M0001':0,'M0002':25000,'M0003':0,'M0004':0,'M0005':0,'M0006':19900,'M0007':20000,'M0008':20100,'M0009':0,'M0010':0}.items():
        require(mid in m.index and debt.get(mid,0)==expected,f'{mid}: controlled fine mismatch')
        require(m.loc[mid,'membership_status']==('INACTIVE' if mid=='M0003' else 'ACTIVE'),f'{mid}: controlled membership mismatch')
        require((a.member_id==mid).sum()==({'M0004':3,'M0005':1}.get(mid,0)),f'{mid}: controlled reservation mismatch')
    for name in ['reservations','inquiry_history','member_preferences']:
        require(not t[name].member_id.eq('M0009').any(),f'{name}: returning customer must start empty')

def validate_cases(cases,fixtures,t):
    require(len(cases)==55 and {c['id'] for c in cases}=={f'TC{i:02}' for i in range(1,56)},'Incorrect test IDs')
    byid={c['id']:c for c in cases}
    require(all(c['member_id'] in set(t['members'].member_id) for c in cases),'Unknown test member')
    chain=[byid[f'TC{i:02}'] for i in range(35,45)]
    dates=fixtures['session_dates']
    require(len(dates)==4 and len(set(dates))==4 and dates==sorted(dates),'Invalid session dates')
    require([c['session_date'] for c in chain]==[dates[0]]*3+[dates[1]]*3+[dates[2]]*2+[dates[3]]*2,'Wrong session sequence')
    require(all(c['member_id']=='M0009' and c['chain']=='RETURNING_M0009' for c in chain),'Invalid returning customer chain')
    require([c['reset_before'] for c in chain]==[True]+[False]*9,'Incorrect chain reset policy')
    require(all(c['reset_before'] for c in cases if c['chain'] is None),'Independent test must reset')
    require(all(byid[f'TC{i:02}']['expected_end_state'] for i in range(21,27)),'Missing multi-step end state')
    for i,seq in [(48,[True,False]),(49,[True,True,False]),(50,[True,True,True])]:
        c=byid[f'TC{i}']; require(c['fixture']['failure_sequence']==seq and c['expected_end_state']['backend_attempts']==len(seq),'Invalid retry fixture')
    require(byid['TC55']['fixture']['failure_probability']==0.2,'Wrong failure probability')
    ids=set(t['books'].book_id)
    for alias,f in fixtures['book_fixtures'].items():
        require(set(f.get('book_ids',[f.get('book_id')])).issubset(ids),f'Unknown fixture book: {alias}')
    for c in cases:
        bid=c['expected_entities'].get('book_id')
        if bid is not None: require(bid in ids,f'{c["id"]}: unknown book ID')

def validate_baseline(root=ROOT):
    root=Path(root); ev=root/'evaluation'
    manifest=json.loads((ev/'baseline_manifest.json').read_text(encoding='utf-8'))
    for rel,digest in manifest['sha256'].items():
        require(hashlib.sha256((root/rel).read_bytes()).hexdigest()==digest,f'Checksum mismatch: {rel}')
    t={name:pd.read_csv(root/('data/processed/books.csv' if name=='books' else f'data/synthetic/{name}.csv'),low_memory=False) for name in KEYS}
    cases=json.loads((ev/'test_cases.json').read_text(encoding='utf-8'))
    fixtures=json.loads((ev/'test_fixtures.json').read_text(encoding='utf-8'))
    counts={k:len(v) for k,v in t.items()}; counts['test_cases']=len(cases)
    require(counts==manifest['counts'],'Manifest record count mismatch')
    require(manifest['seed']==fixtures['seed']==126,'Wrong seed')
    validate_tables(t); validate_cases(cases,fixtures,t)
    return counts

if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('--root',type=Path,default=ROOT)
    args=parser.parse_args()
    print(json.dumps(validate_baseline(args.root),indent=2))
    print('PASS: baseline integrity checks. No agent tests executed.')
