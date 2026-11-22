"""检验 100：复合共振族——百族收官：八旗标共振计数×前瞻（零新数据）。

把已各自检验过的家族阈值旗标组装成两台共振计（百族里程碑收官作）：
危险共振 D（过热/透支方向）：
  D1 油毒带（v95）：WTI 12 月 > +20%
  D2 IP 过热（v98）：INDPRO 12 月 ≥ +5%
  D3 家庭信贷热（v99）：CONSUMER_CREDIT 12 月 > +8%
  D4 储蓄透支（v99）：PSAVERT < 3%
买点共振 P（反向恐慌族合唱，v36/v95/v96/v97/v98/v99 六员）：
  P1 VIX 恐慌（v36）：VIX > 40
  P2 利差危机（v97）：BAA−AAA > 2.5pp
  P3 油崩（v95）：WTI 12 月 < −20%
  P4 实体深收缩（v98）：INDPRO 12 月 < −5%
问题：旗标共振（多旗同月齐亮）是否比单旗更强？计数本身有信息量吗？
A. 旗标定义+命中率+计数分布+旗间相关（是不是同一个因子）。
B. 危险共振计数 → 市值 4 季前瞻 + 入衰退概率（仅扩张月）。
C. 买点共振计数 → 市值 4 季 + 标普 12 月 + 半样本。
D. 实验场：danger≥2 与 panic≥2 的历史片段清单。
E. 大诚实否定：共振 vs 最强单旗的边际价值。
F. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate100.py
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


wti12 = (lambda s: (s / s.shift(12) - 1) * 100)(load("WTI"))
ip12 = (lambda s: (s / s.shift(12) - 1) * 100)(load("INDPRO"))
cc12 = (lambda s: (s / s.shift(12) - 1) * 100)(load("CONSUMER_CREDIT"))
ps = load("PSAVERT")
vix = load("VIX")
qs = (load("BAA_YIELD") - load("AAA_YIELD")).dropna()
rec = load("USREC")
emv = load("CORP_EQUITY_MV", how="QE")
spx = load("US_SPX")
emvF4 = emv.shift(-4) / emv - 1
spxF12 = spx.shift(-12) / spx - 1
fut12 = rec[::-1].rolling(12, min_periods=1).max()[::-1].shift(-1)

D = {"油毒 D1": wti12 > 20, "IP 过热 D2": ip12 >= 5, "信贷热 D3": cc12 > 8, "储蓄透支 D4": ps < 3}
P = {"VIX 恐慌 P1": vix > 40, "利差危机 P2": qs > 2.5, "油崩 P3": wti12 < -20, "深收缩 P4": ip12 < -5}

print()
print("=" * 72)
print("A. 旗标定义+命中率+计数分布+旗间相关")
print("=" * 72)
idxD = pd.concat([v for v in D.values()], axis=1).dropna().index
idxP = pd.concat([v for v in P.values()], axis=1).dropna().index
for k, v in D.items():
    m = v.reindex(idxD)
    print(f"  {k}：命中率 {m.mean():.1%}（{len(m)} 月，{m.index.min().date()}+）")
for k, v in P.items():
    m = v.reindex(idxP)
    print(f"  {k}：命中率 {m.mean():.1%}（{len(m)} 月，{m.index.min().date()}+）")
dCnt = pd.concat([v.reindex(idxD).astype(float) for v in D.values()], axis=1).sum(axis=1)
pCnt = pd.concat([v.reindex(idxP).astype(float) for v in P.values()], axis=1).sum(axis=1)
print(f"危险共振计数分布：{dict(dCnt.astype(int).value_counts().sort_index())}")
print(f"买点共振计数分布：{dict(pCnt.astype(int).value_counts().sort_index())}")
cd = pd.concat({k: v.reindex(idxD).astype(float) for k, v in D.items()}, axis=1)
cp = pd.concat({k: v.reindex(idxP).astype(float) for k, v in P.items()}, axis=1)
pairsD = [("油毒 D1", "IP 过热 D2"), ("油毒 D1", "信贷热 D3"), ("油毒 D1", "储蓄透支 D4"),
          ("IP 过热 D2", "信贷热 D3"), ("IP 过热 D2", "储蓄透支 D4"), ("信贷热 D3", "储蓄透支 D4")]
pairsP = [("VIX 恐慌 P1", "利差危机 P2"), ("VIX 恐慌 P1", "油崩 P3"), ("VIX 恐慌 P1", "深收缩 P4"),
          ("利差危机 P2", "油崩 P3"), ("利差危机 P2", "深收缩 P4"), ("油崩 P3", "深收缩 P4")]
print("危险旗间相关：", " ".join(f"{a.split()[0]}-{b.split()[0]} ρ{cd[a].corr(cd[b]):+.2f}" for a, b in pairsD))
print("买点旗间相关：", " ".join(f"{a.split()[0]}-{b.split()[0]} ρ{cp[a].corr(cp[b]):+.2f}" for a, b in pairsP))

print()
print("=" * 72)
print("B. 危险共振计数 → 市值 4 季前瞻 + 入衰退概率（仅扩张月）")
print("=" * 72)
qd = pd.concat([dCnt.resample("QE").last(), emvF4], axis=1, keys=["c", "f"]).dropna()
for lab, m in (("0 旗", qd["c"] == 0), ("1 旗", qd["c"] == 1), ("2 旗", qd["c"] == 2), ("3+ 旗", qd["c"] >= 3)):
    if m.sum():
        print(f"  危险 {lab:5s} n={m.sum():3d}: 市值 4 季 {qd.loc[m, 'f'].median():+6.1%} | 正比例 {qd.loc[m, 'f'].gt(0).mean():.0%}")
jd = pd.concat([dCnt, fut12, rec], axis=1, keys=["c", "r", "now"]).dropna()
jd = jd[jd["now"] == 0]
print(f"  仅扩张月 n={len(jd)}：基准入衰退概率 {jd['r'].mean():.0%}")
for lab, m in (("0 旗", jd["c"] == 0), ("1 旗", jd["c"] == 1), ("2 旗", jd["c"] == 2), ("3+ 旗", jd["c"] >= 3)):
    if m.sum():
        print(f"    危险 {lab:5s} n={m.sum():3d}: 入衰退概率 {jd.loc[m, 'r'].mean():.0%}")

print()
print("=" * 72)
print("C. 买点共振计数 → 市值 4 季 + 标普 12 月 + 半样本")
print("=" * 72)
qp = pd.concat([pCnt.resample("QE").last(), emvF4], axis=1, keys=["c", "f"]).dropna()
for lab, m in (("0 旗", qp["c"] == 0), ("1 旗", qp["c"] == 1), ("2 旗", qp["c"] == 2), ("3+ 旗", qp["c"] >= 3)):
    if m.sum():
        print(f"  买点 {lab:5s} n={m.sum():3d}: 市值 4 季 {qp.loc[m, 'f'].median():+6.1%} | 正比例 {qp.loc[m, 'f'].gt(0).mean():.0%}")
mp = pd.concat([pCnt, spxF12], axis=1, keys=["c", "f"]).dropna()
for lab, m in (("0 旗", mp["c"] == 0), ("1 旗", mp["c"] == 1), ("2+ 旗", mp["c"] >= 2)):
    if m.sum():
        print(f"  标普腿 {lab:5s} n={m.sum():3d}: 12 月 {mp.loc[m, 'f'].median():+6.1%}/{mp.loc[m, 'f'].gt(0).mean():.0%}")
mid = qp.index[len(qp) // 2]
for lab, sub in (("前半", qp[qp.index < mid]), ("后半", qp[qp.index >= mid])):
    for name, m in (("≥2 旗", sub["c"] >= 2), ("0 旗", sub["c"] == 0)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 市值 {sub.loc[m, 'f'].median():+6.1%}/{sub.loc[m, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("D. 实验场：danger≥2 与 panic≥2 的历史片段")
print("=" * 72)
d2 = dCnt[dCnt >= 2]
segs, s0 = [], None
for i in d2.index:
    if s0 is None or (i - s0[-1]).days > 100:
        segs.append([i, i])
        s0 = segs[-1]
        s0[-1] = i
    else:
        s0[-1] = i
segs = [(a, b) for a, b in segs if (b.year - a.year) * 12 + (b.month - a.month) >= 2]
print(f"  危险共振 ≥2 旗片段（≥3 月）：{len(segs)} 段")
for a, b in segs:
    k = emv.index.get_indexer([a], method="ffill")[0]
    f4 = emv.iloc[k + 4] / emv.iloc[k] - 1 if k + 4 < len(emv) else float("nan")
    print(f"    {a.date()}→{b.date()}：此后 4 季市值 {f4:+.1%}")
p2 = pCnt[pCnt >= 2]
segsP, s0 = [], None
for i in p2.index:
    if s0 is None or (i - s0[-1]).days > 100:
        segsP.append([i, i])
        s0 = segsP[-1]
        s0[-1] = i
    else:
        s0[-1] = i
segsP = [(a, b) for a, b in segsP if (b.year - a.year) * 12 + (b.month - a.month) >= 2]
print(f"  买点共振 ≥2 旗片段（≥3 月）：{len(segsP)} 段")
for a, b in segsP:
    k = emv.index.get_indexer([a], method="ffill")[0]
    f4 = emv.iloc[k + 4] / emv.iloc[k] - 1 if k + 4 < len(emv) else float("nan")
    print(f"    {a.date()}→{b.date()}：此后 4 季市值 {f4:+.1%}")

print()
print("=" * 72)
print("E. 大诚实否定：共振 vs 最强单旗的边际价值")
print("=" * 72)
qall = pd.concat([pCnt.resample("QE").last(), emvF4] + [v.reindex(idxP).resample("QE").last().astype(float) for v in P.values()],
                 axis=1, keys=["c", "f"] + list(P.keys())).dropna()
best = None
for k in P.keys():
    m = qall[k] == 1
    if m.sum():
        r = qall.loc[m, "f"].median()
        if best is None or r > best[1]:
            best = (k, r, m.sum(), qall.loc[m, "f"].gt(0).mean())
print(f"  最强单旗（市值 4 季中位最高）：{best[0]} → {best[1]:+.1%}/{best[3]:.0%}（n={best[2]}）")
m2 = qall["c"] >= 2
print(f"  共振 ≥2 旗：{qall.loc[m2, 'f'].median():+.1%}/{qall.loc[m2, 'f'].gt(0).mean():.0%}（n={m2.sum()}）"
      f" vs 最强单旗差 {qall.loc[m2, 'f'].median() - best[1]:+.1%}")
mall = qall["c"] >= 1
print(f"  ≥1 旗合计：{qall.loc[mall, 'f'].median():+.1%}/{qall.loc[mall, 'f'].gt(0).mean():.0%}（n={mall.sum()}）——计数合并是否抹平单旗差距")
md = pd.concat([dCnt.resample("QE").last(), emvF4] + [v.reindex(idxD).resample("QE").last().astype(float) for v in D.values()],
               axis=1, keys=["c", "f"] + list(D.keys())).dropna()
worst = None
for k in D.keys():
    m = md[k] == 1
    if m.sum():
        r = md.loc[m, "f"].median()
        if worst is None or r < worst[1]:
            worst = (k, r, m.sum(), md.loc[m, "f"].gt(0).mean())
print(f"  危险侧最强单旗（市值 4 季中位最低）：{worst[0]} → {worst[1]:+.1%}/{worst[3]:.0%}（n={worst[2]}）")
m2d = md["c"] >= 2
print(f"  危险共振 ≥2 旗：{md.loc[m2d, 'f'].median():+.1%}/{md.loc[m2d, 'f'].gt(0).mean():.0%}（n={m2d.sum()}）"
      f" vs 最强单旗差 {md.loc[m2d, 'f'].median() - worst[1]:+.1%}")

print()
print("=" * 72)
print("F. 当前画像")
print("=" * 72)
cur = {"油毒（WTI 12M >+20%）": (wti12.iloc[-1], wti12.iloc[-1] > 20), "IP 过热（≥+5%）": (ip12.iloc[-1], ip12.iloc[-1] >= 5),
       "信贷热（>+8%）": (cc12.iloc[-1], cc12.iloc[-1] > 8), "储蓄透支（<3%）": (ps.iloc[-1], ps.iloc[-1] < 3)}
for k, (v, on) in cur.items():
    print(f"  {k}：{v:+.1f} → {'亮' if on else '灭'}")
curP = {"VIX 恐慌（>40）": (vix.iloc[-1], vix.iloc[-1] > 40), "利差危机（>2.5pp）": (qs.iloc[-1], qs.iloc[-1] > 2.5),
        "油崩（<−20%）": (wti12.iloc[-1], wti12.iloc[-1] < -20), "深收缩（<−5%）": (ip12.iloc[-1], ip12.iloc[-1] < -5)}
for k, (v, on) in curP.items():
    print(f"  {k}：{v:+.1f} → {'亮' if on else '灭'}")
print(f"当前：危险共振 {sum(1 for _, on in cur.values() if on)}/4 亮 × 买点共振 {sum(1 for _, on in curP.values() if on)}/4 亮")
