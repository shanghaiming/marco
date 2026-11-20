"""检验 29：中国杠杆率族（CNBS 季度 2005-Q1→2024-Q4，80 季）。

A. Mian-Sufi 中国版：居民杠杆 4 季变化 → 房价同比 / 上证 12 月前瞻。
B. 信用脉冲：实体总杠杆 4 季变化（%GDP）→ 4 季后 GDP 同比。
C. 财政确认器：政府杠杆 4 季变化 >+2pp → 上证 12 月前瞻。
D. 当前状态画像（2024-Q4）与历史对照。

运行：backend/.venv/bin/python3 research/batteries/validate29.py
"""
import sqlite3
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
DB = "/home/muller/git/marco/backend/dev.db"


def load(code, freq="M") -> pd.Series:
    con = sqlite3.connect(DB)
    q = """SELECT t.timestamp, t.value FROM time_series t
    JOIN series_metadata s ON t.series_id=s.id JOIN indicator i ON s.indicator_id=i.id
    WHERE i.code=? ORDER BY t.timestamp"""
    df = pd.read_sql(q, con, params=(code,))
    con.close()
    p = "Q" if freq == "Q" else "M"
    s = pd.Series(df["value"].astype(float).values,
                  index=pd.to_datetime(df["timestamp"]).dt.to_period(p))
    return s[~s.index.duplicated(keep="last")]


hh = load("CN_LEVERAGE_HH", "Q")
corp = load("CN_LEVERAGE_CORP", "Q")
gov = load("CN_LEVERAGE_GOV", "Q")
total = load("CN_LEVERAGE_TOTAL", "Q")
hp_m = load("CN_HOUSE_PRICE_1C")
sh_m = load("CN_SHCOMP")
gdp_q = load("CN_GDP_YOY", "Q")

hp_q = hp_m.groupby(hp_m.index.asfreq("Q")).last()
sh_fwd12 = (sh_m.shift(-12) / sh_m - 1).groupby(
    lambda ix: ix.asfreq("Q")).last()  # 季末月的 12 月前瞻

print("=" * 72)
print("A. Mian-Sufi 中国版：居民杠杆 4 季变化（ΔHH，pp）")
print("=" * 72)
dhh = hh.diff(4)
# 房价序列本身是同比%——直接用水平
common = dhh.dropna().index.intersection(hp_q.index)
dhh_c, hp_c = dhh.loc[common], hp_q.loc[common]
fast = dhh_c > 2
slow = dhh_c < 0
mid = ~(fast | slow)
print(f"样本 {common.min()}→{common.max()} n={len(common)}（ΔHH 分布：快加杠杆 >2pp "
      f"{fast.sum()} 季、去杠杆 <0 {slow.sum()} 季）")
for name, mask in (("快加杠杆 >2pp", fast), ("平稳", mid), ("去杠杆 <0", slow)):
    if mask.sum():
        print(f"  {name:14s} n={mask.sum():2d}: 当季房价同比均值 {hp_c[mask].mean():+.2f}% "
              f"中位 {hp_c[mask].median():+.2f}%")
# 领先关系：ΔHH 与此后 4 季房价变化
hp_fwd4 = hp_q.shift(-4) - hp_q
both = pd.concat([dhh, hp_fwd4], axis=1, keys=["d", "f"]).dropna()
print(f"ΔHH(4Q) 与此后 4 季房价同比变化：Spearman ρ={both['d'].corr(both['f'], method='spearman'):+.2f} "
      f"Pearson r={both['d'].corr(both['f']):+.2f}（n={len(both)}）")
both12 = pd.concat([dhh, sh_fwd12], axis=1, keys=["d", "f"]).dropna()
for name, m in (("快加杠杆", both12["d"] > 2), ("去杠杆", both12["d"] < 0)):
    if m.sum():
        print(f"  {name}: 上证12月中位 {both12.loc[m, 'f'].median():+.1%} 均值 {both12.loc[m, 'f'].mean():+.1%} (n={m.sum()})")

print()
print("=" * 72)
print("B. 信用脉冲：总杠杆 4 季变化 → 4 季后 GDP 同比变化")
print("=" * 72)
dtot = total.diff(4)
gdp_chg = gdp_q.shift(-4) - gdp_q
bb = pd.concat([dtot, gdp_chg], axis=1, keys=["d", "g"]).dropna()
imp = bb["d"] > 10  # 总杠杆年增 >10pp GDP = 强脉冲
print(f"n={len(bb)}，强脉冲（4Q >10pp）{imp.sum()} 季")
print(f"强脉冲后 4 季 GDP 同比变化: 中位 {bb.loc[imp, 'g'].median():+.1f}pp vs "
      f"弱脉冲 {bb.loc[~imp, 'g'].median():+.1f}pp")
print(f"Spearman ρ(Δtotal, ΔGDP4Q)={bb['d'].corr(bb['g'], method='spearman'):+.2f}")

print()
print("=" * 72)
print("C. 财政确认器：政府杠杆 4 季变化 >+2pp")
print("=" * 72)
dgov = gov.diff(4)
cc = pd.concat([dgov, sh_fwd12], axis=1, keys=["g", "f"]).dropna()
big = cc["g"] > 2
print(f"财政强扩张（4Q >+2pp）n={big.sum()} 季: 上证12月中位 {cc.loc[big, 'f'].median():+.1%} "
      f"均值 {cc.loc[big, 'f'].mean():+.1%}")
print(f"其余 n={(~big).sum()}: 中位 {cc.loc[~big, 'f'].median():+.1%}")

print()
print("=" * 72)
print("D. 当前画像（2024-Q4）与历史稀有度")
print("=" * 72)
print(f"居民 {hh.iloc[-1]:.1f}%（4Q 变化 {dhh.iloc[-1]:+.1f}pp）｜企业 {corp.iloc[-1]:.1f}%"
      f"（{corp.diff(4).iloc[-1]:+.1f}pp）｜政府 {gov.iloc[-1]:.1f}%"
      f"（{gov.diff(4).iloc[-1]:+.1f}pp）｜实体总杠杆 {total.iloc[-1]:.1f}%"
      f"（{dtot.iloc[-1]:+.1f}pp）")
hh_down = dhh < 0
runs = []
run_len = 0
for q, v in hh_down.items():
    if v:
        run_len += 1
    else:
        if run_len >= 2:
            runs.append((str(q - run_len), run_len))
        run_len = 0
if run_len >= 2:
    runs.append((str(hh_down.index[-1] - run_len + 1), run_len))
print(f"居民杠杆连续 ≥2 季去杠杆的历史段: {runs}")
print(f"（当前是否处于其中：{hh_down.iloc[-2:].all()}）")
print(f"政府杠杆 2024 全年 +{gov.iloc[-1]-gov.iloc[-5]:.1f}pp = 历史分位 "
      f"{np.mean(gov.diff(4)[:-1] < gov.diff(4).iloc[-1]):.0%}（财政脉冲强度）")
