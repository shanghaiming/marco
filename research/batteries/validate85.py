"""检验 85：曲线倒挂族——un-inversion 计时器与 2022-26 悬案（零新数据）。

US_2Y10Y_SPREAD（日频 1976+ 12614 行 0 null）、DGS10/DGS2/DGS30、
FEDFUNDS（1954+ 政策利率代理）、USREC/NBER。理论位：2s10s 倒挂是
史上最著名的衰退领先指标（1978 起每次衰退前必倒挂）；但 2022-07
开始的倒挂持续 700+ 天创最长纪录，2026 年仍未衰退——指标失效还是
计时器未到？关键新角度：历史上**倒挂解除（un-inversion，曲线回正）
才是衰退临近的钟**（衰退开始平均在回正后 0-6 月：短端降得比长端快
= 联储开始救市 = 衰退已上路）。本族史检 un-inversion 时点的衰退/标
普计时价值，并解剖 2022-26 悬案（移民供给修复/财政脉冲/贝弗里奇
软着陆 v82 是否解释倒挂失败）。
A. 体制：倒挂事件表（时长×深度×后续衰退 lag）。
B. 主检：un-inversion 月 → 衰退计时（NBER lag 分布）+ 标普前瞻；
   倒挂水平带 → 标普（复验旧结论）。
C. 期限溢价分解：slope = 期望路径 + 期限溢价；FF−GS10 长短差
   （政策 vs 长端）与 2s10s 的信息差。
D. 2022-26 悬案解剖：倒挂时长/深度 vs 历次；同期发生量（移民/
   缺口 v84/贝弗里奇 v82/财政 v83）——为什么这次没衰退。
E. 机制：slope vs 标普前瞻 ρ；butterfly（2s10s30s 曲率）；倒挂
   vs 银行信用（净息差视角）。
F. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate85.py
"""
import sqlite3
import warnings

import pandas as pd

warnings.filterwarnings("ignore")
DB = "/home/muller/git/marco/backend/dev.db"

NBER = [("1969-12", "1970-11"), ("1973-11", "1975-03"), ("1980-01", "1980-07"),
        ("1981-07", "1982-11"), ("1990-07", "1991-03"), ("2001-03", "2001-11"),
        ("2007-12", "2009-06"), ("2020-02", "2020-04")]


def load(code, how="ME") -> pd.Series:
    con = sqlite3.connect(DB)
    df = pd.read_sql(
        """SELECT t.timestamp, t.value FROM time_series t
        JOIN series_metadata s ON t.series_id=s.id JOIN indicator i ON s.indicator_id=i.id
        WHERE i.code=? ORDER BY t.timestamp""", con, params=(code,))
    con.close()
    ts = pd.to_datetime(df["timestamp"], utc=True)
    if isinstance(ts, pd.Series):
        ts = pd.DatetimeIndex(ts)
    s = pd.Series(df["value"].astype(float).values, index=ts.tz_convert(None)).dropna()
    rule = "ME"
    s = s.resample(rule).last() if how == "last" else s.resample(rule).mean()
    s.index = s.index.to_period("M").to_timestamp("M")
    return s[~s.index.duplicated(keep="last")]


sp = load("US_2Y10Y_SPREAD")               # 月频（日频月均）
gs10 = load("DGS10")
gs2 = load("DGS2")
gs30 = load("DGS30")
ff = load("FEDFUNDS")
spx = load("US_SPX", how="last")
spxF6 = spx.shift(-6) / spx - 1            # 6 月前瞻
spxF12 = spx.shift(-12) / spx - 1
rec = load("USREC", how="last").dropna()

print()
print("=" * 72)
print("A. 体制：倒挂事件表（1976+）")
print("=" * 72)
inv = (sp < 0).astype(int)
grp = (inv != inv.shift()).cumsum()
events = []
for _, g2 in sp[inv == 1].groupby(grp[inv == 1]):
    events.append((g2.index[0], g2.index[-1], len(g2), g2.min()))
print(f"倒挂事件共 {len(events)} 次：")
nber_starts = [pd.Period(s, freq="M").to_timestamp("M") for s, _ in NBER]
for st, en, ln, depth in events:
    nxt = [d for d in nber_starts if d >= st]
    lag = (nxt[0] - en).days // 30 if nxt else None
    print(f"  {st.date()}→{en.date()}  {ln:3d} 月  最深 {depth:+.2f}pp  "
          f"后续衰退 {nxt[0].date() if nxt else '无'}（回正后 {lag} 月）")

print()
print("=" * 72)
print("B. 主检：un-inversion → 衰退计时 + 标普前瞻")
print("=" * 72)
# 回正时点 = 倒挂事件结束的下一个月
uninv = [en + pd.DateOffset(months=1) for _, en, _, _ in events]
print("回正时点 → 衰退开始 lag（月）与标普后 6/12 月：")
for d0 in uninv:
    nxt = [d for d in nber_starts if d >= d0 - pd.DateOffset(months=6)]
    lag = (nxt[0] - d0).days // 30 if nxt else None
    f6 = spxF6.asof(d0) if d0 in spxF6.index else None
    r6 = (spx.asof(d0 + pd.DateOffset(months=6)) / spx.asof(d0) - 1) if spx.asof(d0) else None
    r12 = (spx.asof(d0 + pd.DateOffset(months=12)) / spx.asof(d0) - 1) if spx.asof(d0) else None
    print(f"  {d0.date()}  → 衰退 lag {lag if lag is not None else '—'} 月 | "
          f"标普后 6 月 {r6:+.1%} | 12 月 {r12:+.1%}" if r6 is not None else f"  {d0.date()}  → 数据不足")
