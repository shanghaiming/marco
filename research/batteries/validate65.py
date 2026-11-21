"""检验 65：增速悖论——GDP 与 A 股的分道扬镳（零新数据）。

中国 GDP 同比 2006+ 83 季：从 2007 峰 15% 单调降到 2026 的 5% 附近，
同期上证 6124 → 3500 一带。这是宏观因子研究绕不开的终极问题：
增长为什么不等于回报？
A. 体制：增速换挡年代（15%→10%→7%→5%）。
B. 悖论检验：GDP 水平/动量 → 上证 4 季前瞻（同期共动 ρ + 前瞻分组）。
C. 机制：GDP vs 用电（v55）/工业/PPI/社零（v64）/M2/房价——
   GDP 是哪些因子的和？股市为什么不在其中？
D. 换挡 episodes：破 10%（2012）/破 7%（2015）/破 6%（2020 疫情外）
   /5 时代（2023+）——换挡落地后的市场反应。
E. 半样本 + 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate65.py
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
    ts = pd.to_datetime(df["timestamp"], utc=True)
    if isinstance(ts, pd.Series):
        ts = pd.DatetimeIndex(ts)
    s = pd.Series(df["value"].astype(float).values, index=ts.tz_convert(None))
    return s[~s.index.duplicated(keep="last")]


gdp = load("CN_GDP_YOY")
gdp.index = gdp.index.to_period("Q").to_timestamp("Q")
gdp = gdp[~gdp.index.duplicated(keep="last")]
sh = load("CN_SHCOMP").resample("QE").last()
sh.index = sh.index.to_period("Q").to_timestamp("Q")
sh = sh[~sh.index.duplicated(keep="last")]

g4 = gdp.diff(4)  # 增速动能（同比的同比变化）
shQ = sh.pct_change(4)  # 上证同期 4 季
shF = sh.shift(-4) / sh - 1  # 上证前瞻 4 季（约 12 月）

print()
print("=" * 72)
print("A. 增速体制（GDP 同比，%，季频 2006+）")
print("=" * 72)
print(f"样本 n={len(gdp)} 季（{gdp.index.min().date()}→{gdp.index.max().date()}）")
print(f"中位 {gdp.median():.1f}% | 极值 [{gdp.min():.1f}（{gdp.idxmin().date()}）, {gdp.max():.1f}（{gdp.idxmax().date()}）] | 当前 {gdp.iloc[-1]:.1f}%")
print("年代均值:", " ".join(f"{y}:{g.mean():.1f}" for y, g in gdp.groupby(gdp.index.year) if len(g) >= 4))
for d0, d1, lab in (("2006-01-01", "2011-12-31", "双位数时代 2006-11"),
                    ("2012-01-01", "2015-12-31", "破 10 保 7.5 时代 2012-15"),
                    ("2016-01-01", "2019-12-31", "保 6 时代 2016-19"),
                    ("2020-01-01", "2022-12-31", "疫情缺口 2020-22"),
                    ("2023-01-01", "2026-12-31", "5 时代 2023-26")):
    seg = gdp[d0:d1]
    print(f"  {lab}: 均值 {seg.mean():.1f}% 区间 [{seg.min():.1f}, {seg.max():.1f}] n={len(seg)}")

print()
print("=" * 72)
print("B. 悖论检验：增长 ≠ 回报？")
print("=" * 72)
jj = pd.concat([gdp, shQ], axis=1, keys=["g", "sh"]).dropna()
print(f"同期共动：GDP 同比 vs 上证 4 季回报 ρ={jj['g'].corr(jj['sh'], method='spearman'):+.2f}（n={len(jj)} 季）")
bb = pd.concat([gdp, shF], axis=1, keys=["g", "f"]).dropna()
print(f"前瞻分组 n={len(bb)} 季（{bb.index.min().date()}→{bb.index.max().date()}）")
for lab, m in (("过热 >10%", bb["g"] > 10), ("高速 7~10%", (bb["g"] > 7) & (bb["g"] <= 10)),
               ("中速 5~7%", (bb["g"] > 5) & (bb["g"] <= 7)), ("低速 <5%", bb["g"] <= 5)):
    if m.sum():
        print(f"  {lab:9s} n={m.sum():3d}: 上证 4 季 {bb.loc[m,'f'].median():+6.1%} | 正比例 {bb.loc[m,'f'].gt(0).mean():.0%}")
mid = bb.index[len(bb) // 2]
for lab, sub in (("前半", bb[bb.index < mid]), ("后半", bb[bb.index >= mid])):
    for name, m in ((">10", sub["g"] > 10), ("5~7", (sub["g"] > 5) & (sub["g"] <= 7)), ("<5", sub["g"] <= 5)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 上证 {sub.loc[m,'f'].median():+6.1%}")
def qmap(code):
    s = load(code)
    s.index = s.index.to_period("Q").to_timestamp("Q")
    return s[~s.index.duplicated(keep="last")]


bm = pd.concat([g4, shF], axis=1, keys=["d", "f"]).dropna()
print(f"动能口径（4 季变化）n={len(bm)}：")
for lab, m in (("恶化 <-1pp", bm["d"] < -1), ("平稳 -1~+1pp", (bm["d"] >= -1) & (bm["d"] <= 1)), ("改善 >+1pp", bm["d"] > 1)):
    if m.sum():
        print(f"  {lab:11s} n={m.sum():3d}: 上证 4 季 {bm.loc[m,'f'].median():+6.1%} | 正比例 {bm.loc[m,'f'].gt(0).mean():.0%}")
bmid = bm.index[len(bm) // 2]
for lab, sub in (("前半", bm[bm.index < bmid]), ("后半", bm[bm.index >= bmid])):
    for name, m in (("恶化<-1", sub["d"] < -1), ("改善>+1", sub["d"] > 1)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 上证 {sub.loc[m,'f'].median():+6.1%} | 正比例 {sub.loc[m,'f'].gt(0).mean():.0%}")
# 加速的紧缩通道（GDP 加速 → CPI？利率？）
cpiq = qmap("CN_CPI_YOY")
polq = qmap("CN_POLICY_RATE_1Y")
polF4 = polq.shift(-4) - polq
ch = pd.concat([g4, cpiq.shift(-4) - cpiq, polF4], axis=1, keys=["d", "cpi", "pol"]).dropna()
acc, dec = ch["d"] > 1, ch["d"] < -1
print(f"加速通道（GDP 动能 >+1pp，n={acc.sum()}）：后 4 季 CPI {ch.loc[acc,'cpi'].median():+.1f}pp vs 恶化 {ch.loc[dec,'cpi'].median():+.1f}pp")
print(f"  后 4 季政策利率 {ch.loc[acc,'pol'].median():+.2f}pp vs 恶化 {ch.loc[dec,'pol'].median():+.2f}pp")


print()
print("=" * 72)
print("C. 机制：GDP 是哪些因子的和")
print("=" * 72)
ele = qmap("CN_ELECTRICITY_YOY")
ip = qmap("CN_IP_YOY")
ret = qmap("CN_RETAIL_YOY")
m2 = qmap("CN_M2_YOY")
ppi = qmap("CN_PPI_YOY")
exp = qmap("CN_EXPORTS_YOY")
hp = qmap("CN_HOUSE_PRICE_1C")
for name, s in (("用电量 v55", ele), ("工业增加值", ip), ("社零 v64", ret), ("M2", m2),
                ("PPI", ppi), ("出口", exp), ("一线房价", hp)):
    both = pd.concat([gdp, s], axis=1, keys=["g", "x"]).dropna()
    if len(both) > 20:
        print(f"  GDP vs {name:10s} ρ={both['g'].corr(both['x'], method='spearman'):+.2f}（n={len(both)} 季）")
both = pd.concat([gdp, shQ], axis=1, keys=["g", "sh"]).dropna()
print(f"  GDP vs 上证同期   ρ={both['g'].corr(both['sh'], method='spearman'):+.2f}（n={len(both)}）← 悖论所在")

print()
print("=" * 72)
print("D. 换挡 episodes")
print("=" * 72)
for thr in (10, 7, 6):
    below = gdp <= thr
    first = gdp[below].index.min()
    seg = gdp[first:]
    f = shF.loc[first] if first in shF.index else float("nan")
    print(f"  破 {thr}%：首次 {first.date()}（{gdp.loc[first]:.1f}%）→ 此后 4 季上证 {f:+.1%}；此后累计在低位季占比 {(gdp[first:] <= thr).mean():.0%}")
wars = gdp["2019":]
print(f"  疫情缺口：2020Q1 {gdp.loc['2020-03-31' if gdp.index.asof(pd.Timestamp('2020-03-31')) == gdp.index.asof(pd.Timestamp('2020-03-31')) else wars.index[0]] if len(gdp['2020Q1':'2020Q1']) else float('nan')}")
print(f"  2026 各季: " + " ".join(f"{q.date()}: {v:.1f}" for q, v in gdp[gdp.index.year == 2026].items()))

print()
print("=" * 72)
print("E. 当前画像")
print("=" * 72)
print(f"最新（{gdp.index[-1].date()}）：GDP 同比 {gdp.iloc[-1]:.1f}%（全史分位 {((gdp < gdp.iloc[-1]).mean()):.0%}）")
print(f"动能 4 季变化 {g4.iloc[-1]:+.1f}pp | 2006-11 均值 {gdp.mean():.1f}% vs 2023-26 均值 {gdp['2023':].mean():.1f}%")
print(f"同期上证 4 季回报 {shQ.iloc[-1]:+.1%} —— 增长与回报同向吗？")
