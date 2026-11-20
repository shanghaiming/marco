"""长样本检验 25.0 —— v25 美国货币量族（M2）。
M2 同比分档 → 衰退/核心 CPI 长传导；货币数量论的分期检验；
实际 M2；速度验证。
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
print("长样本检验 25.0 —— v25 美国货币量族（M2）")
print("=" * 72)

rec = to_m(load("USREC"))
rec_f12 = rec.rolling(12).max().shift(-12)
m2 = to_m(load("M2"))            # 1959-01+
vel = load("M2_VELOCITY")        # 季度
vel_q = vel.groupby(vel.index.to_period("Q")).last()
vel_q.index = vel_q.index.to_timestamp()
core = to_m(load("CPILFESL"))
cpi = to_m(load("CPIAUCSL"))
ip = to_m(load("INDPRO"))

m2yoy = (m2 / m2.shift(12) - 1) * 100
core24 = (core.shift(-24) / core - 1) * 100
core12 = (core.shift(-12) / core - 1) * 100
print(f"\n[0] M2 {m2.index[0].date()}+ n={len(m2)}；当前 yoy {m2yoy.iloc[-1]:+.1f}%（{m2yoy.index[-1].date()}）")
print(f"    历史负增长月数 {int((m2yoy < 0).sum())}：{[d.date() for d in m2yoy[m2yoy < 0].index][:20]}")

# [1] M2 同比分档 → 12 月衰退
print("\n[1] M2 同比分档 → 此后 12 月衰退（1959+）")
for lo, hi, name in ((-99, 0, "负增长"), (0, 3, "0~3%"), (3, 6, "3~6%"), (6, 10, "6~10%"), (10, 99, ">10% 过热")):
    h = (m2yoy > lo) & (m2yoy <= hi)
    c = h.dropna().index.intersection(rec_f12.dropna().index)
    if h[c].any():
        print(f"    {name:9s}: 衰退 {(rec_f12[c][h[c]]>0).mean()*100:3.0f}% (n={int(h[c].sum()):3d})")

# [2] M2 → 24 月核心 CPI（货币数量论长传导）分期
print("\n[2] M2 同比 → 此后 24 月核心 CPI 同比（分期：数量论是否失效）")
for a, b in (("1959", "1985-12"), ("1986", "2019-12"), ("2020", "2026-12")):
    sub = pd.DataFrame({"m": m2yoy, "c": core24}).loc[a:b].dropna()
    if len(sub) > 24:
        rho = sub["m"].corr(sub["c"])
        print(f"    {a}~{b}: ρ={rho:+.2f} (n={len(sub)})，M2>10% 时核心 CPI 均值 "
              f"{sub[sub['m']>10]['c'].mean():.1f}% vs 其他 {sub[sub['m']<=10]['c'].mean():.1f}%")

# [3] M2 骤降：12m 变化 < −5pp → 12 月衰退/SPX
d12 = m2yoy - m2yoy.shift(12)
h3 = d12 < -5
c3 = h3.dropna().index.intersection(rec_f12.dropna().index)
print(f"\n[3] M2 增速 12m 骤降 >5pp → 此后 12 月衰退")
if h3[c3].any():
    print(f"    触发 {(rec_f12[c3][h3[c3]]>0).mean()*100:.0f}% (n={int(h3[c3].sum())}) vs 其他 {(rec_f12[c3][~h3[c3]]>0).mean()*100:.0f}%")
    print(f"    触发月：{[d.date() for d in h3[c3][h3[c3]].index]}")

# [4] 实际 M2（M2/CPI）同比 → 12 月衰退 / IP
rm2 = (m2 / cpi)
rm2yoy = (rm2 / rm2.shift(12) - 1) * 100
print(f"\n[4] 实际 M2 同比 <0 → 此后 12 月衰退；当前 {rm2yoy.iloc[-1]:+.1f}%")
h4 = rm2yoy < 0
c4 = h4.dropna().index.intersection(rec_f12.dropna().index)
if h4[c4].any():
    print(f"    触发 {(rec_f12[c4][h4[c4]]>0).mean()*100:.0f}% (n={int(h4[c4].sum())}) vs 其他 {(rec_f12[c4][~h4[c4]]>0).mean()*100:.0f}%")

# [5] 速度：V 低 → 通胀传导弱；V 谷底回升 → 通胀风险
vel_yoy = (vel_q / vel_q.shift(4) - 1) * 100
print(f"\n[5] M2 速度（季度）当前 {vel_q.iloc[-1]:.2f}（{vel_q.index[-1].date()}），4q 变化 {vel_yoy.iloc[-1]:+.1f}%")
print(f"    历史区间 {vel_q.min():.2f}~{vel_q.max():.2f}，1997 后趋势 {vel_q.loc['1997':].iloc[0]:.2f} → {vel_q.loc['1997':].iloc[-1]:.2f}")

print("\nDONE")
