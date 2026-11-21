"""检验 57：饲料成本腿（豆粕/玉米）——养殖利润链 = 猪价 ÷ 饲料价。

v53 立了猪周期（CPI 食品之王），但没有成本分母：亏损深度才决定
能繁去化速度。发改委官方口径猪粮比 = 生猪价（元/kg）÷ 玉米价
（元/kg），预警线 5:1（黄色 <5.5、红色 <5 大体沿此带）。
数据：CN_SOYBMEAL_CLOSE / CN_CORN_CLOSE（2010-01 起日频）×
CN_HOG_SPOT（2015-01 起周频）。
A. 饲料体制：豆粕/玉米年代分布与比价（蛋白 vs 能量）。
B. 猪粮比体制：盈亏区年代、深度亏损段与去化兑现。
C. 猪粮比 <5（深度亏损）→ 12 月后猪价/CPI 前瞻（去化兑现时钟）。
D. 豆粕 vs 猪价（成本推 vs 供给推）、vs CPI；玉米政策市检验。
E. 半样本 + 极端事件（2018 非瘟、2021 崩盘、2023-26 磨底）。
F. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate57.py
"""
import sqlite3
import warnings

import pandas as pd

warnings.filterwarnings("ignore")
DB = "/home/muller/git/marco/backend/dev.db"


def load(code) -> pd.Series:
    con = sqlite3.connect(DB)
    df = pd.read_sql(
        """SELECT t.timestamp, t.value FROM time_series t
        JOIN series_metadata s ON t.series_id=s.id JOIN indicator i ON s.indicator_id=i.id
        WHERE i.code=? ORDER BY t.timestamp""", con, params=(code,))
    con.close()
    s = pd.Series(df["value"].astype(float).values,
                  index=pd.to_datetime(df["timestamp"], utc=True).dt.tz_convert(None))
    return s[~s.index.duplicated(keep="last")]


def monthly(code) -> pd.Series:
    s = load(code)
    s.index = s.index.to_period("M").to_timestamp("M")
    return s[~s.index.duplicated(keep="last")]


meal = monthly("CN_SOYBMEAL_CLOSE")
corn = monthly("CN_CORN_CLOSE")
hog = monthly("CN_HOG_SPOT")
cpi = monthly("CN_CPI_YOY")
sh = load("CN_SHCOMP").resample("ME").last()

print()
print("=" * 72)
print("A. 饲料体制（月频 2010+）")
print("=" * 72)
for name, s in (("豆粕", meal), ("玉米", corn)):
    print(f"{name}: n={len(s)} 月（{s.index.min().date()}→{s.index.max().date()}）"
          f" | 中位 {s.median():.0f} | 区间 [{s.min():.0f}, {s.max():.0f}]（{s.idxmax().date()} 见顶）")
    for y, g in s.groupby(s.index.year):
        if y in (2012, 2015, 2018, 2020, 2022, 2024, 2026) and len(g) >= 10:
            print(f"    {y}: 均值 {g.mean():.0f}")
ratio = (meal / corn)
print(f"豆粕/玉米比价：当前 {ratio.iloc[-1]:.2f} | 中位 {ratio.median():.2f} | "
      f"区间 [{ratio.min():.2f}, {ratio.max():.2f}] | 60 月分位 "
      f"{ratio.rolling(60).apply(lambda x: float((x[:-1] < x[-1]).mean()), raw=True).iloc[-1]:.0%}")

print()
print("=" * 72)
print("B. 猪粮比体制（猪价 ÷ 玉米价，元/kg 口径，2015+）")
print("=" * 72)
pg = (hog / (corn / 1000.0)).dropna()
print(f"n={len(pg)} 月（{pg.index.min().date()}→{pg.index.max().date()}）| 中位 {pg.median():.2f}")
print(f"极值：低 {pg.min():.2f}（{pg.idxmin().date()}）| 高 {pg.max():.2f}（{pg.idxmax().date()}）")
print(f"官方带：>8 盈利丰厚 | 6-8 正常 | 5-6 黄色预警 | <5 红色亏损")
for lab, m in (("红色 <5", pg < 5), ("黄色 5-6", (pg >= 5) & (pg < 6)),
               ("正常 6-8", (pg >= 6) & (pg < 8)), ("丰厚 >8", pg >= 8)):
    if m.sum():
        print(f"  {lab:8s}: {m.sum():3d} 月（{m.mean():.0%} 样本）")
