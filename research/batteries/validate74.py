"""检验 74：密歇根消费者信心——信心反向定律（零新数据）。

UMCSENT（密歇根大学消费者信心，1952-11 起 888 行，1977 前季频
8/12 NULL、1978+ 月频，dropna 后 ~690 读数）在库未做主族。
它是全库最长的未用样本。理论位：信心 = 家庭部门的预期聚合器，
理论上领零售/耐用品消费；行为金融著名反向定律「信心冰点 = 买点」。
A. 体制：年代中枢、极值、expanding 分位、冰点 episode 全史清单。
B. 水平带 → 标普 12 月前瞻（2004+ 共样本）：绝对带 + 无前视分位带
   + 半样本稳健性。
C. 动量（1978+ 月频段）：6 月 Δ 急升/急降 → 前瞻（动量律美股版）。
D. 全史机制交叉：vs 失业率（v19）/ 通胀（70s 滞胀）/ 工业 / EPU（v69）；
   信心 → 实际零售的领先结构（信心的实体含金量）。
E. 冰点买点定律 episode 解剖。
F. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate74.py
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


sent = load("UMCSENT").dropna()          # 季频 1952-77、月频 1978+
sentM = sent[sent.index >= "1978"]       # 纯月频段（动量/分位用）
spx = load("US_SPX", how="last")
unrate = load("UNRATE", how="last").dropna()
cpi = load("CPIAUCSL", how="last").dropna()
indpro = load("INDPRO", how="ME").dropna()
epu = load("EPU")                        # 月均
retail = load("RETAIL_SALES", how="last").dropna()

# CPIAUCSL 2025-10 有单行 NULL：dropna 后 pct_change(12) 会跨 13 月。
# 改用「同日历月配对」逐行构造 YoY（v70 教训）。
cpiYoY = pd.Series(
    {cpi.index[i]: (cpi.iloc[i] / cpi.loc[cpi.index[i] - pd.DateOffset(years=1)] - 1) * 100
     for i in range(len(cpi)) if (cpi.index[i] - pd.DateOffset(years=1)) in cpi.index},
    dtype=float).sort_index()
retYoY = retail.pct_change(12) * 100
spxF12 = spx.shift(-12) / spx - 1

print()
print("=" * 72)
print("A. 体制与分位（1952+ 全史）")
print("=" * 72)
print(f"有效读数 n={len(sent)}（{sent.index.min().date()}→{sent.index.max().date()}；1977 前季频）")
print(f"极值 [{sent.min():.1f}（{sent.idxmin().date()}）, {sent.max():.1f}（{sent.idxmax().date()}）]")
print("年代均值:", " ".join(f"{y}s:{sent[(sent.index.year >= y) & (sent.index.year < y + 10)].mean():.0f}"
                              for y in range(1952, 2026, 10)))
expPct = sentM.expanding(min_periods=60).apply(lambda x: (x <= x.iloc[-1]).mean(), raw=False)
print(f"当前 {sent.iloc[-1]:.1f}（{sent.index[-1].date()}，月频段 expanding {expPct.iloc[-1]:.0%} 分位）")
print("全史最低 10 读数:", " ".join(f"{d.date()}:{v:.0f}" for d, v in sent.nsmallest(10).sort_index().items()))
low = (sentM < 60).astype(int)
lg = (low != low.shift()).cumsum()
segs = [g for _, g in sentM[low == 1].groupby(lg[low == 1]) if len(g) >= 2]
print(f"信心冰点段（月频 <60 连续 ≥2 月，{len(segs)} 段）:")
for g in segs:
    print(f"  {g.index.min().date()}→{g.index.max().date()} n={len(g)} 谷 {g.min():.1f}")

print()
print("=" * 72)
print("B. 信心水平带 → 标普 12 月前瞻（2004+ 共样本）")
print("=" * 72)
bb = pd.concat([sentM, spxF12], axis=1, keys=["v", "f"]).dropna()
print(f"可评 n={len(bb)}（{bb.index.min().date()}→{bb.index.max().date()}）")
for lab, m in (("冰点 <60", bb["v"] < 60), ("低位 60-70", (bb["v"] >= 60) & (bb["v"] < 70)),
               ("中带 70-85", (bb["v"] >= 70) & (bb["v"] < 85)), ("高位 85-95", (bb["v"] >= 85) & (bb["v"] < 95)),
               ("极高位 ≥95", bb["v"] >= 95)):
    if m.sum():
        print(f"  {lab:9s} n={m.sum():3d}: 标普 12 月 {bb.loc[m,'f'].median():+6.1%} | 正比例 {bb.loc[m,'f'].gt(0).mean():.0%}")
mid = bb.index[len(bb) // 2]
for lab, sub in (("前半", bb[bb.index < mid]), ("后半", bb[bb.index >= mid])):
    for name, m in (("冰点", sub["v"] < 60), ("高位", sub["v"] >= 85)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 标普 {sub.loc[m,'f'].median():+6.1%}/{sub.loc[m,'f'].gt(0).mean():.0%}")
# 无前视 expanding 分位
cc = pd.concat([expPct, spxF12], axis=1, keys=["p", "f"]).dropna()
print(f"无前视分位版 n={len(cc)}（{cc.index.min().date()}→）")
for lab, m in (("极低 <20%", cc["p"] <= 0.2), ("低 20-40%", (cc["p"] > 0.2) & (cc["p"] <= 0.4)),
               ("高 60-80%", (cc["p"] > 0.6) & (cc["p"] <= 0.8)), ("极高 >80%", cc["p"] > 0.8)):
    if m.sum():
        print(f"  无前视 {lab:8s} n={m.sum():3d}: 标普 {cc.loc[m,'f'].median():+6.1%}/{cc.loc[m,'f'].gt(0).mean():.0%}")
midc = cc.index[len(cc) // 2]
for lab, sub in (("前半", cc[cc.index < midc]), ("后半", cc[cc.index >= midc])):
    for name, m in (("极低", sub["p"] <= 0.2), ("极高", sub["p"] > 0.8)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 标普 {sub.loc[m,'f'].median():+6.1%}/{sub.loc[m,'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("C. 信心动量（6 月 Δ，月频段）→ 标普前瞻")
print("=" * 72)
mom6 = sentM.diff(6)
dd = pd.concat([mom6, spxF12], axis=1, keys=["m", "f"]).dropna()
q20, q80 = dd["m"].quantile(0.2), dd["m"].quantile(0.8)
print(f"6 月 Δ 分位界：急降 <{q20:.1f} / 急升 >{q80:.1f}（中位 Δ {dd['m'].median():+.1f}）")
for lab, m in (("急降", dd["m"] < q20), ("缓降", (dd["m"] >= q20) & (dd["m"] < 0)),
               ("缓升", (dd["m"] >= 0) & (dd["m"] < q80)), ("急升", dd["m"] >= q80)):
    if m.sum():
        print(f"  {lab}: n={m.sum():3d}: 标普 12 月 {dd.loc[m,'f'].median():+6.1%}/{dd.loc[m,'f'].gt(0).mean():.0%}")
midd = dd.index[len(dd) // 2]
for lab, sub in (("前半", dd[dd.index < midd]), ("后半", dd[dd.index >= midd])):
    for name, m in (("急降", sub["m"] < q20), ("急升", sub["m"] >= q80)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 标普 {sub.loc[m,'f'].median():+6.1%}/{sub.loc[m,'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("D. 全史机制交叉")
print("=" * 72)
for name, ser in (("失业率", unrate), ("CPI 同比", cpiYoY), ("工业生产", indpro.pct_change(12) * 100),
                  ("EPU 月均", epu), ("零售同比", retYoY)):
    j0 = pd.concat([sent, ser], axis=1).dropna()
    rho0 = j0.iloc[:, 0].corr(j0.iloc[:, 1], method="spearman")
    leads = []
    for lag in (3, 6, 12):
        k = pd.concat([sent, ser.shift(-lag)], axis=1).dropna()
        leads.append(k.iloc[:, 0].corr(k.iloc[:, 1], method="spearman"))
    print(f"  信心 vs {name}: 同期 {rho0:+.2f} | 领先3/6/12 月 {leads[0]:+.2f}/{leads[1]:+.2f}/{leads[2]:+.2f}（n={len(j0)}）")
# 70s 滞胀解剖：高通胀×低信心的组合
jj = pd.concat([sent, cpiYoY], axis=1, keys=["s", "c"]).dropna()
stag = jj[(jj["c"] > 6) & (jj["s"] < 60)]
print(f"滞胀组合（CPI>6% × 信心<60）n={len(stag)}：{'有' if len(stag) else '无'}"
      + ("，年分布 " + " ".join(f"{y}:{n}" for y, n in stag.groupby(stag.index.year).size().items()) if len(stag) else ""))

print()
print("=" * 72)
print("E. 冰点买点定律 episode 解剖（2004+ 前瞻可评段）")
print("=" * 72)
cold = bb[bb["v"] < 60]
if len(cold):
    eps = (cold.index.to_series().diff() > pd.Timedelta("180D")).cumsum()
    for g, seg in cold.groupby(eps):
        nxt = spx[spx.index > seg.index[-1]]
        r12 = (nxt.iloc[11] / spx.asof(seg.index[-1]) - 1) if len(nxt) >= 12 else None
        tail = f" → 之后 12 月标普 {r12:+.1%}" if r12 is not None else " → 窗口未满"
        print(f"  {seg.index.min().date()}→{seg.index[-1].date()} n={len(seg)} 谷 {seg['v'].min():.1f}{tail}")
# 对照组：极高位段之后
hot = bb[bb["v"] >= 95]
if len(hot):
    eps = (hot.index.to_series().diff() > pd.Timedelta("180D")).cumsum()
    for g, seg in hot.groupby(eps):
        nxt = spx[spx.index > seg.index[-1]]
        r12 = (nxt.iloc[11] / spx.asof(seg.index[-1]) - 1) if len(nxt) >= 12 else None
        tail = f" → 之后 12 月标普 {r12:+.1%}" if r12 is not None else " → 窗口未满"
        print(f"  [对照]极高位段 {seg.index.min().date()}→{seg.index[-1].date()} 峰 {seg['v'].max():.1f}{tail}")

print()
print("=" * 72)
print("F. 当前画像")
print("=" * 72)
print(f"信心 {sent.iloc[-1]:.1f}（{sent.index[-1].date()}，expanding {expPct.iloc[-1]:.0%} 分位）；"
      f"近 12 月 Δ {sentM.diff(12).iloc[-1]:+.1f}")
print("近 24 月读数: " + " ".join(f"{d.date()}:{v:.0f}" for d, v in sent.tail(24).items() if d.month in (1, 4, 7, 10)))
print(f"对照：失业率 {unrate.iloc[-1]:.1f}%、CPI 同比 {cpiYoY.iloc[-1]:+.1f}%、零售同比 {retYoY.iloc[-1]:+.1f}%、"
      f"标普 12 月已实现 {(spx.iloc[-1] / spx.iloc[-13] - 1):+.1%}")
