"""检验 52：金银比（GSR = COMEX 金 / COMEX 银）——避险与工业的相对定价。

金=纯避险+货币属性，银=半避险半工业（光伏/电子）。金银比走阔 =
避险主导、工业需求弱（衰退读数）；收窄 = 工业过热或投机逼仓
（银的弹性放大器）。2026 现场教材：1 月银逼空峰 116.55 → 11 月
41.55（−64%）而金仅 −9%——GSR 年内从 ~50 暴力走阔到 85。
A. GSR 体制：年代分布 + 极端事件（2016-12 低 46.5、2020-03 COVID
   峰 124、2024-25 银牛、2026 银崩）。
B. GSR 分位（月频滚动 60 月）→ 标普/上证/金/银 3/6/12 月前瞻。
C. 机制：GSR 12 月变化 vs 铜（v38）/BDI（v49）/标普同期（工业同步器?）
   vs 实际利率（v40）。
D. 半样本 + 极端事件深挖。
E. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate52.py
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


g = load("GL_GOLD_COMEX")
si = load("GL_SILVER_COMEX")
jdx = g.index.intersection(si.index)
gsr_d = (g.reindex(jdx) / si.reindex(jdx)).dropna()
print(f"日度 GSR 样本 n={len(gsr_d)}（{gsr_d.index.min().date()}→{gsr_d.index.max().date()}）")

sh = load("CN_SHCOMP").resample("ME").last()
spx = load("US_SPX").resample("ME").last()
gm = g.resample("ME").last()
sim = si.resample("ME").last()
cu = load("IMF_COPPER")
if len(cu):
    cu.index = cu.index.to_period("M").to_timestamp("M")
cu = cu.resample("ME").last()
bdi = load("GL_BDI").resample("ME").last()
rr = load("DFII10").resample("ME").last()

gsr = gsr_d.resample("ME").mean().dropna()
gsr_pct = gsr.rolling(60, min_periods=60).apply(lambda x: float((x[:-1] < x[-1]).mean()), raw=True)
spx3 = spx.shift(-3) / spx - 1
spx12 = spx.shift(-12) / spx - 1
sh12 = sh.shift(-12) / sh - 1
g12 = gm.shift(-12) / gm - 1
si12 = sim.shift(-12) / sim - 1

print()
print("=" * 72)
print("A. GSR 体制（月均）")
print("=" * 72)
print(f"样本 n={len(gsr)} 月（{gsr.index.min().date()}→{gsr.index.max().date()}）")
print(f"全样本：中位 {gsr.median():.1f} | 均值 {gsr.mean():.1f} | 内距 [{gsr.quantile(0.1):.1f}, {gsr.quantile(0.9):.1f}]")
print(f"极值：低 {gsr.min():.1f}（{gsr.idxmin().date()}）| 高 {gsr.max():.1f}（{gsr.idxmax().date()}）")
for y, grp in gsr.groupby(gsr.index.year):
    if len(grp) >= 6:
        print(f"  {y}: 均值 {grp.mean():5.1f} | 区间 [{grp.min():5.1f}, {grp.max():5.1f}]")

print()
print("=" * 72)
print("B. GSR 分位（滚动 60 月）→ 标普/上证/金/银 12 月前瞻")
print("=" * 72)
bb = pd.concat([gsr_pct, spx3.reindex(gsr_pct.index), spx12.reindex(gsr_pct.index),
                sh12.reindex(gsr_pct.index), g12.reindex(gsr_pct.index),
                si12.reindex(gsr_pct.index)], axis=1,
               keys=["p", "spx3", "spx12", "sh12", "g12", "si12"]).dropna()
print(f"可评样本 n={len(bb)}（{bb.index.min().date()}→{bb.index.max().date()}）")
for name, m in (("GSR 低（银强·工业/投机热）<20%", bb["p"] < 0.2),
                ("中间", (bb["p"] >= 0.2) & (bb["p"] <= 0.8)),
                ("GSR 高（避险主导·工业弱）>80%", bb["p"] > 0.8)):
    if m.sum():
        print(f"  {name:24s} n={m.sum():3d}: 标普 3月 {bb.loc[m, 'spx3'].median():+6.1%} / "
              f"12月 {bb.loc[m, 'spx12'].median():+6.1%} | 上证 12月 {bb.loc[m, 'sh12'].median():+6.1%} | "
              f"金 12月 {bb.loc[m, 'g12'].median():+6.1%} | 银 12月 {bb.loc[m, 'si12'].median():+6.1%}")
print(f"GSR 分位 vs 标普 12 月 ρ={bb['p'].corr(bb['spx12'], method='spearman'):+.2f}"
      f" | vs 上证 ρ={bb['p'].corr(bb['sh12'], method='spearman'):+.2f}"
      f" | vs 银 12 月 ρ={bb['p'].corr(bb['si12'], method='spearman'):+.2f}")

print()
print("=" * 72)
print("C. 机制确认：GSR 是工业同步器吗？")
print("=" * 72)
gsr_chg12 = gsr.pct_change(12)
cu_chg12 = cu.pct_change(12).reindex(gsr.index)
bdi_chg12 = bdi.pct_change(12).reindex(gsr.index)
spx_chg12 = spx.pct_change(12).reindex(gsr.index)
rr_chg = rr.diff(12).reindex(gsr.index)
print(f"GSR 12 月变化 vs 铜 12 月变化 ρ={gsr_chg12.corr(cu_chg12, method='spearman'):+.2f}")
print(f"GSR 12 月变化 vs BDI 12 月变化 ρ={gsr_chg12.corr(bdi_chg12, method='spearman'):+.2f}")
print(f"GSR 12 月变化 vs 标普 12 月变化 ρ={gsr_chg12.corr(spx_chg12, method='spearman'):+.2f}")
print(f"GSR 12 月变化 vs 实际利率 12 月变化 ρ={gsr_chg12.corr(rr_chg, method='spearman'):+.2f}")

print()
print("=" * 72)
print("D. 半样本 + 极端事件")
print("=" * 72)
mid = bb.index[len(bb) // 2]
for lab, sub in (("前半", bb[bb.index < mid]), ("后半", bb[bb.index >= mid])):
    for name, m in (("<20%", sub["p"] < 0.2), (">80%", sub["p"] > 0.8)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 标普 12月 {sub.loc[m, 'spx12'].median():+6.1%} | "
                  f"银 12月 {sub.loc[m, 'si12'].median():+6.1%} | 金 12月 {sub.loc[m, 'g12'].median():+6.1%}")
print("史上 GSR 最高 6 个月后 12 月：")
for dt, v in gsr.nlargest(6).items():
    if dt in bb.index:
        print(f"  {dt.date()} GSR {v:.1f}（分位 {bb.loc[dt, 'p']:.0%}）→ 标普 {bb.loc[dt, 'spx12']:+6.1%} | "
              f"银 {bb.loc[dt, 'si12']:+6.1%} | 金 {bb.loc[dt, 'g12']:+6.1%}")
print("史上 GSR 最低 6 个月后 12 月：")
for dt, v in gsr.nsmallest(6).items():
    if dt in bb.index:
        print(f"  {dt.date()} GSR {v:.1f}（分位 {bb.loc[dt, 'p']:.0%}）→ 标普 {bb.loc[dt, 'spx12']:+6.1%} | "
              f"银 {bb.loc[dt, 'si12']:+6.1%} | 金 {bb.loc[dt, 'g12']:+6.1%}")

print()
print("=" * 72)
print("E. 当前画像")
print("=" * 72)
print(f"最新（{gsr_d.index[-1].date()}）：GSR {gsr_d.iloc[-1]:.1f}（金 {g.iloc[-1]:.0f} / 银 {si.iloc[-1]:.2f}）")
print(f"当月均 GSR {gsr.iloc[-1]:.1f} | 滚动 60 月分位 {gsr_pct.iloc[-1]:.0%} | 近 3 月变化 {(gsr.iloc[-1] / gsr.iloc[-4] - 1):+.1%}")
print(f"银距 2026-01 峰 116.55：{(si.iloc[-1] / 116.55 - 1):+.1%} | 金距峰 {g.max():.0f}：{(g.iloc[-1] / g.max() - 1):+.1%}")
print(f"本周（5 日）：银 {(si.iloc[-1] / si.iloc[-6] - 1):+.1%} | 金 {(g.iloc[-1] / g.iloc[-6] - 1):+.1%}")
