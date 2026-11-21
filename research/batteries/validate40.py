"""检验 40：实际利率→金价（经典负相关 + 2022+ 失效检验）。

零新数据源：DFII10（10Y TIPS 实际利率，2003+ 日频）+ IMF_GOLD（1992+ 月频）。
A. 实际利率 12 月变化 → 金价 12 月同期/前瞻（经典传导是否在样本内成立）。
B. 水平 vs 变化：实际利率水平分位 → 金价前瞻（老问题：水平还是动量携带信息）。
C. 体制断裂：2003-2021 vs 2022+ 相关系数对比（著名失效期）。
D. 滚动 60 月相关/beta 体制图 + 中国官方储备变化叠加（官方买盘解释失效）。
E. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate40.py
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


rr = load("DFII10").resample("ME").last().dropna()
au = load("IMF_GOLD")
au.index = au.index.to_period("M").to_timestamp("M")
au = au.reindex(sorted(set(rr.index) | set(au.index))).dropna()

rr_chg12 = rr.diff(12)
au12 = au.pct_change(12)
au12_fwd = au.shift(-12) / au - 1

print("=" * 72)
print("A. 实际利率 12 月变化 → 金价（同期 vs 前瞻，2003+）")
print("=" * 72)
aa = pd.concat([rr_chg12, au12, au12_fwd], axis=1, keys=["rr", "au_same", "au_fwd"]).dropna()
print(f"样本 n={len(aa)}（{aa.index.min().date()}→{aa.index.max().date()}）")
print(f"同期 ρ = {aa['rr'].corr(aa['au_same'], method='spearman'):+.2f}（经典预期为负）")
print(f"前瞻 12 月 ρ = {aa['rr'].corr(aa['au_fwd'], method='spearman'):+.2f}")
for name, m in (("实际利率急升 >80% 分位", aa["rr"] > aa["rr"].quantile(0.8)),
                ("实际利率急降 <20% 分位", aa["rr"] < aa["rr"].quantile(0.2))):
    if m.sum():
        print(f"  {name}: n={m.sum():3d}: 金价同期 {aa.loc[m, 'au_same'].median():+6.1%} | "
              f"前瞻 12 月 {aa.loc[m, 'au_fwd'].median():+6.1%}")

print()
print("=" * 72)
print("B. 实际利率水平分位 → 金价前瞻（水平 vs 变量）")
print("=" * 72)
lvl_pct = rr.rolling(60, min_periods=60).apply(lambda x: float((x[:-1] < x[-1]).mean()), raw=True)
bb = pd.concat([lvl_pct, au12_fwd.reindex(rr.index)], axis=1, keys=["p", "au_fwd"]).dropna()
for name, m in (("实际利率极高 >80%", bb["p"] > 0.8), ("中间", (bb["p"] >= 0.2) & (bb["p"] <= 0.8)),
                ("实际利率极低 <20%", bb["p"] < 0.2)):
    if m.sum():
        print(f"  {name:14s} n={m.sum():3d}: 金价 12 月前瞻中位 {bb.loc[m, 'au_fwd'].median():+6.1%}")
print(f"水平分位 ρ = {bb['p'].corr(bb['au_fwd'], method='spearman'):+.2f}")

print()
print("=" * 72)
print("C. 体制断裂：2003-2021 vs 2022+ 同期相关")
print("=" * 72)
for lab, sub in (("2003-2021", aa[aa.index < "2022-01-01"]), ("2022+", aa[aa.index >= "2022-01-01"])):
    print(f"  {lab}: 同期 ρ = {sub['rr'].corr(sub['au_same'], method='spearman'):+.2f}（n={len(sub)}）")

print()
print("=" * 72)
print("D. 滚动 60 月相关体制 + 中国官方储备变化叠加")
print("=" * 72)
roll_corr = rr_chg12.rolling(60).corr(au12.reindex(rr.index))
roll_beta = rr_chg12.rolling(60).apply(
    lambda x: None, raw=False) if False else None
# 用简单滚动协方差/方差算 beta
cov = pd.concat([rr_chg12.rename("r"), au12.reindex(rr.index).rename("a")], axis=1).rolling(60).cov()
beta_m = (cov.loc[(slice(None), "r"), "a"] / cov.loc[(slice(None), "r"), "r"]).reset_index(level=1, drop=True)
beta_m = beta_m[~beta_m.index.duplicated()]
cn_gold = load("CN_GOLD_RESERVES")
cn_gold.index = cn_gold.index.to_period("M").to_timestamp("M")
cn_chg24 = cn_gold.pct_change(24) * 100
for yr in range(2019, 2027):
    sel = roll_corr[roll_corr.index.year == yr]
    if len(sel):
        cg = cn_chg24[cn_chg24.index.year == yr].iloc[-1] if (cn_chg24.index.year == yr).any() else float("nan")
        print(f"  {yr}: 滚动相关 {sel.iloc[-1]:+.2f} | beta {beta_m[sel.index[-1]]:+.2f} | 中国储备 24 月 {cg:+.1f}%")

print()
print("=" * 72)
print("E. 当前画像")
print("=" * 72)
print(f"最新（{rr.index[-1].date()}）：10Y 实际利率 {rr.iloc[-1]:+.2f}% | 12 月变化 {rr_chg12.iloc[-1]:+.2f}pp"
      f" | 滚动 60 月分位 {lvl_pct.iloc[-1]:.0%}")
print(f"金价（{au.index[-1].date()}）{au.iloc[-1]:.0f} | 12 月 {(au.iloc[-1]/au.iloc[-13]-1):+.1%} | "
      f"滚动相关 {roll_corr.iloc[-1]:+.2f}")
print(f"中国官方储备 24 月变化 {(cn_gold.iloc[-1]/cn_gold.iloc[-25]-1)*100:+.1f}%（{cn_gold.index[-1].date()}）")
