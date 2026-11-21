"""检验 92：估值世纪钟族——巴菲特指标×盈利收益率×股债性价比（零新数据）。

BUFFETT（巴菲特指标 = 非金融企业股权市值/GDP，1947+ 303 季 78 年，
巴菲特称其「任何时刻可能是最佳单一估值指标」）、EARNINGS_YIELD
（标普盈利收益率 303 季）、CORP_EQUITY_MV（股权市值 323 季）、
GS10、GDP。理论位：美股估值侧从未直检（v34 是中国 ERP、v91 是中美
相对比值）；估值是资产配置第一慢变量——本族检 78 年估值钟的体制
史 + 12 月窗内的分辨力稀释诚实项 + FED model（E/Y−GS10 股债切换）
+ 估值×利率双杀象限。
A. 体制：巴菲特指标年代中枢/极值；估值世纪钟五段。
B. 主检（引擎候选）：巴菲特指标分位带 → 标普 12 月前瞻 + 半样本
   （慢变量在 12 月窗的分辨力诚实检验）。
C. FED model：E/Y − GS10 股债性价比带 → 标普 12 月（股债切换信号）。
D. 估值×利率象限：高估值×高利率双杀 vs 高估值×低利率（利率豁免）。
E. 机制：估值 vs GS10 ρ（利率抬估值还是压估值）；估值扩张 vs 盈利
   驱动分解（价格涨的成分）；均值回归时间（>均值停留时长）。
F. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate92.py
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


bf = load("BUFFETT", how="last", q=True)       # 巴菲特指标（季）
ey = load("EARNINGS_YIELD", how="last", q=True)  # 盈利收益率（季）
gs10 = load("GS10")
gs10Q = gs10.resample("QE").mean()
spx = load("US_SPX", how="last")
gdp = load("GDP", how="last", q=True)
spxF12 = spx.shift(-12) / spx - 1

bfM = bf.resample("ME").last().ffill()
eyM = ey.resample("ME").last().ffill()
gsM = gs10Q.resample("ME").last().ffill()
fed = (eyM - gsM).dropna()                      # FED model 股债差

print()
print("=" * 72)
print("A. 体制：估值世纪钟（78 年）")
print("=" * 72)
print(f"巴菲特指标 n={len(bf)}（{bf.index.min().date()}→{bf.index.max().date()}）；当前 {bf.iloc[-1]:.0f}% | "
      f"范围 [{bf.min():.0f}%（{bf.idxmin().date()}）, {bf.max():.0f}%（{bf.idxmax().date()}）]")
print("巴菲特指标年代中枢:", " ".join(
    f"{y}s:{bf[(bf.index.year >= y) & (bf.index.year < y + 10)].mean():.0f}%"
    for y in range(1950, 2026, 10) if len(bf[(bf.index.year >= y) & (bf.index.year < y + 10)])))
print(f"全史分位 {(bf.rank(pct=True).iloc[-1]) * 100:.0f}% | E/Y 当前 {ey.iloc[-1]:.2f}% | GS10 {gs10.iloc[-1]:.2f}% | "
      f"FED 股债差 {fed.iloc[-1]:+.2f}pp")

print()
print("=" * 72)
print("B. 主检（引擎候选）：巴菲特指标分位带 → 标普 12 月 + 半样本")
print("=" * 72)
# expanding 分位（无前视）
pct = bf.expanding(min_periods=40).rank(pct=True) * 100
pctM = pct.resample("ME").last().ffill()
jb = pd.concat([pctM, spxF12], axis=1, keys=["v", "f"]).dropna()
print(f"可评 n={len(jb)}（{jb.index.min().date()}→{jb.index.max().date()}）| 当前 expanding 分位 {pct.iloc[-1]:.0f}%")
for lab, m in (("<20% 极便宜", jb["v"] < 20), ("20~60% 中性", (jb["v"] >= 20) & (jb["v"] < 60)),
               ("60~90% 偏贵", (jb["v"] >= 60) & (jb["v"] < 90)), (">90% 极贵", jb["v"] >= 90)):
    if m.sum():
        print(f"  {lab:12s} n={m.sum():3d}: 标普 12 月 {jb.loc[m, 'f'].median():+6.1%} | 正比例 {jb.loc[m, 'f'].gt(0).mean():.0%}")
mid = jb.index[len(jb) // 2]
for lab, sub in (("前半", jb[jb.index < mid]), ("后半", jb[jb.index >= mid])):
    for name, m in (("极贵", sub["v"] >= 90), ("极便宜", sub["v"] < 20)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 标普 {sub.loc[m, 'f'].median():+6.1%}/{sub.loc[m, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("C. FED model：E/Y − GS10 股债性价比 → 标普 12 月")
print("=" * 72)
jc = pd.concat([fed, spxF12], axis=1, keys=["v", "f"]).dropna()
print(f"可评 n={len(jc)}（{jc.index.min().date()}→{jc.index.max().date()}）")
for lab, m in (("<−2pp 股贵于债", jc["v"] < -2), ("−2~0", (jc["v"] >= -2) & (jc["v"] < 0)),
               ("0~+2pp 中性", (jc["v"] >= 0) & (jc["v"] < 2)), (">+2pp 股远便宜", jc["v"] >= 2)):
    if m.sum():
        print(f"  {lab:14s} n={m.sum():3d}: 标普 12 月 {jc.loc[m, 'f'].median():+6.1%} | 正比例 {jc.loc[m, 'f'].gt(0).mean():.0%}")
midc = jc.index[len(jc) // 2]
for lab, sub in (("前半", jc[jc.index < midc]), ("后半", jc[jc.index >= midc])):
    m = sub["v"] >= 2
    if m.sum():
        print(f"  {lab} 股远便宜: n={m.sum()}: 标普 {sub.loc[m, 'f'].median():+6.1%}/{sub.loc[m, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("D. 估值×利率象限：双杀 vs 利率豁免")
print("=" * 72)
jd = pd.concat([pctM, gsM, spxF12], axis=1, keys=["p", "r", "f"]).dropna()
hiV, hiR = jd["p"] >= 60, jd["r"] >= jd["r"].median()
for lab, m in (("高估值×高利率（双杀）", hiV & hiR), ("高估值×低利率（豁免）", hiV & ~hiR),
               ("低估值×高利率", ~hiV & hiR), ("低估值×低利率", ~hiV & ~hiR)):
    if m.sum():
        print(f"  {lab:18s} n={m.sum():3d}: 标普 12 月 {jd.loc[m, 'f'].median():+6.1%}/{jd.loc[m, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("E. 机制：利率-估值关系 / 扩张分解 / 均值回归时长")
print("=" * 72)
j1 = pd.concat([bf, gs10Q], axis=1).dropna()
print(f"  巴菲特指标 vs GS10 ρ={j1.iloc[:,0].corr(j1.iloc[:,1]):+.2f}（n={len(j1)}，负=低利率抬估值）")
# 价格涨分解：估值贡献 vs 盈利贡献（4 季）
spQ = spx.resample("QE").last()
spQ4 = spQ.pct_change(4) * 100
bf4 = bf.pct_change(4) * 100
cp = load("CORP_PROFITS", how="last", q=True)
cp4 = cp.pct_change(4) * 100
j2 = pd.concat([spQ4, bf4, cp4], axis=1, keys=["px", "val", "ern"]).dropna()
bull = j2["px"] >= 15
if bull.sum():
    print(f"  标普 4 季涨 >15% 时（n={bull.sum()}）：估值贡献 {j2.loc[bull, 'val'].median():+.1f}% vs 盈利贡献 {j2.loc[bull, 'ern'].median():+.1f}%")
# 高于均值停留时长
above = (bf > bf.expanding(min_periods=40).mean())
grp = (above.astype(int).diff() == 1).cumsum()
durs = [len(g) for _, g in above.groupby(grp).groups.items() if len(g) >= 4]
run_now = 0
for x in above.iloc[::-1]:
    if x:
        run_now += 1
    else:
        break
print(f"  高于均值连续段（≥4 季）：{len(durs)} 段，最长 {max(durs)} 季 = {max(durs) / 4:.0f} 年，当前连续 {run_now} 季")

print()
print("=" * 72)
print("F. 当前画像")
print("=" * 72)
print(f"巴菲特指标 {bf.iloc[-1]:.0f}%（全史 {(bf.rank(pct=True).iloc[-1]) * 100:.0f}% 分位，expanding {pct.iloc[-1]:.0f}%）| "
      f"E/Y {ey.iloc[-1]:.2f}% vs GS10 {gs10.iloc[-1]:.2f}% = FED 差 {fed.iloc[-1]:+.2f}pp | 标普 12 月已实现 {(spx.iloc[-1] / spx.iloc[-13] - 1):+.1%}")
