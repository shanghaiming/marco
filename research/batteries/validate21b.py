"""检验 21.0b —— v21 深度族第二版：剔 2020 外生点 + 全样本特征。"""
import sqlite3

import numpy as np
import pandas as pd

DB = "/home/muller/git/marco/backend/dev.db"


def load(code: str) -> pd.Series:
    con = sqlite3.connect(DB)
    df = pd.read_sql_query(
        """
        SELECT t.timestamp AS ds, CAST(t.value AS REAL) AS v
        FROM time_series t
        JOIN series_metadata s ON s.id = t.series_id
        JOIN indicator i ON i.id = s.indicator_id
        WHERE i.code = ?
        ORDER BY t.timestamp
        """,
        con, params=(code,),
    )
    con.close()
    idx = pd.to_datetime(df["ds"])
    if getattr(idx.dt, "tz", None) is not None:
        idx = idx.dt.tz_localize(None)
    return pd.Series(df["v"].values, index=idx).dropna()


def to_m(s: pd.Series) -> pd.Series:
    out = s.groupby(s.index.to_period("M")).mean()
    out.index = out.index.to_timestamp()
    return out


rec = to_m(load("USREC")).dropna()
unrate = to_m(load("UNRATE"))
indpro = to_m(load("INDPRO"))
s2 = to_m(load("US_2Y10Y_SPREAD"))
fed = to_m(load("FEDFUNDS"))
core_m = to_m(load("CPILFESL"))
core_yoy = core_m / core_m.shift(12) * 100 - 100
icsa = to_m(load("ICSA"))
hhnw = load("HH_NET_WORTH")
hhnw_q = hhnw.groupby(hhnw.index.to_period("Q")).last()
hhnw_q.index = hhnw_q.index.to_timestamp()
nw4q = hhnw_q / hhnw_q.shift(4) * 100 - 100

in_rec = rec > 0.5
eps = []
start = None
for i in range(len(in_rec)):
    if in_rec.iloc[i] and start is None:
        start = in_rec.index[i]
    if (not in_rec.iloc[i]) and start is not None:
        eps.append((start, in_rec.index[i - 1]))
        start = None
if start is not None:
    eps.append((start, in_rec.index[-1]))

rows = []
prev_end = None
for a, b in eps:
    post = unrate.loc[a: b + pd.DateOffset(months=15)]
    pre_u = unrate.loc[:a].iloc[-4:].min()
    u_rise = post.max() - pre_u if len(post) and not np.isnan(pre_u) else np.nan
    ip_pre = indpro.loc[:a].iloc[-7:].max()
    ip_pre_ok = pd.notna(ip_pre)
    ip_post = indpro.loc[a: b + pd.DateOffset(months=8)]
    dd = (ip_post.min() / ip_pre - 1) * 100 if ip_pre_ok and len(ip_post) else np.nan
    length = (b.year - a.year) * 12 + b.month - a.month + 1
    # 特征
    curve_min = s2.loc[a - pd.DateOffset(months=24): a].min() if len(s2.loc[:a]) else np.nan
    real = (fed.asof(a) - core_yoy.asof(a)) if len(fed.loc[:a]) and len(core_yoy.loc[:a]) else np.nan
    cl = icsa.loc[:a].dropna().iloc[-4:]
    claims3 = (cl.iloc[-1] / cl.iloc[0] - 1) * 100 if len(cl) >= 4 else np.nan
    nw = nw4q.asof(a) if nw4q.index[0] <= a else np.nan
    u_at = unrate.asof(a) if len(unrate.loc[:a]) else np.nan
    age = ((a.year - prev_end.year) * 12 + a.month - prev_end.month) if prev_end is not None else np.nan
    ip12 = indpro.asof(a) / indpro.loc[:a].dropna().iloc[-13] * 100 - 100 if len(indpro.loc[:a].dropna()) >= 13 else np.nan
    fed12 = (fed.asof(a) - fed.loc[:a].dropna().iloc[-13]) if len(fed.loc[:a].dropna()) >= 13 else np.nan
    rows.append(dict(entry=a, len=length, u_rise=u_rise, ip_dd=dd, curve=curve_min,
                     real=real, claims3=claims3, nw4q=nw, u_at=u_at, age=age,
                     ip12=ip12, fed12=fed12))
    prev_end = b

E = pd.DataFrame(rows).set_index("entry")
X = E.loc[E.index < "2020-01-01"]  # 剔除疫情外生点
print("== 剔除 2020 后的相关（Spearman） ==")
for f in ["curve", "real", "claims3", "nw4q", "u_at", "age", "ip12", "fed12"]:
    for t in ["u_rise", "len", "ip_dd"]:
        sub = X[[f, t]].dropna()
        if len(sub) >= 5:
            rho = sub[f].corr(sub[t], method="spearman")
            print(f"    {f:8s} → {t:6s} ρ={rho:+.2f} (n={len(sub)})")

print("\n== 各特征样本覆盖 ==")
print(E[[c for c in ["len", "u_rise", "ip_dd", "curve", "real", "claims3", "nw4q", "u_at", "age", "ip12", "fed12"]]].notna().sum().to_string())

print("\n== 关键 episode 特征明细（剔 2020 前 13 段里有特征的） ==")
cols = ["len", "u_rise", "ip_dd", "curve", "real", "nw4q", "u_at", "age", "ip12"]
print(E[cols].dropna(how="all").round(2).to_string())

print("\n== 二分对照（剔 2020）：deep=失业率升幅>中位 ==")
med = X["u_rise"].median()
X2 = X.copy()
X2["deep"] = X2["u_rise"] > med
X2["long"] = X2["len"] > 10
for f in ["curve", "real", "claims3", "nw4q", "u_at", "age", "ip12", "fed12"]:
    for gname in ["deep", "long"]:
        g = X2.groupby(gname)[f].mean()
        if g.notna().all() and len(X2[[f, gname]].dropna()) >= 6:
            print(f"    {f:8s} | {gname}: 是 {g[True]:+8.2f} vs 否 {g[False]:+8.2f}")

print("\nDONE")
