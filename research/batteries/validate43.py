"""检验 43：两融杠杆体制——融资余额（杠杆资金）与维持担保比例（强平距离）。

CN_MARGIN_BALANCE 2012-09 起日频（亿元）；水平有 secular 趋势（2012 年 700 亿 →
2.2 万亿），同 v42 教训用 12 月变化 + 滚动分位去趋势。
A. 融资余额体制：12 月变化分布 + 与上证同期相关（杠杆追价还是领先？）。
B. 杠杆急增/急撤（12 月变化滚动 60 月分位）→ 上证 3/6/12 月前瞻。
C. 维持担保比例体制：低区（强平临近）→ 上证前瞻。
D. 半样本稳健性 + 2015 杠杆牛切片。
E. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate43.py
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


mg = load("CN_MARGIN_BALANCE").resample("ME").last().dropna()
mt = load("CN_MARGIN_MAINT").resample("ME").last().dropna()
sh = load("CN_SHCOMP").resample("ME").last().reindex(mg.index)

mg12 = mg.pct_change(12)
mg_pct = mg12.rolling(60, min_periods=60).apply(lambda x: float((x[:-1] < x[-1]).mean()), raw=True)
sh3 = sh.shift(-3) / sh - 1
sh6 = sh.shift(-6) / sh - 1
sh12 = sh.shift(-12) / sh - 1

print("=" * 72)
print("A. 融资余额体制（2012-09 起）")
print("=" * 72)
print(f"样本 n={len(mg)} 月（{mg.index.min().date()}→{mg.index.max().date()}）")
print(f"水平：2012-09 {mg.iloc[0]:.0f} 亿 → 峰 {mg.max():.0f} 亿（{mg.idxmax().date()}）→ 当前 {mg.iloc[-1]:.0f} 亿")
print(f"12 月变化中位 {mg12.median():+.1%} | 急增 >50% 占比 {(mg12 > 0.5).mean():.1%} | 急撤 <-20% 占比 {(mg12 < -0.2).mean():.1%}")
same = pd.concat([mg12, sh.pct_change(12)], axis=1, keys=["mg", "sh"]).dropna()
print(f"融资 12 月变化 vs 上证 12 月变化 同期 ρ = {same['mg'].corr(same['sh'], method='spearman'):+.2f}"
      f"（高=杠杆追价，滞后确认）")
lead = pd.concat([mg12, sh12], axis=1, keys=["mg", "sh12"]).dropna()
print(f"融资 12 月变化 vs 上证随后 12 月 ρ = {lead['mg'].corr(lead['sh12'], method='spearman'):+.2f}")

print()
print("=" * 72)
print("B. 杠杆急增/急撤（12 月变化滚动 60 月分位）→ 上证 3/6/12 月前瞻")
print("=" * 72)
bb = pd.concat([mg_pct, sh3, sh6, sh12], axis=1, keys=["p", "sh3", "sh6", "sh12"]).dropna()
print(f"可评样本 n={len(bb)}（{bb.index.min().date()}→{bb.index.max().date()}）")
for name, m in (("杠杆急撤 <20% 分位", bb["p"] < 0.2),
                ("中间", (bb["p"] >= 0.2) & (bb["p"] <= 0.8)),
                ("杠杆急增 >80% 分位", bb["p"] > 0.8)):
    if m.sum():
        print(f"  {name:14s} n={m.sum():3d}: 3 月 {bb.loc[m, 'sh3'].median():+6.1%} / "
              f"6 月 {bb.loc[m, 'sh6'].median():+6.1%} / 12 月 {bb.loc[m, 'sh12'].median():+6.1%}")
print(f"分位 vs 上证 12 月前瞻 Spearman ρ={bb['p'].corr(bb['sh12'], method='spearman'):+.2f}")

print()
print("=" * 72)
print("C. 维持担保比例体制（低=强平临近）→ 上证前瞻")
print("=" * 72)
mt_pct = mt.rolling(60, min_periods=60).apply(lambda x: float((x[:-1] < x[-1]).mean()), raw=True)
cc = pd.concat([mt_pct, sh12], axis=1, keys=["p", "sh12"]).dropna()
for name, m in (("担保比例极低 <20%（强平压力）", cc["p"] < 0.2),
                ("中间", (cc["p"] >= 0.2) & (cc["p"] <= 0.8)),
                ("担保比例极高 >80%（安全垫厚）", cc["p"] > 0.8)):
    if m.sum():
        print(f"  {name:22s} n={m.sum():3d}: 上证 12 月中位 {cc.loc[m, 'sh12'].median():+6.1%}")
print(f"分位 ρ={cc['p'].corr(cc['sh12'], method='spearman'):+.2f}")
lo5 = mt.nsmallest(5)
print("史上最低 5 个月担保比例：")
for dt, v in lo5.items():
    tag = f" → 12 月 {sh12[dt]:+.1%}" if dt in sh12.index and pd.notna(sh12.get(dt)) else ""
    print(f"  {dt.date()} {v:.0f}%{tag}")

print()
print("=" * 72)
print("D. 半样本稳健性 + 2015 杠杆牛切片")
print("=" * 72)
mid = bb.index[len(bb) // 2]
for lab, sub in (("前半", bb[bb.index < mid]), ("后半", bb[bb.index >= mid])):
    for name, m in (("急撤 <20%", sub["p"] < 0.2), ("急增 >80%", sub["p"] > 0.8)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 12 月中位 {sub.loc[m, 'sh12'].median():+6.1%}")
sl15 = mg12["2015-01-01":"2015-12-31"]
print(f"2015 杠杆牛：融资 12 月变化 {sl15.min():+.0%}→{sl15.max():+.0%}，"
      f"峰值月 {mg['2015'].idxmax().date()} {mg['2015'].max():.0f} 亿；"
      f"随后 2015-08 上证 {sh['2015-08'].iloc[-1] / sh['2015-06'].iloc[-1] - 1:+.1%}（6→8 月）")

print()
print("=" * 72)
print("E. 当前画像")
print("=" * 72)
print(f"最新（{mg.index[-1].date()}）：融资余额 {mg.iloc[-1]:.0f} 亿 | 12 月 {(mg.iloc[-1]/mg.iloc[-13]-1):+.1%}"
      f"（滚动分位 {mg_pct.iloc[-1]:.0%}）")
print(f"维持担保比例 {mt.iloc[-1]:.0f}%（滚动分位 {mt_pct.iloc[-1]:.0%}，历史区间 [{mt.min():.0f}, {mt.max():.0f}]）")
print(f"融资余额距 2015 峰 {mg.max():.0f} 亿为 {(mg.iloc[-1]/mg.max()-1):+.1%}（注意 2015 峰为存量高杠杆，"
      f"当前市场容量已数倍于当时）")
