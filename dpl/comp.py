exec(open('heuristic_standalone.py').read().replace("sub.to_csv('submission.csv',index=False)",""))
for c in S: print(f'{c:25s}', round(roc_auc_score(trn.is_fraud, trn[c].fillna(trn[c].median())),3), round(roc_auc_score((tst.h>tst.h.quantile(.9)).astype(int), tst[c].fillna(0)),3))
df.to_pickle('/tmp/claude-0/s/232061763038/scratchpad/dfh.pkl')
