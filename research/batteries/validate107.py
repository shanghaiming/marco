"""检验 107：商品超级周期解剖族——14 商品面板的周期机器拆解（零新数据）。

承接 v105（世纪回报榜/中美镜像）与 v106（美元轴），本族回答实操问题：
商品处在超级周期什么位置、该不该配、配哪类、这轮涨是良性还是恶性。
腿：v105 十四商品等权面板（1992-2026）+ CPIAUCSL（1947+ 平减）+
INDPRO 美国工业生产（1919+）+ CLI_US（1955+）/CLI_CN（1990+）+ ^GSPC。
A. 超级周期结构学：等权指数峰谷编年（时长×振幅）。
B. 相位钟：偏离 60 月均线分带 → 未来 12/36 月回报（超级周期的肉在长窗）。
C. 板块轮动钟：能源/金属/农产品三组相对强弱×周期相位。
D. 个体解剖表：波动/回撤/暴涨频次/动量持续性/实际价格 30 年分位。
E. 油铜识别器：油铜同涨（需求）vs 油涨铜跌（供给冲击）→ 标普前瞻。
F. 铜领先性：铜 12 月 vs INDPRO/CLI 领先-滞后结构。
G. 当前深读：全部尺子打到当月，与 2002-07、2020-22 类比。
运行：backend/.venv/bin/python3 research/batteries/validate107.py
"""
import sqlite3
import warnings

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")
DB = "/home/muller/git/marco/backend/dev.db"

COMMS = ["IMF_GOLD", "IMF_COPPER", "IMF_ALUM", "IMF_NICKEL", "IMF_ZINC", "IMF_IRON",
         "IMF_OIL", "IMF_GASEU", "IMF_COAL", "IMF_WHEAT", "IMF_CORN", "IMF_SOYBEAN",
         "IMF_SUGAR", "IMF_COTTON"]
GROUPS = {"能源": ["IMF_OIL", "IMF_GASEU", "IMF_COAL"],
          "金属": ["IMF_GOLD", "IMF_COPPER", "IMF_ALUM", "IMF_NICKEL", "IMF_ZINC", "IMF_IRON"],
          "农产品": ["IMF_WHEAT", "IMF_CORN", "IMF_SOYBEAN", "IMF_SUGAR", "IMF_COTTON"]}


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


pc = {k: load(k) for k in COMMS}
cpi = load("CPIAUCSL")
ip = load("INDPRO")
cliUS = load("CLI_US")
cliCN = load("CLI_CN")
gspc = load("^GSPC")

gidx = pc["IMF_COPPER"].index
norm = pd.DataFrame({k: v.reindex(gidx) / v.dropna().iloc[0] for k, v in pc.items()})
ew = norm.mean(axis=1)
ew[norm.notna().sum(axis=1) < 12] = float("nan")          # 成分覆盖守卫（v105 教训）
ewR = ew / cpi.reindex(ew.index).ffill()                    # 实际等权（CPI 平减）
gEw = {g: norm[legs].mean(axis=1) for g, legs in GROUPS.items()}
gEw = {g: (s[norm[legs].notna().sum(axis=1) >= max(2, len(legs) - 1)]) for g, (s, legs) in
       zip(gEw.keys(), [(gEw[g], GROUPS[g]) for g in gEw])}  # 组内覆盖守卫

ma60 = ew.rolling(60).mean()
dev = (ew / ma60 - 1) * 100                                # 相位钟：偏离 5 年均线
ewF12 = ew.shift(-12) / ew - 1
ewF36 = ew.shift(-36) / ew - 1
gspcF12 = gspc.shift(-12) / gspc - 1
oil12 = (pc["IMF_OIL"] / pc["IMF_OIL"].shift(12) - 1) * 100
cu12 = (pc["IMF_COPPER"] / pc["IMF_COPPER"].shift(12) - 1) * 100

print()
print("=" * 72)
print("A. 超级周期结构学：等权指数峰谷编年（名义，1992-2026）")
print("=" * 72)
w = ew.dropna()
locmin = (w <= w.shift(1)) & (w < w.shift(-1))
locmax = (w >= w.shift(1)) & (w > w.shift(-1))
pts = [(d, "谷" if locmin[d] else "峰") for d in w.index if (locmin[d] or locmax[d])]
# 只保留摆幅 >10% 的交替转折（去噪）
turns = []
for d, kind in pts:
    if not turns:
        turns.append((d, kind, w[d]))
        continue
    pd_, pk_, pv_ = turns[-1]
    if kind == pk_:
        if (kind == "峰" and w[d] > pv_) or (kind == "谷" and w[d] < pv_):
            turns[-1] = (d, kind, w[d])
    elif abs(w[d] / pv_ - 1) > 0.10:
        turns.append((d, kind, w[d]))
