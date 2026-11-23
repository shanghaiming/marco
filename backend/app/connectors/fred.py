"""FRED (St. Louis Fed) connector."""
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation

import httpx

from app.connectors.base import BaseConnector, IndicatorDef, Observation

FRED_BASE = "https://api.stlouisfed.org/fred"


# Curated set: rates, inflation, GDP, employment, treasuries, FX, balance sheet
_CATALOG: list[IndicatorDef] = [
    IndicatorDef("FEDFUNDS", "FEDFUNDS", "Fed Funds Effective Rate", "M", "%", "rates", "US"),
    IndicatorDef("DFF", "DFF", "Fed Funds Rate (Daily)", "D", "%", "rates", "US"),
    # US Treasury full curve (daily Constant Maturity - Treasury CMT)
    IndicatorDef("DGS1MO", "DGS1MO", "1-Month Treasury", "D", "%", "yields", "US"),
    IndicatorDef("DGS3MO", "DGS3MO", "3-Month Treasury", "D", "%", "yields", "US"),
    IndicatorDef("DGS6MO", "DGS6MO", "6-Month Treasury", "D", "%", "yields", "US"),
    IndicatorDef("DGS1", "DGS1", "1-Year Treasury", "D", "%", "yields", "US"),
    IndicatorDef("DGS2", "DGS2", "2-Year Treasury", "D", "%", "yields", "US"),
    IndicatorDef("DGS5", "DGS5", "5-Year Treasury", "D", "%", "yields", "US"),
    IndicatorDef("DGS7", "DGS7", "7-Year Treasury", "D", "%", "yields", "US"),
    IndicatorDef("DGS10", "DGS10", "10-Year Treasury", "D", "%", "yields", "US"),
    IndicatorDef("DGS20", "DGS20", "20-Year Treasury", "D", "%", "yields", "US"),
    IndicatorDef("DGS30", "DGS30", "30-Year Treasury", "D", "%", "yields", "US"),
    # International government bond benchmarks (OECD-sourced, monthly via FRED)
    IndicatorDef("IRLTLT01JPM156N", "JP_10Y", "Japan 10-Year Government Bond Yield", "M", "%", "yields", "JP"),
    IndicatorDef("IRLTLT01DEM156N", "DE_10Y", "Germany 10-Year Bund Yield", "M", "%", "yields", "DE"),
    IndicatorDef("IRLTLT01GBM156N", "GB_10Y", "United Kingdom 10-Year Gilt Yield", "M", "%", "yields", "GB"),
    IndicatorDef("IRLTLT01CAM156N", "CA_10Y", "Canada 10-Year Government Bond Yield", "M", "%", "yields", "CA"),
    # International short-term rates (3-month T-bill / money market)
    IndicatorDef("IR3TBB01JPM156N", "JP_3M", "Japan 3-Month Treasury Bill", "M", "%", "rates", "JP"),
    IndicatorDef("IR3TBB01DEM156N", "DE_3M", "Germany 3-Month Treasury Bill", "M", "%", "rates", "DE"),
    # International macro legs for cross-country validation (v102+)
    IndicatorDef("INTDSRJPM193N", "JP_RATE", "Japan Discount / Policy Rate (BOJ)", "M", "%", "rates", "JP"),
    IndicatorDef("JPNCPIALLMINMEI", "JP_CPI", "Japan CPI: All Items", "M", "index", "inflation", "JP"),
    IndicatorDef("CP0000EZ19M086NEST", "EA_HICP", "Euro Area HICP: All Items", "M", "index", "inflation", "EU"),
    IndicatorDef("NIKKEI225", "JP_N225", "Nikkei 225 (FRED mirror, 1949+)", "D", "index", "equity_index", "JP"),
    # OECD share-price indices via FRED mirror (v104 European century panel;
    # monthly but 39-71y deep — yahoo daily indices remain 429-blocked from this host)
    IndicatorDef("SPASTT01GBM661N", "GB_SP", "Share Prices: United Kingdom (OECD, 1957+)", "M", "index", "equity_index", "GB"),
    IndicatorDef("SPASTT01DEM661N", "DE_SP", "Share Prices: Germany (OECD, 1960+)", "M", "index", "equity_index", "DE"),
    IndicatorDef("SPASTT01FRM661N", "FR_SP", "Share Prices: France (OECD, 1955+)", "M", "index", "equity_index", "FR"),
    IndicatorDef("SPASTT01EZM661N", "EZ_SP", "Share Prices: Euro Area (OECD, 1986+)", "M", "index", "equity_index", "EU"),
    # Global commodity prices, IMF PCPS mirror (v105 commodity century panel;
    # uniform 1992-01+ monthly window, USD — panel-consistent across 12 markets)
    IndicatorDef("POILAPSPUSDM", "IMF_OIL", "Global Crude Oil Price (APSP, IMF)", "M", "$/bbl", "commodities", "GL"),
    IndicatorDef("PNGASEUUSDM", "IMF_GASEU", "Global Natural Gas Price, EU (IMF)", "M", "$/MWh", "commodities", "GL"),
    IndicatorDef("PCOALAUUSDM", "IMF_COAL", "Global Coal Price, Australia (IMF)", "M", "$/t", "commodities", "GL"),
    IndicatorDef("PNICKUSDM", "IMF_NICKEL", "Global Nickel Price (IMF)", "M", "$/t", "commodities", "GL"),
    IndicatorDef("PZINCUSDM", "IMF_ZINC", "Global Zinc Price (IMF)", "M", "$/t", "commodities", "GL"),
    IndicatorDef("PIORECRUSDM", "IMF_IRON", "Global Iron Ore Price, 62% Fe (IMF)", "M", "$/dmtu", "commodities", "GL"),
    IndicatorDef("PWHEAMTUSDM", "IMF_WHEAT", "Global Wheat Price (IMF)", "M", "$/mt", "commodities", "GL"),
    IndicatorDef("PMAIZMTUSDM", "IMF_CORN", "Global Corn Price (IMF)", "M", "$/mt", "commodities", "GL"),
    IndicatorDef("PSOYBUSDM", "IMF_SOYBEAN", "Global Soybeans Price (IMF)", "M", "$/mt", "commodities", "GL"),
    IndicatorDef("PSUGAISAUSDM", "IMF_SUGAR", "Global Sugar Price, No.11 World (IMF)", "M", "cents/lb", "commodities", "GL"),
    IndicatorDef("PCOTTINDUSDM", "IMF_COTTON", "Global Cotton Price, Cotlook A (IMF)", "M", "$/kg", "commodities", "GL"),
    IndicatorDef("PALUMUSDM", "IMF_ALUM", "Global Aluminum Price (IMF, 1992+ deep mirror)", "M", "$/t", "commodities", "GL"),
    IndicatorDef("T10YIE", "T10YIE", "10-Year Breakeven Inflation", "D", "%", "inflation", "US"),
    # Inflation swaps / breakeven term structure (TIPS-derived, daily)
    IndicatorDef("T5YIE", "T5YIE", "5-Year Breakeven Inflation", "D", "%", "inflation", "US"),
    IndicatorDef("T5YIFR", "T5YIFR", "5-Year Forward Inflation Expectation", "D", "%", "inflation", "US"),
    IndicatorDef("T5YIFRM", "T5YIFRM", "5Y5Y Forward Inflation Expectation Rate", "D", "%", "inflation", "US",
                  description="Forward 5-year inflation rate starting 5 years ahead. Key Fed/ECB policy anchor."),
    IndicatorDef("T10YIEM", "T10YIEM", "10-Year Breakeven Inflation (Median CPI)", "D", "%", "inflation", "US"),
    # Real yields (TIPS) — direct from Treasury, complement the breakeven view
    IndicatorDef("DFII10", "DFII10", "10-Year TIPS Real Yield", "D", "%", "real_rates", "US"),
    IndicatorDef("DFII5", "DFII5", "5-Year TIPS Real Yield", "D", "%", "real_rates", "US"),
    IndicatorDef("DFII30", "DFII30", "30-Year TIPS Real Yield", "D", "%", "real_rates", "US"),
    IndicatorDef("CPIAUCSL", "CPIAUCSL", "CPI All Urban Consumers", "M", "index", "inflation", "US"),
    IndicatorDef("CPILFESL", "CPILFESL", "Core CPI (less food & energy)", "M", "index", "inflation", "US"),
    IndicatorDef("PCEPI", "PCEPI", "PCE Price Index", "M", "index", "inflation", "US"),
    IndicatorDef("PCEPILFE", "PCEPILFE", "Core PCE Price Index", "M", "index", "inflation", "US"),
    IndicatorDef("GDP", "GDP", "Nominal GDP", "Q", "B$", "gdp", "US"),
    IndicatorDef("GDPC1", "GDPC1", "Real GDP (chained 2017)", "Q", "B$", "gdp", "US"),
    IndicatorDef("UNRATE", "UNRATE", "Civilian Unemployment Rate", "M", "%", "labor", "US"),
    IndicatorDef("PAYEMS", "PAYEMS", "Total Nonfarm Payrolls", "M", "k", "labor", "US"),
    IndicatorDef("DEXUSEU", "DEXUSEU", "USD/EUR Exchange Rate", "D", "rate", "fx", "EU"),
    IndicatorDef("DEXCHUS", "DEXCHUS", "美元/人民币汇率（美联储）", "D", "rate", "fx", "CN"),
    IndicatorDef("DEXJPUS", "DEXJPUS", "JPY/USD Exchange Rate", "D", "rate", "fx", "JP"),
    IndicatorDef("WALCL", "WALCL", "Fed Total Assets", "W", "M$", "balance_sheet", "US"),
    # Volatility, credit, funding — derivatives & stress proxies (daily)
    IndicatorDef("VIXCLS", "VIX", "CBOE Volatility Index (VIX)", "D", "index", "volatility", "US",
                 description="30-day implied volatility on S&P 500 — equity fear gauge."),
    IndicatorDef("BAMLH0A0HYM2", "HY_OAS", "ICE BofA US High Yield OAS", "D", "%", "credit", "US",
                 description="Option-adjusted spread on USD high-yield corporate debt — credit stress."),
    IndicatorDef("BAMLEMHBHYCRPIOAS", "EM_HY_OAS", "ICE BofA Emerging Markets HY OAS", "D", "%", "credit", "EM",
                 description="EM USD-denominated high yield OAS. 原 ID BAMLHE0EHYIOAS 已下线；FRED 的 ICE OAS 历史自 2023-11 起被截断，仅保当下读数。"),
    IndicatorDef("BAMLC0A4CBBB", "IG_BBB_OAS", "ICE BofA BBB US Corp OAS", "D", "%", "credit", "US",
                 description="Investment-grade BBB option-adjusted spread. 原 ID BAMLCC0A4AABBB 已下线；FRED 仅存 2023-11 起窗口。"),
    IndicatorDef("TEDRATE", "TED", "TED Spread (3M LIBOR - 3M T-Bill)", "D", "%", "credit", "US",
                 description="Interbank credit stress. Discontinued after LIBOR 2023; historical only."),
    IndicatorDef("SOFR", "SOFR", "Secured Overnight Financing Rate", "D", "%", "rates", "US",
                 description="Replacement for USD LIBOR; collateralized overnight Treasury repo rate."),
    IndicatorDef("DCOILBRENTEU", "BRENT", "Europe Brent Crude Oil Spot Price", "D", "$/bbl", "commodities", "EU"),
    IndicatorDef("DCOILWTICO", "WTI", "WTI Crude Oil Spot Price", "D", "$/bbl", "commodities", "US"),
    # United Kingdom (partial — BoE direct iadb requires session cookies; FRED carries these)
    IndicatorDef("GBRCPIALLMINMEI", "UK_CPI_YOY", "UK CPI YoY", "M", "%", "inflation", "GB"),
    IndicatorDef("DEXUSUK", "GBPUSD", "GBP/USD Exchange Rate", "D", "rate", "fx", "GB"),
    # --- 长历史与扩展因子（宏观模型 2.0） ---
    IndicatorDef("USREC", "USREC", "NBER 衰退标记（1=衰退月）", "M", "0/1", "gdp", "US"),
    IndicatorDef("INDPRO", "INDPRO", "工业生产指数", "M", "index", "industry", "US"),
    IndicatorDef("HOUST", "HOUST", "新屋开工（年化千套）", "M", "k", "activity", "US"),
    IndicatorDef("GFDEGDQ188S", "US_DEBT_GDP", "美国联邦债务/GDP", "Q", "%", "credit", "US"),
    IndicatorDef("A091RC1Q027SBEA", "US_INT_EXPENSE", "联邦政府利息支出（年化）", "Q", "B$", "credit", "US"),
    IndicatorDef("M2SL", "M2", "M2 货币供应量", "M", "B$", "monetary", "US"),
    IndicatorDef("EXPGS", "US_EXPORTS", "美国商品与服务出口（月）", "M", "B$", "trade", "US"),
    IndicatorDef("IMPGS", "US_IMPORTS", "美国商品与服务进口（月）", "M", "B$", "trade", "US"),
    IndicatorDef("BOPGSTB", "US_TRADE_BALANCE", "美国贸易差额（月）", "M", "B$", "trade", "US"),
    IndicatorDef("AAA", "AAA_YIELD", "穆迪 AAA 公司债收益率", "M", "%", "credit", "US"),
    IndicatorDef("BAA", "BAA_YIELD", "穆迪 BAA 公司债收益率", "M", "%", "credit", "US"),
    IndicatorDef("BAA10YM", "BAA_SPREAD", "穆迪 BAA−10Y 利差（1953 起）", "M", "%", "credit", "US"),
    IndicatorDef("AAA10YM", "AAA_SPREAD", "穆迪 AAA−10Y 利差（1953 起）", "M", "%", "credit", "US"),
    IndicatorDef("GS1", "GS1", "1 年期国债收益率（月频，1953 起）", "M", "%", "yields", "US"),
    IndicatorDef("GS3", "GS3", "3 年期国债收益率（月频，1953 起）", "M", "%", "yields", "US"),
    IndicatorDef("GS5", "GS5", "5 年期国债收益率（月频，1953 起）", "M", "%", "yields", "US"),
    IndicatorDef("GS10", "GS10", "10 年期国债收益率（月频，1953 起）", "M", "%", "yields", "US"),
    # --- 宏观因子 v3：实体 / 信贷 / 财政 / 流动性 / 事件风险 ---
    IndicatorDef("DRTSCILM", "SLOOS", "SLOOS 净收紧比例（C&I 贷款调查）", "Q", "%", "credit", "US",
                 description="联储高级信贷员调查：净百分比银行收紧工商业贷款——信贷供给的衰退领先指标。"),
    IndicatorDef("NFCI", "NFCI", "芝加哥联储全国金融条件指数", "W", "index", "credit", "US",
                 description="105 项金融指标合成；>0 表示低于平均的宽松度收紧（均值0，历史分布1）。"),
    IndicatorDef("ANFCI", "ANFCI", "金融条件指数（增长调整）", "W", "index", "credit", "US"),
    IndicatorDef("STLFSI4", "STLFSI", "圣路易斯联储金融压力指数", "W", "index", "credit", "US"),
    IndicatorDef("ICSA", "ICSA", "初请失业金人数（周，季调）", "W", "k", "labor", "US",
                 description="每周四公布——最高频的官方劳动市场信号，衰退最早的官方预警。"),
    IndicatorDef("UMCSENT", "UMCSENT", "密歇根大学消费者信心", "M", "index", "sentiment", "US",
                 description="1952 年起的通胀预期与信心调查；历史上<60 常见于衰退与滞胀期。"),
    IndicatorDef("PSAVERT", "PSAVERT", "个人储蓄率", "M", "%", "consumer", "US",
                 description="家庭缓冲垫；周期后段储蓄率被消费耗尽（<4%）是晚周期信号。"),
    IndicatorDef("DRCLACBS", "CC_DELINQ", "信用卡拖欠率（银行）", "Q", "%", "consumer", "US",
                 description="家庭资产负债表压力的直接读数，先于消费转弱。"),
    IndicatorDef("TDSP", "HH_DEBT_SERVICE", "家庭偿债支出/可支配收入", "Q", "%", "consumer", "US"),
    IndicatorDef("TCU", "CAP_UTIL", "产能利用率（制造业）", "M", "%", "industry", "US",
                 description="78-79% 是二战后制造业荣枯分界；低于此线为投资周期收缩。"),
    IndicatorDef("CP", "CORP_PROFITS", "企业税后利润（年化）", "Q", "B$", "corporate", "US",
                 description="利润/GDP 是资本开支周期的领先变量。"),
    IndicatorDef("FYFSGDA188S", "US_DEFICIT_GDP", "联邦赤字/GDP（月）", "M", "%", "fiscal", "US",
                 description="1929 年起——大萧条到 2020s 财政脉冲全景；负值=赤字。"),
    IndicatorDef("RSAFSNA", "RETAIL_SALES", "零售与食品服务销售（月）", "M", "M$", "consumer", "US"),
    IndicatorDef("WLRRAL", "RRP", "联储隔夜逆回购余额", "D", "B$", "liquidity", "US",
                 description="过剩流动性的蓄水池；2023-25 从 2.5 万亿抽干是真实紧缩路径。"),
    IndicatorDef("WTREGEN", "TGA", "财政部一般账户余额", "W", "M$", "liquidity", "US"),
    IndicatorDef("WRESBAL", "BANK_RESERVES", "银行准备金余额", "W", "M$", "liquidity", "US"),
    IndicatorDef("TOTBKCR", "BANK_CREDIT", "银行信贷总量", "W", "B$", "credit", "US",
                 description="银行体系资产负债表扩张/收缩——信用创造引擎。"),
    IndicatorDef("DTWEXBGS", "BROAD_DOLLAR", "广义贸易加权美元指数", "D", "index", "fx", "US",
                 description="美元是全球的融资条件：急涨=全球收紧（1982/1997/2008/2015/2022）。"),
    IndicatorDef("USEPUINDXD", "EPU", "经济政策不确定性指数（日频）", "D", "index", "sentiment", "US",
                 description="报纸文本法构建；高不确定性拖累企业投资与雇佣。"),
    IndicatorDef("PPIACO", "PPI", "生产者价格指数（全部商品）", "M", "index", "inflation", "US",
                 description="1913 年起；PPI 是 CPI 的上游传导。"),
    IndicatorDef("DGORDER", "DURABLE_ORDERS", "耐用品新订单（月）", "M", "M$", "corporate", "US"),
    IndicatorDef("CSUSHPINSA", "CS_HPI", "Case-Shiller 全国房价指数", "M", "index", "housing", "US"),
    IndicatorDef("USSTHPI", "US_HPI", "全交易房价指数（季）", "Q", "index", "housing", "US"),
    IndicatorDef("MORTGAGE30US", "MORTGAGE30", "30 年期房贷利率", "W", "%", "housing", "US"),
    IndicatorDef("BOGZ1FL192090005Q", "HH_NET_WORTH", "家庭与非营利组织净资产", "Q", "M$", "wealth", "US",
                 description="财富效应源头：家庭净资产每涨 1 美元，消费约增 3-5 美分。FRED 原始单位为百万美元。"),
    IndicatorDef("CIVPART", "LFPR", "劳动参与率", "M", "%", "labor", "US",
                 description="人口结构与周期叠加；决定潜在增速与薪资通胀。"),
    IndicatorDef("CFNAI", "CFNAI", "芝加哥联储全国活动指数", "M", "index", "activity", "US",
                 description="85 项生产/就业/消费/住房指标合成；三月均值<-0.7 历史上对应衰退。"),
    IndicatorDef("M2V", "M2_VELOCITY", "M2 货币流通速度", "Q", "ratio", "monetary", "US",
                 description="MV=PQ 的 V：2020 放水后 V 崩塌解释了“无通胀”，2021-22 V 回升解释了通胀暴走。"),
    # --- 宏观因子 v4：劳动深层 / 生产率 / CLI / 通胀结构 / 财政螺旋 / 估值 / 能源 ---
    IndicatorDef("JTSJOL", "JOB_OPENINGS", "职位空缺数（JOLTS）", "M", "k", "labor", "US",
                 description="Beveridge 曲线分子：空缺回落是需求降温的第一信号，先于失业率上升。"),
    IndicatorDef("JTSQUR", "QUITS_RATE", "离职率（JOLTS）", "M", "%", "labor", "US",
                 description="自愿离职=劳动市场信心晴雨表；衰退前率先下滑（2007/2019/2025 三次验证）。"),
    IndicatorDef("JTSHIR", "HIRES_RATE", "雇佣率（JOLTS）", "M", "%", "labor", "US",
                 description="雇佣率冷却先于裁员——劳动需求的领先一环。"),
    IndicatorDef("AHETPI", "AHE", "平均时薪（私人部门）", "M", "$", "labor", "US",
                 description="1964 年起；工资-通胀螺旋的核心观测。"),
    IndicatorDef("ECIWAG", "ECI_WAGES", "就业成本指数：工资（私人部门）", "Q", "index", "labor", "US",
                 description="联储青睐的工资指标：构成固定，不受行业结构漂移影响。"),
    IndicatorDef("ECIALLCIV", "ECI_COMP", "就业成本指数：总报酬（民间）", "Q", "index", "labor", "US",
                 description="含福利的总雇佣成本——比时薪更全面的劳动力价格。"),
    IndicatorDef("OPHNFB", "PROD_NFB", "非农生产率（每小时产出）", "Q", "index", "productivity", "US",
                 description="1947 年起；生产率决定潜在增速与实际工资天花板。"),
    IndicatorDef("ULCNFB", "ULC_NFB", "单位劳动成本", "Q", "index", "inflation", "US",
                 description="工资与生产率之差=通胀的核心驱动；ULC 同比>2% 的通胀更顽固。"),
    IndicatorDef("COMPRNFB", "REAL_COMP", "实际时薪报酬", "Q", "index", "labor", "US",
                 description="与生产率增速之差=劳动份额的百年变化。"),
    IndicatorDef("PERMIT", "PERMITS", "建筑许可（年化千套）", "M", "k", "housing", "US",
                 description="新屋开工的领先指标——住宅投资周期的最前端。"),
    IndicatorDef("CORESTICKM159SFRBATL", "STICKY_CORE_CPI", "粘性核心 CPI 同比", "M", "%", "inflation", "US",
                 description="亚特兰大联储：仅含价格调整缓慢的品类；粘性抬头=第二轮回通胀。"),
    IndicatorDef("MEDCPIM158SFRBCLE", "MEDIAN_CPI", "中位数 CPI 同比", "M", "%", "inflation", "US",
                 description="克利夫兰联储：比截尾均值更纯的底层通胀趋势。"),
    IndicatorDef("MICH", "MICH_INFL_1Y", "密歇根 1 年通胀预期", "M", "%", "inflation", "US",
                 description="家庭部门的通胀锚；1978 年起。"),
    IndicatorDef("EXPINF1YR", "CLEVE_INFL_1Y", "克利夫兰 1 年通胀预期", "M", "%", "inflation", "US",
                 description="市场模型隐含的 1 年预期通胀。"),
    IndicatorDef("EXPINF10YR", "CLEVE_INFL_10Y", "克利夫兰 10 年通胀预期", "M", "%", "inflation", "US",
                 description="长期锚监测：10 年预期脱锚是央行最怕的情形。"),
    IndicatorDef("TOTALSL", "CONSUMER_CREDIT", "消费信贷总量", "M", "B$", "consumer", "US",
                 description="1943 年起；家庭加杠杆周期与消费动能。"),
    IndicatorDef("FYOIGDA188S", "US_DEBT_AVG_RATE", "联邦债务平均利率", "M", "%", "fiscal", "US",
                 description="利息螺旋引擎：存量债务滚动重定价，1940 年起。"),
    IndicatorDef("GFDEBTN", "US_DEBT_TOTAL", "联邦债务总额", "Q", "M$", "fiscal", "US",
                 description="公共持有的联邦债务；与 GDP 之比=主权杠杆。"),
    IndicatorDef("NCBEILQ027S", "CORP_EQUITY_MV", "非金融企业股权市值", "Q", "M$", "valuation", "US",
                 description="Z.1 报表；与 GDP 之比即 Buffett 指标——估值周期之锚。"),
    IndicatorDef("DHHNGSP", "NATGAS", "Henry Hub 天然气现货", "D", "$/MMBtu", "commodities", "US",
                 description="公用事业与化工成本冲击源；欧洲气价联动。"),
    IndicatorDef("DGASUSGULF", "GASOLINE", "墨西哥湾汽油批发价", "D", "$/gal", "commodities", "US",
                 description="直接进 CPI 能源分项——通胀预期的高频传导。"),
    IndicatorDef("IORB", "IORB", "准备金利息率 IORB", "D", "%", "rates", "US",
                 description="利率走廊地板；SOFR−IORB 背离=回购市场压力。"),
    IndicatorDef("COMPAPER", "CP_OUTSTANDING", "商业票据余额", "W", "B$", "credit", "US",
                 description="企业短融；2008/2020 断崖=商业票据市场冻结。"),
    IndicatorDef("TOTLL", "BANK_LOANS", "银行贷款与租赁", "W", "B$", "credit", "US",
                 description="比银行信贷总量更纯的信用创造（剔证券）。"),
    IndicatorDef("USALOLITOAASTSAM", "CLI_US", "OECD 综合领先指标：美国", "M", "index", "leading", "US",
                 description="OECD CLI 振幅调整版；<100 且下行=衰退临近。"),
    IndicatorDef("JPNLOLITOAASTSAM", "CLI_JP", "OECD 综合领先指标：日本", "M", "index", "leading", "JP"),
    IndicatorDef("DEULOLITOAASTSAM", "CLI_DE", "OECD 综合领先指标：德国", "M", "index", "leading", "DE"),
    IndicatorDef("GBRLOLITOAASTSAM", "CLI_GB", "OECD 综合领先指标：英国", "M", "index", "leading", "GB"),
    IndicatorDef("CHNLOLITOAASTSAM", "CLI_CN", "OECD 综合领先指标：中国", "M", "index", "leading", "CN",
                 description="1990 年起——外部视角的中国周期时钟。"),
    IndicatorDef("INDLOLITOAASTSAM", "CLI_IN", "OECD 综合领先指标：印度", "M", "index", "leading", "IN"),
    IndicatorDef("OECDLOLITOAASTSAM", "CLI_OECD", "OECD 综合领先指标：整体", "M", "index", "leading", "OECD",
                 description="全球同步周期；1961-2022。"),
    IndicatorDef("GDPPOT", "GDP_POTENTIAL", "潜在 GDP（CBO）", "Q", "B$", "gdp", "US",
                 description="产出缺口=实际/潜在−1；正缺口=过热，负缺口=萧条。"),
    IndicatorDef("RECPROUSM156N", "SURVEY_REC_PROB", "分析师衰退概率调查", "M", "%", "survey", "US",
                 description="专业预测者调查；与本平台 walk-forward 模型互为对照。"),
    IndicatorDef("PCEC96", "REAL_PCE", "实际个人消费支出", "M", "B$", "consumer", "US",
                 description="消费的真实动能（剔除价格）。"),
    IndicatorDef("W875RX1", "REAL_DISP_INCOME", "实际个人可支配收入", "M", "B$", "consumer", "US",
                 description="实际收入决定消费的可持续性。"),
    IndicatorDef("MNFCTRIRSA", "INV_SALES_RATIO", "制造业库存/销售比", "M", "ratio", "activity", "US",
                 description="库存周期相位：比值触底回升=主动去库存→衰退前夜。"),
    # --- v5：财政脉冲 / 资本品消费（房价/订单/利息支出已由旧目录覆盖） ---
    IndicatorDef("IOER", "IOER", "超额准备金利息率 IOER（2008-2021）", "D", "%", "rates", "US",
                 description="IORB 前身。与 SOFR 之差=货币市场压力（2019-09 回购危机的量具）。"),
    IndicatorDef("W006RC1Q027SBEA", "FED_RECEIPTS", "联邦政府总收入", "Q", "B$", "fiscal", "US",
                 description="税收是经济的最诚实现金流记录——衰退前率先转负。"),
    IndicatorDef("FGEXPND", "FED_OUTLAYS_M", "联邦政府总支出", "Q", "B$", "fiscal", "US",
                 description="月频联邦支出（SAAR）。与收入之差=赤字脉冲分子。"),
    IndicatorDef("FGRECPT", "FED_RECEIPTS_M", "联邦政府总收入", "Q", "B$", "fiscal", "US",
                 description="月频联邦收入（SAAR）。税基实时映像。"),
    IndicatorDef("PCEDG", "DURABLES_PCE", "耐用品个人消费", "M", "B$", "consumer", "US",
                 description="利率敏感型消费的分项——最先对加息熄火。"),
    # ---- v10 劳动市场深层（工时/持续期/贝弗里奇分母） ----
    IndicatorDef("AWHMAN", "MFG_WEEKLY_HOURS", "制造业平均每周工时", "M", "hours", "labor", "US",
                 description="1932 年起 94 年长史；雇主先砍工时再砍人——40.5/38.5 是经典荣枯带。"),
    IndicatorDef("UEMPMEAN", "UNEMP_DURATION", "失业平均持续周数", "M", "weeks", "labor", "US",
                 description="1948 年起；找不到工作的人待业多久——劳动市场微观结构恶化仪。"),
    IndicatorDef("CLF16OV", "LABOR_FORCE", "民用劳动力总人数", "M", "k persons", "labor", "US",
                 description="1948 年起；贝弗里奇曲线分母（空缺/失业比）。"),
]


