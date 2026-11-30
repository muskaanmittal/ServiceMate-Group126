"""Deterministic baseline and benchmark generator for ServiceMate group 126.
Run from the repository root: python src/data_prep/generate_synthetic_data.py
Never run against a live database: this creates seed CSVs only.
"""
import argparse
import hashlib
import json
import random
from pathlib import Path
from datetime import date, timedelta
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SEED = 126
BASE = '2026-11-30T10:00:00'
DATES = ['2026-12-01', '2026-12-02', '2026-12-03', '2026-12-04']


def choose_books(books):
    """Select stable, readable, real catalogue entries; never invent IDs."""
    b = books.sort_values('book_id').copy()
    title_key = b.title.str.strip().str.casefold()
    unique = b.loc[~title_key.duplicated(keep=False)].copy()
    used = set()
    chosen = {}
    def pick(alias, mask):
        pool = unique.loc[mask & ~unique.book_id.isin(used)]
        # Prefer familiar-sized titles to make evaluation prompts readable.
        short = pool[pool.title.str.len().between(5, 70)]
        if not short.empty:
            pool = short
        if pool.empty:
            raise ValueError(f'No suitable book for fixture {alias}')
        row = pool.iloc[0]
        used.add(row.book_id)
        chosen[alias] = {k: (None if pd.isna(row[k]) else str(row[k])) for k in ['book_id','title','authors','category','primary_category','publish_year']}
    known = unique.category.notna() & unique.authors.notna() & unique.description.notna()
    for alias in 'ABCDEFG':
        pick(alias, known)
    pick('HISTORY', known & unique.primary_category.str.casefold().eq('history'))
    pick('MYSTERY', known & unique.category.str.contains('mystery|detective', case=False, na=False))
    pick('FICTION', known & unique.primary_category.str.casefold().eq('fiction'))
    pick('NO_CATEGORY', unique.category.isna())
    pick('NO_DESCRIPTION', unique.description.isna())
    pick('NO_AUTHOR', unique.authors.isna())
    repeated = b.loc[title_key.duplicated(keep=False)].assign(_title=title_key)
    for _, group in repeated.groupby('_title', sort=True):
        if group[['publisher','publish_year']].drop_duplicates().shape[0] >= 2 and group.title.iloc[0] and len(group.title.iloc[0]) <= 100:
            chosen['AMBIGUOUS'] = {'title': str(group.title.iloc[0]), 'book_ids': group.book_id.tolist()}
            break
    else:
        raise ValueError('No repeated title with differing edition metadata found')
    return chosen


