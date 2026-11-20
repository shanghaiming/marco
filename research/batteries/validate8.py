"""长样本检验 8.0 —— v8 调查与冲击族。
ISM PMI / Hamilton 油价冲击 / 黄金-实际利率背离 / VIX 危机指纹 / 股价财富效应。
"""
import sqlite3
import numpy as np
import pandas as pd

DB = "/home/muller/git/marco/backend/dev.db"


def load(code: str) -> pd.Series:
    con = sqlite3.connect(DB)
    df = pd.read_sql_query(
        """
        SELECT t.timestamp AS ds, CAST(t.value AS REAL) AS v
        FROM time_series t
        JOIN series_metadata s ON s.id = t.series_id
        JOIN indicator i ON i.id = s.indicator_id
        WHERE i.code = ?
        ORDER BY t.timestamp
        """,
        con, params=(code,),
    )
    con.close()
    idx = pd.to_datetime(df["ds"])
    if idx.dt.tz is not None:
        idx = idx.dt.tz_localize(None)
    return pd.Series(df["v"].values, index=idx).dropna()


def to_m(s: pd.Series) -> pd.Series:
    out = s.groupby(s.index.to_period("M")).mean()
    out.index = out.index.to_timestamp()
    return out


print("=" * 72)
print("长样本检验 8.0 —— v8 调查与冲击族")
print("=" * 72)

rec = to_m(load("USREC"))
rec_f12 = rec.rolling(12).max().shift(-12)

# [1] ISM 制造业 PMI：阈值梯度 + 历次衰退领先（1970+）
ism = load("US_ISM_PMI")
for th in (50, 48, 45, 43):
    hot = ism < th
    c = hot.dropna().index.intersection(rec_f12.dropna().index)
    print(f"[1] ISM<{th}: 命中 {(rec_f12[c][hot[c]]>0).mean()*100:.0f}% (n={int(hot[c].sum())}) "
          f"vs 其他 {(rec_f12[c][~hot[c]]>0).mean()*100:.0f}%", end="  ")
print(f"\n    最新 {ism.index[-1].strftime('%Y-%m')} {ism.iloc[-1]:.1f}（东财源停更）")
starts = rec[rec.diff() == 1].index
for st in starts:
    seg = ism.loc[st - pd.DateOffset(months=36):st].dropna()
    if len(seg) < 6:
        continue
    below = seg[seg < 45]
    lead = f"{(st - below.index[-1]).days / 30.44:.0f} 月" if len(below) else "未触发"
    print(f"    {st.strftime('%Y-%m')} 衰退：36m 窗最低 {seg.min():.1f}，<45 {'@' + below.index[-1].strftime('%Y-%m') + '，领先 ' + lead if len(below) else '未触发'}")

# [2] ISM 非制造业 <50 → 12 个月衰退（1997+）
ismn = load("US_ISM_NON_PMI")
hot2 = ismn < 50
c2 = hot2.dropna().index.intersection(rec_f12.dropna().index)
print(f"\n[2] ISM 非制造业<50 → 12个月衰退（{c2[0].date()}→{c2[-1].date()}）")
print(f"    命中率 {(rec_f12[c2][hot2[c2]]>0).mean()*100:.0f}% (n={int(hot2[c2].sum())}) "
      f"vs 其他 {(rec_f12[c2][~hot2[c2]]>0).mean()*100:.0f}%  最新 {ismn.index[-1].strftime('%Y-%m')} {ismn.iloc[-1]:.1f}")
hot2b = ismn < 45
c2b = hot2b.dropna().index.intersection(rec_f12.dropna().index)
if int(hot2b[c2b].sum()) > 0:
    print(f"    <45 时：{(rec_f12[c2b][hot2b[c2b]]>0).mean()*100:.0f}% (n={int(hot2b[c2b].sum())})")

