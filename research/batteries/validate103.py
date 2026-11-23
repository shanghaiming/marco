"""检验 103：外储长波族——48 年外汇储备×金价×人民币（零新数据，库内深矿）。

腿：CN_FX_RESERVES 外汇储备（1978-12+ 48 年 421 月，亿美元）、
CN_GOLD_RESERVES 央行黄金储备（同跨度，万盎司）、USDCNY 中间价
（1994-03+，811 汇改前后全覆盖）、CN_PBOC_FX_ASSETS 外汇占款（1993+）、
CN_SHCOMP 上证（1990-12+）、CN_TRADE_BALANCE_USD 贸易差额（1990+）、
IMF_GOLD 金价（1992+ 月）、CN_PBOC_BASE_MONEY 基础货币（1993+）。
理论位：外储是新兴市场资产负债表的命门——1997 亚洲危机的死亡机制
（外储耗尽→货币崩）在中国的 48 年活体上：四时代结构、热钱-股市耦合、
外储-汇率传导、IMF 覆盖度、央行购金世纪转向（v28 已做购金→金价脉冲，
本族做储备结构世纪线）。
A. 体制：四时代外储线 + 年代增速 + 金储世纪线 + 金价计份额。
B. 主检 1：外储 12 月变化带 → 上证 12 月前瞻（热钱=牛市燃料？）+ 半样本。
C. 主检 2：外储变化带 → 人民币 12 月变化（流出→贬值传导）。
D. 覆盖度：外储/基础货币带 → 贬值压力（IMF adequacy 代理）。
E. 实验场：1994 汇并轨；2005-07 双顺差牛市；2015-16 万亿防御战；
   三波购金（2015 / 2018-19 / 2022-26）。
F. 大诚实否定：外储水平分位带 → 上证前瞻（水平零信号第七例候选）；
   外储变化 vs 贸易顺差 ρ（只是镜子？）。
G. 当前画像。
运行：backend/.venv/bin/python3 research/batteries/validate103.py
"""
import sqlite3
import warnings

import pandas as pd

warnings.filterwarnings("ignore")
DB = "/home/muller/git/marco/backend/dev.db"


def load(code, how="ME") -> pd.Series:
    con = sqlite3.connect(DB)
    df = pd.read_sql(
        """SELECT t.timestamp, t.value FROM time_series t
        JOIN series_metadata s ON t.series_id=s.id JOIN indicator i ON s.indicator_id=i.id
        WHERE i.code=? ORDER BY t.timestamp""", con, params=(code,))
    con.close()
    ts = pd.to_datetime(df["timestamp"], utc=True)
    if isinstance(ts, pd.Series):
        ts = pd.DatetimeIndex(ts)
    s = pd.Series(df["value"].astype(float).values, index=ts.tz_convert(None)).dropna()
    if how == "D":
        return s[~s.index.duplicated(keep="last")]
    s = s.resample("ME").last()
    s.index = s.index.to_period("M").to_timestamp("M")
    return s[~s.index.duplicated(keep="last")]


fxr = load("CN_FX_RESERVES")           # 亿美元
gld = load("CN_GOLD_RESERVES")          # 万盎司
cny = load("USDCNY")                    # 中间价（日→月）
fxa = load("CN_PBOC_FX_ASSETS")         # 央行外汇占款（亿元）
sh = load("CN_SHCOMP")
trade = load("CN_TRADE_BALANCE_USD")    # 亿美元（月度差额）
gp = load("IMF_GOLD")                   # 美元/盎司
base = load("CN_PBOC_BASE_MONEY")       # 亿元

fx12 = (fxr / fxr.shift(12) - 1) * 100
shF12 = sh.shift(-12) / sh - 1
cnyF12 = (cny.shift(-12) / cny - 1) * 100   # 正=贬值
cny12 = (cny / cny.shift(12) - 1) * 100     # 已实现 12 月变化（正=贬值）
goldVal = gld * 1e4 * gp / 1e8             # 万盎司×盎司价 → 亿美元
goldShare = (goldVal / fxr * 100).dropna()  # 金储/外储 %
cover = (fxr / (base / 7.2) * 100).dropna() # 外储(亿$)/基础货币(亿元,≈7.2 CNY/$)→%

print()
print("=" * 72)
print("A. 体制：四时代外储线 + 年代增速 + 金储世纪线 + 金价份额")
print("=" * 72)
eras = [("稀缺时代", "1978-12", "1994-06"), ("大积累", "1994-07", "2014-06"),
        ("保卫战", "2014-07", "2016-12"), ("稳态+购金", "2017-01", "2026-12")]
