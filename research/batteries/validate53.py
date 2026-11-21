"""检验 53：猪周期——CPI 食品之王的宏观传导。

猪价是中国 CPI 的头号扰动项（食品权重高、猪供给由能繁母猪决定、
10 个月生物学时滞自成周期）。数据：CN_HOG_SPOT 生猪现货成交均价
（周频 2015-01 起 591 条，元/公斤）。
A. 猪周期体制：完整周期刻画（2016 峰、2018 谷、2019-20 非瘟
   超级周期、2021 崩塌、2023-26 磨底深亏）+ 成本线（约 13-14）。
B. 猪价分位/动量 → 中国 CPI 同比前瞻 → 上证/国债前瞻。
C. 机制：猪价 vs CPI 同期 ρ（食品之王验证）；猪价急涨期货币政策
   两难（2019-10 CPI 3.8% 而 PPI 负 = 结构性通胀）。
D. 半样本 + 极端事件（2019 非瘟、2021 崩塌、2025-26 深亏）。
E. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate53.py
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


hog_w = load("CN_HOG_SPOT")
hog = hog_w.resample("ME").mean().dropna()
cpi = load("CN_CPI_YOY")
cpi.index = cpi.index.to_period("M").to_timestamp("M")
cpi = cpi.reindex(hog.index)
ppi = load("CN_PPI_YOY")
ppi.index = ppi.index.to_period("M").to_timestamp("M")
ppi = ppi.reindex(hog.index)
sh = load("CN_SHCOMP").resample("ME").last().reindex(hog.index)

print()
print("=" * 72)
print("A. 猪周期体制（月均成交价，元/公斤；成本线约 13-14）")
print("=" * 72)
print(f"样本 n={len(hog)} 月（{hog.index.min().date()}→{hog.index.max().date()}）")
print(f"全样本：中位 {hog.median():.1f} | 均值 {hog.mean():.1f} | 内距 [{hog.quantile(0.1):.1f}, {hog.quantile(0.9):.1f}]")
print(f"极值：低 {hog.min():.1f}（{hog.idxmin().date()}）| 高 {hog.max():.1f}（{hog.idxmax().date()}）")
print(f"低于 13（成本线）月份占比 {(hog < 13).mean():.0%}")
for y, g in hog.groupby(hog.index.year):
    print(f"  {y}: 均值 {g.mean():5.1f} | 区间 [{g.min():5.1f}, {g.max():5.1f}]")

# 周期峰谷
print("周期峰谷（24 月窗口极值切换）：")
peaks, troughs = [], []
for i in range(12, len(hog) - 12):
    w = hog.iloc[i - 12:i + 12]
    if hog.iloc[i] == w.max() and (not peaks or (hog.index[i] - peaks[-1][0]).days > 365):
        peaks.append((hog.index[i], hog.iloc[i]))
    if hog.iloc[i] == w.min() and (not troughs or (hog.index[i] - troughs[-1][0]).days > 365):
        troughs.append((hog.index[i], hog.iloc[i]))
print("  峰:", [(str(d.date()), round(v, 1)) for d, v in peaks][-5:])
print("  谷:", [(str(d.date()), round(v, 1)) for d, v in troughs][-5:])

print()
print("=" * 72)
print("B. 猪价 → CPI 前瞻 → 股市")
print("=" * 72)
# 猪价同比（12 月）作为通胀冲击强度
hog12 = hog.pct_change(12)
cpi_f3 = cpi.shift(-3)
cpi_f6 = cpi.shift(-6)
bb = pd.concat([hog12, cpi, cpi_f3, cpi_f6], axis=1, keys=["h12", "cpi", "cpi3", "cpi6"]).dropna()
print(f"可评样本 n={len(bb)}")
rho_now = bb["h12"].corr(bb["cpi"], method="spearman")
rho_f3 = bb["h12"].corr(bb["cpi3"], method="spearman")
print(f"猪价 12 月涨幅 vs CPI 同期 ρ={rho_now:+.2f} | vs CPI +3 月 ρ={rho_f3:+.2f}（食品之王验证+时滞）")
for name, m in (("猪价深跌 <20% 分位", bb["h12"] < bb["h12"].quantile(0.2)),
                ("中间", (bb["h12"] >= bb["h12"].quantile(0.2)) & (bb["h12"] <= bb["h12"].quantile(0.8))),
                ("猪价急涨 >80% 分位", bb["h12"] > bb["h12"].quantile(0.8))):
    if m.sum():
        print(f"  {name:18s} n={m.sum():3d}: CPI 同期 {bb.loc[m, 'cpi'].median():+5.1f}% | "
              f"CPI +3 月 {bb.loc[m, 'cpi3'].median():+5.1f}% | CPI +6 月 {bb.loc[m, 'cpi6'].median():+5.1f}%")
# 猪急涨 → 上证前瞻
sh12 = sh.shift(-12) / sh - 1
bb2 = pd.concat([hog12, sh12], axis=1, keys=["h12", "sh12"]).dropna()
for name, m in (("深跌 <20%", bb2["h12"] < bb2["h12"].quantile(0.2)),
                ("急涨 >80%", bb2["h12"] > bb2["h12"].quantile(0.8))):
    if m.sum():
        print(f"  猪价{name} → 上证 12 月: n={m.sum():3d} 中位 {bb2.loc[m, 'sh12'].median():+6.1%}")
print(f"猪价 12 月涨幅 vs 上证 12 月前瞻 ρ={bb2['h12'].corr(bb2['sh12'], method='spearman'):+.2f}")

print()
print("=" * 72)
print("C. 机制：结构性通胀两难（猪涨而 PPI 跌 = 滞胀式食品冲击）")
print("=" * 72)
mask_pig_up = hog12 > 0.3
mask_ppi_dn = ppi < 0
both = mask_pig_up & mask_ppi_dn
print(f"猪价 12 月涨 >30% 且 PPI 为负的月份：n={both.sum()}")
if both.sum():
    print(f"  这些月 CPI 中位 {cpi[both].median():+.1f}% | 上证 12 月后中位 {sh12[both].median():+.1%}")
print(f"猪价 12 月涨幅 vs PPI 同期 ρ={hog12.corr(ppi, method='spearman'):+.2f}（食品周期与工业周期脱钩度）")

print()
print("=" * 72)
print("D. 半样本 + 极端事件")
print("=" * 72)
mid = bb.index[len(bb) // 2]
for lab, sub in (("前半", bb[bb.index < mid]), ("后半", bb[bb.index >= mid])):
    for name, q in (("<20%", 0.2), (">80%", 0.8)):
        m = sub["h12"] > sub["h12"].quantile(q) if q > 0.5 else sub["h12"] < sub["h12"].quantile(q)
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: CPI +3 月 {sub.loc[m, 'cpi3'].median():+5.1f}%")
print("极端事件：")
for dt0, dt1, lab in ((("2019-02-01"), ("2019-12-31"), "2019 非瘟超级周期"),
                      (("2021-01-01"), ("2021-12-31"), "2021 崩塌年"),
                      (("2025-01-01"), ("2026-11-30"), "2025-26 磨底深亏")):
    seg = hog[dt0:dt1]
    if len(seg):
        d0 = seg.index[0]
        sh_fwd = sh12.get(d0)
        cpi_peak = cpi[dt0:dt1].max()
        print(f"  {lab}: 猪价 {seg.min():.1f}→{seg.max():.1f} | 区间 CPI 峰 {cpi_peak:+.1f}% | "
              f"期初上证 12 月后 {sh_fwd if sh_fwd is not None and pd.notna(sh_fwd) else float('nan'):+.1%}")

print()
print("=" * 72)
print("E. 当前画像")
print("=" * 72)
print(f"最新（{hog_w.index[-1].date()}）：{hog_w.iloc[-1]:.2f} 元/公斤")
print(f"当月均 {hog.iloc[-1]:.1f} | 12 月变化 {hog12.iloc[-1]:+.1%} | 全史分位 {(hog < hog.iloc[-1]).mean():.0%}")
print(f"距 2019-20 超级峰 {hog.max():.1f}：{(hog.iloc[-1] / hog.max() - 1):+.1%} | 距成本线 13：{(hog.iloc[-1] / 13 - 1):+.1%}")
below13 = hog[hog.index >= "2024-01-01"] < 13
print(f"2024 以来低于成本线月份占比 {below13.mean():.0%}（能繁去化的燃料）")
print(f"当前 CPI {cpi.dropna().iloc[-1]:+.1f}%（{cpi.dropna().index[-1].date()}）| PPI {ppi.dropna().iloc[-1]:+.1f}%")
