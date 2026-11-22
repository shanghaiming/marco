"""检验 93：生产率族——NFB 生产率×单位劳动成本×实际报酬（零新数据）。

PROD_NFB（非农企业部门产出/小时 = 劳动生产率，1947+ 319 季 78 年）、
ULC_NFB（单位劳动成本）、REAL_COMP（实际报酬/小时）。理论位：工资
（v76 AHE）+ 利润（v90 NIPA 份额）+ 生产率（本族）三角闭合——分配
恒等式：劳动份额 = 实际报酬/生产率；利润份额上升（v90：13.1% 史高）
⇔ 生产率增速跑赢实际工资增速。78 年含 1950s 黄金时代、1973-82 生产
率崩塌（滞胀根源）、1995-2004 IT 复兴、2005-19 大停滞、2020s AI
加速？（当前画像核心问题）。
A. 体制：生产率/ULC/实际报酬年代中枢（世纪三线）。
B. 主检（引擎候选）：生产率增速带 → 标普 12 月前瞻 + 半样本。
C. ULC 腿：ULC 增速 → CPI/PCE（v4「ULC>3% → 粘性 CPI 最强」的
   世纪口径重检）+ → 标普（成本挤压股市?）。
D. 分配恒等式：劳动份额 = REAL_COMP/PROD 复算 vs v90 利润份额镜像；
   生产率-实际工资缺口 → 利润份额变动。
E. 机制：生产率 vs GS10（生产率抬自然利率?）；生产率加速 episode
   盘点（4Q YoY 跳升 >2pp 的年代）；生产率 vs 利润 YoY。
F. 当前画像：AI 生产率加速是否已在 NFB 数据中现形。

运行：backend/.venv/bin/python3 research/batteries/validate93.py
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
    freq = "QE" if q else "ME"
    s = s.resample(freq).last() if how == "last" else s.resample(freq).mean()
    s.index = s.index.to_period(freq[0]).to_timestamp(freq[0])
    return s[~s.index.duplicated(keep="last")]


prod = load("PROD_NFB", how="last", q=True)    # 生产率（指数，产出/小时）
ulc = load("ULC_NFB", how="last", q=True)      # 单位劳动成本（指数）
comp = load("REAL_COMP", how="last", q=True)   # 实际报酬/小时（指数）
cpi = load("CPIAUCSL", how="last")
pce = load("PCEPI", how="last")
gs10 = load("GS10")
spx = load("US_SPX", how="last")
cp = load("CORP_PROFITS", how="last", q=True)  # v90 对话
gdp = load("GDP", how="last", q=True)
spxF12 = spx.shift(-12) / spx - 1

p4 = prod.pct_change(4) * 100                  # 生产率 4 季 YoY
u4 = ulc.pct_change(4) * 100
c4 = comp.pct_change(4) * 100
labShare = (comp / prod * 100).dropna()        # 劳动份额（实际报酬/生产率，%）
profShare = (cp / gdp * 100).dropna()          # 利润份额（v90 同口径）
p4M = p4.resample("ME").last().ffill()
u4M = u4.resample("ME").last().ffill()

print()
print("=" * 72)
print("A. 体制：世纪三线（78 年）")
print("=" * 72)
print(f"生产率 n={len(p4.dropna())}（{p4.dropna().index.min().date()}→{p4.dropna().index.max().date()}）；当前 4 季 {p4.iloc[-1]:+.1f}% | "
      f"极值 [{p4.min():+.1f}（{p4.idxmin().date()}）, {p4.max():+.1f}（{p4.idxmax().date()}）]")
for name, s in (("生产率", p4), ("ULC", u4), ("实际报酬", c4)):
    print(f"{name}年代:", " ".join(
        f"{y}s:{s[(s.index.year >= y) & (s.index.year < y + 10)].mean():+.1f}"
        for y in range(1950, 2026, 10) if len(s[(s.index.year >= y) & (s.index.year < y + 10)].dropna())))

print()
print("=" * 72)
print("B. 主检（引擎候选）：生产率增速带 → 标普 12 月 + 半样本")
print("=" * 72)
jb = pd.concat([p4M, spxF12], axis=1, keys=["v", "f"]).dropna()
print(f"可评 n={len(jb)}（{jb.index.min().date()}→{jb.index.max().date()}）")
for lab, m in (("停滞 <1%", jb["v"] < 1), ("1~2% 正常", (jb["v"] >= 1) & (jb["v"] < 2)),
               ("2~3% 强", (jb["v"] >= 2) & (jb["v"] < 3)), (">3% 加速带", jb["v"] >= 3)):
    if m.sum():
        print(f"  {lab:10s} n={m.sum():3d}: 标普 12 月 {jb.loc[m, 'f'].median():+6.1%} | 正比例 {jb.loc[m, 'f'].gt(0).mean():.0%}")
mid = jb.index[len(jb) // 2]
for lab, sub in (("前半", jb[jb.index < mid]), ("后半", jb[jb.index >= mid])):
    for name, m in (("停滞", sub["v"] < 1), ("加速", sub["v"] >= 3)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 标普 {sub.loc[m, 'f'].median():+6.1%}/{sub.loc[m, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("C. ULC 腿：成本推动 → 通胀与股市")
print("=" * 72)
cpi12 = (cpi / cpi.shift(12) - 1) * 100
ju = pd.concat([u4M, cpi12.shift(-12)], axis=1, keys=["v", "f"]).dropna()
print(f"ULC → 此后 12 月 CPI（n={len(ju)}）")
for lab, m in (("<0 成本通缩", ju["v"] < 0), ("0~2 温和", (ju["v"] >= 0) & (ju["v"] < 2)),
               ("2~3.5 偏热", (ju["v"] >= 2) & (ju["v"] < 3.5)), (">3.5 热加", ju["v"] >= 3.5)):
    if m.sum():
        print(f"  {lab:10s} n={m.sum():3d}: CPI {ju.loc[m, 'f'].median():+5.1f}%")
js = pd.concat([u4M, spxF12], axis=1, keys=["v", "f"]).dropna()
for lab, m in (("<0", js["v"] < 0), ("0~2", (js["v"] >= 0) & (js["v"] < 2)), ("2~3.5", (js["v"] >= 2) & (js["v"] < 3.5)), (">3.5", js["v"] >= 3.5)):
    if m.sum():
        print(f"  ULC {lab:5s} n={m.sum():3d}: 标普 12 月 {js.loc[m, 'f'].median():+6.1%}/{js.loc[m, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("D. 分配恒等式：生产率-工资缺口 = 利润份额引擎")
print("=" * 72)
print(f"劳动份额（REAL_COMP/PROD）n={len(labShare)}：当前 {labShare.iloc[-1]:.1f} | "
      f"范围 [{labShare.min():.1f}（{labShare.idxmin().date()}）, {labShare.max():.1f}（{labShare.idxmax().date()}）]")
gap = (p4 - c4).dropna()                        # 生产率增速 − 实际工资增速
jg = pd.concat([gap.resample("ME").last().ffill(), profShare.resample("ME").last().ffill().pct_change(12) * 100], axis=1, keys=["g", "ps"]).dropna()
print(f"  缺口（生产率−工资，4 季 pp）vs 利润份额 12 月变动 ρ={jg['g'].corr(jg['ps']):+.2f}（n={len(jg)}）")
for lab, m in (("<−1pp 工资跑赢", jg["g"] < -1), ("±1pp 平衡", jg["g"].abs() <= 1), (">1pp 生产率跑赢", jg["g"] > 1)):
    if m.sum():
        print(f"  {lab:14s} n={m.sum():3d}: 利润份额 12 月 Δ {jg.loc[m, 'ps'].median():+5.1f}%")

print()
print("=" * 72)
print("E. 机制：利率 / 加速 episode / 利润")
print("=" * 72)
j1 = pd.concat([p4, gs10.resample("QE").mean()], axis=1).dropna()
print(f"  生产率增速 vs GS10 ρ={j1.iloc[:,0].corr(j1.iloc[:,1]):+.2f}（n={len(j1)}，生产率抬自然利率?）")
j2 = pd.concat([p4M, cp.pct_change(4).mul(100).resample("ME").last().ffill()], axis=1).dropna()
print(f"  生产率增速 vs 利润 YoY ρ={j2.iloc[:,0].corr(j2.iloc[:,1]):+.2f}（n={len(j2)}）")
# 加速 episode：4Q YoY 从 <2 跳到 >3
ep = []
for i in range(5, len(p4)):
    if p4.iloc[i] >= 3 and p4.iloc[i] < 6.5 and p4.iloc[i - 4] < 2:
        if not ep or (p4.index[i] - ep[-1]).days / 365 > 3:
            ep.append(p4.index[i])
print(f"  加速 episode（4Q 从 <2% 跳上 >3%，间隔 >3 年去重）：{len(ep)} 次 → {[e.strftime('%Y-%m') for e in ep]}")

print()
print("=" * 72)
print("F. 当前画像：AI 生产率加速现形否")
print("=" * 72)
recent = p4.iloc[-10:]
print(f"生产率 4 季 YoY 近 10 季：{' '.join(f'{v:+.1f}' for v in recent)}")
print(f"当前 {p4.iloc[-1]:+.1f}% × ULC {u4.iloc[-1]:+.1f}% × 实际报酬 {c4.iloc[-1]:+.1f}% | 劳动份额 {labShare.iloc[-1]:.1f}（{labShare.index[-1].date()}）| "
      f"vs 利润份额 {profShare.iloc[-1]:.1f}%GDP")
