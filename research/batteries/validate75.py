"""检验 75：金融条件指数 ANFCI——政策中介目标与实体传导（零新数据）。

ANFCI（芝加哥联储增长调整金融条件指数，周频 1971-01 起 2915 行，
NFCI 同覆盖备用）在库未做主族。语义：正值=条件紧、负值=条件松。
它是 105 个金融价格（利差/曲线/波动率/量）的加权综合——美联储
视角的「一切金融价格」。理论上：条件紧 → 实体冷却（领先）→
股市负向；与单指标族（v23 利差 / v2 曲线 / v36 VIX）的增量是
核心问题。
A. 体制：年代中枢、紧缩峰 episode 全史清单（>1.0 连续段）、当前。
B. 水平带 → 标普 12 月前瞻（2004+ 共样本）：紧/中/松 + 半样本 +
   expanding 无前视分位。
C. 动量：6 月 Δ 急紧/急松 → 前瞻。
D. 机制交叉（全史）：vs 联邦基金（政策传导系数）、vs 曲线/利差/
   VIX（单指标重合度 = ANFCI 的独立信息量）、vs 工业/失业（条件
   →实体的领先结构，增长调整版的实体腿应强）。
E. 紧缩峰 episode 解剖（2004+ 可评段）：峰后 12 月标普与失业。
F. 当前画像：负值宽松 × CPI 3.7% × EPU 96% 的背离。

运行：backend/.venv/bin/python3 research/batteries/validate75.py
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


anfci = load("ANFCI")                    # 周频月均
nfci = load("NFCI")
spx = load("US_SPX", how="last")
ff = load("FEDFUNDS", how="last").dropna()
curve = load("US_2Y10Y_SPREAD", how="last")
qual = load("QUALITY_SPREAD", how="last")
vix = load("VIX", how="last")
indpro = load("INDPRO").dropna()
unrate = load("UNRATE", how="last").dropna()

ipYoY = indpro.pct_change(12) * 100
spxF12 = spx.shift(-12) / spx - 1

print()
print("=" * 72)
print("A. 体制与紧缩峰全史（1971+ 月均）")
print("=" * 72)
print(f"n={len(anfci)} 月（{anfci.index.min().date()}→{anfci.index.max().date()}）")
print(f"极值 [{anfci.min():.2f}（{anfci.idxmin().date()}）, {anfci.max():.2f}（{anfci.idxmax().date()}）]")
print("年代均值:", " ".join(f"{y}s:{anfci[(anfci.index.year >= y) & (anfci.index.year < y + 10)].mean():+.2f}"
                              for y in range(1971, 2026, 10)))
expPct = anfci.expanding(min_periods=60).apply(lambda x: (x <= x.iloc[-1]).mean(), raw=False)
print(f"当前 {anfci.iloc[-1]:+.2f}（{anfci.index[-1].date()}，expanding {expPct.iloc[-1]:.0%} 分位）")
tight = (anfci > 1.0).astype(int)
tg = (tight != tight.shift()).cumsum()
segs = [g for _, g in anfci[tight == 1].groupby(tg[tight == 1]) if len(g) >= 2]
print(f"紧缩峰段（>1.0 连续 ≥2 月，{len(segs)} 段）:")
for g in segs:
    print(f"  {g.index.min().date()}→{g.index.max().date()} n={len(g)} 峰 {g.max():.2f}")
loose = (anfci < -0.6).astype(int)
lg2 = (loose != loose.shift()).cumsum()
lsegs = [g for _, g in anfci[loose == 1].groupby(lg2[loose == 1]) if len(g) >= 3]
print(f"极松段（<-0.6 连续 ≥3 月，{len(lsegs)} 段）:")
for g in lsegs:
    print(f"  {g.index.min().date()}→{g.index.max().date()} n={len(g)} 谷 {g.min():.2f}")

print()
print("=" * 72)
print("B. 条件水平带 → 标普 12 月前瞻（2004+ 共样本）")
print("=" * 72)
bb = pd.concat([anfci, spxF12], axis=1, keys=["v", "f"]).dropna()
print(f"可评 n={len(bb)}（{bb.index.min().date()}→{bb.index.max().date()}）")
for lab, m in (("极紧 >+1.0", bb["v"] > 1.0), ("偏紧 0~1", (bb["v"] > 0) & (bb["v"] <= 1.0)),
               ("中性 -0.3~0", (bb["v"] > -0.3) & (bb["v"] <= 0)),
               ("偏松 -0.6~-0.3", (bb["v"] > -0.6) & (bb["v"] <= -0.3)),
               ("极松 <-0.6", bb["v"] <= -0.6)):
    if m.sum():
        print(f"  {lab:12s} n={m.sum():3d}: 标普 12 月 {bb.loc[m,'f'].median():+6.1%} | 正比例 {bb.loc[m,'f'].gt(0).mean():.0%}")
mid = bb.index[len(bb) // 2]
for lab, sub in (("前半", bb[bb.index < mid]), ("后半", bb[bb.index >= mid])):
    for name, m in (("极紧", sub["v"] > 1.0), ("极松", sub["v"] <= -0.6)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 标普 {sub.loc[m,'f'].median():+6.1%}/{sub.loc[m,'f'].gt(0).mean():.0%}")
cc = pd.concat([expPct, spxF12], axis=1, keys=["p", "f"]).dropna()
for lab, m in (("极紧 >80%", cc["p"] > 0.8), ("偏紧 60-80%", (cc["p"] > 0.6) & (cc["p"] <= 0.8)),
               ("极松 <20%", cc["p"] <= 0.2)):
    if m.sum():
        print(f"  无前视 {lab:9s} n={m.sum():3d}: 标普 {cc.loc[m,'f'].median():+6.1%}/{cc.loc[m,'f'].gt(0).mean():.0%}")
midc = cc.index[len(cc) // 2]
for lab, sub in (("前半", cc[cc.index < midc]), ("后半", cc[cc.index >= midc])):
    for name, m in (("极紧", sub["p"] > 0.8), ("极松", sub["p"] <= 0.2)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 标普 {sub.loc[m,'f'].median():+6.1%}/{sub.loc[m,'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("C. 条件动量（6 月 Δ）→ 标普前瞻")
print("=" * 72)
mom6 = anfci.diff(6)
dd = pd.concat([mom6, spxF12], axis=1, keys=["m", "f"]).dropna()
q20, q80 = dd["m"].quantile(0.2), dd["m"].quantile(0.8)
print(f"6 月 Δ 分位界：急松 <{q20:+.2f} / 急紧 >{q80:+.2f}")
for lab, m in (("急松（Δ<q20）", dd["m"] < q20), ("缓松", (dd["m"] >= q20) & (dd["m"] < 0)),
               ("缓紧", (dd["m"] >= 0) & (dd["m"] < q80)), ("急紧（Δ>q80）", dd["m"] >= q80)):
    if m.sum():
        print(f"  {lab:12s} n={m.sum():3d}: 标普 12 月 {dd.loc[m,'f'].median():+6.1%}/{dd.loc[m,'f'].gt(0).mean():.0%}")
midd = dd.index[len(dd) // 2]
for lab, sub in (("前半", dd[dd.index < midd]), ("后半", dd[dd.index >= midd])):
    for name, m in (("急松", sub["m"] < q20), ("急紧", sub["m"] >= q80)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 标普 {sub.loc[m,'f'].median():+6.1%}/{sub.loc[m,'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("D. 机制交叉（全史）")
print("=" * 72)
for name, ser in (("联邦基金利率", ff), ("2Y10Y 曲线", curve), ("信用质量利差", qual),
                  ("VIX", vix), ("工业 YoY", ipYoY), ("失业率", unrate)):
    j0 = pd.concat([anfci, ser], axis=1).dropna()
    rho0 = j0.iloc[:, 0].corr(j0.iloc[:, 1], method="spearman")
    leads = []
    for lag in (3, 6, 12):
        k = pd.concat([anfci, ser.shift(-lag)], axis=1).dropna()
        leads.append(k.iloc[:, 0].corr(k.iloc[:, 1], method="spearman"))
    print(f"  条件 vs {name}: 同期 {rho0:+.2f} | 领先3/6/12 月 {leads[0]:+.2f}/{leads[1]:+.2f}/{leads[2]:+.2f}（n={len(j0)}）")
# 增量检验：条件极紧月内，利差/曲线是否也极紧（重合度）
jt = pd.concat([anfci, qual, curve], axis=1, keys=["a", "q", "c"]).dropna()
tmask = jt["a"] > 0.8
if tmask.sum():
    print(f"  条件极紧 n={tmask.sum()} 月中：质量利差自身 >80% 分位的占 "
          f"{(jt.loc[tmask,'q'] > jt['q'].quantile(0.8)).mean():.0%}，"
          f"曲线倒挂（<0）占 {(jt.loc[tmask,'c'] < 0).mean():.0%}")
    onlyA = tmask & (jt["q"] <= jt["q"].quantile(0.8)) & (jt["c"] >= 0)
    print(f"  ANFCI 独有极紧（利差不极紧且曲线不倒挂）n={onlyA.sum()} 月："
          + (f"标普 12 月 {pd.concat([jt[onlyA], spxF12], axis=1).dropna().iloc[:,3].median():+.1%}" if onlyA.sum() else ""))
ju = pd.concat([anfci, unrate, unrate.shift(-12)], axis=1, keys=["a", "u0", "u12"]).dropna()
t2 = ju[ju["a"] > 0.8]
l2 = ju[ju["a"] < -0.6]
if len(t2) and len(l2):
    print(f"  实体传导：条件极紧（n={len(t2)}）后 12 月失业 {(t2['u12'] - t2['u0']).mean():+.2f}pp"
          f" | 极松（n={len(l2)}）后 12 月失业 {(l2['u12'] - l2['u0']).mean():+.2f}pp")

print()
print("=" * 72)
print("E. 紧缩峰 episode 解剖（2004+ 可评段）")
print("=" * 72)
for g in segs:
    if g.index[-1] < pd.Timestamp("2003-12-31"):
        continue
    nxt = spx[spx.index > g.index[-1]]
    r12 = (nxt.iloc[11] / spx.asof(g.index[-1]) - 1) if len(nxt) >= 12 else None
    u12 = (unrate.asof(g.index[-1] + pd.DateOffset(months=12)) - unrate.asof(g.index[-1])) \
        if unrate.asof(g.index[-1] + pd.DateOffset(months=12)) is not None else None
    tail = f" → 峰后 12 月标普 {r12:+.1%}、失业 {'+' if (u12 or 0) >= 0 else ''}{u12:.1f}pp" if r12 is not None and u12 is not None else " → 窗口未满"
    print(f"  {g.index.min().date()}→{g.index[-1].date()} 峰 {g.max():.2f}{tail}")

print()
print("=" * 72)
print("F. 当前画像")
print("=" * 72)
print(f"ANFCI {anfci.iloc[-1]:+.2f}（{anfci.index[-1].date()}，expanding {expPct.iloc[-1]:.0%} 分位）；"
      f"NFCI {nfci.iloc[-1]:+.2f}；6 月 Δ {anfci.diff(6).iloc[-1]:+.2f}")
print("近 24 月极值: " + " ".join(f"{d.date()}:{v:+.2f}" for d, v in anfci.tail(24).items() if d.month in (2, 5, 8, 11)))
print(f"对照：FEDFUNDS {ff.iloc[-1]:.2f}%、曲线 {curve.iloc[-1]:+.2f}pp、失业 {unrate.iloc[-1]:.1f}%、"
      f"工业 YoY {ipYoY.iloc[-1]:+.1f}%、标普 12 月已实现 {(spx.iloc[-1] / spx.iloc[-13] - 1):+.1%}")
