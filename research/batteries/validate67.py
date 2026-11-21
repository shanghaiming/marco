"""检验 67：货币宽松指数——央行态度 × 传导结果（零新数据）。

v66 用滚动 z 合成治好了水平带锁定（实体侧），本族把同一方法移植到
货币侧：政策腿（政策利率/RRR，倒置 z = 降息降准记为松）+ 传导腿
（M1/M2/SHIBOR 3M，倒置 z = 钱多价低记为松）。
A. 宽松指数体制（2007+，z 越负越松）。
B. 分档 → 上证 12 月前瞻（半样本、极松 episode）。
C. 政策腿 vs 传导腿：央行出手与钱到位的时滞和分歧。
D. 与 v66 实体过热指数 2×2（复验滞胀/宽松底象限）+ vs M1 单项
   （v27 元增益）+ vs 信用利差（v48）。
E. 当前画像（2026 宽松程度的历史位置）。

运行：backend/.venv/bin/python3 research/batteries/validate67.py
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


W, MIN = 60, 36


def rz(s: pd.Series) -> pd.Series:
    return (s - s.rolling(W, min_periods=MIN).mean()) / s.rolling(W, min_periods=MIN).std()


pol = load("CN_POLICY_RATE_1Y")
rrr = load("CN_RRR_LARGE_BANKS")
m1 = load("CN_M1_YOY")
m2 = load("CN_M2_YOY")
sh3 = load("CN_SHIBOR_3M")
con = sqlite3.connect(DB)
df = pd.read_sql("""SELECT t.timestamp, t.value FROM time_series t
    JOIN series_metadata s ON t.series_id=s.id JOIN indicator i ON s.indicator_id=i.id
    WHERE i.code='CN_SHIBOR_3M' ORDER BY t.timestamp""", con)
con.close()
ts = pd.to_datetime(df["timestamp"], utc=True)
if isinstance(ts, pd.Series):
    ts = pd.DatetimeIndex(ts)
sh3m = pd.Series(df["value"].astype(float).values, index=ts.tz_convert(None)).resample("ME").last()
sh3m.index = sh3m.index.to_period("M").to_timestamp("M")
sh3m = sh3m[~sh3m.index.duplicated(keep="last")]

# 倒置 z：值低 = 松 → z 取负号后「越正越松」
zPol = -rz(pol)
zRrr = -rz(rrr)
zM1 = rz(m1)
zM2 = rz(m2)
zSh = -rz(sh3m)

polLeg = pd.concat([zPol, zRrr], axis=1).mean(axis=1)  # 政策腿
traLeg = pd.concat([zM1, zM2, zSh], axis=1).mean(axis=1)  # 传导腿
allZ = pd.concat([zPol, zRrr, zM1, zM2, zSh], axis=1)
ease = allZ.mean(axis=1, skipna=True)
nAvail = allZ.notna().sum(axis=1)
ease = ease[nAvail >= 3]

sh = load("CN_SHCOMP")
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
shF = sh.shift(-12) / sh - 1

print()
print("=" * 72)
print("A. 货币宽松指数体制（5 腿滚动 z，越正越松，2007+）")
print("=" * 72)
print(f"样本 n={len(ease)} 月（{ease.index.min().date()}→{ease.index.max().date()}）")
print(f"极值 [{ease.min():+.2f}（{ease.idxmin().date()}，最紧）, {ease.max():+.2f}（{ease.idxmax().date()}，最松）] | 当前 {ease.iloc[-1]:+.2f}")
print("年代均值:", " ".join(f"{y}:{g.mean():+.2f}" for y, g in ease.groupby(ease.index.year) if len(g) >= 10))
# 极松段
loose = (ease > 1).astype(int)
lg = ((loose != loose.shift())).cumsum()
print("极松段（>+1σ，连续 ≥3 月）：")
for g, seg in ease[ease > 1].groupby(lg[ease > 1]):
    if len(seg) >= 3:
        f = shF.loc[seg.index[-1]] if seg.index[-1] in shF.index else float("nan")
        print(f"  {seg.index.min().date()}→{seg.index.max().date()} n={len(seg)}: 段尾后 12 月上证 {f:+.1%}")

print()
print("=" * 72)
print("B. 分档 → 上证 12 月前瞻")
print("=" * 72)
bb = pd.concat([ease, shF], axis=1, keys=["e", "f"]).dropna()
print(f"可评 n={len(bb)}（{bb.index.min().date()}→{bb.index.max().date()}）")
for lab, m in (("极松 >+1σ", bb["e"] > 1), ("偏松 0~+1σ", (bb["e"] > 0) & (bb["e"] <= 1)),
               ("偏紧 -1~0σ", (bb["e"] > -1) & (bb["e"] <= 0)), ("极紧 <-1σ", bb["e"] <= -1)):
    if m.sum():
        print(f"  {lab:9s} n={m.sum():3d}: 上证 12 月 {bb.loc[m,'f'].median():+6.1%} | 正比例 {bb.loc[m,'f'].gt(0).mean():.0%}")
mid = bb.index[len(bb) // 2]
for lab, sub in (("前半", bb[bb.index < mid]), ("后半", bb[bb.index >= mid])):
    for name, m in (("+1σ 极松", sub["e"] > 1), ("-1σ 极紧", sub["e"] <= -1)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 上证 {sub.loc[m,'f'].median():+6.1%} | 正比例 {sub.loc[m,'f'].gt(0).mean():.0%}")
tight = bb[bb["e"] <= -1]
print(f"  极紧月分布: {tight.index.min().date()}→{tight.index.max().date()}（{'era 锁定' if (tight.index.max() - tight.index.min()).days < 365 * 5 else '跨 era'}）")
# 宽松钝化：分年代 极松前瞻
print("宽松钝化检验（极松 >+1σ 分年代）：")
for y0, y1, lab in ((2010, 2018, "2011–18"), (2018, 2100, "2018+")):
    sub = bb[(bb.index.year >= y0) & (bb.index.year < y1)]
    for name, m in (("极松", sub["e"] > 1), ("其余", sub["e"] <= 1)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 上证 {sub.loc[m,'f'].median():+6.1%} | 正比例 {sub.loc[m,'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("C. 政策腿 vs 传导腿")
print("=" * 72)
pl = pd.concat([polLeg, shF], axis=1, keys=["p", "f"]).dropna()
tl = pd.concat([traLeg, shF], axis=1, keys=["t", "f"]).dropna()
if (pl["p"] > 1).sum() >= 5:
    print(f"  政策腿极松（>+1σ）: n={(pl['p']>1).sum():3d}: 上证 {pl.loc[pl['p']>1,'f'].median():+6.1%}")
if (pl["p"] < -1).sum() >= 5:
    print(f"  政策腿极紧（<-1σ）: n={(pl['p']<-1).sum():3d}: 上证 {pl.loc[pl['p']<-1,'f'].median():+6.1%}")
if (tl["t"] > 1).sum() >= 5:
    print(f"  传导腿极松（>+1σ）: n={(tl['t']>1).sum():3d}: 上证 {tl.loc[tl['t']>1,'f'].median():+6.1%}")
if (tl["t"] < -1).sum() >= 5:
    print(f"  传导腿极紧（<-1σ）: n={(tl['t']<-1).sum():3d}: 上证 {tl.loc[tl['t']<-1,'f'].median():+6.1%}")
jj = pd.concat([polLeg, traLeg], axis=1, keys=["p", "t"]).dropna()
print(f"  政策腿 vs 传导腿同期 ρ={jj['p'].corr(jj['t'], method='spearman'):+.2f}；传导滞后政策最大相关月的领先数：")
best_l, best_r = 0, -2
for l in range(0, 13):
    r = jj["p"].corr(jj["t"].shift(-l), method="spearman")
    if r > best_r:
        best_r, best_l = r, l
print(f"    政策领先 {best_l} 月时 ρ={best_r:+.2f}")

print()
print("=" * 72)
print("D. 机制与元增益")
print("=" * 72)
# vs v66 heat 2×2（重建 heat）
comp6 = {"PMI": load("CN_PMI_MANUFACTURING") - 50, "IP": load("CN_IP_YOY"),
         "RET": load("CN_RETAIL_YOY"), "ELE": load("CN_ELECTRICITY_YOY"),
         "PPI": load("CN_PPI_YOY"), "EXP": load("CN_EXPORTS_YOY_USD")}
z6 = pd.DataFrame({k: rz(v) for k, v in comp6.items()})
heat = z6.mean(axis=1, skipna=True)
heat = heat[z6.notna().sum(axis=1) >= 4]
qq = pd.concat([heat, ease, shF], axis=1, keys=["h", "e", "f"]).dropna()
print("实体×货币 2×2（±0.5σ）→ 上证 12 月（宽松指数版）：")
for hh, hlab in ((True, "热"), (False, "冷")):
    for ee, elab in ((True, "松"), (False, "紧")):
        m = (qq["h"] > 0.5) if hh else (qq["h"] <= 0.5)
        m = m & ((qq["e"] > 0.5) if ee else (qq["e"] <= 0.5))
        if m.sum():
            print(f"  实体{hlab}·货币{elab}: n={m.sum():3d}: 上证 {qq.loc[m,'f'].median():+6.1%} | 正比例 {qq.loc[m,'f'].gt(0).mean():.0%}")
jm = pd.concat([zM1, shF], axis=1, keys=["x", "f"]).dropna()
if (jm["x"] < -1).sum() >= 5:
    print(f"  M1 z<-1（v27 低 M1 买点 z 版）: n={(jm['x']<-1).sum():3d}: 上证 {jm.loc[jm['x']<-1,'f'].median():+6.1%} | 正比例 {jm.loc[jm['x']<-1,'f'].gt(0).mean():.0%}")
cs = load("CN_CREDIT_SPREAD")
if len(cs) > 60:
    print(f"  宽松指数 vs 信用利差同期 ρ={ease.corr(cs, method='spearman'):+.2f}（v48：松→利差窄？）")

print()
print("=" * 72)
print("E. 当前画像（锚定 ease 末月，各腿对齐到同月）")
print("=" * 72)
last = ease.index[-1]
nv = int(allZ.loc[last].notna().sum())
print(f"最新（{last.date()}）：宽松指数 {ease.iloc[-1]:+.2f}σ（{nv} 腿在册）")
legs = {"政策利率": zPol, "RRR": zRrr, "M1": zM1, "M2": zM2, "SHIBOR3M": zSh}
lz = {k: v.reindex([last]).iloc[0] for k, v in legs.items()}
print("分腿 z:", " ".join(f"{k}:{z:+.2f}" for k, z in lz.items() if not pd.isna(z)))
print(f"政策腿 {polLeg.reindex([last]).iloc[0]:+.2f} | 传导腿 {traLeg.reindex([last]).iloc[0]:+.2f}（政策高传导低 = 央行已松·钱未到位）")
print(f"2026 各月指数: " + " ".join(f"{d.date()}:{v:+.2f}" for d, v in ease[ease.index.year == 2026].tail(6).items()))
print(f"全史分位（越松越高）: {(ease < ease.iloc[-1]).mean():.0%}")

print()
print("=" * 72)
print("F. 钝化机制探针：为什么 2018+ 放水失灵")
print("=" * 72)
for y0, y1, lab in ((2010, 2018, "2011–18"), (2018, 2100, "2018+")):
    jjj = jj[(jj.index.year >= y0) & (jj.index.year < y1)]
    if len(jjj) > 12:
        r = jjj["p"].corr(jjj["t"], method="spearman")
        print(f"  {lab}: 政策→传导同期 ρ={r:+.2f}（n={len(jjj)}）")
hl = pd.concat([heat, ease], axis=1, keys=["h", "e"]).dropna()
for y0, y1, lab in ((2010, 2018, "2011–18"), (2018, 2100, "2018+")):
    sub = hl[(hl.index.year >= y0) & (hl.index.year < y1) & (hl["e"] > 1)]
    if len(sub):
        print(f"  {lab} 极松月实体温度: 均值 {sub['h'].mean():+.2f}σ（n={len(sub)}）")
pe = load("CN_SHCOMP_PE")
pePct = pe / pe.rolling(120, min_periods=60).max()
hp = pd.concat([ease, pePct], axis=1, keys=["e", "p"]).dropna()
for y0, y1, lab in ((2010, 2018, "2011–18"), (2018, 2100, "2018+")):
    sub = hp[(hp.index.year >= y0) & (hp.index.year < y1) & (hp["e"] > 1)]
    if len(sub):
        print(f"  {lab} 极松月 PE 分位: 中位 {sub['p'].median():.0%}（n={len(sub)}）")

print()
print("=" * 72)
print("G. 条件检验：极松 × 估值（放水买点的真形态）")
print("=" * 72)
gg = pd.concat([ease, pePct, shF], axis=1, keys=["e", "p", "f"]).dropna()
print(f"可评 n={len(gg)}")
for lab, m in (("极松×低估值 PE<50%", (gg["e"] > 1) & (gg["p"] < 0.5)),
               ("极松×高估值 PE≥50%", (gg["e"] > 1) & (gg["p"] >= 0.5)),
               ("非极松×低估值", (gg["e"] <= 1) & (gg["p"] < 0.5)),
               ("非极松×高估值", (gg["e"] <= 1) & (gg["p"] >= 0.5))):
    if m.sum():
        print(f"  {lab:14s} n={m.sum():3d}: 上证 12 月 {gg.loc[m,'f'].median():+6.1%} | 正比例 {gg.loc[m,'f'].gt(0).mean():.0%}")
midg = gg.index[len(gg) // 2]
for lab, sub in (("前半", gg[gg.index < midg]), ("后半", gg[gg.index >= midg])):
    m = (sub["e"] > 1) & (sub["p"] < 0.5)
    if m.sum():
        print(f"  {lab} 极松×低估值: n={m.sum():3d}: 上证 {sub.loc[m,'f'].median():+6.1%} | 正比例 {sub.loc[m,'f'].gt(0).mean():.0%}")
    m2 = (sub["e"] > 1) & (sub["p"] >= 0.5)
    if m2.sum():
        print(f"  {lab} 极松×高估值: n={m2.sum():3d}: 上证 {sub.loc[m2,'f'].median():+6.1%} | 正比例 {sub.loc[m2,'f'].gt(0).mean():.0%}")
