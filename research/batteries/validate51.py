"""检验 51：沪金溢价——上海金对国际金×汇率折算价的裂口。

溢价 = AU0（元/克）/ [COMEX GC（美元/盎司）× USDCNY 中间价 / 31.1035] − 1。
上海金贵过折算价 = 进口配额/资本管制的影子价格：贬值焦虑、避险抢购、
购房需求崩塌后的资产荒都可能推高它；折价 = 国内需求疲弱或套利流出。
两腿均为主力连续期货（基差/移仓结构大体对消）。注意上海/芝加哥夜盘
时差产生日内噪声 → 月均化处理。
A. 溢价体制：年代分布 + 极端事件（2017 管制收紧、2020 疫后、
   2023-24 记录级溢价、2026 当前）。
B. 溢价分位（月均滚动 60 月）→ 上证 / COMEX 金 3/6/12 月前瞻。
C. 机制：溢价 vs USDCNY 动量（v39）、vs 中间价裂口（v50）、
   vs 实际利率（v40）、vs 金价同期涨幅（追涨情绪？）。
D. 半样本 + 极端事件深挖。
E. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate51.py
"""
import sqlite3
import warnings

import pandas as pd

warnings.filterwarnings("ignore")
DB = "/home/muller/git/marco/backend/dev.db"
OZ = 31.1035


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


au = load("CN_GOLD_CLOSE")          # 元/克
gc = load("GL_GOLD_COMEX")          # 美元/盎司
fx = load("USDCNY")                 # 央行中间价（日频）
idx = au.index.intersection(gc.index).intersection(fx.index)
prem_d = (au.reindex(idx) / (gc.reindex(idx) * fx.reindex(idx) / OZ) - 1) * 100
print(f"日度溢价样本 n={len(prem_d)}（{prem_d.index.min().date()}→{prem_d.index.max().date()}）")

sh = load("CN_SHCOMP").resample("ME").last()
gcm = gc.resample("ME").last()
aum = au.resample("ME").last()

pm = prem_d.resample("ME").mean().dropna()
pm_pct = pm.rolling(60, min_periods=60).apply(lambda x: float((x[:-1] < x[-1]).mean()), raw=True)
sh3 = sh.shift(-3) / sh - 1
sh6 = sh.shift(-6) / sh - 1
sh12 = sh.shift(-12) / sh - 1
gc12 = gcm.shift(-12) / gcm - 1
au12 = aum.shift(-12) / aum - 1

print()
print("=" * 72)
print("A. 溢价体制（%，月内日均；正=上海贵=管制/避险溢价）")
print("=" * 72)
print(f"样本 n={len(pm)} 月（{pm.index.min().date()}→{pm.index.max().date()}）")
print(f"全样本：中位 {pm.median():+.2f}pp | 均值 {pm.mean():+.2f}pp | "
      f"内距 [{pm.quantile(0.1):+.2f}, {pm.quantile(0.9):+.2f}]")
for y, g in pm.groupby(pm.index.year):
    if len(g) >= 6:
        print(f"  {y}: 均值 {g.mean():+5.2f} | 区间 [{g.min():+5.2f}, {g.max():+5.2f}]")

print()
print("=" * 72)
print("B. 溢价分位（滚动 60 月）→ 上证 / COMEX 金 / 沪金 12 月前瞻")
print("=" * 72)
bb = pd.concat([pm_pct, sh3.reindex(pm_pct.index), sh6.reindex(pm_pct.index),
                sh12.reindex(pm_pct.index), gc12.reindex(pm_pct.index),
                au12.reindex(pm_pct.index)], axis=1,
               keys=["p", "sh3", "sh6", "sh12", "gc12", "au12"]).dropna()
print(f"可评样本 n={len(bb)}（{bb.index.min().date()}→{bb.index.max().date()}）")
for name, m in (("深折价 <20%（国内需求弱）", bb["p"] < 0.2),
                ("中间", (bb["p"] >= 0.2) & (bb["p"] <= 0.8)),
                ("高溢价 >80%（管制/避险焦虑）", bb["p"] > 0.8)):
    if m.sum():
        print(f"  {name:24s} n={m.sum():3d}: 上证 3月 {bb.loc[m, 'sh3'].median():+6.1%} / "
              f"6月 {bb.loc[m, 'sh6'].median():+6.1%} / 12月 {bb.loc[m, 'sh12'].median():+6.1%} | "
              f"COMEX 金 12月 {bb.loc[m, 'gc12'].median():+6.1%} | 沪金 12月 {bb.loc[m, 'au12'].median():+6.1%}")
