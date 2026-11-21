"""检验 71：库存销售比——基钦周期温度计（零新数据）。

INV_SALES_RATIO（制造业库存/销售比，月频 1992+ 417 行）与
RETAIL_SALES（零售销售水平，月频 1992+ 418 行）成对在库。库存
周期（Kitchin cycle，3-4 年）是最短的宏观周期，也是「还有哪些
因素影响宏观」的正典答案：企业误判需求 → 累库 → 折价去库 →
周期底。v70 产能利用率建立了供给侧硬温度计，本族补第二条腿。
A. 体制：库存销售比年代中枢（长期下行=供应链效率革命）与当前。
B. 四相周期：库存销售比动量 × 需求（零售）动量 2×2 → 标普/CPI
   前瞻——主动去库（累库转去库×需求弱）应是周期底。
C. 水平带：expanding 分位（无前视）→ 标普/CPI 前瞻 + 半样本。
D. 领先结构：vs CPI / 产能利用率（v70 联动）/ 衰退窗口。
E. 当前画像：四相定位 + 与 v69/v70 象限合流。

运行：backend/.venv/bin/python3 research/batteries/validate71.py
"""
import sqlite3
import warnings

import pandas as pd

warnings.filterwarnings("ignore")
DB = "/home/muller/git/marco/backend/dev.db"


def load(code, how="ME") -> pd.Series:
    con = sqlite3.connect(DB)
    df = pd.read_sql(
        """SELECT t.timestamp, t.value FROM time_series t
        JOIN series_metadata s ON t.series_id=s.id JOIN indicator i ON s.indicator_id=i.id
        WHERE i.code=? ORDER BY t.timestamp""", con, params=(code,))
    con.close()
    ts = pd.to_datetime(df["timestamp"], utc=True)
    if isinstance(ts, pd.Series):
        ts = pd.DatetimeIndex(ts)
    s = pd.Series(df["value"].astype(float).values, index=ts.tz_convert(None))
    if how == "ME":
        s = s.resample("ME").mean()
    else:
        s = s.resample("ME").last()
    s.index = s.index.to_period("M").to_timestamp("M")
    return s[~s.index.duplicated(keep="last")]


inv = load("INV_SALES_RATIO")
ret = load("RETAIL_SALES")
cpi = load("CPIAUCSL").pct_change(12) * 100
cap = load("CAP_UTIL")
spx = load("US_SPX", how="last")

spxF12 = spx.shift(-12) / spx - 1
spxF6 = spx.shift(-6) / spx - 1
cpiF12 = cpi.shift(-12)
invMom3 = inv.diff(3)
retMom12 = ret.pct_change(12) * 100

print()
print("=" * 72)
print("A. 体制与分位（1992+）")
print("=" * 72)
print(f"库存销售比 n={len(inv)} 月（{inv.index.min().date()}→{inv.index.max().date()}）")
print(f"极值 [{inv.min():.2f}（{inv.idxmin().date()}）, {inv.max():.2f}（{inv.idxmax().date()}）]")
print("年代均值:", " ".join(f"{y}s:{inv[(inv.index.year >= y) & (inv.index.year < y + 10)].mean():.2f}" for y in range(1992, 2027, 10)))
expPct = inv.expanding(min_periods=60).apply(lambda x: (x <= x.iloc[-1]).mean(), raw=False)
print(f"当前 {inv.iloc[-1]:.2f}（{inv.index[-1].date()}，全史分位 {(inv < inv.iloc[-1]).mean():.0%}，expanding {expPct.iloc[-1]:.0%}）；3 月动量 {invMom3.iloc[-1]:+.2f}")
print(f"零售 12 月动量 {retMom12.iloc[-1]:+.1f}%（{ret.index[-1].date()}）")
print("库存销售比近 24 月(季检): " + " ".join(f"{d.date()}:{v:.2f}" for d, v in inv.tail(24).items() if d.month in (1, 4, 7, 10)))

print()
print("=" * 72)
print("B. 四相周期：库存动量 × 需求动量 → 标普/CPI 前瞻")
print("=" * 72)
bb = pd.concat([inv, invMom3, retMom12, spxF12, spxF6, cpiF12], axis=1,
               keys=["inv", "im", "rm", "sf", "s6", "cf"]).dropna()
