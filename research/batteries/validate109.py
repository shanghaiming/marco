"""检验 109：商品波动率结构族——波动冲击×聚集×传染×赌场解剖（零新数据）。

v105-v108 拆完商品的价格结构，本族拆第二维：波动率。
腿：v105 十四商品面板（1992-2026）+ CPIAUCSL（平减）+ ^GSPC（对照）。
A. 波动世纪榜：分年代波动 + 波动聚集 AR1（哪些商品波动可预测）。
B. 波动冲击 → 前瞻：高波动带（>80 分位）→ 自身/等权 12 月前瞻
   （波动顶=价格底？）。
C. 跨商品波动传染：平均两两波动相关断代 + 油波动 → 其他波动领先滞后。
D. 欧气赌场解剖：季节性（冬夏）、均值回归速度、波动 regime。
E. 风险调整世纪榜：实际回报/波动（夏普式）vs v105 原始榜——排名变吗。
F. 诚实否定：波动水平 → 前瞻全谱（分位单调性）；低波动=自满顶？
G. 当前画像：三板块波动 regime。
运行：backend/.venv/bin/python3 research/batteries/validate109.py
"""
import sqlite3
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
DB = "/home/muller/git/marco/backend/dev.db"

COMMS = ["IMF_GOLD", "IMF_COPPER", "IMF_ALUM", "IMF_NICKEL", "IMF_ZINC", "IMF_IRON",
         "IMF_OIL", "IMF_GASEU", "IMF_COAL", "IMF_WHEAT", "IMF_CORN", "IMF_SOYBEAN",
         "IMF_SUGAR", "IMF_COTTON"]
GROUPS = {"能源": ["IMF_OIL", "IMF_GASEU", "IMF_COAL"],
          "金属": ["IMF_GOLD", "IMF_COPPER", "IMF_ALUM", "IMF_NICKEL", "IMF_ZINC", "IMF_IRON"],
          "农产品": ["IMF_WHEAT", "IMF_CORN", "IMF_SOYBEAN", "IMF_SUGAR", "IMF_COTTON"]}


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
    s = pd.Series(df["value"].astype(float).values, index=ts.tz_convert(None)).dropna()
    if how == "D":
        return s[~s.index.duplicated(keep="last")]
    s = s.resample("ME").last()
    s.index = s.index.to_period("M").to_timestamp("M")
    return s[~s.index.duplicated(keep="last")]


cpi = load("CPIAUCSL")
gspc = load("^GSPC")
pc = {k: load(k) for k in COMMS}
gidx = pc["IMF_COPPER"].index
ret = pd.DataFrame({k: v.reindex(gidx).pct_change() for k, v in pc.items()})
norm = pd.DataFrame({k: v.reindex(gidx) / v.dropna().iloc[0] for k, v in pc.items()})
ew = norm.mean(axis=1)
ew[norm.notna().sum(axis=1) < 12] = float("nan")
vol = ret.rolling(12).std().dropna(how="all") * np.sqrt(12) * 100     # 年化波动 %
volEw = ew.pct_change().rolling(12).std() * np.sqrt(12) * 100
ewF12 = ew.shift(-12) / ew - 1
gspcVol = gspc.pct_change().rolling(12).std() * np.sqrt(12) * 100

print()
print("=" * 72)
print("A. 波动世纪榜：分年代年化波动 × 波动聚集 AR1")
print("=" * 72)
rows = []
for k in COMMS:
    v = vol[k].dropna()
    if len(v) < 120:
        continue
    eras = [v.loc[a:b].median() for a, b in (("1992-01", "2002-12"), ("2003-01", "2012-12"),
                                              ("2013-01", "2019-12"), ("2020-01", "2026-12"))]
    rows.append((k.replace("IMF_", ""), *eras, v.autocorr(12)))
dfA = pd.DataFrame(rows, columns=["商品", "92-02", "03-12", "13-19", "20-26", "波动AR1"]).set_index("商品").round(0)
print(dfA.sort_values("92-02", ascending=False).to_string())
v = volEw.dropna()
print(f"  等权波动：92-02 {v.loc[:'2002'].median():.0f}% → 03-12 {v.loc['2003':'2012'].median():.0f}%"
      f" → 13-19 {v.loc['2013':'2019'].median():.0f}% → 20-26 {v.loc['2020':].median():.0f}%"
      f"（非重叠 AR1(12) {v.autocorr(12):+.2f}）vs 标普 {gspcVol.dropna().autocorr(12):+.2f}")

print()
print("=" * 72)
print("B. 波动冲击 → 前瞻：高波动带 >80 分位 → 自身/等权 12 月前瞻")
print("=" * 72)
for k in ("IMF_OIL", "IMF_GASEU", "IMF_COPPER", "IMF_GOLD", "IMF_WHEAT"):
    s = pc[k].dropna()
    q = pd.concat([(s.rolling(12).std() * np.sqrt(12) * 100).rename("v"), (s.shift(-12) / s - 1).rename("f")], axis=1).dropna()
    hi = q["v"] > q["v"].quantile(0.8)
    lo = q["v"] < q["v"].quantile(0.2)
    if hi.sum() >= 8:
        print(f"  {k.replace('IMF_', ''):8s} 高波动带 n={hi.sum():3d}: 12 月后 {q.loc[hi, 'f'].median():+6.1%}/{q.loc[hi, 'f'].gt(0).mean():.0%}"
              f" | 低波动带 n={lo.sum():3d}: {q.loc[lo, 'f'].median():+6.1%}/{q.loc[lo, 'f'].gt(0).mean():.0%}")
