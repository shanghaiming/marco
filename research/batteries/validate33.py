"""检验 33：银行间流动性族（Shibor 3M，日频 2006-10 起 5025 日）。

A. 流动性体制：Shibor 3M 水平分位 → 上证/10Y 国债 12 月前瞻。
B. 流动性冲击（钱荒）：3 月上行 >100bp 事件 → 上证 3/6 月前瞻。
C. 极端宽松（<2%）下的资产行为 vs 常态。
D. 当前画像：1.40% 历史最低区与「流动性陷阱」组合。

运行：backend/.venv/bin/python3 research/batteries/validate33.py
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


sh3 = load("CN_SHIBOR_3M")
shm = sh3.resample("ME").last()
sh = load("CN_SHCOMP").resample("ME").last()
cn10 = load("CN_YIELD_10Y").resample("ME").last()

sh12 = (sh.shift(-12) / sh - 1)
sh6 = (sh.shift(-6) / sh - 1)
sh3f = (sh.shift(-3) / sh - 1)
y12 = cn10.shift(-12) - cn10

print("=" * 72)
print("A. 流动性体制：Shibor 3M 水平 → 资产 12 月前瞻（月末口径）")
print("=" * 72)
aa = pd.concat([shm, sh12.reindex(shm.index), y12.reindex(shm.index)],
               axis=1, keys=["r", "sh", "y"]).dropna()
for name, m in (("极紧 >4.5%", aa["r"] > 4.5), ("偏紧 [3,4.5]", (aa["r"] > 3) & (aa["r"] <= 4.5)),
                ("中性 [2,3]", (aa["r"] > 2) & (aa["r"] <= 3)), ("极松 <2%", aa["r"] <= 2)):
    if m.sum():
        print(f"  {name:12s} n={m.sum():3d}: 上证12月中位 {aa.loc[m, 'sh'].median():+.1%}，"
              f"10Y 变化中位 {aa.loc[m, 'y'].median():+.0f}bp")

print()
print("=" * 72)
print("B. 流动性冲击（3 月上行 >100bp = 钱荒级）")
print("=" * 72)
d3 = shm.diff(3)
bb = pd.concat([d3, sh3f.reindex(d3.index), sh6.reindex(d3.index), y12.reindex(d3.index)],
               axis=1, keys=["d", "f3", "f6", "y"]).dropna()
crunch = bb["d"] > 1.0
ease = bb["d"] < -1.0
print(f"钱荒级收紧（3 月 >+100bp）{crunch.sum()} 月；急松（<−100bp）{ease.sum()} 月")
for name, m in (("收紧 >+100bp", crunch), ("急松 <−100bp", ease)):
    if m.sum():
        print(f"  {name}: n={m.sum():3d} → 上证 3 月中位 {bb.loc[m, 'f3'].median():+.1%} "
              f"6 月 {bb.loc[m, 'f6'].median():+.1%}，10Y 12 月 {bb.loc[m, 'y'].median():+.0f}bp")
rho = bb["d"].corr(bb["f3"], method="spearman")
print(f"Shibor 3 月变化 vs 上证 3 月前瞻 Spearman ρ={rho:+.2f}（n={len(bb)}）")

print()
print("=" * 72)
print("C. 极松体制（Shibor3M <2%）内部对照")
print("=" * 72)
loose = aa["r"] <= 2
if loose.sum():
    yrs = pd.Series(aa.index[loose].year).value_counts().sort_index()
    print(f"  极松月份按年分布: {yrs.to_dict()}")
    print(f"  极松期上证 12 月中位 {aa.loc[loose, 'sh'].median():+.1%}（n={loose.sum()}）"
          f" vs 其余 {aa.loc[~loose, 'sh'].median():+.1%}")

print()
print("=" * 72)
print("D. 当前画像")
print("=" * 72)
cur = shm.iloc[-1]
pct = float((shm < cur).mean())
print(f"最新（{shm.index[-1].date()}）：Shibor 3M {cur:.2f}%（{shm.index[0].date()} 起 {pct:.0%} 分位）")
print(f"3 月变化 {d3.iloc[-1]:+.2f}pp｜12 月变化 {shm.diff(12).iloc[-1]:+.2f}pp")
print(f"组合：Shibor {cur:.2f}% 极松 + M1 低 + 乘数 98% 分位 + 财政强扩张——"
      f"「宽货币未传导宽信用」画像（v27/v29/v30 交叉印证）")
