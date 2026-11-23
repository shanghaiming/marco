"""检验 104：欧洲世纪面板族——OECD 股指四国 39-72 年月度审判（v102 续集）。

腿：GB_SP 英国股指（OECD 镜像 1957-12+ 69 年 827 月）、DE_SP 德国
（1960-01+ 67 年 802 月）、FR_SP 法国（1955-01+ 72 年 862 月，面板最深）、
EZ_SP 欧元区（1986-12+ 39 年 470 月，止 2026-01——陈旧 9 月诚实标注）。
yahoo 日线（^GDAXI/^FTSE/^FCHI/^STOXX50E）仍被 429 挡，OECD 月度镜像
是欧洲腿的现实最优解——月度粒度足够做深跌带/均线带/波动带。
理论位：v102 只审了日本一国，欧洲四国是反向恐慌族与水平不择时的
第二现场：不同货币、不同央行、不同福利体制，定律还活着吗。
A. 体制：四国世纪线 + 名义年化 + 最深回撤榜 + 年代漂移。
B. 主检 1：12 月深跌带 → 12 月前瞻（逐国 + 四国合并 + 前后半样本
   + 分世纪前后）——反向恐慌族移植。
C. 主检 2：12 月滚动波动（年化）分位带 → 前瞻——波动恐慌月度版。
D. 主检 3：10 月均线距离带 → 前瞻——水平不择时跨国再检验。
E. 欧洲实验场：1973-74 石油危机股灾 / 2000-03 科技熊 / 2008 全球
   金融危机 / 2010-12 欧债危机 / 2020 疫情 V 型。
F. 大诚实否定：深跌带 3 月飞刀；超额 vs 本国无条件基准；EZ 序列
   止 2026-01 陈旧性；样本数诚实表。
G. 当前画像。
运行：backend/.venv/bin/python3 research/batteries/validate104.py
"""
import sqlite3
import warnings

import pandas as pd

warnings.filterwarnings("ignore")
DB = "/home/muller/git/marco/backend/dev.db"

IDX = {"GB_SP": "英国", "DE_SP": "德国", "FR_SP": "法国", "EZ_SP": "欧元区"}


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
    s = s.resample("ME").last()
    s.index = s.index.to_period("M").to_timestamp("M")
    return s[~s.index.duplicated(keep="last")]


m = {k: load(k) for k in IDX}
ch12 = {k: (v / v.shift(12) - 1) * 100 for k, v in m.items()}
fwd12 = {k: v.shift(-12) / v - 1 for k, v in m.items()}
fwd3 = {k: v.shift(-3) / v - 1 for k, v in m.items()}
# 12 月滚动已实现波动（年化 %）与 10 月均线距离（月度版的 vol63/200DMA）
vol = {k: (v.pct_change().rolling(12).std() * (12 ** 0.5) * 100) for k, v in m.items()}
ma10 = {k: (v / v.rolling(10).mean() - 1) * 100 for k, v in m.items()}

print()
print("=" * 72)
print("A. 体制：四国世纪线 + 名义年化 + 最深回撤榜 + 年代漂移")
print("=" * 72)
for k, cn in IDX.items():
    s = m[k].dropna()
    yrs = (s.index[-1] - s.index[0]).days / 365.25
    print(f"{cn}（{s.index.min().date()}→{s.index.max().date()}，{len(s)} 月，名义年化 {(s.iloc[-1] / s.iloc[0]) ** (12 / len(s)) - 1:+.1%}/y）")
    run_max = s.cummax()
    dd = (s / run_max - 1) * 100
    dd5 = dd.nsmallest(6)
    seen, top = set(), []
    for dt in dd5.index:
        y = dt.year
        if y not in seen:
            top.append(f"{y}-{dt.month:02d}: {dd[dt]:.0f}%")
            seen.add(y)
    print("  最深回撤:", " | ".join(top))
    drift = " ".join(
        f"{y}s:{((s[(s.index.year >= y) & (s.index.year < y + 10)].iloc[-1] / s[(s.index.year >= y) & (s.index.year < y + 10)].iloc[0]) ** (12 / max(len(s[(s.index.year >= y) & (s.index.year < y + 10)]) - 1, 1)) - 1) * 100:+.1f}"
        for y in range(1960, 2030, 10)
        if len(s[(s.index.year >= y) & (s.index.year < y + 10)]) > 60)
    print("  年代年化漂移(%):", drift)

print()
print("=" * 72)
print("B. 主检 1：12 月深跌带 → 12 月前瞻（反向恐慌族移植，第二现场）")
print("=" * 72)
allRows = []
for k, cn in IDX.items():
    q = pd.concat([ch12[k], fwd12[k]], axis=1, keys=["v", "f"]).dropna()
    if len(q) < 24:
        continue
    med0 = q["f"].median()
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
        print(f"  四国合并 {lab:12s} n={mm.sum():3d}: 前瞻 {qAll.loc[mm, 'f'].median():+6.1%}/{qAll.loc[mm, 'f'].gt(0).mean():.0%}"
              f" | 基准 {qAll['f'].median():+.1%}")
