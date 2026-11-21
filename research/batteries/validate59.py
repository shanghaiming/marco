"""检验 59：大小盘轮动（沪深300 ÷ 创业板指）——A股风格钟。

v47 已有沪深300（2002+），本族补创业板指（2010-06+）分母腿。
比值 ↑ = 大盘/价值占优，↓ = 小盘/成长占优——流动性、风险偏好与
制度周期（并购潮/供改/核心资产/量化微盘）的三重表达。
A. 体制：年度均值切风格年代（2013-15 小盘疯牛 / 2016-17 价值回归 /
   2019-21 核心资产 / 2024-25 微盘狂潮）。
B. 比值滚动分位 → 两腿各自 12 月前瞻 + 相对差（CSI300−创业板）。
C. 机制：比值 12 月变化 vs M1（存款搬家先炒小）/ 信用利差 v48 /
   量能 v42 / 两融 v43。
D. 半样本 + 极端事件（2015-06 小盘泡沫顶 / 2017 供改价值 /
   2021-02 茅指数顶 / 2024-02 微盘崩）。
E. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate59.py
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


csi = load("CN_CSI300").resample("ME").last()
cx = load("CN_CHINEXT").resample("ME").last()
j = pd.concat([csi, cx], axis=1, keys=["csi", "cx"]).dropna()
ratio = j["csi"] / j["cx"]
csiF = j["csi"].shift(-12) / j["csi"] - 1   # 前瞻：各自 12 月
cxF = j["cx"].shift(-12) / j["cx"] - 1
relF = csiF - cxF                            # 相对：大盘−小盘

print()
print("=" * 72)
print("A. 大小盘体制（沪深300 ÷ 创业板指；比值↑=大盘/价值占优）")
print("=" * 72)
print(f"样本 n={len(ratio)} 月（{ratio.index.min().date()}→{ratio.index.max().date()}）")
print(f"中位 {ratio.median():.2f} | 极值 [{ratio.min():.2f}（{ratio.idxmin().date()}）, {ratio.max():.2f}（{ratio.idxmax().date()}）]")
print("年度均值:", " ".join(f"{y}:{g.mean():.2f}" for y, g in ratio.groupby(ratio.index.year)))
rp = ratio.rolling(60, min_periods=48).apply(lambda x: float((x[:-1] < x[-1]).mean()), raw=True)

print()
print("=" * 72)
print("B. 比值滚动 60 月分位 → 两腿 12 月前瞻 + 相对差")
print("=" * 72)
bb = pd.concat([rp, csiF, cxF, relF], axis=1, keys=["p", "csi", "cx", "rel"]).dropna()
print(f"可评 n={len(bb)}（{bb.index.min().date()}→{bb.index.max().date()}）")
for lab, m in (("<20%（小盘极致）", bb["p"] < 0.2), ("20-50%", (bb["p"] >= 0.2) & (bb["p"] < 0.5)),
               ("50-80%", (bb["p"] >= 0.5) & (bb["p"] < 0.8)), (">80%（大盘极致）", bb["p"] >= 0.8)):
    if m.sum():
        print(f"  {lab:12s} n={m.sum():3d}: CSI300 {bb.loc[m, 'csi'].median():+6.1%} | 创业板 {bb.loc[m, 'cx'].median():+6.1%} | 相对 {bb.loc[m, 'rel'].median():+6.1%}")
mid = bb.index[len(bb) // 2]
for lab, sub in (("前半", bb[bb.index < mid]), ("后半", bb[bb.index >= mid])):
    for name, m in (("<20%", sub["p"] < 0.2), (">80%", sub["p"] > 0.8)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 相对 {sub.loc[m, 'rel'].median():+6.1%}")

print()
print("=" * 72)
print("C. 机制（比值 12 月变化 Δ 与各流动性变量同期 Spearman）")
print("=" * 72)
dR = ratio.diff(12)
m1 = monthly("CN_M1_YOY")
cs = monthly("CN_CREDIT_SPREAD")
vol = monthly("CN_SHCOMP_VOLUME")
mg = monthly("CN_MARGIN_BALANCE")
volG = vol.pct_change(12)
mgG = mg.pct_change(12)
print(f"Δ比值 vs M1 同比          ρ={dR.corr(m1, method='spearman'):+.2f}（存款搬家先炒小？）")
print(f"Δ比值 vs 信用利差水平      ρ={dR.corr(cs, method='spearman'):+.2f}（利差走扩→逃大盘？v48）")
print(f"Δ比值 vs 量能 12 月增速    ρ={dR.corr(volG, method='spearman'):+.2f}（放量炒小 v42）")
print(f"Δ比值 vs 两融 12 月增速    ρ={dR.corr(mgG, method='spearman'):+.2f}（杠杆追大 v43）")
print(f"比值 vs 量能 12 月增速（水平）ρ={ratio.corr(volG, method='spearman'):+.2f}")

print()
print("=" * 72)
print("D. 极端事件（episode 解剖）")
print("=" * 72)
for d0, d1, lab in (("2013-01-01", "2015-08-31", "2013-15 小盘疯牛（并购潮+杠杆牛）"),
                    ("2016-02-01", "2018-01-31", "2016-17 价值回归（供改+外资）"),
                    ("2019-01-01", "2021-02-28", "2019-21 核心资产（茅指数）"),
                    ("2023-01-01", "2024-06-30", "2023-24 微盘狂潮（量化+雪球）"),
                    ("2024-07-01", "2026-11-30", "2024H2-26 当代段")):
    seg = ratio[d0:d1]
    if len(seg):
        d_chg = seg.iloc[-1] / seg.iloc[0] - 1
        print(f"  {lab}: {seg.iloc[0]:.2f}→{seg.iloc[-1]:.2f}（{d_chg:+.0%}）| 均值 {seg.mean():.2f} | 极值 [{seg.min():.2f}, {seg.max():.2f}]")

print()
print("=" * 72)
print("E. 当前画像")
print("=" * 72)
print(f"最新（{ratio.index[-1].date()}）：CSI300 {j['csi'].iloc[-1]:.0f} ÷ 创业板 {j['cx'].iloc[-1]:.0f} = {ratio.iloc[-1]:.2f}")
print(f"滚动 60 月分位 {rp.iloc[-1]:.0%} | 12 月变化 {dR.iloc[-1]:+.2f}（{dR.iloc[-1]/ratio.iloc[-1]:+.0%}）")
r12c = j["csi"].pct_change(12).iloc[-1]
r12x = j["cx"].pct_change(12).iloc[-1]
print(f"近 12 月：CSI300 {r12c:+.1%} vs 创业板 {r12x:+.1%} → 相对 {r12c-r12x:+.1%}")
print(f"2026 均值 {ratio[ratio.index.year == 2026].mean():.2f} vs 2019-21 均值 {ratio['2019':'2021'].mean():.2f} vs 全史中位 {ratio.median():.2f}")
