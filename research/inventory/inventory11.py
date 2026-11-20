import sqlite3

con = sqlite3.connect("/home/muller/git/marco/backend/dev.db")
rows = con.execute("""
SELECT i.code, i.name, COUNT(*), MIN(date(t.timestamp)), MAX(date(t.timestamp))
FROM indicator i JOIN series_metadata s ON s.indicator_id=i.id
JOIN time_series t ON t.series_id=s.id
WHERE i.code LIKE '%GS%' OR i.code LIKE '%2Y%' OR i.code IN
('BANK_LOANS','M2_VELOCITY','M2','FEDFUNDS','US_2Y10Y_SPREAD','CN_2Y','US_10Y_REAL','USREC','GDP')
GROUP BY i.code ORDER BY i.code
""").fetchall()
for r in rows:
    print(r)
