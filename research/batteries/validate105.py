"""检验 105：大宗商品世纪族——14 商品 1992-2026 同窗面板（新数据 12 腿）。

腿：IMF PCPS 全球价月度镜像（FRED）12 新腿 + 库内 IMF_GOLD/IMF_COPPER
——统一 1992-01→2026-09 共 417 月：金/铜/铝/镍/锌/铁矿石 + 油/欧气/煤
+ 小麦/玉米/大豆/糖/棉花；中国腿：CN_REBAR_CLOSE 螺纹钢（2010+）、
CN_CU_CLOSE 沪铜（2010+）；宏观腿：CPIAUCSL、CPILFESL、CN_PPI_YOY、
^GSPC、CN_SHCOMP。
理论位：商品是「不生息的实体赌注」——(1) 世纪实际回报（商品超级周期
结构 vs 通胀）；(2) 商品→通胀/中国 PPI 传导（领先还是同步）；
(3) 商品带→股指前瞻（成本毒 v95 的全族扩展）；(4) 中国需求腿
（螺纹钢=地产温度计、沪铜溢价）；(5) 联动结构（金的避险切换）；
(6) 商品动量之谜（动量 or 均值回归）。
A. 世纪线：名义/实际年化榜 + 等权指数年代漂移（超级周期）。
B. 传导：等权指数 12 月变化（领先 0/6/12 月）vs 美核心 CPI / 中国 PPI。
C. 商品带→股指前瞻：等权指数带 → GSPC / 上证 12 月前瞻。
D. 中国需求腿：螺纹钢 12 月 → 上证前瞻；螺纹/铁矿比价（钢厂利润）；
   沪铜 vs 全球铜溢价。
E. 联动结构：金 vs 工业品等权滚动 24 月相关（危机避险切换）；
   平均两两相关年代漂移。
F. 大诚实否定：商品动量（12 月涨幅 → 自身前瞻）；金实际世纪回报
   （通胀对冲成色）。
G. 当前画像。
运行：backend/.venv/bin/python3 research/batteries/validate105.py
"""
import sqlite3
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
DB = "/home/muller/git/marco/backend/dev.db"

MET = {"IMF_GOLD": "金", "IMF_COPPER": "铜", "IMF_ALUM": "铝", "IMF_NICKEL": "镍", "IMF_ZINC": "锌", "IMF_IRON": "铁矿石"}
NRG = {"IMF_OIL": "油", "IMF_GASEU": "欧气", "IMF_COAL": "煤"}
AG = {"IMF_WHEAT": "小麦", "IMF_CORN": "玉米", "IMF_SOYBEAN": "大豆", "IMF_SUGAR": "糖", "IMF_COTTON": "棉花"}
ALL = {**MET, **NRG, **AG}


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


p = {k: load(k) for k in ALL}
rebar = load("CN_REBAR_CLOSE")
shcu = load("CN_CU_CLOSE")
cpi = load("CPIAUCSL")
core = load("CPILFESL")
ppi = load("CN_PPI_YOY")
gspc = load("^GSPC")
sh = load("CN_SHCOMP")

idx = p["IMF_COPPER"].index  # 1992-01→2026-09 基准窗
p = {k: v.reindex(idx) for k, v in p.items()}
norm = pd.DataFrame({k: v / v.dropna().iloc[0] for k, v in p.items()})
ew = norm.mean(axis=1)                       # 等权商品指数（1992=1）
# 金/铜旧腿止 2026-10、12 新腿止 2026-09：末月只剩 2 成分时等权退化——
# 成分覆盖 <12 的月份一律置 NaN，防止两资产伪指数污染
ew[norm.notna().sum(axis=1) < 12] = float("nan")
ew12 = (ew / ew.shift(12) - 1) * 100
cpi12 = (cpi / cpi.shift(12) - 1).reindex(idx) * 100
core12 = (core / core.shift(12) - 1).reindex(idx) * 100
gspcF12 = (gspc.shift(-12) / gspc - 1).reindex(idx)
shF12 = (sh.shift(-12) / sh - 1).reindex(idx)
defl = cpi / cpi.iloc[0]

print()
print("=" * 72)
print("A. 世纪线：14 商品 1992-2026 名义/实际年化 + 等权指数年代漂移")
print("=" * 72)
rows = []
for k, cn in ALL.items():
    s = p[k].dropna()
    if len(s) < 100:
        continue
    nom = (s.iloc[-1] / s.iloc[0]) ** (12 / len(s)) - 1
    realS = (s / defl.reindex(s.index).ffill()).dropna()
    real = (realS.iloc[-1] / realS.iloc[0]) ** (12 / len(realS)) - 1
    rows.append((cn, nom, real, s.iloc[-1] / s.iloc[0] - 1))
