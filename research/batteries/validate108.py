"""检验 108：金的三重锚族——动量锚×实际利率锚×体制切换（零新数据）。

v106 杀了美元锚（ρ+0.05），v107 发现金是 14 商品唯一动量商品（AR1+0.38）。
本族验剩下两根锚 + 三重结构：
腿：IMF_GOLD（1992-2026 主史）、DGS10（1962+ 月）、CPIAUCSL（平减/YoY）、
T10YIE 盈亏平衡通胀（2003+ → 市场实际利率 = DGS10−T10YIE）、^GSPC、
CN_GOLD_CLOSE 沪金 / CN_AG_CLOSE 沪银（2012+ 金银比）、
COMEX 金银（2016+）、v105 14 商品腿（动量规则交叉验证）。
A. 动量锚：金 12 月带动量带 → 自身前瞻；10 月均线趋势规则 vs 买入持有
   （并对油/铜/等权重跑同一规则——验证「金唯一」）。
B. 实际利率锚：事后实际利率 = 10Y−CPI YoY（1992+）与市场实际利率
   （2003+）；滚动 ρ 断代史（2022+ 脱钩测定）；水平带 → 金前瞻。
C. 金股结构：滚动 ρ；标普熊市带的金前瞻（危机对冲检验）。
D. 金银比：沪金/沪银 2012+ 比值极端 → 白银前瞻。
E. 体制切换：2022 前后参数表（波动/动量/利率敏感性/股相关）。
F. 诚实否定：金 10 年滚动实际回报分布（负十年频率）；通胀对冲长期检验。
G. 当前画像。
运行：backend/.venv/bin/python3 research/batteries/validate108.py
"""
import sqlite3
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
DB = "/home/muller/git/marco/backend/dev.db"

COMMS = ["IMF_GOLD", "IMF_COPPER", "IMF_ALUM", "IMF_NICKEL", "IMF_ZINC", "IMF_IRON",
         "IMF_OIL", "IMF_GASEU", "IMF_COAL", "IMF_WHEAT", "IMF_CORN", "IMF_SOYBEAN",
         "IMF_SUGAR", "IMF_COTTON"]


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
    if how == "D":
        return s[~s.index.duplicated(keep="last")]
    s = s.resample("ME").last()
    s.index = s.index.to_period("M").to_timestamp("M")
    return s[~s.index.duplicated(keep="last")]


gold = load("IMF_GOLD")
y10 = load("DGS10")
cpi = load("CPIAUCSL")
be = load("T10YIE")
gspc = load("^GSPC")
cnAu = load("CN_GOLD_CLOSE")
cnAg = load("CN_AG_CLOSE")
pc = {k: load(k) for k in COMMS}
gidx = pc["IMF_COPPER"].index
norm = pd.DataFrame({k: v.reindex(gidx) / v.dropna().iloc[0] for k, v in pc.items()})
ew = norm.mean(axis=1)
ew[norm.notna().sum(axis=1) < 12] = float("nan")

cpiYoy = (cpi / cpi.shift(12) - 1) * 100
real = (y10 - cpiYoy).dropna()                       # 事后实际利率 10Y
realMkt = (y10 - be).dropna()                        # 市场实际利率（盈亏平衡）2003+
gold12 = (gold / gold.shift(12) - 1) * 100
goldF12 = gold.shift(-12) / gold - 1
goldF36 = gold.shift(-36) / gold - 1
gspc12 = (gspc / gspc.shift(12) - 1) * 100
gret = gold.pct_change()


def ann(x):
    x = x.dropna()
    if len(x) < 24:
        return np.nan
    return (np.prod(1 + x) ** (12 / len(x)) - 1) * 100


def trend_rule(s):
    """10 月均线上方持有多头、下方空仓的月度收益 vs 买入持有。"""
    sig = (s > s.rolling(10).mean()).astype(float)
    r = s.pct_change()
    strat = (r * sig.shift(1)).dropna()
    bh = r.dropna()
    return ann(strat), ann(bh), sig.mean() * 100