class FREDConnector(BaseConnector):
    """Fetches observations from FRED API."""

    source_code = "fred"

    def __init__(self, api_key: str, timeout: float = 30.0) -> None:
        self.api_key = api_key
        self.timeout = timeout

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    def fetch_series(
        self,
        series_id: str,
        start: date | None = None,
        end: date | None = None,
    ) -> list[Observation]:
        if not self.enabled:
            raise RuntimeError("FREDConnector requires api_key")

        params = {
            "series_id": series_id,
            "api_key": self.api_key,
            "file_type": "json",
        }
        if start:
            params["observation_start"] = start.isoformat()
        if end:
            params["observation_end"] = end.isoformat()

        resp = httpx.get(
            f"{FRED_BASE}/series/observations",
            params=params,
            timeout=self.timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        return [self._parse(o, series_id) for o in data.get("observations", [])]

    @staticmethod
    def _parse(raw: dict, series_id: str) -> Observation:
        ts_str = raw["date"]
        ts = datetime.fromisoformat(ts_str).replace(tzinfo=UTC)
        value_raw = raw.get("value", ".")
        try:
            value = Decimal(value_raw) if value_raw not in {".", ""} else None
        except (InvalidOperation, ValueError):
            value = None
        return Observation(source_series_id=series_id, timestamp=ts, value=value, raw=raw)

    def list_indicators(self) -> list[IndicatorDef]:
        return list(_CATALOG)