rows.sort(key=lambda r: -r[2])
for cn, nom, real, tot in rows:
    print(f"  {cn:4s} 名义 {nom * 100:+5.1f}%/y | 实际 {real * 100:+5.1f}%/y | 世纪累计 {tot * 100:+6.0f}%")
ewV = ew.dropna()
ewReal = (ewV / defl.reindex(ewV.index).ffill()).dropna()
print(f"  等权指数：名义 {(ewV.iloc[-1] / ewV.iloc[0]) ** (12 / (len(ewV) - 1)) - 1:+.1%}/y | 实际 {(ewReal.iloc[-1] / ewReal.iloc[0]) ** (12 / (len(ewReal) - 1)) - 1:+.1%}/y"
      f" | 同窗标普名义 {(gspc.reindex(idx).dropna().iloc[-1] / gspc.reindex(idx).dropna().iloc[0]) ** (12 / len(gspc.reindex(idx).dropna())) - 1:+.1%}/y")
for y in range(1992, 2026, 5):
    seg = ew.loc[f"{y}":f"{y + 4}"].dropna()
    if len(seg) > 30:
        print(f"  {y}s+5: 等权年化 {(seg.iloc[-1] / seg.iloc[0]) ** (12 / (len(seg) - 1)) - 1:+.1%}/y"
              f"（赢家 {norm.loc[seg.index].iloc[-1].div(norm.loc[seg.index].iloc[0]).sub(1).idxmax()}）")

print()
print("=" * 72)
print("B. 传导：等权指数 12 月变化（领先 0/6/12 月）→ 美核心 CPI / 中国 PPI")
print("=" * 72)
ppiT = ppi.reindex(idx)
for lab, tgt in (("美核心 CPI 12 月", core12), ("中国 PPI 同比", ppiT)):
    for k in (0, 6, 12):
        q = pd.concat([ew12.shift(k), tgt], axis=1, keys=["v", "f"]).dropna()
        print(f"  {lab} ← 等权 lag{k:2d} 月: ρ={q['v'].corr(q['f']):+.2f}（n={len(q)}）")
q = pd.concat([ew12, ppiT.shift(-6)], axis=1, keys=["v", "f"]).dropna()
print(f"  反向：中国 PPI → 等权 6 月后 ρ={q['v'].corr(q['f']):+.2f}（谁领先谁）")

