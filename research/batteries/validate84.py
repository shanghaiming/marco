"""检验 84：货币流通速度族——V = PY/M 与产出缺口（零新数据）。

M2_VELOCITY（M2 流通速度 = 名义 GDP/M2，1959+ 271 季 0 null）、
M2（813 月）、OUTPUT_GAP（产出缺口，1949+ 311 季）、GDP/GS10/
CPI/UNRATE。理论位：v78 检验了数量面（放水/收水大否定）、v83
检验了财政面（r−g 滚雪球），本族收口货币主义恒等式 MV=PQ 的最
后一项——速度。2020-21 教科书案例：M2 +25% 而通胀起不来，因 V
从 1.43 崩到 1.10（囤积/资产通胀非商品通胀）；2022 V 回升 ×
M2 负增长 = 通胀仍创 40 年峰——哪条腿主导？产出缺口（311 季）
= 需求侧缺口的长史计（Okun 链），v83 只用作机制腿，本族主检。
A. 体制：V 年代（疫情崩 → 回升到哪）；缺口年代；V×M2 恒等校验。
B. V 水平/动量 → 标普 4 季前瞻 + 半样本（转手加速带 vs 囤积带）。
C. MV 分解：M2 动量 vs V 动量对名义 GDP/通胀的解释力（哪条腿
   主导）；MV 合成动量 → 标普。
D. 产出缺口主检：过热/萧条带 → 标普 + 半样本；Okun ρ 校验。
E. 机制：V vs CPI（货币主义通胀链）；V vs GS10（持币机会成本）；
   V vs 标普同期。
F. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate84.py
"""
import sqlite3
import warnings

import pandas as pd

warnings.filterwarnings("ignore")
DB = "/home/muller/git/marco/backend/dev.db"


def load(code, how="ME", q=False) -> pd.Series:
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
    rule = "QE" if q else "ME"
    s = s.resample(rule).last() if how == "last" else s.resample(rule).mean()
    if q:
        s.index = s.index.to_period("Q").to_timestamp("Q")
    else:
        s.index = s.index.to_period("M").to_timestamp("M")
    return s[~s.index.duplicated(keep="last")]


v = load("M2_VELOCITY", q=True)
m2 = load("M2", q=True)                      # 月频 → 季末
gdp = load("GDP", q=True)
og = load("OUTPUT_GAP", q=True)
cpi = load("CPIAUCSL", q=True)
gs10 = load("GS10", q=True)
unrate = load("UNRATE", q=True)
spxM = load("US_SPX", how="last")
spx = spxM.resample("QE").last()
spx.index = spx.index.to_period("Q").to_timestamp("Q")
spx = spx[~spx.index.duplicated(keep="last")]
spxF4 = spx.shift(-4) / spx - 1

v4 = v.pct_change(4) * 100                   # V 4 季动量
m4 = m2.pct_change(4) * 100                  # M2 4 季动量
gY = gdp.pct_change(4) * 100                 # 名义 GDP YoY
cpiY = cpi.pct_change(4) * 100               # CPI YoY（CPIAUCSL 季频 4 季差）

print()
print("=" * 72)
print("A. 体制：V 年代与恒等校验（1959+）")
print("=" * 72)
print(f"V n={len(v)}（{v.index.min().date()}→{v.index.max().date()}）；"
      f"峰 {v.max():.2f}（{v.idxmax().date()}）| 谷 {v.min():.2f}（{v.idxmin().date()}）| 当前 {v.iloc[-1]:.2f}")
print("V 年代均值:", " ".join(f"{y}s:{v[(v.index.year >= y) & (v.index.year < y + 10)].mean():.2f}"
                              for y in range(1959, 2026, 10)))
print(f"疫情案例：2019Q4 {v.asof('2019-12-31'):.2f} → 谷 {v.min():.2f} → 当前 {v.iloc[-1]:.2f}"
      f"（回升 {(v.iloc[-1] / v.min() - 1) * 100:+.0f}%，vs 疫情前缺口 {(v.iloc[-1] / v.asof('2019-12-31') - 1) * 100:+.0f}%）")