print(f"  等权指数 {w.index[0].date()}→{w.index[-1].date()}（={w.iloc[-1]:.2f}，1992-01=1.00）")
for i in range(1, len(turns)):
    (d0, k0, v0), (d1, k1, v1) = turns[i - 1], turns[i]
    mo = (d1.year - d0.year) * 12 + d1.month - d0.month
    if k1 == "峰" and mo >= 18:
        print(f"  涨 {d0.date()}→{d1.date()} {mo} 个月 **+{(v1 / v0 - 1) * 100:.0f}%**（{k0}→{k1}）")
    elif k1 == "谷" and mo >= 18:
        print(f"  跌 {d0.date()}→{d1.date()} {mo} 个月 **{(v1 / v0 - 1) * 100:.0f}%**（{k0}→{k1}）")

print()
print("=" * 72)
print("B. 相位钟：偏离 60 月均线分带 → 等权未来 12/36 月（超级周期的肉在长窗）")
print("=" * 72)
bands = (("深坑 <-25%", dev < -25), ("冷带 -25~-8%", (dev >= -25) & (dev < -8)),
         ("中性 ±8%", (dev >= -8) & (dev <= 8)), ("热带 +8~+25%", (dev > 8) & (dev <= 25)),
         ("过热 >+25%", dev > 25))
