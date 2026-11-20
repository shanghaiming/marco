"""长样本检验 14.0 —— v14 全球同步与跨资产体制族。
CLI 多国共振 / 同步性增量 / 股债相关体制 / 铜金比 / 股债双杀。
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
print("长样本检验 14.0 —— v14 全球同步与跨资产体制族")
print("=" * 72)

rec = to_m(load("USREC"))
rec_f12 = rec.rolling(12).max().shift(-12)

clis = {c: to_m(load(f"CLI_{c}")) for c in ("US", "JP", "DE", "GB")}

# 四国公共月
common = rec.dropna().index
for s in clis.values():
    common = common.intersection(s.index)
common = common.intersection(rec_f12.dropna().index)
print(f"\n四国 CLI 公共样本：{common[0].date()}→{common[-1].date()}（{len(common)} 月）")

bear = pd.DataFrame({c: clis[c] < 100 for c in clis}).reindex(common)
mom3 = pd.DataFrame({c: clis[c] - clis[c].shift(3) for c in clis}).reindex(common) < 0
sync = bear & mom3
nsync = sync.sum(axis=1)

# [1] ≥3 国同步转空 → 美国 12 月衰退
print(f"\n[1] CLI <100 且 3m 下行的国家数 → 美国 12 月衰退")
for k in (1, 2, 3, 4):
    hot = nsync >= k
    base = (rec_f12[common][hot]).mean() * 100
    other = (rec_f12[common][~hot]).mean() * 100
    print(f"    ≥{k} 国: {base:.0f}% (n={int(hot.sum())}) vs 其他 {other:.0f}%")
cur_sync = int(nsync.iloc[-1])
print(f"    当前同步转空国家数：{cur_sync}（{', '.join(c for c in clis if bool(bear[c].iloc[-1]))} 低于 100）")

# [2] 股债相关体制：12m 滚动 corr(Δ10Y, SPX 月回报)（2004+）
spx = to_m(load("^GSPC"))
dgs = to_m(load("DGS10"))
c = spx.dropna().index.intersection(dgs.dropna().index)
spx_r = spx.pct_change().reindex(c)
dgs_d = dgs.diff().reindex(c)
roll = pd.DataFrame({"r": spx_r, "d": dgs_d}).rolling(12).corr().unstack()["r"]["d"]
hot3 = roll > 0
cpi = to_m(load("CPIAUCSL"))
cpi_yoy = cpi.pct_change(12) * 100
cpi_f12 = cpi_yoy.shift(-12)
c3 = hot3.dropna().index.intersection(cpi_f12.dropna().index)
print(f"\n[2] 股债相关 >0（通胀/增长体制）→ 此后 12 月 CPI（{c3[0].date()}→{c3[-1].date()}）")
print(f"    CPI {cpi_f12[c3][hot3[c3]].mean():.1f}% (n={int(hot3[c3].sum())}) vs 其他 {cpi_f12[c3][~hot3[c3]].mean():.1f}%")
cr = hot3.dropna().index.intersection(rec_f12.dropna().index)
print(f"    → 12 月衰退 {(rec_f12[cr][hot3[cr]]>0).mean()*100:.0f}% vs {(rec_f12[cr][~hot3[cr]]>0).mean()*100:.0f}%")
print(f"    当前 12m 股债相关 {roll.dropna().iloc[-1]:+.2f}")

# [3] 股债双杀（10Y 12m +1pp 且 SPX 12m <0）→ 衰退与滞胀（2004+）
dgs_d12 = dgs.reindex(c).diff(12)
spx_f12r = spx.reindex(c).shift(-12) / spx.reindex(c) - 1
spx_12r = spx.reindex(c) / spx.reindex(c).shift(12) - 1
hot4 = (dgs_d12 > 1) & (spx_12r < 0)
c4 = hot4.dropna().index.intersection(rec_f12.dropna().index)
print(f"\n[3] 股债双杀（10Y 12m>+1pp 且 SPX 12m<0）→ 12 月衰退（{c4[0].date()}→{c4[-1].date()}）")
if len(c4) and hot4[c4].any():
    print(f"    命中率 {(rec_f12[c4][hot4[c4]]>0).mean()*100:.0f}% (n={int(hot4[c4].sum())}) vs 其他 {(rec_f12[c4][~hot4[c4]]>0).mean()*100:.0f}%")
    print(f"    此后 12 月 SPX {spx_f12r[c4][hot4[c4]].mean()*100:+.1f}% vs {spx_f12r[c4][~hot4[c4]].mean()*100:+.1f}%")
print(f"    当前：10Y 12m {dgs_d12.dropna().iloc[-1]:+.2f}pp、SPX 12m {spx_12r.dropna().iloc[-1]*100:+.1f}%")

# [4] 铜金比（2017+ 短窗诚实标注）→ 12 月后 ISM/工业
cu, au = to_m(load("IMF_COPPER")), to_m(load("IMF_GOLD"))
cc = cu.dropna().index.intersection(au.dropna().index)
cg = (cu / au).reindex(cc)
ism = to_m(load("US_ISM_PMI"))
ism_f12 = ism.shift(-12)
cg_dd12 = cg - cg.rolling(12).max()
hot5 = cg_dd12 < -0.1
c5 = hot5.dropna().index.intersection(ism_f12.dropna().index)
print(f"\n[4] 铜/金比较 12m 高点回落 >0.1 → 12 月后 ISM（{c5[0].date()}→{c5[-1].date()}，IMF 价 2017+ 短窗）")
if len(c5) and hot5[c5].any():
    print(f"    ISM {ism_f12[c5][hot5[c5]].mean():.1f} vs 其他 {ism_f12[c5][~hot5[c5]].mean():.1f} (n={int(hot5[c5].sum())})")
print(f"    当前铜/金比 {cg.iloc[-1]:.3f}（12m 高点回落 {cg_dd12.iloc[-1]:+.3f}）")

# [5] 全球时钟同步读数 vs 美国自身 CLI（单国增量检验）
us_only = (clis["US"] < 100) & ((clis["US"] - clis["US"].shift(3)) < 0)
us_only = us_only.reindex(common)
both = us_only & (nsync >= 3)
c6 = common
r_us = (rec_f12[c6][us_only[c6]] > 0).mean() * 100
r_both = (rec_f12[c6][both[c6]] > 0).mean() * 100 if both.any() else float("nan")
print(f"\n[5] 增量检验：仅美国转空 {r_us:.0f}% (n={int(us_only.sum())}) vs 美国+≥2 他国 {r_both:.0f}% (n={int(both.sum())})")

print("\nDONE")
