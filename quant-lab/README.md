# quant-lab · A 股指数与基金的量化实验

用真实日线数据做**可复现**的统计观察：预测波动率、检验趋势规则、测量相关性，
并输出一张无需服务器即可打开的 HTML 报告。

> 这不是投资建议。价格方向不可可靠预测，本目录测量的是**风险**（波动率、
> 回撤、相关性）而不是收益。模型结论以样本外检验为准。

## 快速开始

```bat
rem 首次运行会自动抓取数据（东财公开接口，无需 key）
python run_all.py

rem 强制刷新数据缓存
python run_all.py --refresh

rem 只抓数据（缓存到 data/*.csv）
python src/fetch_data.py

rem 截面多因子实验（Sina 市值榜 + 日线，首次约 6-8 分钟）
python run_cross_section.py
python run_cross_section.py --refresh

rem 实时面板（盘中：行情 5s 刷新、模型 45s 重算，浏览器打开 http://127.0.0.1:8765/）
python live/live_server.py --port 8765

rem 目标一：风险工具包（GARCH 波动、20 日区间、回撤、相关性、VaR/ES、15% 目标仓位）
python run_risk.py

rem 目标二：升级版全市场截面（800 只 × 14 因子中性化 + Ridge vs 手写 GBDT，重抓约 12-15 分钟）
python run_xs2.py

rem 目标三原型：ETF 动量轮动（5 只 ETF，月度调仓，5bp/边，约 1-2 分钟）
python run_etf_rotation.py

rem 目标四：模型生产化（scikit-learn HistGradientBoosting + 净化时间序列 CV 调参，约 5-8 分钟）
rem 前置：先把中性化因子面板缓存到 data/xs2_cache.pkl（约 7 分钟；已缓存会跳过），且已安装 .libs 依赖（见下）
python src/xs_cache.py
set PYTHONPATH=.libs && python run_xs3.py

rem 目标五：交易摩擦细化（仓位级回测：整手/税费/滑点/冲击/涨跌停 + ETF 折溢价敏感性，约 30 秒）
python run_frictions.py

rem 口径对齐：95 个预测月（含部分月）vs 94 个完整持有月（约 4 秒，输出 output/window_alignment.json）
rem 前置：data/xs3_preds.pkl（跑过一次 run_xs3.py）与 .libs 依赖（导入 run_xs3 需要 sklearn）
set PYTHONPATH=.libs && python src/window_alignment.py

rem 数据动画：读 xs2 因子缓存与 xs3 预测缓存，生成单文件交互回放（约 5 秒；浏览器打开 output/data_story.html）
rem 前置：data/xs2_cache.pkl（python src/xs_cache.py）与 data/xs3_preds.pkl（跑过一次 run_xs3.py）
python src/build_story.py

rem 静态网站：把首页、方法页、数据动画与全部报告组装进 site/（约 1 秒），然后本地预览
python src/build_site.py
python -m http.server 8770 --directory site
rem 浏览器打开 http://127.0.0.1:8770/ ；也可直接双击 site/index.html（file:// 可开）
```

依赖：Python 3.10+、numpy、pandas。基础实验（run_all / run_cross_section / run_risk / run_xs2 / run_etf_rotation / run_frictions / 实时面板）**不需要** matplotlib / scipy / sklearn；`run_xs3.py` 与口径对齐脚本 `src/window_alignment.py` 需要 `.libs` 里的 scikit-learn（后者导入 run_xs3 的评估函数，不重新训练）。网络除首次抓取外，实时面板需盘中行情。目标三的实盘落地方案摘要已上站（`site/real_trading.html`），完整版见 `docs/real_trading_plan.md`。

`run_xs3.py`（目标四）可选依赖 scikit-learn，装在 `quant-lab/.libs/`（不污染全局，且已被 `.gitignore` 忽略）：

```bat
rem 本机 pip 默认源为清华镜像但缺 scikit-learn 的元数据，下载时显式指定 PyPI；scipy 约 37MB，若超时可换镜像直链
python -m pip download --no-deps -d .wheels -i https://pypi.org/simple scikit-learn scipy joblib threadpoolctl cloudpickle narwhals
python -m pip install --no-index --find-links .wheels --no-deps --target .libs scikit-learn scipy joblib threadpoolctl cloudpickle narwhals
set PYTHONPATH=.libs && python run_xs3.py
```

已实测版本：scikit-learn 1.10.0、scipy 1.18.1、joblib 1.6.0、threadpoolctl 3.8.0、cloudpickle 3.1.3、narwhals 2.31.0（numpy 2.3.5、pandas 3.0.1）。缺 `cloudpickle` 或 `narwhals` 时 `import sklearn` 会失败。

## 目录

