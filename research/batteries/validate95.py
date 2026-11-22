"""检验 95：油价族——WTI 40 年×美 CPI 传导×标普（零新数据）。

WTI（1986-01+ 40 年）、BRENT（1987+）、GASOLINE（1986+）、NATGAS（1997+）。
理论位：v45 做了中国侧（生意社能源指数→PPI/上证），v16 只把油价作
Hamilton 冲击腿；本族是油价本体美侧首次直检——油是「通胀之父」（CPI
传导链源头）与「需求信号」（油涨=全球需求热）双面体，两个假说对撞。
与 v89 通胀、v92 估值、v94 政策利率构成美股定价外圈。
A. 体制：油价年代中枢 + 12 月变化分布（40 年）。
B. 主检（引擎候选）：油价 12 月动量带 → 标普 12 月前瞻 + 半样本
   （可评窗 2004+，受标普序列起点限制）。
C. CPI 传导腿：油价 12 月变化 → 此后 12 月美 CPI（40 年全窗）+
   滚动分位极端带。
D. 极端事件：油价滚动 60 月分位 >95 / <5 → 标普与 CPI；事件盘点
   （2008 油价 147、2014 页岩崩、2020 负油价、2022 能源危机）。
E. 机制：油 vs 美元（DEXUSEU 1999+，弱美元油牛?）、油 vs 盈亏平衡
   T10YIE（2003+，通胀预期传导）、GASOLINE/NATGAS 交叉腿。
F. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate95.py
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


wti = load("WTI", how="last")
brent = load("BRENT", how="last")
gas = load("GASOLINE", how="last")
ng = load("NATGAS", how="last")
cpi = load("CPIAUCSL", how="last")
spx = load("US_SPX", how="last")
eu = load("DEXUSEU", how="last")
bei = load("T10YIE", how="last")
spxF12 = spx.shift(-12) / spx - 1
cpi12 = (cpi / cpi.shift(12) - 1) * 100
w12 = (wti / wti.shift(12) - 1) * 100          # 油价 12 月变化
wPct = w12.rolling(60).apply(lambda x: (x[:-1] < x[-1]).mean() * 100, raw=True)

print()
print("=" * 72)
print("A. 体制：油价年代中枢 + 12 月变化分布（40 年）")
print("=" * 72)
print(f"WTI n={len(wti)}（{wti.index.min().date()}→{wti.index.max().date()}）；当前 ${wti.iloc[-1]:.1f} | "
      f"极值 [{wti.min():.1f}（{wti.idxmin().date()}）, {wti.max():.1f}（{wti.idxmax().date()}）]")
print("油价年代中枢($):", " ".join(
    f"{y}s:{wti[(wti.index.year >= y) & (wti.index.year < y + 10)].mean():5.1f}"
    for y in range(1990, 2026, 10) if len(wti[(wti.index.year >= y) & (wti.index.year < y + 10)])))
w12d = w12.dropna()
print(f"12 月变化：当前 {w12d.iloc[-1]:+.1f}% | 均值 {w12d.mean():+.1f}% 中位 {w12d.median():+.1f}% | "
      f"极值 [{w12d.min():+.1f}（{w12d.idxmin().date()}）, {w12d.max():+.1f}（{w12d.idxmax().date()}）]")

print()
print("=" * 72)
print("B. 主检（引擎候选）：油价 12 月动量带 → 标普 12 月 + 半样本（可评窗 2004+）")
print("=" * 72)
jb = pd.concat([w12.reindex(spx.index, method="ffill"), spxF12], axis=1, keys=["v", "f"]).dropna()
print(f"可评 n={len(jb)}（{jb.index.min().date()}→{jb.index.max().date()}）")
for lab, m in (("<−20% 崩盘", jb["v"] < -20), ("−20~0 回落", (jb["v"] >= -20) & (jb["v"] < 0)),
               ("0~20 温和涨", (jb["v"] >= 0) & (jb["v"] < 20)), (">20% 急涨", jb["v"] >= 20)):
    if m.sum():
        print(f"  {lab:10s} n={m.sum():3d}: 标普 12 月 {jb.loc[m, 'f'].median():+6.1%} | 正比例 {jb.loc[m, 'f'].gt(0).mean():.0%}")
mid = jb.index[len(jb) // 2]
for lab, sub in (("前半", jb[jb.index < mid]), ("后半", jb[jb.index >= mid])):
    for name, m in (("急涨", sub["v"] >= 20), ("崩盘", sub["v"] < -20)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 标普 {sub.loc[m, 'f'].median():+6.1%}/{sub.loc[m, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("C. CPI 传导腿：油价 12 月变化 → 此后 12 月美 CPI（40 年全窗）")
print("=" * 72)
jc = pd.concat([w12, cpi12.shift(-12)], axis=1, keys=["v", "f"]).dropna()
print(f"可评 n={len(jc)}（{jc.index.min().date()}→{jc.index.max().date()}）")
for lab, m in (("<−20%", jc["v"] < -20), ("−20~0", (jc["v"] >= -20) & (jc["v"] < 0)),
               ("0~20%", (jc["v"] >= 0) & (jc["v"] < 20)), (">20%", jc["v"] >= 20)):
    if m.sum():
        print(f"  {lab:7s} n={m.sum():3d}: 此后 12 月 CPI {jc.loc[m, 'f'].median():+5.1f}%")
print(f"  同期相关：油价 12 月 vs CPI 12 月 ρ={w12.corr(cpi12):+.2f}（n={len(jc)}）")
jp = pd.concat([wPct, cpi12.shift(-12)], axis=1, keys=["p", "f"]).dropna()
for lab, m in (("分位>90 急涨", jp["p"] > 90), ("10~90 中间", (jp["p"] >= 10) & (jp["p"] <= 90)), ("分位<10 崩盘", jp["p"] < 10)):
    if m.sum():
        print(f"  {lab:10s} n={m.sum():3d}: 此后 12 月 CPI {jp.loc[m, 'f'].median():+5.1f}%")

print()
print("=" * 72)
print("D. 极端事件：滚动 60 月分位 >95 / <5 → 标普与 CPI；事件盘点")
print("=" * 72)
jps = pd.concat([wPct.reindex(spx.index, method="ffill"), spxF12], axis=1, keys=["p", "f"]).dropna()
for lab, m in ((">95 恐慌", jps["p"] > 95), ("<5 崩盘", jps["p"] < 5)):
    if m.sum():
        print(f"  标普腿 {lab:7s} n={m.sum():3d}: 12 月 {jps.loc[m, 'f'].median():+6.1%}/{jps.loc[m, 'f'].gt(0).mean():.0%}")
events = {"2008-07 油 147 峰": "2008-07-31", "2014-11 页岩崩": "2014-11-30", "2020-04 负油价": "2020-04-30", "2022-06 能源危机": "2022-06-30"}
for name, d in events.items():
    t = pd.Timestamp(d)
    if t in wti.index and t >= spx.index.min():
        k = spx.index.get_indexer([t], method="ffill")[0]
        if k + 12 < len(spx):
            print(f"  {name}：油价 ${wti.loc[t]:.0f} → 12 月后油价 {(wti.asof(t + pd.DateOffset(months=12)) / wti.loc[t] - 1) * 100:+.0f}%、标普 {(spx.iloc[k + 12] / spx.iloc[k] - 1) * 100:+.1f}%")

print()
print("=" * 72)
print("E. 机制：油 vs 美元 / 盈亏平衡 / 汽油天然气交叉")
print("=" * 72)
je = pd.concat([wti, eu], axis=1).dropna()
print(f"  油价 vs 美元/欧元（同期，{je.index.min().date()}+）ρ={je.iloc[:, 0].pct_change().corr(je.iloc[:, 1].pct_change()):+.2f}（n={len(je)}）")
jb2 = pd.concat([wti, bei], axis=1).dropna()
print(f"  油价 vs 10Y 盈亏平衡（同期，{jb2.index.min().date()}+）ρ={jb2.iloc[:, 0].pct_change().corr(jb2.iloc[:, 1].pct_change()):+.2f}（n={len(jb2)}）")
jg = pd.concat([wti, gas], axis=1).dropna()
print(f"  WTI vs 汽油（同期变动 ρ={jg.iloc[:, 0].pct_change().corr(jg.iloc[:, 1].pct_change()):+.2f}，n={len(jg)}）")
jn = pd.concat([wti, ng], axis=1).dropna()
print(f"  WTI vs 天然气（同期变动 ρ={jn.iloc[:, 0].pct_change().corr(jn.iloc[:, 1].pct_change()):+.2f}，n={len(jn)}——天然气独立性）")

print()
print("=" * 72)
print("F. 当前画像")
print("=" * 72)
print(f"WTI ${wti.iloc[-1]:.1f}（{wti.index[-1].date()}）× 12 月 {w12d.iloc[-1]:+.1f}% × 滚动分位 {wPct.iloc[-1]:.0f}% | "
      f"汽油 12 月 {(gas.iloc[-1] / gas.iloc[-13] - 1) * 100:+.1f}% × 天然气 12 月 {(ng.iloc[-1] / ng.iloc[-13] - 1) * 100:+.1f}%")
print(f"vs 布油溢价：Brent ${brent.iloc[-1]:.1f} − WTI ${wti.iloc[-1]:.1f} = ${brent.iloc[-1] - wti.iloc[-1]:.1f}")