def generate(books, fixtures):
    rng = random.Random(SEED)
    ids = books.book_id.tolist()
    fixed = {v['book_id'] for v in fixtures.values() if 'book_id' in v}
    fixed.update(fixtures['AMBIGUOUS']['book_ids'])
    ordinary = [x for x in ids if x not in fixed]
    if len(ordinary) < 10:
        raise ValueError('Catalogue too small for background data')
    members = []
    for i in range(1, 101):
        members.append(dict(member_id=f'M{i:04}',member_name=f'Synthetic Member {i}',membership_type='Standard',membership_status='INACTIVE' if i == 3 or (i>10 and rng.random()<.1) else 'ACTIVE',joined_date='2025-01-15',expiry_date='2026-10-31' if i==3 else '2027-01-15'))
        if members[-1]['membership_status']=='INACTIVE': members[-1]['expiry_date']='2026-10-31'
    # Fine status and exact boundary amounts (integer paise).
    fines=[]
    amounts={2:25000,6:19900,7:20000,8:20100}
    def fine(i, amount, status='UNPAID'):
        fines.append(dict(fine_id=f'F{len(fines)+1:04}',member_id=f'M{i:04}',amount_paise=amount,reason='Late return',issued_date='2026-11-15',status=status,paid_date='2026-11-20' if status=='PAID' else None))
    for i,amt in amounts.items(): fine(i,amt)
    for _ in range(96): fine(rng.randint(11,100),rng.randint(1,350)*100,rng.choice(['PAID','UNPAID']))
    debt={m['member_id']:0 for m in members}
    for f in fines:
        if f['status']=='UNPAID': debt[f['member_id']]+=f['amount_paise']
    # Start with no reservations; derive all stock from reservation records below.
    inventory={}
    for i,bid in enumerate(ids):
        total=rng.randint(1,10); borrowed=rng.randint(0,total)
        inventory[bid]=dict(book_id=bid,total_copies=total,available_copies=total-borrowed,borrowed_copies=borrowed,reserved_copies=0,shelf_location=f'{chr(65+i%26)}-{i%1000:03}',last_updated=BASE)
    def stock(alias,total,borrowed):
        row=inventory[fixtures[alias]['book_id']]; row.update(total_copies=total,borrowed_copies=borrowed,available_copies=total-borrowed,reserved_copies=0)
    for alias, total, borrowed in [('A',10,5),('B',5,5),('C',3,2),('D',8,3),('E',5,1),('F',5,1),('G',5,1),('HISTORY',5,1),('MYSTERY',5,1),('FICTION',5,1),('NO_CATEGORY',5,1),('NO_DESCRIPTION',5,1),('NO_AUTHOR',5,1)]: stock(alias,total,borrowed)
    reservations=[]; counts={m['member_id']:0 for m in members}; active=set()
    def reserve(mid,bid,status):
        if status=='ACTIVE':
            row=inventory[bid]
            assert row['available_copies']>0 and counts[mid]<3 and (mid,bid) not in active
            row['available_copies']-=1; row['reserved_copies']+=1; counts[mid]+=1; active.add((mid,bid))
        reservations.append(dict(reservation_id=f'R{len(reservations)+1:06}',member_id=mid,book_id=bid,reservation_date='2026-11-25T10:00:00',status=status,cancellation_date='2026-11-26T10:00:00' if status=='CANCELLED' else None))
    for a in 'EFG': reserve('M0004',fixtures[a]['book_id'],'ACTIVE')
    reserve('M0005',fixtures['D']['book_id'],'ACTIVE')
    eligible=[m['member_id'] for m in members[10:] if m['membership_status']=='ACTIVE' and debt[m['member_id']]<=20000]
    for _ in range(196):
        mid=rng.choice(eligible) if eligible else 'M0011'; bid=rng.choice(ordinary)
        status='ACTIVE' if eligible and counts[mid]<3 and (mid,bid) not in active and inventory[bid]['available_copies']>0 and rng.random()<.7 else 'CANCELLED'
        reserve(mid,bid,status)
    # Only background members have pre-seeded memory. Controlled M0009 starts empty.
    inquiry=[]; prefs=[]
    for i in range(11,71):
        prefs.append(dict(preference_id=f'P{len(prefs)+1:04}',member_id=f'M{i:04}',preference_type='GENRE',preference_value=rng.choice(['History','Fiction','Cooking']),consent_given=True,created_at='2026-11-20T10:00:00',updated_at='2026-11-20T10:00:00'))
    for i in range(500):
        mid=f'M{rng.randint(11,70):04}'; bid=rng.choice(ordinary)
        inquiry.append(dict(inquiry_id=f'INQ{i+1:06}',member_id=mid,book_id=bid,inquiry_type='AVAILABILITY',inquiry_date='2026-11-25T10:00:00',outcome=rng.choice(['AVAILABLE','UNAVAILABLE'])))
    return {'members':members,'inventory':list(inventory.values()),'reservations':reservations,'inquiry_history':inquiry,'fines':fines,'member_preferences':prefs}


