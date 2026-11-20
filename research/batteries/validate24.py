"""长样本检验 24.0 —— v24 元验证 2.0。
v17 的 9 条长史口径 → 扩展为 12 条（加 sahm / credit_momentum / long_end_inversion），
并对照 core_cpi 剔除版（8 条），选优后重校 headline 档位。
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
unrate = to_m(load("UNRATE"))
baa = to_m(load("BAA_SPREAD"))
sp3010 = to_m(load("US_30Y10Y_SPREAD"))

base9 = {
    "curve_2s10s": (curve < 0).astype(float),
    "quality_spread": (qs > 0.55).astype(float),
    "core_cpi": (core.pct_change(12) * 100 > 3.0).astype(float),
    "infl_expectations": (mich > 4.5).astype(float),
    "mfg_hours": (hours < 40).astype(float),
    "real_wage": ((ahe.pct_change(12) - cpi.pct_change(12)) * 100 < 0).astype(float),
    "mortgage_shock": ((mort - mort.shift(12)) > 1).astype(float),
    "cc_delinq_rise": ((dl - dl.rolling(36).min()) > 0.5).astype(float),
    "us_ism": (ism < 45).astype(float),
}
# v19/v23/v20 新增长史规则（与引擎定义一致）
u3 = unrate.rolling(3).mean()
sahm = u3 - u3.rolling(12).min()
extra3 = {
    "sahm": (sahm >= 0.5).astype(float),
    "credit_momentum": ((baa - baa.shift(12)) > 0.75).astype(float),
    "long_end_inversion": (sp3010 < 0).astype(float),
}

def panel(rules: dict, min_avail: int, tag: str):
    frame = pd.DataFrame(rules).dropna(how="all")
    red = frame.sum(axis=1)
    avail = frame.notna().sum(axis=1)
    ok = red.dropna().index.intersection(rec_f12.dropna().index)
    ok = ok[(avail[ok] >= min_avail)]
    print(f"\n== {tag}（{len(rules)} 条，≥{min_avail} 可用）{ok[0].date()}→{ok[-1].date()} {len(ok)} 月，基准 {(rec_f12[ok]>0).mean()*100:.0f}% ==")
    for n in (2, 3, 4, 5, 6, 7, 8):
        m = red[ok] >= n
        if m.sum() >= 8:
            print(f"    ≥{n}: {(rec_f12[ok][m]>0).mean()*100:3.0f}% (n={int(m.sum()):3d}) vs 其他 {(rec_f12[ok][~m]>0).mean()*100:.0f}%")
    return frame, red, ok

f9, r9, ok9 = panel(base9, 8, "A 9 条（v17 原版）")
f8, r8, ok8 = panel({k: v for k, v in base9.items() if k != "core_cpi"}, 7, "B 8 条（剔 core_cpi）")
f12, r12, ok12 = panel(base9 | extra3, 10, "C 12 条（+sahm/credit/长端倒挂）")

# 衰退前提前量（12 条面板）
peaks = rec.diff()
starts = peaks[peaks == 1].index
print(f"\n== 12 条面板：衰退起点前 18 月红数峰值与首达 ≥{4} 提前量 ==")
for st in starts:
    if st < ok12[0]:
        continue
    win = ok12[(ok12 >= st - pd.DateOffset(months=18)) & (ok12 < st)]
    if not len(win):
        continue
    rr = r12[win]
    hit = rr[rr >= 4]
    lead = f"首次≥4 提前 {(st - hit.index[0]).days // 30} 月" if len(hit) else "未达 4"
    print(f"    {st.date()}: 峰值 {int(rr.max())}（{lead}）")

# 当前读数（12 条 vs 9 条）
cur = pd.Timestamp("2026-10-01")
for tag, f in (("9 条", f9), ("12 条", f12)):
    if cur in f.index:
        act = [k for k in f.columns if f.loc[cur, k] == 1]
        print(f"当前 {tag} 红数 {int(f.loc[cur].sum())}: {act}")

print("\nDONE")
