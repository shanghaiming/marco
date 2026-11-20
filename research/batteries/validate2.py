"""长样本检验 2.0 —— dev.db 直查，覆盖 1950s/1962/1919 起的所有可得样本。

与 10 年窗口版(2026-11 一期)对照：哪些结论存活、哪些翻转。
"""
import sqlite3
import math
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
    s = pd.Series(df["v"].values, index=idx)
    return s.dropna()


def yoy(s: pd.Series, months: int = 12) -> pd.Series:
    return s / s.shift(months) - 1.0


def fwd(s: pd.Series, months: int) -> pd.Series:
    return s.shift(-months) / s - 1.0


print("=" * 72)
print("长样本检验 2.0")
print("=" * 72)

# 1) 倒挂 → NBER 衰退（GS10-GS1 月频 1953+，DGS10-DGS3MO 日频 1981+）
gs10, gs1 = load("GS10"), load("GS1")
curve_m = (gs10 - gs1).dropna()
rec = load("USREC")
curve_m.index = curve_m.index.to_period("M").to_timestamp()
rec_m = rec.copy(); rec_m.index = rec_m.index.to_period("M").to_timestamp()
rec18 = rec_m.rolling(18).max().shift(-18)  # 未来18个月内是否进入衰退

inv = curve_m < 0
# 逐段倒挂事件
events, in_inv = [], False
for dt, flag in inv.items():
    if flag and not in_inv:
        start, in_inv = dt, True
    elif not flag and in_inv:
        events.append((start, dt)); in_inv = False
if in_inv:
    events.append((start, inv.index[-1]))
print(f"\n[1] 倒挂→衰退（月频 {curve_m.index[0].date()}→{curve_m.index[-1].date()}，{len(curve_m)} 月）")
hits, leads = [], []
for st, en in events:
    window = rec18.loc[st:en]
    hit = 1.0 if (window > 0).any() else 0.0
    # 首次进入衰退的时间（若命中）
    rec_after = rec_m.loc[st:].eq(1)
    first_rec = rec_after[rec_after].index.min() if rec_after.any() else None
    lead = (first_rec - st).days / 30.44 if first_rec is not None else None
    hits.append(hit); leads.append(lead)
    print(f"    倒挂 {st.date()}~{en.date()}  → 18个月内衰退: {'是' if hit else '否'}"
          + (f"（领先 {lead:.0f} 个月）" if lead else "（无衰退跟随）"))
n_hit = sum(hits)
print(f"    命中率 {n_hit}/{len(hits)} = {n_hit/len(hits)*100:.0f}%，"
      f"平均领先 {np.mean([l for l in leads if l is not None]):.0f} 个月（仅命中段）")

# 2) VIX 高分位 → 前瞻收益（1990+，36 年）
vix = load("VIX").dropna()
gspc = load("US_SPX").dropna()
if len(gspc) < 5000:  # SPY 拼接候选
    spy = load("SPY").dropna()
    if len(spy) > len(gspc):
        gspc = spy  # SPY 收益与 SPX 几乎一致，前瞻收益尺度可比（百分比）
gspc_d = gspc.reindex(gspc.index)
fwd20 = gspc_d.shift(-20) / gspc_d - 1
fwd60 = gspc_d.shift(-60) / gspc_d - 1
pct = vix.rolling(756, min_periods=120).rank(pct=True)
common = pct.dropna().index.intersection(fwd20.dropna().index)
pct_c, f20_c, f60_c = pct[common], fwd20[common], fwd60[common]
q = pct_c.quantile([0.2, 0.8])
lo = f20_c[pct_c <= q.loc[0.2]]; hi = f20_c[pct_c >= q.loc[0.8]]
print(f"\n[2] VIX 分位→前瞻（{vix.index[0].date()}→{vix.index[-1].date()}，n={len(pct_c)}）")
print(f"    低分位(≤20%): fwd20 均值 {lo.mean()*100:+.2f}%/胜率 {(lo>0).mean()*100:.0f}%")
print(f"    高分位(≥80%): fwd20 均值 {hi.mean()*100:+.2f}%/胜率 {(hi>0).mean()*100:.0f}%")
print(f"    高分位 fwd60 均值 {f60_c[pct_c>=q.loc[0.8]].mean()*100:+.2f}%")