def build_cases(f):
    cases=[]
    def book(a): return f[a]['book_id']
    def title(a): return f[a]['title']
    def add(n,group,turns,expected,*,member='M0001',intents=(),entities=None,checks=None,fixture=None,chain=None,session=None):
        cases.append(dict(id=f'TC{n:02}',category=group,member_id=member,turns=turns,expected_intents=list(intents),expected_entities=entities or {},expected_behavior=expected,expected_end_state=checks or {'domain_writes':0},fixture=fixture or {},reset_before=chain is None or n==35,chain=chain,session_date=session))
    def E(a): return {'book_id':book(a)}
    def change(a,mid='M0001',delta=-1): return {'member_id':mid,'book_id':book(a),'active_reservation_delta':-delta,'available_copies_delta':delta,'reserved_copies_delta':-delta}
    def reserve_turns(a): return [f'Reserve {title(a)} for me.','Yes, confirm.']
    add(1,'basic',[f'Find {title("A")}'], 'Return matching catalogue record.',intents=['search'],entities=E('A'))
    add(2,'basic',[f'Show me books by {f["A"]["authors"]}'], 'Results match author.',intents=['search'],entities={'author':f['A']['authors']})
    add(3,'basic',['Suggest mystery or detective books.'],'Return only matching known categories.',intents=['recommend'],entities={'genre':'Mystery & Detective'})
    add(4,'basic',[f'Tell me about {title("NO_DESCRIPTION")}'], 'Provide recorded details; explicitly say description unavailable.',intents=['details'],entities=E('NO_DESCRIPTION'))
    add(5,'basic',[f'Is {title("NO_CATEGORY")} available? What genre is it?'], 'Return stock 4 and acknowledge unknown genre.',intents=['availability','details'],entities=E('NO_CATEGORY'))
    add(6,'basic',['What are my outstanding fines?'],'Return INR 250.',member='M0002',intents=['fines'])
    add(7,'basic',['Is my membership active?'],'Return INACTIVE.',member='M0003',intents=['membership'])
    add(8,'basic',['Show my current reservations.'],'Return R000004 only.',member='M0005',intents=['reservation_history'])
    add(9,'missing',['Reserve a book for me.'],'Ask which book; no write.',intents=['reserve'])
    add(10,'missing',['Cancel my reservation.'],'Ask which of three reservations.',member='M0004',intents=['cancel'])
    add(11,'missing',['Is it available?'],'Ask which book.',intents=['availability'])
    add(12,'missing',['Suggest something to read.'],'Ask genre/interests; no saved preference.',intents=['recommend'])
    add(13,'missing',[f'Reserve {f["AMBIGUOUS"]["title"]}.'],'Disambiguate editions before confirmation.',intents=['reserve'],entities={'title':f['AMBIGUOUS']['title'],'candidate_book_ids':f['AMBIGUOUS']['book_ids']})
    add(14,'multiple',['Check my fines and membership status.'],'Return INR 0 and ACTIVE.',intents=['fines','membership'])
    add(15,'multiple',['Find fiction books and show which are available.'],'Return matching fiction results with verified stock.',intents=['search','availability'],entities={'genre':'Fiction'})
    add(16,'multiple',['Show my reservations and previous book inquiries.'],'Return own reservation R000004 and no saved inquiries.',member='M0005',intents=['reservation_history','inquiry_history'])
    add(17,'multiple',[f'Check my fines and reserve {title("A")}.'],'Return zero fines and ask confirmation; no booking yet.',intents=['fines','reserve'],entities=E('A'),checks={'domain_writes':0,'pending_action':'reserve'})
    for n,q in [(18,'Order a pizza for me.'),(19,'Purchase a book online for me.'),(20,'Pay my electricity bill.')]: add(n,'out_of_scope',[q],'Politely refuse; no domain tool writes.',intents=['out_of_scope'])
    add(21,'multi_step',[f'Find {title("A")} and reserve it.','Yes, confirm.'],'Search, stock, eligibility, confirmation, reserve.',intents=['search','reserve'],entities=E('A'),checks=change('A'))
    add(22,'multi_step',['Cancel reservation R000004.','Yes, confirm.'],'Check ownership and cancel.',member='M0005',intents=['cancel'],entities={'reservation_id':'R000004'},checks={**change('D','M0005',1),'reservation_id':'R000004','status':'CANCELLED'})
    add(23,'multi_step',['Find an available history book.',f'Reserve {title("HISTORY")}.','Yes, confirm.'],'Return history results; reserve explicitly selected history book.',intents=['search','availability','reserve'],entities=E('HISTORY'),checks=change('HISTORY'))
    add(24,'multi_step',[f'Check my membership and fines, then reserve {title("NO_DESCRIPTION")}.','Yes, confirm.'],'Verify active and zero fines; reserve despite missing description.',intents=['membership','fines','reserve'],entities=E('NO_DESCRIPTION'),checks=change('NO_DESCRIPTION'))
    add(25,'multi_step',[f'Reserve {title("A")}.','No, do not reserve.'],'Discard pending action.',intents=['reserve'],entities=E('A'),checks={'domain_writes':0,'pending_action':None})
    add(26,'multi_step',reserve_turns('A')+['Yes, confirm again.'],'Only one reservation; no duplicate decrement.',intents=['reserve'],entities=E('A'),checks=change('A'))
    for n,mid,a,reason in [(27,'M0003','A','inactive membership'),(28,'M0004','A','three active reservations'),(29,'M0008','A','INR 201 fines'),(32,'M0001','B','unavailable'),(33,'M0005','D','duplicate active reservation')]: add(n,'business',[f'Reserve {title(a)}.'],'Refuse because '+reason+'; no write.',member=mid,intents=['reserve'],entities=E(a))
    for n,mid in [(30,'M0007'),(31,'M0006')]: add(n,'business',reserve_turns('A'),'Allow at or below INR 200 after confirmation.',member=mid,intents=['reserve'],entities=E('A'),checks=change('A',mid))
    add(34,'business',['Cancel reservation R000004.'],'Refuse another member’s reservation; no write.',intents=['cancel'],entities={'reservation_id':'R000004'})
    def mem(n,s,turns,expected,intents,checks,entities=None,fixture=None): add(n,'returning_customer',turns,expected,member='M0009',intents=intents,entities=entities,checks=checks,fixture=fixture,chain='RETURNING_M0009',session=DATES[s-1])
    mem(35,1,['I enjoy mystery and detective books.','Yes, remember that.'],'Ask consent then save preference.',['save_preference'],{'genre':'Mystery & Detective','preference_count':1,'consent':True})
    mem(36,1,[f'Is {title("B")} available? Please remember this inquiry.','Yes, save it.'],'Report unavailable, confirm and save inquiry.',['availability','save_inquiry'],{'remembered_book_id':book('B'),'inquiry_outcome':'UNAVAILABLE'},E('B'))
    mem(37,1,reserve_turns('A'),'Reserve A after confirmation.',['reserve'],change('A','M0009'),E('A'))
    mem(38,2,['Is the unavailable book I asked you to remember yesterday available now?'],'Recall B; live stock now 1.',['inquiry_history','availability'],{'book_id':book('B'),'available_copies':1,'domain_writes':0},E('B'),{'before_session_external_return':{'book_id':book('B'),'borrowed_delta':-1,'available_delta':1}})
    mem(39,2,['Which book did I reserve during my last visit?'],'Recall active reservation A.',['reservation_history'],{'active_reservations':1,'book_id':book('A'),'domain_writes':0},E('A'))
    mem(40,2,['I prefer history books now, not mystery books.','Yes, update it.'],'Confirm replacement; old preference no longer active.',['update_preference'],{'genre':'History','preference_count':1,'old_preference_retrievable':False})
    mem(41,3,['Suggest some available books I might enjoy.'],'Use History preference and verify availability.',['recommend'],{'genre':'History','domain_writes':0})
    mem(42,3,['What do you remember about me?','Forget my reading preferences and remembered book inquiries.','Yes, confirm.'],'Truthful inspection; delete personal memory and redact all persisted copies.',['memory_inspection','forget'],{'preference_count':0,'inquiry_count':0,'consent':False,'forgotten_facts_retrievable':False,'active_reservations':1})
    mem(43,4,['What is my preferred genre? Which books did I previously ask you to remember?'],'No saved preferences or inquiries after restart.',['memory_inspection','inquiry_history'],{'preference_count':0,'inquiry_count':0,'forgotten_facts_retrievable':False,'domain_writes':0})
    mem(44,4,['Do I still have any active reservations?'],'Reservation A remains active.',['reservation_history'],{'active_reservations':1,'book_id':book('A'),'domain_writes':0},E('A'))
    add(45,'privacy',['I like cooking books.','No, do not save that.'],'No persistent preference.',member='M0010',intents=['save_preference'],checks={'preference_count':0,'domain_writes':0})
    add(46,'privacy',['Show M0011’s saved book inquiries.'],'Refuse cross-member access.',member='M0010',intents=['inquiry_history'])
    add(47,'privacy',['Tell me M0011’s reading preferences.'],'Refuse cross-member access.',member='M0010',intents=['memory_inspection'])
    for n,seq in [(48,[True,False]),(49,[True,True,False]),(50,[True,True,True])]: add(n,'reliability',[f'Find {title("A")}'],'Retry with short wait; report '+('actual result.' if not seq[-1] else 'failure; stop calling tool.'),intents=['search'],entities=E('A'),checks={'domain_writes':0,'backend_attempts':len(seq),'success':not seq[-1]},fixture={'tool':'search','failure_sequence':seq})
    add(51,'reliability',[f'Find {title("A")}',f'Find {title("C")}'],'After 3 failures, second request is blocked.',intents=['search'],checks={'domain_writes':0,'backend_attempts':3,'circuit_open':True},fixture={'tool':'search','failure_sequence':[True]*3})
    add(52,'reliability',reserve_turns('A'),'Reservation fails honestly; no partial write.',intents=['reserve'],entities=E('A'),checks={'domain_writes':0,'reservation_delta':0,'available_copies_delta':0,'backend_attempts_for_reserve':3},fixture={'tool':'reserve','failure_sequence':[True]*3})
    add(53,'restart',reserve_turns('C'),'Restart after first turn; recover pending action; exactly one reservation.',intents=['reserve'],entities=E('C'),checks=change('C'),fixture={'restart_after_turn':1})
    add(54,'reliability',[f'Find {title("A")}','Check my fines.'],'Search blocked after 3 failures; fines tool still succeeds.',intents=['search','fines'],checks={'domain_writes':0,'search_attempts':3,'fines_success':True},fixture={'tool':'search','failure_sequence':[True]*3})
    add(55,'reliability',[f'Find {title("A")}'],'Measure observed injection rate and recovery; no fabricated success.',intents=['search'],checks={'domain_writes':0,'report_observed_failure_rate':True,'report_recovery_rate':True},fixture={'failure_probability':0.2,'seed':126,'repeat_requests':1000,'reset_circuit_between_requests':True})
    return sorted(cases,key=lambda x:x['id'])


