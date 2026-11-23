"""检验 106：美元周期族——56 年美元×商品×股×外储传导（零新数据，库内深矿）。

腿：BROAD_DOLLAR 广义贸易加权美元（2006+ 21 年日）、DEXJPUS 日元
（1971+ 56 年）、GBPUSD 英镑（1971+）、DEXUSEU 欧元（1999+）、
DEXCHUS 人民币（1981+ 45 年，H.10 比中间价深 13 年）；
联动腿：US_DE_10Y_SPREAD（1962+）、IMF_GOLD、v105 十四商品等权、
^GSPC、CN_SHCOMP、CN_FX_RESERVES（v103 外储）。
理论位：美元是全球资产的计价锚——(1) 美元周期结构（Volcker 超级美元
→ 广场协议 → 2002-11 弱美元 → 2011-）；(2) 美元→金/商品负传导
（v105 的 14 商品全是美元计价——美元周期是不是商品周期的镜像）；
(3) 美元→EM/中国（美元强=全球流动性收缩：外储承压？v103 联动）；
(4) 美元→美股（跨国盈利渠道）；(5) 美元 vs 利差（carry 锚）；
(6) 美元动量/水平诚实否定。
A. 时代：56 年美元压力指数（日元+英镑双边）+ 广义美元 2006+ 周期。
B. 美元带 → 金前瞻（长史 1992+ 压力指数 + 现代 2006+ 广义）。
C. 美元带 → 十四商品等权前瞻（v105 面板联动）。
D. 美元 → 上证 + 中国外储（ρ 联动 + 带前瞻）。
E. 美元带 → 标普前瞻。
F. 诚实否定：美元 vs 美德利差谁领先；美元动量；美元水平分位 → 金。
G. 当前画像。
运行：backend/.venv/bin/python3 research/batteries/validate106.py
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


dxy = load("BROAD_DOLLAR")                       # 2006+，上=强美元
jpy = load("DEXJPUS")                            # 1971+，上=强美元
gbp = load("GBPUSD")                             # 1971+，上=弱美元（$/£）
eur = load("DEXUSEU")                            # 1999+，上=弱美元（$/€）
cnyH10 = load("DEXCHUS")                         # 1981+，上=强美元
spread = load("US_DE_10Y_SPREAD")                # 1962+
gold = load("IMF_GOLD")
gspc = load("^GSPC")
sh = load("CN_SHCOMP")
fxr = load("CN_FX_RESERVES")
pc = {k: load(k) for k in COMMS}
gidx = pc["IMF_COPPER"].index
norm = pd.DataFrame({k: v.reindex(gidx) / v.dropna().iloc[0] for k, v in pc.items()})
ew = norm.mean(axis=1)
ew[norm.notna().sum(axis=1) < 12] = float("nan")   # 成分覆盖守卫（v105 教训）

# 56 年美元压力指数：日元（上=强）+ 英镑取逆（$/£ → £/$，上=强）——双边等权
press = ((jpy / jpy.iloc[0]) + (1 / gbp) / ((1 / gbp).iloc[0])).div(2).dropna()
dxy12 = (dxy / dxy.shift(12) - 1) * 100
press12 = (press / press.shift(12) - 1) * 100
goldF12 = gold.shift(-12) / gold - 1
ewF12 = ew.shift(-12) / ew - 1
gspcF12 = gspc.shift(-12) / gspc - 1
shF12 = sh.shift(-12) / sh - 1
fxr12 = (fxr / fxr.shift(12) - 1) * 100

print()
print("=" * 72)
print("A. 时代：56 年美元压力指数 + 广义美元 2006+ 周期")
print("=" * 72)
eras = [("布雷顿森林崩后", "1971-01", "1978-12"), ("Volcker 超级美元", "1979-01", "1985-02"),
        ("广场协议崩", "1985-03", "1987-12"), ("90 年代", "1988-01", "1995-04"),
        ("强势美元", "1995-05", "2002-02"), ("弱美元时代", "2002-03", "2011-04"),
        ("QE 后修复", "2011-05", "2016-12"), ("现代", "2017-01", "2026-12")]
for name, a, b in eras:
    seg = press.loc[a:b].dropna()
    if len(seg) > 12:
        print(f"  {name:10s} {seg.index[0].date()}→{seg.index[-1].date()}: {seg.min():.2f}~{seg.max():.2f}"
              f"（段内变 {(seg.iloc[-1] / seg.iloc[0] - 1) * 100:+.0f}%）")
seg = dxy.dropna()
runmax = seg.cummax()
dd = seg / runmax - 1
for lab, a, b in (("2008 危机顶", "2008-01", "2009-02"), ("2011 谷", "2011-01", "2011-12"),
                  ("2014-15 涨", "2014-01", "2015-03"), ("2022 顶", "2022-01", "2022-12")):
    w = dxy.loc[a:b].dropna()
    if len(w):
        print(f"  广义美元 {lab}: {w.min():.1f} → {w.max():.1f}（{(w.max() / w.min() - 1) * 100:+.0f}%）")
print(f"  广义美元当前 {dxy.iloc[-1]:.1f}（{dxy.index[-1].date()}），距 2022 后峰 {(dxy.iloc[-1] / dxy.loc['2021':].max() - 1) * 100:+.1f}%")

print()
print("=" * 72)
print("B. 美元带 → 金前瞻（长史压力指数 1992+ / 广义美元 2006+）")
print("=" * 72)
for lab, ser, tag in (("压力指数", press12, "1971+双边"), ("广义美元", dxy12, "2006+")):
    q = pd.concat([ser, goldF12], axis=1, keys=["v", "f"]).dropna()
    if len(q) < 60:
        continue
    print(f"  [{tag} n={len(q)}]")
    for bd, mm in (("美元强 >+8%", q["v"] > 8), ("稳 ±8%", (q["v"] >= -8) & (q["v"] <= 8)), ("美元弱 <-8%", q["v"] < -8)):
        if mm.sum() >= 8:
            print(f"    {bd:11s} n={mm.sum():3d}: 金 12 月 {q.loc[mm, 'f'].median():+6.1%}/{q.loc[mm, 'f'].gt(0).mean():.0%}"
                  f" | ρ(美元 12 月, 金 12 月后) {q['v'].corr(q['f']):+.2f}")

print()
print("=" * 72)
print("C. 美元带 → 十四商品等权前瞻（v105 面板联动，1992+）")
print("=" * 72)
q = pd.concat([press12, ewF12], axis=1, keys=["v", "f"]).dropna()
print(f"  压力指数 12 月 vs 商品等权 12 月后 ρ={q['v'].corr(q['f']):+.2f}（n={len(q)}）")
for bd, mm in (("美元强 >+8%", q["v"] > 8), ("稳 ±8%", (q["v"] >= -8) & (q["v"] <= 8)), ("美元弱 <-8%", q["v"] < -8)):
    if mm.sum() >= 8:
        print(f"    {bd:11s} n={mm.sum():3d}: 商品等权 12 月 {q.loc[mm, 'f'].median():+6.1%}/{q.loc[mm, 'f'].gt(0).mean():.0%}")
q2 = pd.concat([dxy12, ewF12], axis=1, keys=["v", "f"]).dropna()
if len(q2) > 60:
    print(f"  广义美元 vs 商品等权 ρ={q2['v'].corr(q2['f']):+.2f}（n={len(q2)}）")

print()
print("=" * 72)
print("D. 美元 → 上证 + 中国外储（EM 流动性传导）")
print("=" * 72)
q = pd.concat([dxy12, shF12], axis=1, keys=["v", "f"]).dropna()
for bd, mm in (("美元强 >+8%", q["v"] > 8), ("稳 ±8%", (q["v"] >= -8) & (q["v"] <= 8)), ("美元弱 <-8%", q["v"] < -8)):
    if mm.sum() >= 8:
        print(f"  上证 12 月 | {bd:11s} n={mm.sum():3d}: {q.loc[mm, 'f'].median():+6.1%}/{q.loc[mm, 'f'].gt(0).mean():.0%}")
jt = pd.concat([press12, fxr12], axis=1, keys=["d", "r"]).dropna()
print(f"  美元 12 月 vs 中国外储 12 月 ρ={jt['d'].corr(jt['r']):+.2f}（n={len(jt)}，1994+ 交集）"
      f"——美元强=中国外储承压？（v103 资本回流美国检验）")

print()
print("=" * 72)
print("E. 美元带 → 标普前瞻（跨国盈利渠道）")
print("=" * 72)
q = pd.concat([press12, gspcF12], axis=1, keys=["v", "f"]).dropna()
for bd, mm in (("美元强 >+8%", q["v"] > 8), ("稳 ±8%", (q["v"] >= -8) & (q["v"] <= 8)), ("美元弱 <-8%", q["v"] < -8)):
    if mm.sum() >= 8:
        print(f"  标普 12 月 | {bd:11s} n={mm.sum():3d}: {q.loc[mm, 'f'].median():+6.1%}/{q.loc[mm, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("F. 诚实否定：利差锚 / 美元动量 / 水平分位")
print("=" * 72)
sp12 = (spread / spread.shift(12)).dropna() * 0 + spread.diff(12)
jt = pd.concat([press12, sp12], axis=1, keys=["d", "s"]).dropna()
for k in (0, 6):
    q = pd.concat([sp12.shift(-k), press12], axis=1, keys=["s", "d"]).dropna()
    print(f"  美德利差 12 月增量 → {k} 月后美元 ρ={q['s'].corr(q['d']):+.2f}（n={len(q)}）")
q = pd.concat([dxy12, dxy.shift(-12) / dxy - 1], axis=1, keys=["v", "f"]).dropna()
for bd, mm in (("美元强 >+8%", q["v"] > 8), ("美元弱 <-8%", q["v"] < -8)):
    if mm.sum() >= 6:
        print(f"  美元动量 {bd:11s} n={mm.sum():3d}: 自身 12 月后 {q.loc[mm, 'f'].median():+6.1%}/{q.loc[mm, 'f'].gt(0).mean():.0%}"
              f"（延续还是反转）")
lv = pd.concat([dxy.rank(pct=True) * 100, goldF12.reindex(dxy.index)], axis=1, keys=["v", "f"]).dropna()
hi, lo = 80, 20
for bd, mm in ((f"高水平 >{hi} 分位", lv["v"] > hi), (f"低水平 <{lo} 分位", lv["v"] < lo)):
    if mm.sum() >= 6:
        print(f"  美元水平 {bd:12s} n={mm.sum():3d}: 金 12 月 {lv.loc[mm, 'f'].median():+6.1%}/{lv.loc[mm, 'f'].gt(0).mean():.0%}"
              f"（水平零信号第 8 例候选）")

print()
print("=" * 72)
print("G. 当前画像")
print("=" * 72)
print(f"  广义美元 {dxy.iloc[-1]:.1f} × 12 月 {dxy12.iloc[-1]:+.1f}% × 距 2021 后峰 {(dxy.iloc[-1] / dxy.loc['2021':].max() - 1) * 100:+.1f}%"
      f" × 日元 {jpy.iloc[-1]:.0f}（12 月 {(jpy / jpy.shift(12) - 1).iloc[-1] * 100:+.1f}%）"
      f" × 人民币 H10 {cnyH10.iloc[-1]:.2f}（12 月 {(cnyH10 / cnyH10.shift(12) - 1).iloc[-1] * 100:+.1f}%）"
      f" × 美德 10Y 利差 {spread.iloc[-1]:+.2f}pp × 金 {gold.iloc[-1]:.0f}")
