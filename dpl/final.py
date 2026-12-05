import pandas as pd, numpy as np, sys, glob
from sklearn.metrics import roc_auc_score
D = sys.argv[1] if len(sys.argv)>1 and not sys.argv[1].startswith('-') else '/kaggle/input'
import os
if D=='/kaggle/input': D=os.path.dirname(glob.glob('/kaggle/input/**/*train*.csv',recursive=True)[0])
def rd(k): return pd.read_csv(glob.glob(f'{D}/*{k}*.csv')[0])
tr, te, us, dv = rd('train'), rd('test'), rd('users'), rd('devices')
te['is_fraud'] = np.nan
df = pd.concat([tr, te], ignore_index=True)
df['t'] = pd.to_datetime(df.event_time_utc); df = df.sort_values(['t','record_id']).reset_index(drop=True)
df = df.merge(us, on='user_id', how='left').merge(dv, on='device_id', how='left')
ts = df.t.values.astype('datetime64[s]').astype('int64')
df['ts'] = ts
df['hour'] = df.t.dt.hour; df['dow'] = df.t.dt.dayofweek
df['amt_log'] = np.log1p(df.amount_inr)
df['amt_ratio'] = df.amount_inr/(df.typical_spend_inr+1)
df['region_mismatch'] = (df.tx_region != df.home_region).astype(int)
df['intl'] = (df.tx_region=='INTL').astype(int)
for k in ['user_id','device_id']:
    g = df.groupby(k)
    df[f'{k}_cnt_prev'] = g.cumcount()
    df[f'{k}_dt_prev'] = g.ts.diff()
    df[f'{k}_dt_next'] = -g.ts.diff(-1)   # uses future within combined data (transductive)
    df[f'{k}_amt_prev_mean'] = g.amount_inr.transform(lambda s: s.shift().expanding().mean())
    df[f'{k}_amt_vs_prev'] = df.amount_inr/(df[f'{k}_amt_prev_mean']+1)
    df[f'{k}_total'] = g.ts.transform('size')
    for w in [600, 3600, 86400]:
        df[f'{k}_n{w}'] = g.ts.transform(lambda s: pd.Series(np.searchsorted(s.values, s.values) - np.searchsorted(s.values, s.values - w), index=s.index))
    df[f'{k}_ndev'] = g['device_id' if k=='user_id' else 'user_id'].transform(lambda s: (~s.duplicated()).cumsum())
    df[f'{k}_nreg'] = g.tx_region.transform(lambda s: (~s.duplicated()).cumsum())
    df[f'{k}_reg_change'] = (g.tx_region.shift() != df.tx_region).astype(float)
    df[f'{k}_ip_dev'] = df.ip_risk_score - g.ip_risk_score.transform(lambda s: s.shift().expanding().mean())
df['dev_users_total'] = df.groupby('device_id').user_id.transform('nunique')
df['user_devs_total'] = df.groupby('user_id').device_id.transform('nunique')
df['new_device_for_user'] = (~df.duplicated(['user_id','device_id'])).astype(int)
df['dev_home_user'] = df.groupby('device_id').user_id.transform('first') != df.user_id
for c in ['tx_region','channel','kyc_tier','home_region','os_family']: df[c] = df[c].astype('category')
drop = ['record_id','event_time_utc','user_id','device_id','is_fraud','t','ts']
F = [c for c in df.columns if c not in drop]
trn = df[df.is_fraud.notna()]; tst = df[df.is_fraud.isna()]

# ---- whole-history user/device baselines (transductive over train+test, no labels used)
for k in ['user_id','device_id']:
    g=df.groupby(k)
    for v in ['amount_inr','ip_risk_score']:
        df[f'{k}_{v}_z']=(df[v]-g[v].transform('mean'))/(g[v].transform('std')+1e-3)
        df[f'{k}_{v}_pct']=g[v].rank(pct=True)
trn = df[df.is_fraud.notna()]; tst = df[df.is_fraud.isna()]
from scipy.stats import rankdata
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import QuantileTransformer
A=['amt_ratio','user_id_amt_vs_prev','ip_risk_score','user_id_ip_dev','device_id_amt_vs_prev']
C=['amt_ratio','user_id_amount_inr_z','user_id_amt_vs_prev','ip_risk_score','user_id_ip_risk_score_z','user_id_ip_dev','device_id_amount_inr_pct','device_id_ip_risk_score_pct']
def predict(a,b):
    m=make_pipeline(QuantileTransformer(output_distribution='normal'),LogisticRegression(C=0.05,max_iter=2000))
    m.fit(a[C].fillna(0),a.is_fraud); p1=rankdata(m.predict_proba(b[C].fillna(0))[:,1])
    p2=rankdata(sum(rankdata(b[c].fillna(b[c].median())) for c in A))
    return (p1+p2)/(2*len(b))
days=trn.t.dt.day
r=[roc_auc_score(trn[(days>=d)&(days<d+4)].is_fraud, predict(trn[days<d], trn[(days>=d)&(days<d+4)])) for d in [8,11,14,17]]
print('rolling time-CV AUC', np.round(r,3), np.mean(r))
pred=predict(trn,tst)
sub=pd.DataFrame({'record_id':tst.record_id.values,'fraud_prob':np.clip(pred,0,1)})
ss=rd('sample_submission'); sub=ss[['record_id']].merge(sub,on='record_id',how='left').fillna(0.5)
assert sub.fraud_prob.between(0,1).all() and len(sub)==len(ss)
sub.to_csv('submission.csv',index=False); print(sub.describe())