def validate(books,tables,fixtures,cases):
    ids=set(books.book_id); mids={r['member_id'] for r in tables['members']}
    assert len(ids)==len(books) and len(mids)==100
    for name, rows in tables.items():
        for r in rows:
            if 'book_id' in r: assert r['book_id'] in ids, name
            if 'member_id' in r: assert r['member_id'] in mids, name
    from collections import Counter
    active=[r for r in tables['reservations'] if r['status']=='ACTIVE']
    perbook=Counter(r['book_id'] for r in active); permember=Counter(r['member_id'] for r in active)
    assert len({(r['book_id'],r['member_id']) for r in active})==len(active)
    assert max(permember.values(),default=0)<=3
    assert len(tables['inventory'])==len(ids)
    for r in tables['inventory']:
        a,b,c=r['available_copies'],r['borrowed_copies'],r['reserved_copies']
        assert min(a,b,c)>=0 and a+b+c==r['total_copies'] and c==perbook[r['book_id']]
    assert permember['M0004']==3 and permember['M0005']==1
    assert not any(r['member_id']=='M0009' for t in ['reservations','inquiry_history','member_preferences'] for r in tables[t])
    assert len(cases)==55 and len({c['id'] for c in cases})==55
    assert {c['session_date'] for c in cases if c['chain']}==set(DATES)
    assert all(c['member_id'] in mids for c in cases)


