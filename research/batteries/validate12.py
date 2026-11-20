"""长样本检验 12.0 —— v12 上游成本与政策不确定性族。
PPI→CPI 传导 / 工业通缩 / 剪刀差挤压利润 / 通胀预期脱锚 / EPU 投资冻结 / 快紧缩。
"""
import sqlite3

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


def to_q(s: pd.Series) -> pd.Series:
    out = s.groupby(s.index.to_period("Q")).mean()
    out.index = out.index.to_timestamp()
    return out


print("=" * 72)
print("长样本检验 12.0 —— v12 上游成本与政策不确定性族")
print("=" * 72)

rec = to_m(load("USREC"))
rec_f12 = rec.rolling(12).max().shift(-12)

ppi, cpi, core = to_m(load("PPI")), to_m(load("CPIAUCSL")), to_m(load("CPILFESL"))
ppi_yoy = ppi.pct_change(12) * 100
cpi_yoy = cpi.pct_change(12) * 100
core_yoy = core.pct_change(12) * 100

# [1] PPI 同比 >5% → 此后 6-12 月 CPI 与核心 CPI（1913+ / 核心 1957+）
hot1 = ppi_yoy > 5
core_f12 = core_yoy.shift(-12)
c1 = hot1.dropna().index.intersection(core_f12.dropna().index)
print(f"\n[1] PPI 同比 >5% → 此后 12 月核心 CPI（{c1[0].date()}→{c1[-1].date()}）")
print(f"    核心 CPI {core_f12[c1][hot1[c1]].mean():.1f}% (n={int(hot1[c1].sum())}) vs 其他 {core_f12[c1][~hot1[c1]].mean():.1f}%  当前 PPI 同比 {ppi_yoy.dropna().iloc[-1]:+.1f}%")

# [2] PPI 同比 <-2%（工业通缩）→ 12 月衰退（1913+）
hot2 = ppi_yoy < -2
c2 = hot2.dropna().index.intersection(rec_f12.dropna().index)
print(f"\n[2] PPI 同比 <-2% 工业通缩 → 12 月衰退（{c2[0].date()}→{c2[-1].date()}）")
print(f"    命中率 {(rec_f12[c2][hot2[c2]]>0).mean()*100:.0f}% (n={int(hot2[c2].sum())}) "
      f"vs 其他 {(rec_f12[c2][~hot2[c2]]>0).mean()*100:.0f}%")

# [3] 剪刀差 PPI−CPI 同比 >2pp → 4 季后企业利润（上游挤压中游毛利，1948+）
scissors = ppi_yoy - cpi_yoy
prof = to_q(load("CORP_PROFITS"))
prof_f4 = prof.shift(-4) / prof - 1
hot3 = to_q(scissors).rolling(1).mean() > 2
hot3 = hot3.reindex(prof_f4.index).fillna(False)
c3 = prof_f4.dropna().index
hot3 = hot3.reindex(c3)
print(f"\n[3] PPI−CPI 剪刀差 >2pp → 此后 4 季企业利润（{c3[0].date()}→{c3[-1].date()}）")
print(f"    利润 4Q {prof_f4[c3][hot3].mean()*100 if hot3.any() else float('nan'):+.1f}% (n={int(hot3.sum())}) "
      f"vs 其他 {prof_f4[c3][~hot3].mean()*100:+.1f}%  当前剪刀差 {scissors.dropna().iloc[-1]:+.1f}pp")

