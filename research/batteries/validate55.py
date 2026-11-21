"""检验 55：全社会用电量——克强指数成分的实体硬温度计。

「用电量、铁路货运、银行贷款」是克强指数三要素——用电不会说谎：
无库存扰动、无价格扰动、无主观调查。数据：CN_ELECTRICITY_YOY /
CN_ELECTRICITY_SEC2_YOY（2003-12 起 241 月）。
A. 体制：用电同比年代分布（四万亿脉冲、2015 触底、2020 疫情 V、
   2021 限电、2023-26 中枢下移）。
B. 用电同比分位 → 上证/工业增加值前瞻。
C. 机制：二产用电 vs PMI/工业增加值/螺纹同期（硬数据验证）；
   全社会 vs 三产（结构转型）；vs 能源（v45）。
D. 半样本 + 极端事件。
E. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate55.py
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


def monthly(code) -> pd.Series:
    s = load(code)
    s.index = s.index.to_period("M").to_timestamp("M")
    return s[~s.index.duplicated(keep="last")]


elec = monthly("CN_ELECTRICITY_YOY")
elec2 = monthly("CN_ELECTRICITY_SEC2_YOY").reindex(elec.index)
sh = load("CN_SHCOMP").resample("ME").last().reindex(elec.index)
ip = monthly("CN_IP_YOY").reindex(elec.index)
pmi = monthly("CN_PMI_MANUFACTURING").reindex(elec.index)
rb = load("CN_REBAR_CLOSE").resample("ME").last().pct_change(12).reindex(elec.index)
en = load("CN_ENERGY_INDEX").resample("ME").last().pct_change(12).reindex(elec.index)

print()
print("=" * 72)
print("A. 用电体制（全社会用电量同比，%）")
print("=" * 72)
print(f"样本 n={len(elec)} 月（{elec.index.min().date()}→{elec.index.max().date()}）")
print(f"全样本：中位 {elec.median():.1f}% | 均值 {elec.mean():.1f}% | 内距 [{elec.quantile(0.1):.1f}, {elec.quantile(0.9):.1f}]")
print(f"极值：低 {elec.min():.1f}%（{elec.idxmin().date()}）| 高 {elec.max():.1f}%（{elec.idxmax().date()}）")
for y, g in elec.groupby(elec.index.year):
    if len(g) >= 8:
        print(f"  {y}: 均值 {g.mean():5.1f} | 区间 [{g.min():5.1f}, {g.max():5.1f}]")

print()
print("=" * 72)
print("B. 用电分位 → 上证 3/6/12 月前瞻")
print("=" * 72)
e_pct = elec.rolling(60, min_periods=60).apply(lambda x: float((x[:-1] < x[-1]).mean()), raw=True)
sh3 = sh.shift(-3) / sh - 1
sh6 = sh.shift(-6) / sh - 1
sh12 = sh.shift(-12) / sh - 1
bb = pd.concat([e_pct, sh3, sh6, sh12], axis=1, keys=["p", "sh3", "sh6", "sh12"]).dropna()
print(f"可评样本 n={len(bb)}（{bb.index.min().date()}→{bb.index.max().date()}）")
for name, m in (("急失速 <20%", bb["p"] < 0.2),
                ("中间", (bb["p"] >= 0.2) & (bb["p"] <= 0.8)),
                ("过热 >80%", bb["p"] > 0.8)):
    if m.sum():
        print(f"  {name:12s} n={m.sum():3d}: 上证 3月 {bb.loc[m, 'sh3'].median():+6.1%} / "
              f"6月 {bb.loc[m, 'sh6'].median():+6.1%} / 12月 {bb.loc[m, 'sh12'].median():+6.1%}")
print(f"用电分位 vs 上证 12 月 ρ={bb['p'].corr(bb['sh12'], method='spearman'):+.2f}")
# 水平：失速事件（同比 < 1%）
slow = elec < 1.0
bb2 = pd.concat([elec, sh12], axis=1, keys=["e", "sh12"]).dropna()
for name, m in (("<1%（失速）", bb2["e"] < 1.0), (">8%（过热）", bb2["e"] > 8.0)):
    if m.sum():
        print(f"  水平{name}: n={m.sum():3d}: 上证 12月 {bb2.loc[m, 'sh12'].median():+6.1%}")

print()
print("=" * 72)
print("C. 机制：硬数据验证与交叉")
print("=" * 72)
print(f"用电同比 vs 工业增加值同比（同期）ρ={elec.corr(ip, method='spearman'):+.2f}")
print(f"用电同比 vs PMI（同期水平）ρ={elec.corr(pmi, method='spearman'):+.2f}")
print(f"二产用电 vs 螺纹 12 月涨幅 ρ={elec2.corr(rb, method='spearman'):+.2f}")
print(f"用电同比 vs 能源 12 月涨幅 ρ={elec.corr(en, method='spearman'):+.2f}")

print()
print("=" * 72)
print("D. 半样本 + 极端事件")
print("=" * 72)
mid = bb.index[len(bb) // 2]
for lab, sub in (("前半", bb[bb.index < mid]), ("后半", bb[bb.index >= mid])):
    for name, m in (("<20%", sub["p"] < 0.2), (">80%", sub["p"] > 0.8)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 上证 12月 {sub.loc[m, 'sh12'].median():+6.1%}")
print("极端事件：")
for d0, d1, lab in (("2009-01-01", "2009-12-31", "2009 四万亿"),
                    ("2015-01-01", "2015-12-31", "2015 触底"),
                    ("2020-01-01", "2020-12-31", "2020 疫情"),
                    ("2021-09-01", "2021-12-31", "2021 限电"),
                    ("2026-01-01", "2026-12-31", "2026 当前")):
    seg = elec[d0:d1]
    if len(seg):
        print(f"  {lab}: {seg.min():.1f}%~{seg.max():.1f}%（{seg.index[0].date()}~{seg.index[-1].date()}）")

print()
print("=" * 72)
print("E. 当前画像")
print("=" * 72)
print(f"最新（{elec.index[-1].date()}）：全社会 {elec.iloc[-1]:.1f}% | 二产 {elec2.iloc[-1]:.1f}%")
print(f"滚动 60 月分位 {e_pct.iloc[-1]:.0%} | 近 6 月均值 {elec.iloc[-6:].mean():.1f}%（去年同段 {elec.iloc[-18:-12].mean():.1f}%）")
print(f"2026 均值 {elec[elec.index.year == 2026].mean():.1f}% vs 2015-19 中枢 {elec['2015':'2019'].mean():.1f}% vs 2004-14 中枢 {elec['2004':'2014'].mean():.1f}%")
