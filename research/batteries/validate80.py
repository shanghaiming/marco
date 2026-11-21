"""检验 80：劳动市场全景——参与率隐性失业 + 萨姆法则（零新数据）。

LFPR（劳动参与率，1948-01+ 946 月，1 null）、UNRATE（失业率，
v19 主族）、ICSA（初请失业金，周频 1967+ 3124 行）、PAYEMS（非
农就业 1939+）。理论位：v19 检验了失业率水平/动量，但没拆两个
盲区——(1) 参与率盲区：失业率降可能是「灰心工人退出」的假改善
（分母塌陷），疫情退休潮后尤甚；(2) 时点盲区：失业率是滞后确认，
Sahm（2019）法则 = 失业率 3 月均值 − 12 月低点 ≥ 0.50pp → 衰退
已开始，史上最快实时衰退触发器。本族检验：Sahm 若半样本+episode
一致，进引擎记分卡（风险侧规则候选）。
A. 体制：参与率 78 年年代中枢（黄金期→双职工潮→疫情塌陷）+
   广义失业构造（灰心工人加回）。
B. 隐性失业核：U3 变动的参与率分解；广义 vs 官方失业对衰退
   覆盖差异。
C. 萨姆法则（主检验，引擎规则候选）：Sahm ≥ 0.50 触发 →
   标普 12 月前瞻 + 半样本 + vs NBER 衰退日期。
D. 参与率水平/动量 → 标普前瞻（2004+）。
E. 机制：LFPR vs UNRATE ρ（周期 vs 结构）；ICSA 初请动量
   （周频最快信号）vs 衰退/标普。
F. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate80.py
"""
import sqlite3
import warnings

import pandas as pd

warnings.filterwarnings("ignore")
DB = "/home/muller/git/marco/backend/dev.db"

NBER = [("1948-11", "1949-10"), ("1953-07", "1954-05"), ("1957-08", "1958-04"),
        ("1960-04", "1961-02"), ("1969-12", "1970-11"), ("1973-11", "1975-03"),
        ("1980-01", "1980-07"), ("1981-07", "1982-11"), ("1990-07", "1991-03"),
        ("2001-03", "2001-11"), ("2007-12", "2009-06"), ("2020-02", "2020-04")]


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


lfpr = load("LFPR", how="last").dropna()
unrate = load("UNRATE", how="last").dropna()
payems = load("PAYEMS", how="last").dropna()
icsa = load("ICSA")                    # 周频月均
spx = load("US_SPX", how="last")
spxF12 = spx.shift(-12) / spx - 1

sahm = unrate.rolling(3).mean() - unrate.rolling(12).min()

print()
print("=" * 72)
print("A. 体制：参与率 78 年 + 广义失业构造")
print("=" * 72)
print(f"LFPR n={len(lfpr)} 月（{lfpr.index.min().date()}→{lfpr.index.max().date()}）")
print(f"极值 [{lfpr.min():.1f}%（{lfpr.idxmin().date()}）, {lfpr.max():.1f}%（{lfpr.idxmax().date()}）]")
print("年代均值:", " ".join(f"{y}s:{lfpr[(lfpr.index.year >= y) & (lfpr.index.year < y + 10)].mean():.1f}"
                             for y in range(1948, 2026, 10)))
print(f"当前 {lfpr.iloc[-1]:.1f}%（{lfpr.index[-1].date()}）| 疫情前 2020-01 {lfpr.asof('2020-01-31'):.1f}%"
      f" → 疫情谷 {lfpr['2020'].min():.1f}% → 缺口 {lfpr.asof('2020-01-31') - lfpr.iloc[-1]:+.1f}pp")
# 广义失业 = U3 + 参与率缺口（对 15 年滚动峰）
peak = lfpr.rolling(180, min_periods=60).max()
gap = (peak - lfpr).clip(lower=0)      # 参与率低于滚动峰的缺口
broad = unrate + gap
print(f"广义失业当前 {broad.iloc[-1]:.1f}%（官方 {unrate.iloc[-1]:.1f}% + 隐性 {gap.iloc[-1]:.1f}pp）")

print()
print("=" * 72)
print("B. 隐性失业核：U3 改善的成色分解 + 广义 vs 官方")
print("=" * 72)
# 失业率下降但参与率也降 = 假改善
ju = pd.concat([unrate.diff(12), lfpr.diff(12)], axis=1, keys=["du", "dp"]).dropna()
fake = ju[(ju["du"] < -0.3) & (ju["dp"] < -0.3)]
real = ju[(ju["du"] < -0.3) & (ju["dp"] >= 0)]
print(f"失业 12 月降 >0.3pp 的月份中：参与率同降（假改善嫌疑）n={len(fake)}"
      f" vs 参与率不降（真改善）n={len(real)}")
