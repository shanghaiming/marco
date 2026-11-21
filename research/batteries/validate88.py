"""检验 88：信贷周期族——银行信贷×消费信贷×信贷/GDP（零新数据）。

BANK_CREDIT（银行信贷，1973+ 2811 周 0 null）、BANK_LOANS（同源）、
CONSUMER_CREDIT（消费信贷，1943+ 1005 月 0 null = 83 年世纪腿）、
CREDIT_TO_GDP（信贷/GDP，1973+ 948 观测 = BIS 式 credit gap 原料）。
理论位：金融周期 literature 的核心主张——信贷缺口（credit-to-GDP
偏离趋势）是衰退与危机的最强领先指标之一（BIS/IMF/新世纪周期
学派）；信用扩张的终止先于实体衰退；与 v29 中国杠杆周期对话
（中国版信用脉冲对 GDP 4 季前瞻 ρ+0.48——美国版同构否？）；
与 v81 消费族对话（消费信贷是消费的融资腿——谁驱动谁）。
A. 体制：三腿年代中枢；信贷/GDP 的长期斜率（金融化）。
B. 主检（引擎候选）：信贷/GDP 缺口带（HP 趋势偏离）→ 标普 12 月
   前瞻 + 半样本 + NBER 衰退捕捉。
C. 消费信贷世纪腿：YoY 带 → 标普；去杠杆段（YoY<0）画像。
D. 银行信贷：YoY 带 → 标普；信贷收缩与 NBER。
E. 机制：信贷 vs 失业/GS10/曲线；消费信贷 vs 零售（v81 链）。
F. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate88.py
"""
import sqlite3
import warnings

import pandas as pd

warnings.filterwarnings("ignore")
DB = "/home/muller/git/marco/backend/dev.db"

NBER = [("1969-12", "1970-11"), ("1973-11", "1975-03"), ("1980-01", "1980-07"),
        ("1981-07", "1982-11"), ("1990-07", "1991-03"), ("2001-03", "2001-11"),
        ("2007-12", "2009-06"), ("2020-02", "2020-04")]
NBER_STARTS = [pd.Period(s, freq="M").to_timestamp("M") for s, _ in NBER]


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
    s = pd.Series(df["value"].astype(float).values, index=ts.tz_convert(None)).dropna()
    s = s.resample("ME").last() if how == "last" else s.resample("ME").mean()
    s.index = s.index.to_period("M").to_timestamp("M")
    return s[~s.index.duplicated(keep="last")]


bc = load("BANK_CREDIT")                       # 周频 → 月均
cc = load("CONSUMER_CREDIT", how="last")       # 月末
cg = load("CREDIT_TO_GDP")                     # 信贷/GDP（周频→月均）
gdp = load("GDP", how="last")
unrate = load("UNRATE", how="last")
gs10 = load("GS10")
spx = load("US_SPX", how="last")
retail = load("RETAIL_SALES", how="last")
rec = load("USREC", how="last").dropna()
spxF12 = spx.shift(-12) / spx - 1

bcY = bc.pct_change(12) * 100
ccY = cc.pct_change(12) * 100

print()
print("=" * 72)
print("A. 体制：三腿 + 金融化斜率")
print("=" * 72)
print(f"银行信贷 n={len(bc)}；YoY n={len(bcY.dropna())}；当前 {bcY.iloc[-1]:+.1f}% | "
      f"极值 [{bcY.min():+.1f}（{bcY.idxmin().date()}）, {bcY.max():+.1f}（{bcY.idxmax().date()}）]")
print("银行信贷 YoY 年代:", " ".join(
    f"{y}s:{bcY[(bcY.index.year >= y) & (bcY.index.year < y + 10)].mean():+.1f}%"
    for y in range(1974, 2026, 10) if len(bcY[(bcY.index.year >= y) & (bcY.index.year < y + 10)].dropna())))
print(f"消费信贷 n={len(cc)}（{cc.index.min().date()}→{cc.index.max().date()}）；YoY 当前 {ccY.iloc[-1]:+.1f}% | "
      f"极值 [{ccY.min():+.1f}（{ccY.idxmin().date()}）, {ccY.max():+.1f}（{ccY.idxmax().date()}）]")
