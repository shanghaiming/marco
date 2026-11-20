"""检验 31：中美利差族（US10Y − CN10Y，日频 2005+，已有序列拼装，零新源）。

A. 利差动量 → USDCNY 3/6/12 月前瞻（利率平价的宏观版）。
B. 利差 → 上证前瞻（贴水=资金流出压力）。
C. 倒挂体制：利差 <0（2022-04 首次深度倒挂以来）vs 正利差时代的资产行为对照。
D. 当前画像与分位。

运行：backend/.venv/bin/python3 research/batteries/validate31.py
"""
import sqlite3
import warnings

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
                  index=pd.to_datetime(df["timestamp"], utc=True).dt.tz_convert(None))
    return s[~s.index.duplicated(keep="last")]


us10 = load("US_YIELD_10Y").resample("ME").last()
cn10 = load("CN_YIELD_10Y").resample("ME").last()
cny = load("USDCNY").resample("ME").last()
sh = load("CN_SHCOMP").resample("ME").last()

spread = (us10 - cn10).dropna()
common = spread.index.intersection(cny.index)
sp, cny_c = spread.loc[common], cny.loc[common]

print("=" * 72)
print("A. 中美利差动量 → USDCNY 前瞻（正利差走扩=美元更强？）")
print("=" * 72)
cny3 = (cny.shift(-3) / cny - 1) * 100
cny6 = (cny.shift(-6) / cny - 1) * 100
cny12 = (cny.shift(-12) / cny - 1) * 100
d3 = sp.diff(3)
aa = pd.concat([d3, cny3, cny6, cny12], axis=1, keys=["d", "f3", "f6", "f12"]).dropna()
for name, m in (("利差 3 月走扩 >30bp", aa["d"] > 0.3), ("利差 3 月收窄 <−30bp", aa["d"] < -0.3)):
    if m.sum():
        print(f"  {name}: n={m.sum()}，人民币 3 月中位 {aa.loc[m, 'f3'].median():+.2f}% "
              f"6 月 {aa.loc[m, 'f6'].median():+.2f}% 12 月 {aa.loc[m, 'f12'].median():+.2f}%")
rho = aa["d"].corr(aa["f3"], method="spearman")
print(f"Δspread(3M) vs USDCNY 3 月变化 Spearman ρ={rho:+.2f}（n={len(aa)}）——"
      f"{'同向（利率平价成立）' if rho > 0.2 else '弱/无传导'}")

print()
print("=" * 72)
print("B. 利差水平 → 上证前瞻")
print("=" * 72)
sh6 = (sh.shift(-6) / sh - 1)
sh12 = (sh.shift(-12) / sh - 1)
bb = pd.concat([sp, sh6.reindex(sp.index), sh12.reindex(sp.index)], axis=1, keys=["s", "s6", "s12"]).dropna()
for name, m in (("深倒挂 <−2pp", bb["s"] < -2), ("浅倒挂 [−2,0)", (bb["s"] >= -2) & (bb["s"] < 0)),
                ("正利差 ≥0", bb["s"] >= 0)):
    if m.sum():
        print(f"  {name:12s} n={m.sum():3d}: 上证 6 月中位 {bb.loc[m, 's6'].median():+.1%} "
              f"12 月中位 {bb.loc[m, 's12'].median():+.1%}")

print()
print("=" * 72)
print("C. 倒挂体制对照（2022-04 起深度倒挂 vs 之前）")
print("=" * 72)
inv = sp < 0
print(f"利差为负的月份：{sp.index[inv][0].date()} 首现，共 {inv.sum()} 月（占 {inv.mean():.0%}）")
for era, m in ((f"倒挂时代（2022-04 后）", sp.index >= "2022-04-01"), ("正利差时代（之前）", sp.index < "2022-04-01")):
    if m.sum():
        sub_cny = (cny_c.shift(-12) / cny_c - 1).loc[sp.index[m].intersection(cny_c.index)]
        sub_sh = sh12.loc[sp.index[m].intersection(sh.index)]
        print(f"  {era}: n={m.sum()} 月，此后 12 月人民币中位 "
              f"{sub_cny.median():+.2f}%，上证 12 月中位 {sub_sh.median():+.1%}")
# 倒挂修复（从 <−1pp 回升穿 −0.5pp）事件
cross = (sp.shift(1) < -1) & (sp > -0.5)
print(f"倒挂修复信号（−1pp 下回升穿 −0.5pp）历史 {cross.sum()} 次")

print()
print("=" * 72)
print("D. 当前画像")
print("=" * 72)
cur = sp.iloc[-1]
pct = float((sp < cur).mean())
print(f"最新（{sp.index[-1].date()}）：US10Y−CN10Y = {cur:+.2f}pp（全样本 {pct:.0%} 分位，"
      f"{sp.index[0].date()} 起）")
print(f"US10Y {us10.iloc[-1]:.2f}% vs CN10Y {cn10.iloc[-1]:.2f}%｜USDCNY {cny.iloc[-1]:.3f}")
print(f"3 月变化 {sp.diff(3).iloc[-1]:+.2f}pp｜12 月变化 {sp.diff(12).iloc[-1]:+.2f}pp")