# [4] 通胀预期脱锚：密歇根 1y >4.5% / 克利夫兰 10y >2.6% → 此后 12 月 CPI 与 FF
mich = to_m(load("MICH_INFL_1Y"))
clev = to_m(load("CLEVE_INFL_10Y"))
ff = to_m(load("FEDFUNDS"))
ff_f12 = ff.shift(-12) - ff
hot4a = mich > 4.5
c4 = hot4a.dropna().index.intersection(cpi_yoy.dropna().index)
print(f"\n[4a] 密歇根 1y 预期 >4.5% → 此后 12 月 CPI（{c4[0].date()}→{c4[-1].date()}）")
print(f"    CPI {cpi_yoy[c4][hot4a[c4]].mean():.1f}% (n={int(hot4a[c4].sum())}) vs 其他 {cpi_yoy[c4][~hot4a[c4]].mean():.1f}%  当前 {mich.iloc[-1]:.1f}%")
c4f = hot4a.dropna().index.intersection(ff_f12.dropna().index)
print(f"    此后 12 月 FF 变动 {ff_f12[c4f][hot4a[c4f]].mean():+.2f}pp vs {ff_f12[c4f][~hot4a[c4f]].mean():+.2f}pp")
hot4b = clev > 2.6
c4b = hot4b.dropna().index.intersection(ff_f12.dropna().index)
print(f"[4b] 克利夫兰 10y 预期 >2.6% → 此后 12 月 FF（{c4b[0].date()}→{c4b[-1].date()}）")
print(f"    FF {ff_f12[c4b][hot4b[c4b]].mean():+.2f}pp (n={int(hot4b[c4b].sum())}) vs 其他 {ff_f12[c4b][~hot4b[c4b]].mean():+.2f}pp  当前 {clev.iloc[-1]:.2f}%")
c4r = hot4a.dropna().index.intersection(rec_f12.dropna().index)
print(f"    [4a 对照] 密歇根>4.5% 后 12 月衰退 {(rec_f12[c4r][hot4a[c4r]]>0).mean()*100:.0f}% vs {(rec_f12[c4r][~hot4a[c4r]]>0).mean()*100:.0f}%")

# [5] EPU 12m 均值 > 自身 75 分位 → 此后 12 月耐用品订单（1985+）
epu = to_m(load("EPU"))
epu_12m = epu.rolling(12).mean()
dur = to_m(load("DURABLE_ORDERS"))
dur_f12 = dur.shift(-12) / dur - 1
hot5 = epu_12m > epu_12m.quantile(0.75)
c5 = hot5.dropna().index.intersection(dur_f12.dropna().index)
print(f"\n[5] EPU 12m 均值 >75 分位 → 此后 12 月耐用品订单（{c5[0].date()}→{c5[-1].date()}）")
print(f"    订单 {dur_f12[c5][hot5[c5]].mean()*100:+.1f}% (n={int(hot5[c5].sum())}) vs 其他 {dur_f12[c5][~hot5[c5]].mean()*100:+.1f}%  当前 EPU 12m {epu_12m.dropna().iloc[-1]:.0f}")
r5 = hot5.dropna().index.intersection(rec_f12.dropna().index)
print(f"    → 12 月衰退 {(rec_f12[r5][hot5[r5]]>0).mean()*100:.0f}% vs {(rec_f12[r5][~hot5[r5]]>0).mean()*100:.0f}%")

# [6] FF 12m 上行 >2pp → 12 月衰退（快紧缩，1954+），对照实际利率版
ff_d12 = ff.diff(12)
hot6 = ff_d12 > 2
c6 = hot6.dropna().index.intersection(rec_f12.dropna().index)
print(f"\n[6] FF 12m +2pp 快紧缩 → 12 月衰退（{c6[0].date()}→{c6[-1].date()}）")
print(f"    命中率 {(rec_f12[c6][hot6[c6]]>0).mean()*100:.0f}% (n={int(hot6[c6].sum())}) "
      f"vs 其他 {(rec_f12[c6][~hot6[c6]]>0).mean()*100:.0f}%  当前 12m 变动 {ff_d12.dropna().iloc[-1]:+.2f}pp")
# 剔除 2022-25（规则失效周期）
c6o = c6[c6 < "2022-01-01"]
print(f"    1954-2021 子样本 {(rec_f12[c6o][hot6[c6o]]>0).mean()*100:.0f}% (n={int(hot6[c6o].sum())})")

print("\nDONE")
