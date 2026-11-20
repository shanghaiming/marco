"""23b：BAA 阈值用 pp 正确口径重跑。"""
import sqlite3
import pandas as pd

DB = "/home/muller/git/marco/backend/dev.db"

def load(code):
    con = sqlite3.connect(DB)
    df = pd.read_sql_query(
        "SELECT t.timestamp AS ds, CAST(t.value AS REAL) AS v FROM time_series t "
        "JOIN series_metadata s ON s.id=t.series_id JOIN indicator i ON i.id=s.indicator_id "
        "WHERE i.code=? ORDER BY t.timestamp", con, params=(code,))
    con.close()
    idx = pd.to_datetime(df["ds"])
    if getattr(idx.dt, "tz", None) is not None:
        idx = idx.dt.tz_localize(None)
    return pd.Series(df["v"].values, index=idx).dropna()

def to_m(s):
    out = s.groupby(s.index.to_period("M")).mean()
    out.index = out.index.to_timestamp()
    return out

rec = to_m(load("USREC"))
rec_f12 = rec.rolling(12).max().shift(-12)
baa = to_m(load("BAA_SPREAD"))
s2 = to_m(load("US_2Y10Y_SPREAD"))
inv = s2 < 0

print("[3'] BAA 利差水平阈值（pp 口径）→ 此后 12 月衰退（1953+，基准 26%）")
for th in (1.5, 1.8, 2.0, 2.4, 2.9):
    h = baa > th
    c = h.dropna().index.intersection(rec_f12.dropna().index)
    print(f"    >{th:.1f}pp: 衰退 {(rec_f12[c][h[c]]>0).mean()*100:.0f}% (n={int(h[c].sum())}) vs 其他 {(rec_f12[c][~h[c]]>0).mean()*100:.0f}%")

print("\n[5'] 联合/单独（pp 口径）")
for name, h in (
    ("BAA>1.8 且倒挂", (baa > 1.8) & inv),
    ("BAA>1.8 单独", baa > 1.8),
    ("仅倒挂（对照）", inv),
):
    h = h.dropna()
    c = h.index.intersection(rec_f12.dropna().index)
    if h[c].any():
        print(f"    {name}: 衰退 {(rec_f12[c][h[c]]>0).mean()*100:.0f}% (n={int(h[c].sum())}) vs 其他 {(rec_f12[c][~h[c]]>0).mean()*100:.0f}%")

# 12m 走扩分档
baa12 = baa - baa.shift(12)
print("\n[4'] BAA 12m 走扩分档 → 12 月衰退")
for lo, hi, name in ((0.75, 99, ">75bp"), (0.5, 0.75, "50~75bp"), (0.25, 0.5, "25~50bp"), (-99, 0.0, "<0 收窄")):
    h = (baa12 > lo) & (baa12 <= hi)
    c = h.dropna().index.intersection(rec_f12.dropna().index)
    if h[c].any():
        print(f"    {name}: 衰退 {(rec_f12[c][h[c]]>0).mean()*100:.0f}% (n={int(h[c].sum())})")

# 当前读数
print(f"\n[当前] BAA {baa.iloc[-1]:.2f}pp（{baa.index[-1].date()}），历史分位 {(baa < baa.iloc[-1]).mean()*100:.0f}%；"
      f"12m 走扩 {(baa.iloc[-1]-baa.iloc[-13])*100:+.0f}bp；倒挂={bool(inv.iloc[-1])}")
