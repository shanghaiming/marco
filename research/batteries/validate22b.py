"""22b 稳健性：剔 2014-15 牛市 / 分期 / 多空组合。"""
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
    out = s.groupby(s.index.to_period("M")).last()
    out.index = out.index.to_timestamp()
    return out

m1, m2 = to_m(load("CN_M1_YOY")), to_m(load("CN_M2_YOY"))
sh = to_m(load("CN_SHCOMP"))
sc = (m1 - m2).dropna()
sh12 = sh.shift(-12) / sh - 1

def stat(mask, label, idx=None):
    idx = sc.index if idx is None else idx
    h = sc.loc[idx]
    m = mask.loc[idx].fillna(False)
    c = h.index.intersection(sh12.dropna().index)
    mm = m.reindex(c).fillna(False)
    if mm.any():
        r = sh12[c][mm]
        print(f"    {label:28s}: 均值 {r.mean()*100:+6.1f}% 中位 {r.median()*100:+6.1f}% (n={len(r)})")

frozen = sc < -5
pos = sc > 0
print("== 全样本 ==")
stat(frozen, "深冻 <−5")
stat(pos, "正区 >0")
print("== 剔除 2014-01 ~ 2016-06（牛市段）==")
keep = sc.loc[~sc.index.to_period("M").astype(str).isin(
    pd.period_range("2014-01", "2016-06", freq="M").astype(str))].index
stat(frozen, "深冻（剔牛市段）", keep)
stat(pos, "正区（剔牛市段）", keep)
print("== 分期 ==")
for a, b in (("2008", "2015-12"), ("2016", "2025-12")):
    idx = sc.loc[a:b].index
    print(f"  -- {a}~{b} --")
    stat(frozen, "深冻", idx)
    stat(pos, "正区", idx)
print("== 深冻剔除 2024-09 后（政策转向暴利月）==")
keep2 = sc.loc[:].index
stat(frozen & ~sc.index.isin(pd.date_range("2024-09", "2025-01", freq="MS")), "深冻剔 2024-09~2025-01", keep2)
print("\nDONE")
