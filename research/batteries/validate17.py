"""长样本检验 17.0 —— v17 记分卡元验证。
用 9 条长史规则无前视复算「红数」，回测合成衰退命中率与各衰退前的提前量。
规则定义与 engine._scorecard 完全一致。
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
print("长样本检验 17.0 —— v17 记分卡元验证（9 条长史规则合成回测）")
print("=" * 72)

rec = to_m(load("USREC"))
rec_f12 = rec.rolling(12).max().shift(-12)

curve = to_m(load("US_2Y10Y_SPREAD"))
qs = to_m(load("QUALITY_SPREAD"))
core = to_m(load("CPILFESL"))
mich = to_m(load("MICH_INFL_1Y"))
hours = to_m(load("MFG_WEEKLY_HOURS"))
ahe = to_m(load("AHE"))
cpi = to_m(load("CPIAUCSL"))
mort = to_m(load("MORTGAGE30"))
dl = to_m(load("CC_DELINQ"))
ism = to_m(load("US_ISM_PMI"))

r_curve = (curve < 0).astype(float)
r_qs = (qs > 0.55).astype(float)
r_core = (core.pct_change(12) * 100 > 3.0).astype(float)
r_mich = (mich > 4.5).astype(float)
r_hours = (hours < 40).astype(float)
r_rwage = ((ahe.pct_change(12) - cpi.pct_change(12)) * 100 < 0).astype(float)
d12 = mort - mort.shift(12)
r_mort = (d12 > 1).astype(float)
rise36 = dl - dl.rolling(36).min()
r_dl = (rise36 > 0.5).astype(float)
r_ism = (ism < 45).astype(float)

rules = {
    "curve_2s10s": r_curve, "quality_spread": r_qs, "core_cpi": r_core,
    "infl_expectations": r_mich, "mfg_hours": r_hours, "real_wage": r_rwage,
    "mortgage_shock": r_mort, "cc_delinq_rise": r_dl, "us_ism": r_ism,
}
frame = pd.DataFrame(rules).dropna(how="all")
red = frame.sum(axis=1)  # NaN 规则不计分（分母=可用规则数）

# 公共样本：rec_f12 有效且至少 8/9 规则可用
avail = frame.notna().sum(axis=1)
ok = red.dropna().index.intersection(rec_f12.dropna().index)
ok = ok[(avail[ok] >= 8)]
print(f"\n公共样本：{ok[0].date()}→{ok[-1].date()}（{len(ok)} 月，≥8/9 规则可用）")

print(f"\n[1] 红数梯度 → 12 月内衰退")
for k in range(6):
    m = red[ok] == k
    if m.sum() >= 5:
        print(f"    红数 {k}: {(rec_f12[ok][m]>0).mean()*100:.0f}% (n={int(m.sum())})")
m5 = red[ok] >= 5
if m5.sum():
    print(f"    红数 ≥5: {(rec_f12[ok][m5]>0).mean()*100:.0f}% (n={int(m5.sum())})")
for k in (6, 7):
    m = red[ok] == k
    if m.sum() >= 3:
        print(f"    红数 {k}: {(rec_f12[ok][m]>0).mean()*100:.0f}% (n={int(m.sum())})")
print(f"    基准（全样本）: {(rec_f12[ok]>0).mean()*100:.0f}%")

print(f"\n[2] 阈值敏感性：红数 ≥N → 12 月衰退")
for n in (2, 3, 4):
    m = red[ok] >= n
    if m.sum():
        print(f"    ≥{n}: {(rec_f12[ok][m]>0).mean()*100:.0f}% (n={int(m.sum())}) vs 其他 {(rec_f12[ok][~m]>0).mean()*100:.0f}%")

# [3] 各衰退前的提前量：衰退起点前 12 个月内红数峰值/首次 ≥3
peaks = rec.diff()
starts = peaks[(peaks == 1)].index
print(f"\n[3] 衰退起点前的红数（提前量）")
for st in starts:
    if st < ok[0]:
        continue
    win = ok[(ok >= st - pd.DateOffset(months=18)) & (ok < st)]
    if not len(win):
        continue
    rr = red[win]
    hit3 = rr[rr >= 3]
    lead = f"首次≥3 提前 {(st - hit3.index[0]).days // 30} 月" if len(hit3) else "未达 3"
    print(f"    {st.date()}: 衰退前 18 月红数峰值 {int(rr.max())}（{lead}）")

# [4] 当前读数（对齐 2026-10，与 live 记分卡同月）
cur = pd.Timestamp("2026-10-01")
active = [k for k in rules if k in frame.columns and frame.loc[cur, k] == 1]
print(f"\n[4] 当前（{cur.date()}）长史子集红数 {int(frame.loc[cur].sum())}/9：{active}")

# [5] 单规则边际贡献（有该规则 vs 无：条件衰退率差）
print(f"\n[5] 单规则条件衰退率（触发月 vs 未触发月）")
for k, s in rules.items():
    mm = s.dropna().index.intersection(rec_f12.dropna().index)
    if len(mm) and s[mm].any():
        t = (rec_f12[mm][s[mm] > 0] > 0).mean() * 100
        u = (rec_f12[mm][s[mm] == 0] > 0).mean() * 100
        print(f"    {k:20s} {t:.0f}% vs {u:.0f}% (n={int((s[mm]>0).sum())})")

print("\nDONE")
