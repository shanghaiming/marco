"""长样本检验 20.0 —— v20 曲线形态族 II。
修复方式（牛陡/熊陡）/ 长端倒挂 30Y10Y / 中段 5Y2Y 领先 / 蝶式曲率 / 期限溢价陡峭 / 中国曲线。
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


print("=" * 72)
print("长样本检验 20.0 —— v20 曲线形态族 II")
print("=" * 72)

rec = to_m(load("USREC"))
rec_f12 = rec.rolling(12).max().shift(-12)
s2 = to_m(load("US_2Y10Y_SPREAD"))    # 1976+
d10 = to_m(load("DGS10"))
d2 = to_m(load("DGS2"))
d5 = to_m(load("DGS5"))               # 1962+
sp3010 = to_m(load("US_30Y10Y_SPREAD"))  # 1977+
sp305 = to_m(load("US_30Y_5Y_SPREAD"))   # 1977+
cn_spread = to_m(load("CN_10Y_2Y_SPREAD"))  # 2002+
spx = to_m(load("^GSPC"))
spx_f12 = spx.shift(-12) / spx - 1

curve_3m = s2.diff(3)
d10_3m = d10.diff(3)

# [1] 修复方式：曲线 3m 走陡 ≥0.3pp 时，10Y 同 3m 方向分牛陡/熊陡
steep = curve_3m >= 0.3
bull = steep & (d10_3m < 0)
bear = steep & (d10_3m > 0.3)
print(f"\n[1] 曲线 3m 走陡 ≥0.3pp 的修复方式 → 此后 12 月衰退（{s2.dropna().index[0].date()}+）")
for name, h in (("牛陡（2Y 驱动）", bull), ("熊陡（10Y 驱动）", bear)):
    c = h.dropna().index.intersection(rec_f12.dropna().index)
    if h[c].any():
        d = h.dropna().index.intersection(spx_f12.dropna().index)
        extra = f" | SPX {spx_f12[d][h[d]].mean()*100:+.1f}%" if h[d].any() else ""
        print(f"    {name}: 12 月衰退 {(rec_f12[c][h[c]]>0).mean()*100:.0f}% (n={int(h[c].sum())}){extra}")

# [2] 长端 30Y−10Y <0（凸性极致）→ 此后 12 月（1977+）
h2 = sp3010 < 0
c2 = h2.dropna().index.intersection(rec_f12.dropna().index)
print(f"\n[2] 30Y−10Y <0（长端倒挂）→ 此后 12 月（{c2[0].date()}→{c2[-1].date()}）")
if h2[c2].any():
    print(f"    衰退 {(rec_f12[c2][h2[c2]]>0).mean()*100:.0f}% (n={int(h2[c2].sum())}) vs 其他 {(rec_f12[c2][~h2[c2]]>0).mean()*100:.0f}%")
print(f"    当前 30Y−10Y {sp3010.iloc[-1]:+.2f}pp")

# [3] 中段 5Y−2Y 倒挂的领先性（1976+）
mid = (d5 - d2).dropna()
h3 = mid < 0
full = s2.reindex(mid.index) < 0
both = h3 & ~full  # 中段倒挂而 2Y10Y 未倒挂
c3 = both.dropna().index.intersection(rec_f12.dropna().index)
print(f"\n[3] 5Y−2Y 倒挂但 2Y10Y 未倒挂（中段先倒）→ 此后 12 月（{mid.index[0].date()}+）")
if both[c3].any():
    print(f"    衰退 {(rec_f12[c3][both[c3]]>0).mean()*100:.0f}% (n={int(both[c3].sum())}) vs 基准 {(rec_f12[c3][~both[c3]]>0).mean()*100:.0f}%")
print(f"    当前 5Y−2Y {mid.iloc[-1]:+.2f}pp")

# [4] 蝶式曲率 2s5s10s：(5−2)−(10−5)；高曲率=中段凸起（货币政策分歧）
fly = ((d5 - d2) - (d10 - d5)).dropna()
fly_hi = fly > fly.rolling(120).quantile(0.8)
fly_lo = fly < fly.rolling(120).quantile(0.2)
c4 = fly_hi.dropna().index.intersection(rec_f12.dropna().index)
print(f"\n[4] 蝶式曲率 2s5s10s 极端 → 此后 12 月（{fly.index[0].date()}+）")
for name, h in (("高曲率（80% 分位上）", fly_hi), ("低曲率（20% 分位下）", fly_lo)):
    cc = h.dropna().index.intersection(rec_f12.dropna().index)
    if h[cc].any():
        print(f"    {name}: 衰退 {(rec_f12[cc][h[cc]]>0).mean()*100:.0f}% (n={int(h[cc].sum())}) vs {(rec_f12[cc][~h[cc]]>0).mean()*100:.0f}%")
print(f"    当前蝶式 {fly.iloc[-1]:+.2f}pp")

# [5] 期限溢价陡峭：30Y−5Y >1.0pp（长端供给压力）→ 此后 12 月 SPX/衰退（1977+）
h5 = sp305 > 1.0
c5 = h5.dropna().index.intersection(rec_f12.dropna().index)
d5s = h5.dropna().index.intersection(spx_f12.dropna().index)
print(f"\n[5] 30Y−5Y >1.0pp（期限溢价陡峭）→ 此后 12 月（{c5[0].date()}+）")
if h5[c5].any():
    print(f"    衰退 {(rec_f12[c5][h5[c5]]>0).mean()*100:.0f}% (n={int(h5[c5].sum())}) vs {(rec_f12[c5][~h5[c5]]>0).mean()*100:.0f}%")
if h5[d5s].any():
    print(f"    SPX {spx_f12[d5s][h5[d5s]].mean()*100:+.1f}% vs {spx_f12[d5s][~h5[d5s]].mean()*100:+.1f}%")
print(f"    当前 30Y−5Y {sp305.iloc[-1]:+.2f}pp")

# [6] 中国 10Y−2Y 曲线 → 此后 6 月 PMI/IP（2002+）
pmi = to_m(load("CN_PMI_MANUFACTURING"))
ip = to_m(load("CN_IP_YOY"))
cn_f6 = pmi.shift(-6)
h6 = cn_spread < 0.3   # 中国曲线极平
c6 = h6.dropna().index.intersection(cn_f6.dropna().index)
print(f"\n[6] 中国 10Y−2Y <0.3pp（极平）→ 此后 6 月 PMI（{c6[0].date()}→{c6[-1].date()}）")
if h6[c6].any():
    print(f"    PMI {cn_f6[c6][h6[c6]].mean():.1f} (n={int(h6[c6].sum())}) vs {cn_f6[c6][~h6[c6]].mean():.1f}")
print(f"    当前中债 10Y−2Y {cn_spread.iloc[-1]:+.2f}pp（{cn_spread.index[-1].date()}）")

print("\nDONE")
