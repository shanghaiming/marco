"""检验 98：工业百年族——INDPRO 107 年×周工时领先计×非农 87 年×PPI 113 年（零新数据）。

INDPRO（1919-01+ 107 年工业生产）、MFG_WEEKLY_HOURS（1939-01+ 87 年制造业
周工时，NBER 领先指标鼻祖——裁工时先于裁员）、PAYEMS（1939-01+ 87 年非农
就业水平）、PPI（1913-01+ 113 年，全库最长序列，美侧本体首检——v45/v54
只做中国侧）、USREC、CORP_EQUITY_MV（1945+ 股权代理）。
理论位：实体活动 v87 只做 CFNAI（1961+），本族把实体腿拉满一个世纪——
工业减速世纪线、周工时领先性诚实检验（对照 v97 同步计死亡）、
大萧条×二战×COVID 三重应力。
A. 体制：IP/非农/工时年代中枢——百年工业减速线。
B. 主检：IP YoY 带 → 股权市值 4 季前瞻（1945+）+ 标普 12 月（2004+）+
   半样本。
C. 周工时领先腿：工时 12 月变化 → 入衰退概率（仅扩张月条件化，对照 v97）。
D. 应力测试：大萧条 vs 二战动员 vs 1946 复员 vs COVID vs 2008 的 IP/非农路径。
E. 大诚实否定：IP YoY → 此后 12 月 PPI/CPI（产能→通胀?）+ 就业 YoY vs CPI
   （菲利普斯旁证，对照 v89）+ 动量自相关。
F. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate98.py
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


ip = load("INDPRO")
wh = load("MFG_WEEKLY_HOURS")
pe = load("PAYEMS")
ppi = load("PPI")
cpi = load("CPIAUCSL")
rec = load("USREC")
emv = load("CORP_EQUITY_MV", how="QE")
spx = load("US_SPX")
ipy = (ip / ip.shift(12) - 1) * 100
why = wh - wh.shift(12)                    # 工时 12 月变化（小时数）
pey = (pe / pe.shift(12) - 1) * 100
ppi12 = (ppi / ppi.shift(12) - 1) * 100
cpi12 = (cpi / cpi.shift(12) - 1) * 100
emvF4 = emv.shift(-4) / emv - 1
spxF12 = spx.shift(-12) / spx - 1
fut12 = rec[::-1].rolling(12, min_periods=1).max()[::-1].shift(-1)  # t+1..t+12 内衰退月

print()
print("=" * 72)
print("A. 体制：百年工业减速线（107 年）")
print("=" * 72)
print(f"IP n={len(ip)}（{ip.index.min().date()}→{ip.index.max().date()}）YoY 当前 {ipy.iloc[-1]:+.1f}% | "
      f"极值 [{ipy.min():+.1f}（{ipy.idxmin().date()}）, {ipy.max():+.1f}（{ipy.idxmax().date()}）]")
print("IP YoY 年代中枢:", " ".join(
    f"{y}s:{ipy[(ipy.index.year >= y) & (ipy.index.year < y + 10)].median():+4.1f}"
    for y in range(1920, 2030, 10) if len(ipy[(ipy.index.year >= y) & (ipy.index.year < y + 10)]) > 24))
print("非农 YoY 年代中枢:", " ".join(
    f"{y}s:{pey[(pey.index.year >= y) & (pey.index.year < y + 10)].median():+4.1f}"
    for y in range(1940, 2030, 10) if len(pey[(pey.index.year >= y) & (pey.index.year < y + 10)]) > 24))
print(f"周工时 当前 {wh.iloc[-1]:.1f}h | 年代中枢:", " ".join(
    f"{y}s:{wh[(wh.index.year >= y) & (wh.index.year < y + 10)].median():.1f}"
    for y in range(1940, 2030, 10) if len(wh[(wh.index.year >= y) & (wh.index.year < y + 10)]) > 24))
print(f"PPI n={len(ppi)}（{ppi.index.min().date()}+ 113 年）YoY 当前 {ppi12.iloc[-1]:+.1f}%")

print()
print("=" * 72)
print("B. 主检：IP YoY 带 → 股权市值 4 季前瞻（1945+）+ 标普 12 月（2004+）+ 半样本")
print("=" * 72)
qb = pd.concat([ipy.resample("QE").last(), emvF4], axis=1, keys=["v", "f"]).dropna()
print(f"股权腿可评 n={len(qb)}（{qb.index.min().date()}→{qb.index.max().date()}）")
for lab, m in (("<−5% 深收缩", qb["v"] < -5), ("−5~0 温和缩", (qb["v"] >= -5) & (qb["v"] < 0)),
               ("0~5 扩张", (qb["v"] >= 0) & (qb["v"] < 5)), (">5% 过热", qb["v"] >= 5)):
    if m.sum():
        print(f"  {lab:9s} n={m.sum():3d}: 市值 4 季 {qb.loc[m, 'f'].median():+6.1%} | 正比例 {qb.loc[m, 'f'].gt(0).mean():.0%}")
mid = qb.index[len(qb) // 2]
for lab, sub in (("前半", qb[qb.index < mid]), ("后半", qb[qb.index >= mid])):
    for name, m in (("深收缩", sub["v"] < -5), ("过热", sub["v"] >= 5)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 市值 {sub.loc[m, 'f'].median():+6.1%}/{sub.loc[m, 'f'].gt(0).mean():.0%}")
jb = pd.concat([ipy.reindex(spx.index, method="ffill"), spxF12], axis=1, keys=["v", "f"]).dropna()
for lab, m in (("<0 收缩", jb["v"] < 0), ("0~5", (jb["v"] >= 0) & (jb["v"] < 5)), (">5% 过热", jb["v"] >= 5)):
    if m.sum():
        print(f"  标普腿 {lab:7s} n={m.sum():3d}: 12 月 {jb.loc[m, 'f'].median():+6.1%}/{jb.loc[m, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("C. 周工时领先腿：工时 12 月变化 → 入衰退概率（仅扩张月条件化，87 年）")
print("=" * 72)
jn = pd.concat([why, fut12, rec], axis=1, keys=["h", "r", "now"]).dropna()
jn = jn[jn["now"] == 0]
print(f"仅扩张月 n={len(jn)}（{jn.index.min().date()}+）：基准入衰退概率 {jn['r'].mean():.0%}")
for lab, m in (("工时降 >−0.5h", jn["h"] < -0.5), ("−0.5~0 缓降", (jn["h"] >= -0.5) & (jn["h"] < 0)),
               ("0~+0.5 缓升", (jn["h"] >= 0) & (jn["h"] < 0.5)), (">+0.5h 加班热", jn["h"] >= 0.5)):
    if m.sum():
        print(f"  {lab:10s} n={m.sum():3d}: 入衰退概率 {jn.loc[m, 'r'].mean():.0%}")
jn2 = pd.concat([pey, fut12, rec], axis=1, keys=["v", "r", "now"]).dropna()
jn2 = jn2[jn2["now"] == 0]
for lab, m in (("非农 <0 裁员", jn2["v"] < 0), ("0~2 正常", (jn2["v"] >= 0) & (jn2["v"] < 2)), (">2% 过热", jn2["v"] >= 2)):
    if m.sum():
        print(f"  非农腿 {lab:9s} n={m.sum():3d}: 入衰退概率 {jn2.loc[m, 'r'].mean():.0%}")

print()
print("=" * 72)
print("D. 应力测试：大萧条 × 二战动员 × 1946 复员 × 2008 × COVID")
print("=" * 72)
for name, a, b in (("1929-32 大萧条", "1929-09-30", "1932-06-30"), ("1939-44 二战动员", "1939-09-30", "1944-12-31"),
                   ("1945-46 复员", "1945-01-31", "1946-02-28"), ("2008-09 金融海啸", "2008-09-30", "2009-06-30"),
                   ("2020-02 COVID", "2020-02-29", "2020-04-30")):
    t0, t1 = pd.Timestamp(a), pd.Timestamp(b)
    m = (ipy.index >= t0) & (ipy.index <= t1)
    pk = (pe.index >= t0) & (pe.index <= t1)
    lv = (ip.asof(t1) / ip.asof(t0) - 1) * 100
    line = f"  {name:14s}：IP 水平 {lv:+6.1f}%（窗内最深 YoY {ipy[m].min():+6.1f}%）"
    if pk.sum() > 12:
        line += f"、非农 {pe[pk].iloc[-1] / pe[pk].iloc[0] - 1:+6.1%}"
    print(line)
print(f"  复苏形态对照：1933-07 谷后 5 年 IP 仅 {((ip.loc['1938-07-31'] / ip.loc['1933-07-31'] - 1) * 100):+.0f}%"
      f"（1937-38 双底回吐）vs 2020-04 谷后 2 年 {((ip.loc['2022-04-30'] / ip.loc['2020-04-30'] - 1) * 100):+.0f}%（V 型）")

print()
print("=" * 72)
print("E. 大诚实否定：IP YoY → 此后 12 月 PPI/CPI + 就业 vs CPI + 动量自相关")
print("=" * 72)
jpp = pd.concat([ipy, ppi12.shift(-12)], axis=1, keys=["v", "f"]).dropna()
jcc = pd.concat([ipy, cpi12.shift(-12)], axis=1, keys=["v", "f"]).dropna()
for lab, m in (("<−5%", jpp["v"] < -5), ("−5~0", (jpp["v"] >= -5) & (jpp["v"] < 0)), ("0~5", (jpp["v"] >= 0) & (jpp["v"] < 5)), (">5%", jpp["v"] >= 5)):
    if m.sum():
        mm = m.reindex(jcc.index, fill_value=False)
        print(f"  IP {lab:5s} n={m.sum():3d}: 此后 12 月 PPI {jpp.loc[m, 'f'].median():+5.1f}%"
              + (f" | CPI {jcc.loc[mm, 'f'].median():+5.1f}%" if mm.sum() else ""))
print(f"  同期：IP YoY vs PPI YoY ρ={ipy.corr(ppi12):+.2f} | vs CPI YoY ρ={ipy.corr(cpi12):+.2f}")
jw = pd.concat([pey, cpi12], axis=1, keys=["v", "c"]).dropna()
print(f"  菲利普斯旁证：非农 YoY vs CPI 同期 ρ={jw['v'].corr(jw['c']):+.2f}（n={len(jw)}，对照 v89 失业版死亡）")
print(f"  动量自相关：IP YoY 一阶 ρ={ipy.autocorr(12):+.2f}（周期惯性）| 非农 YoY ρ={pey.autocorr(12):+.2f}")

print()
print("=" * 72)
print("F. 当前画像")
print("=" * 72)
print(f"IP YoY {ipy.iloc[-1]:+.1f}%（{ipy.index[-1].date()}）× 周工时 {wh.iloc[-1]:.1f}h（12 月 {why.iloc[-1]:+.1f}h）"
      f" × 非农 {pe.iloc[-1] / 100000:.2f} 亿人（YoY {pey.iloc[-1]:+.1f}%）× PPI YoY {ppi12.iloc[-1]:+.1f}%")
whPct = (wh < wh.iloc[-1]).mean() * 100
print(f"工时全史分位 {whPct:.0f}% | IP YoY 全史分位 {(ipy.dropna() < ipy.iloc[-1]).mean() * 100:.0f}% | "
      f"PPI YoY 全史分位 {(ppi12.dropna() < ppi12.iloc[-1]).mean() * 100:.0f}%")