| 路径 | 作用 |
| --- | --- |
| `run_all.py` | 端到端入口：抓数 → 建模 → 样本外回测 → 出图 → 报告 |
| `src/fetch_data.py` | 东财 K 线与基金净值抓取，CSV 缓存 |
| `src/models.py` | EWMA、GARCH(1,1)、AR(1)、特征工程、滚动 ridge |
| `src/backtest.py` | 仓位规则、交易成本、绩效与 QLIKE 指标 |
| `src/charts.py` | 零依赖 SVG 折线/区间图 |
| `src/report.py` | 静态 HTML 报告 |
| `run_cross_section.py` | 截面多因子实验入口：因子 → 滚动 Ridge → 分组回测 → 出图 → 报告 |
| `src/fetch_universe.py` | Sina 市值榜与日线抓取，缓存 `data/xs_*.csv` |
| `src/cross_section.py` | 7 因子计算、截面标准化、Ridge 合成、分组回测与 IC 统计 |
| `src/xs_charts.py` | 截面专用图：IC 热力图、分位柱状图、模型结构图 |
| `live/live_server.py` | 实时面板服务：Sina 行情 + 盘中模型重算，`/api/state` |
| `live/index.html` | 实时面板单页（原生 JS 轮询，无外部依赖） |
| `run_risk.py` | 目标一入口：读缓存日线 → 风险指标 → 4 张图 → `risk_report.html` |
| `src/risk_toolkit.py` | GARCH 波动/区间、回撤、滚动相关、VaR/ES、仓位建议等计算 |
| `src/fetch_full.py` | 目标二数据：Sina 市值前 800 榜单 + 雪球前复权日线（增量断点续抓）+ 行业映射 |
| `src/cross_section2.py` | 升级截面：14 因子、中性化（行业+市值）、手写 GBDT 树模型 |
| `run_xs2.py` | 目标二入口：扩张窗口 walk-forward、多段验证、报告 |
| `run_etf_rotation.py` | 目标三原型：ETF 动量轮动（12 月动量 + 200 日均线过滤 + 国债避险） |
| `docs/real_trading_plan.md` | 目标三实盘方案与替代方法（数据源/接口对比、风控、合规、路线） |
| `src/xs_cache.py` | 目标四前置：把 xs2 的中性化月度因子面板缓存到 `data/xs2_cache.pkl`（约 7 分钟） |
| `run_xs3.py` | 目标四入口：sklearn HistGradientBoosting、净化时间序列 CV 调参、Ridge/树/集成对比 |
| `src/frictions.py` | 目标五计算库：仓位级股票回测（整手/费用/滑点/冲击/涨跌停/停牌）与 ETF 摩擦模型 |
| `run_frictions.py` | 目标五入口：10 万/100 万/1000 万/1 亿四个资金规模 + ETF 折溢价敏感性 → 报告 |
| `src/window_alignment.py` | 94/95 个月口径对齐：用与 `run_xs3.py` 相同的评估逻辑分别算 95 个预测月（含部分月）与 94 个完整月 → `output/window_alignment.json` |
| `src/build_story.py` | 数据动画生成器：把 800 只 × 107 月的因子、收益、预测、净值烘焙进单文件 HTML（含自动批注） |
| `src/build_site.py` | 静态网站生成器：写首页、方法页与实盘落地页（`real_trading.html`），并把 `window_alignment.json` 渲染成 94/95 对照表；拷贝数据动画/各报告并注入「返回首页」，生成 `site/` |
| `site/` | 可直接托管的静态网站（`index.html`、`methods.html`、`real_trading.html`、数据动画、7 份报告、`assets/site.css`；约 2.5 MB、12 个文件，入库） |
| `.libs/` | 可选本地依赖（scikit-learn 等，gitignore，不入库） |
| `data/` | 抓取后的 CSV 缓存（可重建） |
| `output/` | 报告、图、指标 JSON、预测 CSV |

## 模型清单

- **EWMA 波动率**（λ=0.94）：一步前方差预测，基准模型。
- **GARCH(1,1)**：方差目标法网格估计 + 局部细化，含持续性 α+β 与长期均值。
- **AR(1)**：日收益自相关及其 t 统计量（用于展示方向不可预测性）。
- **Ridge 回归**：10 个特征（滞后收益、动量、波动、均线差、RSI），每 20 个
  交易日滚动重训，目标为未来 5 日收益。
- **策略**：B&H、MA20/60 趋势、GARCH 15% 波动率目标、Ridge 5 日方向。
- **相关性**：60 日滚动相关（沪深 300 vs 中证 500 / 创业板 / 基金 110022）。
- **区间**：未来 20 日 GARCH 方差外推的 90% 概率区间（零漂移、对数正态近似）。

## 样本外设计

- GARCH 参数只用 2019-12-31 之前的数据估计，之后冻结；2020-01-01 起为样本外。
- Ridge 的每个训练样本都满足「目标期收益已知」，避免未来函数。
- 成本：5 bp / 单位换手（未计冲击成本、税费、基金申赎费）。
- 均线/目标波动等规则参数事先固定，未做参数搜索。

## 截面多因子模型（可视化）

- **样本**：2026-12 时点总市值前 260 的 A 股（Sina 市值榜），剔除历史过短者。
- **因子**（7 个）：12-1 月动量、1 月反转、60 日波动、量比 20/120、RSI14、
  均线偏离（close/MA60−1）、252 日 Beta（对沪深 300）。
