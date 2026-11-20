import sqlite3

con = sqlite3.connect("/home/muller/git/marco/backend/dev.db")
rows = con.execute("""
SELECT i.code, i.name, COUNT(*), MIN(date(t.timestamp)), MAX(date(t.timestamp))
FROM indicator i JOIN series_metadata s ON s.indicator_id=i.id
JOIN time_series t ON t.series_id=s.id
WHERE i.code IN ('QUALITY_SPREAD','MORTGAGE30','CC_DELINQ','MFG_WEEKLY_HOURS','AHE',
'CPILFESL','MICH_INFL_1Y','PPI','US_ISM_PMI','US_2Y10Y_SPREAD','USREC','CORP_PROFITS')
GROUP BY i.code ORDER BY i.code
""").fetchall()
for r in rows:
    print(r)