# 倒挂水平带 → 标普 12 月（复验）
jb = pd.concat([sp, spxF12], axis=1, keys=["v", "f"]).dropna()
print(f"\n可评 n={len(jb)}（{jb.index.min().date()}→{jb.index.max().date()}）")
for lab, m in (("深倒挂 <−1pp", jb["v"] < -1), ("浅倒挂 −1~0", (jb["v"] >= -1) & (jb["v"] < 0)),
               ("0~1% 回正初", (jb["v"] >= 0) & (jb["v"] < 1)), ("陡 >2%", jb["v"] > 2)):
    if m.sum():
        print(f"  {lab:12s} n={m.sum():3d}: 标普 12 月 {jb.loc[m, 'f'].median():+6.1%} | 正比例 {jb.loc[m, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("C. 政策−长端差（FF−GS10）与期限结构信息")
print("=" * 72)
jf = pd.concat([ff - gs10, spxF12], axis=1, keys=["v", "f"]).dropna()
for lab, m in (("FF>GS10 倒挂 >1pp", jf["v"] > 1), ("±0.5 平", jf["v"].abs() <= 0.5), ("FF 远低 <−1pp", jf["v"] < -1)):
    if m.sum():
        print(f"  {lab:14s} n={m.sum():3d}: 标普 12 月 {jf.loc[m, 'f'].median():+6.1%}/{jf.loc[m, 'f'].gt(0).mean():.0%}")
js = pd.concat([sp, ff - gs10], axis=1).dropna()
print(f"  2s10s vs FF−GS10 ρ={js.iloc[:,0].corr(js.iloc[:,1], method='spearman'):+.2f}（两条倒挂计的信息重叠）")

print()
print("=" * 72)
print("D. 2022-26 悬案解剖：史上最长倒挂为何没衰退")
print("=" * 72)
e22 = [e for e in events if e[0].year >= 2022]
if e22:
    st, en, ln, depth = e22[0]
    print(f"  本次：{st.date()}→{en.date()} {ln} 月（史上最长；1980 年 65.0 月? 对照上表）最深 {depth:+.2f}pp")
    print(f"  当前 2s10s {sp.iloc[-1]:+.2f}pp（{sp.index[-1].date()}），回正 {'已发生' if sp.iloc[-1] > 0 else '未发生'}")
    nxt = [s for s, e in NBER if pd.Period(s, freq="M").to_timestamp("M") >= st]
    print(f"  后续衰退：{'无（截至 ' + sp.index[-1].date().isoformat() + '）' if not nxt else nxt[0]}")
# 倒挂期内标普表现（史上倒挂=股市照涨的悖论）
jm = pd.concat([sp, spxF6], axis=1, keys=["v", "f"]).dropna()
mInv = jm["v"] < 0
if mInv.sum():
    print(f"  倒挂月整体（n={mInv.sum()}）: 标普后 6 月 {jm.loc[mInv, 'f'].median():+.1%}/{jm.loc[mInv, 'f'].gt(0).mean():.0%}"
          f" vs 正挂月 {jm.loc[~mInv, 'f'].median():+.1%}/{jm.loc[~mInv, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("E. 机制：slope 前瞻 ρ / butterfly / 净息差视角")
print("=" * 72)
je = pd.concat([sp, spxF6], axis=1, keys=["v", "f"]).dropna()
print(f"  2s10s vs 标普后 6 月 ρ={je['v'].corr(je['f'], method='spearman'):+.2f}（n={len(je)}）")
bf = (gs30 - gs10) - (gs10 - gs2)
jb2 = pd.concat([bf, spxF6], axis=1, keys=["v", "f"]).dropna()
for lab, m in (("butterfly 高 >0.5", jb2["v"] > 0.5), ("中 ±0.5", jb2["v"].abs() <= 0.5), ("低 <−0.5", jb2["v"] < -0.5)):
    if m.sum():
        print(f"  曲率 {lab:10s} n={m.sum():3d}: 标普后 6 月 {jb2.loc[m, 'f'].median():+6.1%}/{jb2.loc[m, 'f'].gt(0).mean():.0%}")
jg = pd.concat([(gs10 - gs2).diff(12), spxF6], axis=1, keys=["d", "f"]).dropna()
for lab, m in (("陡峭化 12 月 >+1pp", jg["d"] > 1), ("平坦化 <−1pp", jg["d"] < -1)):
    if m.sum():
        print(f"  {lab:16s} n={m.sum():3d}: 标普后 6 月 {jg.loc[m, 'f'].median():+6.1%}/{jg.loc[m, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("F. 当前画像")
print("=" * 72)
print(f"2s10s {sp.iloc[-1]:+.2f}pp（{sp.index[-1].date()}）| GS2 {gs2.iloc[-1]:.2f}% × GS10 {gs10.iloc[-1]:.2f}% × GS30 {gs30.iloc[-1]:.2f}% | "
      f"FF {ff.iloc[-1]:.2f}% | butterfly {bf.iloc[-1]:+.2f}")
print(f"12 月 Δslope {(sp.iloc[-1] - sp.iloc[-13]):+.2f}pp | 标普 12 月已实现 {(spx.iloc[-1] / spx.iloc[-13] - 1):+.1%}")
