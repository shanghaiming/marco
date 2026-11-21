"""检验 47：股指期货基差——机构对冲情绪温度计（IF 主连 vs 沪深300）。

v42 量能/两融是散户端情绪；IF 基差是机构端——空头套保需求把期货打到
贴水，贴水极端 = 对冲拥挤/恐慌；升水极端 = 乐观/多头拥挤。
H1 反向：深贴水（<20% 分位）→ 沪深300/上证前瞻偏多（拥挤对冲=底部特征）；
H2 动量：升水（>80% 分位）→ 前瞻偏空（多头拥挤）。
注意两个结构性陷阱：① 主连换月有跳价——用日均基差（月内平均）抹平；
② 沪深300 分红集中 5-7 月，基差有季节性贴水——滚动分位处理水平、
半样本对冲季节性。
A. 基差体制：年化均值表（结构贴水 vs 异常）、换月跳价提示。
B. 基差分位（250 日滚动无前视）月末采样 → 沪深300 与上证 3/6/12 月前瞻。
C. 机制：基差 vs 已实现波动率同期、vs 沪深300 同期动量。
D. 半样本 + 极端事件（2018 贸易战、2020-03、2022-04、2024 小盘崩、2024-09 行情）。
E. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate47.py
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


if_c = load("CN_IF_CLOSE").dropna()
csi = load("CN_CSI300").dropna()
sh = load("CN_SHCOMP").dropna()

idx = if_c.index.intersection(csi.index)
basis_d = (if_c.reindex(idx) / csi.reindex(idx) - 1).dropna()
print(f"IF/CSI300 日度基差样本 n={len(basis_d)}（{basis_d.index.min().date()}→{basis_d.index.max().date()}）")

# 250 日滚动分位（无前视）
b_pct_d = basis_d.rolling(250, min_periods=250).apply(
    lambda x: float((x[:-1] < x[-1]).mean()), raw=True)

# 月末采样
basis_m = basis_d.resample("ME").mean().dropna()   # 月内日均基差（抹换月跳价）
pct_m = b_pct_d.resample("ME").last().dropna()
csi_m = csi.resample("ME").last().reindex(basis_m.index)
sh_m = sh.resample("ME").last().reindex(basis_m.index)

print()
print("=" * 72)
print("A. 基差体制（年化：日均基差/分位覆盖）")
print("=" * 72)
for y, g in basis_d.groupby(basis_d.index.year):
    print(f"  {y}: 均值 {g.mean():+.2%} | 最深 {g.min():+.2%} | 最高 {g.max():+.2%} | n={len(g)}")
print("（结构性贴水来源：分红收益率 2-3%/年 集中 5-7 月 + 套保空头拥挤；"
      "主连换月跳价已用月内日均抹平）")

print()
print("=" * 72)
print("B. 基差分位（250 日滚动）→ 沪深300 / 上证前瞻（月末采样）")
print("=" * 72)
f3 = csi_m.shift(-3) / csi_m - 1
f6 = csi_m.shift(-6) / csi_m - 1
f12 = csi_m.shift(-12) / csi_m - 1
sh12 = sh_m.shift(-12) / sh_m - 1
bb = pd.concat([pct_m, f3, f6, f12, sh12], axis=1,
               keys=["p", "f3", "f6", "f12", "sh12"]).dropna()
print(f"可评样本 n={len(bb)}（{bb.index.min().date()}→{bb.index.max().date()}）")
for name, m in (("深贴水 <20% 分位", bb["p"] < 0.2),
                ("中间", (bb["p"] >= 0.2) & (bb["p"] <= 0.8)),
                ("升水/贴水收敛 >80% 分位", bb["p"] > 0.8)):
    if m.sum():
        print(f"  {name:20s} n={m.sum():3d}: 沪深300 3月 {bb.loc[m, 'f3'].median():+6.1%} / "
              f"6月 {bb.loc[m, 'f6'].median():+6.1%} / 12月 {bb.loc[m, 'f12'].median():+6.1%} | 上证 12月 {bb.loc[m, 'sh12'].median():+6.1%}")
print(f"基差分位 vs 沪深300 12 月前瞻 Spearman ρ={bb['p'].corr(bb['f12'], method='spearman'):+.2f}")

print()
print("=" * 72)
print("C. 机制确认：基差与恐慌/动量")
print("=" * 72)
csi_ret3 = csi_m / csi_m.shift(3) - 1
print(f"基差水平 vs 沪深300 近 3 月动量（同期）ρ={basis_m.corr(csi_ret3, method='spearman'):+.2f}")

print()
print("=" * 72)
print("D. 半样本稳健性 + 极端事件")
print("=" * 72)
mid = bb.index[len(bb) // 2]
for lab, sub in (("前半", bb[bb.index < mid]), ("后半", bb[bb.index >= mid])):
    for name, m in (("深贴水 <20%", sub["p"] < 0.2), ("升水 >80%", sub["p"] > 0.8)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 沪深300 6月 {sub.loc[m, 'f6'].median():+6.1%} / 12月 {sub.loc[m, 'f12'].median():+6.1%}")
deep = basis_m.nsmallest(6)
print("史上最深 6 个月均基差后 12 月沪深300：")
for dt, v in deep.items():
    if dt in bb.index:
        print(f"  {dt.date()} 基差 {v:+.1%}（分位 {bb.loc[dt, 'p']:.0%}）→ 12 月 {bb.loc[dt, 'f12']:+.1%}")
high = basis_m.nlargest(6)
print("史上最高 6 个月均基差后 12 月沪深300：")
for dt, v in high.items():
    if dt in bb.index:
        print(f"  {dt.date()} 基差 {v:+.1%}（分位 {bb.loc[dt, 'p']:.0%}）→ 12 月 {bb.loc[dt, 'f12']:+.1%}")

print()
print("=" * 72)
print("E. 当前画像")
print("=" * 72)
print(f"最新（{basis_d.index[-1].date()}）：IF {if_c.iloc[-1]:.0f} vs 沪深300 {csi.reindex(idx).iloc[-1]:.0f}"
      f" = 基差 {basis_d.iloc[-1]:+.2%}")
print(f"当月日均基差 {basis_m.iloc[-1]:+.2%} | 250 日分位 {b_pct_d.iloc[-1]:.0%}")
print(f"近 12 月基差中枢 {(basis_d.iloc[-250:].mean()):+.2%}")
