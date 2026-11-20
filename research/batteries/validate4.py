"""长样本检验 4.0 —— v4 因子传导链。

CLI/离职率/单位劳动成本/粘性 CPI/天然气/社融脉冲/国房景气/
Buffett/盈利收益率/实际政策利率/产出缺口/库存比/建筑许可/商业票据/Beveridge。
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
print("长样本检验 4.0 —— v4 因子传导链")
print("=" * 72)

rec = to_m(load("USREC"))
rec_f12 = rec.rolling(12).max().shift(-12)

# [1] OECD CLI：<100 且 3 月动量为负 → 12 个月衰退（1955+）
cli = to_m(load("CLI_US"))
mom = cli.diff(3)
hot = (cli < 100) & (mom < 0)
c1 = hot.dropna().index.intersection(rec_f12.dropna().index)
print(f"\n[1] CLI_US<100 且下行 → 12个月衰退（{c1[0].date()}→{c1[-1].date()}）")
print(f"    命中率 {(rec_f12[c1][hot[c1]]>0).mean()*100:.0f}% (n={int(hot[c1].sum())}) "
      f"vs 其他 {(rec_f12[c1][~hot[c1]]>0).mean()*100:.0f}%")
# CLI 领先衰退起点的月数（历次）
starts = rec[rec.diff() == 1].index.tolist()
leads = []
for st in starts:
    seg = cli.loc[:st].dropna()
    if len(seg) < 6:
        continue
    below = seg[(seg < 100) & (seg.diff(3) < 0)]
    if len(below):
        leads.append(round((st - below.index[-1]).days / 30.44))
print(f"    CLI 转空领先衰退起点月数（历次）: {leads}")

# [2] CLI_CN → 中国 PPI 未来 6 个月（1990+）
cli_cn = to_m(load("CLI_CN"))
cn_ppi = to_m(load("CN_PPI_YOY"))
ppi_f6 = cn_ppi.shift(-6)
hot2 = (cli_cn < 100) & (cli_cn.diff(3) < 0)
c2 = hot2.dropna().index.intersection(ppi_f6.dropna().index)
print(f"\n[2] CLI_CN<100 且下行 → 6个月后中国PPI（{c2[0].date()}→{c2[-1].date()}）")
print(f"    转空后 PPI 均值 {ppi_f6[c2][hot2[c2]].mean():+.2f}% vs 其他 {ppi_f6[c2][~hot2[c2]].mean():+.2f}%")
print(f"    转空后 PPI<0 占比 {(ppi_f6[c2][hot2[c2]]<0).mean()*100:.0f}% vs 其他 {(ppi_f6[c2][~hot2[c2]]<0).mean()*100:.0f}%")

# [3] 离职率从高点回落 → 衰退（2001+）
quits = to_m(load("QUITS_RATE"))
drop = quits.rolling(24).max() - quits
hot3 = drop > 0.5
c3 = hot3.dropna().index.intersection(rec_f12.dropna().index)
print(f"\n[3] 离职率较24个月高点回落>0.4pp → 12个月衰退（{c3[0].date()}→{c3[-1].date()}）")
print(f"    命中率 {(rec_f12[c3][hot3[c3]]>0).mean()*100:.0f}% (n={int(hot3[c3].sum())}) "
      f"vs 其他 {(rec_f12[c3][~hot3[c3]]>0).mean()*100:.0f}%  当前回落 {drop.dropna().iloc[-1]:.2f}pp")

# [4] Beveridge：空缺/失业比 → 失业率路径（2001+）
jol = to_m(load("JOB_OPENINGS"))   # 千人
un = to_m(load("UNRATE"))
pay = to_m(load("PAYEMS"))          # 千人
lf = pay / (1 - un / 100.0)         # 近似劳动力
vac_per_unemp = jol / (un / 100.0 * lf)
un_f12 = un.shift(-12) - un
c4 = vac_per_unemp.dropna().index.intersection(un_f12.dropna().index)
low4 = vac_per_unemp[c4] < vac_per_unemp[c4].rolling(60).median()
print(f"\n[4] Beveridge 比低于5年中位 → 此后12个月失业率变化（{c4[0].date()}→{c4[-1].date()}）")
print(f"    低于中位时 ΔU 均值 {un_f12[c4][low4].mean():+.2f}pp vs 高于中位 {un_f12[c4][~low4].mean():+.2f}pp")
print(f"    当前比值 {vac_per_unemp.dropna().iloc[-1]:.2f}（2022 峰值 {vac_per_unemp.max():.2f} @ {vac_per_unemp.idxmax().strftime('%Y-%m')}）")

# [5] 单位劳动成本 >3% → 粘性 CPI / 核心CPI 持续性（1948+）
ulc = to_q(load("ULC_NFB")).pct_change(4) * 100
sticky = to_q(to_m(load("STICKY_CORE_CPI")))
sticky_f4 = sticky.shift(-4)
hot5 = ulc > 3
c5 = hot5.dropna().index.intersection(sticky_f4.dropna().index)
print(f"\n[5] ULC 同比>3% → 4个季度后粘性核心CPI（{c5[0].date()}→{c5[-1].date()}）")
print(f"    高ULC后粘性CPI均值 {sticky_f4[c5][hot5[c5]].mean():.2f}% (n={int(hot5[c5].sum())}) "
      f"vs 其他 {sticky_f4[c5][~hot5[c5]].mean():.2f}%  当前 ULC {ulc.dropna().iloc[-1]:+.1f}%")

# [6] 粘性 vs 核心 CPI 的惯性对比（1968+）
core = to_m(load("CPILFESL")).pct_change(12) * 100
st = to_m(load("STICKY_CORE_CPI"))
med = to_m(load("MEDIAN_CPI"))
c6 = st.dropna().index.intersection(core.dropna().index)
st_f12 = st.shift(-12)
core_f12 = core.shift(-12)
for name, cur, fut in [("粘性核心CPI", st, st_f12), ("核心CPI", core, core_f12)]:
    cc = cur.dropna().index.intersection(fut.dropna().index)
    above = cur[cc] > 3
    print(f"    {name}>3% 时 12个月后仍>3% 概率: {(fut[cc][above]>3).mean()*100:.0f}% (n={int(above.sum())})")

# [7] 天然气 → CPI 动量（1997+）
gas = to_m(load("NATGAS"))
cpi = to_m(load("CPIAUCSL"))
cpi_mom = cpi.pct_change(3) * 400  # 3个月年化
gas_surge = gas.pct_change(3) > 0.5
c7 = gas_surge.dropna().index.intersection(cpi_mom.shift(-3).dropna().index)
print(f"\n[7] 天然气3个月涨>50% → 此后3个月CPI年化（{c7[0].date()}→{c7[-1].date()}）")
print(f"    急涨后 CPI 年化均值 {cpi_mom.shift(-3)[c7][gas_surge[c7]].mean():.2f}% "
      f"vs 其他 {cpi_mom.shift(-3)[c7][~gas_surge[c7]].mean():.2f}%")

# [8] 社融脉冲 → 中国 PPI（2015+）
sf = to_m(load("CN_SOCIAL_FINANCING")).resample("MS").sum()  # 月增量
sf_ttm = sf.rolling(12).sum()
sf_imp = sf_ttm.pct_change(12)
c8 = sf_imp.dropna().index.intersection(cn_ppi.shift(-6).dropna().index)
r8 = np.corrcoef(sf_imp[c8], cn_ppi.shift(-6)[c8])[0, 1]
print(f"\n[8] 社融TTM增速 → 6个月后中国PPI（{c8[0].date()}→{c8[-1].date()}）")
print(f"    相关 r={r8:+.2f}  当前社融脉冲 {sf_imp.dropna().iloc[-1]*100:+.1f}%")
# 领先月数扫描
best = None
for lag in range(0, 13, 3):
    a = sf_imp.shift(lag)
    cc = a.dropna().index.intersection(cn_ppi.dropna().index)
    rr = np.corrcoef(a[cc], cn_ppi[cc])[0, 1]
    if best is None or abs(rr) > abs(best[1]):
        best = (lag, rr)
print(f"    最优领先 {best[0]} 个月 r={best[1]:+.2f}")

# [9] 国房景气 → 铜价/PPI（1998+）
re_idx = to_m(load("CN_REALESTATE_INDEX"))
re_yoy = re_idx.pct_change(12) * 100
cu = to_m(load("HG=F")) if len(load("HG=F")) else None
c9 = re_yoy.dropna().index.intersection(cn_ppi.shift(-6).dropna().index)
r9 = np.corrcoef(re_yoy[c9], cn_ppi.shift(-6)[c9])[0, 1]
print(f"\n[9] 国房景气同比 → 6个月后中国PPI r={r9:+.2f}（{c9[0].date()}→{c9[-1].date()}）")
print(f"    当前国房景气 {re_idx.dropna().iloc[-1]:.1f}（样本低点 {re_idx.min():.1f} @ {re_idx.idxmin().strftime('%Y-%m')}）")

# [10] Buffett 指标分位 → 此后 5 年股权市值年化（1947+，CORP_EQUITY_MV≈市场回报）
buf = to_q(load("BUFFETT"))
mv = to_q(load("CORP_EQUITY_MV"))
mv_f5y = mv.shift(-20) / mv
c10 = buf.dropna().index.intersection(mv_f5y.dropna().index)
pct10 = buf[c10].rolling(80, min_periods=40).rank(pct=True)
top = pct10 > 0.8
bot = pct10 < 0.2
print(f"\n[10] Buffett 分位 → 此后5年市值年化（{c10[0].date()}→{c10[-1].date()}）")
print(f"    顶部分位: 年化 {((mv_f5y[c10][top].mean())**0.2-1)*100:+.1f}% (n={int(top.sum())})  "
      f"底部分位: {((mv_f5y[c10][bot].mean())**0.2-1)*100:+.1f}% (n={int(bot.sum())})")
print(f"    当前 Buffett {buf.dropna().iloc[-1]:.0f}%（历史区间 {buf.min():.0f}–{buf.max():.0f}%）")

# [11] 盈利收益率 − 10Y（ERP 代理）→ 此后 3 年市值年化
ey = to_q(load("EARNINGS_YIELD"))
gs10q = to_q(to_m(load("GS10")))
erp = ey - gs10q
mv_f3y = mv.shift(-12) / mv
c11 = erp.dropna().index.intersection(mv_f3y.dropna().index)
hi11 = erp[c11] > erp[c11].rolling(60, min_periods=30).median()
print(f"\n[11] ERP代理高于中位 → 此后3年市值年化（{c11[0].date()}→{c11[-1].date()}）")
print(f"    高ERP: {((mv_f3y[c11][hi11].mean())**(1/3)-1)*100:+.1f}% vs 低ERP: "
      f"{((mv_f3y[c11][~hi11].mean())**(1/3)-1)*100:+.1f}%  当前ERP {erp.dropna().iloc[-1]:+.1f}pp")

# [12] 实际政策利率 >2% → 12个月衰退（1971+）——2022 假阳性解药检验
rpr = to_m(load("REAL_POLICY_RATE"))
hot12 = rpr > 2
c12 = hot12.dropna().index.intersection(rec_f12.dropna().index)
print(f"\n[12] 实际政策利率>2% → 12个月衰退（{c12[0].date()}→{c12[-1].date()}）")
print(f"    高实际利率命中率 {(rec_f12[c12][hot12[c12]]>0).mean()*100:.0f}% (n={int(hot12[c12].sum())}) "
      f"vs 其他 {(rec_f12[c12][~hot12[c12]]>0).mean()*100:.0f}%  当前 {rpr.dropna().iloc[-1]:+.2f}%")
seg22 = rpr.loc["2022-06":"2023-12"]
print(f"    2022-06→2023-12 实际利率范围 {seg22.min():+.2f}~{seg22.max():+.2f}%（负→正的过渡期）")

# [13] 产出缺口 → CPI 上行（1950+）
gap = to_q(load("OUTPUT_GAP"))
cpi_q = to_q(cpi)
cpi_f8q = (cpi_q.shift(-8) / cpi_q.shift(-4) - 1) * 100
hot13 = gap > 1
c13 = hot13.dropna().index.intersection(cpi_f8q.dropna().index)
base13 = cpi_q.pct_change(4).shift(-8) * 100
c13b = gap.dropna().index.intersection(base13.dropna().index)
hot13b = gap[c13b] > 1
print(f"\n[13] 产出缺口>1% → 此后1年CPI加速（{c13[0].date()}→{c13[-1].date()}）")
print(f"    正缺口后 CPI 加速概率 {(base13[c13b][hot13b]>0).mean()*100:.0f}% (n={int(hot13b.sum())}) "
      f"vs 负缺口 {(base13[c13b][~hot13b]>0).mean()*100:.0f}%  当前缺口 {gap.dropna().iloc[-1]:+.1f}%")

# [14] 库存/销售比抬头 → 衰退（1992+）
inv = to_m(load("INV_SALES_RATIO"))
rise14 = inv - inv.rolling(24).min()
hot14 = rise14 > 0.05
c14 = hot14.dropna().index.intersection(rec_f12.dropna().index)
print(f"\n[14] 制造业库存/销售比较2年低点+0.05 → 12个月衰退（{c14[0].date()}→{c14[-1].date()}）")
print(f"    命中率 {(rec_f12[c14][hot14[c14]]>0).mean()*100:.0f}% (n={int(hot14[c14].sum())}) "
      f"vs 其他 {(rec_f12[c14][~hot14[c14]]>0).mean()*100:.0f}%  当前抬升 {rise14.dropna().iloc[-1]:.3f}")

# [15] 建筑许可领先新屋开工（1960+）
perm = to_m(load("PERMITS"))
houst = to_m(load("HOUST"))
best15 = None
for lag in range(0, 13, 3):
    a = perm.pct_change(12).shift(lag)
    b = houst.pct_change(12)
    cc = a.dropna().index.intersection(b.dropna().index)
    rr = np.corrcoef(a[cc], b[cc])[0, 1]
    if best15 is None or abs(rr) > abs(best15[1]):
        best15 = (lag, rr)
print(f"\n[15] 建筑许可同比 → 新屋开工同比：最优领先 {best15[0]} 个月 r={best15[1]:+.2f}")
print(f"    当前许可同比 {(perm.pct_change(12).dropna().iloc[-1])*100:+.1f}%")

# [16] 商业票据余额收缩 → 衰退（1979+）
cp = to_m(load("CP_OUTSTANDING"))
cp_yoy = cp.pct_change(12)
hot16 = cp_yoy < -0.05
c16 = hot16.dropna().index.intersection(rec_f12.dropna().index)
print(f"\n[16] 商业票据余额同比<−5% → 12个月衰退（{c16[0].date()}→{c16[-1].date()}）")
print(f"    命中率 {(rec_f12[c16][hot16[c16]]>0).mean()*100:.0f}% (n={int(hot16[c16].sum())}) "
      f"vs 其他 {(rec_f12[c16][~hot16[c16]]>0).mean()*100:.0f}%  当前 {cp_yoy.dropna().iloc[-1]*100:+.1f}%")

# [17] 调查衰退概率 vs 本平台模型对照（模型史 1991+ 由 API 提供此处略，只看调查自身 AUC）
srv = to_m(load("SURVEY_REC_PROB"))
c17 = srv.dropna().index.intersection(rec_f12.dropna().index)
from sklearn.metrics import roc_auc_score
auc17 = roc_auc_score((rec_f12[c17] > 0).astype(int), srv[c17])
print(f"\n[17] 分析师调查衰退概率对12个月前瞻 AUC={auc17:.2f}（{c17[0].date()}→{c17[-1].date()}）")
print(f"    当前调查概率 {srv.dropna().iloc[-1]:.0f}%（本平台模型 14%）")

print("\nDONE")
