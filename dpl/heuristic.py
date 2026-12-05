# Label-free risk score: classic fraud indicators combined by rank (train labels assumed poisoned)
exec(open('final.py').read().split("trn = df[df.is_fraud.notna()]; tst")[0])
from scipy.stats import rankdata
df['neg_dt']=-df.user_id_dt_prev.fillna(1e7); df['neg_dev_age']=-df.device_age_days; df['neg_acct_age']=-df.account_age_days
df['neg_ud']=-df.groupby(['user_id','device_id']).ts.cumcount()
S=['amt_ratio','user_id_amt_vs_prev','ip_risk_score','is_emulator_flag','new_device_for_user','region_mismatch','intl',
   'neg_dt','user_id_n3600','neg_dev_age','neg_acct_age','device_id_ndev','neg_ud']
score=sum(rankdata(df[c].fillna(df[c].median()))/len(df) for c in S)
df['h']=score
trn=df[df.is_fraud.notna()]; tst=df[df.is_fraud.isna()]
print('train AUC (poisoned labels)', roc_auc_score(trn.is_fraud, trn.h))
sub=pd.DataFrame({'record_id':tst.record_id.values,'fraud_prob':rankdata(tst.h)/len(tst)})
ss=rd('sample_submission'); sub=ss[['record_id']].merge(sub,on='record_id',how='left').fillna(0.5)
sub.to_csv('submission_heuristic.csv',index=False)