print()
print("=" * 72)
print("A. 动量锚：金 12 月带 → 自身前瞻 12/24/36 月；趋势规则 vs 买入持有")
print("=" * 72)
q = pd.concat([gold12, goldF12, goldF36], axis=1, keys=["v", "f12", "f36"]).dropna()
for lab, mm in (("金强动量 >+20%", q["v"] > 20), ("金平 ±20%", (q["v"] >= -20) & (q["v"] <= 20)), ("金弱动量 <-20%", q["v"] < -20)):
    if mm.sum() >= 6:
        print(f"  {lab:13s} n={mm.sum():3d}: 12 月后 {q.loc[mm, 'f12'].median():+6.1%}/{q.loc[mm, 'f12'].gt(0).mean():.0%}"
              f" | 36 月后 {q.loc[mm, 'f36'].median():+6.1%}/{q.loc[mm, 'f36'].gt(0).mean():.0%}")
for name, s in (("金", gold), ("油", pc["IMF_OIL"]), ("铜", pc["IMF_COPPER"]), ("十四商品等权", ew)):
    a, b, t = trend_rule(s)
    print(f"  10 月均线规则[{name:7s}]: 策略 {a:+6.1f}%/y vs 持有 {b:+6.1f}%/y（超额 {a - b:+5.1f}pp，在场 {t:.0f}%）")

print()
print("=" * 72)
print("B. 实际利率锚：滚动 ρ 断代史 + 水平带 → 金前瞻")
print("=" * 72)
realD = real - real.shift(12)
roll = gold12.rolling(60).corr(realD).dropna()
for lab, a, b in (("1992-2002", "1992-01", "2002-12"), ("2003-2011", "2003-01", "2011-12"),
                  ("2012-2021", "2012-01", "2021-12"), ("2022-2026", "2022-01", "2026-12")):
    seg = roll.loc[a:b].dropna()
    if len(seg) > 24:
        print(f"  滚动 60 月 ρ(金 12 月, 实际利率 12 月增量) {a}: 中位 {seg.median():+.2f}（{seg.lt(0).mean():.0%} 月份为负）")
q = pd.concat([real, goldF12], axis=1, keys=["v", "f"]).dropna()
for lab, mm in (("高实际利率 >2%", q["v"] > 2), ("正 0~2%", (q["v"] >= 0) & (q["v"] <= 2)), ("负实际利率 <0%", q["v"] < 0)):
    if mm.sum() >= 8:
        print(f"  {lab:12s} n={mm.sum():3d}: 金 12 月后 {q.loc[mm, 'f'].median():+6.1%}/{q.loc[mm, 'f'].gt(0).mean():.0%}")
rM = realMkt - realMkt.shift(12)
qm = pd.concat([rM, gold12], axis=1, keys=["r", "g"]).dropna()
print(f"  市场实际利率（10Y−盈亏平衡 2003+）12 月增量 vs 金 12 月 ρ={qm['r'].corr(qm['g']):+.2f}（n={len(qm)}）")

print()
print("=" * 72)
print("C. 金股结构：滚动 ρ + 标普熊市带的金前瞻（危机对冲检验）")
print("=" * 72)
roll = gret.rolling(24).corr(gspc.pct_change()).dropna()
print(f"  滚动 24 月 ρ(金, 标普) 月收益：全史中位 {roll.median():+.2f}，2022 后中位 {roll.loc['2022':].median():+.2f}")
q = pd.concat([gspc12, goldF12], axis=1, keys=["v", "f"]).dropna()
mm = q["v"] < -15
if mm.sum() >= 5:
    print(f"  标普熊市带 12 月 <-15%（n={mm.sum()}）: 金 12 月后 {q.loc[mm, 'f'].median():+6.1%}/{q.loc[mm, 'f'].gt(0).mean():.0%}")
