"""检验 68：中证500——中盘周期腿与三档风格谱系（新数据族）。

v59 用创业板指/沪深300 建了小/大两档风格钟；本族补入中证500
（2005-01 起 5314 日，新浪 sh000905）把谱系补成大/中/小三档。
核心假说：中证500 = 剔除大盘蓝筹后的市值前 500，周期股含量最高
→ 与 PPI/螺纹（v45/v46 上游链）的联动应强于大小盘两档。
A. 体制：中证500 全史 + 中/大相对钟（vs v59 小/大钟的谱系对照）。
B. 周期含量：500/300 相对钟 vs PPI/螺纹（同期 + 前瞻），与 300、
   创业板两档的周期敏感度对比。
C. 三档谱系前瞻：中盘 z 极端 → 三档各自 12 月前瞻；相对钟极端 →
   反转检验（v59 小盘极致后大盘跑赢的中盘版）。
D. 中盘动量：CSI500 滚动 12 月收益 z → 上证前瞻（大反向家族再验）。
E. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate68.py
"""
import sqlite3
import warnings

import pandas as pd

warnings.filterwarnings("ignore")
DB = "/home/muller/git/marco/backend/dev.db"


def load(code, monthly=False) -> pd.Series:
    con = sqlite3.connect(DB)
    df = pd.read_sql(
        """SELECT t.timestamp, t.value FROM time_series t
        JOIN series_metadata s ON t.series_id=s.id JOIN indicator i ON s.indicator_id=i.id
        WHERE i.code=? ORDER BY t.timestamp""", con, params=(code,))
    con.close()
    ts = pd.to_datetime(df["timestamp"], utc=True)
    if isinstance(ts, pd.Series):
        ts = pd.DatetimeIndex(ts)
    s = pd.Series(df["value"].astype(float).values, index=ts.tz_convert(None))
    if monthly:
        s.index = s.index.to_period("M").to_timestamp("M")
        return s[~s.index.duplicated(keep="last")]
    s = s.resample("ME").last()
    s.index = s.index.to_period("M").to_timestamp("M")
    return s[~s.index.duplicated(keep="last")]


csi5 = load("CN_CSI500")
csi3 = load("CN_CSI300")
cx = load("CN_CHINEXT")
sh = load("CN_SHCOMP")
ppi = load("CN_PPI_YOY", monthly=True)
rebar = load("CN_REBAR_CLOSE")
W = 60

shF = sh.shift(-12) / sh - 1
f5 = csi5.shift(-12) / csi5 - 1
f3 = csi3.shift(-12) / csi3 - 1
fcx = cx.shift(-12) / cx - 1
rel = csi5 / csi3  # 中/大相对钟（升 = 中盘跑赢）
relCx = cx / csi3  # 小/大相对钟（v59）
relF = rel.shift(-12) / rel - 1

print()
print("=" * 72)
print("A. 中证500 体制与三档谱系（2005+ / 2010-06+ 三档齐）")
print("=" * 72)
print(f"中证500 n={len(csi5)} 月（{csi5.index.min().date()}→{csi5.index.max().date()}）")
print(f"极值 [{csi5.min():.0f}（{csi5.idxmin().date()}）, {csi5.max():.0f}（{csi5.idxmax().date()}）] | 当前 {csi5.iloc[-1]:.0f}")
print(f"中/大钟（500/300）: 当前 {rel.iloc[-1]:.3f}，极值 [{rel.min():.3f}（{rel.idxmin().date()}）, {rel.max():.3f}（{rel.idxmax().date()}）]")
print(f"小/大钟（创业/300）: 当前 {relCx.iloc[-1]:.3f}，极值 [{relCx.min():.3f}（{relCx.idxmin().date()}）, {relCx.max():.3f}（{relCx.idxmax().date()}）]")
r5pct = (csi5 < csi5.iloc[-1]).mean()
print(f"当前中证500 全史分位 {r5pct:.0%}；12 月动量 {(csi5.iloc[-1]/csi5.iloc[-13]-1):+.1%}")
# 相对钟年代均值
both = pd.concat([rel, relCx], axis=1, keys=["mid", "small"]).dropna()
print("相对钟年代内变化（首月→末月）:", " ".join(
    f"{y}:中/大{g['mid'].iloc[-1]/g['mid'].iloc[0]-1:+.0%}/小/大{g['small'].iloc[-1]/g['small'].iloc[0]-1:+.0%}"
    for y, g in both.groupby(both.index.year) if len(g) >= 10))

print()
print("=" * 72)
print("B. 周期含量：中/大钟 vs PPI / 螺纹")
print("=" * 72)
jj = pd.concat([rel, ppi, rebar], axis=1, keys=["rel", "ppi", "rb"]).dropna()
print(f"可评 n={len(jj)}（{jj.index.min().date()}→{jj.index.max().date()}）")
print(f"中/大钟 vs PPI 同期 ρ={jj['rel'].corr(jj['ppi'], method='spearman'):+.2f}")
rb12 = jj["rb"].pct_change(12)
print(f"中/大钟 vs 螺纹 12 月动量同期 ρ={jj['rel'].corr(rb12, method='spearman'):+.2f}")
jj2 = pd.concat([relCx, ppi], axis=1, keys=["rel", "ppi"]).dropna()
print(f"小/大钟 vs PPI 同期 ρ={jj2['rel'].corr(jj2['ppi'], method='spearman'):+.2f}（对照：小盘成长周期含量）")
jj3 = pd.concat([csi3, ppi], axis=1, keys=["v", "ppi"]).dropna()
z3 = (jj3["v"] / jj3["v"].shift(12)).corr(jj3["ppi"], method="spearman")
print(f"沪深300 12 月动量 vs PPI 同期 ρ={z3:+.2f}")
z5 = (csi5 / csi5.shift(12)).corr(ppi.reindex(csi5.index), method="spearman")
print(f"中证500 12 月动量 vs PPI 同期 ρ={z5:+.2f}")

