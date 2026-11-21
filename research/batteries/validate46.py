"""检验 46：螺纹钢主连——建筑周期温度计（地产/基建需求的商品寒暑表）。

v45 能源是成本端（供给冲击）；螺纹是需求端（开工/基建买出来的价格）。
两个假说对撞：
H1 需求信号：螺纹 12 月急涨 = 地产/基建周期回暖 → 上证前瞻偏多；
H2 反向：螺纹急涨 = 挤占下游利润/引发调控 → 上证前瞻偏空（与 v45 能源同向）。
A. 螺纹体制：水平年代分布 + 12 月变化分布（主连合约换月噪声提示）。
B. 螺纹急涨/急跌（12 月变化滚动 60 月分位）→ 上证 3/6/12 月前瞻。
C. 机制确认：螺纹 vs 一线房价同比 / 国房景气 / 上证同期 / 能源（v45）同期相关。
D. 半样本稳健性 + 极端事件（2016 供给侧、2020 疫后、2021-05 顶、2025-26 现状）。
E. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate46.py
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


rb = load("CN_REBAR_CLOSE").resample("ME").last().dropna()
sh = load("CN_SHCOMP").resample("ME").last().reindex(rb.index)
hp = load("CN_HOUSE_PRICE_1C")
if len(hp):
    hp.index = hp.index.to_period("M").to_timestamp("M")
    hp = hp.reindex(rb.index)
re_idx = load("CN_REALESTATE_INDEX")
if len(re_idx):
    re_idx.index = re_idx.index.to_period("M").to_timestamp("M")
    re_idx = re_idx.reindex(rb.index)
en = load("CN_ENERGY_INDEX").resample("ME").last().dropna().reindex(rb.index)

rb12 = rb.pct_change(12)
rb_pct = rb12.rolling(60, min_periods=60).apply(lambda x: float((x[:-1] < x[-1]).mean()), raw=True)
sh3 = sh.shift(-3) / sh - 1
sh6 = sh.shift(-6) / sh - 1
sh12 = sh.shift(-12) / sh - 1

print("=" * 72)
print("A. 螺纹钢主连体制（2010 起月频化，元/吨）")
print("=" * 72)
print(f"样本 n={len(rb)} 月（{rb.index.min().date()}→{rb.index.max().date()}）")
print(f"水平：2010 首值 {rb.iloc[0]:.0f} | 峰 {rb.max():.0f}（{rb.idxmax().date()}）| "
      f"谷 {rb.min():.0f}（{rb.idxmin().date()}）| 当前 {rb.iloc[-1]:.0f}")
for y0, y1 in ((2010, 2015), (2016, 2020), (2021, 2026)):
    sub = rb[(rb.index.year >= y0) & (rb.index.year <= y1)]
    if len(sub):
        print(f"  {y0}-{y1}: 中位 {sub.median():.0f} | 区间 [{sub.min():.0f}, {sub.max():.0f}]")
print(f"12 月变化：中位 {rb12.median():+.1%} | >+30% 占比 {(rb12 > 0.3).mean():.1%} | "
      f"<-30% 占比 {(rb12 < -0.3).mean():.1%}")
print(f"近 12 月 {rb12.iloc[-1]:+.1%}、近 24 月 {(rb.iloc[-1]/rb.iloc[-25]-1):+.1%}"
      f"（注：主连换月拼接，个别月换月跳价有噪声）")

print()
print("=" * 72)
print("B. 螺纹急涨/急跌（12 月变化滚动 60 月分位）→ 上证前瞻")
print("=" * 72)
bb = pd.concat([rb_pct, sh3, sh6, sh12], axis=1, keys=["p", "sh3", "sh6", "sh12"]).dropna()
print(f"可评样本 n={len(bb)}（{bb.index.min().date()}→{bb.index.max().date()}）")
for name, m in (("螺纹急跌 <20% 分位", bb["p"] < 0.2),
                ("中间", (bb["p"] >= 0.2) & (bb["p"] <= 0.8)),
                ("螺纹急涨 >80% 分位", bb["p"] > 0.8)):
    if m.sum():
        print(f"  {name:16s} n={m.sum():3d}: 3 月 {bb.loc[m, 'sh3'].median():+6.1%} / "
              f"6 月 {bb.loc[m, 'sh6'].median():+6.1%} / 12 月 {bb.loc[m, 'sh12'].median():+6.1%}")
print(f"螺纹 12 月变化分位 vs 上证 12 月前瞻 Spearman ρ={bb['p'].corr(bb['sh12'], method='spearman'):+.2f}")

print()
print("=" * 72)
print("C. 机制确认：同期相关（螺纹是地产需求温度计还是股市影子？）")
print("=" * 72)
sh_now = sh.pct_change(12).reindex(rb.index)
print(f"螺纹 12 月变化 vs 上证同期 12 月 ρ={rb12.corr(sh_now, method='spearman'):+.2f}")
if len(hp.dropna()) > 24:
    print(f"螺纹 12 月变化 vs 一线房价同比（同期）ρ={rb12.corr(hp, method='spearman'):+.2f}")
if len(re_idx.dropna()) > 24:
    print(f"螺纹 12 月变化 vs 国房景气 12 月变化 ρ={rb12.corr(re_idx.pct_change(12), method='spearman'):+.2f}")
if len(en.dropna()) > 24:
    print(f"螺纹 12 月变化 vs 能源 12 月变化（v45，同期）ρ={rb12.corr(en.pct_change(12), method='spearman'):+.2f}")

print()
print("=" * 72)
print("D. 半样本稳健性 + 极端事件")
print("=" * 72)
mid = bb.index[len(bb) // 2]
for lab, sub in (("前半", bb[bb.index < mid]), ("后半", bb[bb.index >= mid])):
    for name, m in (("急跌 <20%", sub["p"] < 0.2), ("急涨 >80%", sub["p"] > 0.8)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 6 月中位 {sub.loc[m, 'sh6'].median():+6.1%}")
top5 = rb12.nlargest(5)
print("史上最大 5 次螺纹 12 月涨幅后 12 月上证：")
for dt, v in top5.items():
    if dt in bb.index:
        print(f"  {dt.date()} 12 月 {v:+.0%} → 12 月 {bb.loc[dt, 'sh12']:+.1%}")
bot5 = rb12.nsmallest(5)
print("史上最深 5 次螺纹 12 月跌幅后 12 月上证：")
for dt, v in bot5.items():
    if dt in bb.index:
        print(f"  {dt.date()} 12 月 {v:+.0%} → 12 月 {bb.loc[dt, 'sh12']:+.1%}")

print()
print("=" * 72)
print("E. 当前画像")
print("=" * 72)
print(f"最新（{rb.index[-1].date()}）：螺纹 {rb.iloc[-1]:.0f} 元/吨 | 12 月 {rb12.iloc[-1]:+.1%}"
      f" | 滚动分位 {rb_pct.iloc[-1]:.0%}")
print(f"距 2021 顶 {rb.max():.0f} 为 {(rb.iloc[-1]/rb.max()-1):+.1%} | 距 2015 谷 {rb.min():.0f} 为 {(rb.iloc[-1]/rb.min()-1):+.1%}")
