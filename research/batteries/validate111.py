"""检验 111：总记分卡族——40 条规则的合成风险分（收官族，零新数据）。

v4-v110 建了 40 条记分卡规则；v100 组过 8 旗共振计。本族做终整合：
把可月度化的主要旗收敛成一个复合风险分 R = 危险旗比例 − 恐慌旗比例，
回测 R → 股前瞻、动态仓位规则、时间线，并诚实标注冗余与拟合风险。
危险旗（过热/毒带类）：D1 油毒 WTI 12M>+20%（v95）D2 IP 过热 ≥+5%（v98）
D3 家庭信贷热 >8%（v99）D4 储蓄透支 <3%（v99）D5 估值棘轮 BUFFETT 全史
分位 >95%（v92）D6 资本份额 >12.5%GDP（v90）D7 核心剪刀差 >+1.5pp（v89）
D8 曲线倒挂 2s10s<0（v85）D9 对冲失效 ρ>+0.2（v110）。
恐慌旗（买点类）：P1 VIX>40（v36）P2 股深跌 12M<-20%（v36/104）
P3 利差危机 BAA−AAA>2.5pp（v97）P4 商品崩 12M<-30%（v105，油铜金迷你等权
代理）P5 深收缩 IP<-5%（v98）。
腿：全库月度化（日线腿 ME 末值），股票腿 CORP_EQUITY_MV（1945+，至 2026-04）。
A. 旗清单与覆盖。B. R 五分位 → 股 12 月前瞻单调性。
C. D 计数/P 计数分档 → 前瞻。D. R 时间线（年代高峰识别）。
E. 动态仓位回测：weight = 1 − 0.5·max(0, R) vs 全持。
F. 诚实否定：旗间相关冗余、样本内拟合警告、弱旗合并教训。
G. 当前读数。
运行：backend/.venv/bin/python3 research/batteries/validate111.py
"""
import sqlite3
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
DB = "/home/muller/git/marco/backend/dev.db"


def load(code) -> pd.Series:
    con = sqlite3.connect(DB)
    df = pd.read_sql(
        """SELECT t.timestamp, t.value FROM time_series t
        JOIN series_metadata s ON t.series_id=s.id JOIN indicator i ON s.indicator_id=i.id
        WHERE i.code=? ORDER BY t.timestamp""", con, params=(code,))
    con.close()
    ts = pd.DatetimeIndex(pd.to_datetime(df["timestamp"], utc=True))
    s = pd.Series(df["value"].astype(float).values, index=ts.tz_convert(None)).dropna()
    s = s.resample("ME").last()
    s.index = s.index.to_period("M").to_timestamp("M")
    return s[~s.index.duplicated(keep="last")]


mv = load("CORP_EQUITY_MV")
mv = mv.reindex(pd.date_range(mv.index.min(), mv.index.max(), freq="ME")).ffill()
wti = load("WTI")
ip = load("INDPRO")
cc = load("CONSUMER_CREDIT")
ps = load("PSAVERT")
bf = load("BUFFETT")
prof = load("CORP_PROFITS")
gdp = load("GDP")
core = load("CPILFESL")
cpi = load("CPIAUCSL")
y2 = load("DGS2")
y10 = load("DGS10")
baa = load("BAA_YIELD")
aaa = load("AAA_YIELD")
vix = load("VIX")
oil = load("IMF_OIL")
cu = load("IMF_COPPER")
au = load("IMF_GOLD")
rec = load("USREC")

gidx = mv.loc["1990":].index          # 合成窗 1990-01 → 2026-04
s12 = (mv / mv.shift(12) - 1) * 100
fwd = (mv.shift(-12) / mv - 1) * 100
ipYoy = ip.pct_change(12) * 100
ccYoy = cc.pct_change(12) * 100
coreVsAll = (core.pct_change(12) - cpi.pct_change(12)) * 100
bfPct = bf.expanding().rank(pct=True) * 100
share = (prof / gdp.reindex(prof.index).ffill()) * 100
curve = (y10 - y2).reindex(gidx).ffill()   # 10Y−2Y；<0 为倒挂
ew3 = pd.concat([(oil / oil.iloc[0]), (cu / cu.iloc[0]), (au / au.iloc[0])], axis=1).mean(axis=1)
ew312 = (ew3 / ew3.shift(12) - 1) * 100
b10 = y10.shift(1) / 12 / 100 - 8 * (y10 - y10.shift(1)) / 100
rho36 = mv.pct_change().rolling(36).corr(b10)

