"""检验 72：中国国债 10Y−2Y 曲线——曲线定律的中国版（零新数据）。

CN_10Y_2Y_SPREAD（日频 2002+ 6215 行）全史在册从未做主族。美债
曲线（v2/v20）定律：倒挂 = 衰退前瞻（9/10 命中）；中国版核心问
题——一个没有内生衰退周期、央行直接管理曲线的经济体，曲线还
携带信息吗？
A. 体制：倒挂史（<0 有过吗）、年代中枢、当前 expanding 分位。
B. 曲线水平 → 上证 12 月前瞻（牛陡=复苏？熊平=紧缩？）+ 半样本。
C. 曲线 → 实体（工业/ PPI 12 月前瞻）+ 领先结构。
D. 四象限动量（牛陡/熊平/牛平/熊陡）→ 上证前瞻。
E. 与美国曲线/中美利差（v31）/信用利差（v48）的正交性。
F. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate72.py
"""
import sqlite3
import warnings

import pandas as pd

warnings.filterwarnings("ignore")
DB = "/home/muller/git/marco/backend/dev.db"


def load(code, how="ME") -> pd.Series:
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
    if how == "ME":
        s = s.resample("ME").mean()
    else:
        s = s.resample("ME").last()
    s.index = s.index.to_period("M").to_timestamp("M")
    return s[~s.index.duplicated(keep="last")]


sp = load("CN_10Y_2Y_SPREAD", how="last")  # pp
sh = load("CN_SHCOMP", how="last")
ip = load("CN_IP_YOY", how="ME").dropna()
ppi = load("CN_PPI_YOY", how="ME").dropna()
us10 = load("US_YIELD_10Y", how="last")
us2 = load("US_YIELD_2Y", how="last")
ussp = (us10 - us2).dropna()
cspread = load("CN_CREDIT_SPREAD", how="last")
cn10 = load("CN_YIELD_10Y", how="last")
us10s = load("US_YIELD_10Y", how="last")
spread31 = (cn10 - us10s).dropna()  # 中美 10Y 利差（v31 口径）

shF12 = sh.shift(-12) / sh - 1
shF6 = sh.shift(-6) / sh - 1
spMom3 = sp.diff(3)

print()
print("=" * 72)
print("A. 体制与倒挂史（2002+）")
print("=" * 72)
print(f"n={len(sp)} 月（{sp.index.min().date()}→{sp.index.max().date()}，日频 6215 行月末口径）")
print(f"极值 [{sp.min():.2f}pp（{sp.idxmin().date()}）, {sp.max():.2f}pp（{sp.idxmax().date()}）]")
neg = sp[sp < 0]
print(f"倒挂月（<0）: {len(neg)} 个" + (f"，最近 {neg.index[-1].date()} {neg.iloc[-1]:.2f}pp" if len(neg) else "——中国曲线从未月频倒挂"))
print("年代均值:", " ".join(f"{y}s:{sp[(sp.index.year >= y) & (sp.index.year < y + 10)].mean():.2f}" for y in range(2002, 2027, 5)))
expPct = sp.expanding(min_periods=60).apply(lambda x: (x <= x.iloc[-1]).mean(), raw=False)
print(f"当前 {sp.iloc[-1]:.2f}pp（{sp.index[-1].date()}，全史分位 {(sp < sp.iloc[-1]).mean():.0%}，expanding {expPct.iloc[-1]:.0%}）；3 月动量 {spMom3.iloc[-1]:+.2f}pp")
print("极平段（<0.3pp 连续 ≥3 月）:", end=" ")
flat = (sp < 0.3).astype(int)
fg = (flat != flat.shift()).cumsum()
segs = [g for _, g in sp[flat == 1].groupby(fg[flat == 1]) if len(g) >= 3]
print("; ".join(f"{g.index.min().date()}→{g.index.max().date()} 谷 {g.min():.2f}" for g in segs) if segs else "无")

print()
print("=" * 72)
print("B. 曲线水平 → 上证 12 月前瞻")
print("=" * 72)
bb = pd.concat([sp, shF12], axis=1, keys=["s", "f"]).dropna()
print(f"可评 n={len(bb)}（{bb.index.min().date()}→{bb.index.max().date()}）")
for lab, m in (("极平 <20 分位", bb["s"] <= bb["s"].quantile(0.2)),
               ("偏平 20-40", (bb["s"] > bb["s"].quantile(0.2)) & (bb["s"] <= bb["s"].quantile(0.4))),
               ("中带 40-60", (bb["s"] > bb["s"].quantile(0.4)) & (bb["s"] <= bb["s"].quantile(0.6))),
               ("偏陡 60-80", (bb["s"] > bb["s"].quantile(0.6)) & (bb["s"] <= bb["s"].quantile(0.8))),
               ("极陡 >80 分位", bb["s"] > bb["s"].quantile(0.8))):
    if m.sum():
        print(f"  {lab:11s} n={m.sum():3d}: 上证 12 月 {bb.loc[m,'f'].median():+6.1%} | 正比例 {bb.loc[m,'f'].gt(0).mean():.0%}")
