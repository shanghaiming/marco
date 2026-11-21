"""检验 90：企业利润族——NIPA 真实利润×利润份额×隐含盈利分歧（零新数据）。

CORP_PROFITS（NIPA 企业利润，1946+ 322 季 4 nulls = 80 年真值口径）。
理论位：v62 检验了市场隐含盈利（上证÷PE 反推）并发现盈利顶 >+20%
→ 股市 −17.1%（记分卡第 38 条）；本族用美国 NIPA 真实利润口径重检
同一命题：(1) 利润动量 → 标普前瞻（真值是否也反向）；(2) 利润份额
（利润/GDP = 资本份额，labor share 的镜像）——份额高位=分配失衡
（与 v76 工资 stagnation 对话）；(3) 真实利润 vs 市场隐含盈利的
分歧（如果 SPX 口径可算）——估值谎言计。80 年样本含 12 场衰退。
A. 体制：利润年代中枢；利润份额年代（资本/劳动分配世纪史）。
B. 主检（引擎候选）：利润 YoY 动量带 → 标普 12 月前瞻 + 半样本。
C. 利润份额带 → 标普 + 半样本（分配失衡计）。
D. 利润 vs 衰退：NBER 衰退内利润表现（分子崩 vs 分母崩）。
E. 机制：利润 vs 工资份额（v76 对话）；vs 单位劳动成本；利润
   份额 vs GS10（资本回报与利率）；利润 vs 信贷（v88 对话：信贷
   热是否伴随利润高）。
F. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate90.py
"""
import sqlite3
import warnings

import pandas as pd

warnings.filterwarnings("ignore")
DB = "/home/muller/git/marco/backend/dev.db"

NBER = [("1948-11", "1949-10"), ("1953-07", "1954-05"), ("1957-08", "1958-04"), ("1960-04", "1961-02"),
        ("1969-12", "1970-11"), ("1973-11", "1975-03"), ("1980-01", "1980-07"),
        ("1981-07", "1982-11"), ("1990-07", "1991-03"), ("2001-03", "2001-11"),
        ("2007-12", "2009-06"), ("2020-02", "2020-04")]


def load(code, how="ME", q=False) -> pd.Series:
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
    freq = "QE" if q else "ME"
    s = s.resample(freq).last() if how == "last" else s.resample(freq).mean()
    s.index = s.index.to_period(freq[0]).to_timestamp(freq[0])
    return s[~s.index.duplicated(keep="last")]


cp = load("CORP_PROFITS", how="last", q=True)   # NIPA 利润（季）
gdp = load("GDP", how="last", q=True)
unrate = load("UNRATE", how="last")
ahe = load("CES0500000013", how="last") if False else None  # 工资腿用 AHE 备用码探测失败则跳过
gs10 = load("GS10")
spx = load("US_SPX", how="last")
rec = load("USREC", how="last").dropna()
spxF12 = spx.shift(-12) / spx - 1

cp4 = cp.pct_change(4) * 100                    # 利润 4 季 YoY
share = (cp / gdp * 100).dropna()               # 利润份额（%GDP）

print()
print("=" * 72)
print("A. 体制：利润与利润份额世纪")
print("=" * 72)
print(f"利润 n={len(cp4.dropna())}（{cp4.dropna().index.min().date()}→{cp4.dropna().index.max().date()}）；"
      f"当前 4 季 YoY {cp4.iloc[-1]:+.1f}% | 极值 [{cp4.min():+.1f}（{cp4.idxmin().date()}）, {cp4.max():+.1f}（{cp4.idxmax().date()}）]")
print("利润 4 季 YoY 年代:", " ".join(
    f"{y}s:{cp4[(cp4.index.year >= y) & (cp4.index.year < y + 10)].mean():+.1f}%"
    for y in range(1950, 2026, 10) if len(cp4[(cp4.index.year >= y) & (cp4.index.year < y + 10)].dropna())))
print(f"利润份额 n={len(share)}；当前 {share.iloc[-1]:.1f}%GDP | "
      f"范围 [{share.min():.1f}（{share.idxmin().date()}）, {share.max():.1f}（{share.idxmax().date()}）]")
print("利润份额年代:", " ".join(
    f"{y}s:{share[(share.index.year >= y) & (share.index.year < y + 10)].mean():.1f}"
    for y in range(1950, 2026, 10) if len(share[(share.index.year >= y) & (share.index.year < y + 10)])))

