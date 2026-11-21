"""检验 58：中国实际利率（中债 10Y − CPI 同比）——现金的真实回报。

v40 立了美国实际利率×金价（同期负相关 2022+ −0.81、前瞻正号）；
中国版完全缺席。Fisher 简化：实际利率 ≈ 名义 10Y − CPI 同比。
数据（全在库，零新数据）：CN_YIELD_10Y（2002+ 6215 日）×
CN_CPI_YOY（1995+ 月频）。
A. 体制：年代分布——负利率时代（通胀税）vs 高正利率时代（现金为王）。
B. 实际利率分位 → 上证/沪金/70 城房价前瞻。
C. 机制：vs 沪金 12 月涨幅（v40 中国版）、vs M1（存款搬家）、
   vs 10Y−2Y、vs CPI 自身。
D. 半样本 + 极端事件（2007-08 负利率泡沫、2011 通胀税顶、
   2015 通缩高实际利率、2020-21 负利率、2024-26 正区间）。
E. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate58.py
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


y10 = monthly("CN_YIELD_10Y")
cpi = monthly("CN_CPI_YOY")
real = (y10 - cpi).dropna()
sh = load("CN_SHCOMP").resample("ME").last()
gold = monthly("CN_GOLD_CLOSE")
m1 = monthly("CN_M1_YOY")
hp = monthly("CN_HOUSE_PRICE_1C")
shR = sh.pct_change(12)
goldR = gold.pct_change(12)

print()
print("=" * 72)
print("A. 实际利率体制（10Y 名义 − CPI 同比，pp）")
print("=" * 72)
print(f"样本 n={len(real)} 月（{real.index.min().date()}→{real.index.max().date()}）")
print(f"中位 {real.median():+.2f} | 均值 {real.mean():+.2f} | 极值 [{real.min():+.2f}（{real.idxmin().date()}）, {real.max():+.2f}（{real.idxmax().date()}）]")
for lab, m in (("深负 <-1", real < -1), ("负 -1~0", (real >= -1) & (real < 0)),
               ("正 0~1", (real >= 0) & (real < 1)), ("高正 >1", real >= 1)):
    print(f"  {lab:8s}: {m.sum():3d} 月（{m.mean():.0%}）")
print("年代均值:", " ".join(f"{y}:{g.mean():+.2f}" for y, g in real.groupby(real.index.year) if len(g) >= 8))

print()
print("=" * 72)
print("B. 实际利率水平 → 上证/沪金 12 月同期与前瞻")
print("=" * 72)
sh12 = sh.shift(-12) / sh - 1
gold12 = gold.shift(-12) / gold - 1
bb = pd.concat([real, sh12, gold12], axis=1, keys=["r", "sh12", "g12"]).dropna()
print(f"可评 n={len(bb)}（{bb.index.min().date()}→{bb.index.max().date()}）")
for lab, m in (("深负 <-1", bb["r"] < -1), ("负 -1~0", (bb["r"] >= -1) & (bb["r"] < 0)),
               ("正 0~1", (bb["r"] >= 0) & (bb["r"] < 1)), ("高正 >1", bb["r"] >= 1)):
    if m.sum():
        print(f"  {lab:8s} n={m.sum():3d}: 上证 12月 {bb.loc[m, 'sh12'].median():+6.1%} | 沪金 12月 {bb.loc[m, 'g12'].median():+6.1%}")
# 分位口径 + 半样本
rp = real.rolling(60, min_periods=48).apply(lambda x: float((x[:-1] < x[-1]).mean()), raw=True)
bq = pd.concat([rp, sh12], axis=1, keys=["p", "sh12"]).dropna()
for name, m in (("<20%", bq["p"] < 0.2), (">80%", bq["p"] > 0.8)):
    if m.sum():
        print(f"  分位{name}: n={m.sum():3d}: 上证 12月 {bq.loc[m, 'sh12'].median():+6.1%}")
mid = bq.index[len(bq) // 2]
for lab, sub in (("前半", bq[bq.index < mid]), ("后半", bq[bq.index >= mid])):
    for name, m in (("<20%", sub["p"] < 0.2), (">80%", sub["p"] > 0.8)):
        if m.sum():
            print(f"  {lab} 分位{name}: n={m.sum():3d}: 上证 12月 {sub.loc[m, 'sh12'].median():+6.1%}")

print()
print("=" * 72)
print("C. 机制")
print("=" * 72)
print(f"实际利率 vs 沪金 12 月涨幅（同期）ρ={real.corr(goldR, method='spearman'):+.2f}（v40 美国版 2022+ 为 −0.81）")
print(f"实际利率 vs 上证同期 12 月 ρ={real.corr(shR, method='spearman'):+.2f}")
print(f"实际利率 vs M1 同比 ρ={real.corr(m1, method='spearman'):+.2f}（存款搬家通道）")
print(f"实际利率 vs 70 城房价同比 ρ={real.corr(hp, method='spearman'):+.2f}（购房实际成本）")
r12 = real.diff(12)
print(f"实际利率 12 月变化 vs 上证 12 月 ρ={r12.corr(shR, method='spearman'):+.2f}（方向比水平？）")
print(f"实际利率 12 月变化 vs 沪金 12 月 ρ={r12.corr(goldR, method='spearman'):+.2f}")

print()
print("=" * 72)
print("D. 极端事件")
print("=" * 72)
for d0, d1, lab in (("2007-01-01", "2008-06-30", "2007-08 负利率泡沫"),
                    ("2010-10-01", "2012-06-30", "2011 通胀税顶"),
                    ("2015-01-01", "2016-09-30", "2015-16 通缩高正"),
                    ("2019-10-01", "2021-12-31", "2020-21 负利率"),
                    ("2023-01-01", "2026-11-30", "2023-26 正区间")):
    seg = real[d0:d1]
    if len(seg):
        print(f"  {lab}: 均值 {seg.mean():+.2f} | 区间 [{seg.min():+.2f}, {seg.max():+.2f}]")

print()
print("=" * 72)
print("E. 当前画像")
print("=" * 72)
print(f"最新（{real.index[-1].date()}）：10Y {y10.iloc[-1]:.2f}% − CPI {cpi.iloc[-1]:+.1f}% = 实际 {real.iloc[-1]:+.2f}pp")
print(f"滚动 60 月分位 {rp.iloc[-1]:.0%} | 12 月变化 {r12.iloc[-1]:+.2f}pp")
print(f"2026 均值 {real[real.index.year == 2026].mean():+.2f} vs 2015-19 均值 {real['2015':'2019'].mean():+.2f} vs 2003-13 均值 {real['2003':'2013'].mean():+.2f}")
