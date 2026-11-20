"""长样本检验 13.0 —— v13 中国传导族。
M1−M2 剪刀差 / M1 失速 / 人民币贬值 J 曲线 / 出口收缩 / CLI_CN / 国房景气→消费。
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


print("=" * 72)
print("长样本检验 13.0 —— v13 中国传导族")
print("=" * 72)

m1 = to_m(load("CN_M1_YOY"))
m2 = to_m(load("CN_M2_YOY"))
ip = to_m(load("CN_IP_YOY"))
ppi = to_m(load("CN_PPI_YOY"))
exp = to_m(load("CN_EXPORTS_YOY_USD"))
usdcny = to_m(load("USDCNY"))
cli = to_m(load("CLI_CN"))
re_state = to_m(load("CN_REALESTATE_INDEX"))
retail = to_m(load("CN_RETAIL_YOY"))
hp = to_m(load("CN_HOUSE_PRICE_1C"))

# [1] M1−M2 剪刀差 <−5pp → 此后 6/12 月工业增加值同比（2008+）
scissors = (m1 - m2).dropna()
common = scissors.index.intersection(ip.index)
sc, ip_ = scissors.reindex(common), ip.reindex(common)
ip_f6 = ip_.shift(-6)
hot1 = sc < -5
c1 = hot1.dropna().index.intersection(ip_f6.dropna().index)
print(f"\n[1] M1−M2 剪刀差 <-5pp → 此后 6 月工业增加值（{c1[0].date()}→{c1[-1].date()}）")
if len(c1) and hot1[c1].any():
    print(f"    IP 均值 {ip_f6[c1][hot1[c1]].mean():.1f}% (n={int(hot1[c1].sum())}) vs 其他 {ip_f6[c1][~hot1[c1]].mean():.1f}%")
    ppi_f6 = ppi.reindex(c1).shift(-6)
    print(f"    PPI 均值 {ppi_f6[c1][hot1[c1]].mean():.1f}% vs {ppi_f6[c1][~hot1[c1]].mean():.1f}%")
print(f"    当前剪刀差 {scissors.iloc[-1]:+.1f}pp（M1 {m1.iloc[-1]:.1f}% / M2 {m2.iloc[-1]:.1f}%）")

# [2] M1 同比 <5% 失速 → 此后 6 月 IP/PPI（2008+）
hot2 = m1 < 5
c2 = hot2.dropna().index.intersection(ip_f6.dropna().index) if len(hot2.dropna()) else []
ip_al = ip.reindex(c2)
ip_f6b = ip_al.shift(-6)
print(f"\n[2] M1 同比 <5% → 此后 6 月工业增加值（2008+）")
if len(c2) and hot2.reindex(c2).any():
    print(f"    IP {ip_f6b[c2][hot2.reindex(c2)[c2]].mean():.1f}% (n={int(hot2.reindex(c2)[c2].sum())}) "
          f"vs 其他 {ip_f6b[c2][~hot2.reindex(c2)[c2]].mean():.1f}%")

# [3] 人民币 3 个月贬值 >2% → 此后 6 月出口（J 曲线）与 PPI（1994+）
cny_d3 = usdcny.pct_change(3) * 100
hot3 = cny_d3 > 2
exp_f6 = exp.shift(-6)
c3 = hot3.dropna().index.intersection(exp_f6.dropna().index)
print(f"\n[3] 人民币 3m 贬值 >2% → 此后 6 月出口同比（{c3[0].date()}→{c3[-1].date()}）")
if len(c3) and hot3[c3].any():
    print(f"    出口 {exp_f6[c3][hot3[c3]].mean():.1f}% (n={int(hot3[c3].sum())}) vs 其他 {exp_f6[c3][~hot3[c3]].mean():.1f}%")
    ppi_f6c = ppi.reindex(c3).shift(-6)
    print(f"    PPI {ppi_f6c[c3][hot3[c3]].mean():.1f}% vs {ppi_f6c[c3][~hot3[c3]].mean():.1f}%（进口成本）")
print(f"    当前 3m 变动 {cny_d3.dropna().iloc[-1]:+.1f}%")

# [4] 出口同比 <0 → 同期与 3 月后 IP（1990+）
hot4 = exp < 0
c4 = hot4.dropna().index.intersection(ip.dropna().index)
ip_f3 = ip.shift(-3)
c4b = hot4.dropna().index.intersection(ip_f3.dropna().index)
print(f"\n[4] 出口同比 <0 → 3 月后工业增加值（{c4b[0].date()}→{c4b[-1].date()}）")
if len(c4b) and hot4.reindex(c4b).any():
    print(f"    IP {ip_f3[c4b][hot4.reindex(c4b)[c4b]].mean():.1f}% (n={int(hot4.reindex(c4b)[c4b].sum())}) "
          f"vs 其他 {ip_f3[c4b][~hot4.reindex(c4b)[c4b]].mean():.1f}%")
    print(f"    （同期 IP {ip[c4][hot4.reindex(c4)[c4]].mean():.1f}% vs {ip[c4][~hot4.reindex(c4)[c4]].mean():.1f}%）")

# [5] CLI_CN <100 且 3 月下行 → 此后 12 月 IP（1990+）
cli_mom3 = cli - cli.shift(3)
hot5 = (cli < 100) & (cli_mom3 < 0)
ip_f12 = ip.shift(-12)
c5 = hot5.dropna().index.intersection(ip_f12.dropna().index)
print(f"\n[5] CLI_CN <100 且 3m 下行 → 此后 12 月工业增加值（{c5[0].date()}→{c5[-1].date()}）")
if len(c5) and hot5[c5].any():
    print(f"    IP {ip_f12[c5][hot5[c5]].mean():.1f}% (n={int(hot5[c5].sum())}) vs 其他 {ip_f12[c5][~hot5[c5]].mean():.1f}%")
print(f"    当前 CLI {cli.iloc[-1]:.1f}（3m 动量 {cli_mom3.iloc[-1]:+.2f}）")

# [6] 国房景气较 3y 高点回落 >3 点 → 此后 12 月社零/一线房价（1998+）
re_gap = re_state - re_state.rolling(36).max()
hot6 = re_gap < -3
retail_f12 = retail.shift(-12)
c6 = hot6.dropna().index.intersection(retail_f12.dropna().index)
print(f"\n[6] 国房景气较 3y 高点回落 >3 点 → 此后 12 月社零（{c6[0].date()}→{c6[-1].date()}）")
if len(c6) and hot6[c6].any():
    print(f"    社零 {retail_f12[c6][hot6[c6]].mean():.1f}% (n={int(hot6[c6].sum())}) vs 其他 {retail_f12[c6][~hot6[c6]].mean():.1f}%")
    hp_f12 = hp.shift(-12)
    c6b = hot6.dropna().index.intersection(hp_f12.dropna().index)
    if len(c6b) and hot6.reindex(c6b).any():
        print(f"    一线房价 {hp_f12[c6b][hot6.reindex(c6b)[c6b]].mean():.1f}% vs {hp_f12[c6b][~hot6.reindex(c6b)[c6b]].mean():.1f}%")
print(f"    当前回落 {re_gap.dropna().iloc[-1]:+.1f} 点（景气 {re_state.iloc[-1]:.1f}）")

print("\nDONE")
