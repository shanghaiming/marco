"""检验 35：上证已实现波动率体制（RV20，1997 涨跌停后 7200+ 交易日）。

零新数据源：CN_SHCOMP 日频库内自算。
A. RV 滚动分位体制 → 上证 12 月前瞻（低波溢价 vs 高波惩罚）。
B. 波动率动量（RV 突破自身 6 月均线）→ 短/中期前瞻。
C. 高波极值事件（滚动分位 >90%）后的 3/6/12 月——恐慌出清还是持续恶化。
D. 与 ERP/Shibor 的交互：低波 + 股便宜是否双击。
E. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate35.py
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


sh = load("CN_SHCOMP")
sh = sh[sh.index >= "1997-01-01"]  # 涨跌停制度（1996-12）之后，剔除早期无约束年代
ret = sh.pct_change()
rv = (ret.rolling(20).std() * (252 ** 0.5) * 100).dropna()

# 月频采样（月末）+ 滚动 60 月分位（无前视）
rv_m = rv.resample("ME").last().dropna()
roll_pct = rv_m.rolling(60, min_periods=60).apply(
    lambda x: float((x[:-1] < x[-1]).mean()), raw=True)
sh_m = sh.resample("ME").last()
sh12 = sh_m.shift(-12) / sh_m - 1
sh6 = sh_m.shift(-6) / sh_m - 1
sh3 = sh_m.shift(-3) / sh_m - 1

print("=" * 72)
print(f"A. RV20 滚动 60 月分位体制 → 上证前瞻（1997+，n={len(rv_m)} 月）")
print("=" * 72)
bb = pd.concat([roll_pct, sh12.reindex(rv_m.index), sh6.reindex(rv_m.index)],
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
print(f"RV 滚动分位 vs 上证 12 月前瞻 Spearman ρ={rho:+.2f}（负=低波领先高收益）")

print()
print("=" * 72)
print("B. 波动率动量（RV 月末 vs 自身 6 月均线）→ 前瞻")
print("=" * 72)
rv_ma6 = rv_m.rolling(6).mean()
rising = (rv_m > rv_ma6).reindex(bb.index)
for name, m in (("RV 上行（波动放大）", rising == True), ("RV 下行（波动收敛）", rising == False)):
    if m.sum():
        print(f"  {name}: n={m.sum():3d}: 12 月中位 {bb.loc[m, 'sh12'].median():+6.1%} "
              f"均值 {bb.loc[m, 'sh12'].mean():+6.1%}")
# 动量在体制内是否有效：低波区内再分上行/下行
low = bb["p"] < 0.4
for name, m in (("低波区+RV 仍在放大", low & (rising == True)),
                ("低波区+RV 收敛", low & (rising == False)),
                ("高波区+RV 仍在放大", (bb["p"] >= 0.6) & (rising == True)),
                ("高波区+RV 收敛", (bb["p"] >= 0.6) & (rising == False))):
    if m.sum():
        print(f"  {name}: n={m.sum():3d}: 12 月中位 {bb.loc[m, 'sh12'].median():+6.1%}")

print()
print("=" * 72)
print("C. 极高波事件（滚动分位 >90%）后 3/6/12 月——恐慌出清？")
print("=" * 72)
hi = bb["p"] >= 0.9
cc = pd.concat([bb, sh3.reindex(bb.index).rename("sh3")], axis=1).dropna()
hi3 = cc["p"] >= 0.9
print(f"极高波 n={hi3.sum()}: 3 月中位 {cc.loc[hi3, 'sh3'].median():+6.1%} / 6 月 {cc.loc[hi3, 'sh6'].median():+6.1%} "
      f"/ 12 月 {cc.loc[hi3, 'sh12'].median():+6.1%} vs 其余 12 月 {cc.loc[~hi3, 'sh12'].median():+6.1%}")
# 事件样本的年代聚集
yrs = sorted(set(cc.index[hi3].year))
print(f"  事件年份：{yrs}")
# 极高波 + 仍在低位反弹 vs 持续：事件后 RV 是否快速回落（收敛）决定命运？
post_fall = cc["p"].shift(3) >= 0.9  # 3 月前是极高波
falling_now = (rv_m < rv_ma6).reindex(cc.index)
for name, m in (("极高波后 3 月 + RV 已收敛", post_fall & (falling_now == True)),
                ("极高波后 3 月 + RV 仍上行", post_fall & (falling_now == False))):
    if m.sum():
        print(f"  {name}: n={m.sum():3d}: 后续 12 月中位 {cc.loc[m, 'sh12'].median():+6.1%}")

print()
print("=" * 72)
print("D. 低波 × ERP 便宜 双击检验（2005+）")
print("=" * 72)
pe = load("CN_SHCOMP_PE").resample("ME").last()
cn10 = load("CN_YIELD_10Y").resample("ME").last()
erp = (100 / pe - cn10).dropna()
erp_pct = erp.rolling(60, min_periods=60).apply(lambda x: float((x[:-1] < x[-1]).mean()), raw=True)
dd = pd.concat([roll_pct, erp_pct, sh12], axis=1, keys=["rvp", "erpp", "sh12"]).dropna()
for name, m in (("低波(<40%) + 股便宜(ERP>60%分位)", (dd["rvp"] < 0.4) & (dd["erpp"] > 0.6)),
                ("低波 + 股贵(ERP<40%)", (dd["rvp"] < 0.4) & (dd["erpp"] < 0.4)),
                ("高波(>60%) + 股便宜", (dd["rvp"] > 0.6) & (dd["erpp"] > 0.6)),
                ("高波 + 股贵", (dd["rvp"] > 0.6) & (dd["erpp"] < 0.4))):
    if m.sum():
        print(f"  {name:24s}: n={m.sum():3d}: 12 月中位 {dd.loc[m, 'sh12'].median():+6.1%}")

print()
print("=" * 72)
print("E. 当前画像")
print("=" * 72)
cur = rv.iloc[-1]
cur_pct = roll_pct.iloc[-1]
print(f"最新 RV20（{rv.index[-1].date()}）：{cur:.1f}% 年化 | 滚动 60 月分位 {cur_pct:.0%} | 全样本分位 "
      f"{float((rv_m < cur).mean()):.0%}")
hist_2014 = rv_m[rv_m.index.year == 2014].min()
hist_2017 = rv_m[rv_m.index.year == 2017].min()
print(f"历史可比低波底：2014 年内最低 {hist_2014:.1f}% / 2017 最低 {rv_m[rv_m.index.year == 2017].min():.1f}%")
