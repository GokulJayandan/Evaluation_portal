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
from scipy.stats import rankdata
df['neg_dt']=-df.user_id_dt_prev.fillna(1e7); df['neg_dev_age']=-df.device_age_days; df['neg_acct_age']=-df.account_age_days
df['neg_ud']=-df.groupby(['user_id','device_id']).ts.cumcount()
S=['amt_ratio','user_id_amt_vs_prev','ip_risk_score','is_emulator_flag','new_device_for_user','region_mismatch','intl',
   'neg_dt','user_id_n3600','neg_dev_age','neg_acct_age','device_id_ndev','neg_ud']

# v11: L2 logistic regression on rank + upper-tail transforms of the robust signals,
# trained on all labelled rows (strong regularisation, C=0.01, to resist label poisoning)
from sklearn.linear_model import LogisticRegression
df['kyc_basic']=(df.kyc_tier=='BASIC').astype(int); df['kyc_vp']=(df.kyc_tier=='VERIFIED_PLUS').astype(int)
cols=['ip_risk_score','is_emulator_flag','region_mismatch','intl','neg_dt','user_id_n3600','neg_dev_age','neg_acct_age',
      'device_id_ndev','amt_ratio','user_id_amt_vs_prev','user_id_ip_dev','device_id_amt_vs_prev','dev_users_total',
      'device_id_dt_next','kyc_basic','kyc_vp']
X=pd.DataFrame({c: rankdata(df[c].fillna(df[c].median()))/len(df) for c in cols}, index=df.index)
for c in ['amt_ratio','user_id_amt_vs_prev','device_id_amt_vs_prev','ip_risk_score']:
    X[c+'_tail']=((X[c]-0.85)/0.15).clip(0,1)
lab=df.is_fraud.notna()
m=LogisticRegression(C=0.01,max_iter=3000).fit(X[lab], df.is_fraud[lab])
tst=df[~lab]
sub=pd.DataFrame({'record_id':tst.record_id.values,'fraud_prob':m.predict_proba(X[~lab])[:,1]})
ss=rd('sample_submission'); sub=ss[['record_id']].merge(sub,on='record_id',how='left').fillna(sub.fraud_prob.median())
assert len(sub)==len(ss) and sub.fraud_prob.between(0,1).all()
sub.to_csv('submission.csv',index=False); print(sub.fraud_prob.describe())
