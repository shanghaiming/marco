"""检验 44：中国官方 PMI 体制——荣枯线的水平/动量与制造业/非制造业分工。

零新数据源：CN_PMI_MANUFACTURING（2008-01+）/ CN_PMI_NON_MANUFACTURING
（2007-02+），均已库内至 2026-10。民间信念：PMI >50 荣枯线定方向。
v28 PPI 先例（水平无效动量有效）在此检验 PMI 版本是否同样成立。
A. 制造业 PMI 荣枯线体制（<49 / 49-50 / 50-51 / >51）→ 上证 3/6/12 月前瞻。
B. PMI 动量（3 月变化）→ 上证前瞻（水平 vs 动量之争）。
C. 非制造业 PMI 体制 → 上证前瞻（服务业占比八成的中国叙事是否成立）。
D. 同期相关 + 半样本稳健性。
E. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate44.py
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


pmi = load("CN_PMI_MANUFACTURING")
pmi.index = pmi.index.to_period("M").to_timestamp("M")  # 月初戳归一到月末与日频对齐（v38 教训）
npmi = load("CN_PMI_NON_MANUFACTURING")
npmi.index = npmi.index.to_period("M").to_timestamp("M")
sh = load("CN_SHCOMP").resample("ME").last().reindex(pmi.index).dropna()
pmi = pmi.reindex(sh.index)
npmi = npmi.reindex(sh.index)

sh3 = sh.shift(-3) / sh - 1
sh6 = sh.shift(-6) / sh - 1
sh12 = sh.shift(-12) / sh - 1

print("=" * 72)
print("A. 制造业 PMI 荣枯线体制 → 上证前瞻（2008+）")
print("=" * 72)
print(f"样本 n={len(pmi.dropna())} 月（{pmi.dropna().index.min().date()}→{pmi.dropna().index.max().date()}）")
bb = pd.concat([pmi, sh3, sh6, sh12], axis=1, keys=["p", "sh3", "sh6", "sh12"]).dropna()
for name, m in (("深度收缩 <49", bb["p"] < 49),
                ("弱收缩 49-50", (bb["p"] >= 49) & (bb["p"] < 50)),
                ("弱扩张 50-51", (bb["p"] >= 50) & (bb["p"] < 51)),
                ("强扩张 >51", bb["p"] >= 51)):
    if m.sum():
        print(f"  {name:12s} n={m.sum():3d}: 3 月 {bb.loc[m, 'sh3'].median():+6.1%} / "
              f"6 月 {bb.loc[m, 'sh6'].median():+6.1%} / 12 月 {bb.loc[m, 'sh12'].median():+6.1%}")
print(f"PMI 水平 vs 上证 12 月前瞻 Spearman ρ={bb['p'].corr(bb['sh12'], method='spearman'):+.2f}")

print()
print("=" * 72)
print("B. PMI 动量（3 月变化）→ 上证前瞻（水平 vs 动量之争）")
print("=" * 72)
mom3 = pmi.diff(3)
cc = pd.concat([mom3, sh3, sh6, sh12], axis=1, keys=["m", "sh3", "sh6", "sh12"]).dropna()
for name, m in (("动量急落 <-0.5", cc["m"] < -0.5),
                ("中间", (cc["m"] >= -0.5) & (cc["m"] <= 0.5)),
                ("动量急升 >+0.5", cc["m"] > 0.5)):
    if m.sum():
        print(f"  {name:14s} n={m.sum():3d}: 3 月 {cc.loc[m, 'sh3'].median():+6.1%} / "
              f"6 月 {cc.loc[m, 'sh6'].median():+6.1%} / 12 月 {cc.loc[m, 'sh12'].median():+6.1%}")
print(f"3 月动量 vs 12 月前瞻 ρ={cc['m'].corr(cc['sh12'], method='spearman'):+.2f}")
mom1 = pmi.diff()
dd = pd.concat([mom1, sh3], axis=1, keys=["m", "sh3"]).dropna()
print(f"环比动量 vs 3 月前瞻 ρ={dd['m'].corr(dd['sh3'], method='spearman'):+.2f}")

print()
print("=" * 72)
print("C. 非制造业 PMI 体制 → 上证前瞻（服务业叙事）")
print("=" * 72)
ee = pd.concat([npmi, sh6, sh12], axis=1, keys=["n", "sh6", "sh12"]).dropna()
for name, m in (("非制造业 <52 收缩", ee["n"] < 52),
                ("52-55 正常", (ee["n"] >= 52) & (ee["n"] < 55)),
                (">55 强扩张", ee["n"] >= 55)):
    if m.sum():
        print(f"  {name:14s} n={m.sum():3d}: 6 月 {ee.loc[m, 'sh6'].median():+6.1%} / 12 月 {ee.loc[m, 'sh12'].median():+6.1%}")
print(f"非制造业 vs 12 月前瞻 ρ={ee['n'].corr(ee['sh12'], method='spearman'):+.2f}")
print(f"同期相关：制造业 vs 上证同期 12 月变化 ρ={bb['p'].corr(sh.pct_change(12).reindex(bb.index), method='spearman'):+.2f}"
      f" | 非制造业 ρ={ee['n'].corr(sh.pct_change(12).reindex(ee.index), method='spearman'):+.2f}")

print()
print("=" * 72)
print("D. 半样本稳健性（体制口径）")
print("=" * 72)
mid = bb.index[len(bb) // 2]
for lab, sub in (("前半", bb[bb.index < mid]), ("后半", bb[bb.index >= mid])):
    for name, m in (("深度收缩 <49", sub["p"] < 49), ("强扩张 >51", sub["p"] >= 51)):
        if m.sum():
            print(f"  {lab} 制造业{name}: n={m.sum():3d}: 12 月中位 {sub.loc[m, 'sh12'].median():+6.1%}")
    mlo = sub.index[sub["p"] < 49]
    print(f"  {lab} 收缩月年份: {sorted(set(mlo.year))}")

print()
print("=" * 72)
print("E. 当前画像")
print("=" * 72)
print(f"最新（{pmi.dropna().index[-1].date()}）：制造业 {pmi.iloc[-1]:.1f}（{'扩张' if pmi.iloc[-1] >= 50 else '收缩'}，"
      f"3 月动量 {mom3.iloc[-1]:+.1f}）| 非制造业 {npmi.iloc[-1]:.1f}")
below = (pmi < 50).mean()
print(f"史上制造业 <50 占比 {below:.0%}——荣枯线以下在中国是常态而非例外（样本 {pmi.index.min().date()} 起）")
print(f"制造业 12 月均值 {pmi.tail(12).mean():.1f} | 非制造业 12 月均值 {npmi.tail(12).mean():.1f}")
