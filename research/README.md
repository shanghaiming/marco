# 研究复算脚本归档

宏观因子研究（v1–v45）的全部 battery / 回填 / 盘点脚本，从 /tmp 归档进
repo 以保复现。结论见 `docs/macro-mental-model.md`（第 15 部分逐族小节
+ 跟踪表）；跟踪表中的"纯复算入口"即指本目录。

## 目录

- `batteries/validateN.py` —— 检验 N.0 长样本 battery。读 `backend/dev.db`，
  直接运行：`backend/.venv/bin/python3 research/batteries/validate17.py`。
  依赖仅 sqlite3/pandas/numpy，不需要 API key（数据库自足）。
- `backfill/backfillN.py` —— 历史回填脚本（FRED/akshare/PBOC）。需要
  环境变量（经 `/tmp/marco_run.sh` 或 docker/.env），改动数据库。
- `inventory/inventoryN.py` —— 数据覆盖盘点（各族的序列长度/起点探明）。

## 脚本 → 结论对照

| 脚本 | 族 | 文档 |
|---|---|---|
| validate2–8 | 曲线/信用/财富/油价/美元等基础族 | 15.1–15.12 |
| validate10–14 | 成本冲击、全球同步族 | 15.13–15.19 |
| validate15/16 | 财富不对称定律、现代免疫 | 15.19/15.20 |
| validate17/24 | 记分卡元验证 1.0/2.0（headline 校准） | 15.21/15.28 |
| validate18 | 中国政策确认器 | 15.22 |
| validate19 | 劳动动量与 Sahm | 15.23 |
| validate20 | 曲线形态族 II | 15.24 |
| validate21/21b | 衰退深度/长度（入场时刻定性） | 15.25 |
| validate22/22b | 中国剪刀差反向定律 | 15.26 |
| validate23/23b | 恐慌与利差阈值（动量有效水平无效） | 15.27 |
| validate24/25/26/27 | 元验证 2.0 / 货币量 / 黄金 / 中国货币量 | 15.28–15.31 |
| validate28 | 金十死族切东财后三首验（PPI 动量反向 / 央行购金 / 出口中性 + Sahm-中国框架） | 15.32 |
| validate29 | 杠杆周期（财政确认器 / 信用脉冲 / Mian-Sufi 中国版反直觉） | 15.33 |
| validate30 | 央行资产负债表（扩表≠宽松 / 乘数极限 / 投放体制切换） | 15.34 |
| validate31 | 中美利差（利率平价失效 / 极值正利差体制） | 15.35 |
| validate32 | 北向资金诚实否定（需网络，样本固化至 2024-08） | 15.36 |
| validate33 | 银行间流动性体制（水平有效动量无效，记分卡第 30 条） | 15.37 |
| validate34 | 股债性价比 ERP（滚动分位估值时钟，记分卡第 31 条） | 15.38 |
| validate35 | 已实现波动率体制（低波平静被打破 + 波动率×估值放大器，记分卡第 32 条） | 15.39 |
| validate36 | VIX 美股镜像（买恐慌成立 + 两条诚实否定 + VRP） | 15.40 |
| validate37 | 日历效应（A 股版 Sell in May 稳健、春季躁动衰减） | 15.41 |
| validate38 | 铜金比（SPX 反向买点稳健、上证翻转否定、金价不兑现） | 15.42 |
| validate39 | 人民币传导（急贬反而 +3.0%、急升/特有升值才是逆风、弱币买点） | 15.43 |
| validate40 | 实际利率×金价（同期负相关 2022+ 更紧反传闻、前瞻正号买点形态） | 15.44 |
| validate41 | 中国股债相关（「债不护股」诚实否定，91% 月份正相关） | 15.45 |
| validate42 | 量能体制（天量/地量单列双否、量价背离第 33 条、条件地量见底） | 15.46 |
| validate43 | 两融杠杆（融资动量零前瞻、担保比例反向第 34 条、强平疼过画像） | 15.47 |
| validate44 | 中国 PMI（荣枯线反向第 35 条、动量零信号、深收缩 episode 幻觉） | 15.48 |
| validate45 | 能源成本冲击（煤油气综合第 36 条已触发、能源急跌正向、PPI 源头互证） | 15.49 |
| validate46 | 螺纹钢建筑周期（需求端温度计 vs 国房景气 +0.47、vs 上证仅 +0.09；螺纹跑输能源 spread 成本挤压与 v45 互证） | 15.50 |

## 注意

- 脚本内的 `DB = ".../backend/dev.db"` 为绝对路径，换机器需改。
- backfill 脚本会写库；battery/inventory 只读。
- FRED 数据缺口：BAML 利差全史已转付费（见 15.27 节注记）。
