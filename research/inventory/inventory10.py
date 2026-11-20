import sqlite3

con = sqlite3.connect("/home/muller/git/marco/backend/dev.db")
q = """
SELECT i.code, COUNT(*), MIN(date(t.timestamp)), MAX(date(t.timestamp))
FROM indicator i JOIN series_metadata s ON s.indicator_id=i.id
JOIN time_series t ON t.series_id=s.id
WHERE i.code LIKE '%JOLTS%' OR i.code IN
('ICSA','UEMPMEAN','USHELP','PAYEMS','UNRATE','AHETPI','AWH','AWHMAN','HWIN','USREC')
GROUP BY i.code ORDER BY i.code
"""
for r in con.execute(q):
    print(r)
