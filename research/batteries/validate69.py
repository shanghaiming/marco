"""检验 69：EPU 政策不确定性——第五因子（零新数据）。

EPU（Economic Policy Uncertainty，Baker-Bloom-Davis 指数，日频
1985+ 15298 行）在库里躺了整段研究史从未做主族。2025 年均值 384
= 全史最高（超 2020 疫情年的 303），2025-04 峰 561 超 2020-04 的
555——关税时代把它从背景噪声变成了主叙事。本族检验：
A. 体制与 episode：EPU 大尖峰年表、当前 95.6% 分位的位置。
B. 分位分档 → 标普 12 月前瞻（高不确定性 = 风险溢价补偿还是危险
   信号？半样本检验——美国文献结论是高 EPU 买点，验它）。
C. 急升动量 → 短端前瞻（买恐慌 v36 表亲）；EPU vs VIX 耦合度。
D. 机制：EPU vs 产能利用率/工业/降息反应/金价（不确定性对冲腿）。
E. 当前画像：95.6% 分位 × 股市新高的分歧。

运行：backend/.venv/bin/python3 research/batteries/validate69.py
"""
import sqlite3
import warnings

import pandas as pd

warnings.filterwarnings("ignore")
DB = "/home/muller/git/marco/backend/dev.db"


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
    s = pd.Series(df["value"].astype(float).values, index=ts.tz_convert(None))
    if how == "ME":
        s = s.resample("ME").mean()
    else:
        s = s.resample("ME").last()
    s.index = s.index.to_period("M").to_timestamp("M")
    return s[~s.index.duplicated(keep="last")]


epu = load("EPU")  # 月均（日频指数的月度口径与 BBD 原文一致）
spx = load("US_SPX", how="last")
vix = load("VIX", how="last")
capu = load("CAP_UTIL")
indpro = load("INDPRO", how="last")
ff = load("FEDFUNDS", how="last")
gold = load("IMF_GOLD", how="last")

spxF12 = spx.shift(-12) / spx - 1
spxF3 = spx.shift(-3) / spx - 1
spxF6 = spx.shift(-6) / spx - 1

print()
print("=" * 72)
print("A. EPU 体制与 episode（月均，1985+）")
print("=" * 72)
print(f"n={len(epu)} 月（{epu.index.min().date()}→{epu.index.max().date()}）")
print(f"极值 [{epu.min():.0f}（{epu.idxmin().date()}）, {epu.max():.0f}（{epu.idxmax().date()}）] | 当前 {epu.iloc[-1]:.0f}（{(epu < epu.iloc[-1]).mean():.0%} 分位）")
print("年均 top8:", " ".join(f"{y}:{v:.0f}" for y, v in epu.groupby(epu.index.year).mean().nlargest(8).items()))
ep = (epu > 250).astype(int)
epg = (ep != ep.shift()).cumsum()
print("大尖峰段（月均 >250，连续 ≥2 月）：")
for g, seg in epu[epu > 250].groupby(epg[epu > 250]):
    if len(seg) >= 2:
        print(f"  {seg.index.min().date()}→{seg.index.max().date()} n={len(seg)} 峰 {seg.max():.0f}")

print()
print("=" * 72)
print("B. 分位分档 → 标普 12 月前瞻（2004+ 共样本）")
print("=" * 72)
bb = pd.concat([epu, spxF12], axis=1, keys=["e", "f"]).dropna()
print(f"可评 n={len(bb)}（{bb.index.min().date()}→{bb.index.max().date()}）")
pct = bb["e"].rank(pct=True)
for lab, m in (("极高 >80 分位", pct > 0.8), ("偏高 60-80", (pct > 0.6) & (pct <= 0.8)),
               ("中带 40-60", (pct > 0.4) & (pct <= 0.6)), ("偏低 20-40", (pct > 0.2) & (pct <= 0.4)),
               ("极低 <20 分位", pct <= 0.2)):
    if m.sum():
        print(f"  {lab:11s} n={m.sum():3d}: 标普 12 月 {bb.loc[m,'f'].median():+6.1%} | 正比例 {bb.loc[m,'f'].gt(0).mean():.0%}")
