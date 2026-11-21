"""检验 62：盈利分解——上证价格 = 盈利 × 估值，谁在带路（零新数据）。

P = E × PE 恒等式：用 CN_SHCOMP（指数）÷ CN_SHCOMP_PE（260 周
2005+）反推隐含盈利指数 E。价格动量 = 盈利动量 + 估值动量
（对数近似）。哪些成分的动量对价格有前瞻力？
A. 盈利指数体制：年代（2007 盈利泡沫/2015 纯估值牛/2018 盈利
   衰退/2020-21 修复/2024-26 当代）。
B. 盈利动量 → 上证 12 月前瞻；估值动量 → 前瞻（谁带路谁滞后）。
C. 双击/双杀矩阵：盈利 × 估值四象限 → 前瞻。
D. 机制：盈利 vs PPI（价 v54）、vs 工业增加值（量）、vs 用电（v55）、
   vs 剪刀差、vs M1。
E. 半样本 + 极端事件 + 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate62.py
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


sh = load("CN_SHCOMP").resample("ME").last()
pe = load("CN_SHCOMP_PE").resample("ME").last()
j = pd.concat([sh, pe], axis=1, keys=["p", "pe"]).dropna()
j["e"] = j["p"] / j["pe"]  # 隐含盈利指数
e12 = j["e"].pct_change(12)
pe12 = j["pe"].pct_change(12)
p12 = j["p"].pct_change(12)
pF = j["p"].shift(-12) / j["p"] - 1

print()
print("=" * 72)
print("A. 隐含盈利指数体制（E = 上证 ÷ PE）")
print("=" * 72)
print(f"样本 n={len(j)} 月（{j.index.min().date()}→{j.index.max().date()}）")
print(f"盈利 E：中位 {j['e'].median():.0f} | 极值 [{j['e'].min():.0f}（{j['e'].idxmin().date()}）, {j['e'].max():.0f}（{j['e'].idxmax().date()}）]")
print(f"估值 PE：中位 {j['pe'].median():.1f} | 极值 [{j['pe'].min():.1f}（{j['pe'].idxmin().date()}）, {j['pe'].max():.1f}（{j['pe'].idxmax().date()}）] | 当前 {j['pe'].iloc[-1]:.1f}")
print("盈利 E 年度均值:", " ".join(f"{y}:{g.mean():.0f}" for y, g in j["e"].groupby(j.index.year) if len(g) >= 10))
print("价格同比 vs 盈利同比 vs 估值同比（当年均值，%）：")
for y in range(2006, 2027):
    seg = j[j.index.year == y]
    if len(seg) >= 10:
        p = seg["p"].iloc[-1] / j[j.index.year == y - 1]["p"].iloc[-1] - 1 if len(j[j.index.year == y - 1]) else float("nan")
        e = seg["e"].iloc[-1] / j[j.index.year == y - 1]["e"].iloc[-1] - 1 if len(j[j.index.year == y - 1]) else float("nan")
        v = seg["pe"].iloc[-1] / j[j.index.year == y - 1]["pe"].iloc[-1] - 1 if len(j[j.index.year == y - 1]) else float("nan")
        tag = "估值牛" if v > 0.25 and e < 0.1 else "盈利牛" if e > 0.25 and v < 0.1 else "双击" if e > 0.15 and v > 0.15 else "双杀" if e < -0.15 and v < -0.15 else ""
        print(f"  {y}: 价 {p:+6.1%} = 盈利 {e:+6.1%} + 估值 {v:+6.1%} {tag}")

print()
print("=" * 72)
print("B. 谁带路：盈利动量 / 估值动量 → 上证 12 月前瞻")
print("=" * 72)
bb = pd.concat([e12, pe12, pF], axis=1, keys=["e", "v", "f"]).dropna()
print(f"可评 n={len(bb)}（{bb.index.min().date()}→{bb.index.max().date()}）")
for col, name in (("e", "盈利动量"), ("v", "估值动量")):
    for lab, m in ((f"{name} 深负 <-20%", bb[col] < -0.2), (f"{name} 负 -20~0", (bb[col] >= -0.2) & (bb[col] < 0)),
                   (f"{name} 正 0~+20%", (bb[col] >= 0) & (bb[col] < 0.2)), (f"{name} 强 >+20%", bb[col] >= 0.2)):
        if m.sum():
            print(f"  {lab:14s} n={m.sum():3d}: 上证 12 月 {bb.loc[m, 'f'].median():+6.1%} | 正比例 {bb.loc[m,'f'].gt(0).mean():.0%}")
mid = bb.index[len(bb) // 2]
for lab, sub in (("前半", bb[bb.index < mid]), ("后半", bb[bb.index >= mid])):
    for col, name in (("e", "盈利"), ("v", "估值")):
        for tag, m in ((f"{name}<−20", sub[col] < -0.2), (f"{name}>+20", sub[col] > 0.2)):
            if m.sum():
                print(f"  {lab} {tag}: n={m.sum():3d}: {sub.loc[m,'f'].median():+6.1%}")

print()
print("=" * 72)
print("C. 双击/双杀矩阵（盈利 × 估值动量中位分割 → 上证 12 月前瞻）")
print("=" * 72)
eMed, vMed = bb["e"].median(), bb["v"].median()
print(f"中位线：盈利 {eMed:+.1%} | 估值 {vMed:+.1%}")
quads = (
    ("双击（盈↑估↑）", (bb["e"] > eMed) & (bb["v"] > vMed)),
    ("盈利牛（盈↑估↓）", (bb["e"] > eMed) & (bb["v"] <= vMed)),
    ("估值牛（盈↓估↑）", (bb["e"] <= eMed) & (bb["v"] > vMed)),
    ("双杀（盈↓估↓）", (bb["e"] <= eMed) & (bb["v"] <= vMed)),
)
for lab, m in quads:
    if m.sum():
        print(f"  {lab}: n={m.sum():3d}: 上证 12 月 {bb.loc[m,'f'].median():+6.1%} | 正比例 {bb.loc[m,'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("D. 机制：盈利是价还是量的函数")
print("=" * 72)
def monthly(code):
    s = load(code)
    s.index = s.index.to_period("M").to_timestamp("M")
    return s[~s.index.duplicated(keep="last")]
ppi = monthly("CN_PPI_YOY")
ipm = None
for c in ("CN_IP_YOY", "CN_INDUSTRIAL_OUTPUT_YOY", "CN_IND_ADD_VALUE_YOY"):
    try:
        ipm = monthly(c)
        if ipm is not None and len(ipm) > 60:
            print(f"（工业增加值序列：{c}）")
            break
    except Exception:
        ipm = None
ele = monthly("CN_ELECTRICITY_YOY")
sci = monthly("CN_SCISSORS") if True else None
m1 = monthly("CN_M1_YOY")
ppiD = ppi.diff(12)
print(f"盈利 12 月动量 vs PPI 同比变化 ρ={e12.corr(ppiD, method='spearman'):+.2f}（价的函数 v54）")
print(f"盈利 12 月动量 vs PPI 水平 ρ={e12.corr(ppi, method='spearman'):+.2f}")
if ipm is not None:
    print(f"盈利 12 月动量 vs 工业增加值 ρ={e12.corr(ipm, method='spearman'):+.2f}（量的函数）")
if ele is not None and len(ele) > 60:
    print(f"盈利 12 月动量 vs 用电量同比 ρ={e12.reindex(ele.index).corr(ele, method='spearman'):+.2f}（v55 克强指数）")
print(f"盈利 12 月动量 vs M1 同比 ρ={e12.corr(m1, method='spearman'):+.2f}（存款搬家 v58）")

print()
print("=" * 72)
print("E. 当前画像")
print("=" * 72)
ePct = j["e"].rolling(60, min_periods=48).apply(lambda x: float((x[:-1] < x[-1]).mean()), raw=True)
pePct = j["pe"].rolling(60, min_periods=48).apply(lambda x: float((x[:-1] < x[-1]).mean()), raw=True)
print(f"最新（{j.index[-1].date()}）：上证 {j['p'].iloc[-1]:.0f} = 盈利 {j['e'].iloc[-1]:.0f} × PE {j['pe'].iloc[-1]:.1f}")
print(f"盈利：12 月动量 {e12.iloc[-1]:+.1%}（60 月 {ePct.iloc[-1]:.0%} 分位、全史 {((j['e'] < j['e'].iloc[-1]).mean()):.0%}）")
print(f"估值：12 月动量 {pe12.iloc[-1]:+.1%}（60 月 {pePct.iloc[-1]:.0%} 分位、全史 {((j['pe'] < j['pe'].iloc[-1]).mean()):.0%}）")
curQ = "双击" if (e12.iloc[-1] > eMed and pe12.iloc[-1] > vMed) else \
       "盈利牛" if e12.iloc[-1] > eMed else \
       "估值牛" if pe12.iloc[-1] > vMed else "双杀"
print(f"当前象限：{curQ}（中位线上：盈利 {e12.iloc[-1] > eMed} 估值 {pe12.iloc[-1] > vMed}）")
