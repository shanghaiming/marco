"""检验 77：通胀预期三轴——盈亏平衡/远期锚定/实际利率（零新数据）。

T5YIE（5Y 盈亏平衡通胀，日频 2003+ 6232 行）、T5YIFR（5Y5Y 远
期，同覆盖）、DFII5（5Y TIPS 实际利率，6231 行）在库未做主族。
会计恒等：名义 5Y（GS5）= 实际（DFII5）+ 盈亏平衡（T5YIE）。
理论位：市场定价的通胀预期是美联储「锚定」叙事的直接读数；
期限结构 T5YIE−T5YIFR 拆「近端恐慌」与「远端锚定」；与 v40
（金价×实际利率）、v70/v76（通胀之源）互证。
A. 体制：盈亏平衡年代中枢、极值 episode、当前；期限结构。
B. 盈亏平衡水平带 → 标普 12 月前瞻（2004+）+ 半样本 + 无前视。
C. 期限结构：近端恐慌（term 极高）/ 远端失控（5Y5Y 破位）→
   前瞻；锚定占比分时代。
D. vs 实现通胀：预期跟实现还是领先（lead 结构 + 通胀定价误差）。
E. 机制：金价由实际还是预期驱动（v40 轴复检）；名义变动的
   实际/预期贡献拆解。
F. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate77.py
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


def yoy(s: pd.Series) -> pd.Series:
    out = {}
    for i in range(len(s)):
        pk = s.index[i] - pd.DateOffset(years=1)
        if pk in s.index:
            out[s.index[i]] = (s.iloc[i] / s.loc[pk] - 1) * 100
    return pd.Series(out, dtype=float).sort_index()


be5 = load("T5YIE").dropna()            # 5Y 盈亏平衡（月均）
fw5 = load("T5YIFR").dropna()           # 5Y5Y 远期
real5 = load("DFII5").dropna()          # 5Y 实际利率
gs5 = load("GS5", how="last").dropna()  # 名义 5Y
cpi = load("CPIAUCSL", how="last").dropna()
pce = load("PCEPILFE", how="last").dropna()
gold = load("IMF_GOLD", how="last").dropna()
spx = load("US_SPX", how="last")
epu = load("EPU")

cpiY = yoy(cpi)
pceY = yoy(pce)
term = (be5 - fw5).dropna()             # 近端溢价（正=通胀恐慌集中近端）
spxF12 = spx.shift(-12) / spx - 1

print()
print("=" * 72)
print("A. 体制（2003+ 月均）")
print("=" * 72)
print(f"盈亏平衡 n={len(be5)} 月（{be5.index.min().date()}→{be5.index.max().date()}）")
print(f"极值 [{be5.min():.2f}%（{be5.idxmin().date()}）, {be5.max():.2f}%（{be5.idxmax().date()}）]")
print("年代均值:", " ".join(f"{y}s:{be5[(be5.index.year >= y) & (be5.index.year < y + 10)].mean():.2f}%"
                              for y in range(2003, 2026, 10)))
expPct = be5.expanding(min_periods=36).apply(lambda x: (x <= x.iloc[-1]).mean(), raw=False)
print(f"当前 盈亏平衡 {be5.iloc[-1]:.2f}%（expanding {expPct.iloc[-1]:.0%} 分位）| "
      f"5Y5Y 远期 {fw5.iloc[-1]:.2f}% | 实际 {real5.iloc[-1]:+.2f}% | term {term.iloc[-1]:+.2f}pp")
hi = (be5 > 2.6).astype(int)
hg = (hi != hi.shift()).cumsum()
segs = [g for _, g in be5[hi == 1].groupby(hg[hi == 1]) if len(g) >= 2]
print(f"盈亏平衡 >2.6%（恐慌带）{len(segs)} 段: " + "; ".join(
    f"{g.index.min().date()}→{g.index.max().date()} 峰 {g.max():.2f}" for g in segs))
lo = (be5 < 1.6).astype(int)
lg = (lo != lo.shift()).cumsum()
lsegs = [g for _, g in be5[lo == 1].groupby(lg[lo == 1]) if len(g) >= 2]
print(f"盈亏平衡 <1.6%（通缩带）{len(lsegs)} 段: " + "; ".join(
    f"{g.index.min().date()}→{g.index.max().date()} 谷 {g.min():.2f}" for g in lsegs))

print()
print("=" * 72)
print("B. 盈亏平衡水平带 → 标普 12 月前瞻（2004+ 共样本）")
print("=" * 72)
bb = pd.concat([be5, spxF12], axis=1, keys=["v", "f"]).dropna()
print(f"可评 n={len(bb)}（{bb.index.min().date()}→{bb.index.max().date()}）")
for lab, m in (">2.6% 恐慌", bb["v"] > 2.6), ("2.3–2.6 偏高", (bb["v"] > 2.3) & (bb["v"] <= 2.6)), \
              ("2.0–2.3 目标带", (bb["v"] > 2.0) & (bb["v"] <= 2.3)), ("1.6–2.0 偏低", (bb["v"] > 1.6) & (bb["v"] <= 2.0)), \
              ("<1.6% 通缩带", bb["v"] <= 1.6):
    if m.sum():
        print(f"  {lab:11s} n={m.sum():3d}: 标普 12 月 {bb.loc[m,'f'].median():+6.1%} | 正比例 {bb.loc[m,'f'].gt(0).mean():.0%}")
mid = bb.index[len(bb) // 2]
for lab, sub in (("前半", bb[bb.index < mid]), ("后半", bb[bb.index >= mid])):
    for name, m in (("恐慌", sub["v"] > 2.6), ("通缩带", sub["v"] <= 1.6)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 标普 {sub.loc[m,'f'].median():+6.1%}/{sub.loc[m,'f'].gt(0).mean():.0%}")
cc = pd.concat([expPct, spxF12], axis=1, keys=["p", "f"]).dropna()
for lab, m in (("极高 >80%", cc["p"] > 0.8), ("极低 <20%", cc["p"] <= 0.2)):
    if m.sum():
        print(f"  无前视 {lab:8s} n={m.sum():3d}: 标普 {cc.loc[m,'f'].median():+6.1%}/{cc.loc[m,'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("C. 期限结构与锚定")
print("=" * 72)
print(f"term（盈亏平衡−远期）极值 [{term.min():+.2f}pp（{term.idxmin().date()}）, {term.max():+.2f}pp（{term.idxmax().date()}）]")
tt = pd.concat([term, spxF12], axis=1, keys=["t", "f"]).dropna()
for lab, m in (("近端恐慌 term>+0.5", tt["t"] > 0.5), ("均衡 ±0.2", tt["t"].abs() <= 0.2),
               ("远端恐慌 term<-0.5", tt["t"] < -0.5)):
    if m.sum():
        print(f"  {lab:15s} n={m.sum():3d}: 标普 12 月 {tt.loc[m,'f'].median():+6.1%}/{tt.loc[m,'f'].gt(0).mean():.0%}")
anchored = (fw5 >= 2.0) & (fw5 <= 2.5)
for lab, sub in (("2003–09", fw5[fw5.index <= "2009-12-31"]), ("2010–19", fw5[(fw5.index > "2009-12-31") & (fw5.index <= "2019-12-31")]),
                 ("2020+", fw5[fw5.index > "2019-12-31"])):
    a = ((sub >= 2.0) & (sub <= 2.5)).mean()
    print(f"  5Y5Y 锚定带 2.0–2.5% 占比 {lab}: {a:.0%}（当前 {fw5.iloc[-1]:.2f}%）")
jfw = pd.concat([fw5, spxF12], axis=1, keys=["v", "f"]).dropna()
mhi = jfw["v"] > 2.5
if mhi.sum():
    print(f"  5Y5Y >2.5%（锚定破位）n={mhi.sum()}: 标普 {jfw.loc[mhi,'f'].median():+6.1%}/{jfw.loc[mhi,'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("D. 预期 vs 实现通胀")
print("=" * 72)
for name, ser in (("CPI YoY", cpiY), ("核心 PCE YoY", pceY)):
    j0 = pd.concat([be5, ser], axis=1).dropna()
    lag6 = pd.concat([be5, ser.shift(-6)], axis=1).dropna()
    lag12 = pd.concat([be5, ser.shift(-12)], axis=1).dropna()
    print(f"  盈亏平衡 vs {name}: 同期 {j0.iloc[:,0].corr(j0.iloc[:,1], method='spearman'):+.2f}"
          f" | 领先 6 月 {lag6.iloc[:,0].corr(lag6.iloc[:,1], method='spearman'):+.2f}"
          f" | 12 月 {lag12.iloc[:,0].corr(lag12.iloc[:,1], method='spearman'):+.2f}（n={len(j0)}）")
# 定价误差：盈亏平衡 vs 未来 12 月 CPI 均值
fut12 = cpiY.shift(-1).rolling(12).mean().shift(-11)
je = pd.concat([be5, fut12], axis=1, keys=["e", "r"]).dropna()
err = je["e"] - je["r"]
print(f"  定价误差（盈亏平衡 − 未来 12 月 CPI 均值）n={len(je)}: 均值 {err.mean():+.2f}pp 中位 {err.median():+.2f}pp"
      f" | 高估占比 {(err > 0).mean():.0%}")

print()
print("=" * 72)
print("E. 机制：金价的驱动轴 + 名义拆解")
print("=" * 72)
g12 = gold.pct_change(12) * 100
jg = pd.concat([g12, real5, be5], axis=1, keys=["g", "r", "e"]).dropna()
print(f"  金价 12 月动量 vs 实际利率水平 ρ={jg['g'].corr(jg['r'], method='spearman'):+.2f} | "
      f"vs 盈亏平衡 ρ={jg['g'].corr(jg['e'], method='spearman'):+.2f}（n={len(jg)}，v40 轴复检）")
jn = pd.concat([gs5, real5, be5], axis=1, keys=["n", "r", "e"]).dropna()
dn = jn["n"].diff(12)
dr = jn["r"].diff(12)
de = jn["e"].diff(12)
mask = dn.abs() > 0.5
print(f"  名义 5Y 年变动 |Δ|>0.5pp 的月份（n={mask.sum()}）中：实际贡献占 {(dr[mask] / dn[mask]).mean():.0%}，"
      f"预期贡献占 {(de[mask] / dn[mask]).mean():.0%}")
je2 = pd.concat([be5, epu], axis=1).dropna()
print(f"  盈亏平衡 vs EPU ρ={je2.iloc[:,0].corr(je2.iloc[:,1], method='spearman'):+.2f}（v69 轴）")

print()
print("=" * 72)
print("F. 当前画像")
print("=" * 72)
print(f"盈亏平衡 {be5.iloc[-1]:.2f}%（{be5.index[-1].date()}，expanding {expPct.iloc[-1]:.0%} 分位）；"
      f"远期 {fw5.iloc[-1]:.2f}%；实际 {real5.iloc[-1]:+.2f}%；term {term.iloc[-1]:+.2f}pp")
print("近 24 月（2/5/8/11 月）: " + " ".join(f"{d.date()}:{v:.2f}" for d, v in be5.tail(24).items() if d.month in (2, 5, 8, 11)))
print(f"对照：CPI {cpiY.iloc[-1]:.1f}%、核心 PCE {pceY.iloc[-1]:.1f}%、金价 12 月 {g12.iloc[-1]:+.1f}%、"
      f"标普 12 月已实现 {(spx.iloc[-1] / spx.iloc[-13] - 1):+.1%}")
