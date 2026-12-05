exec(open('pipeline.py').read().split("P = dict")[0])
from scipy.stats import rankdata
new=[]
for k in ['user_id','device_id']:
    g=df.groupby(k)
    for v in ['amount_inr','ip_risk_score']:
        med=g[v].transform('median'); mu=g[v].transform('mean'); sd=g[v].transform('std')
        df[f'{k}_{v}_rmed']=df[v]/(med+1e-3); df[f'{k}_{v}_z']=(df[v]-mu)/(sd+1e-3)
        df[f'{k}_{v}_pct']=g[v].rank(pct=True)
        new+= [f'{k}_{v}_rmed',f'{k}_{v}_z',f'{k}_{v}_pct']
    df[f'{k}_reg_freq']=df.groupby([k,'tx_region']).ts.transform('size')/g.ts.transform('size')
    df[f'{k}_ch_freq']=df.groupby([k,'channel']).ts.transform('size')/g.ts.transform('size')
    new+=[f'{k}_reg_freq',f'{k}_ch_freq']
df['ud_freq']=df.groupby(['user_id','device_id']).ts.transform('size')/df.groupby('user_id').ts.transform('size'); new.append('ud_freq')
df['hour_dev']=df.groupby('user_id').hour.transform(lambda s: (s-s.median()).abs()); new.append('hour_dev')
trn=df[df.is_fraud.notna()]
for c in new: print(f'{c:35s} {roc_auc_score(trn.is_fraud, trn[c].fillna(0)):.3f}')
df.to_pickle('/tmp/claude-0/s/232061763038/scratchpad/df.pkl')
