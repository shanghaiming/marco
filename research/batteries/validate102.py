"""检验 102：国际验证族——美国定律的跨国审判（新数据：5 国股指 39-78 年）。

腿：JP_N225 日经（FRED 镜像 1949+ 78 年，库中最深股指）、^FTSE 富时
（1984+ 43 年）、^GDAXI 德国（1987+ 39 年）、^FCHI 巴黎（1990+ 37 年）、
^STOXX50E 欧元区（2007+ 辅助）；
宏观腿：JP_RATE（BOJ 1953-2017）、JP_CPI（1955-2022）、JP_10Y（1989+）、
DE_10Y（1956+）、EA_HICP（1996+）。
理论位：101 族美国结论能否出国门——(1) 反向恐慌族（深跌/波动恐慌=买点，
v36/95/96/97/98/99 六员）的跨国移植；(2) 水平不择时（v92/94/97/99/101
五例）的普适性：200DMA 距离（价格水平）是否也零分辨力；(3) 日本实验室：
零利率 25 年的股市、日经 34 年世纪顶修复、通缩实际回报。
A. 体制：五国世纪线 + 各国最深回撤榜 + 年代漂移。
B. 主检 1：12 月深跌带 → 12 月前瞻（逐国 + 合并 + 半样本）——反向恐慌移植。
C. 主检 2：63 日已实现波动分位带 → 前瞻——波动恐慌移植（VIX 代理）。
D. 主检 3：200DMA 距离带 → 前瞻——水平不择时跨国检验。
E. 日本实验室：零利率时代 vs 高利率时代；名义 vs 实际（CPI 平减）；
   1989 顶 → 34 年修复线；2013 安倍前后两体制。
F. 大诚实否定：深跌带 3 月前瞻（飞刀还在落吗）；深跌超额 vs 无条件基准；
   各国样本数诚实表。
G. 当前画像。
运行：backend/.venv/bin/python3 research/batteries/validate102.py
"""
import sqlite3
import warnings

import pandas as pd

warnings.filterwarnings("ignore")
DB = "/home/muller/git/marco/backend/dev.db"

IDX = {"JP_N225": "日经", "^FTSE": "富时", "^GDAXI": "德国", "^FCHI": "巴黎", "^STOXX50E": "欧元区"}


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
    if how == "D":
        return s[~s.index.duplicated(keep="last")]
    if how == "QE":
        s = s.resample("QE").last()
        s.index = s.index.to_period("Q").to_timestamp("Q")
    else:
        s = s.resample("ME").last()
        s.index = s.index.to_period("M").to_timestamp("M")
    return s[~s.index.duplicated(keep="last")]


dDaily = {k: load(k, "D") for k in IDX}
m = {k: v.resample("ME").last() for k, v in dDaily.items()}
for k in m:
    m[k].index = m[k].index.to_period("M").to_timestamp("M")
jpRate = load("JP_RATE")
jpCpi = load("JP_CPI")
jp10 = load("JP_10Y")
de10 = load("DE_10Y")
eaHicp = load("EA_HICP")

ch12 = {k: (v / v.shift(12) - 1) * 100 for k, v in m.items()}
fwd12 = {k: v.shift(-12) / v - 1 for k, v in m.items()}
fwd3 = {k: v.shift(-3) / v - 1 for k, v in m.items()}
# 63 日已实现波动（年化），月末采样
vol = {}
for k, d in dDaily.items():
    r = d.pct_change()
    vol[k] = (r.rolling(63).std() * (252 ** 0.5) * 100).resample("ME").last()
    vol[k].index = vol[k].index.to_period("M").to_timestamp("M")
ma200 = {}
for k, d in dDaily.items():
    ma = (d / d.rolling(200).mean() - 1) * 100
    ma200[k] = ma.resample("ME").last()
    ma200[k].index = ma200[k].index.to_period("M").to_timestamp("M")

print()
print("=" * 72)
print("A. 体制：五国世纪线 + 最深回撤榜 + 年代漂移")
print("=" * 72)
for k, cn in IDX.items():
    s = m[k].dropna()
    print(f"{cn}（{s.index.min().date()}→{s.index.max().date()}，{len(s)} 月）")
    run_max = s.cummax()
    dd = (s / run_max - 1) * 100
    dd5 = dd.nsmallest(5)
    seen, top = set(), []
    for dt in dd5.index:
        y = dt.year
        if y not in seen:
            top.append(f"{y}: {dd[dt]:.0f}%")
            seen.add(y)
    print("  最深回撤（年份）:", " | ".join(top))
    drift = " ".join(
        f"{y}s:{((s[(s.index.year >= y) & (s.index.year < y + 10)].iloc[-1] / s[(s.index.year >= y) & (s.index.year < y + 10)].iloc[0]) ** (12 / max(len(s[(s.index.year >= y) & (s.index.year < y + 10)]) - 1, 1)) - 1) * 100:+.1f}%/y"
        for y in range(1970, 2030, 10)
        if len(s[(s.index.year >= y) & (s.index.year < y + 10)]) > 60)
    print("  年代年化漂移:", drift)
