"""长样本检验 23.0 —— v23 恐慌与利差阈值族。
VIX 首触 30/40（1990+，episode 化）→ 此后衰退/资产；BAA 利差水平阈值
（1953+，Estrella-Mishkin 口径）→ 此后 12 月衰退；联合条件。
"""
import sqlite3

import numpy as np
import pandas as pd

DB = "/home/muller/git/marco/backend/dev.db"


def load(code: str) -> pd.Series:
    con = sqlite3.connect(DB)
    df = pd.read_sql_query(
        """
        SELECT t.timestamp AS ds, CAST(t.value AS REAL) AS v
        FROM time_series t
        JOIN series_metadata s ON s.id = t.series_id
        JOIN indicator i ON i.id = s.indicator_id
        WHERE i.code = ?
        ORDER BY t.timestamp
        """,
        con, params=(code,),
    )
    con.close()
    idx = pd.to_datetime(df["ds"])
    if getattr(idx.dt, "tz", None) is not None:
        idx = idx.dt.tz_localize(None)
    return pd.Series(df["v"].values, index=idx).dropna()


def to_m(s: pd.Series) -> pd.Series:
    out = s.groupby(s.index.to_period("M")).mean()
    out.index = out.index.to_timestamp()
    return out


print("=" * 72)
print("长样本检验 23.0 —— v23 恐慌与利差阈值族")
print("=" * 72)

rec = to_m(load("USREC"))
rec_f12 = rec.rolling(12).max().shift(-12)
vix = to_m(load("VIX"))           # 1990+
baa = to_m(load("BAA_SPREAD"))    # 1953+（单位待确认：小数还是 pp）
s2 = to_m(load("US_2Y10Y_SPREAD"))
spx = to_m(load("^GSPC"))
d10 = to_m(load("DGS10"))
spx_f6 = spx.shift(-6) / spx - 1
print(f"\n[0] VIX 月均 {vix.index[0].date()}+ n={len(vix)}，当前 {vix.iloc[-1]:.1f}")
print(f"    BAA_SPREAD {baa.index[0].date()}+ n={len(baa)}，当前 {baa.iloc[-1]:.3f}，"
      f"分位 25%={baa.quantile(0.25):.3f} 50%={baa.quantile(0.5):.3f} 75%={baa.quantile(0.75):.3f} 90%={baa.quantile(0.9):.3f}")

# [1] VIX 首触阈值 episodes（365 天去重）→ 此后 6 月状态
def episodes(h: pd.Series, dedupe_days: int = 365) -> list:
    out = []
    last = None
    for t in h.index[h.fillna(False)]:
        if last is None or (t - last).days > dedupe_days:
            out.append(t)
            last = t
    return out

print("\n[1] VIX 月均首触 ≥40 / ≥30 episodes（365 天去重）→ 此后状态")
for th in (40, 30):
    eps = episodes(vix >= th)
    in6 = [rec.asof(e + pd.DateOffset(months=6)) for e in eps]
    # 首触时是否已在衰退 / 6 月内进入
    stats_in = sum(1 for e in eps if rec.asof(e) > 0.5)
    fut = [(vix.index[-1] - e).days > 180 for e in eps]
    print(f"    VIX≥{th}: {len(eps)} 次 @ {[e.date() for e in eps]}")
    # SPX 6 月（2004+ 子样）
    spx_vals = [spx_f6.asof(e) for e in eps if e in spx_f6.index]
    if spx_vals:
        print(f"      其中可测 SPX 6 月的 {len(spx_vals)} 次均值 {np.mean(spx_vals)*100:+.1f}%")

# [2] VIX 月均 >30 月份口径 → 12 月衰退
h2 = vix > 30
c2 = h2.dropna().index.intersection(rec_f12.dropna().index)
print(f"\n[2] VIX 月均 >30 → 此后 12 月衰退（1990+）")
if h2[c2].any():
    print(f"    触发月 {(rec_f12[c2][h2[c2]]>0).mean()*100:.0f}% (n={int(h2[c2].sum())}) vs 其他 {(rec_f12[c2][~h2[c2]]>0).mean()*100:.0f}%")

# [3] BAA_SPREAD 水平阈值梯度 → 12 月衰退（1953+）
print(f"\n[3] BAA_SPREAD 水平阈值 → 此后 12 月衰退（1953+）")
for th in (0.025, 0.03, 0.035, 0.04):
    h = baa > th
    c = h.dropna().index.intersection(rec_f12.dropna().index)
    if h[c].any():
        print(f"    >{th*100:.0f}bp: 衰退 {(rec_f12[c][h[c]]>0).mean()*100:.0f}% (n={int(h[c].sum())}) vs {(rec_f12[c][~h[c]]>0).mean()*100:.0f}%")

# [4] BAA 走扩动量：12m 变化 > 75bp → 12 月衰退
baa12 = (baa - baa.shift(12)) * 100  # → bp
h4 = baa12 > 75
c4 = h4.dropna().index.intersection(rec_f12.dropna().index)
print(f"\n[4] BAA 12m 走扩 >75bp → 此后 12 月衰退")
if h4[c4].any():
    print(f"    触发 {(rec_f12[c4][h4[c4]]>0).mean()*100:.0f}% (n={int(h4[c4].sum())}) vs 其他 {(rec_f12[c4][~h4[c4]]>0).mean()*100:.0f}%")

# [5] 联合：BAA>阈值 且 曲线倒挂 → 12 月衰退（EM 双因子）
inv = s2 < 0
print(f"\n[5] 联合条件 → 此后 12 月衰退")
for name, h in (
    ("BAA>30bp 且 2Y10Y 倒挂", (baa > 0.03) & inv),
    ("BAA>30bp 或 2Y10Y 倒挂", (baa > 0.03) | inv),
):
    h = h.dropna()
    c = h.index.intersection(rec_f12.dropna().index)
    if h[c].any():
        print(f"    {name}: 衰退 {(rec_f12[c][h[c]]>0).mean()*100:.0f}% (n={int(h[c].sum())}) vs 其他 {(rec_f12[c][~h[c]]>0).mean()*100:.0f}%")

# [6] VIX≥40 episode 后的 10Y 变化（避险回吐）
eps40 = episodes(vix >= 40)
d6 = []
for e in eps40:
    if e in d10.index:
        fut = d10.asof(e + pd.DateOffset(months=6))
        if fut is not None and not np.isnan(fut):
            d6.append(fut - d10.asof(e))
if d6:
    print(f"\n[6] VIX≥40 首触后 6 月 10Y 变化：均值 {np.mean(d6):+.2f}pp 中位 {np.median(d6):+.2f}pp (n={len(d6)})")

print("\nDONE")