print("消费信贷 YoY 年代:", " ".join(
    f"{y}s:{ccY[(ccY.index.year >= y) & (ccY.index.year < y + 10)].mean():+.1f}%"
    for y in range(1950, 2026, 10) if len(ccY[(ccY.index.year >= y) & (ccY.index.year < y + 10)].dropna())))
print(f"信贷/GDP n={len(cg)}；当前 {cg.iloc[-1]:.1f}% | "
      f"范围 [{cg.min():.1f}（{cg.idxmin().date()}）, {cg.max():.1f}（{cg.idxmax().date()}）]")
print("信贷/GDP 年代:", " ".join(
    f"{y}s:{cg[(cg.index.year >= y) & (cg.index.year < y + 10)].mean():.1f}"
    for y in range(1973, 2026, 10) if len(cg[(cg.index.year >= y) & (cg.index.year < y + 10)])))

print()
print("=" * 72)
print("B. 主检（引擎候选）：信贷/GDP 缺口带 → 标普 + 半样本 + 衰退捕捉")
print("=" * 72)
# 缺口 = 偏离 10 年滚动均值（credit gap 常用做法，避免 HP 两端问题）
# CREDIT_TO_GDP 为季频套周时间戳（仅 ~1/3 月有值）→ 先季度网格再月度 ffill
cgQ = cg.resample("QE").mean()
gapQ = cgQ - cgQ.rolling(40, min_periods=20).mean()
gap = gapQ.resample("ME").last().ffill()
jg = pd.concat([gap, spxF12], axis=1, keys=["v", "f"]).dropna()
print(f"可评 n={len(jg)}（{jg.index.min().date()}→{jg.index.max().date()}）| 当前缺口 {gap.iloc[-1]:+.1f}pp")
for lab, m in (("<−3pp 深去杠杆", jg["v"] < -3), ("−3~0 缩", (jg["v"] >= -3) & (jg["v"] < 0)),
               ("0~+3pp 温和加杠杆", (jg["v"] >= 0) & (jg["v"] < 3)), (">+3pp 信贷繁荣", jg["v"] >= 3)):
    if m.sum():
        print(f"  {lab:16s} n={m.sum():3d}: 标普 12 月 {jg.loc[m, 'f'].median():+6.1%} | 正比例 {jg.loc[m, 'f'].gt(0).mean():.0%}")
