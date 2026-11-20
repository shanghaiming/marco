"""长样本检验 16.0 —— v16 美元体制与金融条件族。
美元微笑 / 弱美元通胀渠道 / FCI 合成 / Hamilton 油价冲击 / 油价暴跌 / 实际利率冲击。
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
    if idx.dt.tz is not None:
        idx = idx.dt.tz_localize(None)
    return pd.Series(df["v"].values, index=idx).dropna()


def to_m(s: pd.Series) -> pd.Series:
    out = s.groupby(s.index.to_period("M")).mean()
    out.index = out.index.to_timestamp()
    return out


def ztrail(s: pd.Series, win: int = 60) -> pd.Series:
    """滚动 z-score（trailing，无前视）。"""
    mu = s.rolling(win).mean()
    sd = s.rolling(win).std()
    return (s - mu) / sd


print("=" * 72)
print("长样本检验 16.0 —— v16 美元体制与金融条件族")
print("=" * 72)

rec = to_m(load("USREC"))
rec_f12 = rec.rolling(12).max().shift(-12)

usd = to_m(load("BROAD_DOLLAR"))      # 2006+
spx = to_m(load("^GSPC"))             # 2004+
vix = to_m(load("VIX"))               # 1990+
be = to_m(load("T10YIE"))             # 2003+
dgs = to_m(load("DGS10"))             # 1962+
brent = to_m(load("BRENT"))           # 1987+
core = to_m(load("CPILFESL"))
core_yoy = core.pct_change(12) * 100
core_f12 = core_yoy.shift(-12)
ism = to_m(load("US_ISM_PMI"))
ism_f12 = ism.shift(-12)

spx_f12r = spx.shift(-12) / spx - 1

# [1] 美元微笑：BROAD_DOLLAR 12m %+6 → 12 月衰退 / SPX 前瞻（2006+）
usd_12 = (usd / usd.shift(12) - 1) * 100
hot1 = usd_12 > 6
c1 = hot1.dropna().index.intersection(rec_f12.dropna().index)
print(f"\n[1] 广义美元 12m >+6% → 12 月衰退 / SPX 前瞻（{c1[0].date()}→{c1[-1].date()}）")
if hot1[c1].any():
    print(f"    衰退 {(rec_f12[c1][hot1[c1]]>0).mean()*100:.0f}% (n={int(hot1[c1].sum())}) vs 其他 {(rec_f12[c1][~hot1[c1]]>0).mean()*100:.0f}%")
d1 = hot1.dropna().index.intersection(spx_f12r.dropna().index)
if hot1[d1].any():
    print(f"    SPX 前瞻 12 月 {spx_f12r[d1][hot1[d1]].mean()*100:+.1f}% (n={int(hot1[d1].sum())}) vs {spx_f12r[d1][~hot1[d1]].mean()*100:+.1f}%")
for th in (3, 6, 8):
    h = usd_12 > th
    cc = h.dropna().index.intersection(spx_f12r.dropna().index)
    if h[cc].any():
        print(f"    阈值 +{th}%: SPX 前瞻 {spx_f12r[cc][h[cc]].mean()*100:+.1f}% (n={int(h[cc].sum())})")
print(f"    当前美元 12m {usd_12.iloc[-1]:+.1f}%")

# [2] 弱美元通胀渠道：12m <−6% → 12 月后核心 CPI 同比变化
hot2 = usd_12 < -6
c2 = hot2.dropna().index.intersection(core_f12.dropna().index)
print(f"\n[2] 美元 12m <−6% → 12 月后核心 CPI 同比（{c2[0].date()}→{c2[-1].date()}）")
if hot2[c2].any():
    d_core = core_f12[c2][hot2[c2]] - core_yoy[c2][hot2[c2]]
    d_oth = core_f12[c2][~hot2[c2]] - core_yoy[c2][~hot2[c2]]
    print(f"    核心同比变化 {d_core.mean():+.2f}pp (n={int(hot2[c2].sum())}) vs {d_oth.mean():+.2f}pp")

# [3] FCI 合成：z(美元12m) + z(VIX) + z(−SPX 200dma 偏离) + z(T10YIE 12m 变化) → ISM 前瞻/衰退
spx_200dma_gap = spx / spx.rolling(200 // 30).mean() - 1  # 月度近似 200 日≈6.6 月
gap6 = spx / spx.rolling(7).mean() - 1
be_d12 = be.diff(12)
fci = (
    ztrail(usd_12) + ztrail(vix) - ztrail(gap6) + ztrail(be_d12)
).dropna() / 4
hot3 = fci > 1.0
c3 = hot3.dropna().index.intersection(ism_f12.dropna().index)
print(f"\n[3] 合成金融条件 FCI>1（紧）→ 12 月后 ISM（{fci.index[0].date()}→{fci.index[-1].date()}）")
if hot3[c3].any():
    print(f"    ISM {ism_f12[c3][hot3[c3]].mean():.1f} (n={int(hot3[c3].sum())}) vs {ism_f12[c3][~hot3[c3]].mean():.1f}")
r3 = hot3.dropna().index.intersection(rec_f12.dropna().index)
if hot3[r3].any():
    print(f"    12 月衰退 {(rec_f12[r3][hot3[r3]]>0).mean()*100:.0f}% vs {(rec_f12[r3][~hot3[r3]]>0).mean()*100:.0f}%")
s3 = hot3.dropna().index.intersection(spx_f12r.dropna().index)
if hot3[s3].any():
    print(f"    SPX 前瞻 {spx_f12r[s3][hot3[s3]].mean()*100:+.1f}% vs {spx_f12r[s3][~hot3[s3]].mean()*100:+.1f}%")
print(f"    当前 FCI {fci.iloc[-1]:+.2f}（{fci.index[-1].date()}）")

# [4] Hamilton 油价冲击：Brent 12m 同比 >+40% → 12 月后核心 CPI / 衰退（1987+）
brent_yoy = (brent / brent.shift(12) - 1) * 100
hot4 = brent_yoy > 40
c4 = hot4.dropna().index.intersection(core_f12.dropna().index)
print(f"\n[4] Brent 12m >+40%（Hamilton 冲击）→ 12 月后核心 CPI 同比（{c4[0].date()}→{c4[-1].date()}）")
if hot4[c4].any():
    d4c = core_f12[c4][hot4[c4]] - core_yoy[c4][hot4[c4]]
    d4o = core_f12[c4][~hot4[c4]] - core_yoy[c4][~hot4[c4]]
    print(f"    核心同比变化 {d4c.mean():+.2f}pp (n={int(hot4[c4].sum())}) vs {d4o.mean():+.2f}pp")
r4 = hot4.dropna().index.intersection(rec_f12.dropna().index)
if hot4[r4].any():
    print(f"    12 月衰退 {(rec_f12[r4][hot4[r4]]>0).mean()*100:.0f}% (n={int(hot4[r4].sum())}) vs {(rec_f12[r4][~hot4[r4]]>0).mean()*100:.0f}%")
print(f"    当前 Brent 12m {brent_yoy.iloc[-1]:+.1f}%")

# [5] 油价暴跌：12m <−40% → 12 月后 ISM（资本开支冲击 vs 消费红利）
hot5 = brent_yoy < -40
c5 = hot5.dropna().index.intersection(ism_f12.dropna().index)
print(f"\n[5] Brent 12m <−40% → 12 月后 ISM（{c5[0].date()}→{c5[-1].date()}）")
if hot5[c5].any():
    print(f"    ISM {ism_f12[c5][hot5[c5]].mean():.1f} (n={int(hot5[c5].sum())}) vs {ism_f12[c5][~hot5[c5]].mean():.1f}")
s5 = hot5.dropna().index.intersection(spx_f12r.dropna().index)
if hot5[s5].any():
    print(f"    SPX 前瞻 {spx_f12r[s5][hot5[s5]].mean()*100:+.1f}% vs {spx_f12r[s5][~hot5[s5]].mean()*100:+.1f}%")

# [6] 实际利率冲击：10y 实际利率 12m +1pp → SPX/金前瞻（2003+）
real10 = dgs - be
real_d12 = real10.diff(12)
hot6 = real_d12 > 1.0
c6 = hot6.dropna().index.intersection(spx_f12r.dropna().index)
print(f"\n[6] 10Y 官方利率实际值 12m +>1pp → SPX 前瞻 12 月（{c6[0].date()}→{c6[-1].date()}）")
if hot6[c6].any():
    print(f"    SPX {spx_f12r[c6][hot6[c6]].mean()*100:+.1f}% (n={int(hot6[c6].sum())}) vs {spx_f12r[c6][~hot6[c6]].mean()*100:+.1f}%")
print(f"    当前 10Y 实际利率 {real10.iloc[-1]:.2f}%、12m 变化 {real_d12.iloc[-1]:+.2f}pp")

print("\nDONE")