- **流程**：月末截面 → 去极值（2.5%/97.5%）→ z-score → 扩张窗口 Ridge
  （α=30，前 12 个可用月为训练期）→ 综合得分 → Q5 多头（前 20%，等权）。
- **回测**：月度调仓、持有 1 个月、成本 10 bp/边×换手；等权全样本为基准。
- **可视化**：IC 热力图、6 个月滚动 IC、分位收益柱、权重演化、模型结构图、
  Q5 vs 等权净值。报告把「模型怎么算的」画出来，而不只给最终曲线。

产物：`output/cross_section_report.html`、`xs_01_ic_heatmap.svg` …
`xs_06_model.svg`、`output/cross_section_metrics.json`。

## 实时面板（盘中展示）

```bat
python live/live_server.py --port 8765
```

- **定位**：只展示、不交易。模型仍是月末换仓；面板展示的是「同一模型在盘中用
  最新价重算后，得分/排名/权重怎么动」，回答「变化可见」。
- **数据流**：Sina 实时行情（`hq.sinajs.cn`，60 只/批，5 s 一轮）→ 把今日现价
  写入当日 bar → 45 s 重算 7 因子截面与 Ridge（扩张窗口、min_train=12）→ 排名、
  权重 Δ、Q5 实时收益。
- **可见的变化**：涨跌家数/中位涨跌/成交额、Q5 实时收益与涨跌只数、持仓表
  （现价、涨跌、得分、排名、Δ排名、Δ得分）、权重条与 Δ、重算事件流。
- **页面**：`http://127.0.0.1:8765/`，数据接口 `GET /api/state`，
  手动触发 `POST /api/model/refresh`。
- **限制**：盘中「现价」不是收盘价；未复权；成本/涨跌停/停牌/冲击成本未计入；
  非交易时段行情冻结在上次快照。不是投资建议。

## 风险工具包（目标一）

`python run_risk.py` 读取 `data/*.csv` 缓存，输出 `output/risk_report.html`、`risk_metrics.json`、`risk_01_vol.svg` … `risk_04_corr.svg`：

- **波动率状态**：GARCH(1,1) 条件波动全样本路径，标出 20% 参考线与当前分位（近 3 年）。
- **未来 20 日 90% 区间**：零漂移、对数正态近似（只描述波动范围，不是方向预测）。
- **回撤**：沪深 300 价格指数口径，当前回撤与历史最大回撤。
- **相关性**：沪深 300 与中证 500 的 60 日滚动相关。
- **风险汇总表**：各资产 GARCH 年化波动、1 日 95% VaR/ES（历史模拟 + 条件正态）、20 日 VaR、15% 目标波动仓位、最大回撤。

## 升级版截面模型 xs2（目标二）

与旧版 `run_cross_section.py` 并存的升级实验，入口 `python run_xs2.py`：

- **数据**：Sina 当前总市值前 800 只 A 股（`data/full_universe.csv`）；雪球前复权日线（`data/full_prices.csv`，2018-01-01 起，增量抓取、可断点续抓）；行业来自雪球 F10（`xq_industries.csv`，少于 5 只的并入「其他」）。重抓用 `python src/fetch_full.py --refresh`。
- **因子**（14 个）：`mom12_1, mom6_1, rev1m, rev1w, vol20, vol60, volratio, rsi14, ma_gap, beta252, skew60, max20, illiq, ind_mom`（`ind_mom` 为同行业其他股票的平均 12-1 月动量）。
- **中性化**：每月对每个因子做截面积 5%/95% 去极值 → z-score → 对 log 市值 + 行业哑变量回归取残差（`neutralise`）。
- **模型**：扩张窗口（前 12 个月训练），每期重新拟合（1）Ridge（闭式解，α=30）；（2）手写梯度提升树（25 棵树、depth 2、lr 0.08，`gbdt_fit`，不依赖 sklearn）；（3）14 因子等权打分基准。样本外从训练满 12 个月后开始（约 2019 年起），月末调仓，成本 10bp/边×换手。
- **评估**：月度截面 Spearman IC、ICIR、t 值、胜率；十分位组合；Q5 多头 vs 等权；多段 walk-forward（训练截止 2022-12-31 / 2023-12-31 / 2024-12-31 / 2025-12-31，各测试随后 12 个月）。
- **产物**：`output/xs2_report.html`、`xs2_metrics.json`、`xs2_01_ic_heatmap.svg` … `xs2_05_model.svg`。
- **注意**：手写树模型是教学/研究级近似（逐特征分箱贪心分裂），不代表生产级 GBDT；universe 为 2026-12 时点名单，存在幸存者偏差；2018 年前数据未使用。

## ETF 动量轮动原型（目标三）

`python run_etf_rotation.py`：5 只 ETF（沪深 300ETF、中证 500ETF、创业板 ETF、黄金 ETF、国债 ETF；纳指 ETF 因 QDII 溢价/未复权瑕疵剔除）月度轮动——

