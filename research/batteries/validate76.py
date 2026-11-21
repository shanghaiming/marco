"""检验 76：平均时薪 AHE——工资-通胀螺旋腿（零新数据）。

AHE（私人部门平均时薪，月频 1964-01 起 754 行无 NULL）在库未做
主族。理论位：工资 = 通胀的「人腿」（产能是机器腿 v70、库存是
货腿 v71——供给侧通胀三部曲的最后一块）。70s 工资-价格螺旋是
滞胀叙事核心；v70 证明产能→CPI 传导 1996 后死亡，本族检验工资
腿是否同样死亡，以及工资菲利普斯曲线（失业×工资）是否变平。
A. 体制：工资 YoY 年代中枢、极值、expanding 分位（YoY 用同日历
   月配对法，防 CPI 族单行 NULL 错位教训复用）。
B. 工资菲利普斯曲线分时代：失业率分桶 × 工资 YoY——曲线是否
   变平（1964–85 / 1986–2007 / 2008+ 三段）。
C. 工资 → 通胀传导（v70 姊妹检验）：工资 expanding 高分位 →
   CPI/核心 CPI 12 月后变化 pp，前半/后半——工资腿死没死。
D. 工资 → 标普 12 月前瞻（2004+）+ 半样本。
E. 机制：vs 通胀预期 T5YIE（2003+）、vs 产能利用率（v70 轴）、
   美联储反应函数姊妹版（工资高分位后 12 月利率变化——美联储
   盯工资吗）。
F. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate76.py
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
    """同日历月配对 YoY（防单行 NULL 后 pct_change 跨 13 月，v70/v74 教训）。"""
    out = {}
    for i in range(len(s)):
        pk = s.index[i] - pd.DateOffset(years=1)
        if pk in s.index:
            out[s.index[i]] = (s.iloc[i] / s.loc[pk] - 1) * 100
    return pd.Series(out, dtype=float).sort_index()


ahe = load("AHE", how="last").dropna()
cpi = load("CPIAUCSL", how="last").dropna()
core = load("CPILFESL", how="last").dropna()
pce = load("PCEPILFE", how="last").dropna()
unrate = load("UNRATE", how="last").dropna()
capu = load("CAP_UTIL", how="last").dropna()
ff = load("FEDFUNDS", how="last").dropna()
t5yie = load("T5YIE", how="ME").dropna()
spx = load("US_SPX", how="last")

wage = yoy(ahe)
cpiY = yoy(cpi)
coreY = yoy(core)
pceY = yoy(pce)
spxF12 = spx.shift(-12) / spx - 1
cpiF12 = cpiY.shift(-12) - cpiY        # 12 月后 CPI 同比变化 pp
coreF12 = coreY.shift(-12) - coreY

print()
print("=" * 72)
print("A. 体制与分位（1964+）")
print("=" * 72)
print(f"工资 YoY n={len(wage)} 月（{wage.index.min().date()}→{wage.index.max().date()}）")
print(f"极值 [{wage.min():.1f}%（{wage.idxmin().date()}）, {wage.max():.1f}%（{wage.idxmax().date()}）]")
print("年代均值:", " ".join(f"{y}s:{wage[(wage.index.year >= y) & (wage.index.year < y + 10)].mean():.1f}%"
                              for y in range(1964, 2026, 10)))
expPct = wage.expanding(min_periods=60).apply(lambda x: (x <= x.iloc[-1]).mean(), raw=False)
print(f"当前 {wage.iloc[-1]:.1f}%（{wage.index[-1].date()}，expanding {expPct.iloc[-1]:.0%} 分位）")
print("全史最高 8 读数:", " ".join(f"{d.date()}:{v:.1f}" for d, v in wage.nlargest(8).sort_index().items()))

print()
print("=" * 72)
print("B. 工资菲利普斯曲线分时代（失业分桶 × 工资 YoY 中位）")
print("=" * 72)
jp = pd.concat([wage, unrate], axis=1, keys=["w", "u"]).dropna()
for lab, sub in (("1964–85 大通胀", jp[jp.index <= "1985-12-31"]),
                 ("1986–2007 大缓和", jp[(jp.index > "1985-12-31") & (jp.index <= "2007-12-31")]),
                 ("2008–2019 零界", jp[(jp.index > "2007-12-31") & (jp.index <= "2019-12-31")]),
                 ("2020+ 疫后", jp[jp.index > "2019-12-31"])):
    bins = [(">6%", sub["u"] > 6), ("5–6", (sub["u"] > 5) & (sub["u"] <= 6)),
            ("4–5", (sub["u"] > 4) & (sub["u"] <= 5)), ("<4%", sub["u"] <= 4)]
    row = " ".join(f"{lab2}:{sub.loc[m, 'w'].median():.1f}%" if m.sum() else f"{lab2}:—"
                   for lab2, m in bins)
    rho = sub["w"].corr(sub["u"], method="spearman")
    print(f"  {lab:14s} ρ(工资,失业)={rho:+.2f}: {row}")

print()
print("=" * 72)
print("C. 工资 → 通胀传导（era 检验：工资高分位后 12 月 CPI 变化）")
print("=" * 72)
jc = pd.concat([expPct, cpiF12, coreF12], axis=1, keys=["p", "c", "k"]).dropna()
print(f"可评 n={len(jc)}（{jc.index.min().date()}→{jc.index.max().date()}）")
mid = jc.index[len(jc) // 2]
for lab, sub in (("前半", jc[jc.index < mid]), ("后半", jc[jc.index >= mid]), ("全样本", jc)):
    hi = sub[sub["p"] > 0.8]
    lo = sub[sub["p"] <= 0.2]
    if len(hi) and len(lo):
        print(f"  {lab}: 工资>80%分位（n={len(hi)}）后 12 月 CPI {hi['c'].median():+.2f}pp / 核心 {hi['k'].median():+.2f}pp"
              f" | <20%分位（n={len(lo)}）CPI {lo['c'].median():+.2f}pp / 核心 {lo['k'].median():+.2f}pp")
# 同期相关 era
for lab, sub in (("前半", wage[wage.index < mid]), ("后半", wage[wage.index >= mid])):
    jj = pd.concat([sub, cpiY], axis=1).dropna()
    kk = pd.concat([sub, coreY], axis=1).dropna()
    print(f"  {lab} 工资×CPI 同期 ρ={jj.iloc[:,0].corr(jj.iloc[:,1], method='spearman'):+.2f}"
          f" ×核心 ρ={kk.iloc[:,0].corr(kk.iloc[:,1], method='spearman'):+.2f}")

print()
print("=" * 72)
print("D. 工资水平带 → 标普 12 月前瞻（2004+ 共样本）")
print("=" * 72)
bb = pd.concat([wage, spxF12], axis=1, keys=["v", "f"]).dropna()
print(f"可评 n={len(bb)}（{bb.index.min().date()}→{bb.index.max().date()}）")
for lab, m in (">5% 高工资", bb["v"] > 5), ("4–5", (bb["v"] > 4) & (bb["v"] <= 5)), ("3–4", (bb["v"] > 3) & (bb["v"] <= 4)), ("≤3% 低工资", bb["v"] <= 3):
    if m.sum():
        print(f"  {lab:9s} n={m.sum():3d}: 标普 12 月 {bb.loc[m,'f'].median():+6.1%} | 正比例 {bb.loc[m,'f'].gt(0).mean():.0%}")
midb = bb.index[len(bb) // 2]
for lab, sub in (("前半", bb[bb.index < midb]), ("后半", bb[bb.index >= midb])):
    for name, m in (("高工资", sub["v"] > 5), ("低工资", sub["v"] <= 3)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 标普 {sub.loc[m,'f'].median():+6.1%}/{sub.loc[m,'f'].gt(0).mean():.0%}")
cc = pd.concat([expPct, spxF12], axis=1, keys=["p", "f"]).dropna()
for lab, m in (("极高 >80%", cc["p"] > 0.8), ("偏低 20-40%", (cc["p"] > 0.2) & (cc["p"] <= 0.4)), ("极低 <20%", cc["p"] <= 0.2)):
    if m.sum():
        print(f"  无前视 {lab:9s} n={m.sum():3d}: 标普 {cc.loc[m,'f'].median():+6.1%}/{cc.loc[m,'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("E. 机制：通胀预期 / 产能 / 美联储反应")
print("=" * 72)
jt = pd.concat([wage, t5yie], axis=1).dropna()
print(f"  工资 vs T5YIE 盈亏平衡（2003+ n={len(jt)}）：同期 ρ={jt.iloc[:,0].corr(jt.iloc[:,1], method='spearman'):+.2f}")
jk = pd.concat([wage, capu], axis=1).dropna()
print(f"  工资 vs 产能利用率：同期 ρ={jk.iloc[:,0].corr(jk.iloc[:,1], method='spearman'):+.2f}（v70 轴：人腿与机器腿）")
# 美联储反应（v70 姊妹版）：工资高分位后 12 月 FEDFUNDS 变化
jf = pd.concat([expPct, ff, ff.shift(-12)], axis=1, keys=["p", "f0", "f12"]).dropna()
for lab, m in (("工资>80%分位", jf["p"] > 0.8), ("<20%分位", jf["p"] <= 0.2), ("其余", (jf["p"] > 0.2) & (jf["p"] <= 0.8))):
    sub = jf[m]
    if len(sub):
        print(f"  {lab}（n={len(sub)}）后 12 月 FEDFUNDS 变化 {(sub['f12'] - sub['f0']).median():+.2f}pp")

print()
print("=" * 72)
print("F. 当前画像")
print("=" * 72)
print(f"工资 YoY {wage.iloc[-1]:.1f}%（{wage.index[-1].date()}，expanding {expPct.iloc[-1]:.0%} 分位）")
print("近 24 月: " + " ".join(f"{d.date()}:{v:.1f}" for d, v in wage.tail(24).items() if d.month in (1, 4, 7, 10)))
print(f"对照：CPI {cpiY.iloc[-1]:.1f}%、核心 CPI {coreY.iloc[-1]:.1f}%、核心 PCE {pceY.iloc[-1]:.1f}%、"
      f"失业 {unrate.iloc[-1]:.1f}%、产能 {capu.iloc[-1]:.1f}、FEDFUNDS {ff.iloc[-1]:.2f}%、"
      f"标普 12 月已实现 {(spx.iloc[-1] / spx.iloc[-13] - 1):+.1%}")
