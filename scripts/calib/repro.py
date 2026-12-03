import json,sys
from datetime import date
sys.path.insert(0,'backend')
from app.backtest import run_backtest
from app.forecast import add_months
ev=json.load(open('data/history.json'))['events']
today=date(2026,12,3)
origins=[date(y,m,1) for y in range(2018,2026) for m in (1,7)]
rows=[]
for o in origins:
    r=run_backtest(ev,o,today=today)
    for p in r['predictions']:
        p['origin']=o; rows.append(p)
for variant in ('all','obs'):
  for h in (12,24,36):
    rr=[r for r in rows if not r['legally_fixed'] and r['stage'] is not None and (variant=='all' or add_months(r['origin'],h)<=today)]
    n=len(rr); b=sum((r[f'p_ban_{h}m']-r[f'actual_{h}m'])**2 for r in rr)/n
    base=sum(r[f'actual_{h}m'] for r in rr)/n
    print(variant,h,n,round(b,3),round(base,3))
from collections import defaultdict
rr=[r for r in rows if not r['legally_fixed'] and r['stage'] is not None]
for h in (12,24,36):
    print('==',h)
    agg=defaultdict(lambda:[0,0,0.0,0.0])
    for r in rr:
        if add_months(r['origin'],h)>today: continue
        p=r[f'p_ban_{h}m']; y=r[f'actual_{h}m']
        k=(r['route'],r['stage'],r['method'].split('+')[-1] if '+' in r['method'] else '', 'mid' if 0.2<=p<0.9 else 'ext')
        a=agg[k]; a[0]+=1; a[1]+=y; a[2]+=p; a[3]+=(p-y)**2
    for k,a in sorted(agg.items(), key=lambda x:-x[1][3])[:12]:
        print(k, 'n',a[0],'obs',round(a[1]/a[0],2),'pred',round(a[2]/a[0],2),'sumSE',round(a[3],1))
