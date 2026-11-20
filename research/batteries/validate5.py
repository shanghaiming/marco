"""长样本检验 5.0 —— v5 因子传导链：财政脉冲/房价/订单。"""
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


def to_q(s: pd.Series) -> pd.Series:
    out = s.groupby(s.index.to_period("Q")).mean()
    out.index = out.index.to_timestamp()
    return out


print("=" * 72)
print("长样本检验 5.0 —— v5 因子传导链：财政脉冲 / 房价 / 资本品订单")
print("=" * 72)

rec = to_m(load("USREC"))
rec_f12 = rec.rolling(12).max().shift(-12)

# [1] 联邦利息负担 12 个月抬升 → 此后 3 年 GDP 增速（财政挤出检验，1947+）
ib = to_q(load("INTEREST_BURDEN"))
gdp = to_q(load("GDPC1"))
gdp_f3y = (gdp.shift(-12) / gdp - 1) / 3 * 100  # 年化
ib_rise = ib.diff(4)
c1 = ib_rise.dropna().index.intersection(gdp_f3y.dropna().index)
hi1 = ib_rise[c1] > ib_rise[c1].rolling(80, min_periods=40).quantile(0.8)
print(f"\n[1] 利息负担 4Q 抬升进入前20% → 此后3年年化GDP（{c1[0].date()}→{c1[-1].date()}）")
print(f"    高抬升期 GDP 年化 {gdp_f3y[c1][hi1].mean():.2f}% (n={int(hi1.sum())}) "
      f"vs 其他 {gdp_f3y[c1][~hi1].mean():.2f}%  当前负担 {ib.dropna().iloc[-1]:.2f}%"
      f"（历史峰值 {ib.max():.2f}% @ {ib.idxmax().strftime('%Y-%m')}）")

# [2] 联邦总收入同比 → 12 个月衰退（1947+，税基=最诚实的实时流量）
rct = to_q(load("FED_RECEIPTS")).pct_change(4) * 100
hot2 = rct < 0
c2 = hot2.dropna().index.intersection(rec_f12.dropna().index)
# 注意 rec_f12 是月频 → 转 Q 用季度内任一月
rec_q = rec_f12.groupby(rec_f12.index.to_period("Q")).max()
rec_q.index = rec_q.index.to_timestamp()
c2 = hot2.dropna().index.intersection(rec_q.dropna().index)
print(f"\n[2] 联邦收入同比<0 → 此后12个月衰退（{c2[0].date()}→{c2[-1].date()}）")
print(f"    负增长命中率 {(rec_q[c2][hot2[c2]]>0).mean()*100:.0f}% (n={int(hot2[c2].sum())}) "
      f"vs 正增长 {(rec_q[c2][~hot2[c2]]>0).mean()*100:.0f}%  当前 {rct.dropna().iloc[-1]:+.1f}%")
# 扫阈值
for th in [-5, -2, 0]:
    h = rct < th
    cc = h.dropna().index.intersection(rec_q.dropna().index)
    print(f"    阈值<{th}%: {(rec_q[cc][h[cc]]>0).mean()*100:.0f}% (n={int(h[cc].sum())}) vs {(rec_q[cc][~h[cc]]>0).mean()*100:.0f}%")

# [3] 赤字/GDP 4 个季度走阔 → 此后 12 个月衰退（自动稳定器=同步还是领先？1947+）
dfc = to_q(load("FED_DEFICIT"))  # B$ SAAR (Q)
gdp_q = to_q(load("GDP"))
dg = dfc / gdp_q * 100
dg_rise = dg.diff(4) > 0.3
rec_q3 = rec_f12.groupby(rec_f12.index.to_period("Q")).max()
rec_q3.index = rec_q3.index.to_timestamp()
c3 = dg_rise.dropna().index.intersection(rec_q3.dropna().index)
print(f"\n[3] 赤字/GDP 4个季度走阔>0.3pp → 此后12个月衰退（{c3[0].date()}→{c3[-1].date()}）")
print(f"    命中率 {(rec_q3[c3][dg_rise[c3]]>0).mean()*100:.0f}% (n={int(dg_rise[c3].sum())}) "
      f"vs 其他 {(rec_q3[c3][~dg_rise[c3]]>0).mean()*100:.0f}%  当前赤字/GDP {dg.dropna().iloc[-1]:.1f}%")

