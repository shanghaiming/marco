"""检验 64：消费族——社零零售，三驾马车中最被忽视的一驾（零新数据）。

社零同比（2008-01→2026-10，196 月）是唯一在库的消费月频序列。投资
（v29 杠杆）、出口（v28 诚实否定）都有了，消费从未立族。
A. 体制：四万亿消费潮 / 三公+电商降温 / L 型 / 疫情崩塌 / 消费降级。
B. 社零动量/水平 → 上证 12 月前瞻（消费带路还是股市带路？）。
C. 机制：社零 vs 房价（中国版财富效应 v27/v29）、vs M1（存款搬家 v58）、
   vs 上证同期（股市→消费的财富效应方向）、vs CPI（名义 vs 实际零售）。
D. 极端事件：消费崩塌段（2020-02、2022-04）/ 消费热段 episode 解剖。
E. 半样本 + 当前画像（消费降级时代的位置）。

运行：backend/.venv/bin/python3 research/batteries/validate64.py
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
    ts = pd.to_datetime(df["timestamp"], utc=True)
    if isinstance(ts, pd.Series):
        ts = pd.DatetimeIndex(ts)
    s = pd.Series(df["value"].astype(float).values, index=ts.tz_convert(None))
    return s[~s.index.duplicated(keep="last")]


ret = load("CN_RETAIL_YOY")
ret.index = ret.index.to_period("M").to_timestamp("M")
ret = ret[~ret.index.duplicated(keep="last")]
cpi = load("CN_CPI_YOY")
cpi.index = cpi.index.to_period("M").to_timestamp("M")
cpi = cpi[~cpi.index.duplicated(keep="last")]
m1 = load("CN_M1_YOY")
m1.index = m1.index.to_period("M").to_timestamp("M")
m1 = m1[~m1.index.duplicated(keep="last")]
hp = load("CN_HOUSE_PRICE_1C")
hp.index = hp.index.to_period("M").to_timestamp("M")
hp = hp[~hp.index.duplicated(keep="last")]
sh = load("CN_SHCOMP").resample("ME").last()
sh.index = sh.index.to_period("M").to_timestamp("M")
sh = sh[~sh.index.duplicated(keep="last")]

real = ret - cpi  # 实际零售增速（近似）
retD = ret.diff(12)  # 消费动能变化
shF = sh.shift(-12) / sh - 1

print()
print("=" * 72)
print("A. 消费体制（社零同比，%，月频 2008+）")
print("=" * 72)
print(f"样本 n={len(ret)} 月（{ret.index.min().date()}→{ret.index.max().date()}）")
print(f"中位 {ret.median():.1f}% | 极值 [{ret.min():.1f}（{ret.idxmin().date()}）, {ret.max():.1f}（{ret.idxmax().date()}）] | 当前 {ret.iloc[-1]:.1f}%")
print("年代均值:", " ".join(f"{y}:{g.mean():.1f}" for y, g in ret.groupby(ret.index.year) if len(g) >= 10))
for d0, d1, lab in (("2008-01-01", "2011-12-31", "四万亿消费潮 2008-11"),
                    ("2012-01-01", "2014-12-31", "三公+电商降温 2012-14"),
                    ("2015-01-01", "2019-12-31", "L 型 2015-19"),
                    ("2020-01-01", "2021-12-31", "疫情崩塌与修复 2020-21"),
                    ("2022-01-01", "2026-12-31", "消费降级 2022-26")):
    seg = ret[d0:d1]
    print(f"  {lab}: 均值 {seg.mean():.1f}% 区间 [{seg.min():.1f}, {seg.max():.1f}] n={len(seg)}")

print()
print("=" * 72)
print("B. 消费 → 上证 12 月前瞻（谁带路？）")
print("=" * 72)
bb = pd.concat([ret, shF], axis=1, keys=["r", "f"]).dropna()
print(f"可评 n={len(bb)}（{bb.index.min().date()}→{bb.index.max().date()}）")
for lab, m in (("深冷 <0%", bb["r"] < 0), ("弱 0~4%", (bb["r"] >= 0) & (bb["r"] < 4)),
               ("温 4~8%", (bb["r"] >= 4) & (bb["r"] < 8)), ("热 8~12%", (bb["r"] >= 8) & (bb["r"] < 12)),
               ("过热 >12%", bb["r"] >= 12)):
    if m.sum():
        print(f"  {lab:9s} n={m.sum():3d}: 上证 12 月 {bb.loc[m,'f'].median():+6.1%} | 正比例 {bb.loc[m,'f'].gt(0).mean():.0%}")
mid = bb.index[len(bb) // 2]
for lab, sub in (("前半", bb[bb.index < mid]), ("后半", bb[bb.index >= mid])):
    for name, m in (("<4%", sub["r"] < 4), ("4~8%", (sub["r"] >= 4) & (sub["r"] < 8)),
                    ("8~12%", (sub["r"] >= 8) & (sub["r"] < 12)), (">12%", sub["r"] >= 12)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 上证 {sub.loc[m,'f'].median():+6.1%} | 正比例 {sub.loc[m,'f'].gt(0).mean():.0%}")

# 深挖一：过热带的紧缩通道（消费过热 → CPI 跟涨 → 政策紧 → 股市跌？）
pol = load("CN_POLICY_RATE_1Y")
pol.index = pol.index.to_period("M").to_timestamp("M")
pol = pol[~pol.index.duplicated(keep="last")]
cpiF = cpi.shift(-12) - cpi
polF = pol.shift(-12) - pol
cc = pd.concat([ret, cpiF, polF], axis=1, keys=["r", "cpi", "pol"]).dropna()
hot = cc["r"] >= 12
print(f"\n过热通道（社零 >12%，n={hot.sum()}）：")
print(f"  后 12 月 CPI 变化 {cc.loc[hot,'cpi'].median():+.1f}pp vs 其他 {cc.loc[~hot,'cpi'].median():+.1f}pp")
print(f"  后 12 月政策利率变化 {cc.loc[hot,'pol'].median():+.2f}pp vs 其他 {cc.loc[~hot,'pol'].median():+.2f}pp")
cold = cc["r"] < 4
print(f"冰点通道（社零 <4%，n={cold.sum()}）：")
print(f"  后 12 月 CPI 变化 {cc.loc[cold,'cpi'].median():+.1f}pp vs 其他 {cc.loc[~cold,'cpi'].median():+.1f}pp")
print(f"  后 12 月政策利率变化 {cc.loc[cold,'pol'].median():+.2f}pp vs 其他 {cc.loc[~cold,'pol'].median():+.2f}pp")

# 深挖二：vs 工业增加值（内需 vs 生产）与服务业 PMI
ip = load("CN_IP_YOY")
ip.index = ip.index.to_period("M").to_timestamp("M")
ip = ip[~ip.index.duplicated(keep="last")]
pmn = load("CN_PMI_NON_MANUFACTURING")
pmn.index = pmn.index.to_period("M").to_timestamp("M")
pmn = pmn[~pmn.index.duplicated(keep="last")]
print(f"\n社零 vs 工业增加值 ρ={ret.corr(ip, method='spearman'):+.2f}（内需 vs 生产）")
print(f"社零 vs 非制造业 PMI ρ={ret.corr(pmn, method='spearman'):+.2f}（服务业）")

bm = pd.concat([retD, shF], axis=1, keys=["d", "f"]).dropna()
print(f"动能口径（12 月变化）n={len(bm)}：")
for lab, m in (("恶化 <-3pp", bm["d"] < -3), ("平稳 -3~+3pp", (bm["d"] >= -3) & (bm["d"] <= 3)), ("改善 >+3pp", bm["d"] > 3)):
    if m.sum():
        print(f"  {lab:11s} n={m.sum():3d}: 上证 12 月 {bm.loc[m,'f'].median():+6.1%} | 正比例 {bm.loc[m,'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("C. 机制：消费是谁的函数")
print("=" * 72)
print(f"社零 vs 房价一线同比 ρ={ret.corr(hp, method='spearman'):+.2f}（2011+ 交集 n={len(ret.index.intersection(hp.index))}，财富效应）")
print(f"社零 vs M1 同比 ρ={ret.corr(m1, method='spearman'):+.2f}（存款搬家 v58）")
print(f"社零 vs 上证同期 12 月 ρ={ret.corr(sh.pct_change(12), method='spearman'):+.2f}（股市→消费？）")
print(f"社零 vs CPI 同比 ρ={ret.corr(cpi, method='spearman'):+.2f}（名义里有多少是价）")
# 滞后方向：房价领先消费还是同步
hpL, retA = hp.align(ret, join="inner")
for lag in (0, -3, -6, -12):
    if lag == 0:
        c = hpL.corr(retA, method="spearman")
    else:
        c = hpL.shift(lag).corr(retA, method="spearman")
    print(f"  房价领先 {abs(lag)} 月 → 社零 ρ={c:+.2f}")

print()
print("=" * 72)
print("D. 极端事件")
print("=" * 72)
grp = (ret < 4).astype(int)
grp = ((grp != grp.shift())).cumsum()
print("消费冰点段（社零 <4%，连续 ≥4 月）：")
for g, seg in ret[ret < 4].groupby(grp[ret < 4]):
    if len(seg) >= 4:
        print(f"  {seg.index.min().date()}→{seg.index.max().date()} n={len(seg)}: 均值 {seg.mean():.1f}% | 段后 12 月上证 {shF.loc[seg.index[0]] if seg.index[0] in shF.index else float('nan'):+.1%}")
crash = ret["2020-01":"2022-12"]
print(f"疫情崩塌现场：{crash.idxmin().date()} 谷 {crash.min():.1f}% → 峰 {ret['2021':].max():.1f}（{ret['2021':].idxmax().date()}）")
print(f"2022-26 各年低点: " + " ".join(f"{y}:{ret[ret.index.year==y].min():.1f}" for y in range(2022, 2027) if len(ret[ret.index.year==y])))

print()
print("=" * 72)
print("E. 当前画像")
print("=" * 72)
print(f"最新（{ret.index[-1].date()}）：社零 {ret.iloc[-1]:.1f}%（实际 ≈{real.iloc[-1]:.1f}%）")
print(f"全史分位 {((ret < ret.iloc[-1]).mean()):.0%} | 2015-19 L 型区间 [{ret['2015':'2019'].min():.1f}, {ret['2015':'2019'].max():.1f}]")
print(f"动能 12 月变化 {retD.iloc[-1]:+.1f}pp | 2026 均值 {ret[ret.index.year==2026].mean():.1f}% vs 2024 {ret[ret.index.year==2024].mean():.1f}% vs 2019 {ret[ret.index.year==2019].mean():.1f}%")
