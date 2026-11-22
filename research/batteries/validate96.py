"""检验 96：美元汇率族——DEXJPUS×GBPUSD 56 年×日元套息开关×标普（零新数据）。

DEXJPUS（1971-01+ 56 年，日元/USD）、GBPUSD（1971+ 56 年）、DEXUSEU（1999+）、
BROAD_DOLLAR（2006+ 宽美元指数校验腿）。注意量纲：DEXJPUS 升=美元升；
GBPUSD/DEXUSEU 升=美元跌（均取倒数归一到美元强方向）。
理论位：汇率是「美元荒-美元潮汐」通道——美元急强=全球流动性收紧（EM 危机、
跨国盈利拖累），日元急升（DEXJPUS 暴跌）=套息平仓风暴（1998 LTCM、2008、
2024-08）。v91 做了中美联动 A 股侧，本族是美元本体美侧首次直检。
与 v94 政策利率、v95 油价构成美股外圈三兄弟。
A. 体制：日元/英镑年代中枢 + 五大时代（固定 360 尾巴→浮动、沃尔克美元牛、
   Plaza 超升、危机避险、安倍贬值时代）。
B. 主检（引擎候选）：美元等权篮子 12 月动量带 → 标普 12 月前瞻 + 半样本
   （可评窗 2004+，受标普序列起点限制）。
C. 日元套息开关：日元 3 月急升（DEXJPUS 跌）→ 标普；12 月动量带 → 标普。
D. 事件：1985 Plaza、1992 英镑、1998 LTCM、2008、2012 安倍、2022 强美元+
   英镑迷你预算、2024-08 套息平仓。
E. 机制：日元 vs 标普滚动相关体制、美元篮子 vs 10Y、宽美元指数校验、
   大诚实否定（美元动量前瞻 CPI 1971+ 全窗）。
F. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate96.py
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


jpy = load("DEXJPUS", how="last")           # 日元/USD：升=美元强
gbpUsd = load("GBPUSD", how="last")         # $/£ 原始（画像用）
gbp = 1.0 / gbpUsd                           # 倒数：升=美元强
eur = 1.0 / load("DEXUSEU", how="last")     # 倒数：升=美元强
bd = load("BROAD_DOLLAR", how="last")       # 官方宽美元指数（校验腿）
gs10 = load("DGS10", how="last")
cpi = load("CPIAUCSL", how="last")
spx = load("US_SPX", how="last")
spxF12 = spx.shift(-12) / spx - 1
cpi12 = (cpi / cpi.shift(12) - 1) * 100

# 美元等权篮子：各腿归一 100 后等权平均。dxy2=日元+英镑（1971+），dxy3=+欧元（1999+）
n_gbp = gbp / gbp.iloc[0] * 100
dxy2 = ((jpy / jpy.iloc[0] * 100) + n_gbp) / 2
dxy3 = pd.concat([jpy / jpy.iloc[0] * 100, n_gbp, eur / eur.iloc[0] * 100], axis=1).dropna().mean(axis=1)
d3_12 = (dxy3 / dxy3.shift(12) - 1) * 100
d2_12 = (dxy2 / dxy2.shift(12) - 1) * 100
jpy3 = (jpy / jpy.shift(3) - 1) * 100       # 日元 3 月变化（负=日元急升=套息平仓）
jpy12 = (jpy / jpy.shift(12) - 1) * 100
d3Pct = d3_12.rolling(60).apply(lambda x: (x[:-1] < x[-1]).mean() * 100, raw=True)

print()
print("=" * 72)
print("A. 体制：日元/英镑年代中枢 + 五大时代（56 年）")
print("=" * 72)
print(f"日元 n={len(jpy)}（{jpy.index.min().date()}→{jpy.index.max().date()}）；当前 ¥{jpy.iloc[-1]:.1f}/$ | "
      f"极值 [{jpy.min():.0f}（{jpy.idxmin().date()}）, {jpy.max():.0f}（{jpy.idxmax().date()}）]")
print("日元年代中枢(¥/$):", " ".join(
    f"{y}s:{jpy[(jpy.index.year >= y) & (jpy.index.year < y + 10)].median():5.0f}"
    for y in range(1970, 2026, 10) if len(jpy[(jpy.index.year >= y) & (jpy.index.year < y + 10)])))
print("英镑年代中枢($/£):", " ".join(
    f"{y}s:{gbpUsd[(gbpUsd.index.year >= y) & (gbpUsd.index.year < y + 10)].median():5.2f}"
    for y in range(1970, 2026, 10) if len(gbpUsd[(gbpUsd.index.year >= y) & (gbpUsd.index.year < y + 10)])))
eras = (("1971-78 美元危机（固定 360 解体）", "1971-01", "1978-12"), ("1979-84 沃尔克美元牛", "1979-01", "1984-12"),
        ("1985-95 Plaza 日元超升", "1985-01", "1995-12"), ("1996-2007 平成漂流", "1996-01", "2007-12"),
        ("2008-2011 危机避险日元顶", "2008-01", "2011-12"), ("2012- 安倍贬值时代", "2012-01", "2026-12"))
for name, a, b in eras:
    seg = jpy[(jpy.index >= a) & (jpy.index <= b)]
    print(f"  {name:24s} ¥{seg.iloc[0]:.0f}→¥{seg.iloc[-1]:.0f}（区间中位 ¥{seg.median():.0f}，振幅 {(seg.max() / seg.min() - 1) * 100:.0f}%）")

print()
print("=" * 72)
print("B. 主检（引擎候选）：美元篮子 12 月动量带 → 标普 12 月 + 半样本（可评窗 2004+）")
print("=" * 72)
jb = pd.concat([d3_12.reindex(spx.index, method="ffill"), spxF12], axis=1, keys=["v", "f"]).dropna()
print(f"可评 n={len(jb)}（{jb.index.min().date()}→{jb.index.max().date()}，三腿篮子）")
for lab, m in ((">10% 美元急强", jb["v"] > 10), ("4~10 温和强", (jb["v"] >= 4) & (jb["v"] <= 10)),
               ("−4~4 中间带", jb["v"].abs() < 4), ("≤−4% 美元急弱", jb["v"] <= -4)):
    if m.sum():
        print(f"  {lab:12s} n={m.sum():3d}: 标普 12 月 {jb.loc[m, 'f'].median():+6.1%} | 正比例 {jb.loc[m, 'f'].gt(0).mean():.0%}")
for cut in (10, 4, -4):
    m = (jb["v"] > cut) if cut > 0 else (jb["v"] <= cut)
    if m.sum():
        print(f"  带宽敏感性 >{cut}%：n={m.sum():3d} → {jb.loc[m, 'f'].median():+6.1%}/{jb.loc[m, 'f'].gt(0).mean():.0%}")
mid = jb.index[len(jb) // 2]
for lab, sub in (("前半", jb[jb.index < mid]), ("后半", jb[jb.index >= mid])):
    for name, m in (("急强", sub["v"] > 10), ("急弱", sub["v"] <= -4)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 标普 {sub.loc[m, 'f'].median():+6.1%}/{sub.loc[m, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("C. 日元套息开关：日元 3 月急升（DEXJPUS 跌）→ 标普；12 月动量带 → 标普")
print("=" * 72)
jc = pd.concat([jpy3.reindex(spx.index, method="ffill"), spxF12], axis=1, keys=["v", "f"]).dropna()
print(f"3 月窗可评 n={len(jc)}（{jc.index.min().date()}→{jc.index.max().date()}）")
for lab, m in (("≤−7% 套息平仓风暴", jc["v"] <= -7), ("−7~0 日元升", (jc["v"] > -7) & (jc["v"] < 0)),
               ("0~7 日元贬", (jc["v"] >= 0) & (jc["v"] < 7)), (">7% 日元急贬", jc["v"] >= 7)):
    if m.sum():
        print(f"  {lab:14s} n={m.sum():3d}: 标普 12 月 {jc.loc[m, 'f'].median():+6.1%} | 正比例 {jc.loc[m, 'f'].gt(0).mean():.0%}")
midc = jc.index[len(jc) // 2]
for lab, sub in (("前半", jc[jc.index < midc]), ("后半", jc[jc.index >= midc])):
    m = sub["v"] <= -7
    if m.sum():
        print(f"  {lab} 套息平仓: n={m.sum():3d}: 标普 {sub.loc[m, 'f'].median():+6.1%}/{sub.loc[m, 'f'].gt(0).mean():.0%}")
jy = pd.concat([jpy12.reindex(spx.index, method="ffill"), spxF12], axis=1, keys=["v", "f"]).dropna()
print(f"12 月窗可评 n={len(jy)}")
for lab, m in (("≤−15% 日元大升", jy["v"] <= -15), ("−15~0", (jy["v"] > -15) & (jy["v"] < 0)),
               ("0~15%", (jy["v"] >= 0) & (jy["v"] < 15)), (">15% 日元大跌", jy["v"] >= 15)):
    if m.sum():
        print(f"  {lab:12s} n={m.sum():3d}: 标普 12 月 {jy.loc[m, 'f'].median():+6.1%} | 正比例 {jy.loc[m, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("D. 事件研究：56 年七大汇率事件")
print("=" * 72)
events = (("1985-09 Plaza 协议", "1985-09-30"), ("1992-09 英镑黑色星期三", "1992-09-30"),
          ("1998-08 LTCM×日元 147→112", "1998-08-31"), ("2008-09 雷曼×避险顶", "2008-09-30"),
          ("2012-11 安倍经济学启动", "2012-11-30"), ("2022-09 英镑迷你预算×美元史高", "2022-09-30"),
          ("2024-07 日元套息平仓风暴", "2024-07-31"))
for name, d in events:
    t = pd.Timestamp(d)
    j0, g0 = jpy.asof(t), gbpUsd.asof(t)
    j12, g12 = jpy.asof(t + pd.DateOffset(months=12)), gbpUsd.asof(t + pd.DateOffset(months=12))
    jr = (j12 / j0 - 1) * 100
    line = (f"  {name:26s}：此后 12 月 ¥/$ {jr:+5.0f}%（日元{'升' if jr < 0 else '贬'}）、"
            f"英镑 {(g12 / g0 - 1) * 100:+5.0f}%")
    if t >= spx.index.min():
        k = spx.index.get_indexer([t], method="ffill")[0]
        if k + 12 < len(spx):
            line += f"、标普 {(spx.iloc[k + 12] / spx.iloc[k] - 1) * 100:+6.1f}%"
    print(line)

print()
print("=" * 72)
print("E. 机制：滚动相关体制×宽美元校验×大诚实否定（CPI 1971+ 全窗）")
print("=" * 72)
jm = pd.concat([jpy, spx], axis=1).dropna()
for lab, sub in (("2004-2014 避险体制", jm[jm.index <= "2014-12"]), ("2015-2026 政策分化体制", jm[jm.index > "2014-12"])):
    r = sub.iloc[:, 0].pct_change().corr(sub.iloc[:, 1].pct_change().shift(-1))
    print(f"  日元升 vs 次月标普（{lab}）ρ={r:+.2f}（n={len(sub)}）")
jg = pd.concat([dxy2, gs10], axis=1).dropna()
print(f"  美元篮子 vs 10Y 名义（同期，{jg.index.min().date()}+）ρ={jg.iloc[:, 0].pct_change().corr(jg.iloc[:, 1].pct_change()):+.2f}（n={len(jg)}）")
jbk = pd.concat([dxy3, bd], axis=1).dropna()
print(f"  三腿篮子 vs 官方宽美元指数（同期，{jbk.index.min().date()}+）ρ={jbk.iloc[:, 0].pct_change().corr(jbk.iloc[:, 1].pct_change()):+.2f}（n={len(jbk)}，校验等权代理有效性）")
jcc = pd.concat([d2_12, cpi12.shift(-12)], axis=1, keys=["v", "f"]).dropna()
print(f"  大诚实否定：美元篮子 12 月 → 此后 12 月 CPI（{jcc.index.min().date()}+ 全窗 n={len(jcc)}）")
for lab, m in ((">10% 美元急强", jcc["v"] > 10), ("−4~4 中间", jcc["v"].abs() <= 4), ("<−10% 美元急弱", jcc["v"] < -10)):
    if m.sum():
        print(f"    {lab:12s} n={m.sum():3d}: 此后 12 月 CPI {jcc.loc[m, 'f'].median():+5.1f}%")
print(f"    同期相关：美元篮子 12 月 vs CPI 12 月 ρ={d2_12.corr(cpi12):+.2f}（同期会计关系参照）")

print()
print("=" * 72)
print("F. 当前画像")
print("=" * 72)
print(f"日元 ¥{jpy.iloc[-1]:.1f}/$（{jpy.index[-1].date()}）× 3 月 {jpy3.iloc[-1]:+.1f}% × 12 月 {jpy12.iloc[-1]:+.1f}%")
print(f"美元三腿篮子 12 月 {d3_12.iloc[-1]:+.1f}% × 滚动分位 {d3Pct.iloc[-1]:.0f}% | 官方宽美元指数 {bd.iloc[-1]:.1f}（12 月 {(bd.iloc[-1] / bd.iloc[-13] - 1) * 100:+.1f}%）")
print(f"英镑 ${gbpUsd.iloc[-1]:.2f}/£ × 12 月 {(gbpUsd.iloc[-1] / gbpUsd.iloc[-13] - 1) * 100:+.1f}% | 欧元兑 $1.10 口径倒数 {1 / eur.iloc[-1]:.3f}")
