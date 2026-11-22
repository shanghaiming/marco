"""检验 99：家庭部门族——储蓄率 68 年×消费信贷 84 年×GDP 70%（零新数据）。

PSAVERT（1959-01+ 68 年个人储蓄率）、REAL_DISP_INCOME（1959+ 68 年实际
可支配收入）、REAL_PCE（2007+ 现代消费腿）、CONSUMER_CREDIT（1943-01+
84 年消费信贷存量，$M）、GDP（1947+ $B 季）、USREC、CORP_EQUITY_MV。
理论位：家庭部门占 GDP 70% 从未整族直检（v64/v81 消费只做水平与信心，
v88 信贷只做非金融总部门）——储蓄率是「跨期选择计」（低储蓄=透支未来
还是理性乐观），消费信贷是家庭加杠杆周期。
A. 体制：储蓄率年代线（11~12% → 4~6%）+ 信贷增长年代减速线 +
   信贷/GDP 比率世纪（单位 $M→$B 对齐）。
B. 主检：储蓄率水平带 → 此后 12 月实际收入增长 + 股权市值 4 季前瞻
   （1959+/1945+ 窗）+ 半样本。
C. 信贷腿：信贷 12 月增长带 → 市值 4 季 + 入衰退概率（仅扩张月条件化）+
   信贷/GDP 比率带。
D. 实验场：2005-07 储蓄荒 → 2008；2020 储蓄率 31.8% → 2021 消费 V 型；
   超额储蓄烧尽 2024-26。
E. 大诚实否定：储蓄率 → 此后 CPI（需求拉动?）；信贷 vs 收入同期 ρ；
   收入动量自相关。
F. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate99.py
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


ps = load("PSAVERT")                       # 个人储蓄率 %
rd = load("REAL_DISP_INCOME")               # 实际可支配收入（2017 链美元）
rp = load("REAL_PCE")                       # 实际消费 2007+
cc = load("CONSUMER_CREDIT")                # 消费信贷存量 $M
gdp = load("GDP", how="QE")                 # $B 季
cpi = load("CPIAUCSL")
rec = load("USREC")
emv = load("CORP_EQUITY_MV", how="QE")
spx = load("US_SPX")
rdy = (rd / rd.shift(12) - 1) * 100         # 实际收入 12 月
rpy = (rp / rp.shift(12) - 1) * 100         # 实际消费 12 月（2008+ 可评）
ccy = (cc / cc.shift(12) - 1) * 100         # 信贷 12 月增长
ccg = (cc.resample("QE").last() / 1000 / gdp * 100).dropna()   # 信贷/GDP %
cpi12 = (cpi / cpi.shift(12) - 1) * 100
emvF4 = emv.shift(-4) / emv - 1
spxF12 = spx.shift(-12) / spx - 1
fut12 = rec[::-1].rolling(12, min_periods=1).max()[::-1].shift(-1)

print()
print("=" * 72)
print("A. 体制：储蓄率年代线 + 信贷增长年代减速线 + 信贷/GDP 比率世纪")
print("=" * 72)
print(f"储蓄率 n={len(ps)}（{ps.index.min().date()}→{ps.index.max().date()}）；当前 {ps.iloc[-1]:.1f}% | "
      f"极值 [{ps.min():.1f}（{ps.idxmin().date()}）, {ps.max():.1f}（{ps.idxmax().date()}）]")
print("储蓄率年代中枢(%):", " ".join(
    f"{y}s:{ps[(ps.index.year >= y) & (ps.index.year < y + 10)].median():.1f}"
    for y in range(1960, 2030, 10) if len(ps[(ps.index.year >= y) & (ps.index.year < y + 10)]) > 24))
print("信贷 12 月增长年代中枢(%):", " ".join(
    f"{y}s:{ccy[(ccy.index.year >= y) & (ccy.index.year < y + 10)].median():+.1f}"
    for y in range(1950, 2030, 10) if len(ccy[(ccy.index.year >= y) & (ccy.index.year < y + 10)]) > 24))
print(f"信贷/GDP：当前 {ccg.iloc[-1]:.1f}% | 峰 {ccg.max():.1f}%（{ccg.idxmax().date()}）| "
      f"1947 起点 {ccg.iloc[0]:.1f}% | 2008 峰 {ccg.loc['2008'].max():.1f}%")

print()
print("=" * 72)
print("B. 主检：储蓄率水平带 → 此后 12 月实际收入 + 市值 4 季前瞻 + 半样本")
print("=" * 72)
jr = pd.concat([ps, rdy.shift(-12)], axis=1, keys=["v", "f"]).dropna()
print(f"收入腿可评 n={len(jr)}（{jr.index.min().date()}→{jr.index.max().date()}）")
for lab, m in (("<3% 极低", jr["v"] < 3), ("3~6 低储蓄", (jr["v"] >= 3) & (jr["v"] < 6)),
               ("6~10 正常", (jr["v"] >= 6) & (jr["v"] < 10)), (">10% 高储蓄", jr["v"] >= 10)):
    if m.sum():
        print(f"  {lab:8s} n={m.sum():3d}: 此后 12 月实际收入 {jr.loc[m, 'f'].median():+5.1f}%")
qb = pd.concat([ps.resample("QE").last(), emvF4], axis=1, keys=["v", "f"]).dropna()
print(f"股权腿可评 n={len(qb)}（{qb.index.min().date()}→{qb.index.max().date()}）")
for lab, m in (("<3%", qb["v"] < 3), ("3~6%", (qb["v"] >= 3) & (qb["v"] < 6)), ("6~10%", (qb["v"] >= 6) & (qb["v"] < 10)), (">10%", qb["v"] >= 10)):
    if m.sum():
        print(f"  {lab:6s} n={m.sum():3d}: 市值 4 季 {qb.loc[m, 'f'].median():+6.1%} | 正比例 {qb.loc[m, 'f'].gt(0).mean():.0%}")
mid = qb.index[len(qb) // 2]
for lab, sub in (("前半", qb[qb.index < mid]), ("后半", qb[qb.index >= mid])):
    for name, m in (("极低", sub["v"] < 3), ("高储蓄", sub["v"] >= 10)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 市值 {sub.loc[m, 'f'].median():+6.1%}/{sub.loc[m, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("C. 信贷腿：信贷 12 月增长带 → 市值 4 季 + 入衰退概率（仅扩张月）+ 比率带")
print("=" * 72)
qc = pd.concat([ccy.resample("QE").last(), emvF4], axis=1, keys=["v", "f"]).dropna()
for lab, m in (("<0 去杠杆", qc["v"] < 0), ("0~4 冷信贷", (qc["v"] >= 0) & (qc["v"] < 4)),
               ("4~8 正常", (qc["v"] >= 4) & (qc["v"] < 8)), (">8% 信贷热", qc["v"] >= 8)):
    if m.sum():
        print(f"  {lab:9s} n={m.sum():3d}: 市值 4 季 {qc.loc[m, 'f'].median():+6.1%} | 正比例 {qc.loc[m, 'f'].gt(0).mean():.0%}")
jn = pd.concat([ccy, fut12, rec], axis=1, keys=["v", "r", "now"]).dropna()
jn = jn[jn["now"] == 0]
print(f"  仅扩张月 n={len(jn)}（{jn.index.min().date()}+）：基准入衰退概率 {jn['r'].mean():.0%}")
for lab, m in (("<0 去杠杆", jn["v"] < 0), ("0~4", (jn["v"] >= 0) & (jn["v"] < 4)), ("4~8", (jn["v"] >= 4) & (jn["v"] < 8)), (">8% 信贷热", jn["v"] >= 8)):
    if m.sum():
        print(f"    {lab:9s} n={m.sum():3d}: 入衰退概率 {jn.loc[m, 'r'].mean():.0%}")
qg = pd.concat([ccg, emvF4], axis=1, keys=["v", "f"]).dropna()
gp = qg["v"].quantile(0.8)
print(f"  比率带（信贷/GDP 80 分位线 {gp:.1f}%）：")
for lab, m in ((f">{gp:.0f}% 高杠杆", qg["v"] > gp), (f"<{gp:.0f}% 正常", qg["v"] <= gp)):
    if m.sum():
        print(f"    {lab:12s} n={m.sum():3d}: 市值 4 季 {qg.loc[m, 'f'].median():+6.1%}/{qg.loc[m, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("D. 实验场：2005-07 储蓄荒 → 2008；2020 超储 → 2021 消费 V 型；2024-26 烧尽")
print("=" * 72)
t05, t07 = pd.Timestamp("2005-07-31"), pd.Timestamp("2007-12-31")
k = emv.index.get_indexer([pd.Timestamp("2007-12-31")], method="ffill")[0]
print(f"  2005-07 储蓄荒谷 {ps.loc[t05]:.1f}% → 此后 6 季市值 {emv.iloc[k + 6] / emv.iloc[k] - 1:+.1%}（GFC）")
print(f"  2020-04 储蓄率峰 {ps.max():.1f}% → 2021 实际消费 12 月峰 +{rpy['2021'].max():.1f}% → 2022-04 回落至 {rpy.loc['2022-04-30']:+.1f}%")
n0 = ps["2015-01":"2019-12"].median()
print(f"  超储烧尽：疫情前储蓄率中枢 {n0:.1f}%（2015-19）→ 当前 {ps.iloc[-1]:.1f}%（缺口 {ps.iloc[-1] - n0:+.1f}pp）")

print()
print("=" * 72)
print("E. 大诚实否定：储蓄率 → 此后 CPI；信贷 vs 收入同期；收入动量自相关")
print("=" * 72)
jp = pd.concat([ps, cpi12.shift(-12)], axis=1, keys=["v", "f"]).dropna()
for lab, m in (("<3%", jp["v"] < 3), ("3~6%", (jp["v"] >= 3) & (jp["v"] < 6)), ("6~10%", (jp["v"] >= 6) & (jp["v"] < 10)), (">10%", jp["v"] >= 10)):
    if m.sum():
        print(f"  此后 12 月 CPI：{lab:5s} n={m.sum():3d}: {jp.loc[m, 'f'].median():+5.1f}%")
jc = pd.concat([ccy, rdy], axis=1, keys=["c", "i"]).dropna()
print(f"  信贷 vs 实际收入同期 ρ={jc['c'].corr(jc['i']):+.2f}（n={len(jc)}）")
print(f"  收入动量自相关 ρ={rdy.autocorr(12):+.2f} | 储蓄率动量自相关 ρ={ps.autocorr(12):+.2f}")

print()
print("=" * 72)
print("F. 当前画像")
print("=" * 72)
print(f"储蓄率 {ps.iloc[-1]:.1f}%（{ps.index[-1].date()}，全史分位 {(ps.dropna() < ps.iloc[-1]).mean() * 100:.0f}%）× "
      f"实际收入 12 月 {rdy.iloc[-1]:+.1f}% × 实际消费 12 月 {rpy.iloc[-1]:+.1f}%（2007+ 腿）")
print(f"消费信贷 12 月 {ccy.iloc[-1]:+.1f}%（年代线 1950s +10.7 → 2020s +2.7 减速延续）× 信贷/GDP {ccg.iloc[-1]:.1f}%（vs 峰 {ccg.max():.1f}%）")
