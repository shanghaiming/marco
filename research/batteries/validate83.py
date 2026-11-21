"""检验 83：财政赤字族——r vs g 与财政主导（零新数据）。

US_DEBT_GDP（联邦债务/GDP，1966+ 242 季）、INTEREST_BURDEN
（利息支出/GDP，1947+ 319 季）、FED_DEFICIT/FED_RECEIPTS_M/
FED_OUTLAYS_M（1947+）、GDP/GS10。理论位：MMT vs 财政主导
之辩的数据面；Blanchard（2019）r<g 时赤字无滚动成本——本族
史检 r-g 条件与债务动态；利息负担 = 财政可持续核心计；对市
场传导：国库供给（v78 TGA）、期限溢价（曲线族）、黄金结构
性买盘（v40）。
A. 体制：债务/GDP 80 年（二战峰 → 1974 谷 → 2026 超二战峰？）
   + 利息负担年代 + r-g 差年代。
B. r vs g 史检（Blanchard 条件）：r<g vs r>g 时代的债务/GDP
   动态；滚雪球算术验证。
C. 利息负担 → 标普前瞻 + 半样本（>3% = 挤出警报带）。
D. 赤字脉冲：赤字/GDP 4 季滚动 → 标普前瞻；顺/反周期检验。
E. 机制：赤字 vs 曲线斜率（供给挤压）；vs 黄金（财政主导计）；
   vs 产出缺口（凯恩斯式反周期还是常态化）。
F. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate83.py
"""
import sqlite3
import warnings

import pandas as pd

warnings.filterwarnings("ignore")
DB = "/home/muller/git/marco/backend/dev.db"


def load(code, how="ME", q=False) -> pd.Series:
    con = sqlite3.connect(DB)
    df = pd.read_sql(
        """SELECT t.timestamp, t.value FROM time_series t
        JOIN series_metadata s ON t.series_id=s.id JOIN indicator i ON s.indicator_id=i.id
        WHERE i.code=? ORDER BY t.timestamp""", con, params=(code,))
    con.close()
    ts = pd.to_datetime(df["timestamp"], utc=True)
    if isinstance(ts, pd.Series):
        ts = pd.DatetimeIndex(ts)
    s = pd.Series(df["value"].astype(float).values, index=ts.tz_convert(None)).dropna()
    rule = "QE" if q else "ME"
    s = s.resample(rule).last() if how == "last" else s.resample(rule).mean()
    if q:
        s.index = s.index.to_period("Q").to_timestamp("Q")
    else:
        s.index = s.index.to_period("M").to_timestamp("M")
    return s[~s.index.duplicated(keep="last")]


debt = load("US_DEBT_GDP", q=True)            # 债务/GDP %
ib = load("INTEREST_BURDEN", q=True)           # 利息/GDP %
defs = load("FED_DEFICIT", q=True)             # 赤字（支出−收入，年化 $B）
gdp = load("GDP", q=True)                      # 名义 GDP（年化 $B）
gs10 = load("GS10", q=True)
gold = load("IMF_GOLD", q=True)
spxM = load("US_SPX", how="last")
spx = spxM.resample("QE").last()
spx.index = spx.index.to_period("Q").to_timestamp("Q")
spx = spx[~spx.index.duplicated(keep="last")]
spxF4 = spx.shift(-4) / spx - 1                # 4 季前瞻

gY = gdp.pct_change(4) * 100                   # 名义 GDP YoY（= g）
rg = (gs10 - gY).dropna()                      # r − g
defR = (-defs / gdp * 100).dropna()            # 赤字/GDP %（源序列为负 = 赤字，翻正）

print()
print("=" * 72)
print("A. 体制：80 年债务/利息/r-g（季频）")
print("=" * 72)
print(f"债务/GDP n={len(debt)}（{debt.index.min().date()}→{debt.index.max().date()}）；"
      f"峰 {debt.max():.0f}%（{debt.idxmax().date()}）| 谷 {debt.min():.0f}%（{debt.idxmin().date()}）| 当前 {debt.iloc[-1]:.0f}%")
print(f"利息负担 n={len(ib)}；峰 {ib.max():.2f}%（{ib.idxmax().date()}）| 90s 谷 {ib['1990':'1999'].min():.2f}% | 当前 {ib.iloc[-1]:.2f}%")
print("债务/GDP 年代:", " ".join(f"{y}s:{debt[(debt.index.year >= y) & (debt.index.year < y + 10)].mean():.0f}%"
                                  for y in range(1966, 2026, 10)))
print("利息负担年代:", " ".join(f"{y}s:{ib[(ib.index.year >= y) & (ib.index.year < y + 10)].mean():.2f}%"
                                 for y in range(1950, 2026, 10)))
print("r−g 年代（GS10 − 名义 GDP YoY, pp）:", " ".join(
    f"{y}s:{rg[(rg.index.year >= y) & (rg.index.year < y + 10)].mean():+.1f}"
    for y in range(1954, 2026, 10)))
print(f"当前：债务 {debt.iloc[-1]:.0f}% | 利息负担 {ib.iloc[-1]:.2f}% | r−g {rg.iloc[-1]:+.1f}pp | 赤字/GDP {defR.iloc[-1]:.1f}%")