mid = bb.index[len(bb) // 2]
for lab, sub in (("前半", bb[bb.index < mid]), ("后半", bb[bb.index >= mid])):
    sp = sub["e"].rank(pct=True)
    for name, m in (("极高 >80", sp > 0.8), ("极低 <20", sp <= 0.2)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 标普 {sub.loc[m,'f'].median():+6.1%} | 正比例 {sub.loc[m,'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("C. 急升动量 → 短端前瞻；EPU vs VIX")
print("=" * 72)
d3 = epu.diff(3)
cc = pd.concat([epu, d3, spxF3, spxF6, spxF12], axis=1, keys=["e", "d", "f3", "f6", "f12"]).dropna()
dq = cc["d"].rank(pct=True)
for lab, m in (("急升 top10%", dq > 0.9), ("急降 bot10%", dq <= 0.1)):
    if m.sum():
        print(f"  {lab}: n={m.sum():3d}: 3 月 {cc.loc[m,'f3'].median():+6.1%} | 6 月 {cc.loc[m,'f6'].median():+6.1%} | 12 月 {cc.loc[m,'f12'].median():+6.1%}")
vv = pd.concat([epu, vix], axis=1, keys=["e", "v"]).dropna()
print(f"  EPU vs VIX 同期 ρ（水平）={vv['e'].corr(vv['v'], method='spearman'):+.2f}；EPU 急升 vs VIX 急升 ρ={cc['d'].rank().corr(vv['v'].pct_change(3).reindex(cc.index).rank(), method='spearman'):+.2f}")

print()
print("=" * 72)
print("D. 机制：实体、政策与对冲腿")
print("=" * 72)
mc = pd.concat([epu, capu, indpro.pct_change(12), ff, gold.pct_change(12)], axis=1, keys=["e", "capu", "ip", "ff", "au"]).dropna()
print(f"  EPU vs 产能利用率同期 ρ={mc['e'].corr(mc['capu'], method='spearman'):+.2f}（高不确定性 = 产能闲置？）")
print(f"  EPU vs 工业生产 12 月动量同期 ρ={mc['e'].corr(mc['ip'], method='spearman'):+.2f}")
lag = mc["ff"].shift(-6) - mc["ff"]
mm = pd.concat([epu, lag], axis=1, keys=["e", "r"]).dropna()
hi = mm["e"] > mm["e"].quantile(0.8)
print(f"  EPU 高分位后 6 月政策利率变化: 中位 {mm.loc[hi,'r'].median():+.2f}pp（n={hi.sum()}）vs 其余 {mm.loc[~hi,'r'].median():+.2f}pp（n={(~hi).sum()}）——央行对不确定性的反应")
ga = pd.concat([epu, gold.pct_change(12)], axis=1, keys=["e", "au"]).dropna()
hi2 = ga["e"] > ga["e"].quantile(0.8)
print(f"  EPU 高分位期金价 12 月动量: 中位 {ga.loc[hi2,'au'].median():+.1%} vs 其余 {ga.loc[~hi2,'au'].median():+.1%}")

print()
print("=" * 72)
print("E. 当前画像")
print("=" * 72)
print(f"EPU 月均 {epu.iloc[-1]:.0f}（{epu.index[-1].date()}，{(epu < epu.iloc[-1]).mean():.0%} 分位）；2026 年均 {epu[epu.index.year == 2026].mean():.0f}（2025 全史最高 384、2020 疫情 303）")
print(f"VIX {vix.iloc[-1]:.1f}（{(vix < vix.iloc[-1]).mean():.0%} 分位）——股债波动与政策不确定性分歧度")
print(f"标普 12 月动量 {(spx.iloc[-1]/spx.iloc[-13]-1):+.1%}；2026 年内 {(spx[spx.index.year==2026].iloc[-1]/spx[spx.index.year==2025].iloc[-1]-1):+.1%}")
print("2025-26 EPU 路径: " + " ".join(f"{d.date()}:{v:.0f}" for d, v in epu[epu.index >= "2025-01"].items() if d.month in (3, 4, 11) or d.year == 2026))

print()
print("=" * 72)
print("F. 稳健性：expanding 分位（无前视）复验 + 极高段 episode 解剖")
print("=" * 72)
# expanding 分位：只用当月及以前的历史（≥60 月起算），排除全样本 rank 的前视
expPct = epu.expanding(min_periods=60).apply(lambda x: (x <= x.iloc[-1]).mean(), raw=False)
ff2 = pd.concat([expPct, spxF12], axis=1, keys=["p", "f"]).dropna()
print(f"可评 n={len(ff2)}（expanding ≥60 月，无前视口径）")
for lab, m in (("极高 >80%", ff2["p"] > 0.8), ("极低 <20%", ff2["p"] <= 0.2), ("其余", (ff2["p"] >= 0.2) & (ff2["p"] <= 0.8))):
    if m.sum():
        print(f"  {lab:9s} n={m.sum():3d}: 标普 12 月 {ff2.loc[m,'f'].median():+6.1%} | 正比例 {ff2.loc[m,'f'].gt(0).mean():.0%}")
midf = ff2.index[len(ff2) // 2]
for lab, sub in (("前半", ff2[ff2.index < midf]), ("后半", ff2[ff2.index >= midf])):
    m = sub["p"] > 0.8
    if m.sum():
        print(f"  {lab} 极高: n={m.sum():3d}: 标普 {sub.loc[m,'f'].median():+6.1%} | 正比例 {sub.loc[m,'f'].gt(0).mean():.0%}")
# 极高段（全样本 >80 分位连续 ≥3 月）段尾后 12 月
hiv = (pct > 0.8).astype(int)
hig = ((hiv != hiv.shift())).cumsum()
print("极高段（>80 分位连续 ≥3 月）段尾后 12 月标普：")
for g, seg in bb[pct > 0.8].groupby(hig[pct > 0.8]):
    if len(seg) >= 3:
        f = spxF12.loc[seg.index[-1]] if seg.index[-1] in spxF12.index else float("nan")
        print(f"  {seg.index.min().date()}→{seg.index.max().date()} n={len(seg)}: {f:+.1%}")

print()
print("=" * 72)
print("G. 条件精化：EPU 极高 × 估值（解释 2025 段弱化）")
print("=" * 72)
# Buffett 指标 = 权益市值/GDP，expanding 分位做估值腿
mv = load("CORP_EQUITY_MV", how="last")
gdp = load("GDP", how="last")
buff = (mv / gdp).dropna()
buffPct = buff.expanding(min_periods=60).apply(lambda x: (x <= x.iloc[-1]).mean(), raw=False)
gg = pd.concat([expPct, buffPct, spxF12], axis=1, keys=["e", "b", "f"]).dropna()
print(f"可评 n={len(gg)}（Buffett 腿 1945+ 与 EPU/SPX 共样本）")
for lab, m in (("极高×低估值 b<50%", (gg["e"] > 0.8) & (gg["b"] < 0.5)),
               ("极高×高估值 b≥50%", (gg["e"] > 0.8) & (gg["b"] >= 0.5)),
               ("极低×低估值", (gg["e"] <= 0.2) & (gg["b"] < 0.5)),
               ("极低×高估值", (gg["e"] <= 0.2) & (gg["b"] >= 0.5))):
    if m.sum():
        print(f"  {lab:13s} n={m.sum():3d}: 标普 12 月 {gg.loc[m,'f'].median():+6.1%} | 正比例 {gg.loc[m,'f'].gt(0).mean():.0%}")
midg2 = gg.index[len(gg) // 2]
for lab, sub in (("前半", gg[gg.index < midg2]), ("后半", gg[gg.index >= midg2])):
    m = (sub["e"] > 0.8) & (sub["b"] >= 0.5)
    if m.sum():
        print(f"  {lab} 极高×高估值: n={m.sum():3d}: 标普 {sub.loc[m,'f'].median():+6.1%} | 正比例 {sub.loc[m,'f'].gt(0).mean():.0%}")
print(f"当前 Buffett 分位 {buffPct.iloc[-1]:.0%}（{buff.index[-1].date()}）——2025-26 EPU 极高段所处的估值底座")
