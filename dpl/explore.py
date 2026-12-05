exec(open('pipeline.py').read().split("P = dict")[0])
from sklearn.metrics import roc_auc_score
for c in F:
    x = trn[c]
    if str(x.dtype)=='category': 
        print(c, trn.groupby(c,observed=True).is_fraud.agg(['mean','size']).round(4).to_dict()); continue
    x = x.astype(float).fillna(-1)
    print(f'{c:28s} {roc_auc_score(trn.is_fraud,x):.3f}')
f=trn[trn.is_fraud==1]; print(f.head(30)[['t','user_id','device_id','amount_inr','amt_ratio','tx_region','home_region','ip_risk_score','is_emulator_flag','user_id_dt_prev']])
print(trn.groupby(trn.t.dt.date).is_fraud.mean())
print(f.user_id.value_counts().head(), f.device_id.value_counts().head())
