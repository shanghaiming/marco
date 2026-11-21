"""检验 54：PPI−CPI 剪刀差——上下游利润分配的温度计。

PPI=上游/工业品价格，CPI=下游/消费品价格。剪刀差（PPI 同比 − CPI
同比）为正 = 涨价停在上下游利润再分配。假说：极正剪刀差 → 下游
利润被挤压 → 上证 12 月逆风（除非需求过热消化传导）；极负 = 终端
需求崩（通缩）。零新数据：CN_PPI_YOY / CN_CPI_YOY 全史在库。
A. 剪刀差体制（1990s 至今年代分布）。
B. 剪刀差分位 → 上证/工业增加值前瞻。
C. 机制：剪刀差 vs 能源（v45）、vs 螺纹（v46）、vs 猪价（v53
   食品端反向）、vs CPI（构成分解）。
D. 半样本 + 极端事件（1994-95 恶性通胀、2016-17 供改、2021 煤电
   危机、2026 能源再冲）。
E. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate54.py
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


ppi = monthly("CN_PPI_YOY")
cpi = monthly("CN_CPI_YOY")
idx = ppi.index.intersection(cpi.index)
sc = (ppi.reindex(idx) - cpi.reindex(idx)).dropna()
sh = load("CN_SHCOMP").resample("ME").last().reindex(sc.index)

print()
print("=" * 72)
print("A. 剪刀差体制（PPI 同比 − CPI 同比，百分点）")
print("=" * 72)
print(f"样本 n={len(sc)} 月（{sc.index.min().date()}→{sc.index.max().date()}）")
print(f"全样本：中位 {sc.median():+.1f}pp | 均值 {sc.mean():+.1f}pp | 内距 [{sc.quantile(0.1):+.1f}, {sc.quantile(0.9):+.1f}]")
print(f"极值：{sc.min():+.1f}pp（{sc.idxmin().date()}）| {sc.max():+.1f}pp（{sc.idxmax().date()}）")
for y, g in sc.groupby(sc.index.year):
    if len(g) >= 8:
        print(f"  {y}: 均值 {g.mean():+5.1f} | 区间 [{g.min():+5.1f}, {g.max():+5.1f}]")

print()
print("=" * 72)
print("B. 剪刀差分位（滚动 60 月）→ 上证 3/6/12 月前瞻")
print("=" * 72)
sc_pct = sc.rolling(60, min_periods=60).apply(lambda x: float((x[:-1] < x[-1]).mean()), raw=True)
sh3 = sh.shift(-3) / sh - 1
sh6 = sh.shift(-6) / sh - 1
sh12 = sh.shift(-12) / sh - 1
bb = pd.concat([sc_pct, sh3, sh6, sh12], axis=1, keys=["p", "sh3", "sh6", "sh12"]).dropna()
print(f"可评样本 n={len(bb)}（{bb.index.min().date()}→{bb.index.max().date()}）")
for name, m in (("极负（终端需求崩）<20%", bb["p"] < 0.2),
                ("中间", (bb["p"] >= 0.2) & (bb["p"] <= 0.8)),
                ("极正（上游挤压）>80%", bb["p"] > 0.8)):
    if m.sum():
        print(f"  {name:22s} n={m.sum():3d}: 上证 3月 {bb.loc[m, 'sh3'].median():+6.1%} / "
              f"6月 {bb.loc[m, 'sh6'].median():+6.1%} / 12月 {bb.loc[m, 'sh12'].median():+6.1%}")
print(f"剪刀差分位 vs 上证 12 月 ρ={bb['p'].corr(bb['sh12'], method='spearman'):+.2f}")
# 水平版（不分位）
bb2 = pd.concat([sc, sh12], axis=1, keys=["sc", "sh12"]).dropna()
for name, m in (("< −2pp", bb2["sc"] < -2), ("> +4pp", bb2["sc"] > 4)):
    if m.sum():
        print(f"  水平{name}: n={m.sum():3d}: 上证 12月 {bb2.loc[m, 'sh12'].median():+6.1%}")

print()
print("=" * 72)
print("C. 机制：剪刀差的构成")
print("=" * 72)
en = load("CN_ENERGY_INDEX").resample("ME").last()
en12 = en.pct_change(12).reindex(sc.index)
hog = load("CN_HOG_SPOT").resample("ME").mean()
hog12 = hog.pct_change(12).reindex(sc.index)
rb = load("CN_REBAR_CLOSE").resample("ME").last()
rb12 = rb.pct_change(12).reindex(sc.index)
print(f"剪刀差 vs 能源 12 月涨幅 ρ={sc.corr(en12, method='spearman'):+.2f}（供给侧驱动）")
print(f"剪刀差 vs 螺纹 12 月涨幅 ρ={sc.corr(rb12, method='spearman'):+.2f}（建筑链）")
print(f"剪刀差 vs 猪价 12 月涨幅 ρ={sc.corr(hog12, method='spearman'):+.2f}（食品端反向：猪涨压 CPI 缩剪刀差）")
print(f"剪刀差 vs PPI 同期 ρ={sc.corr(ppi.reindex(sc.index), method='spearman'):+.2f} | vs CPI ρ={sc.corr(cpi.reindex(sc.index), method='spearman'):+.2f}")

print()
print("=" * 72)
print("D. 半样本 + 极端事件")
print("=" * 72)
mid = bb.index[len(bb) // 2]
for lab, sub in (("前半", bb[bb.index < mid]), ("后半", bb[bb.index >= mid])):
    for name, m in (("<20%", sub["p"] < 0.2), (">80%", sub["p"] > 0.8)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 上证 12月 {sub.loc[m, 'sh12'].median():+6.1%}")
print("极端事件（剪刀差 >+4pp 的连续时段 → 上证 12 月）：")
over = sc[sc > 4]
if len(over):
    grp = (over.index.to_series().diff() > pd.Timedelta(days=45)).cumsum()
    for _, g in over.groupby(grp):
        d0 = g.index[0]
        fwd = sh12.get(d0)
        print(f"  {d0.date()}~{g.index[-1].date()} 峰 {g.max():+.1f}pp → 期初上证 12 月 {fwd if pd.notna(fwd) else float('nan'):+.1%}")

print()
print("=" * 72)
print("E. 当前画像")
print("=" * 72)
print(f"最新（{sc.index[-1].date()}）：PPI {ppi.iloc[-1]:+.1f}% − CPI {cpi.iloc[-1]:+.1f}% = 剪刀差 {sc.iloc[-1]:+.1f}pp")
print(f"滚动 60 月分位 {sc_pct.iloc[-1]:.0%} | 近 6 月变化 {sc.iloc[-1] - sc.iloc[-7]:+.1f}pp")
print(f"全史同分位月份的上证 12 月中位：{(bb.loc[bb['p'].sub(sc_pct.iloc[-1]).abs().idxmin(), 'sh12']) if len(bb) else float('nan'):+.1%}")
