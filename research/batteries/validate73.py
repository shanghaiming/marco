"""检验 73：进口同比——内需的真温度计（零新数据）。

CN_IMPORTS_YOY_USD（进口同比美元计价，月频 1996+ 369 行）在库
未做主族。v28 验过出口（前瞻中性确认器）；进口是它的镜像腿：
进口 = 内需中「外购」的部分（大宗原料 + 资本品 + 高端消费品），
理论上比社零更真（不含价格补贴扭曲）、比 GDP 更高频。
A. 体制：年代中枢、极值、当前。
B. 进口水平带 → 上证 12 月前瞻（深负=内需冰点是买点还是危险）。
C. 进口−出口剪刀差（内外需求差）→ 上证前瞻；v28 出口中性复认。
D. 进口 vs 价格/实体：PPI/CPI/工业 的同期与前瞻结构（进口领价
   还是价领进口）。
E. 机制：vs 能源指数（v45 轴）、vs 人民币动量（v39 轴）。
F. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate73.py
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


imp = load("CN_IMPORTS_YOY_USD", how="ME").dropna()
exp = load("CN_EXPORTS_YOY_USD", how="ME").dropna()
sh = load("CN_SHCOMP", how="last")
ppi = load("CN_PPI_YOY", how="ME").dropna()
cpi = load("CN_CPI_YOY", how="ME").dropna()
ip = load("CN_IP_YOY", how="ME").dropna()
energy = load("CN_ENERGY_INDEX", how="last")
usdcny = load("USDCNY", how="last")

shF12 = sh.shift(-12) / sh - 1
scissors = (imp - exp).dropna()  # 进口−出口：内需相对外需的差

print()
print("=" * 72)
print("A. 体制与分位（1996+）")
print("=" * 72)
print(f"进口同比 n={len(imp)} 月（{imp.index.min().date()}→{imp.index.max().date()}）")
print(f"极值 [{imp.min():.1f}%（{imp.idxmin().date()}）, {imp.max():.1f}%（{imp.idxmax().date()}）]")
print("年代均值:", " ".join(f"{y}s:{imp[(imp.index.year >= y) & (imp.index.year < y + 10)].mean():.1f}%" for y in range(1996, 2027, 10)))
expPct = imp.expanding(min_periods=60).apply(lambda x: (x <= x.iloc[-1]).mean(), raw=False)
print(f"当前 {imp.iloc[-1]:+.1f}%（{imp.index[-1].date()}，expanding {expPct.iloc[-1]:.0%} 分位）")
print("深负段（<-10% 连续 ≥3 月）:", end=" ")
neg = (imp < -10).astype(int)
ng = (neg != neg.shift()).cumsum()
segs = [g for _, g in imp[neg == 1].groupby(ng[neg == 1]) if len(g) >= 3]
print("; ".join(f"{g.index.min().date()}→{g.index.max().date()} 谷 {g.min():.1f}%" for g in segs) if segs else "无")

print()
print("=" * 72)
print("B. 进口水平带 → 上证 12 月前瞻")
print("=" * 72)
bb = pd.concat([imp, shF12], axis=1, keys=["v", "f"]).dropna()
print(f"可评 n={len(bb)}（{bb.index.min().date()}→{bb.index.max().date()}）")
for lab, m in (("深负 <-10%", bb["v"] < -10), ("负带 -10~0", (bb["v"] >= -10) & (bb["v"] < 0)),
               ("低正 0~10", (bb["v"] >= 0) & (bb["v"] < 10)), ("高正 ≥10%", bb["v"] >= 10)):
    if m.sum():
        print(f"  {lab:9s} n={m.sum():3d}: 上证 12 月 {bb.loc[m,'f'].median():+6.1%} | 正比例 {bb.loc[m,'f'].gt(0).mean():.0%}")
mid = bb.index[len(bb) // 2]
for lab, sub in (("前半", bb[bb.index < mid]), ("后半", bb[bb.index >= mid])):
    for name, m in (("深负", sub["v"] < -10), ("高正", sub["v"] >= 10)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 上证 {sub.loc[m,'f'].median():+6.1%}/{sub.loc[m,'f'].gt(0).mean():.0%}")
# expanding 无前视版
cc = pd.concat([expPct, shF12], axis=1, keys=["p", "f"]).dropna()
for lab, m in (("极低 <20%", cc["p"] <= 0.2), ("极低中 20-40%", (cc["p"] > 0.2) & (cc["p"] <= 0.4)),
               ("偏高 60-80%", (cc["p"] > 0.6) & (cc["p"] <= 0.8)), ("极高 >80%", cc["p"] > 0.8)):
    if m.sum():
        print(f"  无前视 {lab:9s} n={m.sum():3d}: 上证 {cc.loc[m,'f'].median():+6.1%}/{cc.loc[m,'f'].gt(0).mean():.0%}")
midc = cc.index[len(cc) // 2]
for lab, sub in (("前半", cc[cc.index < midc]), ("后半", cc[cc.index >= midc])):
    m = sub["p"] <= 0.2
    if m.sum():
        print(f"  无前视 {lab} 极低: n={m.sum():3d}: 上证 {sub.loc[m,'f'].median():+6.1%}/{sub.loc[m,'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("C. 进口−出口剪刀差（内外需求差）→ 上证前瞻")
print("=" * 72)
sd = pd.concat([scissors, shF12], axis=1, keys=["s", "f"]).dropna()
print(f"可评 n={len(sd)}；剪刀差极值 [{scissors.min():.1f}（{scissors.idxmin().date()}）, {scissors.max():.1f}（{scissors.idxmax().date()}）]，当前 {scissors.iloc[-1]:+.1f}pp")
for lab, m in (("内需深弱 <-15pp", sd["s"] < -15), ("内需偏弱 -15~-5", (sd["s"] >= -15) & (sd["s"] < -5)),
               ("均衡 ±5pp", (sd["s"] >= -5) & (sd["s"] <= 5)), ("内需偏强 >5pp", sd["s"] > 5)):
    if m.sum():
        print(f"  {lab:12s} n={m.sum():3d}: 上证 12 月 {sd.loc[m,'f'].median():+6.1%} | 正比例 {sd.loc[m,'f'].gt(0).mean():.0%}")
mids = sd.index[len(sd) // 2]
for lab, sub in (("前半", sd[sd.index < mids]), ("后半", sd[sd.index >= mids])):
    for name, m in (("内需深弱", sub["s"] < -15), ("内需偏强", sub["s"] > 5)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 上证 {sub.loc[m,'f'].median():+6.1%}/{sub.loc[m,'f'].gt(0).mean():.0%}")
jj = pd.concat([exp, shF12], axis=1, keys=["e", "f"]).dropna()
print(f"v28 复认：出口带内中位前瞻 深负 {jj.loc[jj['e'] < -10, 'f'].median():+.1%} vs 高正 {jj.loc[jj['e'] >= 10, 'f'].median():+.1%}")

print()
print("=" * 72)
print("D. 进口 vs 价格/实体的领先结构")
print("=" * 72)
for name, ser in (("PPI", ppi), ("CPI", cpi), ("工业", ip)):
    j0 = pd.concat([imp, ser], axis=1).dropna()
    base = j0.iloc[:, 0].corr(j0.iloc[:, 1], method="spearman")
    leads = []
    for lag in (3, 6, 12):
        k = pd.concat([imp, ser.shift(-lag)], axis=1).dropna()
        leads.append(k.iloc[:, 0].corr(k.iloc[:, 1], method="spearman"))
    print(f"  进口 vs {name}: 同期 {base:+.2f} | 领先3/6/12 月 {leads[0]:+.2f}/{leads[1]:+.2f}/{leads[2]:+.2f}")

print()
print("=" * 72)
print("E. 机制：能源与汇率")
print("=" * 72)
je = pd.concat([imp, energy.pct_change(12)], axis=1).dropna()
print(f"  进口 vs 能源指数 12 月动量 ρ={je.iloc[:, 0].corr(je.iloc[:, 1], method='spearman'):+.2f}（v45 轴）")
jf = pd.concat([imp, usdcny.pct_change(6)], axis=1).dropna()
print(f"  进口 vs 人民币 6 月动量 ρ={jf.iloc[:, 0].corr(jf.iloc[:, 1], method='spearman'):+.2f}（v39 轴；正=贬值伴随进口弱）")

print()
print("=" * 72)
print("F. 当前画像")
print("=" * 72)
print(f"进口 {imp.iloc[-1]:+.1f}%（{imp.index[-1].date()}，expanding {expPct.iloc[-1]:.0%} 分位）；出口 {exp.iloc[-1]:+.1f}%；剪刀差 {scissors.iloc[-1]:+.1f}pp")
print("进口近 18 月: " + " ".join(f"{d.date()}:{v:+.1f}" for d, v in imp.tail(18).items() if d.month in (1, 4, 7, 10)))
print(f"对照：PPI {ppi.iloc[-1]:+.1f}%、工业 {ip.iloc[-1]:+.1f}%、上证 12 月 {(sh.iloc[-1] / sh.iloc[-13] - 1):+.1%}")
