"""检验 42：量能体制——天量见顶/地量见底（CN_SHCOMP_VOLUME 1990-12 起日频）。

成交量有巨大 secular 趋势（市值扩张），水平分位会被趋势淹没，
核心变换是「量比」= 月均日成交量 / 其 12 月均值（放大/萎缩）。
A. 量比体制分布（地量/天量的年代分布）。
B. 地量/天量事件（量比滚动 60 月分位）→ 上证 3/6/12 月前瞻。
C. 量价配合矩阵：价 12 月涨/跌 × 量能放大/萎缩 → 前瞻（价升量缩=背离？）。
D. 半样本稳健性 + 极端天量大事件逐条。
E. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate42.py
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


vol_d = load("CN_SHCOMP_VOLUME")
sh_d = load("CN_SHCOMP")

# 月均日成交量（交易日数中性），1992-01 起给 12 月均值留窗
vol_m = vol_d.resample("ME").mean()
sh_m = sh_d.resample("ME").last()
vol_m = vol_m["1992-01-01":]
sh_m = sh_m.reindex(vol_m.index)

vr = vol_m / vol_m.rolling(12).mean()  # 量比：>1 放大，<1 萎缩
vr_pct = vr.rolling(60, min_periods=60).apply(lambda x: float((x[:-1] < x[-1]).mean()), raw=True)

sh3 = sh_m.shift(-3) / sh_m - 1
sh6 = sh_m.shift(-6) / sh_m - 1
sh12 = sh_m.shift(-12) / sh_m - 1

print("=" * 72)
print("A. 量比体制分布（量比 = 月均日成交量 / 12 月均值）")
print("=" * 72)
print(f"样本 n={len(vr.dropna())} 月（{vr.dropna().index.min().date()}→{vr.dropna().index.max().date()}）")
print(f"量比中位 {vr.median():.2f} | 极端萎缩 <0.6 占比 {(vr < 0.6).mean():.1%} | "
      f"极端放大 >1.5 占比 {(vr > 1.5).mean():.1%}")
print("年代量比均值（<1 = 那个年代量能持续萎缩）：")
print(vr.groupby(vr.index.year).mean().round(2).to_string())

print()
print("=" * 72)
print("B. 地量/天量事件（量比滚动 60 月分位）→ 上证 3/6/12 月前瞻")
print("=" * 72)
bb = pd.concat([vr_pct, sh3, sh6, sh12], axis=1, keys=["p", "sh3", "sh6", "sh12"]).dropna()
print(f"可评样本 n={len(bb)}（{bb.index.min().date()}→{bb.index.max().date()}）")
for name, m in (("地量 <20% 分位", bb["p"] < 0.2),
                ("中间", (bb["p"] >= 0.2) & (bb["p"] <= 0.8)),
                ("天量 >80% 分位", bb["p"] > 0.8)):
    if m.sum():
        print(f"  {name:12s} n={m.sum():3d}: 3 月 {bb.loc[m, 'sh3'].median():+6.1%} / "
              f"6 月 {bb.loc[m, 'sh6'].median():+6.1%} / 12 月 {bb.loc[m, 'sh12'].median():+6.1%}")
rho = bb["p"].corr(bb["sh12"], method="spearman")
print(f"量比分位 vs 上证 12 月前瞻 Spearman ρ={rho:+.2f}（负=天量领先弱市）")

print()
print("=" * 72)
print("C. 量价配合矩阵：价 12 月涨跌 × 量能放大/萎缩 → 12 月前瞻")
print("=" * 72)
prc12 = sh_m.pct_change(12)
cc = pd.concat([prc12, vr, sh12], axis=1, keys=["prc", "vr", "sh12"]).dropna()
for plab, pm in (("价升 +10% 以上", cc["prc"] > 0.10), ("价跌 −10% 以上", cc["prc"] < -0.10)):
    for vlab, vm in (("量能放大 >1.1", cc["vr"] > 1.1), ("量能萎缩 <0.9", cc["vr"] < 0.9)):
        m = pm & vm
        if m.sum():
            print(f"  {plab} + {vlab}: n={m.sum():3d}: 上证 12 月中位 {cc.loc[m, 'sh12'].median():+6.1%}")

print()
print("=" * 72)
print("D. 半样本稳健性 + 极端天量大事件")
print("=" * 72)
mid = bb.index[len(bb) // 2]
for lab, sub in (("前半", bb[bb.index < mid]), ("后半", bb[bb.index >= mid])):
    for name, m in (("地量 <20%", sub["p"] < 0.2), ("天量 >80%", sub["p"] > 0.8)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 12 月中位 {sub.loc[m, 'sh12'].median():+6.1%}")
top5 = vr.nlargest(5)
print("史上最大 5 次量比（天量）后 12 月上证：")
for dt, v in top5.items():
    if dt in bb.index:
        print(f"  {dt.date()} 量比 {v:.2f} → 12 月 {bb.loc[dt, 'sh12']:+.1%}")
bot5 = vr.nsmallest(5)
print("史上最小 5 次量比（地量）后 12 月上证：")
for dt, v in bot5.items():
    if dt in bb.index:
        print(f"  {dt.date()} 量比 {v:.2f} → 12 月 {bb.loc[dt, 'sh12']:+.1%}")

print()
print("=" * 72)
print("E. 当前画像")
print("=" * 72)
print(f"最新完整月（{vol_m.index[-1].date()}）：月均日成交量 {vol_m.iloc[-1]/1e8:.1f} 亿股 | 量比 {vr.iloc[-1]:.2f}"
      f"（滚动 60 月分位 {vr_pct.iloc[-1]:.0%}）")
recent = vol_d.tail(21).mean()
print(f"近 21 交易日日均 {recent/1e8:.1f} 亿股 vs 最新月均 {vol_m.iloc[-1]/1e8:.1f} 亿股"
      f"（{(recent/vol_m.iloc[-1]-1):+.0%}）")