print(f"缺口 n={len(og)}；极值 [{og.min():.1f}%（{og.idxmin().date()}）, {og.max():.1f}%（{og.idxmax().date()}）] | 当前 {og.iloc[-1]:.1f}%")
print("缺口年代均值:", " ".join(f"{y}s:{og[(og.index.year >= y) & (og.index.year < y + 10)].mean():+.1f}"
                                for y in range(1949, 2026, 10)))
# 恒等校验：Δln NGDP ≈ Δln M2 + Δln V
jv = pd.concat([gY, m4, v4], axis=1, keys=["g", "m", "v"]).dropna()
resid = jv["g"] - jv["m"] - jv["v"]
print(f"恒等校验 Δln NGDP − ΔlnM2 − ΔlnV 残差中位 {resid.median():+.2f}pp（M2 季末口径近似）")

print()
print("=" * 72)
print("B. V 水平/动量 → 标普 4 季前瞻 + 半样本")
print("=" * 72)
jb = pd.concat([v, v4, spxF4], axis=1, keys=["lv", "d", "f"]).dropna()
print(f"可评 n={len(jb)}（{jb.index.min().date()}→{jb.index.max().date()}）")
vpct = v.expanding(min_periods=40).apply(lambda x: (x <= x.iloc[-1]).mean(), raw=False)
jp = pd.concat([vpct, spxF4], axis=1, keys=["p", "f"]).dropna()
for lab, m in (("V 极高 >80% 分位", jp["p"] > 0.8), ("极低 <20%", jp["p"] <= 0.2)):
    if m.sum():
        print(f"  {lab:14s} n={m.sum():3d}: 标普 4 季 {jp.loc[m, 'f'].median():+6.1%} | 正比例 {jp.loc[m, 'f'].gt(0).mean():.0%}")
for lab, m in (("V 动量 >+3%（转手加速）", jb["d"] > 3), ("0~3% 缓升", (jb["d"] > 0) & (jb["d"] <= 3)),
               ("−3~0 缓降", (jb["d"] > -3) & (jb["d"] <= 0)), ("<−3%（囤积/陷阱）", jb["d"] <= -3)):
    if m.sum():
        print(f"  {lab:18s} n={m.sum():3d}: 标普 4 季 {jb.loc[m, 'f'].median():+6.1%} | 正比例 {jb.loc[m, 'f'].gt(0).mean():.0%}")
