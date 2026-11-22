"""检验 101：财政世纪族——80 年收支×债务×产出缺口（零新数据）。

FED_OUTLAYS_M/FED_RECEIPTS_M（1947+ 79 年季度 SAAR $B）、GDP（名义）、
GDPC1（实际 2017 链美元）× GDP_POTENTIAL（CBO 潜在 GDP → 产出缺口）、
US_DEBT（1966+ 60 年 $M→$B）、CPIAUCSL、USREC、CORP_EQUITY_MV、US_SPX。
理论位：财政是最后一个没整族直检的 GDP 大部门（v29 只做中国杠杆脉冲、
v83 只做美财政脉冲——水平与世纪结构从未直检）；债务/GDP 是当代最大
政策争论（Reinhart-Rogoff 90% 阈值）的活体。
A. 体制：支出/GDP 年代线 + 赤字年代线 + 债务/GDP 60 年 + 盈余时代清单。
B. 主检：赤字率带 → 市值 4 季前瞻 + 半样本；支出冲动带 → 前瞻。
C. 条件化：仅扩张月赤字深带 → 入衰退概率；产出缺口带 → 前瞻+衰退；
   债务/GDP 分位带 → 前瞻（水平零信号第五例候选）。
D. 实验场：战后复员 1946-49；1998-2001 盈余时代 → 2001 衰退；
   2009 ARRA；2020-21 CARES（转移支付 → v99 储蓄率 31.8% 联动）。
E. 大诚实否定：赤字 → 此后 CPI（财政通胀假说）；Reinhart-Rogoff 审判
   （债务/GDP >90% vs <90% → 此后实际 GDP 增长）；赤字 vs 信贷同期 ρ。
F. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate101.py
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
    s = pd.Series(df["value"].astype(float).values, index=ts.tz_convert(None)).dropna()
    if how == "QE":
        s = s.resample("QE").last()
        s.index = s.index.to_period("Q").to_timestamp("Q")
    else:
        s = s.resample("ME").last()
        s.index = s.index.to_period("M").to_timestamp("M")
    return s[~s.index.duplicated(keep="last")]


out = load("FED_OUTLAYS_M", "QE")            # 支出 $B SAAR
rct = load("FED_RECEIPTS_M", "QE")           # 收入 $B SAAR
gdp = load("GDP", "QE")                       # 名义 $B
gdpR = load("GDPC1", "QE")                    # 实际 2017 链美元
pot = load("GDP_POTENTIAL", "QE")             # CBO 潜在实际 GDP
debt = load("US_DEBT", "QE")                  # $M
cpi = load("CPIAUCSL")
rec = load("USREC")
emv = load("CORP_EQUITY_MV", "QE")
spx = load("US_SPX")

expG = (out / gdp * 100).dropna()             # 支出/GDP %
recG = (rct / gdp * 100).dropna()             # 收入/GDP %
defG = ((rct - out) / gdp * 100).dropna()     # 盈余率（赤字为负）
debtG = (debt / 1000 / gdp * 100).dropna()    # 债务/GDP %
gap = ((gdpR / pot - 1) * 100).dropna()        # 产出缺口 %
outY = (out / out.shift(4) - 1) * 100          # 支出冲动 4 季
cpi12 = (cpi / cpi.shift(12) - 1) * 100
gdpR4 = (gdpR.shift(-4) / gdpR - 1) * 100      # 此后 4 季实际增长
emvF4 = emv.shift(-4) / emv - 1
fut12 = rec[::-1].rolling(12, min_periods=1).max()[::-1].shift(-1)

print()
print("=" * 72)
print("A. 体制：支出/GDP 年代线 + 赤字年代线 + 债务/GDP + 盈余时代")
print("=" * 72)
print(f"支出/GDP n={len(expG)}（{expG.index.min().date()}→{expG.index.max().date()}）")
print("支出/GDP 年代中枢(%):", " ".join(
    f"{y}s:{expG[(expG.index.year >= y) & (expG.index.year < y + 10)].median():.0f}"
    for y in range(1950, 2030, 10) if len(expG[(expG.index.year >= y) & (expG.index.year < y + 10)]) > 8))
print("盈余率年代中枢(%):", " ".join(
    f"{y}s:{defG[(defG.index.year >= y) & (defG.index.year < y + 10)].median():+.1f}"
    for y in range(1950, 2030, 10) if len(defG[(defG.index.year >= y) & (defG.index.year < y + 10)]) > 8))
surp = defG[defG > 0]
yrs = sorted({d.year for d in surp.index})
runs, cur = [], [yrs[0]]
for y in yrs[1:]:
    if y - cur[-1] <= 2:
        cur.append(y)
    else:
        runs.append(cur)
        cur = [y]
runs.append(cur)
print(f"盈余年份：{yrs}（连续段：{['-'.join(map(str, r)) for r in runs]}）")
print(f"和平赤字极值：最深 {defG.min():.1f}%（{defG.idxmin().date()}）| 最盈余 {defG.max():.1f}%（{defG.idxmax().date()}）")
print(f"债务/GDP：n={len(debtG)}（{debtG.index.min().date()}+）；1966 {debtG.iloc[0]:.0f}% → 1980 低点 {debtG.loc['1966':'1982'].min():.0f}%（{debtG.loc['1966':'1982'].idxmin().date()}）"
      f" → 2020 峰 {debtG.loc['2020'].max():.0f}% → 当前 {debtG.iloc[-1]:.0f}%（{debtG.index[-1].date()}）")
print(f"产出缺口：当前 {gap.iloc[-1]:+.1f}% | 极值 [{gap.min():+.1f}（{gap.idxmin().date()}）, {gap.max():+.1f}（{gap.idxmax().date()}）]")

print()
print("=" * 72)
print("B. 主检：赤字率带 → 市值 4 季前瞻 + 半样本；支出冲动带")
print("=" * 72)
qb = pd.concat([defG, emvF4], axis=1, keys=["v", "f"]).dropna()
for lab, m in (("深赤字 <-6%", qb["v"] < -6), ("中赤字 -6~-3%", (qb["v"] >= -6) & (qb["v"] < -3)),
               ("常赤字 -3~0", (qb["v"] >= -3) & (qb["v"] < 0)), ("盈余 >=0%", qb["v"] >= 0)):
    if m.sum():
        print(f"  {lab:14s} n={m.sum():3d}: 市值 4 季 {qb.loc[m, 'f'].median():+6.1%} | 正比例 {qb.loc[m, 'f'].gt(0).mean():.0%}")
mid = qb.index[len(qb) // 2]
for lab, sub in (("前半", qb[qb.index < mid]), ("后半", qb[qb.index >= mid])):
    for name, m in (("深赤字", sub["v"] < -6), ("盈余", sub["v"] >= 0)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 市值 {sub.loc[m, 'f'].median():+6.1%}/{sub.loc[m, 'f'].gt(0).mean():.0%}")
qo = pd.concat([outY, emvF4], axis=1, keys=["v", "f"]).dropna()
for lab, m in (("<0 缩支", qo["v"] < 0), ("0~4 常态", (qo["v"] >= 0) & (qo["v"] < 4)), ("4~8 扩支", (qo["v"] >= 4) & (qo["v"] < 8)), (">8% 支出冲动", qo["v"] >= 8)):
    if m.sum():
        print(f"  支出 {lab:10s} n={m.sum():3d}: 市值 4 季 {qo.loc[m, 'f'].median():+6.1%} | 正比例 {qo.loc[m, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("C. 条件化：扩张月赤字 → 衰退；产出缺口带；债务/GDP 分位带")
print("=" * 72)
defM = defG.resample("ME").ffill()
jn = pd.concat([defM, fut12, rec], axis=1, keys=["v", "r", "now"]).dropna()
jn = jn[jn["now"] == 0]
print(f"  仅扩张月 n={len(jn)}：基准入衰退概率 {jn['r'].mean():.0%}")
for lab, m in (("深赤字", jn["v"] < -6), ("中赤字", (jn["v"] >= -6) & (jn["v"] < -3)), ("常赤字", (jn["v"] >= -3) & (jn["v"] < 0)), ("盈余", jn["v"] >= 0)):
    if m.sum():
        print(f"    {lab:5s} n={m.sum():3d}: 入衰退概率 {jn.loc[m, 'r'].mean():.0%}")
qg = pd.concat([gap, emvF4], axis=1, keys=["v", "f"]).dropna()
for lab, m in (("<-2 负缺口深", qg["v"] < -2), ("-2~1 正常", (qg["v"] >= -2) & (qg["v"] < 1)), ("1~3 过热", (qg["v"] >= 1) & (qg["v"] < 3)), (">3% 极端过热", qg["v"] >= 3)):
    if m.sum():
        print(f"  缺口 {lab:9s} n={m.sum():3d}: 市值 4 季 {qg.loc[m, 'f'].median():+6.1%} | 正比例 {qg.loc[m, 'f'].gt(0).mean():.0%}")
jn2 = pd.concat([gap.resample("ME").ffill(), fut12, rec], axis=1, keys=["v", "r", "now"]).dropna()
jn2 = jn2[jn2["now"] == 0]
for lab, m in (("负缺口深", jn2["v"] < -2), ("正常", (jn2["v"] >= -2) & (jn2["v"] < 1)), ("过热 >1", jn2["v"] >= 1)):
    if m.sum():
        print(f"    缺口 {lab}: n={m.sum():3d}: 入衰退概率 {jn2.loc[m, 'r'].mean():.0%}")
qdb = pd.concat([debtG, emvF4], axis=1, keys=["v", "f"]).dropna()
p80 = qdb["v"].quantile(0.8)
for lab, m in ((f">{p80:.0f}% 高位（80 分位上）", qdb["v"] > p80), (f"<{p80:.0f}% 正常", qdb["v"] <= p80)):
    if m.sum():
        print(f"  债务 {lab:18s} n={m.sum():3d}: 市值 4 季 {qdb.loc[m, 'f'].median():+6.1%}/{qdb.loc[m, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("D. 实验场：复员/盈余时代/ARRA/CARES")
print("=" * 72)
print(f"  1947-49 复员：支出/GDP 从 {expG.iloc[0]:.0f}%（{expG.index[0].date()}）落至 {expG.loc['1949'].min():.0f}%（1949）→ 1948-49 衰退")
k = emv.index.get_indexer([pd.Timestamp("2001-03-31")], method="ffill")[0]
print(f"  1998-2001 盈余时代（{defG.loc['1998':'2001'].mean():+.1f}% 均值）→ 2001Q2 后 4 季市值 {emv.iloc[k + 4] / emv.iloc[k] - 1:+.1%}（科网熊）")
k = emv.index.get_indexer([pd.Timestamp("2009-03-31")], method="ffill")[0]
print(f"  2009 ARRA（赤字 {defG.loc['2009'].min():.1f}% 和平最深）→ 后 4 季市值 {emv.iloc[k + 4] / emv.iloc[k] - 1:+.1%}")
k = emv.index.get_indexer([pd.Timestamp("2020-06-30")], method="ffill")[0]
print(f"  2020 CARES（赤字 {defG.loc['2020'].min():.1f}% 全史最深）→ 后 4 季市值 {emv.iloc[k + 4] / emv.iloc[k] - 1:+.1%}（转移支付 → v99 储蓄率 31.8%）")

print()
print("=" * 72)
print("E. 大诚实否定：赤字→CPI；Reinhart-Rogoff 审判；赤字 vs 信贷")
print("=" * 72)
jp = pd.concat([defM, cpi12.shift(-12)], axis=1, keys=["v", "f"]).dropna()
for lab, m in (("深赤字", jp["v"] < -6), ("中赤字", (jp["v"] >= -6) & (jp["v"] < -3)), ("常赤字", (jp["v"] >= -3) & (jp["v"] < 0)), ("盈余", jp["v"] >= 0)):
    if m.sum():
        print(f"  此后 12 月 CPI：{lab:5s} n={m.sum():3d}: {jp.loc[m, 'f'].median():+5.1f}%")
jr = pd.concat([debtG, gdpR4], axis=1, keys=["v", "f"]).dropna()
for lab, m in (("债务/GDP >90%", jr["v"] > 90), ("60~90%", (jr["v"] > 60) & (jr["v"] <= 90)), ("<60%", jr["v"] <= 60)):
    if m.sum():
        print(f"  Reinhart-Rogoff 审判：{lab:12s} n={m.sum():3d}: 此后 4 季实际 GDP {jr.loc[m, 'f'].median():+5.1f}%")
ccy = (lambda s: (s / s.shift(4) - 1) * 100)(load("CONSUMER_CREDIT", "QE"))
jf = pd.concat([defG, ccy], axis=1, keys=["d", "c"]).dropna()
print(f"  赤字 vs 家庭信贷同期 ρ={jf['d'].corr(jf['c']):+.2f}（n={len(jf)}）")

print()
print("=" * 72)
print("F. 当前画像")
print("=" * 72)
lastQ = defG.index[-1]
print(f"支出/GDP {expG.iloc[-1]:.0f}% × 收入/GDP {recG.iloc[-1]:.0f}% × 盈余率 {defG.iloc[-1]:+.1f}%（{lastQ.date()}，和平常态带外）× "
      f"债务/GDP {debtG.iloc[-1]:.0f}%（vs 2020 峰 {debtG.loc['2020'].max():.0f}%）× 产出缺口 {gap.iloc[-1]:+.1f}% × 支出冲动 {outY.iloc[-1]:+.1f}%（4 季）")
