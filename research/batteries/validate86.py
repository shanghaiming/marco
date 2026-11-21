"""检验 86：住房族——开工×许可×房贷利率（零新数据）。

HOUST（新屋开工，1959+ 814 月 0 null）、PERMITS（建筑许可，
1960+ 802 月）、MORTGAGE30（30 年房贷利率，1971+ 2904 周 0 null）、
UNRATE/GS10/CPIAUCSL/US_SPX。理论位：住房是利率传导最敏感的实体
部门（央行利率的第一响应者）+ 最大乘数部门（家具/家电/建材/就业/
地方税）；许可是开工的领先腿（纸面先动）；2001 与 2008 两场衰退
中住房扮演完全不同角色（2001 无关、2008 主角）——本族史检住房在
衰退中的角色分布与 2022-26 高利率冻结的例外性（软着陆叙事下住房
是唯一躺平的部门）。
A. 体制：开工/许可年代中枢；房贷利率时代（1981 峰 18%+ → 2021
   谷 → 当前）；实际房贷利率。
B. 主检：开工 YoY 动量带 → 标普 12 月前瞻 + 半样本（<-20% 住房
   衰退带是确认器还是领先器）。
C. 许可-开工链：PERMITS 领先 HOUST 的月数（互相关峰）；许可崩
   （12 月 <-15%）→ 衰退/标普。
D. 利率传导：房贷利率水平/12 月 Δ → 开工（弹性年代变化：1980s
   vs 2010s）；实际房贷利率（M30−CPIYoY）→ 开工。
E. 机制：开工 vs NBER 衰退（每场衰退前后开工表现——2008 主角/
   2020 旁观）；开工 vs GS10 ρ 年代。
F. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate86.py
"""
import sqlite3
import warnings

import pandas as pd

warnings.filterwarnings("ignore")
DB = "/home/muller/git/marco/backend/dev.db"

NBER = [("1969-12", "1970-11"), ("1973-11", "1975-03"), ("1980-01", "1980-07"),
        ("1981-07", "1982-11"), ("1990-07", "1991-03"), ("2001-03", "2001-11"),
        ("2007-12", "2009-06"), ("2020-02", "2020-04")]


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


houst = load("HOUST", how="last")
perm = load("PERMITS", how="last")
m30 = load("MORTGAGE30")                       # 周频 → 月均
unrate = load("UNRATE", how="last")
gs10 = load("GS10")
cpi = load("CPIAUCSL", how="last")
spx = load("US_SPX", how="last")
spxF12 = spx.shift(-12) / spx - 1
rec = load("USREC", how="last").dropna()

hY = houst.pct_change(12) * 100
pY = perm.pct_change(12) * 100
cpiY = cpi.pct_change(12) * 100
rm30 = (m30 - cpiY).dropna()                   # 实际房贷利率

print()
print("=" * 72)
print("A. 体制：开工/许可/房贷利率（1959+）")
print("=" * 72)
print(f"开工 n={len(houst)}；峰 {houst.max():.0f}k（{houst.idxmax().date()}）| 谷 {houst.min():.0f}k（{houst.idxmin().date()}）| "
      f"当前 {houst.iloc[-1]:.0f}k（{houst.index[-1].date()}）")
print("开工年代均值(k):", " ".join(f"{y}s:{houst[(houst.index.year >= y) & (houst.index.year < y + 10)].mean():.0f}"
                                   for y in range(1959, 2026, 10)))
print(f"许可当前 {perm.iloc[-1]:.0f}k（YoY {pY.iloc[-1]:+.1f}%）| 开工 YoY {hY.iloc[-1]:+.1f}%")
print(f"房贷利率 n={len(m30)}；峰 {m30.max():.1f}%（{m30.idxmax().date()}）| 谷 {m30.min():.2f}%（{m30.idxmin().date()}）| "
      f"当前 {m30.iloc[-1]:.2f}%")
print("房贷利率年代:", " ".join(f"{y}s:{m30[(m30.index.year >= y) & (m30.index.year < y + 10)].mean():.1f}%"
                                for y in range(1971, 2026, 10)))
print(f"实际房贷利率（M30−CPIYoY）当前 {rm30.iloc[-1]:+.1f}%（峰 {rm30.max():+.1f}% {rm30.idxmax().date()}）")

print()
print("=" * 72)
print("B. 开工动量 → 标普 12 月前瞻 + 半样本")
print("=" * 72)
jb = pd.concat([hY, spxF12], axis=1, keys=["v", "f"]).dropna()
print(f"可评 n={len(jb)}（{jb.index.min().date()}→{jb.index.max().date()}）")
for lab, m in (("YoY <−20% 住房衰退", jb["v"] < -20), ("−20~−10% 深降", (jb["v"] >= -20) & (jb["v"] < -10)),
               ("−10~0 弱", (jb["v"] >= -10) & (jb["v"] < 0)), ("0~+15% 扩张", (jb["v"] >= 0) & (jb["v"] < 15)),
               (">+15% 景气", jb["v"] >= 15)):
    if m.sum():
        print(f"  {lab:16s} n={m.sum():3d}: 标普 12 月 {jb.loc[m, 'f'].median():+6.1%} | 正比例 {jb.loc[m, 'f'].gt(0).mean():.0%}")
