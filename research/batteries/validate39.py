"""检验 39：人民币汇率→A 股传导（USDCNY 1994+ 全史，BROAD_DOLLAR 2006+ 拆解）。

v31 检验了利差→人民币（利率平价失效），本族做反向：人民币→上证。
A. 人民币 12 月变化分位（升/贬值）→ 上证 12 月前瞻。
B. 3 月急贬/急升事件 → 上证 3/6/12 月。
C. 汇率水平滚动分位 → 前瞻（均值回归 or 动量）。
D. 主动/被动拆解：人民币变化剔除美元指数解释的部分 = 人民币特有成分 → 上证。
E. 当前画像。

运行：backend/.venv/bin/python3 research/batteries/validate39.py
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


usdcny = load("USDCNY")
sh = load("CN_SHCOMP").resample("ME").last()
fx_m = usdcny.resample("ME").last().dropna()

# 人民币 12 月变化（正 = 贬值，因 USDCNY 上升）
fx_chg12 = fx_m.pct_change(12)
fx_chg3 = fx_m.pct_change(3)
sh12 = (sh.shift(-12) / sh - 1).reindex(fx_m.index)
sh6 = (sh.shift(-6) / sh - 1).reindex(fx_m.index)
sh3 = (sh.shift(-3) / sh - 1).reindex(fx_m.index)

print("=" * 72)
print("A. 人民币 12 月变化分位 → 上证 12 月前瞻（1994+，正=贬值）")
print("=" * 72)
chg_pct = fx_chg12.rolling(60, min_periods=60).apply(
    lambda x: float((x[:-1] < x[-1]).mean()), raw=True)
bb = pd.concat([chg_pct, sh12], axis=1, keys=["p", "sh12"]).dropna()
print(f"可评样本 n={len(bb)}（{bb.index.min().date()}→{bb.index.max().date()}）")
for name, m in (("急贬 >80% 分位", bb["p"] > 0.8), ("中间", (bb["p"] >= 0.2) & (bb["p"] <= 0.8)),
                ("升值/稳定 <20% 分位", bb["p"] < 0.2)):
    if m.sum():
        print(f"  {name:18s} n={m.sum():3d}: 上证 12 月中位 {bb.loc[m, 'sh12'].median():+6.1%}")
rho = bb["p"].corr(bb["sh12"], method="spearman")
print(f"贬值分位 vs 上证 12 月前瞻 Spearman ρ={rho:+.2f}（负=贬值领先弱市）")

print()
print("=" * 72)
print("B. 3 月急变事件（|3 月变化| >2%）→ 上证 3/6/12 月")
print("=" * 72)
cc = pd.concat([fx_chg3, sh3, sh6, sh12], axis=1, keys=["c3", "sh3", "sh6", "sh12"]).dropna()
for name, m in (("3 月急贬 >+2%", cc["c3"] > 0.02), ("3 月急升 <−2%", cc["c3"] < -0.02)):
    if m.sum():
        yrs = sorted(set(cc.index[m].year))
        print(f"  {name}: n={m.sum():3d}: 3 月 {cc.loc[m, 'sh3'].median():+6.1%} / 6 月 {cc.loc[m, 'sh6'].median():+6.1%} "
              f"/ 12 月 {cc.loc[m, 'sh12'].median():+6.1%}（年份 {yrs}）")

print()
print("=" * 72)
print("C. 汇率水平滚动分位 → 前瞻（均值回归 or 动量）")
print("=" * 72)
lvl_pct = fx_m.rolling(60, min_periods=60).apply(lambda x: float((x[:-1] < x[-1]).mean()), raw=True)
dd = pd.concat([lvl_pct, sh12], axis=1, keys=["p", "sh12"]).dropna()
for name, m in (("人民币极弱（USDCNY >80% 分位）", dd["p"] > 0.8),
                ("中间", (dd["p"] >= 0.2) & (dd["p"] <= 0.8)),
                ("人民币极强（<20% 分位）", dd["p"] < 0.2)):
    if m.sum():
        print(f"  {name:22s} n={m.sum():3d}: 上证 12 月中位 {dd.loc[m, 'sh12'].median():+6.1%}")
print(f"水平分位 ρ={dd['p'].corr(dd['sh12'], method='spearman'):+.2f}（负=弱币领先强市=均值回归）")

print()
print("=" * 72)
print("D. 主动/被动拆解（2006+，BROAD_DOLLAR）：人民币特有贬值成分 → 上证")
print("=" * 72)
dxy = load("BROAD_DOLLAR").resample("ME").last().dropna()
both = pd.concat([fx_m, dxy], axis=1, keys=["fx", "dxy"]).dropna()
both["fx12"] = both["fx"].pct_change(12)
both["dxy12"] = both["dxy"].pct_change(12)
both = both.dropna()
# 回归 fx12 ~ dxy12，残差 = 人民币特有成分（正 = 贬得比美元解释更多）
beta, alpha = np_polyfit = None, None
import numpy as np
beta, alpha = np.polyfit(both["dxy12"], both["fx12"], 1)
both["rmb_idio"] = both["fx12"] - (alpha + beta * both["dxy12"])
print(f"12 月变化回归：fx12 = {alpha:+.3f} + {beta:.2f} × dxy12（R²="
      f"{both['fx12'].corr(both['dxy12'])**2:.2f}，β≈1 为完全美元被动）")
both["sh12"] = sh12.reindex(both.index)
ee = both.dropna(subset=["sh12"])
idio_pct = ee["rmb_idio"].rolling(60, min_periods=60).apply(lambda x: float((x[:-1] < x[-1]).mean()), raw=True)
ff = pd.concat([idio_pct, ee["sh12"]], axis=1, keys=["p", "sh12"]).dropna()
for name, m in (("特有急贬 >80% 分位", ff["p"] > 0.8), ("特有升值 <20% 分位", ff["p"] < 0.2)):
    if m.sum():
        print(f"  {name}: n={m.sum():3d}: 上证 12 月中位 {ff.loc[m, 'sh12'].median():+6.1%}")
print(f"特有成分分位 ρ={ff['p'].corr(ff['sh12'], method='spearman'):+.2f}")

print()
print("=" * 72)
print("E. 当前画像")
print("=" * 72)
cur = fx_m.iloc[-1]
print(f"最新（{fx_m.index[-1].date()}）：USDCNY {cur:.4f} | 12 月 {(fx_m.iloc[-1]/fx_m.iloc[-13]-1):+.1%}（正=贬值）"
      f" | 3 月 {(fx_m.iloc[-1]/fx_m.iloc[-4]-1):+.1%}")
print(f"水平滚动 60 月分位 {lvl_pct.iloc[-1]:.0%}（0%=人民币最强）")
print(f"12 月变化分位 {chg_pct.iloc[-1]:.0%}")
print(f"历史区间 [{fx_m.min():.2f}（{fx_m.idxmin().date()}）, {fx_m.max():.2f}（{fx_m.idxmax().date()}）]")
dxy_cur = dxy.iloc[-1]
print(f"BROAD_DOLLAR 12 月 {(dxy.iloc[-1]/dxy.iloc[-13]-1):+.1%} → 人民币特有成分 "
      f"{fx_m.iloc[-1]/fx_m.iloc[-13]-1 - (alpha + beta*(dxy.iloc[-1]/dxy.iloc[-13]-1)):+.1%}")