- 每月末：以 252 个交易日（12 个月）动量排序，保留「正动量且收盘价 > 200 日均线」者，取前 2 名等权；没有合格标的则 100% 国债 ETF。
- 成本 5 bp/边 × 换手，月度复利；回测 2019-02 至 2026-12。
- 产物：`output/etf_rotation.html`、`etf_rotation.json`、`etf_01_equity.svg`、`etf_02_drawdown.svg`。
- 更完整的实盘方案（含方案 A 风控叠加、方案 B 指增/FOF 尽调、方案 C 条件单/定投，数据与交易接口对比、合规、模拟盘路线）见 `docs/real_trading_plan.md`。

## 模型生产化实验 xs3（目标四）

先 `python src/xs_cache.py`（约 7 分钟，把 xs2 的中性化月度因子面板缓存到 `data/xs2_cache.pkl`，已存在会跳过），再 `set PYTHONPATH=.libs && python run_xs3.py`（本机约 6 分钟）：

- **修正口径**：xs3 只使用 14 个命名因子（剔除缓存中多余的标准化市值残差列 `size`）。旧版 xs2 实际训练矩阵含这第 15 列，且权重表把 `size` 的系数错标成了 `ind_mom`（已在 `xs2_report.html` 顶部加勘误）；xs2 的旧数字保留为旧口径。
- **模型**（扩张窗口，前 12 个月训练；样本外 95 个月，2019-01 至 2026-11；成本 10bp/边×换手）：
  1. Ridge α=30（固定）；
  2. Ridge CV：每月用净化时间序列 CV 在 `[3, 10, 30, 100, 300, 1000]` 中选 α；
  3. HGB 固定参数（scikit-learn `HistGradientBoostingRegressor`：150 棵、lr 0.06、叶 15、叶最少 100 样本、L2=1）；
  4. HGB CV：每 12 个月在 6 组参数中用净化 CV 选一次（`max_iter/learning_rate/max_leaf_nodes/min_samples_leaf/l2_regularization` 见 `run_xs3.py` 顶部 `HGB_GRID`）；
  5. 集成：Ridge CV 与 HGB CV 预测分别做截面 z 后等权相加。
- **净化 CV**：3 个 12 个月的验证块；训练样本只用到验证块首月前 2 个月（样本 j 的目标是 j→j+1 月收益，避免与验证块重叠）。
- **结果**（95 个样本外月，10bp/边×换手；`xs3_metrics.json` 有全部字段）：

| 模型 | 平均 IC | t 值 | 方向胜率 | 年化收益 | 年化波动 | Sharpe | 最大回撤 | 样本外 R² |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Ridge α=30（固定） | +0.0052 | 0.51 | 50% | +25.19% | 25.97% | 1.00 | -28.1% | 0.00041 |
| Ridge CV（选 α） | +0.0051 | 0.50 | 50% | +25.31% | 25.89% | 1.01 | -28.2% | 0.00042 |
| HGB 固定参数 | -0.0053 | -0.48 | 50% | +25.91% | 27.40% | 0.99 | -32.9% | 0.00012 |
| HGB CV（选参） | -0.0087 | -0.77 | 50% | +25.84% | 27.40% | 0.98 | -30.6% | 0.00004 |
| 集成（Ridge CV + HGB CV，截面 z 后等权） | -0.0021 | -0.18 | 50% | +25.05% | 27.08% | 0.97 | -31.1% | 0.00026 |
| 等权基准（800 只） | — | — | — | +21.62% | 19.98% | 1.08 | -21.0% | — |

  - 所有模型的 IC 都远不显著（|t| < 0.8）；HGB 的 IC 甚至为负。Q5 多头年化 25%–26% 相对等权 +3.4%～+4.3%/年，但波动与回撤明显更大，风险调整后仍不及等权（Sharpe 0.97–1.01 vs 1.08）。"换生产级 sklearn HGB + CV 调参"没有自动带来显著超额。
  - 选参记录：α 在 2019-07 选 1000、2020–2022 多在 30–300、2023 起多为 3（最强收缩）、2026-07 回到 30；HGB 选中网格反复变化（2020: 150 棵 lr 0.06 叶 7；2021–2023: 150 棵 lr 0.03 叶 15 L2=5；2024: 150 棵 lr 0.06 叶 15；2025: 300 棵 lr 0.06 叶 15；2026: 300 棵 lr 0.03 叶 31）。前 24 个月训练样本不足以做 3 折净化 CV，退回默认参数，报告中以「—」标记。
  - 复现：`set PYTHONPATH=.libs && python run_xs3.py`（约 5.5 分钟，训练后把预测缓存到 `data/xs3_preds.pkl`）；之后只改报告/图表可 `python run_xs3.py --reuse`（约 1 秒）。
- **产物**：`output/xs3_report.html`、`xs3_metrics.json`、`xs3_01_ic_heatmap.svg`、`xs3_02_equity.svg`、`xs3_03_ic_bar.svg`。

## 交易摩擦细化（目标五）

