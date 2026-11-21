"""检验 81：美国消费引擎——实际消费×收入×储蓄率（零新数据）。

REAL_PCE（实际个人消费支出，1959+ 813 月）、REAL_DISP_INCOME
（实际可支配收入，同覆盖）、PSAVERT（个人储蓄率，同覆盖）、
RETAIL_SALES（418 月）。理论位：美国 GDP 七成是消费——消费
是终极顺周期变量。v74 检验了信心（「说的」），本族检验消费
（「做的」）：2026 分裂画像（信心全史冰点 × 劳动市场极强）
的最后一腿是消费跟谁走。储蓄率 = 消费的缓冲垫（预防性储蓄
与信心负相关）；收入 = 消费的上限（弗里德曼持久收入假说：
消费跟收入不跟信心）。
A. 体制：实际消费/收入同比年代中枢；储蓄率年代（疫情 33.8%
   峰→回落）；收入−消费增速差。
B. 消费动量 → 衰退（USREC）/标普前瞻 + 半样本（消费同比 <0
   是衰退确认器还是领先器）。
C. 储蓄率核：急升（防御模式）→ 衰退/标普；极低（财富效应）
   → 前瞻；vs UMCSENT ρ（说的 vs 做的）。
D. 收入−消费缺口：收入同比 − 消费同比（储蓄行为隐含）；
   vs 失业率（v80 轴）。
E. 机制：消费 vs 股市财富效应（v 净资产卡轴）；消费 vs GDP
   的 lead-lag（同步器还是领先器）；vs EPU。
F. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate81.py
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


def yoy(s: pd.Series) -> pd.Series:
    """同日历月配对 YoY（v70/v74/v76 教训）。"""
    out = {}
    for i in range(len(s)):
        pk = s.index[i] - pd.DateOffset(years=1)
        if pk in s.index:
            out[s.index[i]] = (s.iloc[i] / s.loc[pk] - 1) * 100
    return pd.Series(out, dtype=float).sort_index()


pce = load("REAL_PCE", how="last").dropna()
inc = load("REAL_DISP_INCOME", how="last").dropna()
sav = load("PSAVERT", how="last").dropna()
gdp1 = load("GDPC1", how="last").dropna()
rec = load("USREC", how="last").dropna()
nw = load("HH_NET_WORTH", how="last").dropna()
umc = load("UMCSENT")
epu = load("EPU")
spx = load("US_SPX", how="last")
spxF12 = spx.shift(-12) / spx - 1

pceY = yoy(pce)
incY = yoy(inc)
sav3 = sav.rolling(3).mean()

print()
print("=" * 72)
print("A. 体制：消费/收入/储蓄率（1959+）")
print("=" * 72)
print(f"实际 PCE n={len(pce)} 月；YoY n={len(pceY)}（{pceY.index.min().date()}→{pceY.index.max().date()}）")
print(f"PCE YoY 极值 [{pceY.min():.1f}%（{pceY.idxmin().date()}）, {pceY.max():.1f}%（{pceY.idxmax().date()}）]")
print("PCE YoY 年代均值:", " ".join(f"{y}s:{pceY[(pceY.index.year >= y) & (pceY.index.year < y + 10)].mean():.1f}%"
                                     for y in range(1960, 2026, 10)))
print("储蓄率年代均值:", " ".join(f"{y}s:{sav[(sav.index.year >= y) & (sav.index.year < y + 10)].mean():.1f}%"
                                   for y in range(1960, 2026, 10)))
print(f"储蓄率极值 [{sav.min():.1f}%（{sav.idxmin().date()}）, {sav.max():.1f}%（{sav.idxmax().date()}）]；"
      f"当前 {sav.iloc[-1]:.1f}%（{sav.index[-1].date()}，疫情前 2019 均值 {sav['2019'].mean():.1f}%）")
gapY = (incY - pceY).dropna()
print(f"当前 PCE YoY {pceY.iloc[-1]:+.1f}% × 收入 YoY {incY.iloc[-1]:+.1f}% × 储蓄率 {sav.iloc[-1]:.1f}%"
      f"（vs 疫情前差 {sav.iloc[-1] - sav['2019'].mean():+.1f}pp）")

print()
print("=" * 72)
print("B. 消费动量 → 衰退/标普前瞻 + 半样本")
print("=" * 72)
jb = pd.concat([pceY, rec.shift(-6), spxF12], axis=1, keys=["v", "r", "f"]).dropna()
print(f"可评 n={len(jb)}（{jb.index.min().date()}→{jb.index.max().date()}；衰退判定用信号后 6 月内）")
for lab, m in (("PCE YoY <0 负增长", jb["v"] < 0), ("0–1% 停滞", (jb["v"] >= 0) & (jb["v"] < 1)),
               ("1–2% 弱", (jb["v"] >= 1) & (jb["v"] < 2)), ("2–3% 正常", (jb["v"] >= 2) & (jb["v"] < 3)),
               (">3% 过热", jb["v"] >= 3)):
    if m.sum():
        rr = jb.loc[m, "r"]
        print(f"  {lab:14s} n={m.sum():3d}: 后 6 月内衰退月占比 {rr.max():.0%} 的月份 {(rr > 0).sum() if rr.max() else 0}/{m.sum()}"
              f" | 标普 12 月 {jb.loc[m, 'f'].median():+6.1%}/{jb.loc[m, 'f'].gt(0).mean():.0%}")
mid = jb.index[len(jb) // 2]
for lab, sub in (("前半", jb[jb.index < mid]), ("后半", jb[jb.index >= mid])):
    m = sub["v"] < 0
    if m.sum():
        rr = sub.loc[m, "r"]
        print(f"  {lab} 负增长: n={m.sum():3d}: 衰退月 {int(rr.sum())}/{m.sum()} | 标普 {sub.loc[m, 'f'].median():+6.1%}/{sub.loc[m, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("C. 储蓄率核：防御模式与财富效应")
print("=" * 72)
sav12 = sav3.diff(12)
jc = pd.concat([sav12, rec.shift(-6), spxF12], axis=1, keys=["d", "r", "f"]).dropna()
for lab, m in (("急升 >+1.5pp（防御）", jc["d"] > 1.5), ("缓升 0~1.5", (jc["d"] > 0) & (jc["d"] <= 1.5)),
               ("缓降 −1.5~0", (jc["d"] > -1.5) & (jc["d"] <= 0)), ("急降 <−1.5pp（耗储蓄）", jc["d"] <= -1.5)):
    if m.sum():
        rr = jc.loc[m, "r"]
        recm = (rr > 0).sum()
        print(f"  {lab:18s} n={m.sum():3d}: 后 6 月衰退月 {int(recm)}/{m.sum()} | 标普 12 月 {jc.loc[m, 'f'].median():+6.1%}/{jc.loc[m, 'f'].gt(0).mean():.0%}")
midc = jc.index[len(jc) // 2]
for lab, sub in (("前半", jc[jc.index < midc]), ("后半", jc[jc.index >= midc])):
    for name, m in (("防御急升", sub["d"] > 1.5), ("耗储蓄急降", sub["d"] <= -1.5)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 标普 {sub.loc[m, 'f'].median():+6.1%}/{sub.loc[m, 'f'].gt(0).mean():.0%}")
# 储蓄率 vs 信心（说的 vs 做的）
jv = pd.concat([sav, umc], axis=1).dropna()
print(f"  储蓄率 vs UMCSENT ρ={jv.iloc[:,0].corr(jv.iloc[:,1], method='spearman'):+.2f}（n={len(jv)}，说的与做的缓冲垫）")
spct = sav.expanding(min_periods=60).apply(lambda x: (x <= x.iloc[-1]).mean(), raw=False)
jsp = pd.concat([spct, spxF12], axis=1, keys=["p", "f"]).dropna()
for lab, m in (("储蓄率极高 >80%", jsp["p"] > 0.8), ("极低 <20%", jsp["p"] <= 0.2)):
    if m.sum():
        print(f"  {lab:11s} n={m.sum():3d}: 标普 {jsp.loc[m, 'f'].median():+6.1%}/{jsp.loc[m, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("D. 收入−消费缺口与失业")
print("=" * 72)
jd = pd.concat([gapY, spxF12], axis=1, keys=["g", "f"]).dropna()
for lab, m in (("收入远超消费 >+1pp", jd["g"] > 1), ("±1pp 平衡", jd["g"].abs() <= 1), ("消费远超收入 <−1pp", jd["g"] < -1)):
    if m.sum():
        print(f"  {lab:16s} n={m.sum():3d}: 标普 {jd.loc[m, 'f'].median():+6.1%}/{jd.loc[m, 'f'].gt(0).mean():.0%}")
ju = pd.concat([incY, rec.shift(-6)], axis=1, keys=["v", "r"]).dropna()
m0 = ju["v"] < 0
if m0.sum():
    rr = ju.loc[m0, "r"]
    print(f"  收入 YoY<0: n={m0.sum()}: 后 6 月衰退月 {int((rr > 0).sum())}/{m0.sum()}")

print()
print("=" * 72)
print("E. 机制：财富效应 / GDP lead-lag / EPU")
print("=" * 72)
nwY = yoy(nw)
jn = pd.concat([pceY, nwY.shift(-0), nwY.shift(-4)], axis=1, keys=["c", "w0", "w4"]).dropna()
print(f"  消费 vs 净资产 YoY 同期 ρ={jn['c'].corr(jn['w0'], method='spearman'):+.2f} | 财富领先 4 季 ρ={jn['c'].corr(jn['w4'], method='spearman'):+.2f}（n={len(jn)}）")
gY = yoy(gdp1)
jg0 = pd.concat([pceY, gY], axis=1).dropna()
jg4 = pd.concat([pceY, gY.shift(-4)], axis=1).dropna()
jg4b = pd.concat([pceY.shift(-4), gY], axis=1).dropna()
print(f"  消费 vs GDP 同期 ρ={jg0.iloc[:,0].corr(jg0.iloc[:,1], method='spearman'):+.2f}"
      f" | 消费领先 4 季 ρ={jg4.iloc[:,0].corr(jg4.iloc[:,1], method='spearman'):+.2f}"
      f" | GDP 领先 4 季 ρ={jg4b.iloc[:,0].corr(jg4b.iloc[:,1], method='spearman'):+.2f}（n={len(jg0)}）")
je = pd.concat([pceY, epu], axis=1).dropna()
print(f"  消费 vs EPU ρ={je.iloc[:,0].corr(jje := je.iloc[:,1], method='spearman'):+.2f}（n={len(je)}，不确定性的实体面）")

print()
print("=" * 72)
print("F. 当前画像")
print("=" * 72)
print(f"PCE YoY {pceY.iloc[-1]:+.1f}%（{pceY.index[-1].date()}）| 收入 YoY {incY.iloc[-1]:+.1f}% | "
      f"储蓄率 {sav.iloc[-1]:.1f}%（3 月均 {sav3.iloc[-1]:.1f}%，12 月 Δ {sav12.iloc[-1]:+.1f}pp）")
print(f"收入−消费缺口 {gapY.iloc[-1]:+.1f}pp | 净资产 4 季 YoY {nwY.iloc[-1]:+.1f}% | "
      f"UMCSENT {umc.iloc[-1]:.1f}（v74 冰点带）| 标普 12 月已实现 {(spx.iloc[-1] / spx.iloc[-13] - 1):+.1%}")
print("近 24 月 PCE YoY（季末）: " + " ".join(f"{d.date()}:{v:.1f}" for d, v in pceY.tail(24).items() if d.month in (3, 6, 9, 12)))
