"""长样本检验 15.0 —— v15 财富效应与估值顶部族。
净财富偏离 / 资产负债表冲击 / 盈利收益率估值顶 / 利息负担规则化 / 财富弹性 / Buffett 阈值。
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


def to_q(s: pd.Series) -> pd.Series:
    out = s.groupby(s.index.to_period("Q")).mean()
    out.index = out.index.to_timestamp()
    return out


print("=" * 72)
print("长样本检验 15.0 —— v15 财富效应与估值顶部族")
print("=" * 72)

rec = to_m(load("USREC"))
rec_f12 = rec.rolling(12).max().shift(-12)

nw = to_q(load("HH_NET_WORTH"))          # $B, 1987Q4+
gdp_q = to_q(load("GDP"))                # $B
ey = to_q(load("EARNINGS_YIELD"))        # %, 1947+
buff = to_q(load("BUFFETT"))             # %, 1947+
ib = to_q(load("INTEREST_BURDEN"))       # %, 1947+
pce = to_m(load("REAL_PCE"))
rdi = to_m(load("REAL_DISP_INCOME"))
psav = to_m(load("PSAVERT"))

# 季度衰退前瞻：8 季窗口内是否进入衰退
rec_q = to_q(rec)
rec_f8q = rec_q.rolling(8).max().shift(-8)

# [1] 财富幻觉顶部：HH_NW/GDP 较 20q 均值偏离 > +10% → 此后 8 季衰退/实际消费减速
ratio = (nw / gdp_q).dropna()
dev = ratio / ratio.rolling(20).mean() - 1
hot1 = dev > 0.10
c1 = hot1.dropna().index.intersection(rec_f8q.dropna().index)
print(f"\n[1] 净财富/GDP 较 20q 均值偏离 >+10% → 8 季内衰退（{c1[0].date()}→{c1[-1].date()}）")
print(f"    命中 {(rec_f8q[c1][hot1[c1]]>0).mean()*100:.0f}% (n={int(hot1[c1].sum())}) vs 其他 {(rec_f8q[c1][~hot1[c1]]>0).mean()*100:.0f}%")
pce_q = to_q(pce.pct_change(4) * 100)
pce_f8q = pce_q.shift(-8)
d1 = hot1.dropna().index.intersection(pce_f8q.dropna().index)
if len(d1) and hot1[d1].any():
    print(f"    此后 8 季实际 PCE 同比变化 {((pce_f8q[d1][hot1[d1]]-pce_q[d1][hot1[d1]]).mean()):+.2f}pp vs {((pce_f8q[d1][~hot1[d1]]-pce_q[d1][~hot1[d1]]).mean()):+.2f}pp")
for th in (0.05, 0.10, 0.15):
    h = dev > th
    cc = h.dropna().index.intersection(rec_f8q.dropna().index)
    if h[cc].any():
        print(f"    阈值 {th:+.0%}: {(rec_f8q[cc][h[cc]]>0).mean()*100:.0f}% (n={int(h[cc].sum())})")
print(f"    当前偏离 {dev.iloc[-1]:+.1%}（{dev.index[-1].date()}）")

# [2] 净资产缩水冲击：HH_NW 名义同比 <0 → 12 月衰退 + 实际消费前瞻
nw_yoy = nw.pct_change(4) * 100
hot2 = nw_yoy < 0
nw_m = nw_yoy.groupby(nw_yoy.index.to_period("M")).mean()
nw_m.index = nw_m.index.to_timestamp()
c2 = hot2.dropna().index.intersection(rec_f8q.dropna().index)
print(f"\n[2] 家庭净资产 4q 同比 <0 → 8 季内衰退（{c2[0].date()}→{c2[-1].date()}）")
if hot2[c2].any():
    print(f"    命中 {(rec_f8q[c2][hot2[c2]]>0).mean()*100:.0f}% (n={int(hot2[c2].sum())}) vs 其他 {(rec_f8q[c2][~hot2[c2]]>0).mean()*100:.0f}%")
pce_m_f12 = pce.pct_change(12).shift(-12) * 100
c2m = nw_m.dropna().index.intersection(pce_m_f12.dropna().index)
if (nw_m[c2m] < 0).any():
    print(f"    此后 12 月实际 PCE 同比 {pce_m_f12[c2m][nw_m[c2m]<0].mean():+.1f}% vs {pce_m_f12[c2m][nw_m[c2m]>=0].mean():+.1f}%")
print(f"    当前净财富同比 {nw_yoy.iloc[-1]:+.1f}%（{nw_yoy.index[-1].date()}）")

# [3] 盈利收益率估值顶：EARNINGS_YIELD <3% → 24 月衰退 + SPX 前瞻
ey_m = ey.groupby(ey.index.to_period("M")).mean()
ey_m.index = ey_m.index.to_timestamp()
rec_f24 = rec.rolling(24).max().shift(-24)
print(f"\n[3] 盈利收益率 <阈值 → 24 月内衰退（1947+）")
for th in (3.0, 2.5, 2.0):
    h = ey_m < th
    cc = h.dropna().index.intersection(rec_f24.dropna().index)
    if h[cc].any():
        print(f"    EY<{th}%: {(rec_f24[cc][h[cc]]>0).mean()*100:.0f}% (n={int(h[cc].sum())}) vs 其他 {(rec_f24[cc][~h[cc]]>0).mean()*100:.0f}%")
ey_min_idx = ey_m.idxmin()
print(f"    EY 历史下限 {ey_m.min():.2f}%（{ey_min_idx.date()}）；分位 10%={ey_m.quantile(0.1):.2f}% 中位={ey_m.median():.2f}%")
h3b = ey_m < ey_m.quantile(0.15)
cc3b = h3b.dropna().index.intersection(rec_f24.dropna().index)
if h3b[cc3b].any():
    print(f"    EY<15% 分位: 24 月衰退 {(rec_f24[cc3b][h3b[cc3b]]>0).mean()*100:.0f}% (n={int(h3b[cc3b].sum())}) vs 其他 {(rec_f24[cc3b][~h3b[cc3b]]>0).mean()*100:.0f}%")
spx = to_m(load("^GSPC"))
spx_f12r = spx.shift(-12) / spx - 1
c3 = ey_m.dropna().index.intersection(spx_f12r.dropna().index)
h3 = ey_m[c3] < 3.0
if h3.any():
    print(f"    SPX 前瞻 12 月（2004+ 短窗）：{spx_f12r[c3][h3].mean()*100:+.1f}% (n={int(h3.sum())}) vs {spx_f12r[c3][~h3].mean()*100:+.1f}%")
print(f"    当前盈利收益率 {ey_m.iloc[-1]:.2f}%（{ey_m.index[-1].date()}）")

# [4] 利息负担规则化：INTEREST_BURDEN >3.5% → 24 月衰退（预期：阴性——主权约束≠衰退计时器）
ib_m = ib.groupby(ib.index.to_period("M")).mean()
ib_m.index = ib_m.index.to_timestamp()
print(f"\n[4] 联邦利息/GDP >3.5% → 24 月内衰退（1947+，财政可持续性 vs 衰退计时器检验）")
for th in (3.0, 3.5, 4.0):
    h = ib_m > th
    cc = h.dropna().index.intersection(rec_f24.dropna().index)
    if h[cc].any():
        print(f"    >{th}%: {(rec_f24[cc][h[cc]]>0).mean()*100:.0f}% (n={int(h[cc].sum())}) vs 其他 {(rec_f24[cc][~h[cc]]>0).mean()*100:.0f}%")
print(f"    当前利息负担 {ib_m.iloc[-1]:.2f}%（{ib_m.index[-1].date()}）")

# [5] 财富效应弹性：5 年滚动 beta(实际 PCE 同比 ~ 净财富同比) 是否随时间上升
pce_yoy_m = pce.pct_change(12) * 100
common5 = pce_yoy_m.dropna().index.intersection(nw_m.dropna().index)
beta = []
for end in common5[::4]:
    win = common5[(common5 > end - pd.DateOffset(years=5)) & (common5 <= end)]
    if len(win) > 15:
        x = nw_m[win]
        y = pce_yoy_m[win]
        beta.append((end, np.polyfit(x, y, 1)[0]))
beta_s = pd.Series(dict(beta))
print(f"\n[5] 财富效应弹性：5y 滚动 beta（实际 PCE 同比 ~ 净财富同比）")
print(f"    1989 {beta_s.iloc[0]:.3f} → 2007 {beta_s[beta_s.index.year==2007].mean():.3f} → 最新 {beta_s.iloc[-1]:.3f}")
print(f"    弹性翻倍？{beta_s.iloc[-1]/beta_s.iloc[0]:.1f}×（1989 基准）")

# [6] Buffett 阈值：非金股权市值/GDP >170% → 24 月衰退 + SPX 前瞻
buff_m = buff.groupby(buff.index.to_period("M")).mean()
buff_m.index = buff_m.index.to_timestamp()
print(f"\n[6] Buffett 指标 >阈值 → 24 月内衰退（1947+）")
for th in (150, 170, 190):
    h = buff_m > th
    cc = h.dropna().index.intersection(rec_f24.dropna().index)
    if h[cc].any():
        print(f"    >{th}%: {(rec_f24[cc][h[cc]]>0).mean()*100:.0f}% (n={int(h[cc].sum())}) vs 其他 {(rec_f24[cc][~h[cc]]>0).mean()*100:.0f}%")
c6 = buff_m.dropna().index.intersection(spx_f12r.dropna().index)
h6 = buff_m[c6] > 170
if h6.any():
    print(f"    SPX 前瞻 12 月（2004+ 短窗）：{spx_f12r[c6][h6].mean()*100:+.1f}% (n={int(h6.sum())}) vs {spx_f12r[c6][~h6].mean()*100:+.1f}%")
print(f"    当前 Buffett {buff_m.iloc[-1]:.0f}%（{buff_m.index[-1].date()}）")

print("\nDONE")
