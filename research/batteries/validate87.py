"""检验 87：实体活动综合族——CFNAI×ISM×工业生产（零新数据）。

CFNAI（芝加哥联储全国活动指数，1967+ 715 月 0 null = 85 个实体
指标加权的 everything index；官方口径 CFNAI-MA3 <−0.7 = 衰退级
增长、−0.7~−0.2 = 历史趋势以下）、US_ISM_PMI（制造业 PMI 1970+
669 月，荣枯线 50）、US_ISM_NON_PMI（非制造 1997+）、INDPRO（工业
生产指数 1919+ 1294 月 = 世纪样本）。理论位：本平台已检消费
（v81）、劳动（v80/v82）、住房（v86）、财政（v83）、货币（v84）、
曲线（v85）——实体活动的「综合一切指数」是最后一块拼图：CFNAI
是衰退计的工业标准，ISM 是月度最快实体信号，IP 是百年腿。引擎
规则候选：CFNAI-MA3 <−0.7 若半样本+episode 一致则进记分卡（风险
侧）。
A. 体制：CFNAI/ISM/IP 年代中枢与极值。
B. 主检（引擎候选）：CFNAI-MA3 官方带 → 标普 12 月前瞻 + 半样本
   + NBER 衰退捕捉。
C. ISM 带：PMI <45 深衰 / 45-50 收缩 / 50-55 扩张 / >55 强 expansion
   → 标普；PMI vs CFNAI 相位（快慢信号）。
D. 工业生产世纪腿：IP YoY <0 → 标普/衰退（1919+ 全史 + 2004+ 可评
   窗口分离）。
E. 机制：CFNAI vs 失业率变动（实体-劳动链）；CFNAI vs 产出缺口
   （v84）；ISM 制造 vs 非制造（结构转移：美国制造空心化年代
   制造业信号是否失效）。
F. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate87.py
"""
import sqlite3
import warnings

import pandas as pd

warnings.filterwarnings("ignore")
DB = "/home/muller/git/marco/backend/dev.db"

NBER = [("1967-03", "9999"), ("1969-12", "1970-11"), ("1973-11", "1975-03"), ("1980-01", "1980-07"),
        ("1981-07", "1982-11"), ("1990-07", "1991-03"), ("2001-03", "2001-11"),
        ("2007-12", "2009-06"), ("2020-02", "2020-04")]
NBER = NBER[1:]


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
    s = s.resample("ME").last() if how == "last" else s.resample("ME").mean()
    s.index = s.index.to_period("M").to_timestamp("M")
    return s[~s.index.duplicated(keep="last")]


cf = load("CFNAI")
cf3 = cf.rolling(3).mean()
pmi = load("US_ISM_PMI")
npmi = load("US_ISM_NON_PMI")
ip = load("INDPRO", how="last")
unrate = load("UNRATE", how="last")
spx = load("US_SPX", how="last")
spxF12 = spx.shift(-12) / spx - 1

print()
print("=" * 72)
print("A. 体制：CFNAI / ISM / IP")
print("=" * 72)
print(f"CFNAI n={len(cf)}（{cf.index.min().date()}→{cf.index.max().date()}）；"
      f"极值 [{cf.min():+.2f}（{cf.idxmin().date()}）, {cf.max():+.2f}（{cf.idxmax().date()}）]")
print("CFNAI-MA3 年代均值:", " ".join(
    f"{y}s:{cf3[(cf3.index.year >= y) & (cf3.index.year < y + 10)].mean():+.2f}"
    for y in range(1970, 2026, 10) if len(cf3[(cf3.index.year >= y) & (cf3.index.year < y + 10)])))
print(f"ISM 制造 n={len(pmi)}；当前 {pmi.iloc[-1]:.1f}（{pmi.index[-1].date()}）| <50 月占比 {(pmi < 50).mean():.0%} | "
      f"极值 [{pmi.min():.1f}（{pmi.idxmin().date()}）, {pmi.max():.1f}（{pmi.idxmax().date()}）]")