`python run_frictions.py`（约 30 秒；读 `data/full_prices.csv` 与 `data/xs2_cache.pkl`）：

- **口径**：Q5 多头（Ridge α=30、14 因子、预测前 20% 等权，约 120 只），信号在月末收盘生成、**下一交易日开盘成交**（T+1），月度调仓。仓位级模拟只结算已满月的 **94 个完整持有月**：信号 2019-01-31 至 2026-10-30，持有 2019-02 至 2026-11，收益日 2019-03-01 至 2026-12-01（`frictions_metrics.json` 的 `n_months=94`、`n_signals=95`、`window` 字段有完整说明）。
- **费用与约束**：100 股整手；佣金万 2.5（每笔最低 5 元，双边）；印花税仅卖出（2023-08-28 前 0.1%、之后 0.05%）；过户费双边（2022-04-29 前 0.002%、之后 0.001%）；滑点单边 5bp；平方根冲击 0.1×60 日 σ×√(委托额/20 日日均成交额)；涨跌停（开盘价触及涨停不能买、跌停不能卖；主板 10%、创业板 2020-08-24 起 20%、科创板 20%）；停牌不能交易、持仓按最近收盘价估值；现金无息。
- **结果**（94 个完整持有月；年化摩擦成本=总成本/平均资金/(月数/12)）：

| 口径 | 年化收益 | 年化波动 | Sharpe | 最大回撤 | 年化摩擦成本 |
| --- | --- | --- | --- | --- | --- |
| 理想零摩擦（无成本/整手/约束） | +27.26% | +29.26% | 0.97 | -27.3% | 0.00% |
| xs2 口径：10bp/边×换手 | +25.89% | +29.26% | 0.93 | -27.5% | 1.10% |
| 精细 10 万 | +5.86% | +5.54% | 1.06 | -3.7% | 1.98% |
| 精细 100 万 | +25.57% | +25.26% | 1.03 | -21.5% | 1.19% |
| 精细 1000 万 | +27.32% | +28.78% | 0.98 | -26.7% | 1.06% |
| 精细 1 亿 | +27.32% | +29.12% | 0.98 | -27.3% | 1.23% |

- **成本分解（年化，占平均资金）**：10 万：佣金 1.70%（最低 5 元/笔对小单很伤）+ 印花 0.12% + 滑点 0.14% = 1.98%；100 万：佣金 0.30% + 印花 0.36% + 滑点 0.50% + 冲击 0.02% = 1.19%；1000 万：0.04% + 0.39% + 0.53% + 0.08% = 1.06%；1 亿：0.03% + 0.39% + 0.54% + **0.27% 冲击** = 1.23%。
- **成交约束**：10 万资金月均只能持有约 25 只（目标约 120 只）、平均现金 82.8%，整手买不起是主要拖累；100 万月均 118 只、现金 13.1%；1000 万 / 1 亿月均 122.7 只、现金 1.5% / 0.5%。各规模涨停未买入约 85 次、跌停未卖出 23–67 次、停牌约 6 次（94 个完整持有月合计）。
- **94 vs 95 个月（口径对齐）**：xs2 / xs3 / 数据动画的月度因子面板最后一个预测月是信号 2026-11-30，它的「次月收益」在数据里只取到末日 2026-12-14（10 个交易日），是部分月，所以 xs2/xs3/动画为 95 个预测月、其中第 95 个不满月；摩擦回测只结算已满月的 94 个月（信号 2019-01 至 2026-10）。该部分月 Q5 毛收益为负：Ridge 固定 α=30 −1.45%、HGB 固定参数 −2.87%、等权 −0.38%。用 `src/window_alignment.py`（与 `run_xs3.py` 相同评估逻辑，月末收盘收益、10bp/边×换手）对齐后：

| 模型 | 95 月 IC (t) | 95 月年化 | 95 月 Sharpe | 94 月 IC (t) | 94 月年化 | 94 月 Sharpe | 94 月最大回撤 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Ridge 固定 α=30 | +0.0052 (0.51) | 25.19% | 1.00 | +0.0067 (0.66) | 25.74% | 1.02 | −28.1% |
| Ridge 净化 CV 选 α | +0.0051 (0.50) | 25.31% | 1.01 | +0.0066 (0.64) | 25.86% | 1.02 | −28.2% |
| HGB 固定参数 | −0.0053 (−0.48) | 25.91% | 0.99 | −0.0037 (−0.34) | 26.70% | 1.01 | −32.9% |
| HGB 每 12 月 CV 选参 | −0.0087 (−0.77) | 25.84% | 0.98 | −0.0074 (−0.65) | 26.55% | 1.00 | −30.6% |
| 集成（Ridge CV + HGB CV） | −0.0021 (−0.18) | 25.05% | 0.97 | −0.0005 (−0.04) | 25.73% | 0.99 | −31.1% |
| 等权基准 800 只 | — | 21.62% | 1.08 | — | 21.90% | 1.09 | −21.0% |

  结论不变：IC 仍远不显著（|t|<0.7），等权 Sharpe 仍最高。对齐结果在 `output/window_alignment.json`（含 `w95` / `w94` 的 IC、t、IR、命中率、绩效、r2、`eq_final`、`last_net`）。
