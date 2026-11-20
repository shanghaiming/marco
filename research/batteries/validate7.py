"""长样本检验 7.0 —— v7 风险定价族。
SLOOS 信贷标准 / 圣路易斯金融压力 / 穆迪 BAA 与质量利差 / 广义美元挤压。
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
print("长样本检验 7.0 —— v7 风险定价族")
print("=" * 72)

rec = to_m(load("USREC"))
rec_f12 = rec.rolling(12).max().shift(-12)

# [1] SLOOS 净紧缩 >30% → 4 个季度（12 个月）内衰退（1990+）
sloos = load("SLOOS")
rec_q = to_q(rec)
rec_q_f4 = rec_q.rolling(4).max().shift(-4)
hot1 = sloos > 30
c1 = hot1.dropna().index.intersection(rec_q_f4.dropna().index)
print(f"\n[1] SLOOS 净紧缩>30% → 4个季度内衰退（{c1[0].date()}→{c1[-1].date()}）")
print(f"    命中率 {(rec_q_f4[c1][hot1[c1]]>0).mean()*100:.0f}% (n={int(hot1[c1].sum())}) "
      f"vs 其他 {(rec_q_f4[c1][~hot1[c1]]>0).mean()*100:.0f}%  当前净紧缩 {sloos.dropna().iloc[-1]:.1f}%")
# 各衰退起点前的 SLOOS 峰值与领先季度数
starts = rec[rec.diff() == 1].index.tolist()
for st in starts:
    if st.year < 1990:
        continue
    seg = sloos.loc[:st].dropna()
    if len(seg) < 4:
        continue
    peak_i = seg.idxmax()
    lead = (st - peak_i).days / 91.31
    print(f"    {st.strftime('%Y-%m')} 衰退：SLOOS 峰 {seg.max():.0f}% @ {peak_i.strftime('%Y-%m')}（领先 {lead:.0f} 个季度）")

# [2] SLOOS 紧缩 → 4 个季度后工业产出同比（信贷渠道传导）
indpro = to_m(load("INDPRO"))
ind_yoy = indpro.pct_change(12) * 100
ind_q = to_q(ind_yoy).shift(-4)
hot2 = sloos > 30
c2 = hot2.dropna().index.intersection(ind_q.dropna().index)
print(f"\n[2] SLOOS>30% → 4个季度后工业产出同比（{c2[0].date()}→{c2[-1].date()}）")
print(f"    紧缩期后工业均值 {ind_q[c2][hot2[c2]].mean():+.1f}% vs 其他 {ind_q[c2][~hot2[c2]].mean():+.1f}%")

# [3] STL_FSI >0 → 12 个月衰退（1994+）；峰值 vs 危机事件
fsi = to_m(load("STLFSI"))
hot3 = fsi > 0
c3 = hot3.dropna().index.intersection(rec_f12.dropna().index)
print(f"\n[3] STL_FSI>0 → 12个月衰退（{c3[0].date()}→{c3[-1].date()}）")
print(f"    命中率 {(rec_f12[c3][hot3[c3]]>0).mean()*100:.0f}% (n={int(hot3[c3].sum())}) "
      f"vs 其他 {(rec_f12[c3][~hot3[c3]]>0).mean()*100:.0f}%  当前 {fsi.dropna().iloc[-1]:+.2f}")
peaks = fsi.sort_values(ascending=False)[:6]
print("    FSI 史上峰值：", ", ".join(f"{v:+.2f}@{i.strftime('%Y-%m')}" for i, v in peaks.items()))

# [4] BAA 利差 >2.2% → 12 个月衰退（1953+）
baa = to_m(load("BAA_SPREAD"))
hot4 = baa > 2.2
c4 = hot4.dropna().index.intersection(rec_f12.dropna().index)
print(f"\n[4] BAA 利差>2.2% → 12个月衰退（{c4[0].date()}→{c4[-1].date()}）")
print(f"    命中率 {(rec_f12[c4][hot4[c4]]>0).mean()*100:.0f}% (n={int(hot4[c4].sum())}) "
      f"vs 其他 {(rec_f12[c4][~hot4[c4]]>0).mean()*100:.0f}%  当前 {baa.dropna().iloc[-1]:.2f}%")

# [5] 质量利差（BAA−AAA）>0.55% → 12 个月衰退；是否在 BAA 之上增量
qs = to_m(load("QUALITY_SPREAD"))
hot5 = qs > 0.55
c5 = hot5.dropna().index.intersection(rec_f12.dropna().index)
print(f"\n[5] 质量利差(BAA−AAA)>0.55% → 12个月衰退（{c5[0].date()}→{c5[-1].date()}）")
print(f"    命中率 {(rec_f12[c5][hot5[c5]]>0).mean()*100:.0f}% (n={int(hot5[c5].sum())}) "
      f"vs 其他 {(rec_f12[c5][~hot5[c5]]>0).mean()*100:.0f}%  当前 {qs.dropna().iloc[-1]:.2f}pp")
# 增量检验：BAA 已高时，质量利差高低是否区分衰退
hi_baa = baa[c5] > baa[c5].median()
print(f"    BAA 高于中位时再看质量利差：高质量利差衰退率 "
      f"{(rec_f12[c5][hi_baa & hot5[c5]]>0).mean()*100:.0f}% vs 低质量利差 "
      f"{(rec_f12[c5][hi_baa & ~hot5[c5]]>0).mean()*100:.0f}%")

# [6] 广义美元 12 个月涨幅 >8% → 全球流动性挤压：工业/BRENT 此后 12 个月（2006+）
dxy = to_m(load("BROAD_DOLLAR"))
dxy_yoy = dxy.pct_change(12) * 100
hot6 = dxy_yoy > 8
brent = to_m(load("BRENT"))
brent_f12 = brent.shift(-12) / brent - 1
ind_f12 = (indpro.shift(-12) / indpro - 1) * 100
c6 = hot6.dropna().index.intersection(brent_f12.dropna().index).intersection(ind_f12.dropna().index)
print(f"\n[6] 广义美元12m涨幅>8% → 此后12个月 BRENT/工业（{c6[0].date()}→{c6[-1].date()}）")
print(f"    美元挤压期: BRENT {(brent_f12[c6][hot6[c6]].mean()*100):+.1f}% vs 其他 {(brent_f12[c6][~hot6[c6]].mean()*100):+.1f}%  "
      f"工业 {ind_f12[c6][hot6[c6]].mean():+.1f}% vs 其他 {ind_f12[c6][~hot6[c6]].mean():+.1f}%")
print(f"    当前美元 12m {dxy_yoy.dropna().iloc[-1]:+.1f}%")
episodes = dxy_yoy[dxy_yoy > 8].groupby(dxy_yoy[dxy_yoy > 8].index.year).size()
print("    挤压年份：", dict(episodes))

# [7] FRED ICE OAS 3 年窗口（2023-11 起）：当下风险定价读数
for code, name in [("HY_OAS", "US HY"), ("IG_BBB_OAS", "IG BBB"), ("EM_HY_OAS", "EM HY")]:
    s = load(code)
    if len(s) < 10:
        continue
    z = (s.iloc[-1] - s.mean()) / (s.std() or 1)
    print(f"    {name}: 当前 {s.iloc[-1]:.2f}%（3y 窗口 z={z:+.1f}，区间 {s.min():.2f}~{s.max():.2f}%）")

print("\nDONE")
