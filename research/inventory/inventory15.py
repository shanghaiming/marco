import sqlite3

con = sqlite3.connect("/home/muller/git/marco/backend/dev.db")
rows = con.execute("""
SELECT i.code, i.name, COUNT(*), MIN(date(t.timestamp)), MAX(date(t.timestamp))
FROM indicator i JOIN series_metadata s ON s.indicator_id=i.id
JOIN time_series t ON t.series_id=s.id
WHERE i.code IN ('HH_NET_WORTH','CORP_EQUITY_MV','EARNINGS_YIELD','INTEREST_BURDEN',
'FED_DEFICIT','BUFFETT','REAL_PCE','REAL_DISP_INCOME','PSAVERT','GDP','USREC','^GSPC','US_SPX')
GROUP BY i.code ORDER BY i.code
""").fetchall()
for r in rows:
    print(r)
