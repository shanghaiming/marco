"""检验 38：铜金比——增长/恐慌晴雨表（IMF PCPS 1992-01 起 418 月）。

铜=增长（工业需求）、金=恐慌（避险），铜金比 = 全球增长预期/风险厌恶
的赛跑。零新源（backfill38 已拉全史）。
A. 铜金比水平（滚动 60 月分位）→ 上证/SPX 12 月前瞻。
B. 铜金比动量（3 月变化）→ 前瞻（增长加速 vs 恐慌升温）。
C. 铜金比极值事件（>80% / <20% 分位）→ 中美股市/金价前瞻。
D. 铜价、金价各自单独 → 前瞻（拆解：是比值还是单腿在起作用）。
E. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate38.py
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
    s = pd.Series(df["value"].astype(float).values,
                  index=pd.to_datetime(df["timestamp"], utc=True).dt.tz_convert(None))
    return s[~s.index.duplicated(keep="last")]


cu = load("IMF_COPPER")
cu.index = cu.index.to_period("M").to_timestamp("M")  # IMF 月戳为月初，归一到月末与日频对齐
au = load("IMF_GOLD")
au.index = au.index.to_period("M").to_timestamp("M")
ratio = (cu / au).dropna()
sh = load("CN_SHCOMP").resample("ME").last()
spx = load("US_SPX").resample("ME").last()

ratio_pct = ratio.rolling(60, min_periods=60).apply(
    lambda x: float((x[:-1] < x[-1]).mean()), raw=True)
sh12 = (sh.shift(-12) / sh - 1).reindex(ratio.index)
spx12 = (spx.shift(-12) / spx - 1).reindex(ratio.index)
au12 = (au.shift(-12) / au - 1).reindex(ratio.index)

print("=" * 72)
print(f"A. 铜金比滚动 60 月分位 → 上证/SPX 12 月前瞻（n={len(ratio)} 月，1992 起）")
print("=" * 72)
bb = pd.concat([ratio_pct, sh12, spx12], axis=1, keys=["p", "sh12", "spx12"]).dropna()
print(f"可评样本 n={len(bb)}（{bb.index.min().date()}→{bb.index.max().date()}）")
for name, m in (("铜金比极高 >80%（增长强/恐慌低）", bb["p"] > 0.8),
                ("中间", (bb["p"] >= 0.2) & (bb["p"] <= 0.8)),
                ("铜金比极低 <20%（恐慌压倒增长）", bb["p"] < 0.2)):
    if m.sum():
        print(f"  {name:20s} n={m.sum():3d}: 上证 {bb.loc[m, 'sh12'].median():+6.1%} | "
              f"SPX {bb.loc[m, 'spx12'].median():+6.1%}")
for col, lab in (("sh12", "上证"), ("spx12", "SPX")):
    print(f"ρ(铜金比分位, {lab} 12 月) = {bb['p'].corr(bb[col], method='spearman'):+.2f}")

print()
print("=" * 72)
print("B. 铜金比动量（3 月变化分位）→ 前瞻")
print("=" * 72)
mom3 = ratio.diff(3)
mom_pct = mom3.rolling(60, min_periods=60).apply(lambda x: float((x[:-1] < x[-1]).mean()), raw=True)
cc = pd.concat([mom_pct, sh12, spx12], axis=1, keys=["m", "sh12", "spx12"]).dropna()
for name, m in (("动量极强 >80%", cc["m"] > 0.8), ("动量极弱 <20%", cc["m"] < 0.2)):
    if m.sum():
        print(f"  {name}: n={m.sum():3d}: 上证 {cc.loc[m, 'sh12'].median():+6.1%} | SPX {cc.loc[m, 'spx12'].median():+6.1%}")
for col, lab in (("sh12", "上证"), ("spx12", "SPX")):
    print(f"ρ(铜金比 3 月动量分位, {lab} 12 月) = {cc['m'].corr(cc[col], method='spearman'):+.2f}")

print()
print("=" * 72)
print("C. 极值事件 → 金价前瞻（铜金比低 = 恐慌主导，金价续涨还是兑现？）")
print("=" * 72)
dd = pd.concat([ratio_pct, au12], axis=1, keys=["p", "au12"]).dropna()
for name, m in (("铜金比 <20%（恐慌期）", dd["p"] < 0.2), ("铜金比 >80%（增长期）", dd["p"] > 0.8)):
    if m.sum():
        print(f"  {name}: n={m.sum():3d}: 金价 12 月中位 {dd.loc[m, 'au12'].median():+6.1%}")
yrs = sorted(set(dd.index[dd["p"] < 0.2].year))
print(f"  恐慌期年份：{yrs}")

print()
print("=" * 72)
print("D. 拆解：铜、金单腿 → 上证前瞻（是比值还是原料本身）")
print("=" * 72)
for code, lab in ((cu, "铜价"), (au, "金价")):
    p = code.rolling(60, min_periods=60).apply(lambda x: float((x[:-1] < x[-1]).mean()), raw=True)
    ee = pd.concat([p, sh12.reindex(code.index)], axis=1, keys=["p", "sh12"]).dropna()
    hi, lo = ee["p"] > 0.8, ee["p"] < 0.2
    print(f"  {lab}: >80% 分位 n={hi.sum():3d} → 上证 {ee.loc[hi, 'sh12'].median():+6.1%} | "
          f"<20% 分位 n={lo.sum():3d} → {ee.loc[lo, 'sh12'].median():+6.1%}")

print()
print("=" * 72)
print("E. 当前画像")
print("=" * 72)
cur = ratio.iloc[-1]
print(f"最新（{ratio.index[-1].date()}）：铜 {cu.iloc[-1]:.0f} / 金 {au.iloc[-1]:.0f} = 铜金比 {cur:.4f}"
      f"（滚动 60 月分位 {ratio_pct.iloc[-1]:.0%}）")
hist_lo = ratio.idxmin()
print(f"历史最低 {ratio.min():.4f}（{hist_lo.date()}）| 最高 {ratio.max():.4f}（{ratio.idxmax().date()}）")
print(f"铜 12 月 {(cu.iloc[-1]/cu.iloc[-13]-1):+.1%} vs 金 12 月 {(au.iloc[-1]/au.iloc[-13]-1):+.1%}"
      f"（比值 12 月 {(cur/ratio.iloc[-13]-1):+.1%}）")
