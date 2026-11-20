import sqlite3

con = sqlite3.connect("/home/muller/git/marco/backend/dev.db")
rows = con.execute("""
SELECT i.code, i.name, COUNT(*), MIN(date(t.timestamp)), MAX(date(t.timestamp))
FROM indicator i JOIN series_metadata s ON s.indicator_id=i.id
JOIN time_series t ON t.series_id=s.id
WHERE i.code LIKE 'CLI%' OR i.name LIKE '%铜%' OR i.name LIKE '%copper%' OR i.code IN
('IMF_GOLD','BRENT','^GSPC','DGS10','CN_IP_YOY','INDPRO')
GROUP BY i.code ORDER BY i.code
""").fetchall()
for r in rows:
    print(r)
