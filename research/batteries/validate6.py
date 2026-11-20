"""长样本检验 6.0 —— v6 因子传导链：货币市场压力 / 中国曲线 / BDI 贸易时钟。"""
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


print("=" * 72)
print("长样本检验 6.0 —— v6 因子传导链：货币市场压力 / 中国曲线 / BDI")
print("=" * 72)

rec = to_m(load("USREC"))
rec_f12 = rec.rolling(12).max().shift(-12)
cn_ppi = to_m(load("CN_PPI_YOY"))
cn_ip = to_m(load("CN_IP_YOY"))

# [1] 中国 10Y−2Y 利差 → 6 个月后 PPI/工业增加值
sp = to_m(load("CN_10Y_2Y_SPREAD"))
for tgt, name in [(cn_ppi, "中国PPI同比"), (cn_ip, "工业增加值同比")]:
    best = None
    for lag in [0, 3, 6, 9, 12]:
        a = sp.shift(lag)
        cc = a.dropna().index.intersection(tgt.dropna().index)
        if len(cc) < 24:
            continue
        rr = np.corrcoef(a[cc], tgt[cc])[0, 1]
        if best is None or abs(rr) > abs(best[1]):
            best = (lag, rr, len(cc))
    if best:
        print(f"[1] CN 利差 → {name}: 最优滞后 {best[0]} 月 r={best[1]:+.2f} (n={best[2]})")
hot1 = sp < 0.6  # 极平曲线
c1 = hot1.dropna().index.intersection(cn_ppi.shift(-6).dropna().index)
if len(c1) > 24:
    print(f"    利差<0.6pp → 6个月后PPI均值 {cn_ppi.shift(-6)[c1][hot1[c1]].mean():+.2f}% "
          f"vs 其他 {cn_ppi.shift(-6)[c1][~hot1[c1]].mean():+.2f}% (n={int(hot1[c1].sum())})")
print(f"    当前利差 {sp.dropna().iloc[-1]:+.2f}pp")

# [2] CN 2Y 3 个月变动 → 6 个月后 PMI（政策预期→实体）
cn2 = to_m(load("CN_YIELD_2Y"))
pmi = to_m(load("CN_PMI_MANUFACTURING"))
d2 = cn2.diff(3)
best2 = None
for lag in [0, 3, 6, 12]:
    a = d2.shift(lag)
    cc = a.dropna().index.intersection(pmi.dropna().index)
    if len(cc) < 24:
        continue
    rr = np.corrcoef(a[cc], pmi[cc])[0, 1]
    if best2 is None or abs(rr) > abs(best2[1]):
        best2 = (lag, rr, len(cc))
if best2:
    print(f"\n[2] CN 2Y 3个月变动 → PMI：最优滞后 {best2[0]} 月 r={best2[1]:+.2f} (n={best2[2]})")
print(f"    当前 CN 2Y {cn2.dropna().iloc[-1]:.2f}%（3 个月前 {cn2.dropna().iloc[-4]:.2f}%）")

# [3] BDI 同比 → 美国工业产出 / 中国出口（贸易时钟领先性）
bdi = to_m(load("BDI"))
bdi_yoy = bdi.pct_change(12) * 100
ip = to_m(load("INDPRO")).pct_change(12) * 100
exp_cn = to_m(load("CN_EXPORTS_YOY_USD"))
for tgt, name in [(ip, "美国工业产出同比"), (exp_cn, "中国出口同比")]:
    best3 = None
    for lag in [0, 3, 6, 9, 12]:
        a = bdi_yoy.shift(lag)
        cc = a.dropna().index.intersection(tgt.dropna().index)
        if len(cc) < 36:
            continue
        rr = np.corrcoef(a[cc], tgt[cc])[0, 1]
        if best3 is None or abs(rr) > abs(best3[1]):
            best3 = (lag, rr, len(cc))
    if best3:
        print(f"\n[3] BDI同比 → {name}: 最优滞后 {best3[0]} 月 r={best3[1]:+.2f} (n={best3[2]})")

# [4] BDI 3 个月崩盘 → 12 个月衰退
bdi_d3 = bdi.pct_change(3) * 100
hot4 = bdi_d3 < -25
c4 = hot4.dropna().index.intersection(rec_f12.dropna().index)
print(f"\n[4] BDI 3个月跌>25% → 此后12个月衰退（{c4[0].date()}→{c4[-1].date()}）")
print(f"    命中率 {(rec_f12[c4][hot4[c4]]>0).mean()*100:.0f}% (n={int(hot4[c4].sum())}) "
      f"vs 其他 {(rec_f12[c4][~hot4[c4]]>0).mean()*100:.0f}%  当前 3 个月 {bdi_d3.dropna().iloc[-1]:+.1f}%")

# [5] BDI 同比 vs 油价同比（贸易腿 vs 金融腿）
cu = to_m(load("BRENT")).pct_change(12) * 100
c5 = bdi_yoy.dropna().index.intersection(cu.dropna().index)
r5 = np.corrcoef(bdi_yoy[c5], cu[c5])[0, 1]
print(f"\n[5] BDI 同比 vs Brent 同比 r={r5:+.2f} (n={len(c5)}, {c5[0].date()}→{c5[-1].date()})")

# [6] SOFR−IOR(B) 压力尖峰 → 标普此后 20 日（事件研究）
spx = load("US_SPX").sort_index()
fwd20 = spx.shift(-20) / spx - 1
parts = []
for code in ("SOFR_IOER_SPREAD", "SOFR_IORB_SPREAD"):
    s_ = load(code)
    if len(s_):
        parts.append(s_)
spread = pd.concat(parts).sort_index()
print(f"\n[6] 货币市场压力（SOFR−IOR[B]，{spread.index[0].date()}→{spread.index[-1].date()}）")
print(f"    当前 {spread.iloc[-1]:+.3f}pp  峰值 {spread.max():+.2f}pp @ {spread.idxmax().date()}")
hot6 = spread > 0.10  # 持续抢钱阈值 10bp
c6 = hot6.index.intersection(fwd20.dropna().index)
if len(c6):
    print(f"    spread>10bp 日（n={int(hot6.sum())}）此后 20 日标普均值 {fwd20[c6][hot6[c6]].mean()*100:+.2f}% "
          f"vs 其他 {fwd20[c6][~hot6[c6]].mean()*100:+.2f}%")
# 2019-09 事件窗
seg = spread.loc["2019-09-01":"2019-09-30"]
if len(seg):
    print(f"    2019-09 回购危机窗: 峰值 {seg.max():+.2f}pp")
seg23 = spread.loc["2023-03-01":"2023-04-15"]
if len(seg23):
    print(f"    2023-03 SVB 窗: 峰值 {seg23.max():+.2f}pp")

print("\nDONE")
