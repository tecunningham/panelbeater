import json,os,sys,csv,glob
root=sys.argv[1]; out=sys.argv[2]
REL={'input':8,'cr':0.40,'cw':10,'out':40}
MET={'input':10,'cr':1.0,'cw':12.5,'out':50}
rows=[]
for exp in sorted(os.listdir(root)):
    if not (exp.startswith('bloom68-gpt6astra-') or exp.startswith('bloom68-gpt62astra-')): continue
    if exp.count('-')<2 or exp.split('-')[2] not in('attempts','long','swarm32','swarm16','swarm4','tree','leader','release'): continue
    for info in glob.glob(os.path.join(root,exp,'*','*','info.json')):
        d=os.path.dirname(info); evalset=os.path.basename(os.path.dirname(d)); conj=os.path.basename(d)
        j=json.load(open(info)); mu=j.get('model_usage') or {}
        it=cr=cw=ot=rt=0; cost=0.0; models=[]
        for m,u in mu.items():
            models.append(m); it+=u.get('input_tokens',0) or 0; cr+=u.get('input_tokens_cache_read',0) or 0
            cw+=u.get('input_tokens_cache_write',0) or 0; ot+=u.get('output_tokens',0) or 0; rt+=u.get('reasoning_tokens',0) or 0
            cost+=u.get('total_cost',0) or 0
        val=None
        sp=os.path.join(d,'scores.json')
        if os.path.exists(sp):
            s=json.load(open(sp)); val=(s.get('proof_scorer') or {}).get('value')
        calc_met=(it*MET['input']+cr*MET['cr']+cw*MET['cw']+ot*MET['out'])/1e6
        calc_rel=(it*REL['input']+cr*REL['cr']+cw*REL['cw']+ot*REL['out'])/1e6
        rows.append(dict(experiment=exp,eval_set=evalset,conjecture=conj,models=';'.join(models),accepted=int(val=='C'),score_value=val,
            input_tokens=it,cache_read_tokens=cr,cache_write_tokens=cw,output_tokens=ot,reasoning_tokens=rt,
            total_cost_logged=round(cost,4),cost_recomputed_gpt6astra_prices=round(calc_met,4),cost_recomputed_gpt62_release_prices=round(calc_rel,4),
            error=j.get('error') is not None,limit=j.get('limit')))
w=csv.DictWriter(open(out,'w',newline=''),fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
from collections import Counter,defaultdict
c=Counter(); a=Counter(); conj=defaultdict(set); allc=defaultdict(set); bad=Counter()
for r in rows:
    c[r['experiment']]+=1; a[r['experiment']]+=r['accepted']; allc[r['experiment']].add(r['conjecture'])
    if r['accepted']: conj[r['experiment']].add(r['conjecture'])
    if abs(r['total_cost_logged']-r['cost_recomputed_gpt6astra_prices'])>0.01*max(1,r['total_cost_logged']): bad[r['experiment']]+=1
for e in c: print(e,c[e],a[e],len(conj[e]),len(allc[e]),'cost-mismatch',bad[e])