nik = m["JP_N225"].dropna()
if not nik.loc[:"1990"].empty:
    peak = nik.loc[:"1990"].max()
    peakDt = nik.loc[:"1990"].idxmax()
    rec = nik[nik > peak]
    print(f"日经世纪顶：{peakDt.date()}（{peak:.0f} 点）→ 首次收复 {rec.index[0].date() if len(rec) else '至今未收复'}"
          f"（{(rec.index[0] - peakDt).days / 365.25:.0f} 年）→ 谷底 {nik.loc['2008':'2009'].min():.0f}（-{(1 - nik.loc['2008':'2009'].min() / peak) * 100:.0f}%）")

print()
print("=" * 72)
print("B. 主检 1：12 月深跌带 → 12 月前瞻（反向恐慌族移植）")
print("=" * 72)
allRows = []
for k, cn in IDX.items():
    q = pd.concat([ch12[k], fwd12[k]], axis=1, keys=["v", "f"]).dropna()
    if len(q) < 24:
        continue
    n0, med0 = len(q), q["f"].median()
    for lab, mm in (("深跌 <-20%", q["v"] < -20), ("更深 <-30%", q["v"] < -30), ("常态 -10~+10", (q["v"] >= -10) & (q["v"] <= 10))):
        if mm.sum() >= 5:
            print(f"  {cn} {lab:12s} n={mm.sum():3d}: 12 月前瞻 {q.loc[mm, 'f'].median():+6.1%}/{q.loc[mm, 'f'].gt(0).mean():.0%}"
                  f" | 超额 vs 本国基准 {q.loc[mm, 'f'].median() - med0:+6.1%}")
    allRows.append(q)
    mid = q.index[len(q) // 2]
    h1 = q[(q["v"] < -20) & (q.index < mid)]
    h2 = q[(q["v"] < -20) & (q.index >= mid)]
    if len(h1) >= 3 and len(h2) >= 3:
        print(f"    半样本：前半 {h1['f'].median():+.1%}/{len(h1)} | 后半 {h2['f'].median():+.1%}/{len(h2)}")
qAll = pd.concat(allRows)
for lab, mm in (("深跌 <-20%", qAll["v"] < -20), ("更深 <-30%", qAll["v"] < -30), ("常态带", (qAll["v"] >= -10) & (qAll["v"] <= 10))):
    if mm.sum():
        print(f"  五国合并 {lab:12s} n={mm.sum():3d}: 前瞻 {qAll.loc[mm, 'f'].median():+6.1%}/{qAll.loc[mm, 'f'].gt(0).mean():.0%}"
              f" | 基准 {qAll['f'].median():+.1%}")

print()
print("=" * 72)
print("C. 主检 2：63 日已实现波动分位带 → 前瞻（波动恐慌移植，VIX 代理）")
print("=" * 72)
for k, cn in IDX.items():
    q = pd.concat([vol[k], fwd12[k]], axis=1, keys=["v", "f"]).dropna()
    if len(q) < 120:
        print(f"  {cn}：样本不足（{len(q)} 月），跳过")
        continue
    hi, lo = q["v"].quantile(0.8), q["v"].quantile(0.2)
    for lab, mm in ((f"恐慌带 >80 分位（>{hi:.0f}%）", q["v"] > hi), ("正常带", (q["v"] >= lo) & (q["v"] <= hi)), (f"死水带 <20 分位（<{lo:.0f}%）", q["v"] < lo)):
        if mm.sum():
            print(f"  {cn} {lab:26s} n={mm.sum():3d}: 前瞻 {q.loc[mm, 'f'].median():+6.1%}/{q.loc[mm, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("D. 主检 3：200DMA 距离带 → 前瞻（水平不择时跨国检验）")
print("=" * 72)
for k, cn in IDX.items():
    q = pd.concat([ma200[k], fwd12[k]], axis=1, keys=["v", "f"]).dropna()
    if len(q) < 120:
        continue
    for lab, mm in (("热 >+10%", q["v"] > 10), ("常态 ±10%", (q["v"] >= -10) & (q["v"] <= 10)), ("冷 <-10%", q["v"] < -10), ("深冷 <-25%", q["v"] < -25)):
        if mm.sum():
            print(f"  {cn} 200DMA {lab:9s} n={mm.sum():3d}: 前瞻 {q.loc[mm, 'f'].median():+6.1%}/{q.loc[mm, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("E. 日本实验室：零利率 / 实际回报 / 世纪顶 / 安倍体制")
print("=" * 72)
jnr = jpRate.reindex(m["JP_N225"].index).ffill()
j10 = jp10.reindex(m["JP_N225"].index).ffill()
zeroEra = (jnr < 0.5) | ((jnr.isna()) & (j10 < 0.5)) | ((m["JP_N225"].index > "2017-06-01") & (j10 < 0.5))
highEra = jnr > 3
q = pd.concat([m["JP_N225"], fwd12["JP_N225"]], axis=1, keys=["p", "f"]).dropna()
z, h = q[zeroEra.reindex(q.index).fillna(False)], q[highEra.reindex(q.index).fillna(False)]
if len(z):
    print(f"零利率时代 n={len(z)} 月（{z.index.min().date()}→{z.index.max().date()}）：12 月前瞻 {z['f'].median():+6.1%}/{z['f'].gt(0).mean():.0%}"
          f" | 时代年化 {(1 + z['p'].iloc[-1] / z['p'].iloc[0]) ** (12 / len(z)) - 1:+.1%}/y")
if len(h):
    print(f"高利率时代 n={len(h)} 月（{h.index.min().date()}→{h.index.max().date()}）：12 月前瞻 {h['f'].median():+6.1%}/{h['f'].gt(0).mean():.0%}"
          f" | 时代年化 {(1 + h['p'].iloc[-1] / h['p'].iloc[0]) ** (12 / len(h)) - 1:+.1%}/y")
cpi12 = (jpCpi / jpCpi.shift(12) - 1) * 100
realF = ((1 + fwd12["JP_N225"]) / (1 + cpi12.reindex(fwd12["JP_N225"].index) / 100) - 1).dropna()
defl = jpCpi / jpCpi.iloc[0]
nikR = (m["JP_N225"].dropna() / defl.reindex(m["JP_N225"].dropna().index).ffill()).dropna()
print(f"日经实际回报（CPI 平减，1970-2022 共存 {len(realF)} 月）：实际 12 月前瞻中位 {realF.median():+.1%} vs 名义 {q['f'].median():+.1%}")
print(f"  实际指数 1970→2022：{nikR.iloc[-1] / nikR.iloc[0] - 1:+.0%}（名义同期 {m['JP_N225'].dropna().loc[nikR.index[0]:nikR.index[-1]].iloc[-1] / m['JP_N225'].dropna().loc[nikR.index[0]:nikR.index[-1]].iloc[0] - 1:+.0%}）")
abe = m["JP_N225"].dropna()
pre, post = abe.loc["1990":"2012"], abe.loc["2013":]
print(f"安倍体制：1990-2012 年化 {(pre.iloc[-1] / pre.iloc[0]) ** (12 / len(pre)) - 1:+.2%}/y → 2013-2026 年化 {(post.iloc[-1] / post.iloc[0]) ** (12 / len(post)) - 1:+.2%}/y")
dd = pd.concat([ch12["JP_N225"], fwd12["JP_N225"]], axis=1, keys=["v", "f"]).dropna()
zz = dd[zeroEra.reindex(dd.index).fillna(False)]
print(f"零利率时代内的深跌 <-20%：n={(zz['v'] < -20).sum()} → 前瞻 {zz.loc[zz['v'] < -20, 'f'].median() if (zz['v'] < -20).sum() >= 3 else float('nan'):+.1%}"
      f"（美国定律在失去的三十年里还成立吗）")

print()
print("=" * 72)
print("F. 大诚实否定：3 月飞刀 / 超额 / 样本数诚实表")
print("=" * 72)
for k, cn in IDX.items():
    q3 = pd.concat([ch12[k], fwd3[k]], axis=1, keys=["v", "f"]).dropna()
    if len(q3) < 24:
        continue
    mm = q3["v"] < -20
    if mm.sum() >= 5:
        print(f"  {cn} 深跌带 3 月前瞻 {q3.loc[mm, 'f'].median():+6.1%}/{q3.loc[mm, 'f'].gt(0).mean():.0%}（12 月为 +，3 月为正比例看飞刀）n={mm.sum()}")
    qd = pd.concat([ch12[k], fwd12[k]], axis=1, keys=["v", "f"]).dropna()
    mm2 = qd["v"] < -20
    if mm2.sum():
        print(f"    深跌超额（vs 本国无条件 {qd['f'].median():+.1%}）：{qd.loc[mm2, 'f'].median() - qd['f'].median():+.1%}；样本占 {mm2.mean():.0%}")

print()
print("=" * 72)
print("G. 当前画像")
print("=" * 72)
for k, cn in IDX.items():
    if m[k].empty:
        continue
    c12 = ch12[k].iloc[-1] / 100
    v_now, v_hist = vol[k].iloc[-1], vol[k].dropna()
    pct = (v_hist < v_now).mean()
    ma_now = ma200[k].iloc[-1]
    print(f"  {cn}：12 月 {c12:+.0%} | 波动 {v_now:.0f}%（{pct:.0%} 分位）| 200DMA {ma_now:+.0f}% | 收 {m[k].iloc[-1]:.0f}（{m[k].index[-1].date()}）")
ea12 = (eaHicp / eaHicp.shift(12) - 1).iloc[-1] * 100
jpCpi12 = cpi12.dropna().iloc[-1]
jp10Now, de10Now = jp10.iloc[-1], de10.iloc[-1]
print(f"  欧元区 HICP {ea12:+.1f}%（{eaHicp.index[-1].date()}）| 日 CPI {jpCpi12:+.1f}%（{cpi12.dropna().index[-1].date()}，序列止 2022）| 日 10Y {jp10Now:.2f}% | 德 10Y {de10Now:.2f}%")
