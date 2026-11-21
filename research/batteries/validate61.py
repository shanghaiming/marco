"""检验 61：沪银双圈——价格 + 持仓（2026 逼空崩塌微观结构第一现场）。

v52 立了国际金银比（GL 金/银，2026 银逼空 116.55→−64% 崩塌 GSR
急走阔）；v51 立了沪金溢价。本族用沪银主连双腿（AG0 收盘 + 持仓，
2012-05+ 176 月）看：银的高 beta 是不是持仓博弈的产物。
A. 银价体制：年代（2012-15 熊/2020-21 WFH/2024-26 逼空+崩塌）。
B. 银动量 → 上证/沪金/金银比前瞻（risk-on 高 beta 表达）。
C. 持仓四象限（第三代移植：铜失败于时代 beta，银如何？）。
D. 机制：沪金银银比 vs 国际 GSR、银 vs 金/铜（工业+货币双属性）。
E. 半样本 + 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate61.py
"""
import sqlite3
import warnings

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
    s = pd.Series(df["value"].astype(float).values,
                  index=pd.to_datetime(df["timestamp"], utc=True).dt.tz_convert(None))
    return s[~s.index.duplicated(keep="last")]


ag = load("CN_AG_CLOSE").resample("ME").last()
oi = load("CN_AG_OI").resample("ME").last()
au = load("CN_GOLD_CLOSE").resample("ME").last()
sh = load("CN_SHCOMP").resample("ME").last()
cu = load("CN_CU_CLOSE").resample("ME").last()
gl = load("GL_GOLD_COMEX")
gl.index = gl.index.to_period("M").to_timestamp("M")
gl = gl[~gl.index.duplicated(keep="last")]

ag12 = ag.pct_change(12)
oi12 = oi.pct_change(12)
agF = ag.shift(-12) / ag - 1
auF = au.shift(-12) / au - 1
shF = sh.shift(-12) / sh - 1
gsr = au * 1000 / ag  # 沪版金银比（金 元/克×1000 折千克 ÷ 银 元/千克）

print()
print("=" * 72)
print("A. 银价体制（沪银主连，元/千克，月末）")
print("=" * 72)
print(f"样本 n={len(ag)} 月（{ag.index.min().date()}→{ag.index.max().date()}）")
print(f"中位 {ag.median():.0f} | 极值 [{ag.min():.0f}（{ag.idxmin().date()}）, {ag.max():.0f}（{ag.idxmax().date()}）]")
print(f"当前 {ag.iloc[-1]:.0f} = 全史 {((ag < ag.iloc[-1]).mean()):.0%} 分位")
print("年代均值:", " ".join(f"{y}:{g.mean():.0f}" for y, g in ag.groupby(ag.index.year)))
print(f"沪版金银比：中位 {gsr.median():.1f} | 极值 [{gsr.min():.1f}（{gsr.idxmin().date()}）, {gsr.max():.1f}（{gsr.idxmax().date()}）] | 当前 {gsr.iloc[-1]:.1f}")

print()
print("=" * 72)
print("B. 银动量 → 前瞻（risk-on 高 beta？）")
print("=" * 72)
bb = pd.concat([ag12, shF, auF], axis=1, keys=["m", "sh", "au"]).dropna()
print(f"可评 n={len(bb)}（{bb.index.min().date()}→{bb.index.max().date()}）")
for lab, m in (("深跌 <-30%", bb["m"] < -0.3), ("跌 -30~-10%", (bb["m"] >= -0.3) & (bb["m"] < -0.1)),
               ("平 -10~+10%", (bb["m"] >= -0.1) & (bb["m"] <= 0.1)),
               ("涨 +10~+30%", (bb["m"] > 0.1) & (bb["m"] <= 0.3)), ("暴涨 >+30%", bb["m"] > 0.3)):
    if m.sum():
        print(f"  {lab:10s} n={m.sum():3d}: 上证 {bb.loc[m,'sh'].median():+6.1%} | 沪金 {bb.loc[m,'au'].median():+6.1%}")
