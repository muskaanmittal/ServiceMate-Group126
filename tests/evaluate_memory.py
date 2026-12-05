"""Separate invocations demonstrate persistence. Run phases on actual distinct dates."""
import argparse
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock
from src.memory.memory_conversation import MemoryConversationManager
from src.memory.memory_manager import units
from src.database.connection import DB_PATH


def main():
    p=argparse.ArgumentParser()
    p.add_argument('phase',type=int,choices=range(1,5))
    p.add_argument('--db',type=Path,default=Path('data/memory_evaluation.db'))
    p.add_argument('--member',default='M0009')
    p.add_argument('--book',default='B000004')
    p.add_argument('--first-genre',default='Mystery & Detective')
    p.add_argument('--second-genre',default='History')
    p.add_argument('--count-tokens',action='store_true',help='Optional Gemini count_tokens for each serialized context')
    args=p.parse_args()
    if args.phase==1:
        if args.db.exists(): p.error('Evaluation DB already exists. Use another --db for a new experiment.')
        args.db.parent.mkdir(parents=True,exist_ok=True)
        with closing(sqlite3.connect(DB_PATH)) as a,closing(sqlite3.connect(args.db)) as b: a.backup(b)
    elif not args.db.exists(): p.error('Run phase 1 first.')
    # Deterministic stand-in for ordinary chat; all memory/SQLite operations are real.
    agent=Mock(); agent.run.return_value={'status':'respond','message':'Acknowledged.','observations':[]}
    m=MemoryConversationManager(agent,db_path=args.db)
    s=m.start(args.member)
    def send(text): return m.process_message(text,member_id=args.member,session_id=s)
    def check(condition,label):
        print(json.dumps({'check':label,'passed':bool(condition)}))
        if not condition: raise AssertionError(label)
    print(json.dumps({'phase':args.phase,'timestamp_utc':datetime.now(timezone.utc).isoformat(),'mode':'deterministic memory subsystem evaluation'}))
    try:
        if args.phase==1:
            check(send('I prefer '+args.first_genre)['status']=='memory_confirmation','preference consent requested')
            check(not any(r['kind']=='preference' for r in m.memory.recall(args.member)),'no preference stored before consent (requires clean member fixture)')
            send('yes')
            check(any(r['kind']=='preference' and r['value'].casefold()==args.first_genre.casefold() for r in m.memory.recall(args.member)),'preference saved')
            send('Save my inquiry about '+args.book); send('yes')
            check(any(r.get('book_id')==args.book for r in m.memory.recall(args.member)),'inquiry saved')
            send('First question about the library')
            for i in range(5): send('Follow-up question '+str(i))
            for budget in (256,1600):
                for strategy in ('window','state_recent'):
                    ctx=m.memory.context(args.member,s,args.first_genre,{'book_id':args.book},strategy=strategy,budget=budget)
                    out={'strategy':strategy,'budget_bytes':budget,'context_bytes':units(ctx),'retained_messages':len(ctx['history']),'forgotten_messages':len(m.memory.history(args.member,s))-len(ctx['history']),'retained_preference':any(r['kind']=='preference' for r in ctx['memory']),'retained_book_reference':bool(ctx['state'].get('book_id')),'retained_first_message':any(r['content']=='First question about the library' for r in ctx['history'])}
                    if args.count_tokens:
                        from dotenv import load_dotenv
                        from google import genai
                        import os
                        load_dotenv(); client=genai.Client(api_key=os.environ['GEMINI_API_KEY'])
                        out['measured_context_tokens']=client.models.count_tokens(model=os.environ['GEMINI_MODEL'],contents=json.dumps(ctx,ensure_ascii=False)).total_tokens
                    print(json.dumps(out))
            for strategy in ('relevance','recency'):
                rows=m.memory.recall(args.member,args.first_genre,strategy=strategy,limit=1)
                print(json.dumps({'retrieval_strategy':strategy,'top_kind':rows[0]['kind'] if rows else None,'preference_hit':bool(rows and rows[0]['kind']=='preference')}))
        elif args.phase==2:
            check(any(r['kind']=='preference' and r['value'].casefold()==args.first_genre.casefold() for r in m.memory.recall(args.member)),'preference survives fresh start')
            check(any(r.get('book_id')==args.book for r in m.memory.recall(args.member)),'inquiry survives fresh start')
            send('I prefer '+args.second_genre); send('yes')
            check([r['value'].casefold() for r in m.memory.recall(args.member) if r['kind']=='preference']==[args.second_genre.casefold()],'old preference replaced')
        elif args.phase==3:
            check(any(r['kind']=='preference' and r['value'].casefold()==args.second_genre.casefold() for r in m.memory.recall(args.member)),'updated preference survives fresh start')
            send('Forget my memory'); send('yes')
            check(not m.memory.recall(args.member),'all saved memory forgotten')
            with closing(sqlite3.connect(args.db)) as c:
                for table in ('member_preferences','inquiry_history'):
                    check(c.execute(f'SELECT count(*) FROM {table} WHERE member_id=?',(args.member,)).fetchone()[0]==0,table+' cleared')
                check(c.execute('SELECT count(*) FROM conversation_history WHERE session_id IN (SELECT session_id FROM sessions WHERE member_id=?)',(args.member,)).fetchone()[0]==0,'all conversation history cleared')
        else:
            check(not m.memory.recall(args.member),'forgotten memory absent after fresh start')
            check('no saved' in send('What do you remember about me?')['message'],'truthful recall after deletion')
    finally: m.end(s,args.member)

if __name__=='__main__': main()
