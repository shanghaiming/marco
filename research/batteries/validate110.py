"""检验 110：股债相关体制族——分散化的生与死（零新数据）。

资产配置轴最后一块未检拼图：股债相关性本身。60/40 的整个存在理由
是「股灾时债券涨」，但这只在特定体制下成立。
腿：DGS10/DGS5（1962+ 月）× CPIAUCSL（通胀体制）× CORP_EQUITY_MV
（1945+ 非农企业市值，长史股票代理，v92/v100 同款）× ^GSPC（2004+ 现代腿）
× USREC × T10YIE（实际利率拆分）× IMF_GOLD（双杀月金检验）。
债券月收益用常数久期近似构造：ret = y/12 − D·Δy（10Y 用 D=8，5Y 用 D=4.5）。
A. 体制史：滚动 36 月 ρ(股, 债) 断代——教科书说 2000 后变负，何时/为何。
B. 通胀条件化：CPI YoY 分带下的条件相关 + 股债双杀月频率
   （通胀打双杀 vs 增长冲击打股救债）。
C. 60/40 解剖：正/负相关体制下的波动与最差月；股灾月债券条件收益断代
   （1998/2008/2020 对冲成功 vs 2022 失败的利率体制裁决）。
D. 相关的可预测性：ρ 自身 AR1（体制持续性）；通胀带 → 未来 36 月 ρ。
E. 可操作规则：对冲健康分位 → 60/40 前瞻；股债双杀月 → 金前瞻（v108 接力）。
F. 诚实否定：ρ 对股票前瞻本身无信号？CMV 月度平滑代理的局限标注。
G. 当前画像。
运行：backend/.venv/bin/python3 research/batteries/validate110.py
"""
import sqlite3
import warnings

import numpy as np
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
    s = pd.Series(df["value"].astype(float).values, index=ts.tz_convert(None)).dropna()
    if how == "D":
        return s[~s.index.duplicated(keep="last")]
    s = s.resample("ME").last()
    s.index = s.index.to_period("M").to_timestamp("M")
    return s[~s.index.duplicated(keep="last")]


y10 = load("DGS10")
y5 = load("DGS5")
cpi = load("CPIAUCSL")
mv = load("CORP_EQUITY_MV")
# MV 是季度点（Z.1 表）→ 月度网格 ffill（F 节标注平滑局限）
mv = mv.reindex(pd.date_range(mv.index.min(), mv.index.max(), freq="ME")).ffill()
gspc = load("^GSPC")
rec = load("USREC").reindex(y10.index).ffill()
gold = load("IMF_GOLD")
cpiYoy = (cpi / cpi.shift(12) - 1) * 100


def bond_ret(y, dur):
    """常数久期近似月度总回报（百分点收益率 → 小数回报）。"""
    return y.shift(1) / 12 / 100 - dur * (y - y.shift(1)) / 100


b10 = bond_ret(y10, 8.0)     # 常数久期 10Y 债
b5 = bond_ret(y5, 4.5)       # 对照：中久期
sret = mv.pct_change()       # 长史股票代理（月度平滑，F 节标注局限）
gret = gspc.pct_change()     # 现代腿 2004+

print()
print("=" * 72)
print("A. 体制史：滚动 36 月 ρ(股月收益, 10Y 债月收益) 断代")
print("=" * 72)
roll = sret.rolling(36).corr(b10).dropna()
for lab, a, b in (("1965-1974 通胀乱世", "1965-01", "1974-12"), ("1975-1984 沃尔克", "1975-01", "1984-12"),
                  ("1985-1996 大缓和前夜", "1985-01", "1996-12"), ("1997-2007 亚洲危机-科网", "1997-01", "2007-12"),
                  ("2008-2021 对冲黄金时代", "2008-01", "2021-12"), ("2022-2026 通胀回潮", "2022-01", "2026-12")):
    seg = roll.loc[a:b].dropna()
    if len(seg) > 12:
        print(f"  {lab:18s}: 滚动 ρ 中位 {seg.median():+.2f}（负月占比 {seg.lt(0).mean():.0%}）")
rollG = gret.rolling(36).corr(b10.reindex(gret.index)).dropna()
print(f"  现代腿对照（^GSPC 2007+）：全窗中位 {rollG.median():+.2f}，2022 后中位 {rollG.loc['2022':].median():+.2f}")
print(f"  久期对照（5Y 债，1965+）：滚动 ρ 中位 {sret.rolling(36).corr(b5).dropna().median():+.2f}（与 10Y 同号即可）")

