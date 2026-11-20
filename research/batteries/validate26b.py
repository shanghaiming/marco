import sqlite3
import pandas as pd

DB = "/home/muller/git/marco/backend/dev.db"

def load(code):
    con = sqlite3.connect(DB)
    df = pd.read_sql_query(
        "SELECT t.timestamp AS ds, CAST(t.value AS REAL) AS v FROM time_series t "
        "JOIN series_metadata s ON s.id=t.series_id JOIN indicator i ON i.id=s.indicator_id "
        "WHERE i.code=? ORDER BY t.timestamp", con, params=(code,))
    con.close()
    idx = pd.to_datetime(df["ds"])
    if getattr(idx.dt, "tz", None) is not None:
        idx = idx.dt.tz_localize(None)
    return pd.Series(df["v"].values, index=idx).dropna()

def to_m(s):
    out = s.groupby(s.index.to_period("M")).mean()
    out.index = out.index.to_timestamp()
    return out

gold = to_m(load("IMF_GOLD"))
g6 = gold.shift(-6) / gold - 1
mom = (gold / gold.shift(12) - 1)
h = mom > 20
c = h.dropna().index.intersection(g6.dropna().index)
print(f"动量>20% 月数 {int(h.sum())}，可测 {int(h[c].sum())}")
if h[c].any():
    print(f"追高 6 月 {g6[c][h[c]].mean()*100:+.1f}% (n={int(h[c].sum())}) vs 其他 {g6[c][~h[c]].mean()*100:+.1f}%")
# 金价从峰值回撤
peak = gold.max()
print(f"峰值 {peak:.0f} @ {gold.idxmax().date()}，当前 {gold.iloc[-1]:.0f}，回撤 {(gold.iloc[-1]/peak-1)*100:.1f}%")