print()
print("=" * 72)
print("C. 商品带→股指前瞻：等权指数 12 月涨幅带 → GSPC / 上证 12 月前瞻")
print("=" * 72)
for lab, f in (("标普", gspcF12), ("上证", shF12)):
    q = pd.concat([ew12, f], axis=1, keys=["v", "f"]).dropna()
    if len(q) < 60:
        continue
    for bd, mm in (("商品崩 <-30%", q["v"] < -30), ("回落 -30~-10", (q["v"] >= -30) & (q["v"] < -10)),
                   ("稳态 ±10%", (q["v"] >= -10) & (q["v"] <= 10)), ("商品热 >+40%", q["v"] > 40)):
        if mm.sum() >= 5:
            print(f"  {lab} {lab2 if (lab2 := bd) else '':13s} n={mm.sum():3d}: 前瞻 {q.loc[mm, 'f'].median():+6.1%}/{q.loc[mm, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("D. 中国需求腿：螺纹钢 → 上证；钢厂利润（螺纹/铁矿）；沪铜溢价")
print("=" * 72)
rb12 = (rebar / rebar.shift(12) - 1) * 100
q = pd.concat([rb12, shF12], axis=1, keys=["v", "f"]).dropna()
base_med = q["f"].median()
for bd, mm in (("螺纹崩 <-25%", q["v"] < -25), ("稳态 ±10%", (q["v"] >= -10) & (q["v"] <= 10)), ("螺纹热 >+25%", q["v"] > 25)):
    if mm.sum() >= 5:
        print(f"  上证前瞻 | {bd:12s} n={mm.sum():3d}: {q.loc[mm, 'f'].median():+6.1%}/{q.loc[mm, 'f'].gt(0).mean():.0%}（超额 {q.loc[mm, 'f'].median() - base_med:+.1%}）")
margin = (rebar / p["IMF_IRON"].reindex(rebar.index) * 7.2 / 100).dropna()  # 螺纹(¥/t)/铁矿($/dmtu) 伪利润率
mg = (margin / margin.shift(12) - 1) * 100
q = pd.concat([mg, shF12], axis=1, keys=["v", "f"]).dropna()
for bd, mm in (("利润崩 <-25%", q["v"] < -25), ("利润热 >+25%", q["v"] > 25)):
    if mm.sum() >= 5:
        print(f"  钢厂利润带 {bd:12s} n={mm.sum():3d}: 上证前瞻 {q.loc[mm, 'f'].median():+6.1%}/{q.loc[mm, 'f'].gt(0).mean():.0%}")
prem = (shcu / p["IMF_COPPER"].reindex(shcu.index) * 7.2).dropna()  # 沪铜(¥/t)/伦铜($/t) 伪汇率溢价
pm = (prem / prem.shift(12) - 1) * 100
q = pd.concat([pm, shF12], axis=1, keys=["v", "f"]).dropna()
mm = q["v"] > 10
if mm.sum() >= 5:
    print(f"  沪铜溢价飙 >+10%（中国需求热）n={mm.sum():3d}: 上证前瞻 {q.loc[mm, 'f'].median():+6.1%}/{q.loc[mm, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("E. 联动结构：金 vs 工业品滚动 24 月相关 + 平均两两相关年代漂移")
print("=" * 72)
ind = norm[[k for k in NRG if k != "IMF_GOLD"] + [k for k in MET if k != "IMF_GOLD"] + list(AG)].mean(axis=1)
ind12 = (ind / ind.shift(12) - 1) * 100
g12 = (norm["IMF_GOLD"] / norm["IMF_GOLD"].shift(12) - 1) * 100
roll = g12.rolling(24).corr(ind12)
for lab, seg in (("全样本", roll), ("2008 危机", roll.loc["2008":"2009"]), ("2020 疫情", roll.loc["2020":"2021"]), ("2022 通胀", roll.loc["2022":"2023"])):
    s = seg.dropna()
    if len(s) > 6:
        print(f"  金 vs 工业品 ρ（{lab}）：{s.mean():+.2f}")
ch = pd.DataFrame({k: (v / v.shift(12) - 1) * 100 for k, v in p.items()})
for y0, y1, lab in ((1995, 2005, "1995-2004"), (2005, 2015, "2005-2014"), (2015, 2026, "2015-2026")):
    sub = ch.loc[f"{y0}":f"{y1}"].dropna()
    cm = sub.corr()
    vals = cm.values[np.triu_indices(len(cm), 1)]
    print(f"  平均两两相关 {lab}: {vals.mean():+.2f}")

print()
print("=" * 72)
print("F. 大诚实否定：商品动量 / 金的通胀对冲成色")
print("=" * 72)
allR = []
for k, cn in ALL.items():
    s = p[k].dropna()
    c12 = (s / s.shift(12) - 1) * 100
    f12 = s.shift(-12) / s - 1
    allR.append(pd.concat([c12, f12], axis=1, keys=["v", "f"]).assign(c=cn))
pooled = pd.concat(allR).dropna()
for bd, mm in (("崩 <-30%", pooled["v"] < -30), ("冷 -30~-10", (pooled["v"] >= -30) & (pooled["v"] < -10)),
               ("稳 ±10%", (pooled["v"] >= -10) & (pooled["v"] <= 10)), ("热 >+40%", pooled["v"] > 40)):
    if mm.sum() >= 20:
        print(f"  14 商品合并 {bd:11s} n={mm.sum():4d}: 自身 12 月前瞻 {pooled.loc[mm, 'f'].median():+6.1%}/{pooled.loc[mm, 'f'].gt(0).mean():.0%}")
gR = (p["IMF_GOLD"] / defl.reindex(idx).ffill()).dropna()
print(f"  金实际（CPI 平减）1992→2026：年化 {(gR.iloc[-1] / gR.iloc[0]) ** (12 / len(gR)) - 1:+.2%}/y——通胀对冲成色")
ewR2 = (ew / defl.reindex(idx).ffill()).dropna()
print(f"  等权商品实际年化 {(ewR2.iloc[-1] / ewR2.iloc[0]) ** (12 / (len(ewR2) - 1)) - 1:+.2%}/y vs 金——谁是真对冲")

print()
print("=" * 72)
print("G. 当前画像（2026-09）")
print("=" * 72)
for k, cn in ALL.items():
    s = p[k].dropna()
    if s.empty:
        continue
    c12 = (s.iloc[-1] / s.iloc[-13] - 1) * 100
    peak = s.loc["2021":].max()
    print(f"  {cn:4s} 收 {s.iloc[-1]:8.1f} | 12 月 {c12:+6.1f}% | 距 2021 后峰 {(s.iloc[-1] / peak - 1) * 100:+5.1f}%")
print(f"  等权指数 12 月 {ew12.dropna().iloc[-1]:+.1f}% | 中国 PPI {ppiT.dropna().iloc[-1]:+.1f}% | 美核心 CPI {core12.dropna().iloc[-1]:+.1f}%")