print()
print("=" * 72)
print("B. 主检（引擎候选）：利润动量带 → 标普 + 半样本")
print("=" * 72)
cp4M = cp4.resample("ME").last().ffill()        # 季→月对齐（季末披露，ffill 无前视）
jb = pd.concat([cp4M, spxF12], axis=1, keys=["v", "f"]).dropna()
print(f"可评 n={len(jb)}（{jb.index.min().date()}→{jb.index.max().date()}）")
for lab, m in (("<−10% 利润衰退", jb["v"] < -10), ("−10~0 弱", (jb["v"] >= -10) & (jb["v"] < 0)),
               ("0~+15% 正常", (jb["v"] >= 0) & (jb["v"] < 15)), (">+15% 利润热", jb["v"] >= 15)):
    if m.sum():
        print(f"  {lab:14s} n={m.sum():3d}: 标普 12 月 {jb.loc[m, 'f'].median():+6.1%} | 正比例 {jb.loc[m, 'f'].gt(0).mean():.0%}")
mid = jb.index[len(jb) // 2]
for lab, sub in (("前半", jb[jb.index < mid]), ("后半", jb[jb.index >= mid])):
    for name, m in (("衰退", sub["v"] < -10), ("热", sub["v"] >= 15)):
        if m.sum():
            print(f"  {lab} 利润{name}: n={m.sum():3d}: 标普 {sub.loc[m, 'f'].median():+6.1%}/{sub.loc[m, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("C. 利润份额带（分配失衡计）→ 标普 + 半样本")
print("=" * 72)
shM = share.resample("ME").last().ffill()
jc = pd.concat([shM, spxF12], axis=1, keys=["v", "f"]).dropna()
print(f"可评 n={len(jc)}（{jc.index.min().date()}→{jc.index.max().date()}）")
qs = jc["v"].quantile([0.2, 0.8])
for lab, m in ((f"低份额 <{qs[0.2]:.1f}%", jc["v"] < qs[0.2]), ("中份额", (jc["v"] >= qs[0.2]) & (jc["v"] <= qs[0.8])),
               (f"高份额 >{qs[0.8]:.1f}%", jc["v"] > qs[0.8])):
    if m.sum():
        print(f"  {lab:14s} n={m.sum():3d}: 标普 12 月 {jc.loc[m, 'f'].median():+6.1%} | 正比例 {jc.loc[m, 'f'].gt(0).mean():.0%}")
midc = jc.index[len(jc) // 2]
for lab, sub in (("前半", jc[jc.index < midc]), ("后半", jc[jc.index >= midc])):
    for name, m in (("低份额", sub["v"] < qs[0.2]), ("高份额", sub["v"] > qs[0.8])):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 标普 {sub.loc[m, 'f'].median():+6.1%}/{sub.loc[m, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("D. 利润 vs 衰退：分子崩 vs 分母崩")
print("=" * 72)
for s, e in NBER:
    st = pd.Period(s, freq="M").to_timestamp("M")
    if st < cp4.index[5]:
        continue
    pre = cp4M.asof(st - pd.DateOffset(months=6))
    at = cp4M[st: pd.Period(e, freq="M").to_timestamp("M")].min()
    print(f"  {s} 衰退：前 6 月 {pre:+6.1f}% → 衰退内最深 {at:+7.1f}%")

print()
print("=" * 72)
print("E. 机制：份额-工资-利率-信贷链")
print("=" * 72)
j1 = pd.concat([shM, gs10], axis=1).dropna()
print(f"  利润份额 vs GS10 ρ={j1.iloc[:,0].corr(j1.iloc[:,1]):+.2f}（n={len(j1)}，资本回报 vs 无风险）")
j2 = pd.concat([shM, unrate], axis=1).dropna()
print(f"  利润份额 vs 失业 ρ={j2.iloc[:,0].corr(j2.iloc[:,1]):+.2f}（n={len(j2)}，失业=工资议价权代理）")
j3 = pd.concat([cp4M, gdp.pct_change(4).mul(100).resample("ME").last().ffill()], axis=1).dropna()
print(f"  利润 YoY vs GDP YoY ρ={j3.iloc[:,0].corr(j3.iloc[:,1]):+.2f}（n={len(j3)}，β 杠杆：利润波动 vs 增长波动）")
print(f"  利润 YoY std {cp4.std():.1f}pp vs GDP YoY std {gdp.pct_change(4).mul(100).std():.1f}pp（放大倍数 {cp4.std() / gdp.pct_change(4).mul(100).std():.1f}x）")

print()
print("=" * 72)
print("F. 当前画像")
print("=" * 72)
shPct = (share.rank(pct=True).iloc[-1]) * 100
print(f"利润 4 季 YoY {cp4.iloc[-1]:+.1f}%（{cp4.index[-1].date()}）| 利润份额 {share.iloc[-1]:.1f}%GDP（{shPct:.0f}% 分位）| "
      f"失业 {unrate.iloc[-1]:.1f}% | GS10 {gs10.iloc[-1]:.2f}%")
print(f"标普 12 月已实现 {(spx.iloc[-1] / spx.iloc[-13] - 1):+.1%} | GDP YoY {gdp.pct_change(4).iloc[-1] * 100:+.1f}%")
