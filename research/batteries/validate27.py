"""长样本检验 27.0 —— v27 中国货币量族（v25 的中国镜像，M2 修复后数据就位）。
M2 分位/动量 → 股市/PMI/IP；超额货币（M2−CPI）→ 股市/房价分期；社融。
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
print("长样本检验 27.0 —— v27 中国货币量族")
print("=" * 72)

m2 = to_m(load("CN_M2_YOY"))       # 1998-02 → 2026-10（金十+东财两段）
m1 = to_m(load("CN_M1_YOY"))       # 2008+
cpi = to_m(load("CN_CPI_YOY"))     # 1990+ → 2025-08
ip = to_m(load("CN_IP_YOY"))       # → 2025-08
pmi = to_m(load("CN_PMI_MANUFACTURING"))  # → 2026-10
sh = to_m(load("CN_SHCOMP"))
sh_f12 = sh.shift(-12) / sh - 1
sh_f6 = sh.shift(-6) / sh - 6 / 12  # 6 月年化

# [0] 两源衔接检查：2008 前后均值/跳变
print(f"\n[0] M2 序列衔接：1998-2007（金十）均值 {m2[:'2007'].mean():.1f}%，"
      f"2008+（东财）均值 {m2['2008':].mean():.1f}%；"
      f"2007-12→2008-01 跳变 {m2['2008-01'].iloc[0] - m2[:'2007'].iloc[-1]:+.1f}pp")
print(f"    当前 M2 {m2.iloc[-1]:.1f}%，历史分位 {(m2 < m2.iloc[-1]).mean()*100:.0f}%"
      f"（{m2.index[0].date()}→{m2.index[-1].date()}，n={len(m2)}）")

# [1] M2 增速分位 → 此后 12 月上证
q20, q80 = m2.quantile(0.2), m2.quantile(0.8)
common = m2.dropna().index.intersection(sh_f12.dropna().index)
print(f"\n[1] M2 增速分位（P20={q20:.1f}% P80={q80:.1f}%）→ 此后 12 月上证（n={len(common)}）")
for name, lo, hi in (("低增 <P20", -99, q20), ("中段", q20, q80), ("高增 >P80", q80, 99)):
    mask = (m2[common] >= lo) & (m2[common] < hi)
    if mask.any():
        print(f"    {name}: n={int(mask.sum())}  上证均值 {sh_f12[common][mask].mean()*100:+.1f}%"
              f" 中位 {sh_f12[common][mask].median()*100:+.1f}%")

# [2] M2 动量（12m 变化）→ 股市/PMI/IP
dm = m2.diff(12)
c2 = dm.dropna().index.intersection(sh_f12.dropna().index)
med = dm[c2].median()
print(f"\n[2] M2 12m 动量（中位 {med:+.1f}pp）→ 此后 12 月上证")
for name, lo, hi in (("升 >+1pp", 1, 99), ("平", -1, 1), ("降 <−1pp", -99, -1)):
    mask = (dm[c2] >= lo) & (dm[c2] < hi)
    if mask.any():
        print(f"    {name}: n={int(mask.sum())}  上证均值 {sh_f12[c2][mask].mean()*100:+.1f}%"
              f" 中位 {sh_f12[c2][mask].median()*100:+.1f}%")
cp = dm.dropna().index.intersection(pmi.shift(-6).dropna().index)
mask = dm[cp] < -1
if mask.any():
    print(f"    M2 降 >1pp → 6 月 PMI {pmi.shift(-6)[cp][mask].mean():.1f} vs "
          f"{pmi.shift(-6)[cp][~mask].mean():.1f}")

# [3] 超额货币（M2−CPI）→ 上证/房价，分期
ex = (m2 - cpi).dropna()
c3 = ex.index.intersection(sh_f12.dropna().index)
print(f"\n[3] 超额货币 M2−CPI（{ex.index[0].date()}+，当前 {ex.iloc[-1]:.1f}pp）→ 此后 12 月上证")
hi = ex > ex.median()
for period, sl in (("全样本", slice(None)), ("2011 前", slice(None, "2010")), ("2011 后", slice("2011", None))):
    e = ex[sl].reindex(c3).dropna()
    if len(e) > 20:
        h = hi.reindex(e.index)
        print(f"    {period}: 高超额 n={int(h.sum())} {sh_f12[e.index][h].mean()*100:+.1f}%"
              f" vs 低超额 {sh_f12[e.index][~h].mean()*100:+.1f}%")
hp = to_m(load("CN_HOUSE_PRICE_1C"))  # 70 城 2011+
hp_f12 = hp.shift(-12) / hp - 1
c3h = ex.index.intersection(hp_f12.dropna().index)
if len(c3h) > 30:
    hh = hi.reindex(c3h)
    print(f"    房价（70 城，n={int(hh.sum())}/{len(c3h)}）: 高超额 {hp_f12[c3h][hh].mean()*100:+.1f}%"
          f" vs 低超额 {hp_f12[c3h][~hh].mean()*100:+.1f}%")

# [4] 社融增速 → 股市/PMI（2015+）
sf = to_m(load("CN_SOCIAL_FINANCING"))
if len(sf) > 60:
    sf_yoy = sf.pct_change(12).mul(100)
    c4 = sf_yoy.dropna().index.intersection(sh_f12.dropna().index)
    if len(c4) > 40:
        q = sf_yoy[c4].median()
        m4 = sf_yoy[c4] > q
        print(f"\n[4] 社融存量同比增速 >中位({q:+.1f}%) → 此后 12 月上证（{c4[0].date()}+，n={len(c4)}）")
        print(f"    高增 {sh_f12[c4][m4].mean()*100:+.1f}%（中位 {sh_f12[c4][m4].median()*100:+.1f}%）"
              f" vs 低增 {sh_f12[c4][~m4].mean()*100:+.1f}%（中位 {sh_f12[c4][~m4].median()*100:+.1f}%）")

# [5] M2 低增期（<8%）的增长状态
c5 = m2.dropna().index.intersection(ip.shift(-6).dropna().index)
low = m2[c5] < 8
if low.any():
    print(f"\n[5] M2 <8%（n={int(low.sum())}）→ 此后 6 月 IP {ip.shift(-6)[c5][low].mean():+.1f}% vs "
          f"其他 {ip.shift(-6)[c5][~low].mean():+.1f}%")

print("\nDONE")


# ===========================================================================
# 27b/27c 修正子检验（运行片段，结论以文档 15.31 为准）：
# - CN_HOUSE_PRICE_1C 本身即同比%（非价格水平）——27.0 初版误当水平算
#   pct_change 得到荒谬输出；27b 直接水平对水平：超额货币同期 ρ=+0.33、
#   领先 12 月 ρ=+0.21，高超额期房价 +7.8% vs 低超额 +3.9%。
# - 房价同比 <0 → 此后 12 月上证中位 −5.2% vs ≥0 +3.6%（n=31，2011+）。
# - CN_SOCIAL_FINANCING 是月度增量（亿元）非存量——27.0 [4] 的
#   pct_change 口径错误；27c 改 TTM 同比：全样本高 +4.0% vs 低 +2.2%
#   （弱），分期 2016-20 高 +8.1% vs 低 −1.6%、2021 后消失
#   （+3.4% vs +2.7%）——诚实否定社融领先性。
# ===========================================================================
