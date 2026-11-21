"""检验 50：人民币中间价压力——市场价与央行中间价的裂口。

v39 检验了 USDCNY 水平与动量（弱币买点/急升逆风）；本族看**两轨裂口**：
市场价（中行牌价买卖中间）− 央行中间价 = 贬值压力/逆周期因子影子。
裂口扩大 = 央行顶住中间价而市场想贬（资本外流压力）；裂口倒挂 =
升值压力。注意牌价含稳定买卖价差结构（约 −0.5pp 偏移），滚动分位
自动消除水平项；周末/节假日中间价停发产生假裂口——只取工作日。
A. 裂口体制：年代分布 + 极端事件（2015-08 汇改、2016 外流、
   2019-08 破七、2022-10、2024-25）。
B. 裂口分位（月均滚动 60 月）→ 上证 3/6/12 月前瞻。
C. 机制：裂口 vs USDCNY 动量（v39）、vs 上证同期。
D. 半样本 + 极端事件深挖。
E. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate50.py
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


spot = load("CN_USDCNY_SPOT")
fix = load("USDCNY")
idx = spot.index.intersection(fix.index)
# 只取工作日（中间价仅周一至周五发布，周末牌价为活价对死价=假裂口）
idx = idx[idx.weekday < 5]
spread_d = ((spot.reindex(idx) / fix.reindex(idx) - 1) * 100).dropna()
print(f"日度裂口样本 n={len(spread_d)}（{spread_d.index.min().date()}→{spread_d.index.max().date()}）")

sh = load("CN_SHCOMP").resample("ME").last()

sp_m = spread_d.resample("ME").mean().dropna()
sp_pct = sp_m.rolling(60, min_periods=60).apply(lambda x: float((x[:-1] < x[-1]).mean()), raw=True)
sh3 = sh.shift(-3) / sh - 1
sh6 = sh.shift(-6) / sh - 1
sh12 = sh.shift(-12) / sh - 1

print()
print("=" * 72)
print("A. 裂口体制（%，月内日均；正=市场弱于中间价=贬值压力）")
print("=" * 72)
print(f"样本 n={len(sp_m)} 月（{sp_m.index.min().date()}→{sp_m.index.max().date()}）")
print(f"全样本：中位 {sp_m.median():+.3f}pp | 均值 {sp_m.mean():+.3f}pp | "
      f"内距 [{sp_m.quantile(0.1):+.3f}, {sp_m.quantile(0.9):+.3f}]")
for y, g in sp_m.groupby(sp_m.index.year):
    if len(g) >= 6:
        print(f"  {y}: 均值 {g.mean():+.3f} | 区间 [{g.min():+.3f}, {g.max():+.3f}]")

print()
print("=" * 72)
print("B. 裂口分位（滚动 60 月）→ 上证前瞻")
print("=" * 72)
bb = pd.concat([sp_pct, sh3.reindex(sp_pct.index), sh6.reindex(sp_pct.index),
                sh12.reindex(sp_pct.index)], axis=1, keys=["p", "sh3", "sh6", "sh12"]).dropna()
print(f"可评样本 n={len(bb)}（{bb.index.min().date()}→{bb.index.max().date()}）")
for name, m in (("倒挂·升值压力 <20%", bb["p"] < 0.2),
                ("中间", (bb["p"] >= 0.2) & (bb["p"] <= 0.8)),
                ("裂口极宽·贬值压力 >80%", bb["p"] > 0.8)):
    if m.sum():
        print(f"  {name:20s} n={m.sum():3d}: 3 月 {bb.loc[m, 'sh3'].median():+6.1%} / "
              f"6 月 {bb.loc[m, 'sh6'].median():+6.1%} / 12 月 {bb.loc[m, 'sh12'].median():+6.1%}")
print(f"裂口分位 vs 上证 12 月前瞻 ρ={bb['p'].corr(bb['sh12'], method='spearman'):+.2f}")

print()
print("=" * 72)
print("C. 机制确认")
print("=" * 72)
usdcny_m = fix.resample("ME").last()
usd12 = usdcny_m.pct_change(12).reindex(sp_m.index)
print(f"裂口水平 vs USDCNY 12 月变化（同期）ρ={sp_m.corr(usd12, method='spearman'):+.2f}")
sh_now = sh.pct_change(3).reindex(sp_m.index)
print(f"裂口 3 月变化 vs 上证同期 3 月 ρ={sp_m.diff(3).corr(sh_now, method='spearman'):+.2f}")

print()
print("=" * 72)
print("D. 半样本 + 极端事件")
print("=" * 72)
mid = bb.index[len(bb) // 2]
for lab, sub in (("前半", bb[bb.index < mid]), ("后半", bb[bb.index >= mid])):
    for name, m in (("<20%", sub["p"] < 0.2), (">80%", sub["p"] > 0.8)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 6 月 {sub.loc[m, 'sh6'].median():+6.1%} / 12 月 {sub.loc[m, 'sh12'].median():+6.1%}")
top5 = sp_m.nlargest(6)
print("史上最宽 6 个月裂口后 12 月上证：")
for dt, v in top5.items():
    if dt in bb.index:
        print(f"  {dt.date()} 裂口 {v:+.3f}pp（分位 {bb.loc[dt, 'p']:.0%}）→ 12 月 {bb.loc[dt, 'sh12']:+.1%}")
bot5 = sp_m.nsmallest(6)
print("史上最窄/倒挂 6 个月裂口后 12 月上证：")
for dt, v in bot5.items():
    if dt in bb.index:
        print(f"  {dt.date()} 裂口 {v:+.3f}pp（分位 {bb.loc[dt, 'p']:.0%}）→ 12 月 {bb.loc[dt, 'sh12']:+.1%}")

print()
print("=" * 72)
print("E. 当前画像")
print("=" * 72)
print(f"最新（{spread_d.index[-1].date()}）：市场价 {spot.iloc[-1]:.4f} vs 中间价 {fix.reindex(idx).iloc[-1]:.4f}"
      f" = 裂口 {spread_d.iloc[-1]:+.3f}pp")
print(f"当月日均裂口 {sp_m.iloc[-1]:+.3f}pp | 滚动 60 月分位 {sp_pct.iloc[-1]:.0%} | 近 3 月变化 {sp_m.iloc[-1]-sp_m.iloc[-4]:+.3f}pp")
