import sqlite3

con = sqlite3.connect("/home/muller/git/marco/backend/dev.db")
codes = (
    "JOB_OPENINGS", "QUITS_RATE", "HIRES_RATE", "AHE", "REAL_COMP",
    "CIVPART", "EMRATIO", "USREC", "CPIAUCSL",
)
q = """
SELECT i.code, COUNT(*), MIN(date(t.timestamp)), MAX(date(t.timestamp))
FROM indicator i JOIN series_metadata s ON s.indicator_id=i.id
JOIN time_series t ON t.series_id=s.id
WHERE i.code IN ({})
GROUP BY i.code
""".format(",".join("?" * len(codes)))
for r in con.execute(q, codes):
    print(r)