mid = bb.index[len(bb) // 2]
for lab, sub in (("前半", bb[bb.index < mid]), ("后半", bb[bb.index >= mid])):
    for name, m in (("<-30%", sub["m"] < -0.3), (">+30%", sub["m"] > 0.3)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 上证 {sub.loc[m,'sh'].median():+6.1%} | 沪金 {sub.loc[m,'au'].median():+6.1%}")

print()
print("=" * 72)
print("C. 持仓四象限（第三代：价动量 × 仓动量中位 → 银自身 12 月前瞻）")
print("=" * 72)
q = pd.concat([ag12, oi12, agF], axis=1, keys=["m", "oi", "f"]).dropna()
mMed, oiMed = q["m"].median(), q["oi"].median()
print(f"中位线：价动量 {mMed:+.1%} | 仓动量 {oiMed:+.1%} | 可评 n={len(q)}")
quads = (
    ("增仓牛市", (q["m"] > mMed) & (q["oi"] > oiMed)),
    ("减仓逼空", (q["m"] > mMed) & (q["oi"] <= oiMed)),
    ("增仓投机", (q["m"] <= mMed) & (q["oi"] > oiMed)),
    ("减仓出清", (q["m"] <= mMed) & (q["oi"] <= oiMed)),
)
for lab, m in quads:
    if m.sum():
        print(f"  {lab}: n={m.sum():3d}: 银前瞻中位 {q.loc[m,'f'].median():+6.1%} | 正比例 {q.loc[m,'f'].gt(0).mean():.0%}")
qmid = q.index[len(q) // 2]
for lab, sub in (("前半", q[q.index < qmid]), ("后半", q[q.index >= qmid])):
    for lname, m in quads:
        mm = m[sub.index]
        if mm.sum() >= 4:
            print(f"  {lab} {lname}: n={mm.sum():3d}: {sub.loc[mm,'f'].median():+6.1%}")

print()
print("=" * 72)
print("D. 机制")
print("=" * 72)
print(f"银 vs 金（同期 12 月）ρ={ag12.corr(au.pct_change(12), method='spearman'):+.2f}（货币属性）")
print(f"银 vs 铜（同期 12 月）ρ={ag12.corr(cu.pct_change(12), method='spearman'):+.2f}（工业属性）")
print(f"沪金银银比 vs COMEX 金（同期 12 月）ρ={gsr.pct_change(12).corr(gl.pct_change(12), method='spearman'):+.2f}")
print(f"银 12 月动量 vs 上证同期 ρ={ag12.corr(sh.pct_change(12), method='spearman'):+.2f}（risk-on 同步器）")
gsrF = gsr.shift(-12) / gsr - 1
print(f"金银比 <60（银贵）后 12 月：金银比自身 {gsrF[gsr < 60].median():+.1%} | 沪金 {auF[gsr < 60].median():+.1%}（n={int((gsr < 60).sum())} 月，均值回归？）")
# B 补充：+10~30% 温和涨带半样本
for lab, sub in (("前半", bb[bb.index < mid]), ("后半", bb[bb.index >= mid])):
    m = (sub["m"] > 0.1) & (sub["m"] <= 0.3)
    if m.sum():
        print(f"  {lab} +10~30pct: n={m.sum()}: 上证 {sub.loc[m,'sh'].median():+6.1%}")
# C 补充：减仓出清 episode + 2026 崩塌段解剖
clr = quads[3][1]
grp = (clr != clr.shift()).cumsum()
print("减仓出清 episode 分段：")
for g, seg in q[clr].groupby(grp[clr]):
    print(f"  {seg.index.min().date()}→{seg.index.max().date()} n={len(seg)}: 银前瞻中位 {seg['f'].median():+6.1%}")
crash = ag["2025-06":"2026-11"]
print(f"2026 逼空崩塌现场：{crash.idxmax().date()} 峰 {crash.max():.0f} → {crash.index[-1].date()} {crash.iloc[-1]:.0f}（{crash.iloc[-1]/crash.max()-1:+.0%}）")
print(f"同期持仓 {oi.loc[crash.idxmax()]:.0f} → {oi.iloc[-1]:.0f}（{oi.iloc[-1]/oi.loc[crash.idxmax()]-1:+.0%}）")

print()
print("=" * 72)
print("E. 当前画像")
print("=" * 72)
agPct = ag.rolling(60, min_periods=48).apply(lambda x: float((x[:-1] < x[-1]).mean()), raw=True)
print(f"最新（{ag.index[-1].date()}）：银 {ag.iloc[-1]:.0f} 元/千克（60 月 {agPct.iloc[-1]:.0%} 分位，全史 {((ag < ag.iloc[-1]).mean()):.0%}）")
print(f"价 12 月动量 {ag12.iloc[-1]:+.1%} | 仓 12 月动量 {oi12.iloc[-1]:+.1%}")
curQ = "增仓牛市" if (ag12.iloc[-1] > mMed and oi12.iloc[-1] > oiMed) else \
       "减仓逼空" if (ag12.iloc[-1] > mMed and oi12.iloc[-1] <= oiMed) else \
       "增仓投机" if oi12.iloc[-1] > oiMed else "减仓出清"
print(f"当前象限：{curQ} | 沪金银银比 {gsr.iloc[-1]:.1f}（中位 {gsr.median():.1f}）")
print(f"2026 均值 {ag[ag.index.year == 2026].mean():.0f} vs 2024 均值 {ag[ag.index.year == 2024].mean():.0f}")