D = pd.DataFrame({
    "D1油毒": (wti.pct_change(12) * 100 > 20).astype(float),
    "D2IP过热": (ipYoy >= 5).astype(float),
    "D3信贷热": (ccYoy > 8).astype(float),
    "D4储蓄透支": (ps < 3).astype(float),
    "D5估值棘轮": (bfPct > 95).astype(float),
    "D6资本份额": (share > 12.5).astype(float),
    "D7剪刀差": (coreVsAll > 1.5).astype(float),
    "D8曲线倒挂": (curve < 0).astype(float),
    "D9对冲失效": (rho36 > 0.2).astype(float),
}).reindex(gidx)
P = pd.DataFrame({
    "P1VIX恐慌": (vix > 40).astype(float),
    "P2股深跌": (s12 < -20).astype(float),
    "P3利差危机": ((baa - aaa) > 2.5).astype(float),
    "P4商品崩": (ew312 < -30).astype(float),
    "P5深收缩": (ipYoy < -5).astype(float),
}).reindex(gidx)
Dna = D.notna()
Pna = P.notna()
Dsum = D.sum(axis=1, skipna=True)
Psum = P.sum(axis=1, skipna=True)
R = Dsum / Dna.sum(axis=1) - Psum / Pna.sum(axis=1)

print()
print("=" * 72)
print("A. 旗清单与覆盖（1990-2026 合成窗）")
print("=" * 72)
for c in D.columns:
    v = D[c].dropna()
    print(f"  {c}: 覆盖 {v.index[0].date()}→{v.index[-1].date()}（n={len(v)}）触发 {v.sum():.0f} 月（{v.mean():.1%}）")
for c in P.columns:
    v = P[c].dropna()
    print(f"  {c}: 覆盖 {v.index[0].date()}→{v.index[-1].date()}（n={len(v)}）触发 {v.sum():.0f} 月（{v.mean():.1%}）")

print()
print("=" * 72)
print("B. 复合风险分 R = 危险比例 − 恐慌比例 → 股 12 月前瞻（五分位单调性）")
print("=" * 72)
q = pd.concat([R.rename("R"), fwd.rename("f")], axis=1).dropna()
qs = pd.qcut(q["R"], 5, labels=False, duplicates="drop")
order = sorted(qs.dropna().unique())
for k in order:
    mm = qs == k
    print(f"  R 五分位第 {k + 1} 档: n={mm.sum():4d}: 股 12 月后 {q.loc[mm, 'f'].median():+6.1f}%/{q.loc[mm, 'f'].gt(0).mean():.0%}")
print(f"  Spearman ρ(R, 前瞻) = {q['R'].corr(q['f'], method='spearman'):+.2f}（单调性总检）")
q2 = pd.concat([R.rename("R"), rec.rename("r")], axis=1).dropna()
top = q2["R"] > q2["R"].quantile(0.9)
rec12 = rec.reindex(q2.index).ffill().rolling(12).max().shift(-12)
print(f"  R>90 分位后 12 月内入衰退概率 {rec12.loc[top].mean():.0%} vs 全样本 {rec12.mean():.0%}")

print()
print("=" * 72)
print("C. D 计数 / P 计数分档 → 股 12 月前瞻")
print("=" * 72)
q = pd.concat([Dsum.rename("D"), Psum.rename("P"), fwd.rename("f")], axis=1).dropna()
for d in range(0, 6):
    mm = q["D"] == d
    if mm.sum() > 15:
        print(f"  危险旗 {d} 面: n={mm.sum():4d}: 股 12 月后 {q.loc[mm, 'f'].median():+6.1f}%/{q.loc[mm, 'f'].gt(0).mean():.0%}")
for p in range(0, 4):
    mm = q["P"] == p
    if mm.sum() > 15:
        print(f"  恐慌旗 {p} 面: n={mm.sum():4d}: 股 12 月后 {q.loc[mm, 'f'].median():+6.1f}%/{q.loc[mm, 'f'].gt(0).mean():.0%}")
mmP = q["P"] >= 2
if mmP.sum() > 5:
    print(f"  恐慌旗 ≥2 面: n={mmP.sum():4d}: 股 12 月后 {q.loc[mmP, 'f'].median():+6.1f}%/{q.loc[mmP, 'f'].gt(0).mean():.0%}（v100 买点共振复证）")
