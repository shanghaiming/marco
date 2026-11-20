"""长样本检验 21.0 —— v21 衰退深度/长度族（进入时刻的定性预测）。
11 段衰退 episodes：入场特征 → 深度（失业率升幅 / IP 回撤）与长度。
小样本用 Spearman 秩相关，诚实标注。
"""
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


print("=" * 72)
print("长样本检验 21.0 —— v21 衰退深度/长度族（入场时刻定性）")
print("=" * 72)

rec = to_m(load("USREC"))
unrate = to_m(load("UNRATE"))
indpro = to_m(load("INDPRO"))
s2 = to_m(load("US_2Y10Y_SPREAD"))
fed = to_m(load("FEDFUNDS"))
core = load("CPILFESL")
core_m = to_m(core)
core_yoy = core_m / core_m.shift(12) * 100 - 100
icsa = to_m(load("ICSA"))
hhnw = load("HH_NET_WORTH")
hhnw_q = hhnw.groupby(hhnw.index.to_period("Q")).last()
hhnw_q.index = hhnw_q.index.to_timestamp()
nw4q = hhnw_q / hhnw_q.shift(4) * 100 - 100
baa = None
try:
    baa = to_m(load("BAA10Y"))
except Exception:
    pass

# ---- 识别衰退 episodes（USREC 连续块）----
rec = rec.dropna()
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
print(f"\n[0] 识别衰退 episodes: {len(eps)} 段")
for a, b in eps:
    print(f"    {a.date()} → {b.date()}  ({(b.year - a.year) * 12 + b.month - a.month + 1} 月)")

# ---- 每段结果：长度 / 失业率升幅 / IP 回撤 ----
rows = []
for a, b in eps:
    post = unrate.loc[a: b + pd.DateOffset(months=15)]
    pre_u = unrate.loc[:a].iloc[-4:].min()
    u_rise = post.max() - pre_u
    ip_pre = indpro.loc[:a].iloc[-7:].max()
    ip_post = indpro.loc[a: b + pd.DateOffset(months=8)]
    dd = (ip_post.min() / ip_pre - 1) * 100
    length = (b.year - a.year) * 12 + b.month - a.month + 1
    rows.append({"entry": a, "end": b, "len": length, "u_rise": u_rise, "ip_dd": dd})
E = pd.DataFrame(rows).set_index("entry")
print("\n[1] 各段深度结果")
print(E.round(1).to_string())
med_u = E["u_rise"].median()
E["deep"] = E["u_rise"] > med_u
print(f"    中位失业率升幅 {med_u:.1f}pp；deep=升幅>中位")

# ---- 入场特征 ----
def feat_at_entry(f: pd.Series, a, agg="at", months=24):
    """entry 月或 entry 前 N 月窗口聚合。"""
    if len(f) == 0:
        return np.nan
    win = f.loc[:a].dropna().iloc[-months:]
    if len(win) == 0:
        return np.nan
    if agg == "at":
        return f.asof(a)
    if agg == "min":
        return win.min()
    if agg == "max":
        return win.max()
    return f.asof(a)


E["curve_min24"] = [feat_at_entry(s2, a, "min") for a in E.index]
E["fed_at"] = [feat_at_entry(fed, a, "at") for a in E.index]
E["real_rate"] = [feat_at_entry(fed, a) - feat_at_entry(core_yoy, a) for a in E.index]
E["claims3m"] = [(lambda w: (w.iloc[-1] / w.iloc[-4] - 1) * 100 if len(w) >= 4 else np.nan)(icsa.loc[:a].dropna().iloc[-4:]) for a in E.index]
E["nw4q"] = [nw4q.asof(a) if nw4q.index[0] <= a else np.nan for a in E.index]
if baa is not None and len(baa):
    E["baa_at"] = [feat_at_entry(baa, a, "at") for a in E.index]

print("\n[2] 入场特征矩阵")
show_cols = [c for c in ["len", "u_rise", "ip_dd", "curve_min24", "fed_at", "real_rate", "claims3m", "nw4q", "baa_at"] if c in E]
print(E[show_cols].round(2).to_string())

# ---- Spearman 秩相关（小样本主口径）----
print("\n[3] 特征 → 深度/长度 Spearman 秩相关（n 见每行）")
for fcol in ["curve_min24", "fed_at", "real_rate", "claims3m", "nw4q"] + (["baa_at"] if "baa_at" in E else []):
    for tgt in ["u_rise", "len", "ip_dd"]:
        sub = E[[fcol, tgt]].dropna()
        if len(sub) >= 5:
            rho = sub[fcol].corr(sub[tgt], method="spearman")
            print(f"    {fcol:12s} → {tgt:6s} ρ={rho:+.2f} (n={len(sub)})")

# ---- 分组对照（deep vs mild）----
print("\n[4] deep（失业率升幅>中位） vs mild 入场特征对照")
for fcol in ["curve_min24", "fed_at", "real_rate", "claims3m", "nw4q"] + (["baa_at"] if "baa_at" in E else []):
    g = E.groupby("deep")[fcol].mean()
    if g.notna().all():
        print(f"    {fcol:12s}: deep {g[True]:+8.2f} vs mild {g[False]:+8.2f}")

# ---- 长度二分：>10 月 vs ≤10 月 ----
E["long_rec"] = E["len"] > 10
print("\n[5] 长衰退（>10 月） vs 短衰退入场特征对照")
for fcol in ["curve_min24", "fed_at", "real_rate", "claims3m", "nw4q"] + (["baa_at"] if "baa_at" in E else []):
    g = E.groupby("long_rec")[fcol].mean()
    if g.notna().all():
        print(f"    {fcol:12s}: 长 {g[True]:+8.2f} vs 短 {g[False]:+8.2f}")

print("\nDONE")
