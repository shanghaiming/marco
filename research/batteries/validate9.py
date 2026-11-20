"""长样本检验 9.0 —— v9 消费与住房资产负债表族。
抵押利率冲击 / 信贷失速 / 卡拖欠 / 实际零售 / 企业利润拐点。全部库内数据。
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



def to_q(s: pd.Series) -> pd.Series:
    out = s.groupby(s.index.to_period("Q")).mean()
    out.index = out.index.to_timestamp()
    return out

print("=" * 72)
print("长样本检验 9.0 —— v9 消费与住房资产负债表族")
print("=" * 72)

rec = to_m(load("USREC"))
rec_f12 = rec.rolling(12).max().shift(-12)

# [1] 抵押利率冲击：30Y 房贷 12 个月变动 >+1pp → 此后 12 个月许可/开工（1971+）
mort = to_m(load("MORTGAGE30"))
perm = to_m(load("PERMITS"))
houst = to_m(load("HOUST"))
mort_d12 = mort.diff(12)
shock = mort_d12 > 1
perm_f12 = perm.shift(-12) / perm - 1
houst_f12 = houst.shift(-12) / houst - 1
c1 = shock.dropna().index.intersection(perm_f12.dropna().index)
print(f"\n[1] 房贷利率 12m 上行 >1pp → 此后 12 个月许可/开工（{c1[0].date()}→{c1[-1].date()}）")
print(f"    冲击后许可均值 {(perm_f12[c1][shock[c1]].mean()*100):+.1f}% vs 其他 {(perm_f12[c1][~shock[c1]].mean()*100):+.1f}%  "
      f"开工 {(houst_f12[c1][shock[c1]].mean()*100):+.1f}% vs {(houst_f12[c1][~shock[c1]].mean()*100):+.1f}%")
print(f"    冲击月占比 {(shock[c1].mean()*100):.0f}%  当前 12m 变动 {mort_d12.dropna().iloc[-1]:+.2f}pp（利率 {mort.iloc[-1]:.2f}%）")
# 冲击月 → 衰退
cr = shock.dropna().index.intersection(rec_f12.dropna().index)
print(f"    冲击月 → 12 个月衰退 {(rec_f12[cr][shock[cr]]>0).mean()*100:.0f}% vs 其他 {(rec_f12[cr][~shock[cr]]>0).mean()*100:.0f}%")

# [2] 高利率环境下的房价：MORTGAGE30 >7% → 此后 12 个月 CS_HPI（1975+）
hpi = to_m(load("CS_HPI"))
hpi_f12 = hpi.shift(-12) / hpi - 1
hi_rate = mort > 7
c2 = hi_rate.dropna().index.intersection(hpi_f12.dropna().index)
print(f"\n[2] 房贷利率 >7% → 此后 12 个月房价（{c2[0].date()}→{c2[-1].date()}）")
print(f"    高利率期房价均值 {(hpi_f12[c2][hi_rate[c2]].mean()*100):+.1f}% (n={int(hi_rate[c2].sum())}) "
      f"vs 其他 {(hpi_f12[c2][~hi_rate[c2]].mean()*100):+.1f}%  当前 {mort.iloc[-1]:.2f}%")

# [3] 消费信贷失速：同比 <1% → 12 个月衰退（1943+）
cc = to_m(load("CONSUMER_CREDIT"))
cc_yoy = cc.pct_change(12) * 100
hot3 = cc_yoy < 1
c3 = hot3.dropna().index.intersection(rec_f12.dropna().index)
print(f"\n[3] 消费信贷同比 <1% → 12 个月衰退（{c3[0].date()}→{c3[-1].date()}）")
print(f"    命中率 {(rec_f12[c3][hot3[c3]]>0).mean()*100:.0f}% (n={int(hot3[c3].sum())}) "
      f"vs 其他 {(rec_f12[c3][~hot3[c3]]>0).mean()*100:.0f}%  当前 {cc_yoy.dropna().iloc[-1]:+.1f}%")

# [4] 信用卡拖欠回升：较 3 年低点 +0.5pp → 衰退 + 实际零售（1987+）
dl = to_m(load("CC_DELINQ"))
dl_rise = dl - dl.rolling(36).min()
hot4 = dl_rise > 0.5
retail = to_m(load("RETAIL_SALES"))
cpi = to_m(load("CPIAUCSL"))
real_retail = retail / cpi * 100
rr_f12 = real_retail.shift(-12) / real_retail - 1
c4 = hot4.dropna().index.intersection(rec_f12.dropna().index)
print(f"\n[4] 卡拖欠较 3 年低点 +0.5pp → 12 个月衰退（{c4[0].date()}→{c4[-1].date()}）")
print(f"    命中率 {(rec_f12[c4][hot4[c4]]>0).mean()*100:.0f}% (n={int(hot4[c4].sum())}) "
      f"vs 其他 {(rec_f12[c4][~hot4[c4]]>0).mean()*100:.0f}%  当前回升 {dl_rise.dropna().iloc[-1]:.2f}pp（拖欠率 {dl.iloc[-1]:.2f}%）")
c4b = hot4.dropna().index.intersection(rr_f12.dropna().index)
if len(c4b) and c4b[0].year >= 1992:
    print(f"    拖欠回升后实际零售 12m {(rr_f12[c4b][hot4[c4b]].mean()*100):+.1f}% vs 其他 {(rr_f12[c4b][~hot4[c4b]].mean()*100):+.1f}%")

# [5] 实际零售同比 <0 → 12 个月衰退（1992+）
rr_yoy = real_retail.pct_change(12) * 100
hot5 = rr_yoy < 0
c5 = hot5.dropna().index.intersection(rec_f12.dropna().index)
print(f"\n[5] 实际零售同比 <0 → 12 个月衰退（{c5[0].date()}→{c5[-1].date()}）")
print(f"    命中率 {(rec_f12[c5][hot5[c5]]>0).mean()*100:.0f}% (n={int(hot5[c5].sum())}) "
      f"vs 其他 {(rec_f12[c5][~hot5[c5]]>0).mean()*100:.0f}%  当前 {rr_yoy.dropna().iloc[-1]:+.1f}%")

# [6] 企业利润同比 <0 → 衰退与失业率（1946+）
prof = to_q(load("CORP_PROFITS"))
prof_yoy = prof.pct_change(4) * 100
un = to_m(load("UNRATE"))
un_f12 = un.shift(-12) - un
rec_q = to_m(rec).groupby(to_m(rec).index.to_period("Q")).max()
rec_q.index = rec_q.index.to_timestamp()
rec_q_f4 = rec_q.rolling(4).max().shift(-4)
hot6 = prof_yoy < 0
c6 = hot6.dropna().index.intersection(rec_q_f4.dropna().index)
print(f"\n[6] 企业利润同比 <0 → 4 个季度内衰退（{c6[0].date()}→{c6[-1].date()}）")
print(f"    命中率 {(rec_q_f4[c6][hot6[c6]]>0).mean()*100:.0f}% (n={int(hot6[c6].sum())}) "
      f"vs 其他 {(rec_q_f4[c6][~hot6[c6]]>0).mean()*100:.0f}%  当前 {prof_yoy.dropna().iloc[-1]:+.1f}%")
c6b = hot6.dropna().index.intersection(to_q(un_f12).dropna().index)
un_f12q = to_q(un_f12)
print(f"    利润负增长期此后 12 个月失业率变化 {un_f12q[c6b][hot6[c6b]].mean():+.2f}pp vs 其他 {un_f12q[c6b][~hot6[c6b]].mean():+.2f}pp")

print("\nDONE")
