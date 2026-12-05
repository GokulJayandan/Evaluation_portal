exec(open('pipeline.py').read().split("P = dict")[0])
from scipy.stats import rankdata
for c in ['user_id_dt_prev','device_id_dt_prev','user_id_n3600','user_id_n86400','device_id_n86400','user_id_dt_next']:
    print(c, round(roc_auc_score(trn.is_fraud, trn[c].fillna(1e9)),3))
days = trn.t.dt.day
num = [c for c in F if str(df[c].dtype)!='category']
def score(fn):
    r=[]
    for d0 in [8,11,14,17]:
        a=trn[days<d0]; b=trn[(days>=d0)&(days<d0+4)]
        r.append(roc_auc_score(b.is_fraud, fn(a,b)))
    return np.round(r,3), round(np.mean(r),4)
simple=['amt_ratio','user_id_amt_vs_prev','ip_risk_score','user_id_ip_dev','device_id_amt_vs_prev']
print('rankavg', score(lambda a,b: sum(rankdata(b[c].fillna(b[c].median())) for c in simple)))
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline; from sklearn.preprocessing import QuantileTransformer
def lr(cols):
    def f(a,b):
        m=make_pipeline(QuantileTransformer(output_distribution='normal'),LogisticRegression(C=0.05,max_iter=2000))
        m.fit(a[cols].fillna(-1),a.is_fraud); return m.predict_proba(b[cols].fillna(-1))[:,1]
    return f
print('lr simple', score(lr(simple)))
print('lr all', score(lr(num)))
for nl,mcs,nit in [(4,200,300),(7,100,300),(15,50,150)]:
    P=dict(objective='binary',learning_rate=0.02,num_leaves=nl,min_child_samples=mcs,feature_fraction=0.5,bagging_fraction=0.7,bagging_freq=1,lambda_l2=10,verbose=-1)
    print('lgb',nl,mcs,nit, score(lambda a,b: lgb.train(P,lgb.Dataset(a[F],a.is_fraud),nit).predict(b[F])))
