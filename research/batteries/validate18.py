"""长样本检验 18.0 —— v18 中国政策利率传导族。
降息/加息周期、实际利率陷阱、RRR 降准事件、社融脉冲、中债传导、居民存款（短窗）。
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
print("长样本检验 18.0 —— v18 中国政策利率传导族")
print("=" * 72)

pr = to_m(load("CN_POLICY_RATE_1Y"))   # 1991+
sh = to_m(load("CN_SHCOMP"))           # 1991-01+
rrr = to_m(load("CN_RRR_LARGE_BANKS")) # 2007+
sf = to_m(load("CN_SOCIAL_FINANCING")) # 2015+
cn10 = to_m(load("CN_YIELD_10Y"))      # 2002+
pmi = to_m(load("CN_PMI_MANUFACTURING"))
cpi = to_m(load("CN_CPI_YOY"))
ip = to_m(load("CN_IP_YOY"))
retail = to_m(load("CN_RETAIL_YOY"))
dep = to_m(load("CN_HH_DEPOSIT_YOY"))  # 2024-05+

sh_f12 = sh.shift(-12) / sh - 1
sh_f6 = sh.shift(-6) / sh - 1

pr_d12 = pr.diff(12)
hot_ease = pr_d12 <= -0.5    # 降息周期
hot_hike = pr_d12 >= 0.5     # 加息周期

# [1] 降息周期 → 此后 6/12 月上证/零售/IP（1991+）
c1 = hot_ease.dropna().index.intersection(sh_f12.dropna().index)
print(f"\n[1] 政策利率 12m 降 ≥0.5pp（降息周期）→ 此后 12 月上证（{c1[0].date()}→{c1[-1].date()}）")
if hot_ease[c1].any():
    print(f"    上证 {sh_f12[c1][hot_ease[c1]].mean()*100:+.1f}% (n={int(hot_ease[c1].sum())}) vs {sh_f12[c1][~hot_ease[c1]].mean()*100:+.1f}%")
r1f = retail.shift(-6)
d1 = hot_ease.dropna().index.intersection(r1f.dropna().index)
if hot_ease[d1].any():
    print(f"    此后 6 月零售同比 {r1f[d1][hot_ease[d1]].mean():+.1f}% vs {r1f[d1][~hot_ease[d1]].mean():+.1f}%")

# [2] 加息周期 → 此后 12 月上证/CPI（1991+）
c2 = hot_hike.dropna().index.intersection(sh_f12.dropna().index)
print(f"\n[2] 政策利率 12m 加 ≥0.5pp（加息周期）→ 此后 12 月上证")
if hot_hike[c2].any():
    print(f"    上证 {sh_f12[c2][hot_hike[c2]].mean()*100:+.1f}% (n={int(hot_hike[c2].sum())}) vs {sh_f12[c2][~hot_hike[c2]].mean()*100:+.1f}%")
cpi_f12 = cpi.shift(-12)
d2 = hot_hike.dropna().index.intersection(cpi_f12.dropna().index)
if hot_hike[d2].any():
    print(f"    此后 12 月 CPI {cpi_f12[d2][hot_hike[d2]].mean():.1f}% vs {cpi_f12[d2][~hot_hike[d2]].mean():.1f}%")
print(f"    当前政策利率 12m 变化 {pr_d12.iloc[-1]:+.2f}pp（{pr.iloc[-1]:.2f}% @ {pr.index[-1].date()}）")

# [3] 实际政策利率陷阱：RATE − CPI > 4% → 此后 12 月 CPI/上证
real_pr = (pr - cpi).dropna()
hot3 = real_pr > 4
c3 = hot3.dropna().index.intersection(cpi_f12.dropna().index)
print(f"\n[3] 实际政策利率 >4%（RATE−CPI）→ 此后 12 月 CPI（{c3[0].date()}→{c3[-1].date()}）")
if hot3[c3].any():
    print(f"    CPI {cpi_f12[c3][hot3[c3]].mean():.1f}% (n={int(hot3[c3].sum())}) vs {cpi_f12[c3][~hot3[c3]].mean():.1f}%")
d3 = hot3.dropna().index.intersection(sh_f12.dropna().index)
if hot3[d3].any():
    print(f"    上证 {sh_f12[d3][hot3[d3]].mean()*100:+.1f}% vs {sh_f12[d3][~hot3[d3]].mean()*100:+.1f}%")
print(f"    当前实际政策利率 {real_pr.iloc[-1]:.1f}pp（{real_pr.index[-1].date()}，CPI {cpi.dropna().iloc[-1]:.1f}% @ {cpi.dropna().index[-1].date()}）")

# [4] RRR 降准事件 → 此后 3/6 月 PMI/上证（2007+）
rrr_cuts = rrr[rrr.diff() < 0]
print(f"\n[4] 降准事件（n={len(rrr_cuts)}，{rrr_cuts.index[0].date()}→{rrr_cuts.index[-1].date()}）→ 此后 6 月")
pmi_f6 = pmi.shift(-6)
ev_pmi, ev_sh, ev_sh0 = [], [], []
for t in rrr_cuts.index:
    if t in pmi_f6.index and not pd.isna(pmi_f6.get(t)):
        ev_pmi.append(pmi_f6[t] - pmi.get(t, np.nan))
    if t in sh.index:
        fut6 = sh_f6.get(t)
        if not pd.isna(fut6):
            ev_sh.append(fut6)
if ev_pmi:
    print(f"    此后 6 月 PMI 变化 {np.nanmean(ev_pmi):+.2f}（{sum(1 for x in ev_pmi if x>0)}/{len(ev_pmi)} 改善）")
if ev_sh:
    print(f"    此后 6 月上证 {np.mean(ev_sh)*100:+.1f}%（{sum(1 for x in ev_sh if x>0)}/{len(ev_sh)} 上涨）")

# [5] 社融脉冲：增量 12m 滚动和的 6m 变化回升 → 此后 6 月 PMI/零售（2016+）
sf_ttm = sf.rolling(12).sum()
sf_imp = sf_ttm.diff(6)
hot5 = sf_imp > 0
pmi_f6b = pmi.shift(-6)
c5 = hot5.dropna().index.intersection(pmi_f6b.dropna().index)
print(f"\n[5] 社融 TTM 增量 6m 回升 → 此后 6 月 PMI（{c5[0].date()}→{c5[-1].date()}）")
if hot5[c5].any():
    print(f"    PMI {pmi_f6b[c5][hot5[c5]].mean():.1f} (n={int(hot5[c5].sum())}) vs {pmi_f6b[c5][~hot5[c5]].mean():.1f}")
r5f = retail.shift(-6)
d5 = hot5.dropna().index.intersection(r5f.dropna().index)
if hot5[d5].any():
    print(f"    零售 {r5f[d5][hot5[d5]].mean():.1f}% vs {r5f[d5][~hot5[d5]].mean():.1f}%")
print(f"    当前社融 TTM 6m 变化 {sf_imp.iloc[-1]:+.0f} 亿（{sf.index[-1].date()}）")

# [6] 降息周期 → 此后 12 月中债 10Y（2002+）
cn10_f12 = cn10.shift(-12)
c6 = hot_ease.dropna().index.intersection(cn10_f12.dropna().index)
print(f"\n[6] 降息周期 → 此后 12 月中债 10Y 变化（{c6[0].date()}→{c6[-1].date()}）")
if hot_ease[c6].any():
    dd = cn10_f12[c6][hot_ease[c6]] - cn10[c6][hot_ease[c6]]
    do = cn10_f12[c6][~hot_ease[c6]] - cn10[c6][~hot_ease[c6]]
    print(f"    中债 {dd.mean():+.2f}pp (n={int(hot_ease[c6].sum())}) vs {do.mean():+.2f}pp")

# [7] 居民存款 vs 零售（30 月短窗——仅同向性监控，不作规则）
c7 = dep.dropna().index.intersection(retail.reindex(dep.dropna().index).dropna().index)
if len(c7) > 10:
    corr = np.corrcoef(dep[c7], retail[c7])[0, 1]
    print(f"\n[7] 居民存款同比 vs 零售同比 相关性（{c7[0].date()}→{c7[-1].date()} 短窗）：{corr:+.2f}")
    print(f"    当前居民存款 {dep.iloc[-1]:.1f}%、零售 {retail.reindex([dep.index[-1]]).iloc[0]:.1f}%")

print("\nDONE")