# 3) 加息周期 → 衰退（FEDFUNDS 1954+）
ff = load("FEDFUNDS").dropna()
ff.index = ff.index.to_period("M").to_timestamp()
rec_m2 = rec_m
peaks = []
for i in range(6, len(ff) - 1):
    window = ff.iloc[i - 6 : i + 1]
    if ff.iloc[i] == window.max() and ff.iloc[i] - ff.iloc[i - 18 : i + 1].min() > 1.5:
        # 局部峰：18 个月内升幅 >150bp 且此后回落
        if ff.iloc[i + 1 : i + 13].min() < ff.iloc[i] - 0.5:
            if not peaks or (ff.index[i] - peaks[-1]).days > 365:
                peaks.append(ff.index[i])
print(f"\n[3] 加息周期顶→衰退（{ff.index[0].date()}→{ff.index[-1].date()}）")
hit3 = []
for p in peaks:
    fut = rec_m2.loc[p : p + pd.DateOffset(months=18)]
    h = 1.0 if (fut > 0).any() else 0.0
    hit3.append(h)
    print(f"    政策利率峰 {p.date()} ({ff.loc[p]:.2f}%) → 18个月衰退: {'是' if h else '否'}")
if hit3:
    print(f"    命中率 {sum(hit3)}/{len(hit3)} = {sum(hit3)/len(hit3)*100:.0f}%")

# 4) 债务/GDP（1966+）
dg = load("US_DEBT_GDP").dropna()
dg.index = dg.index.to_period("Q").to_timestamp()
gdp_r = load("GDPC1").dropna()
gdp_r.index = gdp_r.index.to_period("Q").to_timestamp()
g3 = (gdp_r / gdp_r.shift(12) - 1)  # 3年实际增长
dg_lag = dg.shift(4)  # 债务率滞后4季度避免同期相关
common4 = dg_lag.dropna().index.intersection(g3.dropna().index)
x, y = dg_lag[common4], g3[common4]
r = np.corrcoef(x, y)[0, 1]
hi_debt = x > x.quantile(0.75)
print(f"\n[4] 债务/GDP→随后3年实际增长（{common4[0].date()}→{common4[-1].date()}）")
print(f"    同期相关 r={r:+.2f}")
print(f"    债务率最高四分位后 3 年增长均值 {y[hi_debt].mean()*100:.1f}% vs 其余 {y[~hi_debt].mean()*100:.1f}%")
ie = load("US_INT_EXPENSE").dropna()
ie.index = ie.index.to_period("Q").to_timestamp()
print(f"    利息支出/GDP：{ie.index[0].date()} {ie.iloc[0]:.2f}% → 最新 {ie.iloc[-1]:.2f}%（峰值 {ie.max():.2f}% @ {ie.idxmax().date()}）")

# 5) M2 → 通胀（1959+）
m2 = load("M2").dropna()
cpi = load("CPIAUCSL").dropna()
m2y = yoy(m2)
cpiy = yoy(cpi)
best = None
for lag in range(0, 37, 3):
    a = m2y.shift(lag)
    common5 = a.dropna().index.intersection(cpiy.dropna().index)
    if len(common5) < 100:
        continue
    rr = np.corrcoef(a[common5], cpiy[common5])[0, 1]
    if best is None or abs(rr) > abs(best[1]):
        best = (lag, rr)
    if lag % 12 == 0:
        print(f"    M2同比领先 {lag:2d} 个月: r={rr:+.2f}" if lag == 0 else f"    M2同比领先 {lag:2d} 个月: r={rr:+.2f}")
