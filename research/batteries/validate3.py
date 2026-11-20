"""长样本检验 3.0 —— 宏观因子 v3 新增序列的传导链检验。

SLOOS/Sahm/NFCI/产能利用率/广义美元/EPU/初请/拖欠率/储蓄率/
财富效应/房贷弹性/货币流通速度/CFNAI。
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
print("长样本检验 3.0 —— 新因子传导链")
print("=" * 72)

rec = to_m(load("USREC"))

# [1] SLOOS 净收紧 >30% → 4 个季度内衰退（1990+）
sloos = to_m(load("SLOOS")).resample("MS").mean().ffill()
rec_f12 = rec.rolling(12).max().shift(-12)
hot = sloos > 30
common = hot.dropna().index.intersection(rec_f12.dropna().index)
hot_c = hot[common]
print(f"\n[1] SLOOS 净收紧>30% → 12个月内衰退（{common[0].date()}→{common[-1].date()}）")
print(f"    高收紧月命中率 {(rec_f12[common][hot_c]>0).mean()*100:.0f}% (n={int(hot_c.sum())}) "
      f"vs 其他 {(rec_f12[common][~hot_c]>0).mean()*100:.0f}%")
# 极端收紧（>50%）事件列表
ev = sloos.dropna()
peaks = ev[ev > 50]
print(f"    极端收紧(>50%)月份: {', '.join(f'{t.strftime('%Y-%m')}({v:.0f}%)' for t, v in list(peaks.items())[:8])}")

# [2] Sahm 规则全史（1948+）：3 月均失业率 − 12 月最低 ≥ 0.5
un = to_m(load("UNRATE"))
sahm = un.rolling(3).mean() - un.rolling(12).min()
trigger = sahm >= 0.5
rec_now = rec.reindex(sahm.index).fillna(0)
# 每次触发的时点 vs 衰退已开始/开始的月数
firsts = []
armed = False
for t, f in trigger.items():
    if f and not armed:
        firsts.append(t)
        armed = True
    elif not f and sahm.loc[:t].min() < 0.3:
        armed = False
print(f"\n[2] Sahm 规则触发史（{sahm.index[0].strftime('%Y-%m')}→{sahm.index[-1].strftime('%Y-%m')}，共 {len(firsts)} 次触发）")
for t in firsts:
    # 衰退段起点落在 [t−2 月, t+6 月] 视为命中（Sahm 是同步确认器）
    window = rec_now.loc[t - pd.DateOffset(months=2): t + pd.DateOffset(months=6)]
    starts = window[(window.diff() == 1)].index.tolist()
    # 也考虑窗口起点已在衰退中的情形
    if not starts and window.iloc[0] == 1:
        starts = [window.index[0]]
    if starts:
        lead = (starts[0] - t).days / 30.44
        rel = f"领先衰退起点 {-lead:.0f} 月" if lead < 0 else f"落后衰退起点 {lead:.0f} 月"
    else:
        rel = "无衰退跟随（假信号）"
    print(f"    触发 {t.strftime('%Y-%m')}  sahm={sahm.loc[t]:.2f}  {rel}")

# [3] NFCI > 0 → 12 个月衰退/工业转弱（1971+）
nfci = to_m(load("NFCI"))
indpro = to_m(load("INDPRO"))
ip_yoy = indpro.pct_change(12)
rec_f12b = rec.rolling(12).max().shift(-12).reindex(nfci.index).ffill(limit=1)
hot3 = nfci > 0
common3 = hot3.dropna().index.intersection(rec_f12b.dropna().index)
print(f"\n[3] NFCI>0（金融条件收紧）→ 12个月内衰退（{common3[0].date()}→{common3[-1].date()}）")
print(f"    收紧月命中率 {(rec_f12b[common3][hot3[common3]]>0).mean()*100:.0f}% (n={int(hot3[common3].sum())}) "
      f"vs 宽松月 {(rec_f12b[common3][~hot3[common3]]>0).mean()*100:.0f}%")
c3 = nfci.index.intersection(ip_yoy.dropna().index)
print(f"    NFCI>0 时工业同比<0 占比 {(ip_yoy[c3][nfci[c3]>0]<0).mean()*100:.0f}% vs NFCI≤0 时 {(ip_yoy[c3][nfci[c3]<=0]<0).mean()*100:.0f}%")

# [4] 产能利用率 <78 → 制造业收缩（1967+）
tcu = to_m(load("CAP_UTIL"))
c4 = tcu.index.intersection(ip_yoy.dropna().index)
low = tcu[c4] < 78
print(f"\n[4] 产能利用率<78% → 工业同比转负（{c4[0].date()}→{c4[-1].date()}）")
print(f"    低利用率月工业同比<0 占比 {(ip_yoy[c4][low]<0).mean()*100:.0f}% (n={int(low.sum())}) "
      f"vs 高利用率 {(ip_yoy[c4][~low]<0).mean()*100:.0f}%")
c4r = tcu.index.intersection(rec_f12.dropna().index)
lowr = tcu[c4r] < 78
print(f"    低利用率月 12 个月衰退命中率 {(rec_f12[c4r][lowr]>0).mean()*100:.0f}% vs 高 {(rec_f12[c4r][~lowr]>0).mean()*100:.0f}%")

# [5] 广义美元 12 个月急涨 +10% → 大宗与新兴压力（2006+）
dxy = load("BROAD_DOLLAR")
dxy_m = to_m(dxy)
dxy_12 = dxy_m.pct_change(12)
wti = to_m(load("WTI"))
wti_f6 = wti.shift(-6) / wti - 1
c5 = dxy_12.dropna().index.intersection(wti_f6.dropna().index)
surge = dxy_12[c5] > 0.10
print(f"\n[5] 广义美元 12 个月涨幅>10% → 未来 6 个月油价（{c5[0].date()}→{c5[-1].date()}）")
print(f"    美元急涨月油价前瞻均值 {wti_f6[c5][surge].mean()*100:+.1f}% (n={int(surge.sum())}) "
      f"vs 其他 {wti_f6[c5][~surge].mean()*100:+.1f}%")
surge_periods = dxy_12[dxy_12 > 0.10]
if len(surge_periods):
    yrs = sorted({t.year for t in surge_periods.index})
    print(f"    美元急涨年份: {yrs}")

# [6] EPU 80 分位 → VIX 前瞻（1985+）
epu = to_m(load("EPU"))
vix = to_m(load("VIX"))
vix_f3 = vix.shift(-3)
c6 = epu.index.intersection(vix_f3.dropna().index)
pct = epu[c6].rolling(120, min_periods=60).rank(pct=True)
hot6 = pct >= 0.8
print(f"\n[6] EPU 80 分位 → 3 个月后 VIX（{c6[0].date()}→{c6[-1].date()}）")
print(f"    高 EPU 后 VIX 均值 {vix_f3[c6][hot6].mean():.1f} vs 其他 {vix_f3[c6][~hot6].mean():.1f}")
print(f"    高 EPU 后 VIX>25 占比 {(vix_f3[c6][hot6]>25).mean()*100:.0f}% vs 其他 {(vix_f3[c6][~hot6]>25).mean()*100:.0f}%")

# [7] 初请 4 周均值较 12 个月低点 +15% → 衰退（1967+，周频→月）
icsa = to_m(load("ICSA"))
rise = icsa / icsa.rolling(12).min() - 1
c7 = rise.dropna().index.intersection(rec_f12.dropna().index)
hot7 = rise[c7] > 0.15
print(f"\n[7] 初请较 12 个月低点涨>15% → 12 个月衰退（{c7[0].date()}→{c7[-1].date()}）")
print(f"    抬头月命中率 {(rec_f12[c7][hot7]>0).mean()*100:.0f}% (n={int(hot7.sum())}) "
      f"vs 其他 {(rec_f12[c7][~hot7]>0).mean()*100:.0f}%")

# [8] 信用卡拖欠率上升 → 衰退（1987+）
dlq = to_m(load("CC_DELINQ")).resample("MS").mean().ffill()
dlq_4q = dlq - dlq.shift(4)
c8 = dlq_4q.dropna().index.intersection(rec_f12.dropna().index)
hot8 = dlq_4q[c8] > 0.3
print(f"\n[8] 信用卡拖欠率 4 个季度 +0.3pp → 12 个月衰退（{c8[0].date()}→{c8[-1].date()}）")
print(f"    拖欠抬头月命中率 {(rec_f12[c8][hot8]>0).mean()*100:.0f}% (n={int(hot8.sum()) if hot8.sum()>0 else 0}) "
      f"vs 其他 {(rec_f12[c8][~hot8]>0).mean()*100:.0f}%")
print(f"    当前拖欠率 {dlq.iloc[-1]:.2f}%（样本峰值 {dlq.max():.2f}% @ {dlq.idxmax().strftime('%Y-%m')}）")

# [9] 储蓄率 <4% → 24 个月衰退（1959+）
sav = to_m(load("PSAVERT"))
rec_f24 = rec.rolling(24).max().shift(-24)
c9 = sav.dropna().index.intersection(rec_f24.dropna().index)
low9 = sav[c9] < 4
print(f"\n[9] 个人储蓄率<4% → 24 个月衰退（{c9[0].date()}→{c9[-1].date()}）")
print(f"    低储蓄月命中率 {(rec_f24[c9][low9]>0).mean()*100:.0f}% (n={int(low9.sum())}) "
      f"vs 其他 {(rec_f24[c9][~low9]>0).mean()*100:.0f}%  当前 {sav.iloc[-1]:.1f}%")

# [10] 房贷利率 12 个月变动 → 新屋开工 12 个月变动（1971+）
mtg = to_m(load("MORTGAGE30"))
houst = to_m(load("HOUST"))
mtg_d = mtg.diff(12)
houst_y = houst.pct_change(12)
c10 = mtg_d.dropna().index.intersection(houst_y.dropna().index)
r10 = np.corrcoef(mtg_d[c10], houst_y[c10])[0, 1]
up = mtg_d[c10] > 1.0
print(f"\n[10] 房贷利率 12 个月 +100bp → 新屋开工同比（{c10[0].date()}→{c10[-1].date()}）")
print(f"    相关 r={r10:+.2f}；加息>100bp 月开工同比均值 {houst_y[c10][up].mean()*100:+.1f}% (n={int(up.sum())}) "
      f"vs 其他 {houst_y[c10][~up].mean()*100:+.1f}%")

# [11] 财富效应：家庭净资产同比 → 零售同比（1987+/1992+）
nw = to_m(load("HH_NET_WORTH")).resample("MS").mean().ffill()
ret = to_m(load("RETAIL_SALES"))
nw_y = nw.pct_change(12)
ret_y = ret.pct_change(12)
c11 = nw_y.dropna().index.intersection(ret_y.dropna().index)
r11 = np.corrcoef(nw_y[c11], ret_y[c11])[0, 1]
best = None
for lag in range(0, 13, 3):
    a = nw_y.shift(lag)
    cc = a.dropna().index.intersection(ret_y.dropna().index)
    rr = np.corrcoef(a[cc], ret_y[cc])[0, 1]
    if best is None or abs(rr) > abs(best[1]):
        best = (lag, rr)
print(f"\n[11] 家庭净资产同比 → 零售同比（{c11[0].date()}→{c11[-1].date()}）")
print(f"    同期相关 r={r11:+.2f}；最优领先 {best[0]} 个月 r={best[1]:+.2f}")
# 财富效应弹性：净资产/GDP 每变动 10% 与其后 4 季零售
gdp = to_m(load("GDP")).resample("MS").mean().ffill()
nw_gdp = nw / gdp
print(f"    家庭净资产/GDP：{nw_gdp.dropna().index[0].strftime('%Y')} {nw_gdp.dropna().iloc[0]*100:.0f}% → 最新 {nw_gdp.dropna().iloc[-1]*100:.0f}%")

# [12] 数量方程分解：ΔM + ΔV − ΔY ≈ ΔP（1959+，逐年，重点 2020-2024）
m2q = to_m(load("M2")).resample("QE").last()
v = to_m(load("M2_VELOCITY")).resample("QE").last()
gdpc1 = to_m(load("GDPC1")).resample("QE").last()
cpi = to_m(load("CPIAUCSL")).resample("QE").last()
print(f"\n[12] MV=PQ 年度分解（M2 增速 + V 增速 − 实际 GDP 增速 ≈ CPI 增速）")
for yr in range(2019, min(2026, cpi.index[-1].year + 1)):
    try:
        seg = lambda s: (s.loc[f"{yr}"].iloc[-1] / s.loc[f"{yr-1}"].iloc[-1] - 1) * 100
        dm, dv, dy, dp = seg(m2q), seg(v), seg(gdpc1), seg(cpi)
        print(f"    {yr}: ΔM {dm:+5.1f} + ΔV {dv:+5.1f} − ΔY {dy:+5.1f} = {dm+dv-dy:+5.1f}  vs CPI {dp:+5.1f}  (残差 {dp-dm-dv+dy:+4.1f})")
    except Exception:
        pass

# [13] CFNAI 3 月均值 < −0.7 → 衰退（1967+）
cf = to_m(load("CFNAI"))
cf3 = cf.rolling(3).mean()
c13 = cf3.dropna().index.intersection(rec_f12.dropna().index)
hot13 = cf3[c13] < -0.7
print(f"\n[13] CFNAI 3 月均值<−0.7 → 12 个月衰退（{c13[0].date()}→{c13[-1].date()}）")
print(f"    深度负值月命中率 {(rec_f12[c13][hot13]>0).mean()*100:.0f}% (n={int(hot13.sum())}) "
      f"vs 其他 {(rec_f12[c13][~hot13]>0).mean()*100:.0f}%  当前 CFNAI_3M={cf3.dropna().iloc[-1]:+.2f}")

# [14] 财政自动稳定器：衰退期赤字扩张（1929+）
debt = to_m(load("US_DEFICIT_GDP")).resample("MS").mean().ffill()
print(f"\n[14] 联邦赤字/GDP（{debt.dropna().index[0].strftime('%Y-%m')}→{debt.dropna().index[-1].strftime('%Y-%m')}）")
for yr in [1930, 1932, 1982, 2009, 2020, 2021, 2024, 2025]:
    seg = debt.loc[str(yr)].dropna()
    if len(seg):
        print(f"    {yr}: 赤字/GDP {seg.mean():+.1f}%")
print(f"    大萧条谷底 {debt.min():+.1f}% @ {debt.idxmin().strftime('%Y')}；当前 {debt.iloc[-1]:+.1f}%")

print("\nDONE")