mid = jb.index[len(jb) // 2]
for lab, sub in (("前半", jb[jb.index < mid]), ("后半", jb[jb.index >= mid])):
    for name, m in (("衰退带", sub["v"] < -20), ("景气带", sub["v"] >= 15)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 标普 {sub.loc[m, 'f'].median():+6.1%}/{sub.loc[m, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("C. 许可-开工链：领先月数与许可崩信号")
print("=" * 72)
jp = pd.concat([pY, hY], axis=1, keys=["p", "h"]).dropna()
best_lag, best_rho = 0, -9
for lag in range(0, 13):
    r = jp["p"].corr(jp["h"].shift(-lag), method="spearman")
    if r > best_rho:
        best_rho, best_lag = r, lag
print(f"  许可 YoY vs 开工 YoY（开工领先 {best_lag} 月）ρ={best_rho:+.2f}（同期 ρ={jp['p'].corr(jp['h'], method='spearman'):+.2f}，n={len(jp)}）")
jc = pd.concat([pY, spxF12], axis=1, keys=["v", "f"]).dropna()
mcrash = jc["v"] < -15
if mcrash.sum():
    rr = pd.concat([pY, rec.shift(-6)], axis=1, keys=["v", "r"]).dropna()
    m2 = rr["v"] < -15
    print(f"  许可崩 <-15%: n={mcrash.sum()}: 标普 12 月 {jc.loc[mcrash, 'f'].median():+.1%}/{jc.loc[mcrash, 'f'].gt(0).mean():.0%}"
          f" | 后 6 月衰退月 {int((rr.loc[m2, 'r'] > 0).sum())}/{m2.sum()}")
midc = jc.index[len(jc) // 2]
for lab, sub in (("前半", jc[jc.index < midc]), ("后半", jc[jc.index >= midc])):
    m = sub["v"] < -15
    if m.sum():
        print(f"  {lab} 许可崩: n={m.sum()}: 标普 {sub.loc[m, 'f'].median():+6.1%}/{sub.loc[m, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("D. 利率传导：房贷利率 → 开工（弹性与年代）")
print("=" * 72)
dm30 = m30.diff(12)
jd = pd.concat([dm30, hY, spxF12], axis=1, keys=["r", "h", "f"]).dropna()
print(f"可评 n={len(jd)}（{jd.index.min().date()}→{jd.index.max().date()}）")
for lab, m in (("利率 12 月升 >+1pp", jd["r"] > 1), ("±0.5 平稳", jd["r"].abs() <= 0.5), ("降 >−1pp", jd["r"] < -1)):
    if m.sum():
        print(f"  {lab:14s} n={m.sum():3d}: 开工 YoY 中位 {jd.loc[m, 'h'].median():+6.1f}% | 标普 12 月 {jd.loc[m, 'f'].median():+6.1%}/{jd.loc[m, 'f'].gt(0).mean():.0%}")
for lab, sub in (("1971–1990", jd[jd.index <= "1990-12-31"]), ("1991–2010", jd[(jd.index > "1990-12-31") & (jd.index <= "2010-12-31")]),
                 ("2011–2026", jd[jd.index > "2010-12-31"])):
    m = sub["r"] > 1
    if m.sum():
        print(f"  {lab} 升息期: n={m.sum()}: 开工 YoY {sub.loc[m, 'h'].median():+.1f}%")
jr = pd.concat([rm30, hY], axis=1, keys=["r", "h"]).dropna()
print(f"  实际房贷利率 vs 开工 YoY ρ={jr['r'].corr(jr['h'], method='spearman'):+.2f}（n={len(jr)}）")

print()
print("=" * 72)
print("E. 机制：每场衰退的住房角色")
print("=" * 72)
for s, e in NBER:
    st = pd.Period(s, freq="M").to_timestamp("M")
    if st < houst.index[12]:
        continue
    pre = hY.asof(st - pd.DateOffset(months=12))
    at = hY[st: pd.Period(e, freq="M").to_timestamp("M")].min()
    print(f"  {s} 衰退：前 12 月开工 YoY {pre:+6.1f}% → 衰退内最深 {at:+6.1f}%")
jg = pd.concat([hY, gs10.diff(12)], axis=1, keys=["h", "r"]).dropna()
print(f"  开工 YoY vs GS10 12 月Δ ρ={jg['h'].corr(jg['r'], method='spearman'):+.2f}（n={len(jg)}，利率敏感度）")
for lab, sub in (("1980s", jg[jg.index <= "1989-12-31"]), ("2010s+", jg[jg.index > "2009-12-31"])):
    print(f"    {lab}: ρ={sub['h'].corr(sub['r'], method='spearman'):+.2f}（n={len(sub)}）")

print()
print("=" * 72)
print("F. 当前画像")
print("=" * 72)
print(f"开工 {houst.iloc[-1]:.0f}k（YoY {hY.iloc[-1]:+.1f}%，{houst.index[-1].date()}）| 许可 {perm.iloc[-1]:.0f}k（YoY {pY.iloc[-1]:+.1f}%）| "
      f"房贷利率 {m30.iloc[-1]:.2f}%（12 月 Δ {dm30.iloc[-1]:+.2f}pp）")
print(f"实际房贷利率 {rm30.iloc[-1]:+.1f}% | vs 2019 均值开工 {houst['2019'].mean():.0f}k 缺口 {(houst.iloc[-1] / houst['2019'].mean() - 1) * 100:+.0f}% | "
      f"失业 {unrate.iloc[-1]:.1f}% | 标普 12 月已实现 {(spx.iloc[-1] / spx.iloc[-13] - 1):+.1%}")