old = qAll[qAll.index < "1990-01-01"]
new = qAll[qAll.index >= "1990-01-01"]
for lab, sub in (("1990 前（含 70s 股灾）", old), ("1990 后（现代市场）", new)):
    mm = sub["v"] < -20
    if mm.sum() >= 5:
        print(f"  {lab} 深跌 n={mm.sum():3d}: 前瞻 {sub.loc[mm, 'f'].median():+6.1%}/{sub.loc[mm, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("C. 主检 2：12 月滚动波动分位带 → 前瞻（波动恐慌月度版）")
print("=" * 72)
for k, cn in IDX.items():
    q = pd.concat([vol[k], fwd12[k]], axis=1, keys=["v", "f"]).dropna()
    if len(q) < 120:
        print(f"  {cn}：样本不足（{len(q)} 月），跳过")
        continue
    hi, lo = q["v"].quantile(0.8), q["v"].quantile(0.2)
    for lab, mm in ((f"恐慌带 >80 分位（>{hi:.0f}%）", q["v"] > hi), ("正常带", (q["v"] >= lo) & (q["v"] <= hi)), (f"死水带 <20 分位（<{lo:.0f}%）", q["v"] < lo)):
        if mm.sum():
            print(f"  {cn} {lab:24s} n={mm.sum():3d}: 前瞻 {q.loc[mm, 'f'].median():+6.1%}/{q.loc[mm, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("D. 主检 3：10 月均线距离带 → 前瞻（水平不择时跨国再检验）")
print("=" * 72)
for k, cn in IDX.items():
    q = pd.concat([ma10[k], fwd12[k]], axis=1, keys=["v", "f"]).dropna()
    if len(q) < 120:
        continue
    for lab, mm in (("热 >+10%", q["v"] > 10), ("常态 ±10%", (q["v"] >= -10) & (q["v"] <= 10)), ("冷 <-10%", q["v"] < -10), ("深冷 <-25%", q["v"] < -25)):
        if mm.sum():
            print(f"  {cn} 10月均线 {lab:9s} n={mm.sum():3d}: 前瞻 {q.loc[mm, 'f'].median():+6.1%}/{q.loc[mm, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("E. 欧洲实验场：石油危机 / 科技熊 / 全球金融危机 / 欧债 / 疫情")
print("=" * 72)
events = [("1973-01", "1974-12", "石油危机股灾"), ("2000-03", "2003-03", "科技熊"),
          ("2007-06", "2009-03", "全球金融危机"), ("2010-01", "2012-07", "欧债危机"),
          ("2020-02", "2020-03", "疫情闪崩"), ("2022-01", "2022-12", "通胀熊")]
for a, b, lab in events:
    parts = []
    for k, cn in IDX.items():
        seg = m[k].loc[a:b].dropna()
        if len(seg) >= 3:
            parts.append(f"{cn} {(seg.min() / m[k].loc[:a].iloc[-1] - 1) * 100:.0f}%" if len(m[k].loc[:a]) else f"{cn} {(seg.iloc[-1] / seg.iloc[0] - 1) * 100:.0f}%")
    print(f"  {lab}（{a}~{b}）:", " ".join(parts))
for k, cn in IDX.items():
    seg = m[k].loc["2008-01":"2009-06"].dropna()
    if len(seg) > 6:
        trough = seg.idxmin()
        fwd1y = m[k].loc[trough:].iloc[min(12, len(m[k].loc[trough:]) - 1)]
        print(f"  {cn} 2008 谷底 {trough.date()}（{seg.min():.0f}）→ 12 月后 {fwd1y / seg.min() - 1:+.0%}")

print()
print("=" * 72)
print("F. 大诚实否定：3 月飞刀 / 超额 / EZ 陈旧性 / 样本诚实表")
print("=" * 72)
for k, cn in IDX.items():
    q3 = pd.concat([ch12[k], fwd3[k]], axis=1, keys=["v", "f"]).dropna()
    if len(q3) < 24:
        continue
    mm = q3["v"] < -20
    if mm.sum() >= 5:
        print(f"  {cn} 深跌带 3 月前瞻 {q3.loc[mm, 'f'].median():+6.1%}/{q3.loc[mm, 'f'].gt(0).mean():.0%} n={mm.sum()}")
    qd = pd.concat([ch12[k], fwd12[k]], axis=1, keys=["v", "f"]).dropna()
    mm2 = qd["v"] < -20
    if mm2.sum():
        print(f"    深跌超额（vs 本国无条件 {qd['f'].median():+.1%}）：{qd.loc[mm2, 'f'].median() - qd['f'].median():+.1%}；样本占 {mm2.mean():.0%}")
print(f"  EZ_SP 序列止 {m['EZ_SP'].index[-1].date()}（比 GB/DE/FR 陈旧 9 月）——当前画像不采信 EZ")

print()
print("=" * 72)
print("G. 当前画像")
print("=" * 72)
for k, cn in IDX.items():
    if m[k].empty or vol[k].dropna().empty:
        continue
    c12 = ch12[k].iloc[-1]
    v_now, v_hist = vol[k].iloc[-1], vol[k].dropna()
    pct = (v_hist < v_now).mean()
    ma_now = ma10[k].iloc[-1]
    print(f"  {cn}：12 月 {c12:+.0f}% | 12 月滚动波动 {v_now:.0f}%（{pct:.0%} 分位）| 10 月均线 {ma_now:+.0f}% | 收 {m[k].iloc[-1]:.0f}（{m[k].index[-1].date()}）")