for name, a, b in eras:
    seg = fxr.loc[a:b].dropna()
    if len(seg) > 6:
        yrs = (seg.index[-1] - seg.index[0]).days / 365.25
        print(f"  {name:8s} {seg.index[0].date()}→{seg.index[-1].date()}: {seg.iloc[0]:.0f}→{seg.iloc[-1]:.0f} 亿美元"
              f"（年化 {(seg.iloc[-1] / seg.iloc[0]) ** (1 / max(yrs, 0.5)) - 1:+.1%}/y）")
print("外储年代线（亿美元，年末）:", " ".join(
    f"{y}:{fxr.loc[f'{y}-11':'{y}-12' if False else f'{y}-12'].iloc[-1]:.0f}"
    if len(fxr.loc[f"{y}-01":f"{y}-12"]) else "" for y in range(1980, 2027, 5)))
print(f"金储世纪线：1978 {gld.iloc[0]:.0f} 万盎司 → 2000 {gld.loc['2000'].iloc[-1]:.0f}"
      f" → 2015 {gld.loc['2015'].iloc[-1]:.0f} → 当前 {gld.iloc[-1]:.0f}（{gld.index[-1].date()}）")
print(f"金价计份额（金储市值/外储）：2000 {goldShare.loc['2000'].iloc[-1]:.1f}%"
      f" → 2015 {goldShare.loc['2015'].iloc[-1]:.1f}% → 当前 {goldShare.iloc[-1]:.1f}%")

print()
print("=" * 72)
print("B. 主检 1：外储 12 月变化带 → 上证 12 月前瞻（热钱=牛市燃料？）")
print("=" * 72)
q = pd.concat([fx12, shF12], axis=1, keys=["v", "f"]).dropna()
base_med = q["f"].median()
for lab, mm in (("暴增 >+30%", q["v"] > 30), ("流入 +5~30%", (q["v"] > 5) & (q["v"] <= 30)),
                ("稳 ±5%", (q["v"] >= -5) & (q["v"] <= 5)), ("流出 <-10%", q["v"] < -10)):
    if mm.sum() >= 5:
        print(f"  外储 {lab:11s} n={mm.sum():3d}: 上证 12 月 {q.loc[mm, 'f'].median():+6.1%}/{q.loc[mm, 'f'].gt(0).mean():.0%}"
              f" | 超额 vs 基准 {q.loc[mm, 'f'].median() - base_med:+6.1%}")