mm2 = q["v"] > 20
if mm2.sum() >= 5:
    print(f"  标普牛市带 12 月 >+20%（n={mm2.sum()}）: 金 12 月后 {q.loc[mm2, 'f'].median():+6.1%}/{q.loc[mm2, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("D. 金银比（沪金/沪银 2012+）：比值极端 → 白银前瞻")
print("=" * 72)
ratio = (cnAu * 1000 / cnAg).dropna()   # 沪金元/克 → 元/千克，对齐沪银口径（金银比 ≈ 80-90）
rq = ratio.rank(pct=True) * 100
agF12 = cnAg.shift(-12) / cnAg - 1
q = pd.concat([rq, agF12], axis=1, keys=["v", "f"]).dropna()
for lab, mm in ((f"金银比高位 >80 分位", q["v"] > 80), (f"金银比低位 <20 分位", q["v"] < 20)):
    if mm.sum() >= 6:
        print(f"  {lab:13s} n={mm.sum():3d}: 沪银 12 月后 {q.loc[mm, 'f'].median():+6.1%}/{q.loc[mm, 'f'].gt(0).mean():.0%}")
print(f"  当前金银比 {ratio.iloc[-1]:.0f}（{rq.iloc[-1]:.0f} 分位）")

print()
print("=" * 72)
print("E. 体制切换：2022 前后参数表")
print("=" * 72)
for lab, a, b in (("1992-2021 旧体制", "1992-01", "2021-12"), ("2022-2026 新体制", "2022-01", "2026-12")):
    g = gold.loc[a:b]
    g12seg = gold12.loc[a:b].dropna()
    rseg = pd.concat([gold12, realD], axis=1, keys=["g", "r"]).loc[a:b].dropna()
    eseg = pd.concat([gret, gspc.pct_change()], axis=1, keys=["g", "s"]).loc[a:b].dropna()
    print(f"  {lab}: 年波动 {gret.loc[a:b].std() * np.sqrt(12) * 100:.0f}% × 动量 AR1 {g12seg.autocorr(12):+.2f}"
          f" × 利率敏感性 ρ {rseg['g'].corr(rseg['r']):+.2f} × 股 ρ {eseg['g'].corr(eseg['s']):+.2f}"
          f" × 年化 {(g.iloc[-1] / g.iloc[0]) ** (12 / len(g)) - 1:+.1%}")

print()
print("=" * 72)
print("F. 诚实否定：金 10 年滚动实际回报分布 + 通胀对冲长期检验")
print("=" * 72)
gR = (gold / cpi.reindex(gold.index).ffill()).dropna()
r10 = ((gR / gR.shift(120)) ** (1 / 10) - 1).dropna() * 100
print(f"  10 年滚动实际年化：中位 {r10.median():+.1f}%，最差 {r10.min():+.1f}%，负十年占比 {r10.lt(0).mean():.0%}（n={len(r10)}）")
worst = r10.idxmin()
print(f"  最差十年窗口终点 {worst.date()}（对应 1996-2006 类长熊）")
q = pd.concat([cpiYoy, goldF12], axis=1, keys=["v", "f"]).dropna()
for lab, mm in ((f"高通胀 >4%", q["v"] > 4), (f"低通胀 <2%", q["v"] < 2)):
    if mm.sum() >= 8:
        print(f"  {lab:9s} n={mm.sum():3d}: 金 12 月后 {q.loc[mm, 'f'].median():+6.1%}/{q.loc[mm, 'f'].gt(0).mean():.0%}（短期通胀对冲检验）")

print()
print("=" * 72)
print("G. 当前画像")
print("=" * 72)
ma10ok = gold.iloc[-1] > gold.rolling(10).mean().iloc[-1]
print(f"  金 {gold.iloc[-1]:.0f}（{gold.index[-1].date()}）× 12 月 {gold12.iloc[-1]:+.1f}% × 10 月均线上方 {ma10ok}"
      f" × 事后实际利率 {real.iloc[-1]:+.2f}% × 市场实际利率 {realMkt.iloc[-1]:+.2f}%"
      f" × 金银比 {ratio.iloc[-1]:.0f}（{rq.iloc[-1]:.0f} 分位）"
      f" × 新体制年化 {(gold.loc['2022':].iloc[-1] / gold.loc['2022':].iloc[0]) ** (12 / len(gold.loc['2022':])) - 1:+.0%}/y")