for lab, mm in bands:
    q = pd.concat([ewF12, ewF36], axis=1, keys=["f12", "f36"]).loc[mm.dropna().index].dropna()
    mm2 = mm.reindex(q.index)
    if mm2.sum() >= 6:
        print(f"  {lab:13s} n={mm2.sum():3d}: 12 月后 {q.loc[mm2, 'f12'].median():+6.1%}/{q.loc[mm2, 'f12'].gt(0).mean():.0%}"
              f" | 36 月后 {q.loc[mm2, 'f36'].median():+6.1%}/{q.loc[mm2, 'f36'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("C. 板块轮动钟：能源/金属/农产品相对强弱×周期相位")
print("=" * 72)
ge = pd.DataFrame({g: s.dropna() for g, s in gEw.items()})
rs = pd.DataFrame({g: ge[g] / ge.mean(axis=1) for g in ge.columns}).dropna()
rs12 = rs.pct_change(12) * 100
for era, a, b in (("2002-07 超级周期", "2002-01", "2007-12"), ("2011-16 熊", "2011-01", "2016-12"),
                  ("2020-22 疫情周期", "2020-04", "2022-12"), ("2023-26 当代", "2023-01", "2026-12")):
    seg = rs12.loc[a:b].dropna()
    if len(seg) > 12:
        lead = seg.mean().idxmax()
        print(f"  {era:16s}: 年化相对强弱 能源 {seg['能源'].mean():+.1f}% × 金属 {seg['金属'].mean():+.1f}%"
              f" × 农产品 {seg['农产品'].mean():+.1f}% → 领涨 **{lead}**")
cur = rs12.iloc[-1]
print(f"  当前相对强弱 12 月：能源 {cur['能源']:+.1f}% × 金属 {cur['金属']:+.1f}% × 农产品 {cur['农产品']:+.1f}%")

print()
print("=" * 72)
print("D. 个体解剖表：波动/回撤/暴涨频次/动量持续性/实际价格 30 年分位")
print("=" * 72)
rows = []
for k in COMMS:
    s = pc[k].dropna()
    r = s / cpi.reindex(s.index).ffill()
    yoy = (s / s.shift(12) - 1) * 100
    m12 = yoy.dropna()
    runmax = s.cummax()
    mdd = (s / runmax - 1).min() * 100
    ar1 = m12.autocorr(lag=12) if len(m12) > 24 else np.nan
    pct30 = (r < r.iloc[-1]).mean() * 100
    rows.append((k.replace("IMF_", ""), yoy.std() * np.sqrt(1), mdd, (m12 > 50).sum(), (m12 < -30).sum(), ar1, pct30))
dfD = pd.DataFrame(rows, columns=["商品", "12月波动%", "最大回撤%", "暴涨月数>50%", "崩月数<-30%", "动量AR1", "实际价30年分位"])
dfD = dfD.set_index("商品").round(2)
print(dfD.sort_values("实际价30年分位", ascending=False).to_string())

print()
print("=" * 72)
print("E. 油铜识别器：需求拉动 vs 供给冲击 → 标普前瞻")
print("=" * 72)
q = pd.concat([oil12.rename("oil"), cu12.rename("cu"), gspcF12.rename("sp")], axis=1).dropna()
states = (("油铜双涨（需求拉动）", (q["oil"] > 15) & (q["cu"] > 15)),
          ("油涨铜跌（供给冲击）", (q["oil"] > 15) & (q["cu"] < -5)),
          ("油跌铜涨（需求修复+供给松）", (q["oil"] < -15) & (q["cu"] > 15)),
          ("油铜双跌（衰退）", (q["oil"] < -15) & (q["cu"] < -15)))
for lab, mm in states:
    if mm.sum() >= 5:
        print(f"  {lab:16s} n={mm.sum():3d}: 标普 12 月后 {q.loc[mm, 'sp'].median():+6.1%}/{q.loc[mm, 'sp'].gt(0).mean():.0%}")
ratio = (pc["IMF_OIL"] / pc["IMF_COPPER"]).dropna()
rq = ratio.rank(pct=True) * 100
qq = pd.concat([rq, gspcF12.reindex(ratio.index)], axis=1, keys=["v", "f"]).dropna()
for lab, mm in (("油/铜比高位 >80 分位", qq["v"] > 80), ("油/铜比低位 <20 分位", qq["v"] < 20)):
    if mm.sum() >= 6:
        print(f"  {lab:14s} n={mm.sum():3d}: 标普 12 月后 {qq.loc[mm, 'f'].median():+6.1%}/{qq.loc[mm, 'f'].gt(0).mean():.0%}")

print()
print("=" * 72)
print("F. 铜领先性：铜 12 月 vs 工业生产/CLI 领先-滞后结构")
print("=" * 72)
ipg = (ip / ip.shift(12) - 1) * 100
for name, tgt in (("美国工业生产 12 月", ipg), ("美国 CLI 12 月", (cliUS / cliUS.shift(12) - 1) * 100),
                  ("中国 CLI 12 月", (cliCN / cliCN.shift(12) - 1) * 100)):
    line = []
    for k in (-6, 0, 6):
        q = pd.concat([cu12.shift(-k), tgt], axis=1).dropna().iloc[:, :]
        line.append(f"lag{k:+d} ρ={q.iloc[:, 0].corr(q.iloc[:, 1]):+.2f}(n={len(q)})")
    print(f"  铜 12 月 → {name}: " + " ".join(line))

print()
print("=" * 72)
print("G. 当前深读（2026-11）")
print("=" * 72)
curDev = dev.dropna().iloc[-1]
curPct = (dev.dropna() < curDev).mean() * 100
since60 = (dev.dropna() > 0).sum()
w0 = ew.dropna()
lastTrough = w0.loc["2019":].idxmin()
moTrough = (w0.index[-1].year - lastTrough.year) * 12 + w0.index[-1].month - lastTrough.month
analog1 = w0.loc["2001-04":"2008-06"].max() / w0.loc["2001-04"].min() - 1
print(f"  等权 {w0.iloc[-1]:.2f} × 相位偏离 {curDev:+.1f}%（历史第 {curPct:.0f} 分位）"
      f" × 距 2019 后谷 {moTrough} 个月（2019 谷后等权 {(w0.iloc[-1] / w0.loc[lastTrough] - 1) * 100:+.0f}%）")
print(f"  油/铜比 {ratio.iloc[-1]:.1f}（{rq.iloc[-1]:.0f} 分位）× 油铜状态：油 {oil12.iloc[-1]:+.0f}% × 铜 {cu12.iloc[-1]:+.0f}%")
r = ewR.dropna()
print(f"  实际等权 35 年累计 {(r.iloc[-1] / r.iloc[0] - 1) * 100:+.0f}%（年化 {(r.iloc[-1] / r.iloc[0]) ** (12 / (len(r) - 1)) - 1:+.1%}/y，与 v105 一致性校验）")
