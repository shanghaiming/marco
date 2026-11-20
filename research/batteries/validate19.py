"""长样本检验 19.0 —— v19 劳动动量与 Sahm 规则族。
Sahm 原版/阈值梯度 / 本轮 miss 分析 / 初请动量 / 就业动量 / 无平滑版对比。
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
print("长样本检验 19.0 —— v19 劳动动量与 Sahm 规则族")
print("=" * 72)

un = to_m(load("UNRATE"))     # 1948+
pay = to_m(load("PAYEMS"))    # 1939+
icsa = to_m(load("ICSA"))     # 1967+

rec = to_m(load("USREC"))
rec_f6 = rec.rolling(6).max().shift(-6)   # 此后 6 月内衰退
rec_f12 = rec.rolling(12).max().shift(-12)
rec_now = rec

# Sahm：3m 均值 − 过去 12m 最低 3m 均值
un3 = un.rolling(3).mean()
sahm = un3 - un3.rolling(12).min()

# [1] Sahm ≥0.5 → 同步/前瞻衰退（1948+）—— episode 化：仅统计首次跨阈值事件
h1 = sahm >= 0.5
c1 = h1.dropna().index
# 首触事件：前一个月 <0.5 且当月 ≥0.5
events = [t for i, t in enumerate(c1) if h1[c1].iloc[i] and (i == 0 or not h1[c1].iloc[i - 1])]
# 合并 12 个月内的一次事件（去重同一轮）
episodes = []
for t in events:
    if not episodes or (t - episodes[-1]).days > 365:
        episodes.append(t)
print(f"\n[1] Sahm ≥0.50 首触事件（{c1[0].date()}→{c1[-1].date()}，共 {len(episodes)} 次）")
for t in episodes:
    in_now = rec_now.get(t, 0) > 0
    fut6 = rec_f6.get(t)
    f6_hit = (fut6 > 0) if fut6 is not None and not pd.isna(fut6) else None
    print(f"    {t.date()}: 当月衰退={'是' if in_now else '否'} | 6 月内衰退={'是' if f6_hit else '否'}（Sahm {sahm[t]:.2f}）")
ev_df = pd.Series([rec_f6.get(t) for t in episodes])
print(f"    事件汇总：6 月内衰退 {ev_df.dropna().mean()*100:.0f}%（{int(ev_df.dropna().sum())}/{len(ev_df.dropna())}）")

# [2] 阈值梯度
print(f"\n[2] Sahm 阈值梯度 → 当月/6 月内衰退")
for th in (0.30, 0.40, 0.50, 0.67):
    h = sahm >= th
    cc = h.dropna().index
    if h[cc].sum() < 3:
        continue
    print(f"    ≥{th:.2f}: 当月 {(rec_now[cc][h[cc]]>0).mean()*100:.0f}% | 6 月内 {(rec_f6[cc][h[cc]]>0).mean()*100:.0f}% (n={int(h[cc].sum())})")

# [3] 当前读数与 2024-25 轨迹
print(f"\n[3] 当前 Sahm {sahm.iloc[-1]:.2f}（{sahm.index[-1].date()}，UNRATE {un.iloc[-1]:.1f}%）")
recent = sahm[sahm.index >= pd.Timestamp("2024-01-01")]
mx = recent.idxmax()
print(f"    2024 以来峰值 {recent.max():.2f}（{mx.date()}）→ 本轮是否触及 0.5：{'是' if recent.max()>=0.5 else '否（miss 或未到）'}")

# [4] 初请动量：4 周均值较 12m 低点 +8%（月度近似：月均值较 12m 低点 +8%）
ic_rise = icsa / icsa.rolling(12).min() - 1
h4 = ic_rise > 0.08
c4 = h4.dropna().index.intersection(rec_f6.dropna().index)
print(f"\n[4] 初请月均较 12m 低点 +8% → 6 月内衰退（{c4[0].date()}→{c4[-1].date()}）")
if h4[c4].any():
    print(f"    命中 {(rec_f6[c4][h4[c4]]>0).mean()*100:.0f}% (n={int(h4[c4].sum())}) vs 其他 {(rec_f6[c4][~h4[c4]]>0).mean()*100:.0f}%")
print(f"    当前初请较 12m 低点 {ic_rise.iloc[-1]*100:+.1f}%（{icsa.iloc[-1]/1000:.1f} 万人 @ {icsa.index[-1].date()}）")

# [5] 就业动量：PAYEMS 3m 变化 <0 → 6 月内衰退（1948+）
pay_3m = pay.diff(3)
h5 = pay_3m < 0
c5 = h5.dropna().index.intersection(rec_f6.dropna().index)
print(f"\n[5] 非农就业 3 月净减少 → 6 月内衰退（{c5[0].date()}→{c5[-1].date()}）")
if h5[c5].any():
    print(f"    命中 {(rec_f6[c5][h5[c5]]>0).mean()*100:.0f}% (n={int(h5[c5].sum())}) vs 其他 {(rec_f6[c5][~h5[c5]]>0).mean()*100:.0f}%")
print(f"    当前非农 3 月变化 {pay_3m.iloc[-1]:+.0f}k（{pay.index[-1].date()}）")

# [6] 无平滑版：UNRATE 12m 上行 ≥0.5pp（直接水平差）
un_12 = un - un.shift(12)
h6 = un_12 >= 0.5
c6 = h6.dropna().index.intersection(rec_f6.dropna().index)
print(f"\n[6] 失业率 12m 上行 ≥0.5pp（无平滑）→ 6 月内衰退")
if h6[c6].any():
    print(f"    命中 {(rec_f6[c6][h6[c6]]>0).mean()*100:.0f}% (n={int(h6[c6].sum())}) vs 其他 {(rec_f6[c6][~h6[c6]]>0).mean()*100:.0f}%")
print(f"    当前 12m 变化 {un_12.iloc[-1]:+.2f}pp")

# [7] Sahm 与曲线的组合：Sahm≥0.5 且曲线倒挂（双确认）
curve = to_m(load("US_2Y10Y_SPREAD"))
hot7 = (sahm >= 0.5) & (curve < 0)
c7 = hot7.dropna().index.intersection(rec_f6.dropna().index)
print(f"\n[7] Sahm≥0.5 且 2Y10Y 倒挂（双确认）→ 6 月内衰退（{c7[0].date()}→{c7[-1].date()}）")
if hot7[c7].any():
    only_s = (sahm.reindex(c7) >= 0.5).fillna(False)
    print(f"    命中 {(rec_f6[c7][hot7[c7]]>0).mean()*100:.0f}% (n={int(hot7[c7].sum())}) vs 仅 Sahm {(rec_f6[c7][only_s]>0).mean()*100:.0f}%")

print("\nDONE")
