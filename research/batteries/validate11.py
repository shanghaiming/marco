"""长样本检验 11.0 —— v11 曲线形态学 + 信贷脉冲 + 货币数量。
短端斜率 vs 长端倒挂 / 倒挂深度与修复 / 信贷脉冲 / M2 负增长 / 流通速度回归。
"""
import sqlite3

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


def to_q(s: pd.Series) -> pd.Series:
    out = s.groupby(s.index.to_period("Q")).mean()
    out.index = out.index.to_timestamp()
    return out


def hit(rec_f12, hot):
    cc = hot.dropna().index.intersection(rec_f12.dropna().index)
    if not len(cc) or not hot[cc].any():
        return None
    return (rec_f12[cc][hot[cc]] > 0).mean() * 100, int(hot[cc].sum()), cc


print("=" * 72)
print("长样本检验 11.0 —— v11 曲线形态学 + 信贷脉冲 + 货币数量")
print("=" * 72)

rec = to_m(load("USREC"))
rec_f12 = rec.rolling(12).max().shift(-12)

# ---- [1] 短端斜率 2Y-1Y vs 长端 10Y-1Y（月频） ----
gs1, gs10 = to_m(load("GS1")), to_m(load("GS10"))
dgs1, dgs2 = to_m(load("DGS1")), to_m(load("DGS2"))
long_curve = gs10 - gs1                     # 1953+
short_curve = dgs2 - dgs1                   # 1976+
fwd_spread = 2 * short_curve                 # 远期 1y1y − 即期 1y = 2×(y2−y1)

c1 = short_curve.dropna().index.intersection(rec_f12.dropna().index)
sc, lc = short_curve.reindex(c1), long_curve.reindex(c1)
print(f"\n[1] 短端斜率 2Y−1Y <0 vs 长端 10Y−1Y <0（{c1[0].date()}→{c1[-1].date()}）")
for name, ser in (("2Y−1Y", sc), ("10Y−1Y", lc)):
    r = hit(rec_f12, ser < 0)
    print(f"    {name} <0 → 12 月衰退 {r[0]:.0f}% (n={r[1]})", end="")
    other = (rec_f12[c1][(ser >= 0)] > 0).mean() * 100
    print(f" vs 其他 {other:.0f}%")
# 2022-25 大实验：倒挂但远期斜率为正的月份
twenties = c1[(c1 >= "2022-01-01")]
inv_long = (lc[twenties] < 0).sum()
inv_short = (sc[twenties] < 0).sum()
print(f"    2022-01 以来：10Y−1Y 倒挂 {int(inv_long)} 个月 vs 2Y−1Y 倒挂 {int(inv_short)} 个月")
print(f"    当前：10Y−1Y {long_curve.dropna().iloc[-1]:+.2f}pp、2Y−1Y {short_curve.dropna().iloc[-1]:+.2f}pp、远期斜率 {fwd_spread.dropna().iloc[-1]:+.2f}pp")

# ---- [2] 倒挂深度梯度（10Y−1Y，1953+） ----
print(f"\n[2] 倒挂深度梯度（1953+）")
for th in (0.0, -0.5, -1.0, -1.5):
    r = hit(rec_f12, long_curve < th)
    print(f"    <{th:+.1f}pp → {r[0]:.0f}% (n={r[1]})", end="  ")
print()

# ---- [3] 倒挂修复（un-inversion）启动衰退时钟 ----
inv = (long_curve.dropna() < 0).astype(int)
resteepen_months = []
run = 0
prev_inv = 0
for ts, flag in inv.items():
    if flag:
        run += 1
    else:
        if run >= 3 and prev_inv:
            resteepen_months.append(ts)
        run = 0
    prev_inv = flag
print(f"\n[3] 倒挂 ≥3 个月后修复（重新上穿 0）→ 此后 12 月衰退")
hits, tot = 0, 0
for ts in resteepen_months:
    if ts in rec_f12.index and not pd.isna(rec_f12[ts]):
        tot += 1
        hits += int(rec_f12[ts] > 0)
if tot:
    print(f"    {hits}/{tot} = {hits / tot * 100:.0f}%  修复月：{[t.strftime('%Y-%m') for t in resteepen_months]}")

# ---- [4] 银行信贷脉冲：TOTLL 同比 <2% → 12 月衰退（1973+） ----
bl = to_m(load("BANK_LOANS"))
bl_yoy = bl.pct_change(12) * 100
r4 = hit(rec_f12, bl_yoy < 2)
other4 = (rec_f12[bl_yoy.dropna().index.intersection(rec_f12.dropna().index)][bl_yoy.dropna() >= 2] > 0).mean() * 100
print(f"\n[4] 银行贷款同比 <2% → 12 月衰退（{bl_yoy.dropna().index[0].date()}→{bl_yoy.dropna().index[-1].date()}）")
print(f"    命中率 {r4[0]:.0f}% (n={r4[1]}) vs 其他 {other4:.0f}%  当前 {bl_yoy.dropna().iloc[-1]:+.1f}%")
r4b = hit(rec_f12, bl_yoy < 0)
if r4b:
    print(f"    <0%: {r4b[0]:.0f}% (n={r4b[1]})")

# ---- [5] M2 同比 <0 → 此后 24 月衰退（1959+） ----
m2 = to_m(load("M2"))
m2_yoy = m2.pct_change(12) * 100
rec_f24 = rec.rolling(24).max().shift(-24)
c5 = m2_yoy.dropna().index.intersection(rec_f24.dropna().index)
hot5 = m2_yoy[c5] < 0
print(f"\n[5] M2 同比 <0 → 此后 24 月衰退（{c5[0].date()}→{c5[-1].date()}）")
if hot5.any():
    print(f"    命中率 {(rec_f24[c5][hot5]>0).mean()*100:.0f}% (n={int(hot5.sum())}) "
          f"vs 其他 {(rec_f24[c5][~hot5]>0).mean()*100:.0f}%  当前 {m2_yoy.dropna().iloc[-1]:+.1f}%")
    print(f"    负增长月份：{[t.strftime('%Y-%m') for t in m2_yoy[c5][hot5].index[:6]]}…")
else:
    print(f"    样本内无负增长月份  当前 {m2_yoy.dropna().iloc[-1]:+.1f}%")

# ---- [6] M2 流通速度回归：从 10y 低点回升 >0.15 → 4 季后核心 CPI（1959+） ----
m2v = to_q(load("M2_VELOCITY"))
core = to_m(load("CPILFESL"))
core_q = to_q(core)
core_q_f4 = core_q.shift(-4) / core_q - 1
v_rise = m2v - m2v.rolling(40).min()
hot6 = v_rise > 0.15
c6 = hot6.dropna().index.intersection(core_q_f4.dropna().index)
print(f"\n[6] M2V 较 10y 低点回升 >0.15 → 此后 4 季核心 CPI（{c6[0].date()}→{c6[-1].date()}）")
if len(c6) and hot6[c6].any():
    a = core_q_f4[c6][hot6[c6]].mean() * 100
    b = core_q_f4[c6][~hot6[c6]].mean() * 100
    print(f"    核心CPI 4Q {a:+.1f}% vs 其他 {b:+.1f}% (n={int(hot6[c6].sum())})  当前 V 回升 {v_rise.dropna().iloc[-1]:+.2f}")
# M2V 低点反弹与衰退
r6 = hit(rec_f12, to_m(v_rise) > 0.15)
if r6:
    print(f"    （对照）V 回升期 12 月衰退 {r6[0]:.0f}% (n={r6[1]})")

print("\nDONE")