print(f"可评 n={len(bb)}（{bb.index.min().date()}→{bb.index.max().date()}）")
acc = bb["im"] > 0  # 库存销售比上行 = 相对累库（供给超需求）
dem = bb["rm"] > bb["rm"].median()  # 需求强于样本中位
for lab, m in (("被动累库（累库×强需求）", acc & dem),
               ("主动累库（累库×弱需求）", acc & ~dem),
               ("主动去库（去库×弱需求）", ~acc & ~dem),
               ("被动去库（去库×强需求）", ~acc & dem)):
    if m.sum():
        print(f"  {lab:13s} n={m.sum():3d}: 标普 12 月 {bb.loc[m,'sf'].median():+6.1%}/{bb.loc[m,'sf'].gt(0).mean():.0%} | 6 月 {bb.loc[m,'s6'].median():+6.1%}/{bb.loc[m,'s6'].gt(0).mean():.0%} | CPI 12 月 {bb.loc[m,'cf'].median():+.1f}%")
mid = bb.index[len(bb) // 2]
for lab, sub in (("前半", bb[bb.index < mid]), ("后半", bb[bb.index >= mid])):
    for name, m in (("主动去库", (~sub["im"].gt(0)) & ~sub["rm"].gt(sub["rm"].median())),
                    ("被动去库", (~sub["im"].gt(0)) & sub["rm"].gt(sub["rm"].median()))):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 标普 12 月 {sub.loc[m,'sf'].median():+6.1%}/{sub.loc[m,'sf'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("C. 水平带：expanding 分位（无前视）→ 标普/CPI")
print("=" * 72)
cc = pd.concat([expPct, spxF12, cpiF12], axis=1, keys=["p", "sf", "cf"]).dropna()
print(f"可评 n={len(cc)}（expanding ≥60 月）")
for lab, m in (("极高 >80%", cc["p"] > 0.8), ("偏高 60-80%", (cc["p"] > 0.6) & (cc["p"] <= 0.8)),
               ("中带 40-60%", (cc["p"] > 0.4) & (cc["p"] <= 0.6)),
               ("偏低 20-40%", (cc["p"] > 0.2) & (cc["p"] <= 0.4)), ("极低 <20%", cc["p"] <= 0.2)):
    if m.sum():
        print(f"  {lab:9s} n={m.sum():3d}: 标普 12 月 {cc.loc[m,'sf'].median():+6.1%}/{cc.loc[m,'sf'].gt(0).mean():.0%} | CPI 12 月 {cc.loc[m,'cf'].median():+.1f}%")
midc = cc.index[len(cc) // 2]
for lab, sub in (("前半", cc[cc.index < midc]), ("后半", cc[cc.index >= midc])):
    for name, m in (("极高", sub["p"] > 0.8), ("极低", sub["p"] <= 0.2)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 标普 {sub.loc[m,'sf'].median():+6.1%}/{sub.loc[m,'sf'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("D. 领先结构与联动")
print("=" * 72)
for lag in (-6, 0, 6, 12):
    j = pd.concat([inv, cpi.shift(-lag)], axis=1).dropna()
    print(f"  库存销售比领先 {lag:+3d} 月 vs CPI: ρ={j.iloc[:, 0].corr(j.iloc[:, 1], method='spearman'):+.2f}")
jj = pd.concat([inv, cap], axis=1).dropna()
print(f"  库存销售比 vs 产能利用率同期 ρ={jj.iloc[:, 0].corr(jj.iloc[:, 1], method='spearman'):+.2f}（供给侧双计）")
# 极高库存在衰退窗口前后的浓度：极高月里 12 月内出现 20%+ 回撤的比例（用 spx -20% 代理不易，改看 12 月前瞻最差分位）
hi = cc["p"] > 0.8
if hi.sum():
    worst = cc.loc[hi, "sf"].quantile(0.1)
    print(f"  极高库存月标普 12 月前瞻最差 10% 分位: {worst:+.1%}（vs 全样本最差 10%: {cc['sf'].quantile(0.1):+.1%}）")

print()
print("=" * 72)
print("E. 当前画像（与 v69/v70 合流）")
print("=" * 72)
phase = ("累库" if invMom3.iloc[-1] > 0 else "去库") + "×" + ("强需求" if retMom12.iloc[-1] > retMom12.median() else "弱需求")
print(f"库存销售比 {inv.iloc[-1]:.2f}（expanding {expPct.iloc[-1]:.0%} 分位，3 月动量 {invMom3.iloc[-1]:+.2f}）× 零售 12 月动量 {retMom12.iloc[-1]:+.1f}% = {phase}")
print(f"对照：产能 {cap.iloc[-1]:.1f}（20% 分位）、CPI {cpi.dropna().iloc[-1]:.1f}%、EPU 96% 分位")
print(f"标普 12 月动量 {(spx.iloc[-1] / spx.iloc[-13] - 1):+.1%}")
