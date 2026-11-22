"""检验 94：政策利率族——FEDFUNDS 水平×周期×实际利率（零新数据）。

FEDFUNDS（有效联邦基金利率 1954-07+ 868 月 72 年，DFF 日频同源）——政策
利率本体首次直检（v85 只做了曲线形状=利差，v2/15.6 只做了实际利率衰退
腿一角）。理论位：Fed 的手 × 政府的手（v83 财政）× 银行的手（v88 信贷）
= 政策三手；与 v92 估值（低利率抬估值 ρ−0.59）、v89 通胀（Fed 不盯通胀
第三证）对接。
A. 体制：政策利率年代中枢 + 加息/降息周期盘点（72 年轮数）。
B. 主检（引擎候选）：利率水平带 → 标普 12 月前瞻 + 半样本（可评窗
   2004+，受标普序列起点限制；世纪腿用 CPI/USREC 补）。
C. 实际利率腿（Friedman）：r = FF−CPI 同比 → 此后 12 月 CPI（高实际
   利率压通胀的世纪检验）+ → 标普（2004+）。
D. 周期腿（Fed put）：首次降息后 12 月标普、末次加息后 12 月——2004+
   事件级小样本诚实处理。
E. 机制：期限溢价（GS10−FF）72 年史；FF vs CPI（泰勒落后）；规则残差
   FF−(CPI+2) 年代分布（Fed 相对中性规则松紧）。
F. 当前画像：利率带 × 实际利率 × 规则残差 × 周期位置。

运行：backend/.venv/bin/python3 research/batteries/validate94.py
"""
import sqlite3
import warnings

import pandas as pd

warnings.filterwarnings("ignore")
DB = "/home/muller/git/marco/backend/dev.db"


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


ff = load("FEDFUNDS", how="last")             # 有效联邦基金利率（月，%）
cpi = load("CPIAUCSL", how="last")
gs10 = load("GS10")
spx = load("US_SPX", how="last")
rec = load("USREC", how="last").dropna()      # NBER 衰退 dummy
spxF12 = spx.shift(-12) / spx - 1
cpi12 = (cpi / cpi.shift(12) - 1) * 100
rReal = (ff - cpi12).dropna()                  # 实际政策利率（Friedman 口径）
tp = (gs10 - ff).dropna()                      # 期限溢价
taylorDev = (ff - (cpi12 + 2)).dropna()        # 规则残差：FF − (CPI+2)

print()
print("=" * 72)
print("A. 体制：年代中枢 + 加息/降息周期盘点（72 年）")
print("=" * 72)
print(f"FEDFUNDS n={len(ff)}（{ff.index.min().date()}→{ff.index.max().date()}）；当前 {ff.iloc[-1]:.2f}% | "
      f"极值 [{ff.min():.2f}（{ff.idxmin().date()}）, {ff.max():.2f}（{ff.idxmax().date()}）]")
print("政策利率年代中枢:", " ".join(
    f"{y}s:{ff[(ff.index.year >= y) & (ff.index.year < y + 10)].mean():4.1f}"
    for y in range(1950, 2026, 10) if len(ff[(ff.index.year >= y) & (ff.index.year < y + 10)])))
d = ff.diff()
# 周期定义：方向连续同号（|Δ|累计 >25bp 视为真周期）段
cuts = [0]
for i in range(1, len(d)):
    if (d.iloc[i] > 0) != (d.iloc[i - 1] > 0) and d.iloc[i - 1] != 0:
        cuts.append(i)
cuts.append(len(d))
hike, cut = [], []
for a, b in zip(cuts[:-1], cuts[1:]):
    seg = d.iloc[a:b]
    if len(seg) < 3 or abs(seg.sum()) < 0.75:
        continue
    (hike if seg.sum() > 0 else cut).append((seg.index[0], seg.sum()))
print(f"加息段 {len(hike)} 轮（累计 ≥75bp、≥3 月）| 降息段 {len(cut)} 轮")
print(f"  降息轮起点（72 年）: {[t.strftime('%Y-%m') for t, _ in cut]}")

print()
print("=" * 72)
print("B. 主检（引擎候选）：利率水平带 → 标普 12 月 + 半样本（可评窗 2004+）")
print("=" * 72)
ffM = ff.reindex(spx.index, method="ffill")
jb = pd.concat([ffM, spxF12], axis=1, keys=["v", "f"]).dropna()
print(f"可评 n={len(jb)}（{jb.index.min().date()}→{jb.index.max().date()}）")
for lab, m in (("0~0.5 零利率", (jb["v"] >= 0) & (jb["v"] < 0.5)), ("0.5~3 低", (jb["v"] >= 0.5) & (jb["v"] < 3)),
               ("3~5 中", (jb["v"] >= 3) & (jb["v"] < 5)), ("5~8 高", (jb["v"] >= 5) & (jb["v"] < 8))):
    if m.sum():
        print(f"  {lab:10s} n={m.sum():3d}: 标普 12 月 {jb.loc[m, 'f'].median():+6.1%} | 正比例 {jb.loc[m, 'f'].gt(0).mean():.0%}")
