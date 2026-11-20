"""检验 30：央行资产负债表族（货币当局月度，1997-2008 起各段）。

A. 央行扩表/缩表：总资产同比 → 上证 6/12 月前瞻（中国版 QE/QT）。
B. 货币乘数 = M2/储备货币：水平轨迹与分位，乘数极值后的 M2/上证含义。
C. 投放结构变迁：外汇占款占比 vs 再贷款占比（被动→主动的体制切换）。
D. 主动投放脉冲：对其他存款性公司债权 12 月增量 → 上证/10 年国债前瞻。

运行：backend/.venv/bin/python3 research/batteries/validate30.py
"""
import sqlite3
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
DB = "/home/muller/git/marco/backend/dev.db"


def load(code) -> pd.Series:
    con = sqlite3.connect(DB)
    q = """SELECT t.timestamp, t.value FROM time_series t
    JOIN series_metadata s ON t.series_id=s.id JOIN indicator i ON s.indicator_id=i.id
    WHERE i.code=? ORDER BY t.timestamp"""
    df = pd.read_sql(q, con, params=(code,))
    con.close()
    s = pd.Series(df["value"].astype(float).values,
                  index=pd.to_datetime(df["timestamp"]).dt.to_period("M"))
    return s[~s.index.duplicated(keep="last")]


base = load("CN_PBOC_BASE_MONEY")      # 储备货币
assets = load("CN_PBOC_TOTAL_ASSETS")  # 央行总资产
fx = load("CN_PBOC_FX_ASSETS")         # 外汇占款
odc = load("CN_PBOC_ODC_CLAIMS")       # 对其他存款性公司债权（MLF/PSL/再贷款）
m2 = load("CN_M2_LEVEL")               # M2 存量
sh = load("CN_SHCOMP").resample("M").last()  # 日频 → 月末（period index resample）
sh.index = sh.index.asfreq("M")
cn10 = load("CN_YIELD_10Y")

print("=" * 72)
print("A. 央行扩表/缩表：总资产同比 → 上证前瞻")
print("=" * 72)
ay = assets.pct_change(12) * 100
sh6 = sh.shift(-6) / sh - 1
sh12 = sh.shift(-12) / sh - 1
aa = pd.concat([ay, sh6, sh12], axis=1, keys=["ay", "s6", "s12"]).dropna()
exp = aa["ay"] > 5
con = aa["ay"] < 0
print(f"n={len(aa)}（{aa.index.min()}→{aa.index.max()}）：扩表 >5% {exp.sum()} 月、缩表 <0 {con.sum()} 月")
for name, m in (("扩表 >5%", exp), ("缩表 <0", con), ("平稳", ~(exp | con))):
    if m.sum():
        print(f"  {name:9s} n={m.sum():3d}: 上证6月中位 {aa.loc[m, 's6'].median():+.1%} "
              f"12月中位 {aa.loc[m, 's12'].median():+.1%}")

print()
print("=" * 72)
print("B. 货币乘数 = M2/储备货币")
print("=" * 72)
mm = (m2 / base).dropna()
print(f"{mm.index.min()}→{mm.index.max()} n={len(mm)}：起点 {mm.iloc[0]:.2f} → 最新 {mm.iloc[-1]:.2f}")
q = [0.1, 0.25, 0.5, 0.75, 0.9]
print("分位:", {f"{int(x*100)}%": round(float(mm.quantile(x)), 2) for x in q})
print(f"最新值历史分位 {float((mm < mm.iloc[-1]).mean()):.1%}")
# 乘数 >7（极值区）后的 M2 同比与上证
m2y = (m2.pct_change(12) * 100).reindex(mm.index)
hi = mm > 7.0
lo = mm < 5.0
b = pd.concat([mm, m2y, sh12.reindex(mm.index)], axis=1, keys=["mm", "m2y", "s12"]).dropna()
for name, m in (("乘数 >7", b["mm"] > 7), ("乘数 <5", b["mm"] < 5)):
    if m.sum():
        print(f"  {name}: n={m.sum()} 月，当期 M2 同比中位 {b.loc[m, 'm2y'].median():.1f}%，"
              f"上证12月中位 {b.loc[m, 's12'].median():+.1%}")

print()
print("=" * 72)
print("C. 投放结构变迁：外汇占款 vs 再贷款（占总资产比）")
print("=" * 72)
fxs = (fx / assets).dropna()
odcs = (odc / assets).dropna()
for yr in (2005, 2010, 2015, 2019, 2023, 2026):
    fxv = fxs[fxs.index.year == yr]
    odv = odcs[odcs.index.year == yr]
    if len(fxv):
        print(f"  {yr}: 外汇占款占比 {fxv.iloc[0]:.0%}{'（再贷款 ' + format(odv.iloc[0], '.0%') + '）' if len(odv) else ''}")
print(f"最新（{fxs.index[-1]}）：外汇占款 {fxs.iloc[-1]:.0%} / 再贷款 {odcs.iloc[-1]:.0%}")

print()
print("=" * 72)
print("D. 主动投放脉冲：ODC 债权 12 月增量 → 资产前瞻")
print("=" * 72)
dodc = (odc - odc.shift(12)).dropna() / 1e4  # 亿元 → 万亿
dd = pd.concat([dodc, sh12.reindex(dodc.index), cn10.shift(-12).reindex(dodc.index) - cn10.reindex(dodc.index)],
               axis=1, keys=["d", "s12", "y10"]).dropna()
big = dd["d"] > 2  # 年增 >2 万亿 = 强投放
print(f"n={len(dd)}，强投放（12 月 >2 万亿）{big.sum()} 月")
if big.sum():
    print(f"  强投放: 上证12月中位 {dd.loc[big, 's12'].median():+.1%}，"
          f"10Y 国债 12 月变化中位 {dd.loc[big, 'y10'].median():+.0f}bp")
    print(f"  其余:   上证12月中位 {dd.loc[~big, 's12'].median():+.1%}，"
          f"10Y 变化中位 {dd.loc[~big, 'y10'].median():+.0f}bp")
rho = dd["d"].corr(dd["s12"], method="spearman")
print(f"投放幅度 vs 上证12月 Spearman ρ={rho:+.2f}")

print()
print("=" * 72)
print("E. 当前画像（2026-10）")
print("=" * 72)
print(f"总资产 {assets.iloc[-1]/1e4:.1f} 万亿（同比 {ay.iloc[-1]:+.1f}%）｜储备货币 {base.iloc[-1]/1e4:.1f} 万亿"
      f"（同比 {(base.pct_change(12)*100).iloc[-1]:+.1f}%）")
print(f"货币乘数 {mm.iloc[-1]:.2f}（{float((mm < mm.iloc[-1]).mean()):.0%} 分位，2008+）｜"
      f"M2 {m2.iloc[-1]/1e4:.0f} 万亿")
print(f"外汇占款占比 {fxs.iloc[-1]:.0%} vs 峰值 {fxs.max():.0%}（{fxs.idxmax()}）｜"
      f"再贷款占比 {odcs.iloc[-1]:.0%} vs 起点附近 {odcs.iloc[0]:.0%}（{odcs.index[0]}）")
print(f"近 12 月主动投放增量 {(odc.iloc[-1]-odc.iloc[-13])/1e4:+.1f} 万亿")