# [3] Hamilton 油价冲击：3 个月涨>40% 或 创 4 年新高 → 12 个月衰退 + CPI 加速（1987+）
brent = to_m(load("BRENT"))
cpi = to_m(load("CPIAUCSL"))
cpi_ann = cpi.pct_change(3) * 400
shock = (brent.pct_change(3) > 0.4) | (brent >= brent.rolling(48).max())
c3 = shock.dropna().index.intersection(rec_f12.dropna().index)
print(f"\n[3] 油价冲击（3m+40% 或 4y 新高）→ 12个月衰退（{c3[0].date()}→{c3[-1].date()}）")
print(f"    命中率 {(rec_f12[c3][shock[c3]]>0).mean()*100:.0f}% (n={int(shock[c3].sum())}) "
      f"vs 其他 {(rec_f12[c3][~shock[c3]]>0).mean()*100:.0f}%")
cpi_f3 = cpi_ann.shift(-3)
c3b = shock.dropna().index.intersection(cpi_f3.dropna().index)
print(f"    冲击后 3 个月 CPI 年化 {cpi_f3[c3b][shock[c3b]].mean():.2f}% vs 其他 {cpi_f3[c3b][~shock[c3b]].mean():.2f}%")
print(f"    当前 BRENT 3m {(brent.pct_change(3).iloc[-1]*100):+.1f}%，4y 高点 {brent.rolling(48).max().iloc[-1]:.0f} vs 现价 {brent.iloc[-1]:.0f}")

# [4] 黄金 vs 实际利率：滚动相关与 2022 断裂（2017+）
gold = to_m(load("IMF_GOLD"))
real = to_m(load("US_10Y_REAL"))
gold_yoy = gold.pct_change(12) * 100
c4 = gold_yoy.dropna().index.intersection(real.dropna().index)
pre = c4[c4 < "2022-01-01"]
post = c4[c4 >= "2022-01-01"]
r_pre = np.corrcoef(real[pre], gold_yoy[pre])[0, 1]
r_post = np.corrcoef(real[post], gold_yoy[post])[0, 1]
print(f"\n[4] 黄金同比 vs 10Y 实际利率（{c4[0].date()}→{c4[-1].date()}）")
print(f"    2017-2021 相关 r={r_pre:+.2f}（负=传统定价）；2022 后 r={r_post:+.2f}（断裂=央行购金/去美元化 regime）")
up = real[c4] > real[c4].median()
print(f"    实际利率高于中位时金同比：2017-21 {gold_yoy[pre][real[pre] > real[pre].median()].mean():+.1f}% vs 2022+ {gold_yoy[post][real[post] > real[post].median()].mean():+.1f}%")

# [5] VIX>30 → 12 个月衰退；危机指纹对照（1990+）
vix = to_m(load("VIX"))
hot5 = vix > 30
c5 = hot5.dropna().index.intersection(rec_f12.dropna().index)
print(f"\n[5] VIX 月均>30 → 12个月衰退（{c5[0].date()}→{c5[-1].date()}）")
print(f"    命中率 {(rec_f12[c5][hot5[c5]]>0).mean()*100:.0f}% (n={int(hot5[c5].sum())}) "
      f"vs 其他 {(rec_f12[c5][~hot5[c5]]>0).mean()*100:.0f}%  当前月均 {vix.iloc[-1]:.1f}")
peaks = vix.sort_values(ascending=False)[:5]
print("    VIX 月均峰值：", ", ".join(f"{v:.1f}@{i.strftime('%Y-%m')}" for i, v in peaks.items()))

# [6] 标普 12 个月回撤>20% → 12 个月衰退（2004+）
spx = to_m(load("^GSPC"))
dd = spx / spx.rolling(12).max() - 1
hot6 = dd < -0.2
c6 = hot6.dropna().index.intersection(rec_f12.dropna().index)
print(f"\n[6] 标普12m回撤>20% → 12个月衰退（{c6[0].date()}→{c6[-1].date()}）")
print(f"    命中率 {(rec_f12[c6][hot6[c6]]>0).mean()*100:.0f}% (n={int(hot6[c6].sum())}) "
      f"vs 其他 {(rec_f12[c6][~hot6[c6]]>0).mean()*100:.0f}%  当前回撤 {dd.iloc[-1]*100:+.1f}%")

print("\nDONE")