mid = bb.index[len(bb) // 2]
for lab, sub in (("前半", bb[bb.index < mid]), ("后半", bb[bb.index >= mid])):
    for name, m in (("极平", sub["s"] <= sub["s"].quantile(0.2)), ("极陡", sub["s"] > sub["s"].quantile(0.8))):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 上证 {sub.loc[m,'f'].median():+6.1%}/{sub.loc[m,'f'].gt(0).mean():.0%}")
# 绝对阈值版（0.3/0.6/0.9pp 固定线，跨体制更严）
print("绝对阈值版:")
for lab, m in (("深平 <0.35pp", bb["s"] < 0.35), ("中性 0.35-0.7", (bb["s"] >= 0.35) & (bb["s"] < 0.7)), ("陡 >0.9pp", bb["s"] >= 0.9)):
    if m.sum():
        print(f"  {lab:11s} n={m.sum():3d}: 上证 12 月 {bb.loc[m,'f'].median():+6.1%}/{bb.loc[m,'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("C. 曲线 → 实体前瞻（工业 / PPI）")
print("=" * 72)
for name, ser in (("工业增加值同比", ip), ("PPI 同比", ppi)):
    j = pd.concat([sp, ser, ser.shift(-12)], axis=1, keys=["s", "n", "f"]).dropna()
    print(f"  {name} n={len(j)}：同期 ρ={j['s'].corr(j['n'], method='spearman'):+.2f}，12 月后变化 高分位 {j.loc[j['s'] > j['s'].quantile(0.8), 'f'].median() - j.loc[j['s'] > j['s'].quantile(0.8), 'n'].median():+.1f}pp vs 低分位 {j.loc[j['s'] <= j['s'].quantile(0.2), 'f'].median() - j.loc[j['s'] <= j['s'].quantile(0.2), 'n'].median():+.1f}pp")
    for lag in (6, 12):
        k = pd.concat([sp, ser.shift(-lag)], axis=1).dropna()
        print(f"    领先 {lag} 月 ρ={k.iloc[:, 0].corr(k.iloc[:, 1], method='spearman'):+.2f}")

print()
print("=" * 72)
print("D. 四象限动量（牛陡/熊平/牛平/熊陡）→ 上证前瞻")
print("=" * 72)
dd = pd.concat([sp, spMom3, shF12], axis=1, keys=["s", "m", "f"]).dropna()
med = dd["m"].median()
for lab, m in (("熊平（低水平×走平）", (dd["m"] < 0) & (dd["s"] <= dd["s"].median())),
               ("牛陡（低/中水平×走陡）", (dd["m"] > 0) & (dd["s"] <= dd["s"].median())),
               ("熊陡（高水平×走陡）", (dd["m"] > 0) & (dd["s"] > dd["s"].median())),
               ("走平×高水平", (dd["m"] < 0) & (dd["s"] > dd["s"].median()))):
    if m.sum():
        print(f"  {lab:16s} n={m.sum():3d}: 上证 12 月 {dd.loc[m,'f'].median():+6.1%}/{dd.loc[m,'f'].gt(0).mean():.0%}")
midD = dd.index[len(dd) // 2]
for lab, sub in (("前半", dd[dd.index < midD]), ("后半", dd[dd.index >= midD])):
    for name, m in (("熊平", (sub["m"] < 0) & (sub["s"] <= sub["s"].median())), ("牛陡", (sub["m"] > 0) & (sub["s"] <= sub["s"].median()))):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 上证 {sub.loc[m,'f'].median():+6.1%}/{sub.loc[m,'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("E. 正交性：美国曲线 / 中美利差 / 信用利差")
print("=" * 72)
jj = pd.concat([sp, ussp], axis=1, keys=["cn", "us"]).dropna()
print(f"  中美曲线同期 ρ={jj['cn'].corr(jj['us'], method='spearman'):+.2f}（全球同步性）")
jk = pd.concat([sp, spread31], axis=1, keys=["cn", "d31"]).dropna()
print(f"  CN 曲线 vs 中美 10Y 利差（v31）ρ={jk['cn'].corr(jk['d31'], method='spearman'):+.2f}")
jl = pd.concat([sp, cspread], axis=1, keys=["cn", "cs"]).dropna()
print(f"  CN 曲线 vs 信用利差（v48）ρ={jl['cn'].corr(jl['cs'], method='spearman'):+.2f}")

print()
print("=" * 72)
print("F. 当前画像")
print("=" * 72)
print(f"CN 10Y−2Y {sp.iloc[-1]:.2f}pp（{sp.index[-1].date()}，expanding {expPct.iloc[-1]:.0%} 分位），3 月动量 {spMom3.iloc[-1]:+.2f}pp")
print(f"对照：US 10Y−2Y {ussp.iloc[-1]:+.2f}pp；上证 12 月 {(sh.iloc[-1] / sh.iloc[-13] - 1):+.1%}；中美 10Y 利差 {spread31.iloc[-1]:+.2f}pp")
print("CN 曲线近 24 月(季检): " + " ".join(f"{d.date()}:{v:.2f}" for d, v in sp.tail(24).items() if d.month in (1, 4, 7, 10)))