mmD = q["D"] >= 4
if mmD.sum() > 5:
    print(f"  危险旗 ≥4 面: n={mmD.sum():4d}: 股 12 月后 {q.loc[mmD, 'f'].median():+6.1f}%/{q.loc[mmD, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("D. R 时间线：年代均值 + 历史高峰")
print("=" * 72)
Ra = R.dropna()
for lab, a, b in (("1990s", "1990", "1999"), ("2000s", "2000", "2009"), ("2010s", "2010", "2019"), ("2020s", "2020", "2026")):
    seg = Ra.loc[a:b]
    print(f"  {lab}: R 均值 {seg.mean():+.2f} × 峰 {seg.max():+.2f}（{seg.idxmax().date()}）")
hi = Ra > 0.5
print(f"  R>0.5 的月份分布：{hi.sum()} 月，其中 {Ra.loc[hi].index.year.value_counts().head(6).to_dict()}")

print()
print("=" * 72)
print("E. 动态仓位回测：weight = 1 − 0.5·max(0, R) vs 全持（1990-2026，月再平衡）")
print("=" * 72)
r = mv.pct_change().loc["1990":].dropna()
w = (1 - 0.5 * R.clip(lower=0)).reindex(r.index).ffill().dropna()
common = r.index.intersection(w.index)
strat = (r.loc[common] * w.loc[common].shift(1)).dropna()
bh = r.loc[common]
annS = (np.prod(1 + strat) ** (12 / len(strat)) - 1) * 100
annB = (np.prod(1 + bh) ** (12 / len(bh)) - 1) * 100
volS = strat.std() * np.sqrt(12) * 100
volB = bh.std() * np.sqrt(12) * 100
ddS = ((1 + strat).cumprod() / (1 + strat).cumprod().cummax() - 1).min() * 100
ddB = ((1 + bh).cumprod() / (1 + bh).cumprod().cummax() - 1).min() * 100
print(f"  去风险规则: 年化 {annS:+.1f}% × 波动 {volS:.1f}% × 最大回撤 {ddS:.1f}%（均仓位 {w.loc[common].mean():.2f}）")
print(f"  全持对照 : 年化 {annB:+.1f}% × 波动 {volB:.1f}% × 最大回撤 {ddB:.1f}%")
print(f"  风险调整: 规则 {annS / volS:.2f} vs 全持 {annB / volB:.2f}（夏普式，无利率腿）")

print()
print("=" * 72)
print("F. 诚实否定：旗间冗余 + 拟合警告")
print("=" * 72)
allF = pd.concat([D, P], axis=1)
cm = allF.corr()
iu = np.triu_indices(len(cm), 1)
vals = cm.values[iu]
vals = vals[~np.isnan(vals)]
k = int(np.nanargmax(cm.values[iu]))
print(f"  14 旗两两相关（去对角）：均值 {np.nanmean(vals):+.2f} × 最大 {np.nanmax(vals):+.2f}"
      f"（{allF.columns[iu[0][k]]} ↔ {allF.columns[iu[1][k]]}）")
both = (Dsum > 0) & (Psum > 0)
print(f"  危险/恐慌旗同时点亮月：{both.mean():.1%}（重叠度——v100 教训：弱旗强旗合并会抹平差异）")
print("  拟合警告：阈值取自各族原检验（样本内），本族未重新优化——R 的前瞻单调性若在")
print("  样本外衰减一半仍是可用的风险仪表；但把 R 当收益预测器是过度拟合（B 节 ρ 就是答案）。")

print()
print("=" * 72)
print("G. 当前读数（各旗面板 + R）")
print("=" * 72)
lastD = {c: D[c].iloc[-1] for c in D.columns}
lastP = {c: P[c].iloc[-1] for c in P.columns}
onD = [c for c, v in lastD.items() if v == 1]
onP = [c for c, v in lastP.items() if v == 1]
print(f"  危险旗亮 {len(onD)}/9：{'、'.join(onD) if onD else '无'}")
print(f"  恐慌旗亮 {len(onP)}/5：{'、'.join(onP) if onP else '无'}")
print(f"  R = {R.iloc[-1]:+.2f}（{R.quantile(0.9):+.2f} = 90 分位线）× 数据月 {gidx[-1].date()}")