print()
print("=" * 72)
print("B. 通胀条件化：CPI YoY 分带 → 条件相关 + 股债双杀月频率")
print("=" * 72)
q = pd.concat([sret.rename("s"), b10.rename("b"), cpiYoy.rename("i")], axis=1).dropna()
for lab, mm in (("低通胀 <2%", q["i"] < 2), ("中通胀 2~4%", (q["i"] >= 2) & (q["i"] < 4)), ("高通胀 >4%", q["i"] >= 4)):
    seg = q.loc[mm]
    bothDown = ((seg["s"] < 0) & (seg["b"] < 0)).mean()
    crash = seg["s"] < -0.02   # MV 平滑代理：2% 阈 ≈ 真实股指 4-5%
    print(f"  {lab:11s} n={mm.sum():4d}: 条件 ρ {seg['s'].corr(seg['b']):+.2f} × 股债双杀月 {bothDown:.1%}"
          f" × 股灾月债券条件收益 {seg.loc[crash, 'b'].median() if crash.sum() > 5 else float('nan'):+.2%}"
          f"（n={crash.sum()}）")

print()
print("=" * 72)
print("C. 60/40 解剖：相关体制分档 → 组合波动/最差月；股灾月债券断代")
print("=" * 72)
r6040 = 0.6 * q["s"] + 0.4 * q["b"]
regime = roll.reindex(q.index).ffill()
for lab, mm in (("对冲黄金期 ρ<-0.2", regime < -0.2), ("中性 -0.2~+0.2", (regime >= -0.2) & (regime <= 0.2)), ("对冲失效期 ρ>+0.2", regime > 0.2)):
    seg = q.loc[mm]
    seg6 = r6040.loc[mm]
    if mm.sum() > 24:
        print(f"  {lab:15s} n={mm.sum():4d}: 60/40 月波动 {seg6.std() * np.sqrt(12) * 100:.1f}% × 最差月 {seg6.min():+.1%}"
              f" × 年化 {(1 + seg6).prod() ** (12 / len(seg6)) - 1:+.1%} × 双杀月 {((seg['s'] < 0) & (seg['b'] < 0)).mean():.1%}")
for lab, a, b in (("1965-1981 高利率时代", "1965-01", "1981-12"), ("1982-2007 长牛市", "1982-01", "2007-12"),
                  ("2008-2021 QE 时代", "2008-01", "2021-12"), ("2022-2026 通胀回潮", "2022-01", "2026-12")):
    seg = q.loc[a:b]
    c = seg.loc[seg["s"] < -0.025, "b"]
    if len(c) >= 3:
        print(f"  股灾月（MV 代理 <-2.5%）[{lab}]: n={len(c)}: 债券条件中位 {c.median():+.2%}/胜率 {c.gt(0).mean():.0%}")
qm = pd.concat([gret.rename("s"), b10.reindex(gret.index).rename("b")], axis=1).dropna()
c = qm.loc[qm["s"] < -0.04, "b"]
print(f"  现代腿股灾月（GSPC <-4%，2004+）: n={len(c)}: 债券条件中位 {c.median():+.2%}/胜率 {c.gt(0).mean():.0%}"
      f"；2022 后 n={int((qm['s'] < -0.04).loc['2022':].sum())}：{qm.loc[(qm['s'] < -0.04) & (qm.index >= '2022'), 'b'].median() if (qm['s'] < -0.04).loc['2022':].sum() else float('nan'):+.2%}")

print()
print("=" * 72)
print("D. 相关的可预测性：ρ 自身 AR1 + 通胀带 → 未来 36 月 ρ")
print("=" * 72)
r3 = roll.resample("QE").last()
print(f"  滚动 ρ 季度 AR1: {r3.autocorr(1):+.2f} / AR4: {r3.autocorr(4):+.2f}（体制持续性）")
fut = roll.shift(-36)
qq = pd.concat([cpiYoy.rename("i"), roll.rename("r"), fut.rename("f")], axis=1).dropna()
for lab, mm in (("低通胀 <2%", qq["i"] < 2), ("中通胀 2~4%", (qq["i"] >= 2) & (qq["i"] < 4)), ("高通胀 >4%", qq["i"] >= 4)):
    if mm.sum() > 24:
        print(f"  {lab:11s}: 当前 ρ 中位 {qq.loc[mm, 'r'].median():+.2f} → 36 月后 ρ 中位 {qq.loc[mm, 'f'].median():+.2f}")