- **ETF 轮动摩擦敏感性**（目标三原型，2019-02 至 2026-12 月）：原型单边 5bp 年化 +15.63%、Sharpe 0.96、最大回撤 -20.8%；精细口径（佣金万 1、最低 5 元 + 2bp 滑点 + 折溢价）在 100 万资金下：折溢价 0/5/10/20bp → +15.70% / +15.51% / +15.33% / +14.96%。10 万/100 万/1000 万/1 亿在 10bp 折溢价下均为 +15.33%（ETF 只建模折溢价，未建模二级市场冲击；真实差异主要在流动性与规模）。
- **产物**：`output/frictions_report.html`、`frictions_metrics.json`、`frictions_01_equity.svg` … `frictions_04_etf_prem.svg`。
- **限制**：涨跌停用开盘价对昨收近似判断，未单独处理 ST（5%）与新股无涨跌幅限制日期；volume 单位未在源数据标注，冲击用 volume×close 作成交额代理；ETF 只有日线收盘价，按月末收盘换仓，略偏乐观。

## 整体数据动画（data_story）

`python src/build_story.py`（约 5 秒；读 `data/xs2_cache.pkl`、`data/xs3_preds.pkl`、`data/full_universe.csv`）→ `output/data_story.html`（约 1.8 MB，单文件、无外部依赖、离线可开）。数据范围：800 只 A 股 × 107 个月（2018-01 至 2026-11，其中前 12 个月为暖场训练期，样本外 95 个月）。

**它补的是什么**：静态报告只给终点数字，动画把「同时发生过什么」摆到同一屏：

- **左：全市场星图**（Canvas 散点）。每点一只股票、逐月过渡。横轴 / 纵轴可在「因子平面（6-1 月动量 z × 60 日波动 z）」与「模型视角（Ridge 得分分位 × 60 日波动 z）」间切换；颜色 = **次月实际收益**（红 ≥ +15%、绿 ≤ -15%，事后复盘用）；点大小 = 2026-12 市值（静态近似）；金色圆环 = Ridge α=30 选中的 Q5（前 20%，样本末 145 只）；灰点 = 次月收益缺失。悬停任一股票看名称、代码、两个坐标、Ridge 得分分位、次月收益、是否在 Q5。
- **右上：净值竞速**。Q5 Ridge α=30、Q5 HGB（CV 选参）、等权 800 只，同口径 10bp/边 × 换手、月度换仓；只有当前月份之前的点才画出。
- **右中：模型月度 IC**。柱 = Ridge α=30 的当月截面 Spearman IC（红正绿负），线 = 累计 ΣIC（右轴）。`|IC|` 常年在 ±0.05 内，个别月份冲到 ±0.3 又反转。
- **右下：因子风向**。当月 14 个因子各自的截面 IC（横轴 ±0.20，超界截断但数字保留真值）。
- **顶部 KPI**：当月有效股票数、个股次月中位收益、上涨占比、截面离散度、Ridge 月度 IC、Q5 Ridge 次月净收益。
- **自动批注**：10 条从数据里算出来的「重点卡」（暖场、起点、Q5 的底色、回撤的形状、最近 6 个月风向、终点等），点击或播放到对应月份会高亮；全部由脚本按数据生成，不是手写旁白。
- **操作**：播放 / 暂停 / 重播、拖动时间轴、0.5× / 1× / 2× / 4× 速度，键盘 `Space` 播放暂停、`←`/`→` 逐月；URL hash 可定位，例如 `data_story.html#m=101&pause=1`（m = 月份序号 0–106，可加 `mode=score`）。

**从动画里能直接读出的几件事**（都是已有证据的重新表达，不是新证据）：

- 终点：Q5 HGB 6.17×、Q5 Ridge 5.92×、等权 800 只 4.71×；而**每月「中位个股」复利只有 0.99×** —— 等权跑赢中位个股是再平衡 + 右偏分布的算术，不是选股。
- Q5 圆环长期偏向右上角（高波动、高动量），样本末平均因子暴露：`vol60 +0.51σ`、`mom6_1 +0.38σ`、`illiq +0.78σ`、`rev1m -0.22σ`。2026-06 单月 IC 最低 -0.289，Q5 当月净收益 -16.74%。
- 回撤的形状：Q5 Ridge 自 2026-05 的 7.66× 跌到 2026-09 的 5.51×（-28.1%），到样本末 2026-11 仍未回到前高；等权加回撤更浅（Sharpe 1.08 > 1.00）。
- 最近 6 个月（2026-06 至 2026-11）因子风向：Beta(252)、60 日波动、RSI14、20 日波动、1 月反转等 IC 都转负，唯一为正的是非流动性因子（+0.070）—— 低波动 / 低 Beta / 反转占优，Q5 恰好在逆风一侧。
- IC 月度标准差约 0.10，均值 +0.005（t≈0.51）；单月 IC 冲到 +0.238（2020-03）或 -0.289（2026-06）都是常见噪声量级，不能当成模型「变强 / 变弱」的信号。

