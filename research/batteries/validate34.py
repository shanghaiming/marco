"""检验 34：股债性价比族（ERP = 上证 E/P − CN 10Y，2005-04 起 260 月）。

A. ERP 分位 → 上证 12 月前瞻（格雷厄姆法则中国版）。
B. ERP 极值事件（>80% 分位 = 股极便宜 / <20% = 股极贵）。
C. ERP vs 债券（跷跷板检验）。
D. 当前画像与历史对照。

运行：backend/.venv/bin/python3 research/batteries/validate34.py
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


pe = load("CN_SHCOMP_PE").resample("ME").last()
cn10 = load("CN_YIELD_10Y").resample("ME").last()
sh = load("CN_SHCOMP").resample("ME").last()

erp = (100 / pe - cn10).dropna()
sh12 = (sh.shift(-12) / sh - 1)
sh24 = (sh.shift(-24) / sh - 1)

print("=" * 72)
print("A. ERP 分位 → 上证前瞻（2005+）")
print("=" * 72)
# 滚动分位（只用历史，无前视）：当前 ERP 在过去 60 月中的分位
roll_pct = erp.rolling(60, min_periods=60).apply(lambda x: float((x[:-1] < x[-1]).mean()), raw=True)
bb = pd.concat([roll_pct, sh12.reindex(erp.index), sh24.reindex(erp.index)],
               axis=1, keys=["p", "sh12", "sh24"]).dropna()
print(f"可评样本 n={len(bb)}（{bb.index.min().date()}→{bb.index.max().date()}，滚动 60 月分位）")
for name, m in (("股极便宜 >80% 分位", bb["p"] > 0.8), ("中间", (bb["p"] >= 0.2) & (bb["p"] <= 0.8)),
                ("股极贵 <20% 分位", bb["p"] < 0.2)):
    if m.sum():
        print(f"  {name:16s} n={m.sum():3d}: 上证 12 月中位 {bb.loc[m, 'sh12'].median():+.1%} "
              f"均值 {bb.loc[m, 'sh12'].mean():+.1%} 24 月中位 {bb.loc[m, 'sh24'].median():+.1%}")
rho = bb["p"].corr(bb["sh12"], method="spearman")
print(f"ERP 滚动分位 vs 上证 12 月前瞻 Spearman ρ={rho:+.2f}")

print()
print("=" * 72)
print("B. ERP 水平极值（绝对值口径，pp）")
print("=" * 72)
cc = pd.concat([erp, sh12.reindex(erp.index)], axis=1, keys=["e", "sh12"]).dropna()
q80, q20 = cc["e"].quantile(0.8), cc["e"].quantile(0.2)
for name, m in ((f"ERP > {q80:.1f}pp（80 分位上）", cc["e"] > q80), (f"ERP < {q20:.1f}pp（20 分位下）", cc["e"] < q20)):
    if m.sum():
        yrs = sorted(set(cc.index[m].year))
        print(f"  {name}: n={m.sum()} → 上证 12 月中位 {cc.loc[m, 'sh12'].median():+.1%}（年份 {yrs[:8]}{'…' if len(yrs) > 8 else ''}）")

print()
print("=" * 72)
print("C. 股债跷跷板")
print("=" * 72)
y12 = cn10.shift(-12) - cn10
dd = pd.concat([erp, y12.reindex(erp.index)], axis=1, keys=["e", "y"]).dropna()
cheap = dd["e"] > q80
print(f"股极便宜期（ERP>80 分位）10Y 国债 12 月变化中位 {dd.loc[cheap, 'y'].median():+.0f}bp vs 其余 "
      f"{dd.loc[~cheap, 'y'].median():+.0f}bp（正=债跌=跷跷板）")

print()
print("=" * 72)
print("D. 当前画像")
print("=" * 72)
cur = erp.iloc[-1]
pct = float((erp < cur).mean())
print(f"最新（{erp.index[-1].date()}）：PE {pe.iloc[-1]:.1f} → E/P {100/pe.iloc[-1]:.2f}% − 10Y {cn10.iloc[-1]:.2f}% "
      f"= ERP {cur:+.2f}pp")
print(f"ERP 全样本分位 {pct:.0%}（{erp.index[0].date()} 起，区间 [{erp.min():+.1f}, {erp.max():+.1f}]pp）")
print(f"滚动 60 月分位 {roll_pct.iloc[-1]:.0%}")
hist_high = erp.idxmax()
print(f"历史最高 {erp.max():+.2f}pp（{hist_high.date()}）——当前距峰值 {cur - erp.max():+.2f}pp")