mid = jg.index[len(jg) // 2]
for lab, sub in (("前半", jg[jg.index < mid]), ("后半", jg[jg.index >= mid])):
    for name, m in (("繁荣", sub["v"] >= 3), ("去杠杆", sub["v"] < -3)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 标普 {sub.loc[m, 'f'].median():+6.1%}/{sub.loc[m, 'f'].gt(0).mean():.0%}")
# 衰退捕捉：缺口 >+3pp 后 24 月内衰退开跑？
jr = pd.concat([gap, rec], axis=1, keys=["v", "r"]).dropna()
boom = jr["v"] >= 3
hits = sum(1 for st in NBER_STARTS if len(jr[(jr.index >= st - pd.DateOffset(months=24)) & (jr.index <= st)]) and
           (jr.loc[(jr.index >= st - pd.DateOffset(months=24)) & (jr.index <= st), "v"] >= 3).any())
print(f"  衰退前 24 月曾处 >+3pp 繁荣带：{hits}/{len(NBER_STARTS)}")

print()
print("=" * 72)
print("C. 消费信贷世纪腿：YoY 带 → 标普 + 去杠杆画像")
print("=" * 72)
jc = pd.concat([ccY, spxF12], axis=1, keys=["v", "f"]).dropna()
print(f"可评 n={len(jc)}（{jc.index.min().date()}→{jc.index.max().date()}）")
for lab, m in (("<0% 去杠杆", jc["v"] < 0), ("0~3% 低增", (jc["v"] >= 0) & (jc["v"] < 3)),
               ("3~8% 正常", (jc["v"] >= 3) & (jc["v"] < 8)), (">8% 信贷热", jc["v"] >= 8)):
    if m.sum():
        print(f"  {lab:12s} n={m.sum():3d}: 标普 12 月 {jc.loc[m, 'f'].median():+6.1%} | 正比例 {jc.loc[m, 'f'].gt(0).mean():.0%}")
midc = jc.index[len(jc) // 2]
for lab, sub in (("前半", jc[jc.index < midc]), ("后半", jc[jc.index >= midc])):
    for name, m in (("去杠杆", sub["v"] < 0), ("信贷热", sub["v"] >= 8)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 标普 {sub.loc[m, 'f'].median():+6.1%}/{sub.loc[m, 'f'].gt(0).mean():.0%}")
# 去杠杆段画像（连续 <0 段落）
dl = (ccY < 0).astype(int)
grp = (dl != dl.shift()).cumsum()
segs = []
for _, ix in ccY.groupby(grp).groups.items():
    v = ccY.loc[ix]
    if (v < 0).all() and len(v) >= 6:
        segs.append((v.index[0].date(), len(v), v.min()))
print(f"  连续 ≥6 月去杠杆段：{len(segs)} 段——" + " | ".join(f"{s[0]}({s[1]} 月, 谷 {s[2]:+.1f}%)" for s in segs))

print()
print("=" * 72)
print("D. 银行信贷：YoY 带 → 标普 + 衰退")
print("=" * 72)
jb = pd.concat([bcY, spxF12], axis=1, keys=["v", "f"]).dropna()
print(f"可评 n={len(jb)}（{jb.index.min().date()}→{jb.index.max().date()}）")
for lab, m in (("<0% 信贷收缩", jb["v"] < 0), ("0~4% 弱增", (jb["v"] >= 0) & (jb["v"] < 4)),
               ("4~8% 正常", (jb["v"] >= 4) & (jb["v"] < 8)), (">8% 强扩张", jb["v"] >= 8)):
    if m.sum():
        print(f"  {lab:14s} n={m.sum():3d}: 标普 12 月 {jb.loc[m, 'f'].median():+6.1%} | 正比例 {jb.loc[m, 'f'].gt(0).mean():.0%}")
midb = jb.index[len(jb) // 2]
for lab, sub in (("前半", jb[jb.index < midb]), ("后半", jb[jb.index >= midb])):
    for name, m in (("收缩", sub["v"] < 0), ("强扩张", sub["v"] >= 8)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 标普 {sub.loc[m, 'f'].median():+6.1%}/{sub.loc[m, 'f'].gt(0).mean():.0%}")
jbr = pd.concat([bcY, rec], axis=1, keys=["v", "r"]).dropna()
shrink = jbr["v"] < 0
rec_share = jbr.loc[shrink, "r"].mean()
print(f"  银行信贷收缩月处衰退内比例：{rec_share:.0%}（base rate 全样本 {jbr['r'].mean():.0%}）")

print()
print("=" * 72)
print("E. 机制：信贷-实体-市场链")
print("=" * 72)
j1 = pd.concat([bcY, unrate.diff(12)], axis=1).dropna()
print(f"  银行信贷 YoY vs 失业 12 月Δ ρ={j1.iloc[:,0].corr(j1.iloc[:,1], method='spearman'):+.2f}（n={len(j1)}）")
j2 = pd.concat([bcY, gs10.diff(12)], axis=1).dropna()
print(f"  银行信贷 YoY vs GS10 12 月Δ ρ={j2.iloc[:,0].corr(j2.iloc[:,1], method='spearman'):+.2f}（n={len(j2)}，利率驱动信贷？）")
j3 = pd.concat([ccY, retail.pct_change(12) * 100], axis=1).dropna()
print(f"  消费信贷 YoY vs 零售 YoY ρ={j3.iloc[:,0].corr(j3.iloc[:,1], method='spearman'):+.2f}（n={len(j3)}，v81 链：信贷是消费的融资腿）")
j4 = pd.concat([bcY, ccY], axis=1).dropna()
print(f"  银行信贷 vs 消费信贷 YoY ρ={j4.iloc[:,0].corr(j4.iloc[:,1], method='spearman'):+.2f}（n={len(j4)}，两条信贷腿同步性）")

print()
print("=" * 72)
print("F. 当前画像")
print("=" * 72)
print(f"银行信贷 YoY {bcY.iloc[-1]:+.1f}%（{bcY.index[-1].date()}）| 消费信贷 YoY {ccY.iloc[-1]:+.1f}%（{ccY.index[-1].date()}）| "
      f"信贷/GDP {cg.iloc[-1]:.1f}%（缺口 {gap.iloc[-1]:+.1f}pp vs 10 年均值）")
print(f"失业 {unrate.iloc[-1]:.1f}% | GS10 {gs10.iloc[-1]:.2f}% | 标普 12 月已实现 {(spx.iloc[-1] / spx.iloc[-13] - 1):+.1%}")