mid = jb.index[len(jb) // 2]
for lab, sub in (("前半", jb[jb.index < mid]), ("后半", jb[jb.index >= mid])):
    for name, m in (("加速带", sub["d"] > 3), ("囤积带", sub["d"] <= -3)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 标普 {sub.loc[m, 'f'].median():+6.1%}/{sub.loc[m, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("C. MV 分解：哪条腿主导通胀/名义增长")
print("=" * 72)
jc = pd.concat([m4, v4, cpiY, gY], axis=1, keys=["m", "v", "c", "g"]).dropna()
print(f"  M2 动量 vs CPI YoY ρ={jc['m'].corr(jc['c'], method='spearman'):+.2f}（n={len(jc)}）")
print(f"  V 动量 vs CPI YoY ρ={jc['v'].corr(jc['c'], method='spearman'):+.2f}")
print(f"  M2 动量 vs 名义增长 ρ={jc['m'].corr(jc['g'], method='spearman'):+.2f}")
print(f"  V 动量 vs 名义增长 ρ={jc['v'].corr(jc['g'], method='spearman'):+.2f}")
# MV 合成动量（= 名义增长代理）→ 标普
jmv = pd.concat([jc["m"] + jc["v"], spxF4], axis=1, keys=["mv", "f"]).dropna()
for lab, m in (("MV 动量 >+8%（名义过热）", jmv["mv"] > 8), ("4~8% 正常", (jmv["mv"] > 4) & (jmv["mv"] <= 8)),
               ("0~4% 偏冷", (jmv["mv"] > 0) & (jmv["mv"] <= 4)), ("<0% 名义收缩", jmv["mv"] <= 0)):
    if m.sum():
        print(f"  {lab:20s} n={m.sum():3d}: 标普 4 季 {jmv.loc[m, 'f'].median():+6.1%}/{jmv.loc[m, 'f'].gt(0).mean():.0%}")
midm = jmv.index[len(jmv) // 2]
for lab, sub in (("前半", jmv[jmv.index < midm]), ("后半", jmv[jmv.index >= midm])):
    m = sub["mv"] > 8
    if m.sum():
        print(f"  {lab} 名义过热: n={m.sum():3d}: 标普 {sub.loc[m, 'f'].median():+6.1%}/{sub.loc[m, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("D. 产出缺口主检 → 标普 + 半样本 + Okun")
print("=" * 72)
jd = pd.concat([og, spxF4], axis=1, keys=["v", "f"]).dropna()
print(f"可评 n={len(jd)}（{jd.index.min().date()}→{jd.index.max().date()}）")
for lab, m in (("缺口 >+2% 过热", jd["v"] > 2), ("0~2% 偏热", (jd["v"] > 0) & (jd["v"] <= 2)),
               ("−2~0 偏冷", (jd["v"] > -2) & (jd["v"] <= 0)), ("<−2% 萧条", jd["v"] <= -2)):
    if m.sum():
        print(f"  {lab:14s} n={m.sum():3d}: 标普 4 季 {jd.loc[m, 'f'].median():+6.1%} | 正比例 {jd.loc[m, 'f'].gt(0).mean():.0%}")
midd = jd.index[len(jd) // 2]
for lab, sub in (("前半", jd[jd.index < midd]), ("后半", jd[jd.index >= midd])):
    for name, m in (("过热", sub["v"] > 2), ("萧条", sub["v"] <= -2)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 标普 {sub.loc[m, 'f'].median():+6.1%}/{sub.loc[m, 'f'].gt(0).mean():.0%}")
jo = pd.concat([og, unrate], axis=1).dropna()
print(f"  Okun 校验：缺口 vs 失业率 ρ={jo.iloc[:,0].corr(jo.iloc[:,1], method='spearman'):+.2f}（n={len(jo)}，负=标准 Okun）")
jo2 = pd.concat([og.diff(4), unrate.diff(4)], axis=1).dropna()
print(f"  变动版 ρ={jo2.iloc[:,0].corr(jo2.iloc[:,1], method='spearman'):+.2f}（n={len(jo2)}）")

print()
print("=" * 72)
print("E. 机制：货币主义通胀链 / 持币机会成本")
print("=" * 72)
jcc = pd.concat([v, cpiY], axis=1).dropna()
print(f"  V vs CPI YoY ρ={jcc.iloc[:,0].corr(jcc.iloc[:,1], method='spearman'):+.2f}（n={len(jcc)}）")
jg = pd.concat([v, gs10], axis=1).dropna()
print(f"  V vs GS10 ρ={jg.iloc[:,0].corr(jg.iloc[:,1], method='spearman'):+.2f}（n={len(jg)}，利率=持币机会成本）")
js = pd.concat([v4, spxF4], axis=1, keys=["d", "f"]).dropna()
print(f"  V 动量 vs 标普前瞻 ρ={js['d'].corr(js['f'], method='spearman'):+.2f}（n={len(js)}）")
js0 = pd.concat([v4, spx.pct_change(4) * 100], axis=1).dropna()
print(f"  V 动量 vs 标普同期 ρ={js0.iloc[:,0].corr(js0.iloc[:,1], method='spearman'):+.2f}")

print()
print("=" * 72)
print("F. 当前画像")
print("=" * 72)
print(f"V {v.iloc[-1]:.2f}（{v.index[-1].date()}，谷 {v.min():.2f} 回升 {(v.iloc[-1] / v.min() - 1) * 100:+.0f}%，"
      f"vs 疫情前缺口 {(v.iloc[-1] / v.asof('2019-12-31') - 1) * 100:+.0f}%，4 季动量 {v4.iloc[-1]:+.1f}%）")
print(f"M2 4 季 {m4.iloc[-1]:+.1f}% | MV 动量 {(m4 + v4).iloc[-1]:+.1f}% ≈ 名义增长 {gY.iloc[-1]:+.1f}% | CPI YoY {cpiY.iloc[-1]:+.1f}%")
print(f"缺口 {og.iloc[-1]:+.1f}%（{og.index[-1].date()}）| GS10 {gs10.iloc[-1]:.2f}% | 失业 {unrate.iloc[-1]:.1f}% | "
      f"标普 4 季已实现 {(spx.iloc[-1] / spx.iloc[-5] - 1):+.1%}")
