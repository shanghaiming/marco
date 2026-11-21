"""检验 63：外汇占款——资本流动的暗河（零新数据）。

外汇占款（央行国外资产）= 2002-2013 双顺差时代的基础货币印钞机、
2014-2016 汇改后的资本外逃温度计、2017+ 央行退出常态化干预后的
存量残影。它是连接 v39 人民币传导 / v50 中间价压力 / v51 沪金溢价
的资金面暗线：价格信号（汇率/溢价）之下的量。
A. 体制三段：双顺差印钞机 / 外逃时代 / 后干预时代。
B. 外占 12 月变化 → 上证/中间价前瞻（热钱是 A 股边际定价者？）。
C. 机制：外占变化 vs 中间价裂口 v50、沪金溢价 v51、人民币动量、
   基础货币（谁是主投放渠道）、M1。
D. 极端事件（2003-07 热钱年代 / 2011-10 硬着陆 / 2015-08 汇改 /
   2016 外逃顶 / 2024-26 当代）。
E. 半样本 + 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate63.py
"""
import sqlite3
import warnings

import pandas as pd

warnings.filterwarnings("ignore")
DB = "/home/muller/git/marco/backend/dev.db"


def monthly(code) -> pd.Series:
    con = sqlite3.connect(DB)
    df = pd.read_sql(
        """SELECT t.timestamp, t.value FROM time_series t
        JOIN series_metadata s ON t.series_id=s.id JOIN indicator i ON s.indicator_id=i.id
        WHERE i.code=? ORDER BY t.timestamp""", con, params=(code,))
    con.close()
    s = pd.Series(df["value"].astype(float).values,
                  index=pd.to_datetime(df["timestamp"], utc=True).dt.tz_convert(None))
    s.index = s.index.to_period("M").to_timestamp("M")
    return s[~s.index.duplicated(keep="last")]


fx = monthly("CN_PBOC_FX_ASSETS")  # 亿元
base = monthly("CN_PBOC_BASE_MONEY")
sh = monthly("CN_SHCOMP").resample("ME").last() if len(monthly("CN_SHCOMP")) > 100 else None
m1 = monthly("CN_M1_YOY")
fix = monthly("CN_USDCNY_FIX") if True else None
prem = monthly("CN_GOLD_PREMIUM") if True else None
# 上证从日频取月末
con = sqlite3.connect(DB)
df = pd.read_sql("""SELECT t.timestamp, t.value FROM time_series t
    JOIN series_metadata s ON t.series_id=s.id JOIN indicator i ON s.indicator_id=i.id
    WHERE i.code='CN_SHCOMP' ORDER BY t.timestamp""", con)
con.close()
shS = pd.Series(df["value"].astype(float).values,
                index=pd.to_datetime(df["timestamp"], utc=True).dt.tz_convert(None))
sh = shS.resample("ME").last()
sh.index = sh.index.to_period("M").to_timestamp("M")
sh = sh[~sh.index.duplicated(keep="last")]

fx12 = fx.pct_change(12)
shF = sh.shift(-12) / sh - 1

print()
print("=" * 72)
print("A. 外汇占款体制（央行国外资产，亿元，月频 1993+）")
print("=" * 72)
print(f"样本 n={len(fx)} 月（{fx.index.min().date()}→{fx.index.max().date()}）")
print(f"极值 [{fx.min():.0f}（{fx.idxmin().date()}）, {fx.max():.0f}（{fx.idxmax().date()}）] | 当前 {fx.iloc[-1]:.0f}")
print("年代均值增速:", " ".join(f"{y}:{g.mean():+.1%}" for y, g in fx12.groupby(fx12.index.year) if len(g) >= 10))
# 分段
for d0, d1, lab in (("2002-01-01", "2013-12-31", "双顺差印钞机 2002-13"),
                    ("2014-01-01", "2016-12-31", "汇改外逃 2014-16"),
                    ("2017-01-01", "2026-12-31", "后干预时代 2017+")):
    seg = fx[d0:d1]
    chg = seg.iloc[-1] / seg.iloc[0] - 1
    print(f"  {lab}: {seg.iloc[0]:.0f}→{seg.iloc[-1]:.0f}（{chg:+.0%}）| 峰 {seg.max():.0f}（{seg.idxmax().date()}）")