print()
print("=" * 72)
print("C. 三档谱系前瞻：中盘温度 z 分档")
print("=" * 72)
z5s = (csi5 - csi5.rolling(W, min_periods=36).mean()) / csi5.rolling(W, min_periods=36).std()
bb = pd.concat([z5s, f5, f3, fcx, relF], axis=1, keys=["z", "f5", "f3", "fcx", "relF"]).dropna()
print(f"可评 n={len(bb)}")
for lab, m in (("深热 >+1σ", bb["z"] > 1), ("温热 0~+1σ", (bb["z"] > 0) & (bb["z"] <= 1)),
               ("温冷 -1~0σ", (bb["z"] > -1) & (bb["z"] <= 0)), ("深冷 <-1σ", bb["z"] <= -1)):
    if m.sum():
        sub = bb.loc[m]
        print(f"  {lab:9s} n={m.sum():3d}: 中证500 {sub['f5'].median():+6.1%} | 沪深300 {sub['f3'].median():+6.1%} | 创业板 {sub['fcx'].median():+6.1%} | 中/大相对 {sub['relF'].median():+6.1%}")
mid = bb.index[len(bb) // 2]
for lab, sub in (("前半", bb[bb.index < mid]), ("后半", bb[bb.index >= mid])):
    m = sub["z"] > 1
    if m.sum():
        print(f"  {lab} 深热: n={m.sum():3d}: 中证500 {sub.loc[m,'f5'].median():+6.1%} | 中/大相对 {sub.loc[m,'relF'].median():+6.1%}")

print()
print("=" * 72)
print("D. 相对钟极端 → 反转（v59 中盘版，滚动分位秩）")
print("=" * 72)
# 滚动 120 月分位秩（当前值在过去 10 年中的位置），对趋势比值比 max 归一稳健
relRank = rel.rolling(120, min_periods=60).apply(lambda x: (x <= x.iloc[-1]).mean(), raw=False)
dd = pd.concat([rel, relRank, relF], axis=1, keys=["rel", "p", "f"]).dropna()
for lab, m in (("钟高分位 >80%", dd["p"] > 0.8), ("钟低分位 <20%", dd["p"] < 0.2)):
    if m.sum():
        print(f"  {lab}: n={m.sum():3d}: 此后 12 月中/大相对 {dd.loc[m,'f'].median():+6.1%} | 正比例 {dd.loc[m,'f'].gt(0).mean():.0%}")
midd = dd.index[len(dd) // 2]
for lab, sub in (("前半", dd[dd.index < midd]), ("后半", dd[dd.index >= midd])):
    for name, m in (("高分位", sub["p"] > 0.8), ("低分位", sub["p"] < 0.2)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 中/大相对 {sub.loc[m,'f'].median():+6.1%} | 正比例 {sub.loc[m,'f'].gt(0).mean():.0%}")
# 温冷带半样本补充（C 段）
mb = bb.copy()
for lab, sub in (("前半", mb[mb.index < mid]), ("后半", mb[mb.index >= mid])):
    for name, m in (("温冷 -1~0σ", (sub["z"] > -1) & (sub["z"] <= 0)), ("温热 0~+1σ", (sub["z"] > 0) & (sub["z"] <= 1))):
        if m.sum():
            print(f"  C 补 {lab} {name}: n={m.sum():3d}: 中证500 {sub.loc[m,'f5'].median():+6.1%}")

print()
print("=" * 72)
print("E. 当前画像")
print("=" * 72)
print(f"中证500 {csi5.iloc[-1]:.0f}（{csi5.index[-1].date()}），全史分位 {(csi5 < csi5.iloc[-1]).mean():.0%}")
print(f"12 月动量 {(csi5.iloc[-1]/csi5.iloc[-13]-1):+.1%} | 3 月动量 {(csi5.iloc[-1]/csi5.iloc[-4]-1):+.1%}")
print(f"中/大钟 {rel.iloc[-1]:.3f}（10 年分位 {relRank.iloc[-1]:.0%}）| 小/大钟 {relCx.iloc[-1]:.3f}")
print(f"中盘 z {z5s.iloc[-1]:+.2f}σ")
print("2026 各月中/大钟: " + " ".join(f"{d.date()}:{v:.3f}" for d, v in rel[rel.index.year == 2026].tail(8).items()))
print("三档 2026 年内涨跌: 中证500 " + f"{csi5[csi5.index.year==2026].iloc[-1]/csi5[csi5.index.year==2025].iloc[-1]-1:+.1%}"
      + " | 沪深300 " + f"{csi3[csi3.index.year==2026].iloc[-1]/csi3[csi3.index.year==2025].iloc[-1]-1:+.1%}"
      + " | 创业板 " + f"{cx[cx.index.year==2026].iloc[-1]/cx[cx.index.year==2025].iloc[-1]-1:+.1%}")
