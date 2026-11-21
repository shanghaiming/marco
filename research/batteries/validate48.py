"""检验 48：信用利差——风险偏好的信用端温度计（AAA 中票 3Y − 国债 3Y）。

v34 股债性价比看的是股 vs 无风险债；信用利差看的是债内部的风险定价：
利差急扩 = 信用恐慌（risk-off 从债市先开始）；极致压缩 = 逐利踩踏
（信用泡沫，2016 式）。A 股与信用利差的传导：宽货币+资产荒压缩利差
（股多配）；违约潮/理财赎回扩利差（流动性挤兑，股也跌）。
A. 利差体制：年代分布 + 峰谷事件（2008 危机、2011 城投、2013 钱荒、
   2016 资产荒极窄、2018 违约潮、2020-11 永煤、2022-11 理财赎回）。
B. 利差分位（滚动 60 月，月频）→ 上证 3/6/12 月前瞻（急扩 vs 极窄）。
C. 机制：利差变化 vs 上证同期/前瞻、vs 中债 10Y（v31 原料在库）。
D. 半样本 + 极端事件深挖。
E. 当前画像（2026-11：0.40pp 极窄区？）。

运行：backend/.venv/bin/python3 research/batteries/validate48.py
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


cs = load("CN_CREDIT_SPREAD").resample("ME").mean().dropna()  # 月内日均（%）
sh = load("CN_SHCOMP").resample("ME").last().reindex(cs.index)
cn10 = load("CN_10Y_YIELD")
if not len(cn10):
    cn10 = load("CN_YIELD_10Y")
if len(cn10):
    cn10 = cn10.resample("ME").mean().reindex(cs.index)

cs_pct = cs.rolling(60, min_periods=60).apply(lambda x: float((x[:-1] < x[-1]).mean()), raw=True)
sh3 = sh.shift(-3) / sh - 1
sh6 = sh.shift(-6) / sh - 1
sh12 = sh.shift(-12) / sh - 1

print("=" * 72)
print("A. 信用利差体制（%，月内日均）")
print("=" * 72)
print(f"样本 n={len(cs)} 月（{cs.index.min().date()}→{cs.index.max().date()}）")
print(f"水平：中位 {cs.median():.2f}pp | 峰 {cs.max():.2f}pp（{cs.idxmax().date()}）| "
      f"谷 {cs.min():.2f}pp（{cs.idxmin().date()}）| 当前 {cs.iloc[-1]:.2f}pp")
for y, g in cs.groupby(cs.index.year):
    if len(g) >= 6:
        print(f"  {y}: 均值 {g.mean():.2f} | 区间 [{g.min():.2f}, {g.max():.2f}]")

print()
print("=" * 72)
print("B. 利差分位（滚动 60 月）→ 上证前瞻")
print("=" * 72)
bb = pd.concat([cs_pct, sh3, sh6, sh12], axis=1, keys=["p", "sh3", "sh6", "sh12"]).dropna()
print(f"可评样本 n={len(bb)}（{bb.index.min().date()}→{bb.index.max().date()}）")
for name, m in (("利差极窄 <20% 分位", bb["p"] < 0.2),
                ("中间", (bb["p"] >= 0.2) & (bb["p"] <= 0.8)),
                ("利差急扩 >80% 分位", bb["p"] > 0.8)):
    if m.sum():
        print(f"  {name:16s} n={m.sum():3d}: 3 月 {bb.loc[m, 'sh3'].median():+6.1%} / "
              f"6 月 {bb.loc[m, 'sh6'].median():+6.1%} / 12 月 {bb.loc[m, 'sh12'].median():+6.1%}")
print(f"利差分位 vs 上证 12 月前瞻 Spearman ρ={bb['p'].corr(bb['sh12'], method='spearman'):+.2f}")

print()
print("=" * 72)
print("C. 机制确认：利差变化与股/债")
print("=" * 72)
d3 = cs.diff(3)
sh_now3 = sh.pct_change(3)
print(f"利差 3 月变化 vs 上证同期 3 月 ρ={d3.corr(sh_now3, method='spearman'):+.2f}（同步 risk-off？）")
if len(cn10.dropna()) > 24:
    print(f"利差水平 vs 中债 10Y 同期 ρ={cs.corr(cn10, method='spearman'):+.2f}（利差扩常在利率下行的衰退段）")

print()
print("=" * 72)
print("D. 半样本稳健性 + 极端事件")
print("=" * 72)
mid = bb.index[len(bb) // 2]
for lab, sub in (("前半", bb[bb.index < mid]), ("后半", bb[bb.index >= mid])):
    for name, m in (("极窄 <20%", sub["p"] < 0.2), ("急扩 >80%", sub["p"] > 0.8)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 6 月中位 {sub.loc[m, 'sh6'].median():+6.1%} / 12 月 {sub.loc[m, 'sh12'].median():+6.1%}")
top5 = cs.nlargest(6)
print("史上最宽 6 个月后 12 月上证：")
for dt, v in top5.items():
    if dt in bb.index:
        print(f"  {dt.date()} 利差 {v:.2f}pp（分位 {bb.loc[dt, 'p']:.0%}）→ 12 月 {bb.loc[dt, 'sh12']:+.1%}")
bot5 = cs.nsmallest(6)
print("史上最窄 6 个月后 12 月上证：")
for dt, v in bot5.items():
    if dt in bb.index:
        print(f"  {dt.date()} 利差 {v:.2f}pp（分位 {bb.loc[dt, 'p']:.0%}）→ 12 月 {bb.loc[dt, 'sh12']:+.1%}")

print()
print("=" * 72)
print("E. 当前画像")
print("=" * 72)
print(f"最新（{cs.index[-1].date()}）：利差 {cs.iloc[-1]:.2f}pp | 滚动 60 月分位 {cs_pct.iloc[-1]:.0%}")
print(f"近 3 月变化 {cs.iloc[-1]-cs.iloc[-4]:+.2f}pp | 12 月前为 {cs.iloc[-13]:.2f}pp")
print(f"距史上最窄 {cs.min():.2f}pp 仅 {cs.iloc[-1]-cs.min():+.2f}pp")
