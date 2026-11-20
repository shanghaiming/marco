"""检验 37：日历效应/季节性（上证 1997+ vs SPX 2004+，零新数据源）。

A. 月度季节性全景（每月历史收益）——春季躁动是否存在。
B. 子样本稳定性（前半 vs 后半）——季节性最常死在这里。
C. Sell in May（5-10 月 vs 11-4 月）两市场对照。
D. 当前月份画像 + 可操作性评估（费前 1 倍杠杆简单持有）。

运行：backend/.venv/bin/python3 research/batteries/validate37.py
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


sh = load("CN_SHCOMP")["1997-01-01":]
spx = load("US_SPX")

sh_m = sh.resample("ME").last()
sh_ret = sh_m.pct_change().dropna()
spx_m = spx.resample("ME").last()
spx_ret = spx_m.pct_change().dropna()

print("=" * 72)
print("A. 上证月度季节性（1997+，月收益）")
print("=" * 72)
rows = []
for m in range(1, 13):
    r = sh_ret[sh_ret.index.month == m]
    rows.append((m, len(r), r.mean(), r.median(), (r > 0).mean()))
df = pd.DataFrame(rows, columns=["月", "n", "均值", "中位", "胜率"]).set_index("月")
print((df * 1).assign(均值=df["均值"].map("{:+.1%}".format), 中位=df["中位"].map("{:+.1%}".format),
                      胜率=df["胜率"].map("{:.0%}".format)).to_string())
best = df["均值"].idxmax()
worst = df["均值"].idxmin()
print(f"\n最强月：{best} 月（{df.loc[best, '均值']:+.1%}）| 最弱月：{worst} 月（{df.loc[worst, '均值']:+.1%}）")
spr = sh_ret[sh_ret.index.month.isin([2, 3, 4])]
rest = sh_ret[~sh_ret.index.month.isin([2, 3, 4])]
print(f"春季躁动（2-4 月合计 {len(spr)} 月）：均值 {spr.mean():+.2%}/月 中位 {spr.median():+.2%}/月 "
      f"vs 其余 {rest.mean():+.2%}/月（差 {spr.mean() - rest.mean():+.2%}/月）")

print()
print("=" * 72)
print("B. 子样本稳定性（前半 1997-2011 vs 后半 2012-2026）——季节性的死因检验")
print("=" * 72)
h1 = sh_ret[sh_ret.index.year <= 2011]
h2 = sh_ret[sh_ret.index.year > 2011]
cmp_rows = []
for m in range(1, 13):
    r1 = h1[h1.index.month == m]
    r2 = h2[h2.index.month == m]
    cmp_rows.append((m, r1.mean(), r2.mean()))
cdf = pd.DataFrame(cmp_rows, columns=["月", "前半均值", "后半均值"]).set_index("月")
print(cdf.assign(前半均值=cdf["前半均值"].map("{:+.1%}".format), 后半均值=cdf["后半均值"].map("{:+.1%}".format)).to_string())
same_sign = ((cdf["前半均值"] > 0) == (cdf["后半均值"] > 0)).sum()
rho_season = cdf["前半均值"].corr(cdf["后半均值"], method="spearman")
print(f"\n两半符号一致 {same_sign}/12 月 | 前后半月度均值向量 Spearman ρ={rho_season:+.2f}")
spr1 = h1[h1.index.month.isin([2, 3, 4])].mean()
spr2 = h2[h2.index.month.isin([2, 3, 4])].mean()
print(f"春季躁动前半 {spr1:+.2%}/月 vs 后半 {spr2:+.2%}/月（其余月份前半 {h1[~h1.index.month.isin([2,3,4])].mean():+.2%} 后半 {h2[~h2.index.month.isin([2,3,4])].mean():+.2%}）")

print()
print("=" * 72)
print("C. Sell in May 两市场对照")
print("=" * 72)
for name, r in (("上证", sh_ret), ("SPX ", spx_ret)):
    may_oct = r[r.index.month.isin([5, 6, 7, 8, 9, 10])]
    nov_apr = r[~r.index.month.isin([5, 6, 7, 8, 9, 10])]
    print(f"{name}: 5-10 月 {may_oct.mean():+.2%}/月（胜率 {(may_oct > 0).mean():.0%}，n={len(may_oct)}）"
          f" vs 11-4 月 {nov_apr.mean():+.2%}/月（胜率 {(nov_apr > 0).mean():.0%}，n={len(nov_apr)}）"
          f" 差 {nov_apr.mean() - may_oct.mean():+.2%}/月")

print()
print("=" * 72)
print("D. 可操作性：季节性策略换手成本敏感性")
print("=" * 72)
# 只持有 11-4 月 vs 全年持有（上证，忽略成本/成本 0.1%/0.3% 每次换手）
yearly_all = (1 + sh_ret).groupby(sh_ret.index.year).prod() - 1
nov_apr_only = sh_ret[~sh_ret.index.month.isin([5, 6, 7, 8, 9, 10])]
yearly_seas = (1 + nov_apr_only).groupby(nov_apr_only.index.year).prod() - 1
print(f"全年持有：年化几何 {((1 + yearly_all).prod() ** (1 / len(yearly_all)) - 1):+.2%}")
print(f"仅持 11-4 月：年化几何 {((1 + yearly_seas).prod() ** (1 / len(yearly_all)) - 1):+.2%}（每年 2 次换手，"
      f"成本 0.3%/次 → 再扣 0.6%/年）")
print(f"当前月份（{sh_ret.index[-1].month} 月）历史均值 {df.loc[sh_ret.index[-1].month, '均值']:+.1%} / 胜率 {df.loc[sh_ret.index[-1].month, '胜率']:.0%}")
