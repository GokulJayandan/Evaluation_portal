import pandas as pd, numpy as np
from sklearn.metrics import roc_auc_score
from scipy.stats import rankdata
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline; from sklearn.preprocessing import QuantileTransformer
df=pd.read_pickle('/tmp/claude-0/s/232061763038/scratchpad/df.pkl'); trn=df[df.is_fraud.notna()]; days=trn.t.dt.day
def score(fn):
    r=[roc_auc_score(trn[(days>=d)&(days<d+4)].is_fraud, fn(trn[days<d],trn[(days>=d)&(days<d+4)])) for d in [8,11,14,17]]
    return np.round(r,3), round(np.mean(r),4), round(roc_auc_score(trn.is_fraud, fn(trn,trn)),4)
sets={
 'A':['amt_ratio','user_id_amt_vs_prev','ip_risk_score','user_id_ip_dev','device_id_amt_vs_prev'],
 'B':['amt_ratio','user_id_amount_inr_z','ip_risk_score','user_id_ip_risk_score_z','device_id_amount_inr_pct'],
 'C':['amt_ratio','user_id_amount_inr_z','user_id_amt_vs_prev','ip_risk_score','user_id_ip_risk_score_z','user_id_ip_dev','device_id_amount_inr_pct','device_id_ip_risk_score_pct'],
 'D':['amt_ratio','ip_risk_score'],
}
for n,s in sets.items():
    print(n,'rank',score(lambda a,b: sum(rankdata(b[c].fillna(b[c].median())) for c in s)))
    def f(a,b):
        m=make_pipeline(QuantileTransformer(output_distribution='normal'),LogisticRegression(C=0.05,max_iter=2000)); m.fit(a[s].fillna(0),a.is_fraud); return m.predict_proba(b[s].fillna(0))[:,1]
    print(n,'lr',score(f)[:2])