jf = pd.concat([broad, sahm, spxF12], axis=1, keys=["b", "s", "f"]).dropna()
for name, m in (("广义失业 >8%", jf["b"] > 8), ("官方失业 >8%", pd.concat([unrate, spxF12], axis=1, keys=["u", "f"]).dropna()["u"] > 8)):
    jj = pd.concat([broad if name.startswith("广义") else unrate, spxF12], axis=1, keys=["v", "f"]).dropna()
    mm = jj["v"] > 8
    if mm.sum():
        print(f"  {name}: n={mm.sum():3d}: 标普 12 月 {jj.loc[mm, 'f'].median():+6.1%}/{jj.loc[mm, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("C. 萨姆法则（主检验，引擎规则候选）")
print("=" * 72)
js = pd.concat([sahm, spxF12], axis=1, keys=["s", "f"]).dropna()
trig = js["s"] >= 0.5
print(f"可评 n={len(js)}（{js.index.min().date()}→{js.index.max().date()}）| Sahm 当前 {sahm.iloc[-1]:+.2f}pp")
# 触发段（连续段首 = 信号时点）——全史 sahm（不依赖标普可评窗口）
ttAll = (sahm >= 0.5).astype(int)
gAll = (ttAll != ttAll.shift()).cumsum()
sigAll = [g2.index[0] for _, g2 in sahm[ttAll == 1].groupby(gAll[ttAll == 1])]
print(f"全史触发 ≥0.50 共 {len(sigAll)} 个时点:", " ".join(str(d.date()) for d in sigAll))
sig = sigAll
# 每个 NBER 衰退是否被捕捉（衰退开始后 4 月内）——全史 12 次
nber_starts = [pd.Period(s, freq="M").to_timestamp("M") for s, _ in NBER]
caught = sum(any(pd.Timedelta(0) <= d - st <= pd.Timedelta(days=130) for d in sig) for st in nber_starts)
print(f"NBER 衰退开始（{js.index.min().date()} 后 {len(nber_starts)} 次）4 个月内触发：{caught}/{len(nber_starts)}")
fp = [d for d in sig if not any(pd.Timedelta(days=-130) <= d - st <= pd.Timedelta(days=130) for st in nber_starts)]
print(f"无衰退支持的假信号: {len(fp)} 个", " ".join(str(d.date()) for d in fp))
for lab, m in (("Sahm ≥0.50 触发", js["s"] >= 0.5), ("0.25–0.50 预警带", (js["s"] >= 0.25) & (js["s"] < 0.5)), ("<0.25 安静", js["s"] < 0.25)):
    if m.sum():
        print(f"  {lab:14s} n={m.sum():3d}: 标普 12 月 {js.loc[m, 'f'].median():+6.1%} | 正比例 {js.loc[m, 'f'].gt(0).mean():.0%}")
mid = js.index[len(js) // 2]
for lab, sub in (("前半", js[js.index < mid]), ("后半", js[js.index >= mid])):
    m = sub["s"] >= 0.5
    if m.sum():
        print(f"  {lab} 触发: n={m.sum():3d}: 标普 {sub.loc[m, 'f'].median():+6.1%}/{sub.loc[m, 'f'].gt(0).mean():.0%}")
# 触发后 12 月最深回撤
for d0 in sig:
    if d0 < pd.Timestamp("2004-01-01"):
        continue
    nxt = spx[spx.index > d0]
    if len(nxt) >= 12:
        w = spx.asof(d0)
        dd = (nxt.iloc[:12] / w - 1).min()
        r12 = nxt.iloc[11] / w - 1
        print(f"  触发 {d0.date()}（Sahm {sahm.asof(d0):.2f}）→ 后 12 月标普 {r12:+.1%}，最深 {dd:+.1%}")

print()
print("=" * 72)
print("D. 参与率水平/动量 → 标普 12 月前瞻（2004+）")
print("=" * 72)
jp = pd.concat([lfpr, spxF12], axis=1, keys=["v", "f"]).dropna()
print(f"可评 n={len(jp)}（{jp.index.min().date()}→{jp.index.max().date()}）")
pct = lfpr.expanding(min_periods=60).apply(lambda x: (x <= x.iloc[-1]).mean(), raw=False)
jpp = pd.concat([pct, spxF12], axis=1, keys=["p", "f"]).dropna()
for lab, m in (("参与率极低 <20%", jpp["p"] <= 0.2), ("极高 >80%", jpp["p"] > 0.8)):
    if m.sum():
        print(f"  {lab:12s} n={m.sum():3d}: 标普 {jpp.loc[m, 'f'].median():+6.1%}/{jpp.loc[m, 'f'].gt(0).mean():.0%}")
d12 = lfpr.diff(12)
jd = pd.concat([d12, spxF12], axis=1, keys=["d", "f"]).dropna()
for lab, m in (("参与率崩 <−0.5pp", jd["d"] < -0.5), ("升 >+0.3pp", jd["d"] > 0.3), ("平稳 ±0.2", jd["d"].abs() <= 0.2)):
    if m.sum():
        print(f"  {lab:13s} n={m.sum():3d}: 标普 {jd.loc[m, 'f'].median():+6.1%}/{jd.loc[m, 'f'].gt(0).mean():.0%}")
midd = jd.index[len(jd) // 2]
for lab, sub in (("前半", jd[jd.index < midd]), ("后半", jd[jd.index >= midd])):
    m = sub["d"] < -0.5
    if m.sum():
        print(f"  {lab} 参与率崩: n={m.sum():3d}: 标普 {sub.loc[m, 'f'].median():+6.1%}/{sub.loc[m, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("E. 机制：周期 vs 结构 + 初请最快信号")
print("=" * 72)
jl = pd.concat([lfpr, unrate], axis=1).dropna()
print(f"  LFPR vs UNRATE 同期 ρ={jl.iloc[:,0].corr(jl.iloc[:,1], method='spearman'):+.2f}（负=周期性，零=结构漂移）")
jle = pd.concat([lfpr.diff(12), unrate.diff(12)], axis=1).dropna()
print(f"  12 月变动 ρ={jle.iloc[:,0].corr(jle.iloc[:,1], method='spearman'):+.2f}（变动层面周期性）")
# 初请：4 周均值动量（月频化后 3 月动量）
ji = pd.concat([icsa, icsa.diff(3), spxF12], axis=1, keys=["l", "d", "f"]).dropna()
ipct = icsa.expanding(min_periods=120).apply(lambda x: (x <= x.iloc[-1]).mean(), raw=False)
jip = pd.concat([ipct, spxF12], axis=1, keys=["p", "f"]).dropna()
for lab, m in (("初请极高 >90%", jip["p"] > 0.9), (">80%", jip["p"] > 0.8), ("<20%", jip["p"] <= 0.2)):
    if m.sum():
        print(f"  {lab:10s} n={m.sum():3d}: 标普 {jip.loc[m, 'f'].median():+6.1%}/{jip.loc[m, 'f'].gt(0).mean():.0%}")
print(f"  初请当前 {icsa.iloc[-1] / 1000:.0f}k（{icsa.index[-1].date()}，expanding {ipct.iloc[-1]:.0%} 分位，序列存绝对人数）| Sahm {sahm.iloc[-1]:+.2f}")
midI = jip.index[len(jip) // 2]
for lab, sub in (("前半", jip[jip.index < midI]), ("后半", jip[jip.index >= midI])):
    m = sub["p"] > 0.9
    if m.sum():
        print(f"  {lab} 初请>90%: n={m.sum():3d}: 标普 {sub.loc[m, 'f'].median():+6.1%}/{sub.loc[m, 'f'].gt(0).mean():.0%}")
# 两个实时器相位：初请 >80% 分位 vs 萨姆触发（2008 与 2020）
for lab, st in (("2008 衰退", pd.Timestamp("2007-12-01")), ("2020 衰退", pd.Timestamp("2020-02-01"))):
    w = ipct[(ipct.index >= st - pd.DateOffset(months=18)) & (ipct.index <= st + pd.DateOffset(months=6))]
    s0 = sahm[(sahm.index >= st - pd.DateOffset(months=18)) & (sahm.index <= st + pd.DateOffset(months=6))]
    i80 = w[w > 0.8]
    s50 = s0[s0 >= 0.5]
    if len(i80) and len(s50):
        print(f"  {lab}: 初请>80% 首触 {i80.index[0].date()} vs 萨姆触发 {s50.index[0].date()}"
              f"（{'初请领先' if i80.index[0] < s50.index[0] else '萨姆领先'} {(abs((s50.index[0] - i80.index[0]).days)) // 30} 月）")

print()
print("=" * 72)
print("F. 当前画像")
print("=" * 72)
print(f"LFPR {lfpr.iloc[-1]:.1f}%（滚动峰缺口 {gap.iloc[-1]:.1f}pp）| UNRATE {unrate.iloc[-1]:.1f}% | "
      f"广义失业 {broad.iloc[-1]:.1f}% | Sahm {sahm.iloc[-1]:+.2f}pp（触发线 0.50）| "
      f"初请 {icsa.iloc[-1] / 1000:.0f}k（{ipct.iloc[-1]:.0%} 分位）")
print(f"非农 12 月增量 {(payems.iloc[-1] / payems.iloc[-13] - 1) * 100:+.1f}% | "
      f"标普 12 月已实现 {(spx.iloc[-1] / spx.iloc[-13] - 1):+.1%}")