mid = q.index[len(q) // 2]
for lab, sub in (("前半", q[q.index < mid]), ("后半", q[q.index >= mid])):
    for name, mm in (("暴增", sub["v"] > 30), ("流出", sub["v"] < -10)):
        if mm.sum() >= 3:
            print(f"  {lab} {name}: n={mm.sum():2d}: {sub.loc[mm, 'f'].median():+6.1%}/{sub.loc[mm, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("C. 主检 2：外储变化带 → 人民币 12 月变化（正=贬值；流出→贬值传导）")
print("=" * 72)
qc = pd.concat([fx12, cnyF12], axis=1, keys=["v", "f"]).dropna()
for lab, mm in (("暴增 >+30%", qc["v"] > 30), ("流入 +5~30%", (qc["v"] > 5) & (qc["v"] <= 30)),
                ("稳 ±5%", (qc["v"] >= -5) & (qc["v"] <= 5)), ("流出 <-10%", qc["v"] < -10)):
    if mm.sum() >= 5:
        print(f"  外储 {lab:11s} n={mm.sum():3d}: 人民币 12 月 {qc.loc[mm, 'f'].median():+5.1f}%（贬值幅度）"
              f" | 贬值概率 {(qc.loc[mm, 'f'] > 0).mean():.0%}")

print()
print("=" * 72)
print("D. 覆盖度：外储/基础货币带 → 贬值压力（IMF adequacy 代理）")
print("=" * 72)
qd = pd.concat([cover, cnyF12], axis=1, keys=["v", "f"]).dropna()
p20, p50 = qd["v"].quantile(0.2), qd["v"].quantile(0.5)
for lab, mm in ((f"低覆盖 <{p20:.0f}%", qd["v"] < p20), (f"中覆盖", (qd["v"] >= p20) & (qd["v"] <= p50)),
                (f"高覆盖 >{p50:.0f}%", qd["v"] > p50)):
    if mm.sum() >= 5:
        print(f"  {lab:14s} n={mm.sum():3d}: 12 月人民币 {qd.loc[mm, 'f'].median():+5.1f}% | 贬值概率 {(qd.loc[mm, 'f'] > 0).mean():.0%}")

print()
print("=" * 72)
print("E. 实验场：汇并轨 / 双顺差牛市 / 万亿防御战 / 三波购金")
print("=" * 72)
print(f"  1994 汇并轨：外储 {fxr.loc['1993-12'].iloc[-1]:.0f}→{fxr.loc['1994-12'].iloc[-1]:.0f} 亿美元（+{fx12.loc['1994'].max():.0f}%）"
      f"，中间价 1994 {cny.loc['1994'].iloc[-1]:.2f}（并轨贬值）")
k = sh.index.get_indexer([pd.Timestamp("2005-06-30")], method="ffill")[0]
k2 = sh.index.get_indexer([pd.Timestamp("2007-10-31")], method="ffill")[0]
print(f"  2005-07 双顺差牛市：外储 12 月增速峰 {fx12.loc['2005':'2007'].max():+.0f}% × 上证同期 {sh.iloc[k2] / sh.iloc[k] - 1:+.0%}"
      f"（热钱燃料假说的展示柜）")
k = sh.index.get_indexer([pd.Timestamp("2015-06-30")], method="ffill")[0]
k2 = sh.index.get_indexer([pd.Timestamp("2016-12-31")], method="ffill")[0]
print(f"  2015-16 万亿防御战：外储 {fxr.loc['2014-06'].iloc[-1]:.0f}→{fxr.loc['2016-12'].iloc[-1]:.0f}"
      f"（−{(1 - fxr.loc['2016-12'].iloc[-1] / fxr.loc['2014-06'].iloc[-1]) * 100:.0f}%）× 上证 {sh.iloc[k2] / sh.iloc[k] - 1:+.0%}"
      f" × 人民币 {cny.loc['2016-12'].iloc[-1] / cny.loc['2015-06'].iloc[-1] - 1:+.1%}（811 汇改后三杀）")
for y0, y1, lab in ((2015, 2016, "第一波 2015-16"), (2018, 2019, "第二波 2018-19"), (2022, 2026, "第三波 2022-26")):
    seg = gld.loc[f"{y0}":f"{y1}"].dropna()
    if len(seg) > 12:
        print(f"  购金{lab}：{seg.iloc[0]:.0f}→{seg.iloc[-1]:.0f} 万盎司（+{(seg.iloc[-1] / seg.iloc[0] - 1) * 100:.0f}%）")

print()
print("=" * 72)
print("F. 大诚实否定：外储水平分位带 → 上证；外储变化 vs 贸易顺差 ρ")
print("=" * 72)
qp = pd.concat([fxr, shF12], axis=1, keys=["v", "f"]).dropna()
p80 = qp["v"].quantile(0.8)
for lab, mm in ((f"高位 >{p80 / 1000:.1f} 万亿", qp["v"] > p80), (f"正常 <{p80 / 1000:.1f} 万亿", qp["v"] <= p80)):
    if mm.sum():
        print(f"  外储水平 {lab:14s} n={mm.sum():3d}: 上证 12 月 {qp.loc[mm, 'f'].median():+6.1%}/{qp.loc[mm, 'f'].gt(0).mean():.0%}"
              f"（水平零信号第七例候选）")
tr12 = trade.rolling(12).sum()
jt = pd.concat([fx12, tr12], axis=1, keys=["g", "t"]).dropna()
print(f"  外储 12 月增速 vs 滚动 12 月贸易顺差 ρ={jt['g'].corr(jt['t']):+.2f}（n={len(jt)}，镜子检验）")

print()
print("=" * 72)
print("G. 当前画像")
print("=" * 72)
print(f"外储 {fxr.iloc[-1]:.0f} 亿美元（{fxr.index[-1].date()}）× 12 月 {fx12.iloc[-1]:+.1f}% × 金储 {gld.iloc[-1]:.0f} 万盎司"
      f" × 金价计份额 {goldShare.iloc[-1]:.1f}% × 外储/基础货币 {cover.iloc[-1]:.0f}% × 中间价 {cny.iloc[-1]:.2f}（12 月 {cny12.iloc[-1]:+.1f}%）")