print()
print("=" * 72)
print("E. 可操作规则：对冲健康度 → 60/40 前瞻；股债双杀月 → 金前瞻")
print("=" * 72)
fwd12 = r6040.shift(-12).rolling(12).sum()   # t 时刻值 = 此后 12 个月收益和
for lab, mm in (("对冲失效期 ρ>+0.2", regime > 0.2), ("对冲黄金期 ρ<-0.2", regime < -0.2)):
    seg = pd.concat([fwd12.rename("f")], axis=1).loc[mm].dropna()
    if len(seg) > 20:
        print(f"  {lab:15s}: 60/40 此后 12 月（月收益和）中位 {seg['f'].median():+.1%}/胜率 {seg['f'].gt(0).mean():.0%}（n={len(seg)}）")
dk = (q["s"] < 0) & (q["b"] < 0)
goldF12 = gold.shift(-12) / gold - 1
qg = pd.concat([dk.rename("d"), goldF12.rename("g")], axis=1).dropna()
qg["d"] = qg["d"].astype(bool)
qgPos = qg[qg["d"]]
if len(qgPos) > 10:
    rest = qg[~qg["d"]]
    print(f"  股债双杀月 → 金 12 月后 {qgPos['g'].median():+.1%}/{qgPos['g'].gt(0).mean():.0%}（n={len(qgPos)}）vs 其余月 {rest['g'].median():+.1%}/{rest['g'].gt(0).mean():.0%}")
# 冲击类型拆分：股灾+债涨（增长冲击）vs 股债双杀（通胀冲击）→ 金
qs2 = pd.concat([(q["s"] < -0.02).rename("c"), (q["b"] > 0).rename("bu"), goldF12.rename("g")], axis=1).dropna()
gShock = qs2[qs2["c"] & qs2["bu"]]
iShock = qs2[qs2["c"] & ~qs2["bu"]]
if len(gShock) > 8 and len(iShock) > 8:
    print(f"  增长冲击月（股跌债涨）→ 金 12 月后 {gShock['g'].median():+.1%}/{gShock['g'].gt(0).mean():.0%}（n={len(gShock)}）"
          f" vs 通胀冲击月（股债双杀）{iShock['g'].median():+.1%}/{iShock['g'].gt(0).mean():.0%}（n={len(iShock)}）")

print()
print("=" * 72)
print("F. 诚实否定：ρ 对股票前瞻本身无信号？+ 代理局限")
print("=" * 72)
sf = mv.shift(-12) / mv - 1
qs = pd.concat([roll.rename("r"), sf.rename("f")], axis=1).dropna()
for lab, mm in (("ρ 深 <-0.3", qs["r"] < -0.3), ("ρ 中 -0.3~+0.3", (qs["r"] >= -0.3) & (qs["r"] <= 0.3)), ("ρ 高 >+0.3", qs["r"] > 0.3)):
    if mm.sum() > 20:
        print(f"  {lab:12s}: 股 12 月后 {qs.loc[mm, 'f'].median():+.1%}/{qs.loc[mm, 'f'].gt(0).mean():.0%}（n={mm.sum()}）")
print(f"  ρ(当前滚动相关, 股 12 月前瞻) = {qs['r'].corr(qs['f'], method='spearman'):+.2f}")
print("  代理局限：CORP_EQUITY_MV 为季度/月度平滑市值（Z.1 表），月度波动被压缩、")
print("  极端月（1987-10 类）被平滑——相关断代的【符号与时代】可信，【水平】偏保守。")

print()
print("=" * 72)
print("G. 当前画像")
print("=" * 72)
curG = rollG.iloc[-1]
curInfl = cpiYoy.reindex(gspc.index).ffill().iloc[-1]
print(f"  滚动 36 月 ρ（现代腿）{curG:+.2f}（历史分位 {(rollG < curG).mean() * 100:.0f}%）× CPI YoY {curInfl:+.1f}%"
      f" × 10Y {y10.iloc[-1]:.2f}% × 5Y {y5.iloc[-1]:.2f}%"
      f" × 股债双杀近 36 月 {((gret < 0) & (b10.reindex(gret.index) < 0)).iloc[-36:].mean():.0%}")
