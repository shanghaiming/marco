"""检验 45：中国能源指数——成本冲击的国产温度计（生意社 BZ 能源综合 2011-12 起）。

v28 检验过 PPI 成本冲击（3 月动量 +2.2pp → 上证 6 月 −2.9%）；本族用
能源价格本身直接检验：煤油气综合是 PPI 的上游源头。
A. 能源指数体制：12 月变化分布 + 年代。
B. 能源急涨/急跌（12 月变化滚动 60 月分位）→ 上证 3/6/12 月前瞻
   （成本冲击利空 vs 增长需求信号利多，两个假说对撞）。
C. 机制确认：能源 vs PPI 同期、vs 上证同期、vs 铜金比同期相关。
D. 半样本稳健性 + 极端事件（2021 煤荒 / 2022 油气 / 2025-26 上涨）。
E. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate45.py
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


en = load("CN_ENERGY_INDEX").resample("ME").last().dropna()
sh = load("CN_SHCOMP").resample("ME").last().reindex(en.index)
ppi = load("CN_PPI_YOY")
if len(ppi):
    ppi.index = ppi.index.to_period("M").to_timestamp("M")
    ppi = ppi.reindex(en.index)
cu = load("IMF_COPPER")
cu.index = cu.index.to_period("M").to_timestamp("M")
ratio_key = (cu / load("IMF_GOLD").reindex(cu.index)).reindex(en.index)

en12 = en.pct_change(12)
en_pct = en12.rolling(60, min_periods=60).apply(lambda x: float((x[:-1] < x[-1]).mean()), raw=True)
sh3 = sh.shift(-3) / sh - 1
sh6 = sh.shift(-6) / sh - 1
sh12 = sh.shift(-12) / sh - 1

print("=" * 72)
print("A. 能源指数体制（生意社，2011-12 起月频化）")
print("=" * 72)
print(f"样本 n={len(en)} 月（{en.index.min().date()}→{en.index.max().date()}）")
print(f"水平：2011 首值 {en.iloc[0]:.0f} | 峰 {en.max():.0f}（{en.idxmax().date()}）| "
      f"谷 {en.min():.0f}（{en.idxmin().date()}）| 当前 {en.iloc[-1]:.0f}")
print(f"12 月变化：中位 {en12.median():+.1%} | >+20% 占比 {(en12 > 0.2).mean():.1%} | "
      f"<-20% 占比 {(en12 < -0.2).mean():.1%}")
print(f"近 12 月 {en12.iloc[-1]:+.1%}、近 24 月 {(en.iloc[-1]/en.iloc[-25]-1):+.1%}")

print()
print("=" * 72)
print("B. 能源急涨/急跌（12 月变化滚动 60 月分位）→ 上证前瞻")
print("=" * 72)
bb = pd.concat([en_pct, sh3, sh6, sh12], axis=1, keys=["p", "sh3", "sh6", "sh12"]).dropna()
print(f"可评样本 n={len(bb)}（{bb.index.min().date()}→{bb.index.max().date()}）")
for name, m in (("能源急跌 <20% 分位", bb["p"] < 0.2),
                ("中间", (bb["p"] >= 0.2) & (bb["p"] <= 0.8)),
                ("能源急涨 >80% 分位", bb["p"] > 0.8)):
    if m.sum():
        print(f"  {name:16s} n={m.sum():3d}: 3 月 {bb.loc[m, 'sh3'].median():+6.1%} / "
              f"6 月 {bb.loc[m, 'sh6'].median():+6.1%} / 12 月 {bb.loc[m, 'sh12'].median():+6.1%}")
print(f"能源 12 月变化分位 vs 上证 12 月前瞻 Spearman ρ={bb['p'].corr(bb['sh12'], method='spearman'):+.2f}")

print()
print("=" * 72)
print("C. 机制确认：同期相关")
print("=" * 72)
sh_now = sh.pct_change(12).reindex(en.index)
print(f"能源 12 月变化 vs 上证同期 12 月 ρ={en12.corr(sh_now, method='spearman'):+.2f}")
if len(ppi.dropna()):
    print(f"能源 12 月变化 vs PPI 同比（同期）ρ={en12.corr(ppi, method='spearman'):+.2f}（上游→PPI 传导）")
cg_now = ratio_key.pct_change(12)
print(f"能源 12 月变化 vs 铜金比 12 月变化 ρ={en12.corr(cg_now, method='spearman'):+.2f}（增长/恐慌分流）")

print()
print("=" * 72)
print("D. 半样本稳健性 + 极端事件")
print("=" * 72)
mid = bb.index[len(bb) // 2]
for lab, sub in (("前半", bb[bb.index < mid]), ("后半", bb[bb.index >= mid])):
    for name, m in (("急跌 <20%", sub["p"] < 0.2), ("急涨 >80%", sub["p"] > 0.8)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 6 月中位 {sub.loc[m, 'sh6'].median():+6.1%}")
top5 = en12.nlargest(5)
print("史上最大 5 次能源 12 月涨幅后 6 月上证：")
for dt, v in top5.items():
    if dt in bb.index:
        print(f"  {dt.date()} 12 月 {v:+.0%} → 6 月 {bb.loc[dt, 'sh6']:+.1%}")

print()
print("=" * 72)
print("E. 当前画像")
print("=" * 72)
print(f"最新（{en.index[-1].date()}）：能源指数 {en.iloc[-1]:.0f} | 12 月 {en12.iloc[-1]:+.1%}"
      f" | 滚动分位 {en_pct.iloc[-1]:.0%}")
print(f"距 2021 煤荒峰 {en.max():.0f} 为 {(en.iloc[-1]/en.max()-1):+.1%}")
