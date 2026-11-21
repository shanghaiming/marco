"""检验 70：产能利用率——通胀之源与美联储反应函数（零新数据）。

CAP_UTIL（制造业产能利用率，月频 1967+ 718 行）在库里全史在册。
经典框架：产能利用率 = 供给紧张度计——热运转（>82%）触发通胀、
闲置（<75%）伴随衰退；v69 已建立 EPU vs CAP_UTIL ρ=−0.55（高不
确定性 = 产能闲置）。本族检验：
A. 体制与分位：年代中枢、当前 expanding 分位。
B. 通胀之源：CAP_UTIL 分档 → CPI 6/12 月前瞻（美联储自己的框架，
   验它）；领先-同期-滞后 ρ 结构。
C. 股市前瞻：分档 → 标普 12 月（2004+ 共样本，诚实报告 n 薄）。
D. 美联储反应函数：高分位后 6/12 月 FEDFUNDS 变化 vs 其余。
E. 交叉：vs EPU（复认 −0.55）、vs UNRATE（Phillips 斜率）。
F. 稳健性：expanding 分位无前视 + 半样本。
G. 当前画像 + EPU×产能象限（不确定性×闲置的滞胀预警矩阵）。

运行：backend/.venv/bin/python3 research/batteries/validate70.py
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


cap = load("CAP_UTIL")
cpiL = load("CPIAUCSL")
cpi = cpiL.pct_change(12) * 100  # CPI 同比 %
ff = load("FEDFUNDS", how="last")
un = load("UNRATE", how="last")
epu = load("EPU")
spx = load("US_SPX", how="last")

cpiF6 = cpi.shift(-6)
cpiF12 = cpi.shift(-12)
spxF12 = spx.shift(-12) / spx - 1

print()
print("=" * 72)
print("A. 体制与分位（1967+）")
print("=" * 72)
print(f"n={len(cap)} 月（{cap.index.min().date()}→{cap.index.max().date()}）")
print(f"极值 [{cap.min():.1f}（{cap.idxmin().date()}）, {cap.max():.1f}（{cap.idxmax().date()}）] | 全史均值 {cap.mean():.1f}")
print("年代均值:", " ".join(f"{y}s:{cap[(cap.index.year >= y) & (cap.index.year < y + 10)].mean():.1f}" for y in range(1967, 2027, 10)))
print(f"当前 {cap.iloc[-1]:.1f}（{cap.index[-1].date()}，全史分位 {(cap < cap.iloc[-1]).mean():.0%}）")
expPct = cap.expanding(min_periods=60).apply(lambda x: (x <= x.iloc[-1]).mean(), raw=False)
print(f"当前 expanding 分位 {expPct.iloc[-1]:.0%}；12 月变化 {cap.iloc[-1] - cap.iloc[-13]:+.1f}pp")

print()
print("=" * 72)
print("B. 通胀之源：CAP_UTIL → CPI 6/12 月前瞻")
print("=" * 72)
bb = pd.concat([cap, cpi, cpiF6, cpiF12], axis=1, keys=["c", "n", "f6", "f12"]).dropna()
print(f"可评 n={len(bb)}（{bb.index.min().date()}→{bb.index.max().date()}）")
print(f"  同期 ρ（CAP vs CPI 同比）={bb['c'].corr(bb['n'], method='spearman'):+.2f}")
for lag in (-12, -6, 0, 6, 12):
    a = cap.copy()
    b = cpi.shift(-lag)
    j = pd.concat([a, b], axis=1).dropna()
    print(f"  CAP 领先 {lag:+3d} 月 vs CPI: ρ={j.iloc[:, 0].corr(j.iloc[:, 1], method='spearman'):+.2f}")
for lab, m in (("热运转 >82", bb["c"] > 82), ("正常 78-82", (bb["c"] > 78) & (bb["c"] <= 82)),
               ("偏冷 75-78", (bb["c"] > 75) & (bb["c"] <= 78)), ("闲置 <75", bb["c"] <= 75)):
    if m.sum():
        print(f"  {lab:9s} n={m.sum():3d}: CPI 此后6月 {bb.loc[m,'f6'].median() - bb.loc[m,'n'].median():+.1f}pp | 此后12月 {bb.loc[m,'f12'].median() - bb.loc[m,'n'].median():+.1f}pp | CPI 均值 {bb.loc[m,'n'].mean():.1f}%")
mid = bb.index[len(bb) // 2]
for lab, sub in (("前半", bb[bb.index < mid]), ("后半", bb[bb.index >= mid])):
    m = sub["c"] > 82
    if m.sum():
        print(f"  {lab} 热运转: n={m.sum():3d}: CPI 此后12月 {sub.loc[m,'f12'].median() - sub.loc[m,'n'].median():+.1f}pp")
    m2 = sub["c"] <= 75
    if m2.sum():
        print(f"  {lab} 闲置: n={m2.sum():3d}: CPI 此后12月 {sub.loc[m2,'f12'].median() - sub.loc[m2,'n'].median():+.1f}pp")

print()
print("=" * 72)
print("C. 股市前瞻：CAP_UTIL 分档 → 标普 12 月（2004+）")
print("=" * 72)
cc = pd.concat([cap, spxF12], axis=1, keys=["c", "f"]).dropna()
print(f"可评 n={len(cc)}（{cc.index.min().date()}→{cc.index.max().date()}——标普 2004+，n 薄诚实报告）")
for lab, m in (("热运转 >80%", cc["c"] > cc["c"].quantile(0.8)), ("正常 40-80%", (cc["c"] > cc["c"].quantile(0.4)) & (cc["c"] <= cc["c"].quantile(0.8))),
               ("闲置 <40%", cc["c"] <= cc["c"].quantile(0.4))):
    if m.sum():
        print(f"  {lab:9s} n={m.sum():3d}: 标普 12 月 {cc.loc[m,'f'].median():+6.1%} | 正比例 {cc.loc[m,'f'].gt(0).mean():.0%}")
midc = cc.index[len(cc) // 2]
for lab, sub in (("前半", cc[cc.index < midc]), ("后半", cc[cc.index >= midc])):
    for name, m in (("热运转", sub["c"] > sub["c"].quantile(0.8)), ("闲置", sub["c"] <= sub["c"].quantile(0.4))):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 标普 {sub.loc[m,'f'].median():+6.1%} | 正比例 {sub.loc[m,'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("D. 美联储反应函数：CAP_UTIL 高分位 → FEDFUNDS 变化")
print("=" * 72)
dd = pd.concat([cap, ff], axis=1, keys=["c", "ff"]).dropna()
for h in (6, 12):
    lag = dd["ff"].shift(-h) - dd["ff"]
    j = pd.concat([dd["c"], lag], axis=1).dropna()
    hi = j.iloc[:, 0] > j.iloc[:, 0].quantile(0.8)
    print(f"  {h} 月后利率变化: 高分位中位 {j.loc[hi.values, j.columns[1]].median():+.2f}pp（n={hi.sum()}）vs 其余 {j.loc[~hi.values, j.columns[1]].median():+.2f}pp（n={(~hi).sum()}）")
# 对照：CPI 高分位后的反应
jj = pd.concat([cpi, ff], axis=1, keys=["cpi", "ff"]).dropna()
lag12 = jj["ff"].shift(-12) - jj["ff"]
j2 = pd.concat([jj["cpi"], lag12], axis=1, keys=["cpi", "r"]).dropna()
hi2 = j2["cpi"] > j2["cpi"].quantile(0.8)
print(f"  对照 CPI 高分位 12 月后利率变化: 中位 {j2.loc[hi2, 'r'].median():+.2f}pp vs 其余 {j2.loc[~hi2, 'r'].median():+.2f}pp")

print()
print("=" * 72)
print("E. 交叉：EPU / UNRATE / INDPRO")
print("=" * 72)
ee = pd.concat([cap, epu], axis=1, keys=["c", "e"]).dropna()
print(f"  CAP_UTIL vs EPU 同期 ρ={ee['c'].corr(ee['e'], method='spearman'):+.2f}（v69 建立的 −0.55 复认）")
uu = pd.concat([cap, un], axis=1, keys=["c", "u"]).dropna()
print(f"  CAP_UTIL vs UNRATE 同期 ρ={uu['c'].corr(uu['u'], method='spearman'):+.2f}（Phillips 斜率）")
ip = load("INDPRO", how="last")
ii = pd.concat([cap, ip.pct_change(12)], axis=1).dropna()
print(f"  CAP_UTIL vs 工业生产 12 月动量 ρ={ii.iloc[:, 0].corr(ii.iloc[:, 1], method='spearman'):+.2f}")
# UNRATE 与 CAP_UTIL 相互领先（产能是否领先失业）
for lag in (0, 6, 12):
    j = pd.concat([cap, un.shift(-lag)], axis=1).dropna()
    print(f"  CAP 领先 {lag:+3d} 月 vs UNRATE: ρ={j.iloc[:, 0].corr(j.iloc[:, 1], method='spearman'):+.2f}")

print()
print("=" * 72)
print("F. 稳健性：expanding 分位（无前视）+ 半样本")
print("=" * 72)
ff2 = pd.concat([expPct, cpiF12], axis=1, keys=["p", "f"]).dropna()
print(f"可评 n={len(ff2)}（expanding ≥60 月）")
for lab, m in (("极高 >80%", ff2["p"] > 0.8), ("极低 <20%", ff2["p"] <= 0.2), ("其余", (ff2["p"] > 0.2) & (ff2["p"] <= 0.8))):
    if m.sum():
        print(f"  {lab:9s} n={m.sum():3d}: CPI 此后12月 {ff2.loc[m,'f'].median():+.1f}%（样本期 CPI 中位 {cpi.reindex(ff2.index).median():.1f}%）")
midf = ff2.index[len(ff2) // 2]
for lab, sub in (("前半", ff2[ff2.index < midf]), ("后半", ff2[ff2.index >= midf])):
    m = sub["p"] > 0.8
    if m.sum():
        print(f"  {lab} 极高: n={m.sum():3d}: CPI 此后12月 {sub.loc[m,'f'].median():+.1f}%")
    m2 = sub["p"] <= 0.2
    if m2.sum():
        print(f"  {lab} 极低: n={m2.sum():3d}: CPI 此后12月 {sub.loc[m2,'f'].median():+.1f}%")

print()
print("=" * 72)
print("G. 当前画像 + EPU×产能象限")
print("=" * 72)
print(f"CAP_UTIL {cap.iloc[-1]:.1f}（{cap.index[-1].date()}，expanding {expPct.iloc[-1]:.0%} 分位）；12 月变化 {cap.iloc[-1] - cap.iloc[-13]:+.1f}pp")
print(f"CPI 同比 {cpi.dropna().iloc[-1]:.1f}%；FEDFUNDS {ff.iloc[-1]:.2f}%；UNRATE {un.iloc[-1]:.1f}%")
print(f"EPU 月均 {epu.iloc[-1]:.0f}（{(epu < epu.iloc[-1]).mean():.0%} 分位）")
print("CAP_UTIL 近 18 月: " + " ".join(f"{d.date()}:{v:.1f}" for d, v in cap.tail(18).items() if d.month in (1, 4, 7, 10)))
# EPU 高 × CAP 低 = 滞胀预警象限的前瞻
gg = pd.concat([cap, epu, spxF12, cpiF12], axis=1, keys=["c", "e", "sf", "cf"]).dropna()
hiE = gg["e"] > gg["e"].quantile(0.8)
for lab, m in (("高EPU×产能低（<中位）", hiE & (gg["c"] <= gg["c"].median())),
               ("高EPU×产能高", hiE & (gg["c"] > gg["c"].median())),
               ("低EPU×产能高", (gg["e"] <= gg["e"].quantile(0.2)) & (gg["c"] > gg["c"].median())),
               ("低EPU×产能低", (gg["e"] <= gg["e"].quantile(0.2)) & (gg["c"] <= gg["c"].median()))):
    if m.sum():
        print(f"  {lab:16s} n={m.sum():3d}: 标普 12 月 {gg.loc[m,'sf'].median():+6.1%}/{gg.loc[m,'sf'].gt(0).mean():.0%} | CPI 12 月 {gg.loc[m,'cf'].median():+.1f}%")
print(f"当前象限: EPU {(epu < epu.iloc[-1]).mean():.0%} 分位 × CAP expanding {expPct.iloc[-1]:.0%} 分位")
