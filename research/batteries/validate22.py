"""检验 22.0 —— v22 中国资金活化度族（M1−M2 剪刀差）。
剪刀差 = M1 同比 − M2 同比。深冻 <−5 → 此后 6/12 月上证/PMI/IP。
注意 M1 口径 2025-01 改基（含个人活期）→ 检测断点并诚实处理。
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
    out = s.groupby(s.index.to_period("M")).last()
    out.index = out.index.to_timestamp()
    return out


print("=" * 72)
print("长样本检验 22.0 —— v22 中国资金活化度族（M1−M2 剪刀差）")
print("=" * 72)

m1 = to_m(load("CN_M1_YOY"))
m2 = to_m(load("CN_M2_YOY"))
sh = to_m(load("CN_SHCOMP"))
pmi = to_m(load("CN_PMI_MANUFACTURING"))
ip = load("CN_IP_YOY")
ip = ip.groupby(ip.index.to_period("M")).mean()
ip.index = ip.index.to_timestamp()

# [0] M1 口径断点检测（2025-01 改基）
print("\n[0] M1 同比 2024-10 → 2025-06 逐月（口径断点检测）")
print(m1.loc["2024-10":"2025-06"].round(1).to_string())
jump = m1.asof(pd.Timestamp("2025-02-01")) - m1.asof(pd.Timestamp("2024-12-01"))
print(f"    2024-12 → 2025-02 跳变 {jump:+.1f}pp")

scissors = (m1 - m2).dropna()
print(f"\n[0b] 剪刀差区间 {scissors.index[0].date()} → {scissors.index[-1].date()}，n={len(scissors)}，"
      f"当前 {scissors.iloc[-1]:+.1f}pp（{scissors.index[-1].date()}）")

sh_f6 = sh.shift(-6) / sh - 1
sh_f12 = sh.shift(-12) / sh - 1
pmi_f6 = pmi.shift(-6)
ip_f6 = ip.shift(-6)

# [1] 剪刀差梯度 → 此后 6/12 月上证
print("\n[1] 剪刀差分档 → 此后 6/12 月上证回报（2008+）")
bins = [(-99, -5, "深冻 <−5"), (-5, 0, "负区 −5~0"), (0, 99, "正区 >0")]
for lo, hi, name in bins:
    h = (scissors > lo) & (scissors <= hi)
    for label, fwd in (("6 月", sh_f6), ("12 月", sh_f12)):
        c = h.dropna().index.intersection(fwd.dropna().index)
        if h[c].any():
            r = fwd[c][h[c]]
            print(f"    {name:10s} → {label}: 上证均值 {r.mean()*100:+6.1f}% 中位 {r.median()*100:+6.1f}% (n={len(r)})")

# [2] M1 失速 <5% → 此后 6/12 月上证
print("\n[2] M1 同比 <5% 失速 → 此后 6/12 月上证 vs 其他（2008+）")
h2 = m1.dropna() < 5
for label, fwd in (("6 月", sh_f6), ("12 月", sh_f12)):
    c = h2.dropna().index.intersection(fwd.dropna().index)
    print(f"    {label}: 失速 {fwd[c][h2[c]].mean()*100:+.1f}% (n={int(h2[c].sum())}) vs 其他 {fwd[c][~h2[c]].mean()*100:+.1f}%")

# [3] 剪刀差 3m 改善（自深冻回升 = 资金活化拐点）→ 此后 6 月上证
sc3 = scissors.diff(3)
recover = (scissors.shift(3) < -5) & (sc3 > 2)
print("\n[3] 深冻后 3m 回升 >2pp（活化拐点）→ 此后 6 月上证/PMI")
c3 = recover.dropna().index.intersection(sh_f6.dropna().index)
if recover[c3].any():
    print(f"    上证 6 月 {sh_f6[c3][recover[c3]].mean()*100:+.1f}% (n={int(recover[c3].sum())}) vs 其他 {sh_f6[c3][~recover[c3]].mean()*100:+.1f}%")
c3p = recover.dropna().index.intersection(pmi_f6.dropna().index)
if recover[c3p].any():
    print(f"    PMI 6 月后 {pmi_f6[c3p][recover[c3p]].mean():.1f} vs {pmi_f6[c3p][~recover[c3p]].mean():.1f}")

# [4] 剪刀差 → 此后 6 月 PMI / IP（增长渠道）
print("\n[4] 剪刀差分档 → 此后 6 月 PMI / IP 同比")
for lo, hi, name in bins:
    h = (scissors > lo) & (scissors <= hi)
    cp = h.dropna().index.intersection(pmi_f6.dropna().index)
    ci = h.dropna().index.intersection(ip_f6.dropna().index)
    parts = []
    if h[cp].any():
        parts.append(f"PMI {pmi_f6[cp][h[cp]].mean():.1f} (n={int(h[cp].sum())}) vs {pmi_f6[cp][~h[cp]].mean():.1f}")
    if h[ci].any():
        parts.append(f"IP {ip_f6[ci][h[ci]].mean():.1f}% (n={int(h[ci].sum())}) vs {ip_f6[ci][~h[ci]].mean():.1f}%")
    if parts:
        print(f"    {name:10s} → " + " | ".join(parts))

# [5] 剪刀差极值年份标注
print("\n[5] 剪刀差最深 5 个月与最深 5 个回升月")
print(scissors.nsmallest(5).round(1).to_string())
print(scissors.nlargest(5).round(1).to_string())

print("\nDONE")
