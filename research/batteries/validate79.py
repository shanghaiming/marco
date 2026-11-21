"""检验 79：日元——套息交易与避险货币（零新数据）。

DEXJPUS（日元/美元，日频 1971-01+ 14575 行，572 nulls 假日洞，
月末 last 聚合）+ JP_10Y（1989-01+ 454 行）组美日 10Y 利差
（GS10 − JP_10Y）= carry 核；VIX/gold/标普 = 避险核。v39 做了
美元指数（本币定价轴），本族做单币深检：日元是全球最大套息
货币（借低息日元买高息资产）+ 传统避险货币，2024-08-05 日元
套息大平仓带崩全球股市是最近实例。
A. 体制：日元 55 年年代中枢、极值、三轮大周期（广场协议强
   日元 1985–95 / 量化宽松弱日元 2013+ / 中间漂移期）。
B. 套息核：美日 10Y 利差 → 日元 12 月前瞻（UIP 无抛补利率
   平价检验：利差宽 → 远期日元应贬？carry 实得 = 利差 − 汇
   率亏损）。
C. 避险核：日元 3 月急升（套息平仓）→ 标普 12 月前瞻 + 半样
   本（v39 美元轴的镜像：弱美元 = 风险偏好，急升日元 = 平仓）。
D. 水平分位（expanding 无前视）→ 前瞻；era 断点（2013 安倍
   经济学 = 弱日元体制锁定）。
E. 机制：日元动量 vs VIX（同期/领先——日元是恐慌计吗）；
   vs 金价；利差 vs FEDFUNDS；急升 episode 解剖（1997-98
   LTCM、2008、2024-08）。
F. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate79.py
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
    s = s.dropna()
    if how == "ME":
        s = s.resample("ME").mean()
    else:
        s = s.resample("ME").last()
    s.index = s.index.to_period("M").to_timestamp("M")
    return s[~s.index.duplicated(keep="last")]


jpy = load("DEXJPUS", how="last").dropna()      # 日元/美元：升=日元贬
jp10 = load("JP_10Y", how="last").dropna()
gs10 = load("GS10", how="last").dropna()
vix = load("VIX")
spx = load("US_SPX", how="last")
gold = load("IMF_GOLD", how="last")
ff = load("FEDFUNDS", how="last").dropna()

spread = (gs10 - jp10).dropna()                  # 美日 10Y 利差（carry 核）
jpy3 = jpy.pct_change(3) * 100                   # 3 月动量（负=急升日元）
jpy12 = jpy.pct_change(12) * 100
jpyF12 = jpy.shift(-12) / jpy - 1                # 日元 12 月前瞻（正=贬）
spxF12 = spx.shift(-12) / spx - 1

print()
print("=" * 72)
print("A. 体制：55 年日元（DEXJPUS 月末，升=日元贬值）")
print("=" * 72)
print(f"n={len(jpy)} 月（{jpy.index.min().date()}→{jpy.index.max().date()}）")
print(f"极值：强日元 {jpy.min():.1f}（{jpy.idxmin().date()}）/ 弱日元 {jpy.max():.1f}（{jpy.idxmax().date()}）")
print("年代均值:", " ".join(f"{y}s:{jpy[(jpy.index.year >= y) & (jpy.index.year < y + 10)].mean():.0f}"
                            for y in range(1971, 2026, 10)))
expPct = jpy.expanding(min_periods=60).apply(lambda x: (x <= x.iloc[-1]).mean(), raw=False)
print(f"当前 {jpy.iloc[-1]:.1f}（expanding {expPct.iloc[-1]:.0%} 分位，{jpy.index[-1].date()}）")
print("三轮体制：广场协议强日元 1985–95（均值 "
      f"{jpy[(jpy.index > '1985-01') & (jpy.index <= '1995-12')].mean():.0f}）、"
      f"漂移期 1996–2012（{jpy[(jpy.index > '1995-12') & (jpy.index <= '2012-12')].mean():.0f}）、"
      f"安倍弱日元 2013+（{jpy[jpy.index > '2012-12'].mean():.0f}）")

print()
print("=" * 72)
print("B. 套息核：美日 10Y 利差 → 日元 12 月前瞻（UIP 检验，1989+）")
print("=" * 72)
jb = pd.concat([spread, jpyF12], axis=1, keys=["s", "f"]).dropna()
print(f"可评 n={len(jb)}（{jb.index.min().date()}→{jb.index.max().date()}）；"
      f"利差当前 {spread.iloc[-1]:+.2f}pp（极值 [{spread.min():+.2f}, {spread.max():+.2f}]）")
for lab, m in (("利差 >3pp 宽", jb["s"] > 3), ("1.5–3pp", (jb["s"] > 1.5) & (jb["s"] <= 3)),
               ("0–1.5pp", (jb["s"] > 0) & (jb["s"] <= 1.5)), ("<0pp 倒挂", jb["s"] <= 0)):
    if m.sum():
        sub = jb[m]
        carry = sub["s"] / 100 - sub["f"]  # 美元侧 carry 实得 ≈ 利差 − 日元升值
        print(f"  {lab:11s} n={m.sum():3d}: 日元 12 月 {sub['f'].median():+6.1%}（正=贬）| "
              f"日元升占比 {sub['f'].lt(0).mean():.0%} | carry 实得中位 {carry.median():+.2%}")
mid = jb.index[len(jb) // 2]
for lab, sub in (("前半", jb[jb.index < mid]), ("后半", jb[jb.index >= mid])):
    m = sub["s"] > 3
    if m.sum():
        print(f"  {lab} 利差>3pp: n={m.sum():3d}: 日元 12 月 {sub.loc[m, 'f'].median():+6.1%}/贬占比 {sub.loc[m, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("C. 避险核：日元 3 月急升（套息平仓）→ 标普 12 月前瞻（2004+）")
print("=" * 72)
jc = pd.concat([jpy3, spxF12], axis=1, keys=["m", "f"]).dropna()
print(f"可评 n={len(jc)}（{jc.index.min().date()}→{jc.index.max().date()}）")
for lab, m in (("急升 <−7%", jc["m"] < -7), ("升 −7~−3", (jc["m"] <= -3) & (jc["m"] >= -7)),
               ("漂移 ±3", jc["m"].abs() < 3), ("贬 >+7%", jc["m"] > 7)):
    if m.sum():
        print(f"  {lab:10s} n={m.sum():3d}: 标普 12 月 {jc.loc[m, 'f'].median():+6.1%} | 正比例 {jc.loc[m, 'f'].gt(0).mean():.0%}")
midc = jc.index[len(jc) // 2]
for lab, sub in (("前半", jc[jc.index < midc]), ("后半", jc[jc.index >= midc])):
    for name, m in (("急升", sub["m"] < -7), ("大贬", sub["m"] > 7)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 标普 {sub.loc[m, 'f'].median():+6.1%}/{sub.loc[m, 'f'].gt(0).mean():.0%}")
# 日元 12 月急升（更深恐慌）同样检验
jd = pd.concat([jpy12, spxF12], axis=1, keys=["m", "f"]).dropna()
for lab, m in (("12月急升 <−15%", jd["m"] < -15), ("12月大贬 >+15%", jd["m"] > 15)):
    if m.sum():
        print(f"  {lab:13s} n={m.sum():3d}: 标普 {jd.loc[m, 'f'].median():+6.1%}/{jd.loc[m, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("D. 水平分位（expanding 无前视）→ 前瞻；era 断点")
print("=" * 72)
je = pd.concat([expPct, jpyF12], axis=1, keys=["p", "f"]).dropna()
for lab, m in (("日元极强 <20%", je["p"] <= 0.2), ("极弱 >80%", je["p"] > 0.8)):
    if m.sum():
        print(f"  {lab:11s} n={m.sum():3d}: 日元 12 月 {je.loc[m, 'f'].median():+6.1%}（正=贬）| 贬占比 {je.loc[m, 'f'].gt(0).mean():.0%}")
# era：广场协议后 vs 安倍后（分位意义是否体制锁定失效）
for lab, sub in (("1971–2012", je[je.index <= "2012-12-31"]), ("2013+", je[je.index > "2012-12-31"])):
    for name, m in (("极强", sub["p"] <= 0.2), ("极弱", sub["p"] > 0.8)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 日元 12 月 {sub.loc[m, 'f'].median():+6.1%}/贬占比 {sub.loc[m, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("E. 机制：恐慌计与急升 episode")
print("=" * 72)
jv = pd.concat([jpy3, vix, vix.shift(-3)], axis=1, keys=["m", "v0", "v3"]).dropna()
print(f"  日元 3 月动量 vs VIX 同期 ρ={jv['m'].corr(jv['v0'], method='spearman'):+.2f}"
      f" | vs VIX 后 3 月 ρ={jv['m'].corr(jv['v3'], method='spearman'):+.2f}（n={len(jv)}，1990+）")
jg = pd.concat([jpy3, gold.pct_change(3) * 100], axis=1).dropna()
print(f"  日元 3 月 vs 金价 3 月 ρ={jg.iloc[:,0].corr(jg.iloc[:,1], method='spearman'):+.2f}（n={len(jg)}，避险双簧）")
js = pd.concat([jpy3, spx.pct_change(3) * 100], axis=1).dropna()
print(f"  日元 3 月 vs 标普同期 3 月 ρ={js.iloc[:,0].corr(js.iloc[:,1], method='spearman'):+.2f}（负=避险镜像，n={len(js)}）")
jf = pd.concat([spread, ff], axis=1).dropna()
print(f"  美日利差 vs FEDFUNDS ρ={jf.iloc[:,0].corr(jf.iloc[:,1], method='spearman'):+.2f}（carry 由联储侧驱动）")
# 急升 episode 解剖（3 月 < −7% 段）
mm = (jpy3 < -7).astype(int)
g = (mm != mm.shift()).cumsum()
segs = [g2 for _, g2 in jpy3[mm == 1].groupby(g[mm == 1])]
segs = sorted(segs, key=lambda x: x.index.min())
print(f"  日元 3 月急升（<−7%）{len(segs)} 月次（2004+ 段：")
for g2 in segs:
    if g2.index.min() < pd.Timestamp("2004-01-01"):
        continue
    nxt = spx[spx.index > g2.index[-1]]
    r3 = (nxt.iloc[2] / spx.asof(g2.index[-1]) - 1) if len(nxt) >= 3 else None
    r12 = (nxt.iloc[11] / spx.asof(g2.index[-1]) - 1) if len(nxt) >= 12 else None
    t3 = f" 段尾后标普 3 月 {r3:+.1%}" if r3 is not None else ""
    t12 = f" / 12 月 {r12:+.1%}" if r12 is not None else ""
    print(f"    {g2.index.min().date()}（动量 {g2.min():.1f}%）{t3}{t12}")

print()
print("=" * 72)
print("F. 当前画像")
print("=" * 72)
print(f"日元 {jpy.iloc[-1]:.1f}（{jpy.index[-1].date()}，expanding {expPct.iloc[-1]:.0%} 分位）| "
      f"3 月动量 {jpy3.iloc[-1]:+.1f}% | 12 月 {jpy12.iloc[-1]:+.1f}%")
print(f"美日 10Y 利差 {spread.iloc[-1]:+.2f}pp（{spread.index[-1].date()}）| "
      f"FEDFUNDS {ff.iloc[-1]:.2f}% | VIX {vix.iloc[-1]:.1f} | "
      f"标普 12 月已实现 {(spx.iloc[-1] / spx.iloc[-13] - 1):+.1%}")
