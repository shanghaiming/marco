"""检验 32：北向资金（沪股通+深股通）诚实否定——外资是追赶者不是领先者。

⚠️ 需网络（akshare 在线取数），样本 2014-11-17 → 2024-08-16：
2024-08-18 起交易所停止披露北向实时/当日净买额（历史结论固化，无监控价值）。

结论（月末口径 n=117，20 日净流入）：
- 热流入 >400 亿 → 上证 3 月中位 −1.4%（反向！）、流出 <−200 亿 → +2.0%
- 北向 20 日净流入 vs 上证 3 月前瞻 Spearman ρ = −0.01（零相关）
- 单日净买 >100 亿（n=68）后 5 日上证 +0.23% vs 其余 +0.16%（噪音）

运行：backend/.venv/bin/python3 research/batteries/validate32.py
"""
import sqlite3
import warnings

import akshare as ak
import pandas as pd

warnings.filterwarnings("ignore")
DB = "/home/muller/git/marco/backend/dev.db"

df = ak.stock_hsgt_hist_em(symbol="北向资金").copy()
df["d"] = pd.to_datetime(df["日期"])
df["nb"] = df["当日成交净买额"].astype(float)
nb = df.dropna(subset=["nb"]).set_index("d")["nb"].sort_index()
print(f"样本 {nb.index.min().date()} → {nb.index.max().date()}，{len(nb)} 日（此后披露停止）")

con = sqlite3.connect(DB)
s = pd.read_sql(
    """SELECT t.timestamp, t.value FROM time_series t
    JOIN series_metadata sm ON t.series_id=sm.id JOIN indicator i ON sm.indicator_id=i.id
    WHERE i.code='CN_SHCOMP' ORDER BY t.timestamp""", con)
con.close()
sh = pd.Series(s["value"].astype(float).values,
               index=pd.to_datetime(s["timestamp"], utc=True).dt.tz_convert(None)).sort_index()

shm = sh.resample("ME").last()
fwd3 = shm.shift(-3) / shm - 1
fwd6 = shm.shift(-6) / shm - 1
nbm = nb.rolling(20).sum().resample("ME").last()
bb = pd.concat([nbm, fwd3.reindex(nbm.index), fwd6.reindex(nbm.index)],
               axis=1, keys=["nb", "f3", "f6"]).dropna()
hot, cold = bb["nb"] > 400, bb["nb"] < -200
print(f"月末样本 n={len(bb)}：20 日净流入 >400 亿 {hot.sum()} 月、<−200 亿 {cold.sum()} 月")
for name, m in (("热流入 >400亿", hot), ("流出 <−200亿", cold), ("中间", ~(hot | cold))):
    if m.sum():
        print(f"  {name}: n={m.sum():3d} → 上证 3 月中位 {bb.loc[m, 'f3'].median():+.1%} "
              f"6 月 {bb.loc[m, 'f6'].median():+.1%}")
print(f"北向 20 日净流入 vs 上证 3 月前瞻 Spearman ρ={bb['nb'].corr(bb['f3'], method='spearman'):+.2f}")

shd5 = sh.shift(-5) / sh - 1
mm = pd.concat([nb, shd5.reindex(nb.index).ffill()], axis=1, keys=["nb", "f5"]).dropna()
big = mm["nb"] > 100
print(f"单日净买 >100 亿后 5 日上证中位 {mm.loc[big, 'f5'].median():+.2%}（n={big.sum()}）"
      f"vs 其余 {mm.loc[~big, 'f5'].median():+.2%} —— 噪音级差异")