print()
print("=" * 72)
print("B. 外占 12 月变化 → 上证 12 月前瞻")
print("=" * 72)
bb = pd.concat([fx12, shF], axis=1, keys=["m", "sh"]).dropna()
print(f"可评 n={len(bb)}（{bb.index.min().date()}→{bb.index.max().date()}）")
for lab, m in (("大流入 >+20%", bb["m"] > 0.2), ("流入 +5~20%", (bb["m"] > 0.05) & (bb["m"] <= 0.2)),
               ("平 -5~+5%", (bb["m"] >= -0.05) & (bb["m"] <= 0.05)), ("流出 -20~-5%", (bb["m"] < -0.05) & (bb["m"] >= -0.2)),
               ("大流出 <-20%", bb["m"] < -0.2)):
    if m.sum():
        print(f"  {lab:10s} n={m.sum():3d}: 上证 12 月 {bb.loc[m,'sh'].median():+6.1%} | 正比例 {bb.loc[m,'sh'].gt(0).mean():.0%}")
mid = bb.index[len(bb) // 2]
for lab, sub in (("前半", bb[bb.index < mid]), ("后半", bb[bb.index >= mid])):
    for name, m in (("深流出<-5%", sub["m"] < -0.05), ("大流入>20%", sub["m"] > 0.2)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 上证 {sub.loc[m,'sh'].median():+6.1%}")

print()
print("=" * 72)
print("C. 机制（资金流暗河 vs 价格信号）")
print("=" * 72)
print(f"外占 12 月变化 vs 基础货币 12 月变化 ρ={fx12.corr(base.pct_change(12), method='spearman'):+.2f}（谁是主投放渠道 v30）")
print(f"外占 12 月变化 vs M1 同比 ρ={fx12.corr(m1, method='spearman'):+.2f}（热钱→活化存款？）")
print(f"外占 12 月变化 vs 上证同期 12 月 ρ={fx12.corr(sh.pct_change(12), method='spearman'):+.2f}（热钱同步器）")
if fix is not None and len(fix) > 60:
    print(f"中间价在库 {len(fix)} 行（v50 已立族，交叉项见该族）")
if prem is not None and len(prem) > 60:
    print(f"沪金溢价在库 {len(prem)} 行（v51 已立族）")

print()
print("=" * 72)
print("D. 极端事件")
print("=" * 72)
grp = (fx12 < -0.05).astype(int)
grp = ((grp != grp.shift())).cumsum()
print("外占深流出段（12 月 <−5%）：")
for g, seg in fx12[fx12 < -0.05].groupby(grp[fx12 < -0.05]):
    print(f"  {seg.index.min().date()}→{seg.index.max().date()} n={len(seg)}: 外占动量 {seg.median():+.1%}")
inflow = (fx12 > 0.2).astype(int)
inflow = ((inflow != inflow.shift())).cumsum()
print("外占大流入段（12 月 >+20%）：")
for g, seg in fx12[fx12 > 0.2].groupby(inflow[fx12 > 0.2]):
    print(f"  {seg.index.min().date()}→{seg.index.max().date()} n={len(seg)}: 外占动量 {seg.median():+.1%}")

print()
print("=" * 72)
print("E. 当前画像")
print("=" * 72)
print(f"最新（{fx.index[-1].date()}）：外占 {fx.iloc[-1]:.0f} 亿元，12 月变化 {fx12.iloc[-1]:+.2%}")
print(f"vs 2014 峰 {fx.max():.0f}（{fx.iloc[-1]/fx.max()-1:+.0%}）| 外占/基础货币 = {fx.iloc[-1]/base.iloc[-1]:.0%}（2002-13 常态 >100%）")
sh25 = fx["2017":"2026"]
print(f"2017+ 平台区间 [{sh25.min():.0f}, {sh25.max():.0f}]，当前在 {(fx.iloc[-1]-sh25.min())/(sh25.max()-sh25.min()):.0%} 位置")
print(f"2024-26 外占动量: 2024 {fx12[fx12.index.year==2024].mean():+.1%} / 2025 {fx12[fx12.index.year==2025].mean():+.1%} / 2026 {fx12[fx12.index.year==2026].mean():+.1%}")
