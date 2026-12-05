import pandas as pd, numpy as np, lightgbm as lgb, sys
from sklearn.metrics import roc_auc_score
D = sys.argv[1] if len(sys.argv)>1 else '/kaggle/input'
import glob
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
P = dict(objective='binary', learning_rate=0.02, num_leaves=15, min_child_samples=50, feature_fraction=0.7,
         bagging_fraction=0.8, bagging_freq=1, lambda_l2=5, verbose=-1, seed=0)
cut = trn.t.quantile(0.75)
a, b = trn[trn.t<cut], trn[trn.t>=cut]
m = lgb.train(P, lgb.Dataset(a[F], a.is_fraud), 2000, valid_sets=[lgb.Dataset(b[F], b.is_fraud)],
              callbacks=[lgb.early_stopping(200, verbose=False)])
print('val AUC', roc_auc_score(b.is_fraud, m.predict(b[F], num_iteration=m.best_iteration)), m.best_iteration)
imp = pd.Series(m.feature_importance('gain'), F).sort_values(ascending=False); print(imp.head(20))
nit = max(100, int(m.best_iteration*1.2))
pred = np.mean([lgb.train({**P,'seed':s}, lgb.Dataset(trn[F], trn.is_fraud), nit).predict(tst[F]) for s in range(5)], 0)
sub = pd.DataFrame({'record_id': tst.record_id.values, 'fraud_prob': np.clip(pred,0,1)})
ss = rd('sample_submission'); sub = ss[['record_id']].merge(sub, on='record_id', how='left').fillna(0.01)
sub.to_csv('submission.csv', index=False); print(sub.describe())
