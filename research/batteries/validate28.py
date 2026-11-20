"""检验 28：金十死族切东财后的拼接完整性 + 三项新数据首验。

A. 拼接完整性：九条序列月度粒度无重复期、无缝口断档。
B. Sahm-中国首验：城镇调查失业率 3 月均值相对前 12 月低点的抬升
   （美国 Sahm 衰退规则的中国版），2018-01 起 106 个月。
C. 央行购金潮 vs 金价：央行黄金储备月增量连续买入期开始后的
   金价 12 月前瞻（IMF_GOLD，2017+ 重叠窗口 118 月）。
D. 出口动量：出口同比 >20% 强动量月的上证 6 月前瞻（历史对照
   当前 +35.2%）。

运行：backend/.venv/bin/python3 research/batteries/validate28.py
"""
import sqlite3
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
DB = "/home/muller/git/marco/backend/dev.db"


def load(code) -> pd.Series:
    con = sqlite3.connect(DB)
    q = """SELECT t.timestamp, t.value FROM time_series t
    JOIN series_metadata s ON t.series_id=s.id JOIN indicator i ON s.indicator_id=i.id
    WHERE i.code=? ORDER BY t.timestamp"""
    df = pd.read_sql(q, con, params=(code,))
    con.close()
    s = pd.Series(df["value"].astype(float).values,
                  index=pd.to_datetime(df["timestamp"]).dt.to_period("M"))
    return s[~s.index.duplicated(keep="last")]


print("=" * 72)
print("A. 拼接完整性（九条东财切换序列）")
print("=" * 72)
for code in ["CN_CPI_YOY", "CN_PPI_YOY", "CN_IP_YOY", "CN_PMI_NON_MANUFACTURING",
             "CN_EXPORTS_YOY_USD", "CN_IMPORTS_YOY_USD", "CN_TRADE_BALANCE_USD",
             "CN_GDP_YOY", "CN_FX_RESERVES"]:
    s = load(code)
    dup = s.index.duplicated().sum()
    gaps = 0
    if "GDP" in code:
        idx = s.index.to_timestamp()
        expect = pd.date_range(idx.min(), idx.max(), freq="QS")
        gaps = len(set(expect) - set(idx))
    else:
        m = s.index.to_timestamp()
        full = pd.period_range(s.index.min(), s.index.max(), freq="M")
        gaps = len(set(full) - set(s.index))
    print(f"{code:26s} n={len(s):4d} {s.index.min()}→{s.index.max()} "
          f"重复期={dup} 缺口月={gaps} 最新={s.iloc[-1]:.2f}")

print()
print("=" * 72)
print("B. Sahm-中国首验（城镇调查失业率）")
print("=" * 72)
u = load("CN_URBAN_UNEMPLOYMENT")
sh = load("CN_SHCOMP")
sh_fwd6 = sh.shift(-6) / sh - 1

sahm = u.rolling(3).mean() - u.rolling(12).min()
trig = sahm >= 0.5
print(f"样本 {u.index.min()}→{u.index.max()} n={len(u)}，失业率区间 "
      f"{u.min():.1f}~{u.max():.1f}%，当前 {u.iloc[-1]:.1f}%")
print(f"Sahm 触发月（≥0.5pp）: {list(trig[trig].index.astype(str))}")
valid = trig & sh_fwd6.notna()
if valid.sum() > 0:
    r_on = sh_fwd6[valid]
    r_off = sh_fwd6[~trig & sh_fwd6.notna()]
    print(f"触发月 n={valid.sum()} 上证6月前瞻: 中位 {r_on.median():+.1%} 均值 {r_on.mean():+.1%}")
    print(f"未触发 n={len(r_off)} 上证6月前瞻: 中位 {r_off.median():+.1%} 均值 {r_off.mean():+.1%}")
    # 剔除新冠（2020 全年），触发月索引对齐
    nocov = pd.Series(~valid.index.astype(str).str.startswith("2020"), index=valid.index)
    r_on2 = sh_fwd6[valid][nocov]
    print(f"剔除 2020 后触发月 n={len(r_on2)}: 中位 {r_on2.median():+.1%}" if len(r_on2) else "剔除后无触发月")
