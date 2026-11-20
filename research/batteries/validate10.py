"""长样本检验 10.0 —— v10 劳动市场深层与收入端。
制造业周工时 / 失业持续期 / 贝弗里奇 V/U / 离职率 / 实际时薪 / 雇佣率。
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
print("长样本检验 10.0 —— v10 劳动市场深层与收入端")
print("=" * 72)

rec = to_m(load("USREC"))
rec_f12 = rec.rolling(12).max().shift(-12)

# [1] 制造业周工时 <40 → 12 个月衰退（1932+）
hrs = to_m(load("MFG_WEEKLY_HOURS"))
hot1 = hrs < 40.0
c1 = hot1.dropna().index.intersection(rec_f12.dropna().index)
print(f"\n[1] 制造业周工时 <40 → 12 个月衰退（{c1[0].date()}→{c1[-1].date()}）")
print(f"    命中率 {(rec_f12[c1][hot1[c1]]>0).mean()*100:.0f}% (n={int(hot1[c1].sum())}) "
      f"vs 其他 {(rec_f12[c1][~hot1[c1]]>0).mean()*100:.0f}%  当前 {hrs.iloc[-1]:.1f}h")
# 梯度
for th in (41.0, 40.5, 40.0, 39.5):
    hot = hrs < th
    cc = hot.dropna().index.intersection(rec_f12.dropna().index)
    print(f"    <{th}: {(rec_f12[cc][hot[cc]]>0).mean()*100:.0f}% (n={int(hot[cc].sum())})", end="")
print()

# [2] 失业平均持续周数较 3 年低点 +20% → 12 个月衰退（1948+）
dur = to_m(load("UNEMP_DURATION"))
dur_rise = dur / dur.rolling(36).min() - 1
hot2 = dur_rise > 0.20
c2 = hot2.dropna().index.intersection(rec_f12.dropna().index)
print(f"\n[2] 失业持续周数较 3y 低点 +20% → 12 个月衰退（{c2[0].date()}→{c2[-1].date()}）")
print(f"    命中率 {(rec_f12[c2][hot2[c2]]>0).mean()*100:.0f}% (n={int(hot2[c2].sum())}) "
      f"vs 其他 {(rec_f12[c2][~hot2[c2]]>0).mean()*100:.0f}%  当前回升 {dur_rise.dropna().iloc[-1]*100:+.0f}%（{dur.iloc[-1]:.1f} 周）")

# [3] 贝弗里奇：V/U 从 12 个月高点回落 >0.5 → 12 个月失业率与衰退（2001+，样本短诚实标注）
jo = to_m(load("JOB_OPENINGS"))
lf = to_m(load("LABOR_FORCE"))
un = to_m(load("UNRATE"))
common = jo.dropna().index.intersection(lf.dropna().index).intersection(un.dropna().index)
vu = (jo / (un / 100.0 * lf)).reindex(common)  # 空缺数/失业人数
vu_d12high = vu - vu.rolling(12).max()
hot3 = vu_d12high < -0.5
un_f12 = un.shift(-12) - un
c3 = hot3.dropna().index.intersection(rec_f12.dropna().index)
print(f"\n[3] 贝弗里奇 V/U 较 12m 高点回落 >0.5 → 12 个月衰退（{c3[0].date()}→{c3[-1].date()}，JOLTS 样本短）")
print(f"    命中率 {(rec_f12[c3][hot3[c3]]>0).mean()*100:.0f}% (n={int(hot3[c3].sum())}) "
      f"vs 其他 {(rec_f12[c3][~hot3[c3]]>0).mean()*100:.0f}%")
c3b = hot3.dropna().index.intersection(un_f12.dropna().index)
print(f"    回落期此后 12 个月失业率变化 {un_f12[c3b][hot3[c3b]].mean():+.2f}pp vs 其他 {un_f12[c3b][~hot3[c3b]].mean():+.2f}pp")
print(f"    当前 V/U {vu.iloc[-1]:.2f}（12m 高点回落 {vu_d12high.iloc[-1]:+.2f}）")

# [4] 离职率较 12m 高点回落 >0.3pp → 12 个月实际零售与衰退（2001+）
q = to_m(load("QUITS_RATE"))
q_dd = q - q.rolling(12).max()
hot4 = q_dd < -0.3
retail = to_m(load("RETAIL_SALES"))
cpi = to_m(load("CPIAUCSL"))
rr = retail / cpi * 100
rr_f12 = rr.shift(-12) / rr - 1
c4 = hot4.dropna().index.intersection(rec_f12.dropna().index)
print(f"\n[4] 离职率较 12m 高点回落 >0.3pp → 12 个月衰退（{c4[0].date()}→{c4[-1].date()}）")
print(f"    命中率 {(rec_f12[c4][hot4[c4]]>0).mean()*100:.0f}% (n={int(hot4[c4].sum())}) "
      f"vs 其他 {(rec_f12[c4][~hot4[c4]]>0).mean()*100:.0f}%  当前回落 {q_dd.iloc[-1]:+.2f}pp（离职率 {q.iloc[-1]:.1f}%）")
c4b = hot4.dropna().index.intersection(rr_f12.dropna().index)
print(f"    回落期此后 12 个月实际零售 {(rr_f12[c4b][hot4[c4b]].mean()*100):+.1f}% vs 其他 {(rr_f12[c4b][~hot4[c4b]].mean()*100):+.1f}%")

# [5] 实际时薪同比 <0 → 12 个月实际零售（1964+）
ahe = to_m(load("AHE"))
real_wage_yoy = ahe.pct_change(12) * 100 - cpi.pct_change(12) * 100
hot5 = real_wage_yoy < 0
c5 = hot5.dropna().index.intersection(rr_f12.dropna().index)
print(f"\n[5] 实际时薪同比 <0 → 此后 12 个月实际零售（{c5[0].date()}→{c5[-1].date()}）")
print(f"    实际零售 {(rr_f12[c5][hot5[c5]].mean()*100):+.1f}% (n={int(hot5[c5].sum())}) "
      f"vs 其他 {(rr_f12[c5][~hot5[c5]].mean()*100):+.1f}%  当前 {real_wage_yoy.dropna().iloc[-1]:+.1f}%")
c5b = hot5.dropna().index.intersection(rec_f12.dropna().index)
print(f"    → 12 个月衰退 {(rec_f12[c5b][hot5[c5b]]>0).mean()*100:.0f}% vs {(rec_f12[c5b][~hot5[c5b]]>0).mean()*100:.0f}%")

# [6] 雇佣率 <3.3% → 12 个月衰退（2001+）
hires = to_m(load("HIRES_RATE"))
hot6 = hires < 3.3
c6 = hot6.dropna().index.intersection(rec_f12.dropna().index)
print(f"\n[6] 雇佣率 <3.3% → 12 个月衰退（{c6[0].date()}→{c6[-1].date()}）")
print(f"    命中率 {(rec_f12[c6][hot6[c6]]>0).mean()*100:.0f}% (n={int(hot6[c6].sum())}) "
      f"vs 其他 {(rec_f12[c6][~hot6[c6]]>0).mean()*100:.0f}%  当前 {hires.iloc[-1]:.2f}%")

print("\nDONE")