# [4] Case-Shiller 房价同比 → 此后 12 个月衰退（1976+）
hp = to_m(load("CS_HPI")).pct_change(12) * 100
hot4 = hp < 0
c4 = hot4.dropna().index.intersection(rec_f12.dropna().index)
print(f"\n[4] 全国房价同比<0 → 此后12个月衰退（{c4[0].date()}→{c4[-1].date()}）")
print(f"    负房价命中率 {(rec_f12[c4][hot4[c4]]>0).mean()*100:.0f}% (n={int(hot4[c4].sum())}) "
      f"vs 正房价 {(rec_f12[c4][~hot4[c4]]>0).mean()*100:.0f}%  当前 {hp.dropna().iloc[-1]:+.1f}%")

# [5] 房价同比 → 实际 PCE 同比（财富效应，最优滞后扫描，1976+）
pce = to_m(load("REAL_PCE")).pct_change(12) * 100
best5 = None
for lag in range(0, 25, 3):
    a = hp.shift(lag)
    cc = a.dropna().index.intersection(pce.dropna().index)
    rr = np.corrcoef(a[cc], pce[cc])[0, 1]
    if best5 is None or abs(rr) > abs(best5[1]):
        best5 = (lag, rr)
print(f"\n[5] 房价同比 → 实际PCE同比：最优领先 {best5[0]} 个月 r={best5[1]:+.2f}")

# [6] 耐用品订单同比 → 衰退 + 对工业产出的领先（1959+）
dgo = to_m(load("DURABLE_ORDERS")).pct_change(12) * 100
hot6 = dgo < 0
c6 = hot6.dropna().index.intersection(rec_f12.dropna().index)
print(f"\n[6] 耐用品订单同比<0 → 此后12个月衰退（{c6[0].date()}→{c6[-1].date()}）")
print(f"    命中率 {(rec_f12[c6][hot6[c6]]>0).mean()*100:.0f}% (n={int(hot6[c6].sum())}) "
      f"vs 其他 {(rec_f12[c6][~hot6[c6]]>0).mean()*100:.0f}%  当前 {dgo.dropna().iloc[-1]:+.1f}%")
ip = to_m(load("INDPRO")).pct_change(12) * 100
best6 = None
for lag in range(0, 13, 2):
    a = dgo.shift(lag)
    cc = a.dropna().index.intersection(ip.dropna().index)
    rr = np.corrcoef(a[cc], ip[cc])[0, 1]
    if best6 is None or abs(rr) > abs(best6[1]):
        best6 = (lag, rr)
print(f"    订单同比 → 工业产出同比：最优领先 {best6[0]} 个月 r={best6[1]:+.2f}")

# [7] 耐用品消费对政策利率的弹性（1959+）：FF 12m 变动 → 此后 PCEDG 同比
ff = to_m(load("FEDFUNDS"))
ff_d12 = ff.diff(12)
pce_d = to_m(load("DURABLES_PCE")).pct_change(12) * 100
best7 = None
for lag in range(0, 25, 3):
    a = ff_d12.shift(lag)
    cc = a.dropna().index.intersection(pce_d.dropna().index)
    rr = np.corrcoef(a[cc], pce_d[cc])[0, 1]
    if best7 is None or abs(rr) > abs(best7[1]):
        best7 = (lag, rr)
c7 = ff_d12.dropna().index.intersection(pce_d.dropna().index)
tighten = ff_d12[c7] > 1
print(f"\n[7] FF 12个月+100bp → 耐用品消费同比（{c7[0].date()}→{c7[-1].date()}）")
print(f"    加息期后均值 {pce_d[c7][tighten].mean():+.2f}% (n={int(tighten.sum())}) "
      f"vs 其他 {pce_d[c7][~tighten].mean():+.2f}%  最优滞后 {best7[0]} 月 r={best7[1]:+.2f}")

# [8] 利息负担 × 平均利率 × 债务：财政螺旋当期读数（描述性）
avg_rate = to_q(load("US_DEBT_AVG_RATE"))
debt = to_q(load("US_DEBT_TOTAL"))
print(f"\n[8] 财政螺旋读数（{ib.dropna().index[-1].strftime('%Y-%m')}）")
debt_gdp = to_q(load("US_DEBT_GDP"))
print(f"    利息负担 {ib.dropna().iloc[-1]:.2f}%  平均利率 {avg_rate.dropna().iloc[-1]:.2f}%"
      f"  债务/GDP {debt_gdp.dropna().iloc[-1]:.0f}%")
# 利息负担对平均利率的敏感度：利率+100bp → 负担+?（回归斜率，近 20 年）
cc8 = avg_rate.dropna().index.intersection(ib.dropna().index)
slope = np.polyfit(avg_rate[cc8], ib[cc8], 1)[0]
print(f"    1947+ 回归：平均利率+1pp ≈ 利息负担 {slope:+.2f}pp（存量久期效应下实际弹性更高）")

print("\nDONE")