print("ISM 年代均值:", " ".join(f"{y}s:{pmi[(pmi.index.year >= y) & (pmi.index.year < y + 10)].mean():.1f}"
                                for y in range(1970, 2026, 10) if len(pmi[(pmi.index.year >= y) & (pmi.index.year < y + 10)])))
ipY = ip.pct_change(12) * 100
print(f"IP n={len(ip)}（{ip.index.min().date()}→{ip.index.max().date()}）；YoY n={len(ipY.dropna())}；"
      f"当前 {ipY.iloc[-1]:+.1f}% | 极值 [{ipY.min():+.1f}（{ipY.idxmin().date()}）, {ipY.max():+.1f}（{ipY.idxmax().date()}）]")

print()
print("=" * 72)
print("B. 主检（引擎候选）：CFNAI-MA3 官方带 → 标普 + 衰退捕捉")
print("=" * 72)
jb = pd.concat([cf3, spxF12], axis=1, keys=["v", "f"]).dropna()
print(f"可评 n={len(jb)}（{jb.index.min().date()}→{jb.index.max().date()}）| 当前 CFNAI {cf.iloc[-1]:+.2f} / MA3 {cf3.iloc[-1]:+.2f}")
for lab, m in (("<−0.7 衰退级增长", jb["v"] < -0.7), ("−0.7~−0.2 趋势下", (jb["v"] >= -0.7) & (jb["v"] < -0.2)),
               ("−0.2~+0.2 趋势中", (jb["v"] >= -0.2) & (jb["v"] <= 0.2)), (">+0.2 趋势上", jb["v"] > 0.2)):
    if m.sum():
        print(f"  {lab:16s} n={m.sum():3d}: 标普 12 月 {jb.loc[m, 'f'].median():+6.1%} | 正比例 {jb.loc[m, 'f'].gt(0).mean():.0%}")
