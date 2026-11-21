"""检验 56：国债期货 T0——债市微观结构（价格动量 × 持仓仓位）。

55 族里债市只有现券收益率（v31/v41）；期货补上两个微观维度：
价格动量 = 久期需求的温度；持仓量 OI = 配置/对冲盘的真实仓位
（增仓上行的债牛才配仓、减仓上行是空头回补）。
数据：CN_T_FUTURES_CLOSE / CN_T_FUTURES_OI（2017-01 起，新浪主连）。
A. 债牛体制：T 年代分布与极端段。
B. 期货-现券镜像验证（vs CN_YIELD_10Y 变化 bp）。
C. T 动量 → 上证前瞻（检验股债跷跷板 vs v41 股债正相关）。
D. 持仓四象限：ΔOI × ΔT → 上证前瞻；OI 12M 增速画像。
E. 半样本 + 事件（2020 疫债牛、2022-11 赎回潮、2024-12 债牛极端）。
F. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate56.py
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


t = load("CN_T_FUTURES_CLOSE")
oi = load("CN_T_FUTURES_OI").reindex(t.index)
y10 = load("CN_YIELD_10Y").reindex(t.index)
sh = load("CN_SHCOMP").reindex(t.index)
tM = t.resample("ME").last()
oiM = oi.resample("ME").last()
yM = y10.resample("ME").last()
shM = sh.resample("ME").last()

print()
print("=" * 72)
print("A. 债牛体制（T0 月频）")
print("=" * 72)
print(f"样本 n={len(tM)} 月（{tM.index.min().date()}→{tM.index.max().date()}）")
print(f"全史：首 {tM.iloc[0]:.2f} → 末 {tM.iloc[-1]:.2f}（累计 {tM.iloc[-1]/tM.iloc[0]-1:+.1%}）")
print(f"极值：低 {tM.min():.2f}（{tM.idxmin().date()}）| 高 {tM.max():.2f}（{tM.idxmax().date()}）")
print(f"当前滚动 60 月分位 {tM.rolling(60).apply(lambda x: float((x[:-1] < x[-1]).mean()), raw=True).iloc[-1]:.0%}")
for y, g in tM.groupby(tM.index.year):
    if len(g) >= 10:
        print(f"  {y}: 末 {g.iloc[-1]:7.2f} | 年内 {g.iloc[-1]/g.iloc[0]-1:+5.1%} | 区间 [{g.min():6.2f}, {g.max():6.2f}]")

print()
print("=" * 72)
print("B. 期货-现券镜像验证")
print("=" * 72)
tChg = tM.pct_change(1)
yChg = yM.diff(1)  # pp
both = pd.concat([tChg, yChg], axis=1, keys=["t", "y"]).dropna()
print(f"月频 n={len(both)}：T 月涨幅 vs 10Y 月变化 ρ={both['t'].corr(both['y']):+.2f}（预期强负=镜像）")

print()
print("=" * 72)
print("C. T 12 月动量 → 上证前瞻（股债跷跷板 vs v41 正相关）")
print("=" * 72)
t12 = tM.pct_change(12)
sh12 = shM.shift(-12) / shM - 1
bb = pd.concat([t12, sh12], axis=1, keys=["t12", "sh12"]).dropna()
print(f"可评 n={len(bb)}（{bb.index.min().date()}→{bb.index.max().date()}）")
for name, m in (("债熊 <−2%", bb["t12"] < -0.02),
                ("中间", (bb["t12"] >= -0.02) & (bb["t12"] <= 0.02)),
                ("债牛 >+2%", bb["t12"] > 0.02)):
    if m.sum():
        print(f"  {name:10s} n={m.sum():3d}: 上证 12月 {bb.loc[m, 'sh12'].median():+6.1%}")
# 分位口径
tp = t12.rolling(48, min_periods=36).apply(lambda x: float((x[:-1] < x[-1]).mean()), raw=True)
bb2 = pd.concat([tp, sh12], axis=1, keys=["p", "sh12"]).dropna()
for name, m in (("<20%", bb2["p"] < 0.2), (">80%", bb2["p"] > 0.8)):
    if m.sum():
        print(f"  动量分位{name}: n={m.sum():3d}: 上证 12月 {bb2.loc[m, 'sh12'].median():+6.1%}")
print(f"T 12 月动量 vs 上证同期 12 月 ρ={t12.corr(shM.pct_change(12), method='spearman'):+.2f}")

print()
print("=" * 72)
print("D. 持仓四象限（ΔOI 12 月 × T 12 月动量）→ 上证 12 月前瞻")
print("=" * 72)
oi12 = oiM.pct_change(12)
quad = pd.concat([t12, oi12, sh12], axis=1, keys=["t12", "oi12", "sh12"]).dropna()
print(f"可评 n={len(quad)}（OI 覆盖 {quad.index.min().date()}→{quad.index.max().date()}）")
med_t, med_oi = quad["t12"].median(), quad["oi12"].median()
for lab, m in (("增仓上行（配置盘债牛）", (quad["t12"] > med_t) & (quad["oi12"] > med_oi)),
               ("减仓上行（空头回补）", (quad["t12"] > med_t) & (quad["oi12"] <= med_oi)),
               ("增仓下行（配置盘接刀）", (quad["t12"] <= med_t) & (quad["oi12"] > med_oi)),
               ("减仓下行（多杀多）", (quad["t12"] <= med_t) & (quad["oi12"] <= med_oi))):
    if m.sum():
        print(f"  {lab:14s} n={m.sum():3d}: 上证 12月 {quad.loc[m, 'sh12'].median():+6.1%}")
print(f"OI 12 月增速 vs T 12 月动量 ρ={quad['oi12'].corr(quad['t12'], method='spearman'):+.2f}")

print()
print("=" * 72)
print("E. 半样本 + 事件")
print("=" * 72)
mid = bb.index[len(bb) // 2]
for lab, sub in (("前半", bb[bb.index < mid]), ("后半", bb[bb.index >= mid])):
    for name, m in (("债熊<-2%", sub["t12"] < -0.02), ("债牛>+2%", sub["t12"] > 0.02)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 上证 12月 {sub.loc[m, 'sh12'].median():+6.1%}")
print("事件：")
for d, lab in (("2020-04-30", "2020 疫情债牛顶"), ("2022-11-30", "2022-11 赎回潮"),
               ("2022-12-31", "2022-12 赎回潮底"), ("2024-12-31", "2024-12 债牛段"),
               ("2025-12-31", "2025 末"), ("2026-11-20", "2026 当前")):
    if pd.Timestamp(d) in t.index:
        i = t.index.get_loc(pd.Timestamp(d))
        base = t.iloc[i]
        o = oi.iloc[i] if not pd.isna(oi.iloc[i]) else float("nan")
        print(f"  {lab}: T {base:.2f} | OI {o:,.0f}" if o == o else f"  {lab}: T {base:.2f}")

print()
print("=" * 72)
print("F. 当前画像")
print("=" * 72)
print(f"最新 T {t.iloc[-1]:.2f}（{t.index[-1].date()}）| 全史 {t.rolling(60).apply(lambda x: float((x[:-1] < x[-1]).mean()), raw=True).iloc[-1]:.0%} 分位（日频 60 月窗）")
print(f"T 12 月动量 {t.iloc[-1]/t.iloc[-252]-1:+.1%} | 10Y 现券 {y10.dropna().iloc[-1]:.2f}%（{y10.dropna().index[-1].date()}）")
print(f"OI 最新 {oi.dropna().iloc[-1]:,.0f} 手（{oi.dropna().index[-1].date()}）| OI 12 月 {oi.dropna().iloc[-1]/oi.dropna().iloc[-253]-1:+.1%} | OI 全史分位 "
      f"{oi.dropna().rolling(60).apply(lambda x: float((x[:-1] < x[-1]).mean()), raw=True).iloc[-1]:.0%}")
