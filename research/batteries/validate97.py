"""检验 97：公司债世纪族——BAA−AAA 107 年质量利差×大萧条应力测试（零新数据）。

AAA_YIELD×BAA_YIELD（1919-01+ 107 年 1294 月，全库最长未用月频腿）、
USREC（1900+ 衰退月）、INDPRO（1919+ 工业生产，大萧条实体经济腿）、
CORP_EQUITY_MV（1945-10+ 股权市值，前向收益代理）、GDPC1、PPI（1913+）。
理论位：v88 信贷族用 BAA−GS10 超额利差（1953+）判金融化计，本族是质量
利差（BAA−AAA）107 年本体首检——信用利差是「恐惧计」还是「违约计」、
压缩的利差是否前瞻风险（2007 教科书案例）、大萧条 5.64pp 应力测试是
1953+ 窗永远补不上的唯一段。
A. 体制：利差年代中枢 + 极值 + BAA 水平世纪（水平与利差分解）。
B. 主检（引擎候选）：利差水平带 → 股权市值 4 季前瞻（1945+ 80 年）+
   标普 12 月（2004+）+ 半样本。
C. 衰退腿：利差水平/12 月跳升 → 此后 12 月衰退月占比与衰退起点命中
   （1900+ 窗用 USREC 1919 段）。
D. 大萧条应力测试：1929-1933 月度走查 + 1937-38 双底 + 1929 vs 2008
   对比（利差峰×工业生产跌幅）。
E. 大诚实否定：利差带 → 此后 12 月 PPI/CPI 与实际 GDP 4 季前瞻；
   BAA 水平带 vs 利差带信息量对撞。
F. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate97.py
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


aaa = load("AAA_YIELD")
baa = load("BAA_YIELD")
rec = load("USREC")
ip = load("INDPRO", how="ME")
ppi = load("PPI")
cpi = load("CPIAUCSL")
emv = load("CORP_EQUITY_MV", how="QE")
gdpq = load("GDPC1", how="QE")
spx = load("US_SPX")
qs = (baa - aaa).dropna()                      # 质量利差
qs12 = qs - qs.shift(12)                       # 利差 12 月变化
qsPct = qs.rolling(240).apply(lambda x: (x[:-1] < x[-1]).mean() * 100, raw=True)  # 滚动 20 年分位
emvF4 = emv.shift(-4) / emv - 1                # 股权市值 4 季前瞻
spxF12 = spx.shift(-12) / spx - 1
ppi12 = (ppi / ppi.shift(12) - 1) * 100
cpi12 = (cpi / cpi.shift(12) - 1) * 100
gdpF4 = gdpq.shift(-4) / gdpq - 1

print()
print("=" * 72)
print("A. 体制：利差年代中枢 + 极值 + 水平世纪（107 年）")
print("=" * 72)
print(f"利差 n={len(qs)}（{qs.index.min().date()}→{qs.index.max().date()}）；当前 {qs.iloc[-1]:.2f}pp | "
      f"中位 {qs.median():.2f}pp | 极值 [{qs.min():.2f}（{qs.idxmin().date()}）, {qs.max():.2f}（{qs.idxmax().date()}）]")
print("利差年代中枢(pp):", " ".join(
    f"{y}s:{qs[(qs.index.year >= y) & (qs.index.year < y + 10)].median():.2f}"
    for y in range(1920, 2030, 10) if len(qs[(qs.index.year >= y) & (qs.index.year < y + 10)])))
print("BAA 年代中枢(%):", " ".join(
    f"{y}s:{baa[(baa.index.year >= y) & (baa.index.year < y + 10)].median():4.1f}"
    for y in range(1920, 2030, 10) if len(baa[(baa.index.year >= y) & (baa.index.year < y + 10)])))
print(f"BAA 水平：当前 {baa.iloc[-1]:.2f}% | 极值 [{baa.min():.2f}（{baa.idxmin().date()}）, {baa.max():.2f}（{baa.idxmax().date()}）]")

print()
print("=" * 72)
print("B. 主检（引擎候选）：利差水平带 → 股权市值 4 季前瞻（1945+）+ 标普 12 月（2004+）")
print("=" * 72)
qb = pd.concat([qs.resample("QE").last(), emvF4], axis=1, keys=["v", "f"]).dropna()
print(f"股权腿可评 n={len(qb)}（{qb.index.min().date()}→{qb.index.max().date()}）")
for lab, m in ((">2.5pp 危机带", qb["v"] > 2.5), ("1.5~2.5 宽带", (qb["v"] >= 1.5) & (qb["v"] <= 2.5)),
               ("0.75~1.5 中位带", (qb["v"] >= 0.75) & (qb["v"] < 1.5)), ("<0.75pp 压缩带", qb["v"] < 0.75)):
    if m.sum():
        print(f"  {lab:12s} n={m.sum():3d}: 市值 4 季 {qb.loc[m, 'f'].median():+6.1%} | 正比例 {qb.loc[m, 'f'].gt(0).mean():.0%}")
mid = qb.index[len(qb) // 2]
for lab, sub in (("前半", qb[qb.index < mid]), ("后半", qb[qb.index >= mid])):
    for name, m in (("危机带", sub["v"] > 2.5), ("压缩带", sub["v"] < 0.75)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 市值 4 季 {sub.loc[m, 'f'].median():+6.1%}/{sub.loc[m, 'f'].gt(0).mean():.0%}")
jb = pd.concat([qs.reindex(spx.index, method="ffill"), spxF12], axis=1, keys=["v", "f"]).dropna()
print(f"标普腿可评 n={len(jb)}（{jb.index.min().date()}→{jb.index.max().date()}）")
for lab, m in ((">1.5pp", jb["v"] > 1.5), ("0.75~1.5", (jb["v"] >= 0.75) & (jb["v"] <= 1.5)), ("<0.75pp", jb["v"] < 0.75)):
    if m.sum():
        print(f"  {lab:8s} n={m.sum():3d}: 标普 12 月 {jb.loc[m, 'f'].median():+6.1%}/{jb.loc[m, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("C. 衰退腿：利差水平/12 月跳升 → 此后 12 月衰退月占比与衰退起点命中")
print("=" * 72)
jc = pd.concat([qs, rec.shift(-12).rolling(12, min_periods=1).max().shift(-11)], axis=1, keys=["v", "r"]).dropna()
# fut12 列 = t+1..t+12 内是否有衰退月（反向滚动取 max 再对齐）
fut12 = rec[::-1].rolling(12, min_periods=1).max()[::-1].shift(-1)
jc = pd.concat([qs, fut12], axis=1, keys=["v", "r"]).dropna()
print(f"可评 n={len(jc)}（{jc.index.min().date()}→{jc.index.max().date()}）；基准：任意月未来 12 月遇衰退概率 {jc['r'].mean():.0%}")
for lab, m in ((">2.5pp", jc["v"] > 2.5), ("1.5~2.5", (jc["v"] >= 1.5) & (jc["v"] <= 2.5)),
               ("0.75~1.5", (jc["v"] >= 0.75) & (jc["v"] < 1.5)), ("<0.75pp 压缩带", jc["v"] < 0.75)):
    if m.sum():
        print(f"  水平 {lab:10s} n={m.sum():3d}: 未来 12 月衰退概率 {jc.loc[m, 'r'].mean():.0%}")
jd = pd.concat([qs12, fut12], axis=1, keys=["d", "r"]).dropna()
for lab, m in (("跳升 >+1pp", jd["d"] > 1.0), ("±0.5 内平静", jd["d"].abs() <= 0.5), ("收窄 >−0.5pp", jd["d"] < -0.5)):
    if m.sum():
        print(f"  动量 {lab:10s} n={m.sum():3d}: 未来 12 月衰退概率 {jd.loc[m, 'r'].mean():.0%}")
# 真前瞻：仅取当时不在衰退内的月（排除同步性虚高）
jn = pd.concat([qs, qs12, fut12, rec], axis=1, keys=["v", "d", "r", "now"]).dropna()
jn = jn[jn["now"] == 0]
print(f"  仅扩张月（n={len(jn)}）：基准未来 12 月入衰退概率 {jn['r'].mean():.0%}")
for lab, m in (("水平 >1.5pp", jn["v"] > 1.5), ("水平 1~1.5", (jn["v"] >= 1) & (jn["v"] <= 1.5)), ("水平 <0.75", jn["v"] < 0.75),
               ("12 月跳升 >+0.75pp", jn["d"] > 0.75), ("12 月收窄 <−0.25pp", jn["d"] < -0.25)):
    if m.sum():
        print(f"    {lab:14s} n={m.sum():3d}: 入衰退概率 {jn.loc[m, 'r'].mean():.0%}")

print()
print("=" * 72)
print("D. 大萧条应力测试：1929-1933 走查 + 1937-38 双底 + 1929 vs 2008")
print("=" * 72)
walk = ["1929-09-30", "1930-06-30", "1930-12-31", "1931-06-30", "1931-12-31", "1932-06-30", "1933-03-31", "1933-12-31"]
ip29 = ip.loc["1929-06-30"]
for d in walk:
    t = pd.Timestamp(d)
    print(f"  {d[:7]}: BAA {baa.asof(t):5.2f}% 利差 {qs.asof(t):4.2f}pp × 工业生产（vs 1929-06 峰）{(ip.asof(t) / ip29 - 1) * 100:+6.1f}%")
seg38 = qs["1937-01":"1938-12"]
print(f"  1937-38 双底：利差 {seg38.min():.2f}→{seg38.max():.2f}pp（峰 {seg38.idxmax().date()}）× 工业生产 1937 峰→1938 谷 {(ip['1938-01':'1938-12'].min() / ip['1937-01':'1937-12'].max() - 1) * 100:.1f}%")
for name, a, b in (("1929-32 大萧条", "1929-09-30", "1932-06-30"), ("2008-09 金融海啸", "2008-09-30", "2009-06-30")):
    t0, t1 = pd.Timestamp(a), pd.Timestamp(b)
    win = qs[(qs.index >= t0) & (qs.index <= t1)]
    print(f"  {name}：9 个月内 BAA {baa.asof(t0):.2f}→{baa.asof(t1):.2f}%（窗内利差峰 {win.max():.2f}pp）、"
          f"工业生产 {(ip.asof(t1) / ip.asof(t0) - 1) * 100:+.1f}%")

print()
print("=" * 72)
print("E. 大诚实否定：利差带 → 此后 12 月 PPI/CPI 与实际 GDP 4 季；水平 vs 利差信息量对撞")
print("=" * 72)
jp = pd.concat([qs, ppi12.shift(-12)], axis=1, keys=["v", "f"]).dropna()
jc2 = pd.concat([qs, cpi12.shift(-12)], axis=1, keys=["v", "f"]).dropna()
jg = pd.concat([qs.resample("QE").last(), gdpF4], axis=1, keys=["v", "f"]).dropna()
for lab, m in ((">2pp", jp["v"] > 2), ("1~2", (jp["v"] >= 1) & (jp["v"] <= 2)), ("<1pp 压缩", jp["v"] < 1)):
    if m.sum():
        print(f"  此后 12 月 PPI（{jp.index.min().date()}+）：{lab:7s} n={m.sum():3d}: {jp.loc[m, 'f'].median():+5.1f}% | "
              f"CPI：{jc2.loc[m, 'f'].median() if m.reindex(jc2.index, fill_value=False).sum() else float('nan'):+5.1f}%")
if len(jg):
    for lab, m in ((">2pp", jg["v"] > 2), ("1~2", (jg["v"] >= 1) & (jg["v"] <= 2)), ("<1pp 压缩", jg["v"] < 1)):
        if m.sum():
            print(f"  此后 4 季实际 GDP（{jg.index.min().date()}+）：{lab:7s} n={m.sum():3d}: {jg.loc[m, 'f'].median() * 100:+5.1f}%")
qv = pd.concat([baa.resample("QE").last(), emvF4], axis=1, keys=["v", "f"]).dropna()
for lab, m in (("BAA>8% 高水平", qv["v"] > 8), ("BAA 5~8%", (qv["v"] >= 5) & (qv["v"] <= 8)), ("BAA<5% 低水平", qv["v"] < 5)):
    if m.sum():
        print(f"  水平对撞（市值 4 季）：{lab:12s} n={m.sum():3d}: {qv.loc[m, 'f'].median():+6.1%}/{qv.loc[m, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("F. 当前画像")
print("=" * 72)
print(f"利差 {qs.iloc[-1]:.2f}pp（{qs.index[-1].date()}）× 滚动 20 年分位 {qsPct.iloc[-1]:.0f}% | "
      f"BAA {baa.iloc[-1]:.2f}% × AAA {aaa.iloc[-1]:.2f}% | 12 月利差 Δ {qs12.iloc[-1]:+.2f}pp")
print(f"历史压缩区对照：世纪史低 {qs.min():.2f}（{qs.idxmin().date()}）；危机峰 1932 {qs.loc['1932'].max():.2f} / 2008 {qs.loc['2008'].max():.2f} / 2020 {qs.loc['2020'].max():.2f} / 2022 {qs.loc['2022'].max():.2f}pp")