print()
print("=" * 72)
print("B. r vs g 史检（Blanchard 条件与滚雪球）")
print("=" * 72)
jb = pd.concat([rg, debt.diff(4)], axis=1, keys=["r", "d"]).dropna()
for lab, m in (("r<g（增长消化）", jb["r"] < 0), ("r>g（滚雪球）", jb["r"] >= 0)):
    if m.sum():
        print(f"  {lab:14s} n={m.sum():3d} 季: 债务/GDP 年变动中位 {jb.loc[m, 'd'].median():+.2f}pp | 债务升占比 {jb.loc[m, 'd'].gt(0).mean():.0%}")
# r>g 且赤字 >0（双滚雪球）
jc = pd.concat([rg, defR, debt.diff(4)], axis=1, keys=["r", "f", "d"]).dropna()
m2 = (jc["r"] >= 0) & (jc["f"] > 0)
if m2.sum():
    print(f"  r>g 且赤字（真滚雪球）n={m2.sum():3d}: 债务年变动 {jc.loc[m2, 'd'].median():+.2f}pp")
m3 = (jc["r"] < 0) & (jc["f"] > 0)
if m3.sum():
    print(f"  r<g 且赤字（增长消化）n={m3.sum():3d}: 债务年变动 {jc.loc[m3, 'd'].median():+.2f}pp")

print()
print("=" * 72)
print("C. 利息负担 → 标普 4 季前瞻 + 半样本")
print("=" * 72)
je = pd.concat([ib, spxF4], axis=1, keys=["v", "f"]).dropna()
print(f"可评 n={len(je)}（{je.index.min().date()}→{je.index.max().date()}）")
for lab, m in (">3% 挤出警报", je["v"] > 3), ("2–3% 偏高", (je["v"] > 2) & (je["v"] <= 3)), \
              ("1.5–2", (je["v"] > 1.5) & (je["v"] <= 2)), ("<1.5% 低负担", je["v"] <= 1.5):
    if m.sum():
        print(f"  {lab:10s} n={m.sum():3d}: 标普 4 季 {je.loc[m, 'f'].median():+6.1%} | 正比例 {je.loc[m, 'f'].gt(0).mean():.0%}")
mid = je.index[len(je) // 2]
for lab, sub in (("前半", je[je.index < mid]), ("后半", je[je.index >= mid])):
    for name, m in (("高负担 >3%", sub["v"] > 3), ("低 <1.5%", sub["v"] <= 1.5)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 标普 {sub.loc[m, 'f'].median():+6.1%}/{sub.loc[m, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("D. 赤字脉冲 → 标普前瞻；顺/反周期")
print("=" * 72)
jd = pd.concat([defR, spxF4], axis=1, keys=["v", "f"]).dropna()
for lab, m in ((">8% 战争级赤字", jd["v"] > 8), ("4–8% 扩张", (jd["v"] > 4) & (jd["v"] <= 8)),
              ("2–4% 常态", (jd["v"] > 2) & (jd["v"] <= 4)), ("<2% 收敛", jd["v"] <= 2)):
    if m.sum():
        print(f"  {lab:12s} n={m.sum():3d}: 标普 4 季 {jd.loc[m, 'f'].median():+6.1%}/{jd.loc[m, 'f'].gt(0).mean():.0%}")
midd = jd.index[len(jd) // 2]
for lab, sub in (("前半", jd[jd.index < midd]), ("后半", jd[jd.index >= midd])):
    m = sub["v"] > 8
    if m.sum():
        print(f"  {lab} 战争级: n={m.sum():3d}: 标普 {sub.loc[m, 'f'].median():+6.1%}/{sub.loc[m, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("E. 机制：曲线/黄金/产出缺口")
print("=" * 72)
curve = load("US_2Y10Y_SPREAD", q=True)
jcr = pd.concat([defR, curve], axis=1).dropna()
print(f"  赤字/GDP vs 2s10s ρ={jcr.iloc[:,0].corr(jcr.iloc[:,1], method='spearman'):+.2f}（n={len(jcr)}，供给挤压期限溢价）")
g4 = gold.pct_change(4) * 100
jg = pd.concat([defR, g4], axis=1).dropna()
print(f"  赤字/GDP vs 金价 4 季动量 ρ={jg.iloc[:,0].corr(jg.iloc[:,1], method='spearman'):+.2f}（n={len(jg)}，财政主导计）")
og = load("OUTPUT_GAP", q=True)
jo = pd.concat([defR, og], axis=1).dropna()
print(f"  赤字/GDP vs 产出缺口 ρ={jo.iloc[:,0].corr(jo.iloc[:,1], method='spearman'):+.2f}（n={len(jo)}，"
      f"负=凯恩斯反周期，零/正=常态化）")
jib = pd.concat([ib, gs10], axis=1).dropna()
print(f"  利息负担 vs GS10 ρ={jib.iloc[:,0].corr(jib.iloc[:,1], method='spearman'):+.2f}（利率的财政后果）")

print()
print("=" * 72)
print("F. 当前画像")
print("=" * 72)
print(f"债务/GDP {debt.iloc[-1]:.0f}%（二战峰 1946 119% 对照）| 利息负担 {ib.iloc[-1]:.2f}%（90s 峰 {ib.max():.2f}% "
      f"对照，2022 低谷后回升 {ib.iloc[-1] - ib['2020':'2021'].min():+.2f}pp）| 赤字/GDP {defR.iloc[-1]:.1f}% | "
      f"r−g {rg.iloc[-1]:+.1f}pp | GS10 {gs10.iloc[-1]:.2f}% vs 名义增长 {gY.iloc[-1]:.1f}%")
print(f"金价 4 季 {g4.iloc[-1]:+.1f}% | 标普 4 季已实现 {spxF4.iloc[-5]:+.1%}")