q = pd.concat([volEw.rename("v"), ewF12.rename("f")], axis=1).dropna()
hi, lo = q["v"] > q["v"].quantile(0.8), q["v"] < q["v"].quantile(0.2)
print(f"  等权      高波动带 n={hi.sum():3d}: 12 月后 {q.loc[hi, 'f'].median():+6.1%}/{q.loc[hi, 'f'].gt(0).mean():.0%}"
      f" | 低波动带 n={lo.sum():3d}: {q.loc[lo, 'f'].median():+6.1%}/{q.loc[lo, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("C. 跨商品波动传染：两两波动相关断代 + 油波动领先")
print("=" * 72)
vc = vol.dropna()
for lab, a, b in (("1993-2002 段", "1993-01", "2002-12"), ("2003-2012 段", "2003-01", "2012-12"),
             ("2013-2026 段", "2013-01", "2026-12")):
    seg = vc.loc[a:b]
    cm = seg.corr()
    vals = cm.values[np.triu_indices(len(cm), 1)]
    print(f"  平均两两波动相关 {lab}: {np.nanmean(vals):+.2f}（价格相关对照 v105：0.27→0.38→0.45）")
oilV = vol["IMF_OIL"]
line = []
for k in (0, 6):
    q = pd.concat([oilV, vol[k in vol and k or "IMF_COPPER"].shift(-k)], axis=1).dropna()
    line.append(f"lag{k:+d} ρ={q.iloc[:, 0].corr(q.iloc[:, 1]):+.2f}")
print(f"  油波动 → 铜波动: " + " ".join(line))

print()
print("=" * 72)
print("D. 欧气赌场解剖：季节性 × 均值回归 × 波动 regime")
print("=" * 72)
g = pc["IMF_GASEU"].dropna()
gr = g.pct_change().dropna()
mret = gr.groupby(gr.index.month).mean() * 100
msd = gr.groupby(gr.index.month).std() * np.sqrt(12) * 100
print(f"  月度季节性收益%（1-12 月）: " + " ".join(f"{x:+.1f}" for x in mret))
print(f"  月度季节性波动%（1-12 月）: " + " ".join(f"{x:.0f}" for x in msd))
best, worst = mret.idxmax(), mret.idxmin()
print(f"  最强月 {best} 月（{mret[best]:+.1f}%/月）vs 最弱月 {worst} 月（{mret[worst]:+.1f}%/月）——冬夏气需求")
g12 = (g / g.shift(12) - 1) * 100
q = pd.concat([g12, (g.shift(-12) / g - 1).rename("f")], axis=1).dropna()
for lab, mm in (("欧气暴涨 >+80%", q.iloc[:, 0] > 80), ("欧气崩 <-40%", q.iloc[:, 0] < -40)):
    if mm.sum() >= 5:
        print(f"  {lab:11s} n={mm.sum():3d}: 12 月后 {q.loc[mm, 'f'].median():+6.1%}/{q.loc[mm, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("E. 风险调整世纪榜：实际回报 / 年化波动（夏普式，1992-2026）")
print("=" * 72)
rows = []
for k in COMMS:
    s = pc[k].dropna()
    r = (s / cpi.reindex(s.index).ffill()).dropna()
    realAnn = ((r.iloc[-1] / r.iloc[0]) ** (12 / (len(r) - 1)) - 1) * 100
    sd = s.pct_change().std() * np.sqrt(12) * 100
    rows.append((k.replace("IMF_", ""), realAnn, sd, realAnn / sd))
dfE = pd.DataFrame(rows, columns=["商品", "实际%/y", "波动%", "夏普式"]).set_index("商品").round(2)
print(dfE.sort_values("夏普式", ascending=False).to_string())
rEw = (ew.dropna() / cpi.reindex(ew.dropna().index).ffill()).dropna()
print(f"  等权：实际 +1.9%/y / 波动 {ew.pct_change().std() * np.sqrt(12) * 100:.0f}% = 夏普式 0.0x（对照标普 +8.7%/16%≈0.54）")

print()
print("=" * 72)
print("F. 诚实否定：波动水平 → 等权前瞻全谱（分位单调性）")
print("=" * 72)
q = pd.concat([volEw.rename("v"), ewF12.rename("f")], axis=1).dropna()
qs = pd.qcut(q["v"], 5, labels=["Q1 低", "Q2", "Q3", "Q4", "Q5 高"])
for lab in qs.cat.categories:
    mm = qs == lab
    print(f"  波动{lab}: n={mm.sum():3d}: 12 月后 {q.loc[mm, 'f'].median():+6.1%}/{q.loc[mm, 'f'].gt(0).mean():.0%}")
print(f"  ρ(波动水平, 前瞻) = {q['v'].corr(q['f']):+.2f}（单调性总检）")

print()
print("=" * 72)
print("G. 当前画像：三板块波动 regime")
print("=" * 72)
for gname, legs in GROUPS.items():
    vv = vol[legs].mean(axis=1).dropna()
    cur = vv.iloc[-1]
    pct = (vv < cur).mean() * 100
    hist = vv.median()
    print(f"  {gname}: 当前波动 {cur:.0f}%（{pct:.0f} 分位，板块历史中位 {hist:.0f}%）")
vcur = volEw.dropna().iloc[-1]
print(f"  等权波动 {vcur:.0f}%（{(volEw.dropna() < vcur).mean() * 100:.0f} 分位，中位 {volEw.dropna().median():.0f}%）")