mid = jb.index[len(jb) // 2]
for lab, sub in (("前半", jb[jb.index < mid]), ("后半", jb[jb.index >= mid])):
    for name, m in (("<−0.7", sub["v"] < -0.7), ("趋势下", (sub["v"] >= -0.7) & (sub["v"] < -0.2))):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 标普 {sub.loc[m, 'f'].median():+6.1%}/{sub.loc[m, 'f'].gt(0).mean():.0%}")
# NBER 捕捉（全史，不依赖标普窗口）
jc = pd.concat([cf3, load("USREC", how="last")], axis=1, keys=["v", "r"]).dropna()
caught = 0
for s, e in NBER:
    st, en = pd.Period(s, freq="M").to_timestamp("M"), pd.Period(e, freq="M").to_timestamp("M")
    win = jc[(jc.index >= st - pd.DateOffset(months=3)) & (jc.index <= en + pd.DateOffset(months=3))]
    if (win["v"] < -0.7).any():
        caught += 1
print(f"  NBER 衰退捕捉（±3 月窗内 MA3 <−0.7）：{caught}/{len(NBER)}")
fp_months = 0
g = ((jc["v"] < -0.7).astype(int).diff() == 1)
fp_months = sum(1 for d in jc.index[g] if not any(
    pd.Period(s, freq="M").to_timestamp("M") - pd.DateOffset(months=6) <= d <= pd.Period(e, freq="M").to_timestamp("M") + pd.DateOffset(months=6)
    for s, e in NBER))
print(f"  无衰退支持的 <−0.7 触发段：{fp_months} 个")

print()
print("=" * 72)
print("C. ISM 带 → 标普；PMI vs CFNAI 相位")
print("=" * 72)
jm = pd.concat([pmi, spxF12], axis=1, keys=["v", "f"]).dropna()
print(f"可评 n={len(jm)}（{jm.index.min().date()}→{jm.index.max().date()}）")
for lab, m in (("PMI <45 深衰", jm["v"] < 45), ("45–50 收缩", (jm["v"] >= 45) & (jm["v"] < 50)),
               ("50–55 扩张", (jm["v"] >= 50) & (jm["v"] < 55)), (">55 强", jm["v"] >= 55)):
    if m.sum():
        print(f"  {lab:12s} n={m.sum():3d}: 标普 12 月 {jm.loc[m, 'f'].median():+6.1%} | 正比例 {jm.loc[m, 'f'].gt(0).mean():.0%}")
midm = jm.index[len(jm) // 2]
for lab, sub in (("前半", jm[jm.index < midm]), ("后半", jm[jm.index >= midm])):
    m = sub["v"] < 45
    if m.sum():
        print(f"  {lab} 深衰: n={m.sum()}: 标普 {sub.loc[m, 'f'].median():+6.1%}/{sub.loc[m, 'f'].gt(0).mean():.0%}")
jx = pd.concat([pmi, cf3], axis=1).dropna()
print(f"  PMI vs CFNAI-MA3 ρ={jx.iloc[:,0].corr(jx.iloc[:,1], method='spearman'):+.2f}（n={len(jx)}，快慢信号一致性）")

print()
print("=" * 72)
print("D. 工业生产世纪腿：IP YoY → 标普/衰退")
print("=" * 72)
jd = pd.concat([ipY, spxF12], axis=1, keys=["v", "f"]).dropna()
print(f"可评 n={len(jd)}（{jd.index.min().date()}→{jd.index.max().date()}）")
for lab, m in (("IP YoY <−5% 深衰", jd["v"] < -5), ("−5~0 收缩", (jd["v"] >= -5) & (jd["v"] < 0)),
               ("0~+4 正常", (jd["v"] >= 0) & (jd["v"] < 4)), (">+4 景气", jd["v"] >= 4)):
    if m.sum():
        print(f"  {lab:14s} n={m.sum():3d}: 标普 12 月 {jd.loc[m, 'f'].median():+6.1%}/{jd.loc[m, 'f'].gt(0).mean():.0%}")
midd = jd.index[len(jd) // 2]
for lab, sub in (("前半", jd[jd.index < midd]), ("后半", jd[jd.index >= midd])):
    m = sub["v"] < -5
    if m.sum():
        print(f"  {lab} IP 深衰: n={m.sum()}: 标普 {sub.loc[m, 'f'].median():+6.1%}/{sub.loc[m, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("E. 机制：实体-劳动链 / 结构转移")
print("=" * 72)
ju = pd.concat([cf3, unrate.diff(6)], axis=1).dropna()
print(f"  CFNAI-MA3 vs 失业 6 月Δ ρ={ju.iloc[:,0].corr(ju.iloc[:,1], method='spearman'):+.2f}（n={len(ju)}，负=实体弱→失业升）")
jn = pd.concat([pmi, npmi], axis=1).dropna()
print(f"  ISM 制造 vs 非制造 ρ={jn.iloc[:,0].corr(jn.iloc[:,1], method='spearman'):+.2f}（n={len(jn)}）")
for lab, sub in (("1997–2007", jn[(jn.index <= "2007-12-31")]), ("2008–2026", jn[jn.index > "2007-12-31"])):
    if len(sub) > 12:
        print(f"    {lab}: ρ={sub.iloc[:,0].corr(sub.iloc[:,1], method='spearman'):+.2f}（n={len(sub)}，制造信号的结构衰减）")
# 制造 vs 非制造对标普的信息差（1997+）
jnm = pd.concat([npmi, spxF12], axis=1, keys=["v", "f"]).dropna()
for lab, m in (("非制 <45 深衰", jnm["v"] < 45), ("45–50", (jnm["v"] >= 45) & (jnm["v"] < 50)), (">55 强", jnm["v"] >= 55)):
    if m.sum():
        print(f"  {lab:12s} n={m.sum()}: 标普 {jnm.loc[m, 'f'].median():+6.1%}/{jnm.loc[m, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("F. 当前画像")
print("=" * 72)
print(f"CFNAI {cf.iloc[-1]:+.2f} / MA3 {cf3.iloc[-1]:+.2f}（{cf.index[-1].date()}，官方线 −0.70/−0.20）| "
      f"ISM 制造 {pmi.iloc[-1]:.1f}（{pmi.index[-1].date()}）| IP YoY {ipY.iloc[-1]:+.1f}%")
print(f"失业 {unrate.iloc[-1]:.1f}% | 标普 12 月已实现 {(spx.iloc[-1] / spx.iloc[-13] - 1):+.1%}")
