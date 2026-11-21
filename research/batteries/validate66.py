"""检验 66：实体过热指数——大反向定律元验证（零新数据）。

v44（PMI 荣枯线反向）、v62（盈利顶）、v64（消费过热带）、v65（GDP
增速反向）四次独立发现的都是同一件事：实体热 = 股市前瞻冷。本族把
六个月频实体指标合成一个「实体温度计」，检验大反向是否可合成、
可跨体制、可进记分卡。
成分（全部月频、滚动 60 月 z 化以消除体制下移）：
  PMI 制造业−50（荣枯线距）、工业增加值、社零、用电、PPI、出口。
A. 合成指数体制（z 之和的均值，2008+）。
B. 分档 → 上证 12 月前瞻（±1σ 档、半样本、episode）。
C. 与单项的对比：合成是否优于最强单项（元增益检验）。
D. 机制：过热带 vs 盈利动量（v62）/ M1（分轨检验：实体 vs 货币）。
E. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate66.py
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
    s.index = s.index.to_period("M").to_timestamp("M")
    return s[~s.index.duplicated(keep="last")]


comp = {
    "PMI−50": load("CN_PMI_MANUFACTURING") - 50,
    "工业": load("CN_IP_YOY"),
    "社零": load("CN_RETAIL_YOY"),
    "用电": load("CN_ELECTRICITY_YOY"),
    "PPI": load("CN_PPI_YOY"),
    "出口": load("CN_EXPORTS_YOY_USD"),
}
sh = load("CN_SHCOMP")
sh.index = pd.to_datetime(sh.index, utc=True) if sh.index.tz is not None else sh.index
shD = load("CN_SHCOMP")  # re-load daily? load() already monthly-ized
con = sqlite3.connect(DB)
df = pd.read_sql("""SELECT t.timestamp, t.value FROM time_series t
    JOIN series_metadata s ON t.series_id=s.id JOIN indicator i ON s.indicator_id=i.id
    WHERE i.code='CN_SHCOMP' ORDER BY t.timestamp""", con)
con.close()
ts = pd.to_datetime(df["timestamp"], utc=True)
if isinstance(ts, pd.Series):
    ts = pd.DatetimeIndex(ts)
shS = pd.Series(df["value"].astype(float).values, index=ts.tz_convert(None))
sh = shS.resample("ME").last()
sh.index = sh.index.to_period("M").to_timestamp("M")
sh = sh[~sh.index.duplicated(keep="last")]

# 滚动 z 化（60 月窗口），跨成分对齐后取均值
W = 60
zdf = pd.DataFrame({k: (v - v.rolling(W, min_periods=36).mean()) / v.rolling(W, min_periods=36).std()
                    for k, v in comp.items()})
nAvail = zdf.notna().sum(axis=1)
heat = zdf.mean(axis=1, skipna=True)
heat = heat[nAvail >= 4]  # 至少 4 个成分在
shF = sh.shift(-12) / sh - 1

print()
print("=" * 72)
print("A. 实体过热指数体制（6 成分滚动 60 月 z 均值，2008+）")
print("=" * 72)
print(f"样本 n={len(heat)} 月（{heat.index.min().date()}→{heat.index.max().date()}），成分覆盖 {nAvail.min()}~{nAvail.max()}")
print(f"极值 [{heat.min():+.2f}（{heat.idxmin().date()}）, {heat.max():+.2f}（{heat.idxmax().date()}）] | 当前 {heat.iloc[-1]:+.2f}")
print("年代均值:", " ".join(f"{y}:{g.mean():+.2f}" for y, g in heat.groupby(heat.index.year) if len(g) >= 10))

print()
print("=" * 72)
print("B. 分档 → 上证 12 月前瞻")
print("=" * 72)
bb = pd.concat([heat, shF], axis=1, keys=["h", "f"]).dropna()
print(f"可评 n={len(bb)}（{bb.index.min().date()}→{bb.index.max().date()}）")
for lab, m in (("深热 >+1σ", bb["h"] > 1), ("温热 0~+1σ", (bb["h"] > 0) & (bb["h"] <= 1)),
               ("温冷 -1~0σ", (bb["h"] > -1) & (bb["h"] <= 0)), ("深冷 <-1σ", bb["h"] <= -1)):
    if m.sum():
        print(f"  {lab:9s} n={m.sum():3d}: 上证 12 月 {bb.loc[m,'f'].median():+6.1%} | 正比例 {bb.loc[m,'f'].gt(0).mean():.0%}")
mid = bb.index[len(bb) // 2]
for lab, sub in (("前半", bb[bb.index < mid]), ("后半", bb[bb.index >= mid])):
    for name, m in (("+1σ", sub["h"] > 1), ("0~1σ 温热", (sub["h"] > 0) & (sub["h"] <= 1)),
                    ("全热 >0", sub["h"] > 0), ("-1~0 温冷", (sub["h"] > -1) & (sub["h"] <= 0)),
                    ("-1σ 深冷", sub["h"] <= -1)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 上证 {sub.loc[m,'f'].median():+6.1%} | 正比例 {sub.loc[m,'f'].gt(0).mean():.0%}")
# episode：深热连续段
hotm = (heat > 1).astype(int)
hotg = ((hotm != hotm.shift())).cumsum()
print("深热段（>+1σ，连续 ≥3 月）：")
for g, seg in heat[heat > 1].groupby(hotg[heat > 1]):
    if len(seg) >= 3:
        f = shF.loc[seg.index[0]] if seg.index[0] in shF.index else float("nan")
        fr = shF.loc[seg.index[-1]] if seg.index[-1] in shF.index else float("nan")
        print(f"  {seg.index.min().date()}→{seg.index.max().date()} n={len(seg)}: 段首后 12 月 {f:+.1%} | 段尾后 12 月 {fr:+.1%}")

print()
print("=" * 72)
print("C. 元增益：合成 vs 最强单项")
print("=" * 72)
for k, v in comp.items():
    z = (v - v.rolling(W, min_periods=36).mean()) / v.rolling(W, min_periods=36).std()
    j = pd.concat([z, shF], axis=1, keys=["x", "f"]).dropna()
    hot = j["x"] > 1
    if hot.sum() >= 8:
        print(f"  {k:6s} >+1σ: n={hot.sum():3d}: 上证 {j.loc[hot,'f'].median():+6.1%} | 正比例 {j.loc[hot,'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("D. 机制：实体 vs 货币分轨")
print("=" * 72)
pe = load("CN_SHCOMP_PE")
e = sh / pe
e12 = e.pct_change(12)
m1 = load("CN_M1_YOY")
print(f"过热指数 vs 盈利 12 月动量 ρ={heat.corr(e12, method='spearman'):+.2f}（v62：过热是盈利顶的先行？）")
print(f"过热指数 vs M1 同比 ρ={heat.corr(m1, method='spearman'):+.2f}（实体与货币分轨度）")
m1z = (m1 - m1.rolling(W, min_periods=36).mean()) / m1.rolling(W, min_periods=36).std()
jj = pd.concat([heat, m1z, shF], axis=1, keys=["h", "m", "f"]).dropna()
print("实体×货币 2×2（±0.5σ 分割）→ 上证 12 月：")
for hh, hlab in ((True, "热"), (False, "冷")):
    for mm, mlab in ((True, "活"), (False, "冻")):
        m = (jj["h"] > 0.5) if hh else (jj["h"] <= 0.5)
        m = m & ((jj["m"] > 0.5) if mm else (jj["m"] <= 0.5))
        if m.sum():
            print(f"  实体{hlab}·货币{mlab}: n={m.sum():3d}: 上证 {jj.loc[m,'f'].median():+6.1%} | 正比例 {jj.loc[m,'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("E. 当前画像")
print("=" * 72)
print(f"最新（{heat.index[-1].date()}）：过热指数 {heat.iloc[-1]:+.2f}σ（{nAvail.iloc[-1]} 成分）")
zlast = {k: ((v - v.rolling(W, min_periods=36).mean()) / v.rolling(W, min_periods=36).std()).reindex([heat.index[-1]]).iloc[0]
         for k, v in comp.items()}
print("成分 z（最新值）:", " ".join(f"{k}:{z:+.2f}" for k, z in zlast.items() if not pd.isna(z)))
print(f"2026 各月指数: " + " ".join(f"{d.date()}:{v:+.2f}" for d, v in heat[heat.index.year == 2026].tail(6).items()))