print(f"溢价分位 vs 上证 12 月 ρ={bb['p'].corr(bb['sh12'], method='spearman'):+.2f}"
      f" | vs COMEX 金 12 月 ρ={bb['p'].corr(bb['gc12'], method='spearman'):+.2f}"
      f" | vs 沪金 12 月 ρ={bb['p'].corr(bb['au12'], method='spearman'):+.2f}")

print()
print("=" * 72)
print("C. 机制确认")
print("=" * 72)
fx_m = fx.resample("ME").last()
fx12 = fx_m.pct_change(12).reindex(pm.index)
print(f"溢价水平 vs USDCNY 12 月变化 ρ={pm.corr(fx12, method='spearman'):+.2f}（贬值越快溢价越高？）")
# 中间价裂口（v50）：市场价 − 中间价 月均
spot = load("CN_USDCNY_SPOT")
jdx = spot.index.intersection(fx.index)
jdx = jdx[jdx.weekday < 5]
sp_m = ((spot.reindex(jdx) / fx.reindex(jdx) - 1) * 100).resample("ME").mean().reindex(pm.index)
print(f"溢价 vs 中间价裂口（同期月均）ρ={pm.corr(sp_m, method='spearman'):+.2f}")
rr = load("DFII10").resample("ME").last().reindex(pm.index)
print(f"溢价 vs 10Y 实际利率（同期）ρ={pm.corr(rr, method='spearman'):+.2f}")
gc_now = gcm.pct_change(12).reindex(pm.index)
print(f"溢价 vs COMEX 金同期 12 月涨幅 ρ={pm.corr(gc_now, method='spearman'):+.2f}（追涨情绪？）")

print()
print("=" * 72)
print("D. 半样本 + 极端事件")
print("=" * 72)
mid = bb.index[len(bb) // 2]
for lab, sub in (("前半", bb[bb.index < mid]), ("后半", bb[bb.index >= mid])):
    for name, m in (("<20%", sub["p"] < 0.2), (">80%", sub["p"] > 0.8)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 上证 12月 {sub.loc[m, 'sh12'].median():+6.1%} | "
                  f"COMEX 金 12月 {sub.loc[m, 'gc12'].median():+6.1%} | 沪金 12月 {sub.loc[m, 'au12'].median():+6.1%}")
top6 = pm.nlargest(6)
print("史上最高 6 个月溢价后 12 月：")
for dt, v in top6.items():
    if dt in bb.index:
        print(f"  {dt.date()} 溢价 {v:+.2f}pp（分位 {bb.loc[dt, 'p']:.0%}）→ 上证 {bb.loc[dt, 'sh12']:+6.1%} | "
              f"COMEX 金 {bb.loc[dt, 'gc12']:+6.1%} | 沪金 {bb.loc[dt, 'au12']:+6.1%}")
bot6 = pm.nsmallest(6)
print("史上最低 6 个月溢价/最深折价后 12 月：")
for dt, v in bot6.items():
    if dt in bb.index:
        print(f"  {dt.date()} 溢价 {v:+.2f}pp（分位 {bb.loc[dt, 'p']:.0%}）→ 上证 {bb.loc[dt, 'sh12']:+6.1%} | "
              f"COMEX 金 {bb.loc[dt, 'gc12']:+6.1%} | 沪金 {bb.loc[dt, 'au12']:+6.1%}")

print()
print("=" * 72)
print("E. 当前画像")
print("=" * 72)
print(f"最新（{prem_d.index[-1].date()}）：沪金 {au.iloc[-1]:.2f} 元/克 vs 折算 "
      f"{gc.reindex(idx).iloc[-1] * fx.reindex(idx).iloc[-1] / OZ:.2f} = 溢价 {prem_d.iloc[-1]:+.2f}pp")
print(f"当月日均溢价 {pm.iloc[-1]:+.2f}pp | 滚动 60 月分位 {pm_pct.iloc[-1]:.0%} | "
      f"近 3 月变化 {pm.iloc[-1] - pm.iloc[-4]:+.2f}pp")
print(f"本周金价异动：沪金 5 日 {(au.iloc[-1] / au.iloc[-6] - 1):+.1%} | COMEX 5 日 {(gc.iloc[-1] / gc.iloc[-6] - 1):+.1%}")
