"""检验 49：全球航运运价（BDI/BCI）——海上贸易温度计与建筑周期倒影。

BDI（干散货综合：铁矿/煤/粮）是全球周期最老牌的周级别温度计；
BCI（好望角型）几乎只运铁矿石和煤炭——是中国建筑周期的海上倒影。
假说：H1 BDI 急涨 = 全球贸易/大宗需求过热（通胀型利空？）或
中国建筑回暖（需求型利多？）；H2 BDI 崩塌 = 全球衰退前兆。
A. 体制：BDI 大周期年代分布（2008 超级峰/2016 谷/2021 疫后/2024-25）。
B. BDI 12 月变化滚动 60 月分位 → 上证与标普 3/6/12 月前瞻。
C. 机制：BCI vs 螺纹（v46）、BDI vs 能源（v45）、vs 出口同比、vs PMI。
D. 半样本 + 极端事件。
E. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate49.py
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


bdi = load("GL_BDI").resample("ME").last().dropna()
bci = load("GL_BCI").resample("ME").last().reindex(bdi.index)
sh = load("CN_SHCOMP").resample("ME").last().reindex(bdi.index)
spx = load("US_SPX").resample("ME").last().reindex(bdi.index)
rb = load("CN_REBAR_CLOSE").resample("ME").last().reindex(bdi.index)
en = load("CN_ENERGY_INDEX").resample("ME").last().reindex(bdi.index)
ex = load("CN_EXPORTS_YOY_USD")
if len(ex):
    ex.index = ex.index.to_period("M").to_timestamp("M")
    ex = ex.reindex(bdi.index)
pmi = load("CN_PMI_MANUFACTURING")
if len(pmi):
    pmi.index = pmi.index.to_period("M").to_timestamp("M")
    pmi = pmi.reindex(bdi.index)

bdi12 = bdi.pct_change(12)
bdi_pct = bdi12.rolling(60, min_periods=60).apply(lambda x: float((x[:-1] < x[-1]).mean()), raw=True)
sh3 = sh.shift(-3) / sh - 1
sh6 = sh.shift(-6) / sh - 1
sh12 = sh.shift(-12) / sh - 1
spx12 = spx.shift(-12) / spx - 1

print("=" * 72)
print("A. BDI 体制（月频）")
print("=" * 72)
print(f"样本 n={len(bdi)} 月（{bdi.index.min().date()}→{bdi.index.max().date()}）")
print(f"水平：峰 {bdi.max():.0f}（{bdi.idxmax().date()}）| 谷 {bdi.min():.0f}（{bdi.idxmin().date()}）"
      f" | 当前 {bdi.iloc[-1]:.0f} | 中位 {bdi.median():.0f}")
for y, g in bdi.groupby(bdi.index.year):
    if len(g) >= 6:
        print(f"  {y}: 均值 {g.mean():5.0f} | 区间 [{g.min():.0f}, {g.max():.0f}]")
print(f"12 月变化：>+50% 占比 {(bdi12 > 0.5).mean():.1%} | <-50% 占比 {(bdi12 < -0.5).mean():.1%}")

print()
print("=" * 72)
print("B. BDI 分位（12 月变化滚动 60 月）→ 上证 / 标普前瞻")
print("=" * 72)
bb = pd.concat([bdi_pct, sh3, sh6, sh12, spx12], axis=1,
               keys=["p", "sh3", "sh6", "sh12", "spx12"]).dropna()
print(f"可评样本 n={len(bb)}（{bb.index.min().date()}→{bb.index.max().date()}）")
for name, m in (("航运崩塌 <20% 分位", bb["p"] < 0.2),
                ("中间", (bb["p"] >= 0.2) & (bb["p"] <= 0.8)),
                ("航运急涨 >80% 分位", bb["p"] > 0.8)):
    if m.sum():
        print(f"  {name:16s} n={m.sum():3d}: 上证 3月 {bb.loc[m, 'sh3'].median():+6.1%} / "
              f"6月 {bb.loc[m, 'sh6'].median():+6.1%} / 12月 {bb.loc[m, 'sh12'].median():+6.1%} | 标普 12月 {bb.loc[m, 'spx12'].median():+6.1%}")
print(f"BDI 分位 vs 上证 12 月前瞻 ρ={bb['p'].corr(bb['sh12'], method='spearman'):+.2f}"
      f" | vs 标普 ρ={bb['p'].corr(bb['spx12'], method='spearman'):+.2f}")

print()
print("=" * 72)
print("C. 机制确认：BCI/BDI 与实体链同期")
print("=" * 72)
bci12 = bci.pct_change(12)
print(f"BCI 12 月变化 vs 螺纹 12 月变化 ρ={bci12.corr(rb.pct_change(12), method='spearman'):+.2f}（铁矿海运 ↔ 建筑）")
print(f"BDI 12 月变化 vs 能源 12 月变化 ρ={bdi12.corr(en.pct_change(12), method='spearman'):+.2f}（煤海运 ↔ 能源）")
if len(ex.dropna()) > 24:
    print(f"BDI 同期水平 vs 出口同比 ρ={bdi.corr(ex, method='spearman'):+.2f}")
if len(pmi.dropna()) > 24:
    print(f"BDI 3 月变化 vs PMI 制造业（同期）ρ={bdi.diff(3).corr(pmi, method='spearman'):+.2f}")

print()
print("=" * 72)
print("D. 半样本稳健性 + 极端事件")
print("=" * 72)
mid = bb.index[len(bb) // 2]
for lab, sub in (("前半", bb[bb.index < mid]), ("后半", bb[bb.index >= mid])):
    for name, m in (("崩塌 <20%", sub["p"] < 0.2), ("急涨 >80%", sub["p"] > 0.8)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 上证 12月中位 {sub.loc[m, 'sh12'].median():+6.1%}")
top5 = bdi12.nlargest(5)
print("史上最大 5 次 BDI 12 月涨幅后 12 月上证：")
for dt, v in top5.items():
    if dt in bb.index:
        print(f"  {dt.date()} 12 月 {v:+.0%} → 上证 12 月 {bb.loc[dt, 'sh12']:+.1%}")
bot5 = bdi12.nsmallest(5)
print("史上最深 5 次 BDI 12 月跌幅后 12 月上证：")
for dt, v in bot5.items():
    if dt in bb.index:
        print(f"  {dt.date()} 12 月 {v:+.0%} → 上证 12 月 {bb.loc[dt, 'sh12']:+.1%}")

print()
print("=" * 72)
print("E. 当前画像")
print("=" * 72)
print(f"最新（{bdi.index[-1].date()}）：BDI {bdi.iloc[-1]:.0f} | BCI {bci.iloc[-1] if bci.notna().iloc[-1] else float('nan'):.0f}"
      f" | 12 月 {bdi12.iloc[-1]:+.1%} | 滚动分位 {bdi_pct.iloc[-1]:.0%}")
print(f"BCI/BDI 比值 {(bci.iloc[-1]/bdi.iloc[-1]):.2f}（>1.5 = 铁矿煤主导的 Capesize 强势）")
print(f"距 2008 超级峰 {bdi.max():.0f} 为 {(bdi.iloc[-1]/bdi.max()-1):+.1%} | 距 2016 谷 {bdi.min():.0f} 为 {(bdi.iloc[-1]/bdi.min()-1):+.1%}")