mid = jb.index[len(jb) // 2]
for lab, sub in (("前半", jb[jb.index < mid]), ("后半", jb[jb.index >= mid])):
    for name, m in (("零利率", sub["v"] < 0.5), ("≥3", sub["v"] >= 3)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 标普 {sub.loc[m, 'f'].median():+6.1%}/{sub.loc[m, 'f'].gt(0).mean():.0%}")
# 世纪腿：利率带 vs NBER 衰退概率（72 年）
jrec = pd.concat([ff, rec.reindex(ff.index, method="ffill")], axis=1, keys=["v", "r"]).dropna()
print(f"世纪腿（vs NBER 衰退，n={len(jrec)}）")
for lab, m in (("<3%", jrec["v"] < 3), ("3~5", (jrec["v"] >= 3) & (jrec["v"] < 5)), (">5%", jrec["v"] >= 5)):
    if m.sum():
        print(f"  {lab:4s} n={m.sum():3d}: 衰退月占比 {jrec.loc[m, 'r'].mean():.0%}")

print()
print("=" * 72)
print("C. 实际利率腿（Friedman）：r = FF−CPI → 此后 12 月 CPI + 标普")
print("=" * 72)
jr = pd.concat([rReal, cpi12.shift(-12)], axis=1, keys=["v", "f"]).dropna()
print(f"实际利率 n={len(jr)}（{jr.index.min().date()}→{jr.index.max().date()}）；当前 r={rReal.iloc[-1]:+.1f}%")
for lab, m in (("<−2 深负压抑", jr["v"] < -2), ("−2~0", (jr["v"] >= -2) & (jr["v"] < 0)),
               ("0~2", (jr["v"] >= 0) & (jr["v"] < 2)), (">2 限制性", jr["v"] >= 2)):
    if m.sum():
        print(f"  {lab:10s} n={m.sum():3d}: 此后 12 月 CPI {jr.loc[m, 'f'].median():+5.1f}%")
js = pd.concat([rReal.reindex(spx.index, method="ffill"), spxF12], axis=1, keys=["v", "f"]).dropna()
for lab, m in (("r<0", js["v"] < 0), ("0~2", (js["v"] >= 0) & (js["v"] < 2)), (">2", js["v"] >= 2)):
    if m.sum():
        print(f"  标普腿 {lab:4s} n={m.sum():3d}: 12 月 {js.loc[m, 'f'].median():+6.1%}/{js.loc[m, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("D. 周期腿（Fed put）：首降后 / 加息起点后 12 月标普（2004+ 事件级）")
print("=" * 72)
spCut = [t for t, _ in cut if t >= spx.index.min()]
spHike = [t for t, _ in hike if t >= spx.index.min()]
print(f"可评降息轮（2004+）: {[t.strftime('%Y-%m') for t in spCut]}")
for t in spCut:
    k = spx.index.get_indexer([t], method="ffill")[0]
    if k + 12 < len(spx):
        print(f"  首降 {t.strftime('%Y-%m')}：12 月标普 {(spx.iloc[k + 12] / spx.iloc[k] - 1):+6.1%}")
print(f"可评加息轮（2004+）: {[t.strftime('%Y-%m') for t in spHike]}")
for t in spHike:
    k = spx.index.get_indexer([t], method="ffill")[0]
    if k + 12 < len(spx):
        print(f"  加息段起点 {t.strftime('%Y-%m')}：其后 12 月标普 {(spx.iloc[min(k + 12, len(spx) - 1)] / spx.iloc[k] - 1):+6.1%}")

print()
print("=" * 72)
print("E. 机制：期限溢价 72 年 + 泰勒落后 + 规则残差")
print("=" * 72)
print(f"期限溢价（GS10−FF）n={len(tp)}；当前 {tp.iloc[-1]:+.2f}pp | "
      f"范围 [{tp.min():+.2f}（{tp.idxmin().date()}）, {tp.max():+.2f}（{tp.idxmax().date()}）]")
print("期限溢价年代:", " ".join(
    f"{y}s:{tp[(tp.index.year >= y) & (tp.index.year < y + 10)].mean():+4.1f}"
    for y in range(1950, 2026, 10) if len(tp[(tp.index.year >= y) & (tp.index.year < y + 10)])))
jtc = pd.concat([ff, cpi12], axis=1).dropna()
print(f"FF vs CPI 同期 ρ={jtc.iloc[:, 0].corr(jtc.iloc[:, 1]):+.2f}（n={len(jtc)}，泰勒跟随?）")
print(f"规则残差 FF−(CPI+2)：当前 {taylorDev.iloc[-1]:+.1f}pp | "
      f"范围 [{taylorDev.min():+.1f}（{taylorDev.idxmin().date()}）, {taylorDev.max():+.1f}（{taylorDev.idxmax().date()}）]")
for lab, m in (("残差<−2（松）", taylorDev < -2), ("±2", taylorDev.abs() <= 2), (">2（紧）", taylorDev > 2)):
    if m.sum():
        rr = rec.reindex(taylorDev.index, method="ffill")[m]
        print(f"  {lab:12s} n={m.sum():3d}: 衰退月占比 {rr.mean():.0%}")

print()
print("=" * 72)
print("F. 当前画像")
print("=" * 72)
inCut = any(t <= ff.index[-1] and ff.index[-1] - t < pd.Timedelta(days=800) for t, _ in cut)
inHike = any(t <= ff.index[-1] and ff.index[-1] - t < pd.Timedelta(days=800) for t, _ in hike)
print(f"当前 FF {ff.iloc[-1]:.2f}%（{ff.index[-1].date()}）× 实际利率 {rReal.iloc[-1]:+.1f}% × 规则残差 {taylorDev.iloc[-1]:+.1f}pp × "
      f"期限溢价 {tp.iloc[-1]:+.2f}pp × 近 12 月 Δ {(ff.iloc[-1] - ff.iloc[-13]):+.2f}pp（{'降息周期中' if inCut else '加息周期中' if inHike else '平台'}）")
