"""长样本检验 26.0 —— v26 黄金族：实际利率/美元/动量（2017-2026 一周期）。
诚实标注：单周期小样本，重点是"教科书关系何时失效"的体制转变量化。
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


gold = to_m(load("IMF_GOLD"))       # 2017-01+ 月度
real = to_m(load("DFII10"))         # 10Y 实际利率 2003+
dxy = to_m(load("BROAD_DOLLAR"))    # 2006+
g6 = gold.shift(-6) / gold - 1
g12 = gold.shift(-12) / gold - 1

print("=" * 72)
print("长样本检验 26.0 —— v26 黄金族（2017-2026，单周期诚实标注）")
print("=" * 72)
print(f"金 {gold.index[0].date()}~{gold.index[-1].date()} n={len(gold)}，当前 {gold.iloc[-1]:.0f}；"
      f"实际利率 {real.asof(gold.index[-1]):+.2f}%；美元 {dxy.asof(gold.index[-1]):.1f}")

# [1] 实际利率分档 → 此后 6 月黄金
j = pd.DataFrame({"g": g6, "r": real, "d": dxy}).dropna()
print(f"\n[1] 实际利率分档 → 此后 6 月黄金回报（n={len(j)}）")
for lo, hi, name in ((-99, -0.5, "<−0.5% 深负"), (-0.5, 0.5, "−0.5~0.5%"), (0.5, 1.5, "0.5~1.5%"), (1.5, 99, ">1.5% 高正")):
    m = (j["r"] > lo) & (j["r"] <= hi)
    if m.sum() >= 5:
        print(f"    {name:12s}: {j.loc[m, 'g'].mean()*100:+6.1f}% (n={int(m.sum())})")

# [2] 分期相关：金价与实际利率同期相关（教科书应为负）
print("\n[2] 金价（12m 回报）与实际利率分期相关")
g12r = (gold / gold.shift(12) - 1)
for a, b in (("2017", "2021-12"), ("2022", "2026-12")):
    sub = pd.DataFrame({"g": g12r, "r": real}).loc[a:b].dropna()
    print(f"    {a}~{b}: ρ={sub['g'].corr(sub['r']):+.2f} (n={len(sub)})，"
          f"r>1.5% 时 6 月金 {sub6_mean(a, b) if False else ''}", end="")
    jj = pd.DataFrame({"g": g6, "r": real}).loc[a:b].dropna()
    hh = jj[jj["r"] > 1.5]
    print(f"；高实际利率段 6 月金均值 {hh['g'].mean()*100:+.1f}% (n={len(hh)})" if len(hh) else "")

# [3] 滚动 24m 相关：失效时点
roll = g12r.rolling(24).corr(real)
print(f"\n[3] 金-实际利率滚动 24m 相关：{roll.index[24].date()} 起")
for t in ("2018-12", "2019-12", "2020-12", "2021-12", "2022-12", "2023-12", "2024-12", "2025-12", "2026-10"):
    ts = pd.Timestamp(t)
    if ts in roll.index:
        print(f"    {t}: {roll.asof(ts):+.2f}", end="")
print()

# [4] 美元 → 黄金
print(f"\n[4] 美元分位 → 此后 6 月黄金（n={len(j)}）")
q25, q75 = j["d"].quantile(0.25), j["d"].quantile(0.75)
for name, m in (("强美元 >75%", j["d"] > q75), ("中性", (j["d"] >= q25) & (j["d"] <= q75)), ("弱美元 <25%", j["d"] < q25)):
    if m.sum() >= 5:
        print(f"    {name:10s}: {j.loc[m, 'g'].mean()*100:+6.1f}% (n={int(m.sum())})")

# [5] 黄金动量追高
mom = (gold / gold.shift(12) - 1)
h5 = mom > 20
c5 = h5.dropna().index.intersection(g6.dropna().index)
if h5[c5].any():
    print(f"\n[5] 12m 动量 >20% 追高 → 此后 6 月 {g6[c5][h5[c5]].mean()*100:+.1f}% (n={int(h5[c5].sum())}) "
          f"vs 其他 {g6[c5][~h5[c5]].mean()*100:+.1f}%")
print(f"    当前 12m 动量 {mom.iloc[-1]*100:+.1f}%")

print("\nDONE")
