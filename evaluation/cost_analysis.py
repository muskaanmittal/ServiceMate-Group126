"""Offline monthly projection; prices supplied by evaluator, not guessed."""
import argparse
import json
from pathlib import Path
from statistics import mean
from collections import defaultdict


def summarize(rows):
    groups=defaultdict(list)
    for row in rows: groups[row['arm']].append(row)
    result={}
    for arm,items in groups.items():
        lat=[r['latency_ms'] for r in items if r.get('latency_ms') is not None]
        result[arm]=dict(model=items[0]['model'],trials=len(items),
            passed=sum(r['passed'] for r in items),accuracy=sum(r['passed'] for r in items)/len(items),
            mean_latency_ms=mean(lat) if lat else None,latency_trials=len(lat),
            known_input_tokens=sum(r.get('input_tokens',0) for r in items),
            known_output_token_proxy=sum(r.get('billed_output_proxy',0) for r in items),
            known_total_tokens=sum(r.get('known_tokens',0) for r in items),
            usage_complete=all(r.get('cost_usage_complete',False) for r in items),
            llm_calls=sum(r.get('llm_calls') or 0 for r in items))
    return result


def monthly_cost(summary,input_price,output_price,daily_requests,days):
    if not summary['usage_complete'] or not summary['trials']:
        return None
    return (summary['known_input_tokens']*input_price+summary['known_output_token_proxy']*output_price)/1_000_000/summary['trials']*daily_requests*days


def quality_gate(rows):
    before={(r['case'],r['repeat']):r['passed'] for r in rows if r['arm']=='model_a'}
    after={(r['case'],r['repeat']):r['passed'] for r in rows if r['arm']=='optimized'}
    if not before or before.keys()!=after.keys(): return None
    return all(not before[k] or after[k] for k in before) and all(after.values())


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('results',type=Path)
    for name in ['a-input','a-output','b-input','b-output']:
        p.add_argument('--'+name,type=float,required=True,help='USD per million tokens, verified tariff')
    p.add_argument('--daily-requests',type=int,default=100)
    p.add_argument('--days',type=int,default=30)
    p.add_argument('--price-source',required=True,help='Official tariff URL and date checked')
    args=p.parse_args()
    if min(args.a_input,args.a_output,args.b_input,args.b_output)<0 or min(args.daily_requests,args.days)<1: p.error('Invalid prices/workload')
    rows=json.loads(args.results.read_text(encoding='utf-8'))
    summary=summarize(rows)
    for arm,s in summary.items():
        rates=(args.b_input,args.b_output) if arm=='model_b' else (args.a_input,args.a_output)
        s['monthly_usd']=monthly_cost(s,*rates,args.daily_requests,args.days)
    a=summary.get('model_a',{}).get('monthly_usd'); b=summary.get('optimized',{}).get('monthly_usd')
    out=dict(assumptions=dict(daily_requests=args.daily_requests,days=args.days,
        workload='Equal mix of measured scenarios; one customer task including confirmation where required',
        pricing='USD per million; no caching discounts, free quota, taxes or infrastructure; total minus input used as output including thinking; verify tariff treatment',
        rates=dict(a_input=args.a_input,a_output=args.a_output,b_input=args.b_input,b_output=args.b_output),source=args.price_source),
        arms=summary,optimization_quality_gate=quality_gate(rows),
        monthly_savings_usd=a-b if a is not None and b is not None else None,
        savings_percent=100*(a-b)/a if a is not None and a>0 and b is not None else None)
    dest=args.results.parent/'monthly_cost.json'; dest.write_text(json.dumps(out,indent=2),encoding='utf-8')
    print(json.dumps(out,indent=2)); print('Evidence:',dest)

if __name__=='__main__': main()