cur_sahm = sahm.iloc[-1]
print(f"当前 Sahm 值 {cur_sahm:+.2f}pp（{u.iloc[-1]}% vs 12月低 {u.rolling(12).min().iloc[-1]:.1f}%）")

print()
print("=" * 72)
print("C. 央行购金潮 vs 金价（2017+ 重叠窗口）")
print("=" * 72)
gold_res = load("CN_GOLD_RESERVES")
gp = load("IMF_GOLD")
gp_fwd12 = gp.shift(-12) / gp - 1
d = gold_res.diff()
overlap = d.loc["2017":].index.intersection(gp.index)
buy = d.loc[overlap] > 0
print(f"重叠 {overlap.min()}→{overlap.max()} n={len(overlap)}，"
      f"买入月 {buy.sum()}（{(buy.mean()):.0%}）")
# 连续买入 ≥6 个月的"购金潮"起点
streak = []
run = 0
for i, b in zip(overlap, buy):
    if b:
        run += 1
        if run == 6:
            streak.append(i)
    else:
        run = 0
print(f"购金潮起点（连续≥6月买入）: {[str(s) for s in streak]}")
for s0 in streak:
    r = gp_fwd12.get(s0 + 11) if s0 + 11 in gp_fwd12.index else None
    lab = gp_fwd12.loc[s0] if s0 in gp_fwd12.index else None
    print(f"  起点 {s0}: 起点后 12 月金价收益 {lab if lab is None else f'{lab:+.1%}'}")
allbuy = buy & gp_fwd12.loc[overlap].notna()
r_buy = gp_fwd12.loc[overlap][allbuy]
r_nobuy = gp_fwd12.loc[overlap][~buy & gp_fwd12.loc[overlap].notna()]
print(f"买入月金价12月前瞻: 中位 {r_buy.median():+.1%} (n={len(r_buy)}) | "
      f"非买入月: {r_nobuy.median():+.1%} (n={len(r_nobuy)})")
print(f"近 12 月央行购金 {d.iloc[-12:].sum():.0f} 万盎司；当前总储备 {gold_res.iloc[-1]:.0f}")

print()
print("=" * 72)
print("D. 出口动量（当前 +35.2%）与上证")
print("=" * 72)
ex = load("CN_EXPORTS_YOY_USD")
sh_fwd3 = sh.shift(-3) / sh - 1
hi = (ex > 20) & sh_fwd3.notna()
lo = (ex < 0) & sh_fwd3.notna()
mid = (~((ex > 20) | (ex < 0))) & sh_fwd3.notna()
print(f"出口>20% 月 n={hi.sum()}: 上证3月中位 {sh_fwd3[hi].median():+.1%}")
print(f"出口<0%  月 n={lo.sum()}: 上证3月中位 {sh_fwd3[lo].median():+.1%}")
print(f"中间区间  n={mid.sum()}: 上证3月中位 {sh_fwd3[mid].median():+.1%}")
print(f"当前出口同比 {ex.iloc[-1]:+.1f}%，处 {np.mean(ex < ex.iloc[-1]):.0%} 分位（2008+）")

# 28b 注记：PPI 5.7% 已连续回升 —— 顺手看 PPI 动量与上证（中国版"盈利周期"）
ppi = load("CN_PPI_YOY")
ppi_up = (ppi.diff(3) > 1.5) & sh_fwd6.notna()
ppi_dn = (ppi.diff(3) < -1.5) & sh_fwd6.notna()
print(f"\n[28b] PPI 3月上行>1.5pp n={ppi_up.sum()}: 上证6月中位 {sh_fwd6[ppi_up].median():+.1%} | "
      f"下行 n={ppi_dn.sum()}: {sh_fwd6[ppi_dn].median():+.1%}")
print(f"当前 PPI {ppi.iloc[-1]:+.1f}%（3月变化 {ppi.iloc[-1]-ppi.iloc[-4]:+.1f}pp）")