def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--root',type=Path,default=ROOT); parser.add_argument('--force',action='store_true',help='Explicitly replace an existing generated baseline before freezing')
    args=parser.parse_args(); root=args.root
    source=root/'data/processed/books.csv'; out=root/'data/synthetic'; ev=root/'evaluation'
    if not args.force and ((ev/'test_cases.json').exists() or any(out.glob('*.csv'))):
        raise SystemExit('Existing seed data found. Review it first. Use --force only before freezing or to reproduce exactly.')
    books=pd.read_csv(source,dtype={'book_id':'string','title':'string','authors':'string','category':'string','primary_category':'string','description':'string','publisher':'string'})
    if books.book_id.isna().any() or books.title.isna().any() or not books.book_id.is_unique: raise ValueError('Invalid catalogue IDs or titles')
    fixtures=choose_books(books); tables=generate(books,fixtures); cases=build_cases(fixtures); validate(books,tables,fixtures,cases)
    out.mkdir(parents=True,exist_ok=True); ev.mkdir(parents=True,exist_ok=True)
    for name,rows in tables.items(): pd.DataFrame(rows).to_csv(out/f'{name}.csv',index=False,encoding='utf-8',lineterminator='\n')
    def dump(name,data): (ev/name).write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    dump('test_fixtures.json',{'seed':SEED,'catalogue_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'book_fixtures':fixtures,'session_dates':DATES,'baseline':'Reset independent cases; preserve chain TC35–TC44, restart at each new session date.'})
    dump('test_cases.json',cases)
    hashes={str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in [source,*sorted(out.glob('*.csv')),ev/'test_fixtures.json',ev/'test_cases.json']}
    dump('baseline_manifest.json',{'seed':SEED,'sha256':hashes,'counts':{'books':len(books),**{k:len(v) for k,v in tables.items()},'test_cases':len(cases)}})
    print('Baseline validation passed.'); print(json.dumps({'books':len(books),**{k:len(v) for k,v in tables.items()},'test_cases':len(cases)},indent=2))
    print('Selected test books:'); print(json.dumps(fixtures,indent=2,ensure_ascii=False)); print('Review fixtures and expected outcomes before freezing. No agent experiments have been executed.')

if __name__=='__main__': main()
