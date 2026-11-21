"""检验 89：核心通胀族——核心 PCE×总 PCE×耐用品（零新数据）。

PCEPILFE（核心 PCE 物价指数，1959+ 813 月 0 null = 美联储 2% 目标
的官方口径指标）、PCEPI（总 PCE 物价指数 813 月 0 null）、
DURABLES_PCE（耐用品消费 813 月 0 null，利率敏感消费腿）。理论
位：本平台已检 CPI（v84 用 CPIAUCSL）、通胀预期（v77 T5YIE）、
工资（v76 AHE）——但美联储政策反应函数的 anchor 指标本体（核心
PCE）从未直接检验；核心 vs 总 PCE 剪刀差 = 供给侧（能源/食品）
扰动滤除器；耐用品是住房之外第二利率敏感消费部门（2021-22 商品
通胀 → 2023-24 商品通缩的耐用品周期）。与 v76（工资→通胀 era
死亡）对话：核心 PCE 是否同样 era 化？与 v77（市场赌通胀回落）
对话：核心 PCE 实际值 vs 盈亏平衡预期的裂口。
A. 体制：核心/总 PCE YoY 年代；剪刀差年代；耐用品年代。
B. 主检（引擎候选）：核心 PCE YoY 带 → 标普 12 月前瞻 + 半样本
   （美联储反应函数的资产价格影子）。
C. 剪刀差：总−核心（供给侧扰动）带 → 标普/CPI 后续（扰动持续性）。
D. 耐用品：真实耐用品消费动量（利率敏感第二部门）→ 标普/衰退；
   vs 房贷利率（v86 对话）。
E. 机制：核心 PCE vs CPI（两口径差）；vs 失业（菲利普斯现代版）；
   vs T5YIE（实际 vs 预期裂口，v77 对话）；美联储反应（核心 PCE
   >2.5% 时 FF 动作）。
F. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate89.py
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


core = load("PCEPILFE", how="last")     # 核心 PCE 物价指数
tot = load("PCEPI", how="last")         # 总 PCE 物价指数
dur = load("DURABLES_PCE", how="last")  # 耐用品消费（名义）
cpi = load("CPIAUCSL", how="last")
ff = load("FEDFUNDS")
unrate = load("UNRATE", how="last")
m30 = load("MORTGAGE30")
spx = load("US_SPX", how="last")
rec = load("USREC", how="last").dropna()
spxF12 = spx.shift(-12) / spx - 1

coreY = core.pct_change(12) * 100
totY = tot.pct_change(12) * 100
sc = totY - coreY                      # 剪刀差（供给侧扰动计）
durR = (dur / tot).dropna()            # 真实耐用品（名义/总PCE平减）
durRY = durR.pct_change(12) * 100

print()
print("=" * 72)
print("A. 体制：核心/总 PCE + 耐用品")
print("=" * 72)
print(f"核心 PCE n={len(coreY.dropna())}；当前 {coreY.iloc[-1]:.2f}%（{coreY.index[-1].date()}，美联储目标 2%）| "
      f"范围 [{coreY.min():.1f}（{coreY.idxmin().date()}）, {coreY.max():.1f}（{coreY.idxmax().date()}）]")
print("核心 PCE YoY 年代:", " ".join(
    f"{y}s:{coreY[(coreY.index.year >= y) & (coreY.index.year < y + 10)].mean():.1f}%"
    for y in range(1960, 2026, 10) if len(coreY[(coreY.index.year >= y) & (coreY.index.year < y + 10)].dropna())))
print(f"总 PCE 当前 {totY.iloc[-1]:.2f}% | 剪刀差（总−核心）当前 {sc.iloc[-1]:+.2f}pp | "
      f"剪刀差范围 [{sc.min():+.1f}（{sc.idxmin().date()}）, {sc.max():+.1f}（{sc.idxmax().date()}）]")
print(f"真实耐用品 YoY 当前 {durRY.iloc[-1]:+.1f}% | 范围 [{durRY.min():+.1f}（{durRY.idxmin().date()}）, {durRY.max():+.1f}（{durRY.idxmax().date()}）]")

print()
print("=" * 72)
print("B. 主检（引擎候选）：核心 PCE YoY 带 → 标普 + 半样本")
print("=" * 72)
jb = pd.concat([coreY, spxF12], axis=1, keys=["v", "f"]).dropna()
print(f"可评 n={len(jb)}（{jb.index.min().date()}→{jb.index.max().date()}）")
for lab, m in (("<1.5% 通缩区", jb["v"] < 1.5), ("1.5~2.5% 目标区", (jb["v"] >= 1.5) & (jb["v"] < 2.5)),
               ("2.5~3.5% 偏热", (jb["v"] >= 2.5) & (jb["v"] < 3.5)), ("≥3.5% 热通胀", jb["v"] >= 3.5)):
    if m.sum():
        print(f"  {lab:14s} n={m.sum():3d}: 标普 12 月 {jb.loc[m, 'f'].median():+6.1%} | 正比例 {jb.loc[m, 'f'].gt(0).mean():.0%}")
mid = jb.index[len(jb) // 2]
for lab, sub in (("前半", jb[jb.index < mid]), ("后半", jb[jb.index >= mid])):
    for name, m in (("通缩区", sub["v"] < 1.5), ("热通胀", sub["v"] >= 3.5)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 标普 {sub.loc[m, 'f'].median():+6.1%}/{sub.loc[m, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("C. 剪刀差（供给侧扰动计）→ 标普 / 扰动持续性")
print("=" * 72)
jd = pd.concat([sc, spxF12, totY.shift(-12) - totY], axis=1, keys=["v", "f", "decay"]).dropna()
print(f"可评 n={len(jd)}")
for lab, m in (("<−1pp 供给侧通缩（能源跌）", jd["v"] < -1), ("±0.5 中性", jd["v"].abs() <= 0.5), (">+1pp 供给冲击", jd["v"] > 1)):
    if m.sum():
        print(f"  {lab:20s} n={m.sum():3d}: 标普 12 月 {jd.loc[m, 'f'].median():+6.1%}/{jd.loc[m, 'f'].gt(0).mean():.0%} | "
              f"总 PCE 次年Δ {jd.loc[m, 'decay'].median():+.1f}pp")
midd = jd.index[len(jd) // 2]
for lab, sub in (("前半", jd[jd.index < midd]), ("后半", jd[jd.index >= midd])):
    m = sub["v"] > 1
    if m.sum():
        print(f"  {lab} 供给冲击: n={m.sum()}: 标普 {sub.loc[m, 'f'].median():+6.1%}/{sub.loc[m, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("D. 耐用品（利率敏感第二部门）→ 标普/衰退 + vs 房贷利率")
print("=" * 72)
je = pd.concat([durRY, spxF12], axis=1, keys=["v", "f"]).dropna()
print(f"可评 n={len(je)}")
for lab, m in (("<−5% 耐用品衰退", je["v"] < -5), ("−5~0 弱", (je["v"] >= -5) & (je["v"] < 0)),
               ("0~+5% 正常", (je["v"] >= 0) & (je["v"] < 5)), (">+5% 景气", je["v"] >= 5)):
    if m.sum():
        print(f"  {lab:14s} n={m.sum():3d}: 标普 12 月 {je.loc[m, 'f'].median():+6.1%}/{je.loc[m, 'f'].gt(0).mean():.0%}")
mide = je.index[len(je) // 2]
for lab, sub in (("前半", je[je.index < mide]), ("后半", je[je.index >= mide])):
    for name, m in (("衰退", sub["v"] < -5), ("景气", sub["v"] >= 5)):
        if m.sum():
            print(f"  {lab} 耐用品{name}: n={m.sum()}: 标普 {sub.loc[m, 'f'].median():+6.1%}/{sub.loc[m, 'f'].gt(0).mean():.0%}")
jer = pd.concat([durRY, m30.diff(12)], axis=1).dropna()
print(f"  真实耐用品 YoY vs 房贷利率 12 月Δ ρ={jer.iloc[:,0].corr(jer.iloc[:,1], method='spearman'):+.2f}（n={len(jer)}，v86 对话）")
# 衰退内耐用品
for s, e in NBER:
    st = pd.Period(s, freq="M").to_timestamp("M")
    if st < durR.index[12]:
        continue
    at = durRY[st: pd.Period(e, freq="M").to_timestamp("M")].min()
    print(f"    {s} 衰退内真实耐用品最深 {at:+6.1f}%")

print()
print("=" * 72)
print("E. 机制：口径差 / 菲利普斯 / 预期裂口 / 美联储反应")
print("=" * 72)
j1 = pd.concat([coreY, cpi.pct_change(12) * 100], axis=1).dropna()
print(f"  核心 PCE vs CPI YoY ρ={j1.iloc[:,0].corr(j1.iloc[:,1]):+.2f} | 中位差（CPI−核心PCE）{(j1.iloc[:,1] - j1.iloc[:,0]).median():+.2f}pp（两口径）")
j2 = pd.concat([coreY, unrate], axis=1).dropna()
for lab, sub in (("1960–1989", j2[j2.index <= "1989-12-31"]), ("1990–2019", j2[(j2.index > "1989-12-31") & (j2.index <= "2019-12-31")]),
                 ("2020–2026", j2[j2.index > "2019-12-31"])):
    print(f"    菲利普斯 {lab}: ρ={sub.iloc[:,0].corr(sub.iloc[:,1]):+.2f}（n={len(sub)}）")
j3 = pd.concat([coreY, ff.diff(12)], axis=1).dropna()
hot = j3.iloc[:, 0] >= 2.5
print(f"  核心 PCE ≥2.5% 时 FF 12 月Δ 中位 {j3.loc[hot, j3.columns[1]].median():+.2f}pp（n={hot.sum()}）vs <2.5% 时 {j3.loc[~hot, j3.columns[1]].median():+.2f}pp")

print()
print("=" * 72)
print("F. 当前画像")
print("=" * 72)
print(f"核心 PCE {coreY.iloc[-1]:.2f}%（{coreY.index[-1].date()}）| 总 PCE {totY.iloc[-1]:.2f}% | 剪刀差 {sc.iloc[-1]:+.2f}pp | "
      f"真实耐用品 YoY {durRY.iloc[-1]:+.1f}%")
print(f"CPI {(cpi / cpi.shift(12) - 1).iloc[-12:].dropna().iloc[-1] * 100:.1f}% | FF {ff.iloc[-1]:.2f}% | 失业 {unrate.iloc[-1]:.1f}% | "
      f"标普 12 月已实现 {(spx.iloc[-1] / spx.iloc[-13] - 1):+.1%}")