**它不能补的**：动画只重新呈现同一份数据，不改变统计功效（仍是 95 个样本外月、一条市场路径）；幸存者偏差（universe 为 2026-12 时点前 800）、时点偏差（市值/行业为当前快照）、未复权/未计税费与冲击的部分仍沿 xs2/xs3 口径；颜色是**事后**次月收益，不能用于交易。`Q5 Ridge` 用的是固定 α=30 的 `ridge_fix`，`Q5 HGB` 用的是每 12 个月净化 CV 选参的 `hgb_cv`，净值与 `xs3_metrics.json` 一致。

**产物**：`output/data_story.html`（交互成品）、`output/story_metrics.json`（自动批注用到的关键数字，便于复核）、`output/preview_story.gif`（离线预览，可由 Edge headless 逐帧截图重建，不随仓库提交）。

## 静态网站（site/）

`python src/build_site.py` 把已有产物组装成一个**内容优先、版式克制**的静态站点：白底单栏正文、纯文档样式、无图片缩略图、无卡片网格、无外部 CDN。输出到 `site/`（约 2.5 MB，12 个文件，已入库）：

| 页面 | 内容 |
|---|---|
| `site/index.html` | 首页 = 研究简报：一句话结论；1 关键发现（7 条）；2 八组实验总览表；3 实验细节（3.1 方向与波动率、3.2 截面 xs2/xs3、3.3 风险仪表盘、3.4 交易摩擦（含 94 vs 95 个月口径对照表）、3.5 ETF 轮动，各附结果表）；4 14 因子表（定义 + xs2 IC + 近 6 个月 IC）；5 常见误读 7 问；6 边界；7 报告索引（含实盘落地页）；8 复现 |
| `site/methods.html` | 数据与方法：数据来源表；数据文件与产物；股票池与行业；因子定义、公式与中性化；样本外设计与成本口径；模型与调参（Ridge、手写 GBDT、sklearn HGB 6 组网格、净化 CV、集成）；名词速查 18 条；限制 6 条；已知勘误（含 94 vs 95 个月口径对齐）；复现命令与产物（含 `src/window_alignment.py`） |
| `site/real_trading.html` | 目标三 · 实盘落地方案摘要（内容源自 `docs/real_trading_plan.md`）：三个目标定位；方案 A ETF 动量轮动规则与回测表、局限、为什么适合起步；执行清单 5 条；风险叠加模块（波动率目标/回撤熔断/相关性合并/季度复核，均标注为建议、未回测）；方案 B（指增/量化私募/FOF）与 C（半自动与定投）；数据源对比表；交易接口对比表；合规提示；落地路线与合理预期；7 条仍待人工确认的空白点 |
| `site/data_story.html` | 整体数据动画（原样拷贝 `output/data_story.html`，右上角注入「← 返回首页」） |
| `site/xs3_report.html`、`frictions_report.html`、`xs2_report.html`、`risk_report.html`、`etf_rotation.html` | 五份主报告（单文件自包含，右下角注入返回首页） |
| `site/cross_section_report.html`、`report.html` | 初版 260 只截面报告、第一版波动率报告（归档） |
| `site/assets/site.css` | 首页、方法页与实盘落地页共用的一份小样式表（约 4 KB） |

- **构建**：`python src/build_site.py`。每次运行会先清空并重建 `site/`；它读取 `output/data_story.html`、7 份 `output/*_report.html` 与 `output/window_alignment.json`（94/95 口径对照表的数据源），所以**先跑数据动画、各报告与口径对齐脚本（`src/window_alignment.py`），再跑 build_site**。三张自写页面的 HTML 与 CSS 写在 `src/build_site.py` 的 `CSS` / `INDEX` / `METHODS` / `REAL_TRADING` 里，对照表由 `alignment_table()` 从 `window_alignment.json` 动态渲染。
- **预览**：`python -m http.server 8770 --directory site`，浏览器打开 `http://127.0.0.1:8770/`；页面全部用相对链接，直接双击 `site/index.html` 也能离线打开（数据动画的字体与脚本全部内嵌，不联网）。
- **托管**：把 `site/` 整个目录上传到任意静态托管即可（GitHub Pages 可把 `site/` 作为发布目录；对象存储开静态网站首页设为 `index.html`）。所有链接都是相对路径，无服务端依赖。
- **返回首页胶囊**：注入在报告 `</body>` 前固定定位（浅色报告右下角深色胶囊；深色数据动画右上角玻璃胶囊），不影响报告原有内容；注入样式用 `ql-back` 类名隔离。
- **维护提示**：报告或动画内容更新后重跑 `python src/build_site.py` 即可同步；`site/` 是生成物，不建议手动改 `site/*.html`（会被下一次构建覆盖），改 `src/build_site.py` 或对应报告脚本。
- **验证记录**（Edge headless，本机 2026-12-14，填补人工确认项之后）：1280 宽下首页、方法页、实盘落地页与重跑后的 `frictions_report.html` 逐段截图核对——首页 3.4 的 94/95 口径对照表 9 列完整可见、风险仪表盘 9 列完整可见；实盘落地页 10 个章节与全部表格版式正常；页面无失效锚点或相对链接（脚本校验：index 13 个 id / 51 条链接、methods 10 个 id / 18 条链接、real_trading 10 个 id / 25 条链接，全部通过）；8 份注入页均带返回胶囊；本地 8770 服务下 `/`、`/methods.html`、`/real_trading.html`、`/data_story.html`、`/xs3_report.html` 均 HTTP 200。