print(f"\n[5] M2→CPI（{m2.index[0].date()}→{m2.index[-1].date()}）最优领先 {best[0]} 个月 (r={best[1]:+.2f})")
# 分时代
for era_start, era_end, label in [(1959, 1985, "1959-85"), (1985, 2020, "1985-2020"), (2020, 2027, "2020-26")]:
    a = m2y.shift(18)  # 经典 18 个月
    m = (a.index.year >= era_start) & (a.index.year <= era_end)
    common6 = a[m].dropna().index.intersection(cpiy.dropna().index)
    if len(common6) > 24:
        rr = np.corrcoef(a[common6], cpiy[common6])[0, 1]
        print(f"    {label}: M2领先18个月 r={rr:+.2f} (n={len(common6)})")

# 6) 出口 → 衰退/增长（1947+）
ex = load("US_EXPORTS").dropna()
ex.index = ex.index.to_period("M").to_timestamp()
exy = yoy(ex)
rec_fwd12 = rec_m.rolling(12).max().shift(-12)
crash = exy < -0.05
common7 = crash.dropna().index.intersection(rec_fwd12.dropna().index)
crash_c = crash[common7]
rec_fwd_c = rec_fwd12[common7]
print(f"\n[6] 出口同比<−5% → 12个月内衰退（{common7[0].date()}→{common7[-1].date()}）")
print(f"    出口崩塌月衰退命中率 {(rec_fwd_c[crash_c]>0).mean()*100:.0f}% (n={crash_c.sum()}) "
      f"vs 其他月份 {(rec_fwd_c[~crash_c]>0).mean()*100:.0f}%")

# 7) BAA 利差 → 衰退（1919+，107 年）
baa = load("BAA_SPREAD").dropna()
baa.index = baa.index.to_period("M").to_timestamp()
rec19 = rec_m.reindex(baa.index).fillna(0)
rec_fwd12_19 = rec19.rolling(12).max().shift(-12)
thr = baa.expanding(min_periods=120).quantile(0.8)
hot = baa > thr
common8 = hot.dropna().index.intersection(rec_fwd12_19.dropna().index)
hot_c = hot[common8]; rec_c = rec_fwd12_19[common8]
print(f"\n[7] BAA−10Y 利差走扩至历史80%分位 → 12个月衰退（{common8[0].date()}→{common8[-1].date()}，{len(common8)} 月）")
print(f"    高利差月命中率 {(rec_c[hot_c]>0).mean()*100:.0f}% (n={hot_c.sum()}) vs 其他 {(rec_c[~hot_c]>0).mean()*100:.0f}%")
# 大萧条样本
print(f"    1929-33 大萧条利差峰值 {baa.loc['1929':'1933'].max():.2f}%；2008 峰值 {baa.loc['2008':'2009'].max():.2f}%；最新 {baa.iloc[-1]:.2f}%")

# 8) 事件研究：衰退期股债商品（能用什么用什么）
print(f"\n[8] 事件表（各衰退期资产表现，SPY=1993 后）")
episodes = [
    ("1973-12", "1975-03"), ("1980-01", "1980-07"), ("1981-07", "1982-11"),
    ("1990-07", "1991-03"), ("2001-03", "2001-11"), ("2007-12", "2009-06"),
    ("2020-02", "2020-04"),
]
print(f"    {'期间':16s} {'10Y变动bp':>9s} {'BAA利差Δbp':>10s} {'SPY区间收益':>10s}")
for st, en in episodes:
    st_d, en_d = pd.Timestamp(st), pd.Timestamp(en)
    try:
        y0 = gs10.asof(st_d); y1 = gs10.asof(en_d)
        dy = (y1 - y0) * 100
    except Exception:
        dy = float("nan")
    try:
        b0 = baa.asof(st_d); b1 = baa.asof(en_d)
        db = (b1 - b0) * 100
    except Exception:
        db = float("nan")
    spy_ret = float("nan")
    if len(spy) if isinstance(spy, pd.Series) else 0:
        if st_d >= spy.index[0]:
            p0 = spy.asof(st_d); p1 = spy.asof(en_d)
            spy_ret = (p1 / p0 - 1) * 100
    print(f"    {st}~{en} {dy:>+9.0f} {db:>+10.0f} {spy_ret:>+9.1f}%")

print("\nDONE")
