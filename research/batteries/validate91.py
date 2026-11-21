"""检验 91：中美联动族——滚动相关体制×相对比值×领先传导（零新数据）。

CN_SHCOMP（上证 1990+ 8768 日 = 36 年）× US_SPX（2004+）。理论位：
v14 检验了美债-标普股债相关体制，但中美股联动体制从未直检——
「全球因子 vs 本地因子」是 A 股定价的核心分野：高相关体制 =
risk-on/off 一体（美股回调即 A 股逆风）、低/负相关体制 = 独立
行情（政策/汇率主导）；2015-16 中国崩盘全球传染、2018 贸易战
脱钩、2020-21 放水共振、2022-24 美股独强 A 股独弱（史上最深
脱钩之一）、2025-26 再平衡？相对比值（SHCOMP/SPX）36 年超长期
beta：A 股跑输美股的十年幅度史无前例？
A. 体制：滚动 12 月相关年代；相对比值年代。
B. 主检（引擎候选）：相关体制带 → A 股 12 月前瞻 + 半样本。
C. 美股领先腿：SPX 月回报 → A 股次月/次 3 月传导（年代分解）。
D. 相对比值分位 → A 股前瞻（超长期均值回归否）。
E. 机制：相关体制 vs VIX（全球风险因子）；vs 美元（强美元=同跌?）；
   高相关体制下美股回撤对 A 股的放大。
F. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate91.py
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
    s = pd.Series(df["value"].astype(float).values, index=ts.tz_convert(None)).dropna()
    s = s.resample("ME").last() if how == "last" else s.resample("ME").mean()
    s.index = s.index.to_period("M").to_timestamp("M")
    return s[~s.index.duplicated(keep="last")]


sh = load("CN_SHCOMP", how="last")              # 上证（月末）
spx = load("US_SPX", how="last")                # 标普（月末）
vix = load("VIX", how="last")
dxy = load("BROAD_DOLLAR", how="last") if True else None

shR = sh.pct_change()
spxR = spx.pct_change()
j = pd.concat([shR, spxR], axis=1, keys=["a", "u"]).dropna()
roll = j["a"].rolling(12).corr(j["u"])          # 滚动 12 月相关
ratio = (sh / spx).dropna()                     # 相对比值
shF12 = sh.shift(-12) / sh - 1
shF1 = sh.shift(-1) / sh - 1
shF3 = sh.shift(-3) / sh - 3

print()
print("=" * 72)
print("A. 体制：滚动相关 + 相对比值（36 年/可评窗）")
print("=" * 72)
print(f"可评重叠 n={len(j)}（{j.index.min().date()}→{j.index.max().date()}）| 当前相关 {roll.iloc[-1]:+.2f}")
print("滚动 12 月相关年代:", " ".join(
    f"{y}s:{roll[(roll.index.year >= y) & (roll.index.year < y + 10)].mean():+.2f}"
    for y in range(2005, 2026, 5) if len(roll[(roll.index.year >= y) & (roll.index.year < y + 10)].dropna())))
print(f"相对比值 n={len(ratio)}；当前 {ratio.iloc[-1]:.2f} | 分位 {(ratio.rank(pct=True).iloc[-1]) * 100:.0f}% | "
      f"范围 [{ratio.min():.2f}（{ratio.idxmin().date()}）, {ratio.max():.2f}（{ratio.idxmax().date()}）]")
print(f"近 10 年比值变动 {(ratio.iloc[-1] / ratio.iloc[-121] - 1) * 100:+.0f}%（A 股 vs 美股相对表现）")

print()
print("=" * 72)
print("B. 主检（引擎候选）：相关体制带 → A 股 12 月前瞻 + 半样本")
print("=" * 72)
jb = pd.concat([roll, shF12], axis=1, keys=["v", "f"]).dropna()
print(f"可评 n={len(jb)}（{jb.index.min().date()}→{jb.index.max().date()}）")
for lab, m in (("<0 负相关·独立行情", jb["v"] < 0), ("0~0.3 低相关", (jb["v"] >= 0) & (jb["v"] < 0.3)),
               ("0.3~0.6 中相关", (jb["v"] >= 0.3) & (jb["v"] < 0.6)), ("≥0.6 高相关·全球一体", jb["v"] >= 0.6)):
    if m.sum():
        print(f"  {lab:18s} n={m.sum():3d}: A 股 12 月 {jb.loc[m, 'f'].median():+6.1%} | 正比例 {jb.loc[m, 'f'].gt(0).mean():.0%}")
mid = jb.index[len(jb) // 2]
for lab, sub in (("前半", jb[jb.index < mid]), ("后半", jb[jb.index >= mid])):
    for name, m in (("高相关", sub["v"] >= 0.6), ("负相关", sub["v"] < 0)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: A 股 {sub.loc[m, 'f'].median():+6.1%}/{sub.loc[m, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("C. 美股领先腿：SPX 月回报 → A 股次月/次 3 月（年代分解）")
print("=" * 72)
ju = pd.concat([spxR.shift(1), shF1], axis=1, keys=["u", "f"]).dropna()
for lab, m in (("美股上月 <−5%", ju["u"] < -0.05), ("±2% 平", ju["u"].abs() <= 0.02), (">+5% 强", ju["u"] > 0.05)):
    if m.sum():
        print(f"  {lab:12s} n={m.sum():3d}: A 股次月 {ju.loc[m, 'f'].median():+6.1%} | 正比例 {ju.loc[m, 'f'].gt(0).mean():.0%}")
ju3 = pd.concat([spxR.shift(3), shF3], axis=1, keys=["u", "f"]).dropna()
print(f"  SPX 3 月回报 vs A 股次 3 月 ρ={ju3['u'].corr(ju3['f']):+.2f}（n={len(ju3)}，传导强度）")
for lab, sub in (("2005–2014", ju[ju.index <= "2014-12-31"]), ("2015–2019", ju[(ju.index > "2014-12-31") & (ju.index <= "2019-12-31")]),
                 ("2020–2026", ju[ju.index > "2019-12-31"])):
    print(f"    {lab}: ρ={sub['u'].corr(sub['f']):+.2f}（n={len(sub)}，美股→A 股传导年代）")

print()
print("=" * 72)
print("D. 相对比值分位 → A 股前瞻（超长期均值回归否）")
print("=" * 72)
jr = pd.concat([ratio, shF12], axis=1, keys=["v", "f"]).dropna()
r20, r80 = jr["v"].quantile([0.2, 0.8])
print(f"可评 n={len(jr)} | 20/80 分位线 {r20:.2f}/{r80:.2f}")
for lab, m in ((f"极低 <{r20:.2f}", jr["v"] < r20), ("中间", (jr["v"] >= r20) & (jr["v"] <= r80)), (f"极高 >{r80:.2f}", jr["v"] > r80)):
    if m.sum():
        print(f"  {lab:10s} n={m.sum():3d}: A 股 12 月 {jr.loc[m, 'f'].median():+6.1%} | 正比例 {jr.loc[m, 'f'].gt(0).mean():.0%}")
midr = jr.index[len(jr) // 2]
for lab, sub in (("前半", jr[jr.index < midr]), ("后半", jr[jr.index >= midr])):
    m = sub["v"] < r20
    if m.sum():
        print(f"  {lab} 极低: n={m.sum()}: A 股 {sub.loc[m, 'f'].median():+6.1%}/{sub.loc[m, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("E. 机制：全球风险因子与美元")
print("=" * 72)
jv = pd.concat([roll, vix], axis=1).dropna()
print(f"  滚动相关 vs VIX ρ={jv.iloc[:,0].corr(jv.iloc[:,1]):+.2f}（n={len(jv)}，恐慌时中美同跌？）")
if dxy is not None and len(dxy):
    jx = pd.concat([roll, dxy], axis=1).dropna()
    print(f"  滚动相关 vs 美元指数 ρ={jx.iloc[:,0].corr(jx.iloc[:,1]):+.2f}（n={len(jx)}）")
# 高相关体制下美股回撤对 A 股的放大
jw = pd.concat([roll, spxR.shift(1), shR], axis=1, keys=["c", "u", "a"]).dropna()
for lab, m in (("", jw["c"] >= 0.6), ("", jw["c"] < 0.3)):
    pass
hi = jw[jw["c"] >= 0.6]
lo = jw[jw["c"] < 0.3]
uDown = hi["u"] < -0.03
print(f"  高相关体制 & 美股上月跌 >3%: A 股当月中位 {hi.loc[uDown, 'a'].median():+.1%}（n={uDown.sum()}）")
print(f"  低相关体制 & 美股上月跌 >3%: A 股当月中位 {lo.loc[lo['u'] < -0.03, 'a'].median():+.1%}（n={(lo['u'] < -0.03).sum()}）")

print()
print("=" * 72)
print("F. 当前画像")
print("=" * 72)
print(f"滚动 12 月相关 {roll.iloc[-1]:+.2f} | 相对比值 {ratio.iloc[-1]:.2f}（{(ratio.rank(pct=True).iloc[-1]) * 100:.0f}% 分位）| "
      f"上证 12 月已实现 {(sh.iloc[-1] / sh.iloc[-13] - 1) * 100:+.1f}% | 标普 12 月已实现 {(spx.iloc[-1] / spx.iloc[-13] - 1) * 100:+.1f}%")
if dxy is not None and len(dxy):
    print(f"VIX {vix.iloc[-1]:.1f} | 美元 {dxy.iloc[-1]:.1f}")