## 输出

- `output/report.html`：主报告（内嵌全部图与表）。
- `output/00_price_ma.svg` … `04_forecast_fan.svg`：单独图表。
- `output/metrics.json`：所有数字（便于二次分析）。
- `output/predictions.csv`：ridge 的逐日 5 日收益预测。
- `output/latest_forecast.json`：最新 20 日区间上下沿。
- `output/cross_section_report.html`：截面模型报告（IC/分位/权重/净值）。
- `output/xs_01_ic_heatmap.svg` … `xs_06_model.svg`：截面图表。
- `output/cross_section_metrics.json`：截面模型全部数字。
- `output/live_preview.png`：实时面板截图（Edge headless 渲染，非交易时段可复现布局）。
- `output/risk_report.html`、`risk_metrics.json`、`risk_01_vol.svg` … `risk_04_corr.svg`：风险工具包输出。
- `output/xs2_report.html`、`xs2_metrics.json`、`xs2_01_ic_heatmap.svg` … `xs2_05_model.svg`：升级版截面输出。
- `output/etf_rotation.html`、`etf_rotation.json`、`etf_01_equity.svg`、`etf_02_drawdown.svg`：ETF 轮动原型输出。
- `output/window_alignment.json`：94/95 个月口径对齐数字（`w95` / `w94` 两套 IC、t、IR、命中率、绩效、r2、`eq_final`、`last_net`）。
- `output/data_story.html`、`story_metrics.json`、`preview_story.gif`：整体数据动画（交互回放、复核数字、离线预览）。
- `site/`：静态网站（首页 `index.html`、方法页 `methods.html`、实盘落地页 `real_trading.html`、数据动画、7 份报告、`assets/site.css`；12 个文件，约 2.5 MB），由 `src/build_site.py` 生成并入库。
- 实时面板运行时无静态产物，状态在内存；`output/live_server.log` 为服务日志。

## 数据与已知限制

- 数据来自东方财富公开接口（前复权，`fqt=1`）；指数为价格指数，
  不含分红，与全收益指数存在差异。
- 基金净值（110022）为日频 NAV，与指数交易日基本对齐，但存在申赎/估值时点差。
- 收益厚尾、跳空、制度变化（涨跌停、熔断）未建模；GARCH 区间会偏窄。
- 报告只展示一次固定配置的结果，不声称稳定超额收益。
- 截面部分数据来自 Sina（2026-12 采集时东财/腾讯/baostock 被限流）：日线**未复权**，
  除息日有价格跳空，对 12-1 动量影响有限；universe 按当前市值筛选，存在时点选择/
  幸存者偏差；样本期 2017-10 起，样本外 2021-02 起。
- 升级截面 xs2 的日线来自雪球（前复权，2018-01 起），行业来自雪球 F10，universe 为
  2026-12 时点市值前 800（含 2020 年后上市的次新股，其更早历史为空）；仍存在幸存者
  偏差、时点偏差与未计税费/冲击成本的问题；GBDT 为手写近似实现。
- 已知勘误（xs2）：旧版训练矩阵实际为 15 列（14 个命名因子 + 标准化市值残差 `size`），「最新权重」表把 `size` 的系数误标为 `ind_mom`；xs2 的 IC/绩效数字保留为旧口径，修正后的 14 因子口径见 `run_xs3.py` 与 `xs3_report.html`。
- 已知口径差（94 vs 95 个月）：xs2/xs3/数据动画 95 个预测月的最后一个月（信号 2026-11-30）次月收益只到 2026-12-14，是部分月；摩擦回测只结算已满月的 94 个持有月。用 `src/window_alignment.py` 对齐后结论不变（见上文「交易摩擦细化」与 `output/window_alignment.json`）。
- 幸存者/时点偏差只能披露不能消除：universe、市值、行业均为 2026-12 时点快照，回测结果可能优于真实可投资组合；本站不提供实时点历史数据库。
- 实盘落地方案中的风险叠加模块（波动率目标、回撤熔断、相关性合并）与「长期年化 5–10%、回撤 15–25%」预期是方案建议，尚未在本站回测中验证；程序化交易接口开通、报备与资金决策需人工确认。
- 实时面板（`live/`）仍是旧版 7 因子（260 只池），与 xs2/xs3 的 14 因子 800 只口径不同；面板定位只是盘中展示，不参与回测。
