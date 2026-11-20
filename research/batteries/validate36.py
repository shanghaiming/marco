"""检验 36：美股 VIX 波动率体制——v35 中国结论的跨市场复现 + 方差风险溢价。

零新数据源：VIX（1990 起）+ US_SPX（2004 起）库内自算。
A. VIX 滚动分位 → SPX 12 月前瞻（复现 v35-A：水平是否同样零方向）。
B. VIX 动量（低波区上穿 6 月均线）→ 前瞻（复现 v35-B 核心规则「平静被打破」）。
C. VIX 极值事件（>90 分位）→ 3/6/12 月（美股「买恐慌」 vs 中国「高波非买点」）。
D. 方差风险溢价 VRP = VIX − RV20(已实现) → 前瞻（Bollerslev 2009 经典因子）。
E. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate36.py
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


vix = load("VIX")
spx = load("US_SPX")

vix_m = vix.resample("ME").last().dropna()
roll_pct = vix_m.rolling(60, min_periods=60).apply(
    lambda x: float((x[:-1] < x[-1]).mean()), raw=True)
ma6 = vix_m.rolling(6).mean()
spx_m = spx.resample("ME").last()
sh12 = spx_m.shift(-12) / spx_m - 1
sh6 = spx_m.shift(-6) / spx_m - 1
sh3 = spx_m.shift(-3) / spx_m - 1

print("=" * 72)
print(f"A. VIX 滚动 60 月分位体制 → SPX 12 月前瞻（复现 v35-A；n={len(vix_m)} 月）")
print("=" * 72)
bb = pd.concat([roll_pct, sh12.reindex(vix_m.index), sh6.reindex(vix_m.index)],
               axis=1, keys=["p", "sh12", "sh6"]).dropna()
print(f"可评样本 n={len(bb)}（{bb.index.min().date()}→{bb.index.max().date()}）")
for name, m in (("极低波 <20% 分位", bb["p"] < 0.2),
                ("中低波 [20,40)", (bb["p"] >= 0.2) & (bb["p"] < 0.4)),
                ("中波 [40,60)", (bb["p"] >= 0.4) & (bb["p"] < 0.6)),
                ("中高波 [60,80)", (bb["p"] >= 0.6) & (bb["p"] < 0.8)),
                ("高波 [80,90)", (bb["p"] >= 0.8) & (bb["p"] < 0.9)),
                ("极高波 >90% 分位", bb["p"] >= 0.9)):
    if m.sum():
        print(f"  {name:16s} n={m.sum():3d}: 12 月中位 {bb.loc[m, 'sh12'].median():+6.1%} "
              f"均值 {bb.loc[m, 'sh12'].mean():+6.1%} | 6 月中位 {bb.loc[m, 'sh6'].median():+6.1%}")
rho = bb["p"].corr(bb["sh12"], method="spearman")
print(f"VIX 滚动分位 vs SPX 12 月前瞻 Spearman ρ={rho:+.2f}（负=高波领先低收益）")

print()
print("=" * 72)
print("B. VIX 动量（月末 vs 6 月均线）→ 前瞻（复现 v35-B 低波平静被打破）")
print("=" * 72)
up = (vix_m > ma6).reindex(bb.index)
for name, m in (("VIX 上行", up == True), ("VIX 收敛", up == False)):
    if m.sum():
        print(f"  {name}: n={m.sum():3d}: 12 月中位 {bb.loc[m, 'sh12'].median():+6.1%} "
              f"均值 {bb.loc[m, 'sh12'].mean():+6.1%}")
for name, m in (("低波区(<40%)+VIX 上行", (bb["p"] < 0.4) & (up == True)),
                ("低波区+VIX 收敛", (bb["p"] < 0.4) & (up == False)),
                ("高波区(>60%)+VIX 上行", (bb["p"] > 0.6) & (up == True)),
                ("高波区+VIX 收敛", (bb["p"] > 0.6) & (up == False))):
    if m.sum():
        print(f"  {name}: n={m.sum():3d}: 12 月中位 {bb.loc[m, 'sh12'].median():+6.1%}")

print()
print("=" * 72)
print("C. VIX 极值事件（滚动分位 >90%）后 3/6/12 月——美股「买恐慌」检验")
print("=" * 72)
cc = pd.concat([bb, sh3.reindex(bb.index).rename("sh3")], axis=1).dropna()
hi = cc["p"] >= 0.9
print(f"极高波 n={hi.sum()}: 3 月中位 {cc.loc[hi, 'sh3'].median():+6.1%} / 6 月 {cc.loc[hi, 'sh6'].median():+6.1%} "
      f"/ 12 月 {cc.loc[hi, 'sh12'].median():+6.1%} vs 其余 12 月 {cc.loc[~hi, 'sh12'].median():+6.1%}")
yrs = sorted(set(cc.index[hi].year))
print(f"  事件年份：{yrs}")

print()
print("=" * 72)
print("D. 方差风险溢价 VRP = VIX − RV20(已实现) → SPX 前瞻（Bollerslev 因子）")
print("=" * 72)
ret = spx.pct_change()
rv20 = (ret.rolling(20).std() * (252 ** 0.5) * 100).resample("ME").last().dropna()
vrp = (vix_m - rv20).dropna()
vrp_pct = vrp.rolling(60, min_periods=60).apply(lambda x: float((x[:-1] < x[-1]).mean()), raw=True)
dd = pd.concat([vrp_pct, sh12.reindex(vrp.index), sh6.reindex(vrp.index)],
               axis=1, keys=["p", "sh12", "sh6"]).dropna()
print(f"VRP 样本 n={len(dd)}（{dd.index.min().date()}→{dd.index.max().date()}，均值 {vrp.mean():.1f}pp）")
for name, m in (("VRP 极低 <20%（恐慌定价≈实现，无溢价）", dd["p"] < 0.2),
                ("VRP 中间 [20,80]", (dd["p"] >= 0.2) & (dd["p"] <= 0.8)),
                ("VRP 极高 >80%（恐慌溢价远超实现）", dd["p"] > 0.8)):
    if m.sum():
        print(f"  {name:24s}: n={m.sum():3d}: 12 月中位 {dd.loc[m, 'sh12'].median():+6.1%} "
              f"均值 {dd.loc[m, 'sh12'].mean():+6.1%} | 6 月 {dd.loc[m, 'sh6'].median():+6.1%}")
rho_vrp = dd["p"].corr(dd["sh12"], method="spearman")
print(f"VRP 滚动分位 vs SPX 12 月前瞻 Spearman ρ={rho_vrp:+.2f}")

print()
print("=" * 72)
print("E. 当前画像")
print("=" * 72)
print(f"最新（{vix.index[-1].date()}）：VIX {vix.iloc[-1]:.1f} | 滚动 60 月分位 {roll_pct.iloc[-1]:.0%} | "
      f"vs 6 月均线 {'上行' if vix_m.iloc[-1] > ma6.iloc[-1] else '收敛'}（{vix_m.iloc[-1]:.1f} vs {ma6.iloc[-1]:.1f}）")
print(f"RV20 已实现 {rv20.iloc[-1]:.1f}% → VRP {vrp.iloc[-1]:+.1f}pp（滚动分位 {vrp_pct.iloc[-1]:.0%}）")
print(f"VRP 历史区间 [{vrp.min():+.1f}, {vrp.max():+.1f}]pp | 极端负溢价（已实现>VIX）月份占比 "
      f"{float((vrp < 0).mean()):.0%}")
