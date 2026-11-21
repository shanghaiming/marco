"""检验 60：铜博士双圈——沪铜价格 + 持仓微观结构（v56 四象限方法移植）。

铜 = 全球需求 + 中国信贷 + 金融属性三合一的宏观风向标。v38 立了
铜金比（价格端比值）；本族用主连双腿（CU0 收盘 + 持仓，2010+ 16 年）
把 v56 国债期货的持仓四象限方法移植到铜。
A. 铜价体制：年代分布、极值、当前 92400 的历史位置。
B. 铜博士前瞻力：铜 12 月动量 → 上证/PPI/螺纹 12 月前瞻。
C. 持仓四象限：cu12（价动量）× oi12（仓动量）中位分割 → 铜自身
   12 月前瞻（增仓牛市 vs 减仓逼空 vs 增仓投机 vs 减仓出清）。
D. 机制：铜 vs 金（金融属性）、vs 能源 v45、铜−螺纹 spread、
   沪铜 vs LME（IMF_COPPER）。
E. 半样本 + 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate60.py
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


cuD = load("CN_CU_CLOSE")
oiD = load("CN_CU_OI")
cu = cuD.resample("ME").last()
oi = oiD.resample("ME").last()
sh = load("CN_SHCOMP").resample("ME").last()
ppi = load("CN_PPI_YOY")
ppi.index = ppi.index.to_period("M").to_timestamp("M")
ppi = ppi[~ppi.index.duplicated(keep="last")]
rb = load("CN_REBAR_CLOSE").resample("ME").last()
au = load("CN_GOLD_CLOSE").resample("ME").last()
lme = load("IMF_COPPER")
lme.index = lme.index.to_period("M").to_timestamp("M")
lme = lme[~lme.index.duplicated(keep="last")]
en = load("CN_ENERGY_INDEX")
en.index = en.index.to_period("M").to_timestamp("M")
en = en[~en.index.duplicated(keep="last")]

cu12 = cu.pct_change(12)
oi12 = oi.pct_change(12)
cuF = cu.shift(-12) / cu - 1
shF = sh.shift(-12) / sh - 1
ppiF = ppi.shift(-12) - ppi
rbF = rb.shift(-12) / rb - 1

print()
print("=" * 72)
print("A. 铜价体制（沪铜主连，元/吨，月末）")
print("=" * 72)
print(f"样本 n={len(cu)} 月（{cu.index.min().date()}→{cu.index.max().date()}）")
print(f"中位 {cu.median():.0f} | 极值 [{cu.min():.0f}（{cu.idxmin().date()}）, {cu.max():.0f}（{cu.idxmax().date()}）]")
print(f"当前 {cu.iloc[-1]:.0f} = 全史 {((cu < cu.iloc[-1]).mean()):.0%} 分位")
print("年代均值:", " ".join(f"{y}:{g.mean():.0f}" for y, g in cu.groupby(cu.index.year)))
cuPct = cu.rolling(60, min_periods=48).apply(lambda x: float((x[:-1] < x[-1]).mean()), raw=True)

print()
print("=" * 72)
print("B. 铜博士前瞻力（铜 12 月动量 → 各资产 12 月前瞻）")
print("=" * 72)
bb = pd.concat([cu12, shF, ppiF, rbF], axis=1, keys=["m", "sh", "ppi", "rb"]).dropna()
print(f"可评 n={len(bb)}（{bb.index.min().date()}→{bb.index.max().date()}）")
for lab, m in (("深跌 <-20%", bb["m"] < -0.2), ("跌 -20~-5%", (bb["m"] >= -0.2) & (bb["m"] < -0.05)),
               ("平 -5~+5%", (bb["m"] >= -0.05) & (bb["m"] <= 0.05)), ("涨 +5~+20%", (bb["m"] > 0.05) & (bb["m"] <= 0.2)),
               ("强涨 >+20%", bb["m"] > 0.2)):
    if m.sum():
        print(f"  {lab:10s} n={m.sum():3d}: 上证 {bb.loc[m,'sh'].median():+6.1%} | PPIΔ {bb.loc[m,'ppi'].median():+5.1f}pp | 螺纹 {bb.loc[m,'rb'].median():+6.1%}")
mid = bb.index[len(bb) // 2]
for lab, sub in (("前半", bb[bb.index < mid]), ("后半", bb[bb.index >= mid])):
    for name, m in (("<-20%", sub["m"] < -0.2), (">+20%", sub["m"] > 0.2)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 上证 {sub.loc[m,'sh'].median():+6.1%} | 螺纹 {sub.loc[m,'rb'].median():+6.1%}")

print()
print("=" * 72)
print("C. 持仓四象限（v56 方法移植：价动量 × 仓动量中位分割 → 铜自身 12 月前瞻）")
print("=" * 72)
q = pd.concat([cu12, oi12, cuF], axis=1, keys=["m", "oi", "f"]).dropna()
mMed = q["m"].median()
oiMed = q["oi"].median()
print(f"中位线：价动量 {mMed:+.1%} | 仓动量 {oiMed:+.1%} | 可评 n={len(q)}")
quads = (
    ("增仓牛市（价↑仓↑）", (q["m"] > mMed) & (q["oi"] > oiMed)),
    ("减仓逼空（价↑仓↓）", (q["m"] > mMed) & (q["oi"] <= oiMed)),
    ("增仓投机（价↓仓↑）", (q["m"] <= mMed) & (q["oi"] > oiMed)),
    ("减仓出清（价↓仓↓）", (q["m"] <= mMed) & (q["oi"] <= oiMed)),
)
for lab, m in quads:
    if m.sum():
        pos = q.loc[m, "f"].gt(0).mean()
        print(f"  {lab}: n={m.sum():3d}: 铜前瞻中位 {q.loc[m,'f'].median():+6.1%} | 正比例 {pos:.0%}")
qmid = q.index[len(q) // 2]
for lab, sub in (("前半", q[q.index < qmid]), ("后半", q[q.index >= qmid])):
    for lname, m in quads:
        mm = m[sub.index]
        if mm.sum() >= 4:
            print(f"  {lab} {lname.split('（')[0]}: n={mm.sum():3d}: {sub.loc[mm,'f'].median():+6.1%}")
# 段级解剖（最强象限）
best = quads[1][1]
grp = (q.index.to_series().diff() > pd.Timedelta(days=95)).cumsum()
print("减仓逼空 episode 分段：")
for g, seg in q[best].groupby(grp[best]):
    print(f"  {seg.index.min().date()}→{seg.index.max().date()} n={len(seg)}: 前瞻中位 {seg['f'].median():+6.1%}")

print()
print("=" * 72)
print("D. 机制")
print("=" * 72)
cuG = cu / au  # 铜金比（v38 沪版）
print(f"铜 vs 金（同期 12 月涨幅）ρ={cu12.corr(au.pct_change(12), method='spearman'):+.2f}（金融属性同步器）")
print(f"铜 vs LME（IMF 月频 12 月涨幅）ρ={cu12.corr(lme.pct_change(12), method='spearman'):+.2f}（内外盘定价）")
print(f"铜 12 月动量 vs 能源指数同期 ρ={cu12.corr(en.pct_change(12), method='spearman'):+.2f}（商品 beta v45）")
print(f"铜 12 月动量 vs 螺纹同期 ρ={cu12.corr(rb.pct_change(12), method='spearman'):+.2f}（建筑需求 v46）")
spr = (cu.pct_change(12) - rb.pct_change(12)).dropna()
print(f"铜−螺纹 12 月 spread vs 上证 12 月 ρ={spr.corr(shF, method='spearman'):+.2f}（金融属性 vs 建筑需求谁带路）")
print(f"持仓 12 月动量 vs 两融 12 月增速 ρ={oi12.corr(load('CN_MARGIN_BALANCE').resample('ME').last().pct_change(12), method='spearman'):+.2f}（v43 杠杆资金）")

print()
print("=" * 72)
print("E. 当前画像")
print("=" * 72)
print(f"最新（{cu.index[-1].date()}）：铜 {cu.iloc[-1]:.0f} 元/吨（60 月 {cuPct.iloc[-1]:.0%} 分位，全史 {((cu < cu.iloc[-1]).mean()):.0%}）")
print(f"价 12 月动量 {cu12.iloc[-1]:+.1%} | 仓 12 月动量 {oi12.iloc[-1]:+.1%}")
curQ = "增仓牛市" if (cu12.iloc[-1] > mMed and oi12.iloc[-1] > oiMed) else \
       "减仓逼空" if (cu12.iloc[-1] > mMed and oi12.iloc[-1] <= oiMed) else \
       "增仓投机" if oi12.iloc[-1] > oiMed else "减仓出清"
print(f"当前象限：{curQ}")
print(f"2026 均值 {cu[cu.index.year == 2026].mean():.0f} vs 全史中位 {cu.median():.0f}")
