"""检验 41：中国股债相关性体制（滚动相关作为 risk-on/off 元信号）。

零新数据源：CN_SHCOMP × CN_YIELD_10Y（库内日频转月）。
A. 滚动 24 月股债相关性体制的分布与年代（正相关=流动性/通胀冲击体制，
   负相关=增长驱动体制）。
B. 相关性体制 → 上证 12 月前瞻（正相关的年代是坏年代？）。
C. 相关性体制 → 债市（10Y 变化）前瞻（体制对债的保护性）。
D. 体制切换事件（相关从负转正/正转负）后市场表现。
E. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate41.py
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


sh = load("CN_SHCOMP")["2003-01-01":].resample("ME").last().pct_change()
y10 = load("CN_YIELD_10Y")["2003-01-01":].resample("ME").last().diff()

sh_m = load("CN_SHCOMP")["2003-01-01":].resample("ME").last()
corr = sh.rolling(24).corr(y10).dropna()

print("=" * 72)
print("A. 滚动 24 月股债相关体制分布（2003+，正相关=股债同跌/同涨）")
print("=" * 72)
print(f"样本 n={len(corr)}（{corr.index.min().date()}→{corr.index.max().date()}）")
print(f"均值 {corr.mean():+.2f} | 正相关月份占比 {(corr > 0).mean():.0%} | "
      f">+0.3 强正相关 {(corr > 0.3).mean():.0%} | <−0.3 强负相关 {(corr < -0.3).mean():.0%}")
print("年代均值：")
print(corr.groupby(corr.index.year).mean().round(2).to_string())

print()
print("=" * 72)
print("B. 相关性体制 → 上证 12 月前瞻")
print("=" * 72)
sh12 = (sh_m.shift(-12) / sh_m - 1).reindex(corr.index)
bb = pd.concat([corr, sh12], axis=1, keys=["c", "sh12"]).dropna()
for name, m in (("强正相关 >+0.3（冲击体制）", bb["c"] > 0.3),
                ("中间", (bb["c"] >= -0.3) & (bb["c"] <= 0.3)),
                ("强负相关 <−0.3（增长驱动）", bb["c"] < -0.3)):
    if m.sum():
        print(f"  {name:20s} n={m.sum():3d}: 上证 12 月中位 {bb.loc[m, 'sh12'].median():+6.1%}")
print(f"体制值 vs 上证前瞻 ρ={bb['c'].corr(bb['sh12'], method='spearman'):+.2f}")

print()
print("=" * 72)
print("C. 体制 → 债市 12 月（10Y 下行 = 债涨）前瞻：股债切换的保护性")
print("=" * 72)
y10_m = load("CN_YIELD_10Y")["2003-01-01":].resample("ME").last()
y12 = (y10_m.shift(-12) - y10_m).reindex(corr.index)
cc = pd.concat([corr, y12], axis=1, keys=["c", "y12"]).dropna()
for name, m in (("强正相关 >+0.3", cc["c"] > 0.3), ("强负相关 <−0.3", cc["c"] < -0.3)):
    if m.sum():
        print(f"  {name}: n={m.sum():3d}: 10Y 12 月变化中位 {cc.loc[m, 'y12'].median():+.0f}bp"
              f"（负=债涨）")

print()
print("=" * 72)
print("D. 体制切换事件（|相关|穿越 ±0.3）后 12 月上证")
print("=" * 72)
sig = (corr > 0.3).astype(int) - (corr < -0.3).astype(int)
switch = sig.diff().fillna(0)
ev = switch[switch != 0]
print(f"切换事件 {len(ev)} 次")
for dt, v in ev.items():
    if dt in bb.index:
        fwd = bb.loc[dt, "sh12"]
        lab = "→强正相关" if v == 1 else "→强负相关"
        print(f"  {dt.date()} {lab}: 后 12 月上证 {fwd:+.1%}")

print()
print("=" * 72)
print("E. 当前画像")
print("=" * 72)
print(f"当前滚动 24 月股债相关 {corr.iloc[-1]:+.2f}（{corr.index[-1].date()}）")
recent = corr.tail(12)
print(f"近 12 月区间 [{recent.min():+.2f}, {recent.max():+.2f}]，均值 {recent.mean():+.2f}")