pgs = pg.groupby(pg.index.year).mean()
print("年代均值:", " ".join(f"{y}:{v:.1f}" for y, v in pgs.items()))

print()
print("=" * 72)
print("C. 猪粮比深度亏损（<5）→ 12 月后猪价（去化兑现时钟）")
print("=" * 72)
hog12 = hog.shift(-12) / hog - 1
bb = pd.concat([pg, hog12], axis=1, keys=["pg", "hog12"]).dropna()
print(f"可评 n={len(bb)}（{bb.index.min().date()}→{bb.index.max().date()}）")
for name, m in (("红色 <5", bb["pg"] < 5), ("黄色 5-6", (bb["pg"] >= 5) & (bb["pg"] < 6)),
                ("正常 6-8", (bb["pg"] >= 6) & (bb["pg"] < 8)), ("丰厚 >8", bb["pg"] >= 8)):
    if m.sum():
        print(f"  {name:8s} n={m.sum():3d}: 猪价 12 月后 {bb.loc[m, 'hog12'].median():+6.1%} | "
              f"正负 {int((bb.loc[m, 'hog12'] > 0).sum())}/{m.sum()}")
cpi12 = cpi.shift(-12)
bc = pd.concat([pg, cpi12], axis=1, keys=["pg", "cpi12"]).dropna()
m = bc["pg"] < 5
if m.sum():
    print(f"  红色 <5 → CPI 12 月后 {bc.loc[m, 'cpi12'].median():+.1f}%（n={m.sum()}）vs 其余 {bc.loc[~m, 'cpi12'].median():+.1f}%")

print()
print("=" * 72)
print("D. 机制：成本推 vs 供给推")
print("=" * 72)
print(f"豆粕 12 月涨幅 vs 猪价 12 月涨幅 ρ={meal.pct_change(12).corr(hog.pct_change(12), method='spearman'):+.2f}")
print(f"玉米 12 月涨幅 vs 猪价 12 月涨幅 ρ={corn.pct_change(12).corr(hog.pct_change(12), method='spearman'):+.2f}")
print(f"豆粕 vs 玉米 12 月涨幅 ρ={meal.pct_change(12).corr(corn.pct_change(12), method='spearman'):+.2f}（共同成本冲击）")
print(f"猪粮比 vs 猪价同期 ρ={pg.corr(hog, method='spearman'):+.2f}（分子主导？）")
print(f"猪粮比 vs 玉米同期 ρ={pg.corr(corn, method='spearman'):+.2f}（分母贡献）")

print()
print("=" * 72)
print("E. 半样本 + 极端事件")
print("=" * 72)
mid = bb.index[len(bb) // 2]
for lab, sub in (("前半", bb[bb.index < mid]), ("后半", bb[bb.index >= mid])):
    m = sub["pg"] < 5
    if m.sum():
        print(f"  {lab} 红色 <5: n={m.sum():3d}: 猪价 12 月后 {sub.loc[m, 'hog12'].median():+6.1%}")
print("深度亏损连续段（<5.5，间隔 >3 月分组）:")
deep = pg[pg < 5.5]
if len(deep):
    grp = (deep.index.to_series().diff() > pd.Timedelta(days=100)).cumsum()
    for g, sub in deep.groupby(grp):
        print(f"  {sub.index[0].date()}~{sub.index[-1].date()} n={len(sub)}: 均值 {sub.mean():.2f}")

print()
print("=" * 72)
print("F. 当前画像")
print("=" * 72)
print(f"最新（{pg.index[-1].date()} 猪价月）：猪粮比 {pg.iloc[-1]:.2f}")
print(f"  猪价 {hog.iloc[-1]:.2f} 元/kg ÷ 玉米 {corn.iloc[-1]:.0f} 元/吨（= {corn.iloc[-1]/1000:.2f} 元/kg）")
print(f"  豆粕 {meal.iloc[-1]:.0f} 元/吨 | 豆粕/玉米 {ratio.iloc[-1]:.2f}（{ratio.rolling(60).apply(lambda x: float((x[:-1] < x[-1]).mean()), raw=True).iloc[-1]:.0%} 分位）")
pg_pct = pg.rolling(60).apply(lambda x: float((x[:-1] < x[-1]).mean()), raw=True)
print(f"  猪粮比 60 月分位 {pg_pct.iloc[-1]:.0%} | 12 月变化 {pg.iloc[-1]-pg.iloc[-13]:+.2f}")
