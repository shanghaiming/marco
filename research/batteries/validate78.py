"""检验 78：美国流动性三件套——净流动性 = WALCL − TGA − RRP（零新数据）。

WALCL（联储总资产，周频 2002-12+ 1249 行）、RRP（隔夜逆回购，
同覆盖）、TGA（财政部一般账户，1986+ 但 2002-12 后才与周频对
齐）在库未做主族。v30 做了中国央行表（扩表≠宽松），本族是美
国版：净流动性 = 联储放水 − 财政吸水 − 货基抽水，是 2020 时代
风险资产的核心数量叙事（QE/QT）。
A. 体制：三序列当前与峰谷；净流动性构造、年代、episode
   （QE1/QE2/QE3/缩表 2017-19/QE 疫情/QT 2022+）。
B. 净流动性 12 月变动 → 标普 12 月前瞻（2004+）+ 半样本（扩
   表象 vs 缩表象）。
C. 水平分位（expanding 无前视）→ 前瞻。
D. 机制：净流动性 vs BANK_RESERVES（准备金镜像验证 = 银行
   体系水位）；RRP 单项叙事（2022 峰 2.55T → 归零 = QT 缓冲
   垫耗尽）；vs 金融条件 ANFCI（数量面与价格面，v75 轴）。
E. episode 解剖：缩表段的股市表现（2018-19、2022+）。
F. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate78.py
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


walcl = load("WALCL", how="last").dropna() / 1e6   # 万亿
rrp = load("RRP", how="last").dropna() / 1e6
tga = load("TGA", how="last").dropna() / 1e6
reserves = load("BANK_RESERVES", how="last").dropna() / 1e6
anfci = load("ANFCI")
spx = load("US_SPX", how="last")

j = pd.concat([walcl, rrp, tga], axis=1, keys=["w", "r", "t"]).dropna()
net = (j["w"] - j["t"] - j["r"]).dropna()          # 净流动性
spxF12 = spx.shift(-12) / spx - 1
net12 = net.diff(12)

print()
print("=" * 72)
print("A. 体制与 episode（2002-12+ 周频月末）")
print("=" * 72)
print(f"共样本 n={len(j)} 月（{j.index.min().date()}→{j.index.max().date()}）")
print(f"当前：WALCL {j['w'].iloc[-1]:.2f}T（峰 {j['w'].max():.2f}T {j['w'].idxmax().date()}）"
      f" | TGA {j['t'].iloc[-1]:.2f}T（峰 {j['t'].max():.2f}T {j['t'].idxmax().date()}）"
      f" | RRP {j['r'].iloc[-1]:.2f}T（峰 {j['r'].max():.2f}T {j['r'].idxmax().date()}）")
print(f"净流动性当前 {net.iloc[-1]:.2f}T | 峰 {net.max():.2f}T（{net.idxmax().date()}）| 谷 {net.min():.2f}T（{net.idxmin().date()}）")
print("年代均值（净流动性）:", " ".join(f"{y}s:{net[(net.index.year >= y) & (net.index.year < y + 10)].mean():.2f}T"
                                        for y in range(2002, 2026, 10)))
# 扩表/缩表段（净流动性 12 月 Δ >0.3T / <-0.3T 连续 ≥3 月）
dl = (net12 > 0.3).astype(int)
dg = (dl != dl.shift()).cumsum()
for lab, mask in (("放水段 Δ12>+0.3T", net12 > 0.3), ("收水段 Δ12<−0.3T", net12 < -0.3)):
    mm = mask.astype(int)
    g = (mm != mm.shift()).cumsum()
    segs = [g2 for _, g2 in net[mm == 1].groupby(g[mm == 1]) if len(g2) >= 3]
    print(f"{lab} {len(segs)} 段: " + "; ".join(f"{g2.index.min().date()}→{g2.index.max().date()}" for g2 in segs))

print()
print("=" * 72)
print("B. 净流动性 12 月变动 → 标普 12 月前瞻（2004+）")
print("=" * 72)
bb = pd.concat([net12, spxF12], axis=1, keys=["d", "f"]).dropna()
print(f"可评 n={len(bb)}（{bb.index.min().date()}→{bb.index.max().date()}）")
for lab, m in (("放水 >+0.3T", bb["d"] > 0.3), ("缓注 0~0.3", (bb["d"] > 0) & (bb["d"] <= 0.3)),
               ("缓收 −0.3~0", (bb["d"] > -0.3) & (bb["d"] <= 0)), ("收水 <−0.3T", bb["d"] <= -0.3)):
    if m.sum():
        print(f"  {lab:11s} n={m.sum():3d}: 标普 12 月 {bb.loc[m,'f'].median():+6.1%} | 正比例 {bb.loc[m,'f'].gt(0).mean():.0%}")
mid = bb.index[len(bb) // 2]
for lab, sub in (("前半", bb[bb.index < mid]), ("后半", bb[bb.index >= mid])):
    for name, m in (("放水", sub["d"] > 0.3), ("收水", sub["d"] <= -0.3)):
        if m.sum():
            print(f"  {lab} {name}: n={m.sum():3d}: 标普 {sub.loc[m,'f'].median():+6.1%}/{sub.loc[m,'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("C. 净流动性水平分位（expanding 无前视）→ 前瞻")
print("=" * 72)
expPct = net.expanding(min_periods=36).apply(lambda x: (x <= x.iloc[-1]).mean(), raw=False)
cc = pd.concat([expPct, spxF12], axis=1, keys=["p", "f"]).dropna()
for lab, m in (("极高 >80%", cc["p"] > 0.8), ("偏高 60-80%", (cc["p"] > 0.6) & (cc["p"] <= 0.8)),
               ("偏低 20-40%", (cc["p"] > 0.2) & (cc["p"] <= 0.4)), ("极低 <20%", cc["p"] <= 0.2)):
    if m.sum():
        print(f"  {lab:9s} n={m.sum():3d}: 标普 {cc.loc[m,'f'].median():+6.1%}/{cc.loc[m,'f'].gt(0).mean():.0%}")
midc = cc.index[len(cc) // 2]
for lab, sub in (("前半", cc[cc.index < midc]), ("后半", cc[cc.index >= midc])):
    m = sub["p"] <= 0.2
    if m.sum():
        print(f"  {lab} 极低: n={m.sum():3d}: 标普 {sub.loc[m,'f'].median():+6.1%}/{sub.loc[m,'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("D. 机制")
print("=" * 72)
jr = pd.concat([net, reserves], axis=1).dropna()
print(f"  净流动性 vs 银行准备金 ρ={jr.iloc[:,0].corr(jr.iloc[:,1], method='spearman'):+.2f}（n={len(jr)}，镜像验证）")
ja = pd.concat([net12, anfci], axis=1).dropna()
print(f"  净流动性 12 月 Δ vs 金融条件 ρ={ja.iloc[:,0].corr(ja.iloc[:,1], method='spearman'):+.2f}（数量面×价格面，v75 轴）")
jp = pd.concat([net12, spx], axis=1).dropna()
print(f"  净流动性 Δ vs 标普同期 ρ={jp.iloc[:,0].corr(jp.iloc[:,1], method='spearman'):+.2f}（同期共流）")
rrp12 = j["r"].diff(12)
jrr = pd.concat([rrp12, spxF12], axis=1, keys=["r", "f"]).dropna()
for lab, m in (("RRP 大降 <-0.5T", jrr["r"] < -0.5), ("RRP 大升 >+0.5T", jrr["r"] > 0.5)):
    if m.sum():
        print(f"  {lab}: n={m.sum():3d}: 标普 12 月 {jrr.loc[m,'f'].median():+6.1%}/{jrr.loc[m,'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("E. 收水段 episode 解剖")
print("=" * 72)
mm = (net12 < -0.3).astype(int)
g = (mm != mm.shift()).cumsum()
segs = [g2 for _, g2 in net[mm == 1].groupby(g[mm == 1]) if len(g2) >= 3]
for g2 in segs:
    nxt = spx[spx.index > g2.index[-1]]
    r12 = (nxt.iloc[11] / spx.asof(g2.index[-1]) - 1) if len(nxt) >= 12 else None
    dr = net.asof(g2.index[-1] + pd.DateOffset(months=12)) - net.asof(g2.index[-1]) \
        if net.asof(g2.index[-1] + pd.DateOffset(months=12)) is not None else None
    tail = f" → 段尾后 12 月标普 {r12:+.1%}、净流动性继续 {'+' if (dr or 0) >= 0 else ''}{dr:.2f}T" if r12 is not None and dr is not None else ""
    print(f"  {g2.index.min().date()}→{g2.index[-1].date()} n={len(g2)}（净流动性 {g2.iloc[0]:.2f}→{g2.iloc[-1]:.2f}T）{tail}")

print()
print("=" * 72)
print("F. 当前画像")
print("=" * 72)
print(f"WALCL {j['w'].iloc[-1]:.2f}T（2022 峰 8.97T，QT −{8.97 - j['w'].iloc[-1]:.1f}T）"
      f" | TGA {j['t'].iloc[-1]:.2f}T | RRP {j['r'].iloc[-1]:.2f}T → 净流动性 {net.iloc[-1]:.2f}T"
      f"（expanding {expPct.iloc[-1]:.0%} 分位，12 月 Δ {net12.iloc[-1]:+.2f}T）")
print(f"对照：银行准备金 {reserves.iloc[-1]:.2f}T、标普 12 月已实现 {(spx.iloc[-1] / spx.iloc[-13] - 1):+.1%}")
