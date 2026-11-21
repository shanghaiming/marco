"""检验 82：贝弗里奇族——空缺×离职×匹配效率（零新数据）。

JOB_OPENINGS/QUITS_RATE/HIRES_RATE（JOLTS，2000+ 310 月）、
UNEMP_DURATION（失业平均持续周数，946 月）、MFG_WEEKLY_HOURS
（制造业每周工时，1138 月）、UNRATE/LABOR_FORCE。v80 检验了
就业数量（萨姆+初请），本族检验匹配效率与边际调整——2022-23
大辩论核心：空缺降而失业不升 = 贝弗里奇曲线左移软着陆 vs
萨姆派反对；quits = 劳动者信心的实值版（微观 v74）；每周工时
= 零雇佣裁员的第一响应（边际劳动调整）。
A. 体制：空缺/离职年代中枢；贝弗里奇曲线散点 era 位移。
B. 空缺/失业比（V/U）→ 标普 12 月前瞻 + 半样本。
C. Quits 离职率（敢辞 = 信心实值）→ 标普前瞻；vs UMCSENT。
D. 边际调整：MFG 每周工时 3 月降 >0.3h（零裁员首信号）→
   衰退/标普；失业持续周数升（错配加剧）。
E. 机制：贝弗里奇曲线位移检测（2020 前后空缺−失业关系）；
   quits vs 空缺；vs EPU。
F. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate82.py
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
    s = s.dropna()
    if how == "ME":
        s = s.resample("ME").mean()
    else:
        s = s.resample("ME").last()
    s.index = s.index.to_period("M").to_timestamp("M")
    return s[~s.index.duplicated(keep="last")]


jo = load("JOB_OPENINGS", how="last").dropna()
quits = load("QUITS_RATE", how="last").dropna()
hires = load("HIRES_RATE", how="last").dropna()
dur = load("UNEMP_DURATION", how="last").dropna()
hours = load("MFG_WEEKLY_HOURS", how="last").dropna()
unrate = load("UNRATE", how="last").dropna()
labor = load("LABOR_FORCE", how="last").dropna()
umc = load("UMCSENT")
epu = load("EPU")
spx = load("US_SPX", how="last")
spxF12 = spx.shift(-12) / spx - 1
rec = load("USREC", how="last").dropna()

# 空缺率（%）与 V/U 比
vjr = pd.concat([jo, labor], axis=1, keys=["j", "l"]).dropna()
vrate = vjr["j"] / (vjr["j"] + vjr["l"] * 1000) * 100      # jo 单位千、labor 单位千人×1000?
vu = (jo / (unrate / 100 * labor * 1000)).dropna()          # V/U 比（先按同单位试探）
if vu.median() > 50 or vu.median() < 0.01:
    vu = (jo / (unrate / 100 * labor)).dropna()

print()
print("=" * 72)
print("A. 体制：JOLTS 年代与贝弗里奇曲线（2000+）")
print("=" * 72)
print(f"空缺 n={len(jo)}（{jo.index.min().date()}→{jo.index.max().date()}）；"
      f"当前 {jo.iloc[-1] / 1000:.2f}M（{jo.index[-1].date()}，峰 {jo.max() / 1000:.2f}M {jo.idxmax().date()}）")
print("空缺年代均值(M):", " ".join(
    f"{y}s:{jo[(jo.index.year >= y) & (jo.index.year < y + 10)].mean() / 1000:.2f}"
    for y in range(2000, 2026, 10)))
print(f"quits 当前 {quits.iloc[-1]:.1f}%（峰 {quits.max():.1f}% {quits.idxmax().date()}，"
      f"谷 {quits.min():.1f}% {quits.idxmin().date()}）| hires 当前 {hires.iloc[-1]:.1f}%")
print(f"失业持续 {dur.iloc[-1]:.1f} 周（峰 {dur.max():.1f} {dur.idxmax().date()}）| "
      f"MFG 工时 {hours.iloc[-1]:.1f}h（谷 {hours.min():.1f} {hours.idxmin().date()}）")
print(f"V/U 比当前 {vu.iloc[-1]:.2f}（中位校验 {vu.median():.2f}，极值 [{vu.min():.2f}, {vu.max():.2f}]）")

print()
print("=" * 72)
print("B. 空缺/失业比 V/U → 标普 12 月前瞻（2004+）")
print("=" * 72)
jb = pd.concat([vu, spxF12], axis=1, keys=["v", "f"]).dropna()
print(f"可评 n={len(jb)}（{jb.index.min().date()}→{jb.index.max().date()}）")
for lab, m in (("V/U >2 过热", jb["v"] > 2), ("1.5–2 偏热", (jb["v"] > 1.5) & (jb["v"] <= 2)),
               ("0.8–1.5 平衡", (jb["v"] > 0.8) & (jb["v"] <= 1.5)), ("<0.8 松", jb["v"] <= 0.8)):
    if m.sum():
        print(f"  {lab:10s} n={m.sum():3d}: 标普 12 月 {jb.loc[m, 'f'].median():+6.1%} | 正比例 {jb.loc[m, 'f'].gt(0).mean():.0%}")
mid = jb.index[len(jb) // 2]
for lab, sub in (("前半", jb[jb.index < mid]), ("后半", jb[jb.index >= mid])):
    for name, m in (("过热", sub["v"] > 2), ("松", sub["v"] <= 0.8)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 标普 {sub.loc[m, 'f'].median():+6.1%}/{sub.loc[m, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("C. Quits 离职率（敢辞=信心实值）→ 标普前瞻 + vs 信心")
print("=" * 72)
jq = pd.concat([quits, spxF12], axis=1, keys=["v", "f"]).dropna()
for lab, m in (("quits >3% 高", jq["v"] > 3), ("2.5–3", (jq["v"] > 2.5) & (jq["v"] <= 3)),
               ("2–2.5", (jq["v"] > 2) & (jq["v"] <= 2.5)), ("<2% 冰封", jq["v"] <= 2)):
    if m.sum():
        print(f"  {lab:10s} n={m.sum():3d}: 标普 12 月 {jq.loc[m, 'f'].median():+6.1%}/{jq.loc[m, 'f'].gt(0).mean():.0%}")
midq = jq.index[len(jq) // 2]
for lab, sub in (("前半", jq[jq.index < midq]), ("后半", jq[jq.index >= midq])):
    m = sub["v"] <= 2
    if m.sum():
        print(f"  {lab} 冰封: n={m.sum():3d}: 标普 {sub.loc[m, 'f'].median():+6.1%}/{sub.loc[m, 'f'].gt(0).mean():.0%}")
ju = pd.concat([quits, umc], axis=1).dropna()
print(f"  quits vs UMCSENT ρ={ju.iloc[:,0].corr(ju.iloc[:,1], method='spearman'):+.2f}（n={len(ju)}，微观信心 vs 宏观信心）")

print()
print("=" * 72)
print("D. 边际调整：每周工时与失业持续（长史腿）")
print("=" * 72)
h3 = hours.diff(3)
jh = pd.concat([h3, rec.shift(-6), spxF12], axis=1, keys=["d", "r", "f"]).dropna()
print(f"可评 n={len(jh)}（{jh.index.min().date()}→{jh.index.max().date()}）")
for lab, m in (("工时 3 月降 >0.3h", jh["d"] < -0.3), ("平稳 ±0.2", jh["d"].abs() <= 0.2), ("增 >+0.2h", jh["d"] > 0.2)):
    if m.sum():
        rr = jh.loc[m, "r"]
        print(f"  {lab:14s} n={m.sum():3d}: 后 6 月衰退月 {int((rr > 0).sum())}/{m.sum()} | 标普 12 月 {jh.loc[m, 'f'].median():+6.1%}/{jh.loc[m, 'f'].gt(0).mean():.0%}")
midh = jh.index[len(jh) // 2]
for lab, sub in (("前半", jh[jh.index < midh]), ("后半", jh[jh.index >= midh])):
    m = sub["d"] < -0.3
    if m.sum():
        rr = sub.loc[m, "r"]
        print(f"  {lab} 工时降: n={m.sum():3d}: 衰退月 {int((rr > 0).sum())}/{m.sum()} | 标普 {sub.loc[m, 'f'].median():+6.1%}/{sub.loc[m, 'f'].gt(0).mean():.0%}")
jd2 = pd.concat([dur.diff(12), spxF12], axis=1, keys=["d", "f"]).dropna()
for lab, m in (("持续 12 月升 >+4 周", jd2["d"] > 4), ("降 <−4 周", jd2["d"] < -4)):
    if m.sum():
        print(f"  {lab:15s} n={m.sum():3d}: 标普 {jd2.loc[m, 'f'].median():+6.1%}/{jd2.loc[m, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("E. 机制：贝弗里奇曲线位移 + quits×空缺")
print("=" * 72)
jbc = pd.concat([vrate if vrate.median() < 100 else jo / 1000, unrate], axis=1, keys=["v", "u"]).dropna()
jbc = jbc[jbc.index >= "2000-01-01"]
for lab, sub in (("2010–19", jbc[(jbc.index > "2009-12-31") & (jbc.index <= "2019-12-31")]),
                 ("2020–22 疫情", jbc[(jbc.index > "2019-12-31") & (jbc.index <= "2022-12-31")]),
                 ("2023+", jbc[jbc.index > "2022-12-31"])):
    if len(sub) > 6:
        rho = sub["v"].corr(sub["u"], method="spearman")
        print(f"  贝弗里奇 {lab}: ρ(空缺,失业)={rho:+.2f} | 空缺 [{sub['v'].min():.1f},{sub['v'].max():.1f}] × 失业 [{sub['u'].min():.1f},{sub['u'].max():.1f}]")
jqo = pd.concat([quits, jo], axis=1).dropna()
print(f"  quits vs 空档数 ρ={jqo.iloc[:,0].corr(jqo.iloc[:,1], method='spearman'):+.2f}（n={len(jqo)}，景气双簧）")
je = pd.concat([quits, epu], axis=1).dropna()
print(f"  quits vs EPU ρ={je.iloc[:,0].corr(je.iloc[:,1], method='spearman'):+.2f}（不确定性 × 敢辞）")

print()
print("=" * 72)
print("F. 当前画像")
print("=" * 72)
print(f"空缺 {jo.iloc[-1] / 1000:.2f}M × 失业 {unrate.iloc[-1]:.1f}% × V/U {vu.iloc[-1]:.2f} | "
      f"quits {quits.iloc[-1]:.1f}% × hires {hires.iloc[-1]:.1f}% | 失业持续 {dur.iloc[-1]:.1f} 周 | MFG 工时 {hours.iloc[-1]:.1f}h（3 月 {h3.iloc[-1]:+.1f}h）")
print(f"对照：UMCSENT {umc.iloc[-1]:.1f} | EPU {epu.iloc[-1]:.0f} | 标普 12 月已实现 {(spx.iloc[-1] / spx.iloc[-13] - 1):+.1%}")
