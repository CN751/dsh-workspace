# -*- coding: utf-8 -*-
"""把 quant-lab 的产物组装成一个可直接托管的静态网站（site/）。

用法：
    python src/build_site.py

设计目标：内容优先、版式克制。
    - 首页 index.html：研究简报（摘要、关键发现、实验总览表、实验细节、因子表、常见误读、边界、报告索引、复现）
    - 方法页 methods.html：数据来源、数据文件、股票池、因子定义、样本外设计、模型与调参、名词速查、限制、勘误、复现
    - 实盘落地页 real_trading.html：目标三方案摘要（规则、执行清单、风险叠加、替代方案、接口对比、合规、路线、待确认）
    - data_story.html 与 7 份 *_report.html：原样拷贝并在页面角落注入「返回首页」
    - 不依赖图片缩略图、字体或 CDN；只有一份很小的 site.css。

输入都在 quant-lab/output/ 下；输出在 quant-lab/site/（每次重建）。
"""
import json
import os
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)          # quant-lab/
OUT = os.path.join(ROOT, "output")
SITE = os.path.join(ROOT, "site")

# ---------------------------------------------------------------- 注入的返回条

BACK_LIGHT = (
    '<a class="ql-back" href="index.html" title="返回 quant-lab 首页">← 返回首页</a>'
    '<style>.ql-back{position:fixed;right:16px;bottom:16px;z-index:2147483647;'
    'font:600 12.5px/1 system-ui,-apple-system,"Segoe UI","Microsoft YaHei",sans-serif;'
    'padding:9px 14px;border-radius:999px;background:#14181f;color:#fff;text-decoration:none;'
    'box-shadow:0 4px 14px rgba(20,24,31,.22)}'
    '.ql-back:hover{background:#1f4e8c}</style>'
)
BACK_DARK = (
    '<a class="ql-back" href="index.html" title="返回 quant-lab 首页">← 返回首页</a>'
    '<style>.ql-back{position:fixed;right:18px;top:14px;z-index:2147483647;'
    'font:600 12.5px/1 system-ui,-apple-system,"Segoe UI","Microsoft YaHei",sans-serif;'
    'padding:7px 13px;border-radius:999px;background:rgba(18,26,44,.86);color:#dbe5f5;'
    'border:1px solid #2b3b58;text-decoration:none}'
    '.ql-back:hover{border-color:#5b7bd8;color:#fff}</style>'
)

REPORT_FILES = [
    "xs3_report.html", "frictions_report.html", "xs2_report.html",
    "risk_report.html", "etf_rotation.html", "cross_section_report.html", "report.html",
]

# ---------------------------------------------------------------- CSS（约 4KB，纯文档风格）

CSS = r"""
:root{--ink:#14181f;--body:#2c3440;--mut:#6b7480;--line:#e3e6ea;--soft:#f6f7f9;--acc:#1f4e8c;--red:#c0392b;--grn:#1e8449}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;background:#fff;color:var(--body);font:16px/1.78 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Hiragino Sans GB","Microsoft YaHei","Noto Sans SC",sans-serif;-webkit-font-smoothing:antialiased}
a{color:var(--acc);text-decoration:none}
a:hover{text-decoration:underline}
.wrap{max-width:800px;margin:0 auto;padding:0 22px}
.wrap.wide{max-width:1040px}
header.top{border-bottom:1px solid var(--line)}
header.top .bar{display:flex;align-items:baseline;justify-content:space-between;gap:14px;padding:16px 0;flex-wrap:wrap}
header.top .name{font-weight:700;color:var(--ink);font-size:15px;letter-spacing:.01em;text-decoration:none;white-space:nowrap}
header.top .name span{color:var(--mut);font-weight:400;margin-left:8px;font-size:13px}
header.top nav{display:flex;gap:18px;flex-wrap:wrap}
header.top nav a{color:var(--body);font-size:13.5px}
header.top nav a:hover{color:var(--acc)}
header.top nav a.here{color:var(--ink);font-weight:600}
.title{padding:46px 0 10px}
.kicker{font-size:11.5px;letter-spacing:.16em;text-transform:uppercase;color:var(--mut);font-weight:600}
h1{font-size:clamp(27px,3.4vw,34px);line-height:1.24;letter-spacing:-.015em;color:var(--ink);margin:10px 0 14px;font-weight:700}
.dek{font-size:17.5px;line-height:1.72;color:#39434f;margin:0 0 10px}
.meta{font-size:12.5px;color:var(--mut);display:flex;gap:6px 18px;flex-wrap:wrap;border-top:1px solid var(--line);padding-top:13px;margin-top:22px}
h2{font-size:22px;color:var(--ink);letter-spacing:-.01em;margin:50px 0 8px;font-weight:700;line-height:1.35}
h2 .no{color:var(--mut);font-weight:500;margin-right:8px;font-variant-numeric:tabular-nums}
h3{font-size:17px;color:var(--ink);margin:30px 0 4px;font-weight:650;line-height:1.45}
h4{font-size:14px;color:var(--ink);margin:22px 0 4px;font-weight:650}
p{margin:8px 0 13px}
ul,ol{padding-left:22px;margin:8px 0 14px}
li{margin-bottom:6px}
strong{color:var(--ink);font-weight:650}
.small{font-size:13px;color:var(--mut)}
.lead{font-size:17px}
hr{border:0;border-top:1px solid var(--line);margin:40px 0}
.toc{margin:24px 0 0;padding:14px 20px 15px;background:var(--soft);border-radius:6px;font-size:14px}
.toc b{font-size:11.5px;letter-spacing:.13em;color:var(--mut);text-transform:uppercase;display:block;margin-bottom:4px}
.toc ol{margin:0;padding-left:20px;columns:2;column-gap:36px}
.toc li{margin-bottom:2px}
@media(max-width:620px){.toc ol{columns:1}}
.key{background:var(--soft);border-left:3px solid var(--acc);padding:16px 22px;margin:22px 0 6px;border-radius:0 6px 6px 0;font-size:16.5px}
.key p{margin:0}
.tablewrap{overflow-x:auto;margin:12px 0 4px}
table{border-collapse:collapse;width:100%;font-size:13px;line-height:1.55;font-variant-numeric:tabular-nums}
th{text-align:left;font-weight:600;color:var(--ink);border-bottom:1.5px solid var(--ink);padding:8px 9px 6px;white-space:nowrap}
td{border-bottom:1px solid var(--line);padding:8px 9px;vertical-align:top}
td.num,th.num{text-align:right;white-space:nowrap}
td.nowrap{white-space:nowrap}
tbody tr:hover{background:#fafbfc}
.tnote{font-size:12.5px;color:var(--mut);margin:6px 0 16px}
.faq dt{font-weight:650;color:var(--ink);margin-top:18px}
.faq dd{margin:4px 0 0}
ol.reports li{margin-bottom:9px}
ol.reports .d{color:var(--mut);font-size:13px}
code{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:12.5px;background:var(--soft);padding:1px 5px;border-radius:4px;color:#1c3f73}
pre{background:var(--soft);border:1px solid var(--line);border-radius:6px;padding:13px 16px;overflow:auto;font-size:12.5px;line-height:1.75;margin:12px 0 6px}
pre code{background:none;padding:0;color:var(--ink)}
footer{border-top:1px solid var(--line);margin-top:56px;padding:20px 0 44px;font-size:12.5px;color:var(--mut)}
footer .row{display:flex;justify-content:space-between;gap:10px 18px;flex-wrap:wrap}
footer p{margin:8px 0 0;max-width:820px;line-height:1.75}
@media(max-width:640px){.title{padding-top:34px}h2{margin-top:40px}
  header.top .bar{gap:8px 0}
  header.top .name span{display:none}
  header.top nav{gap:6px 14px;font-size:12.5px}}
@media(min-width:1000px){.tablewrap{margin-left:-110px;margin-right:-110px}}
@media(min-width:1200px){.tablewrap{margin-left:-180px;margin-right:-180px}}
@media(min-width:1280px){.tablewrap{margin-left:-210px;margin-right:-210px}}
"""

# ---------------------------------------------------------------- 首页

INDEX = r"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>quant-lab · A 股量化实验简报</title>
<meta name="description" content="800 只 A 股 × 107 个月的真实数据实验：方向不可预测，波动率与风险可以；因子 IC 近零，交易摩擦比模型更影响结果。">
<style>__CSS__</style>
</head>
<body>
<header class="top">
  <div class="wrap wide bar">
    <a class="name" href="index.html">quant-lab<span>A 股量化实验</span></a>
    <nav>
      <a class="here" href="index.html">首页</a>
      <a href="#findings">关键发现</a>
      <a href="#experiments">实验总览</a>
      <a href="#factors">因子表</a>
      <a href="methods.html">数据与方法</a>
      <a href="real_trading.html">实盘落地</a>
      <a href="data_story.html">数据动画</a>
    </nav>
  </div>
</header>

<main>
<div class="wrap">
  <div class="title">
    <div class="kicker">Research Brief · 真实数据 · 可复现</div>
    <h1>A 股量化实验简报：哪些能被预测，哪些不能</h1>
    <p class="dek">八组实验、一段可回放的数据动画与一份实盘落地方案，回答同一个问题——在真实日线数据里，<strong>方向、波动率、截面选股、交易摩擦、风险预算</strong>各自有多少可预测性？下面每一张表里的数字，都来自仓库内一条可以直接重跑的命令。</p>
    <div class="meta">
      <span>样本外：2019-01 至 2026-11（95 个预测月，末月为部分月）／2020-01 起（日频）</span>
      <span>摩擦回测：94 个完整持有月</span>
      <span>数据更新至 2026-12-14</span>
      <span>非投资建议</span>
    </div>
    <div class="toc">
      <b>本页目录</b>
      <ol>
        <li><a href="#findings">关键发现</a></li>
        <li><a href="#experiments">八组实验总览</a></li>
        <li><a href="#exp-direction">方向与波动率</a></li>
        <li><a href="#exp-cross">截面模型 xs2 / xs3</a></li>
        <li><a href="#exp-risk">风险仪表盘</a></li>
        <li><a href="#exp-frictions">交易摩擦与资金规模</a></li>
        <li><a href="#exp-etf">ETF 轮动原型</a></li>
        <li><a href="#factors">14 个因子表</a></li>
        <li><a href="#faq">常见误读</a></li>
        <li><a href="#limits">边界</a></li>
        <li><a href="#reports">报告索引</a></li>
        <li><a href="#repro">复现</a></li>
        <li><a href="real_trading.html">实盘落地方案（独立页）</a></li>
      </ol>
    </div>
  </div>

  <div class="key">
    <p><strong>一句话：</strong>在这份数据里，收益的<strong>方向</strong>几乎不可预测，<strong>波动率与风险</strong>却有相当强的可预测性；因子选股的横截面 IC 在统计上与 0 无法区分，而<strong>交易摩擦与整手约束</strong>对最终结果的影响，比换一个模型大得多。</p>
  </div>

  <h2 id="findings"><span class="no">01</span>关键发现</h2>
  <ol>
    <li><strong>方向：统计上等于没有信号。</strong>沪深300 日收益的 AR(1) 系数 0.0256（t=1.38）；把 10 个价量特征交给 Ridge 做未来 5 日收益预测，样本外 R² 为 −2.63%、方向命中率 47.6%。</li>
    <li><strong>波动：可预测，且比简单基准略好。</strong>GARCH(1,1) 的 α=0.075、β=0.920（持续性 0.995）。样本外对已实现方差的预测误差是 20 日滚动窗口的 0.93 倍，QLIKE 损失也最低（−7.965，对滚动窗口 −7.891）。这正是风险工具包只估计波动、区间与仓位，而不猜方向的原因。</li>
    <li><strong>截面选股：IC 近零，换模型也没用。</strong>在 800 只 × 14 因子、95 个样本外月上，Ridge 的平均月度 IC 是 +0.005（t=0.51），调参后的 sklearn 梯度提升树是 −0.009（t=−0.77）。月度 IC 的噪声标准差约 0.10，单月 ±0.3 并不罕见。</li>
    <li><strong>净值曲线却分得开——分的是风险，不是 alpha。</strong>Q5 Ridge 年化 25.2%、等权 800 只 21.6%；但等权波动 20.0%（Q5 26.0%）、最大回撤 −21.0%（Q5 −28.1%），风险调整后 Sharpe 1.08 高于 1.00。Q5 多头的超额主要来自高波动、高非流动性等风险暴露。另一个反直觉数字：等权 4.71×，而「每月中位个股」复利只有 0.99×，差距来自右偏分布 + 月度再平衡。</li>
    <li><strong>摩擦比模型更决定结果。</strong>同一个 Q5 信号，10 万账户受 100 股整手约束，年化只有 5.86%（9,222 次下单因买不起一手被跳过，平均 83% 现金闲置）；100 万为 25.57%，1000 万 27.32%，与零摩擦理想 27.26% 基本持平；1 亿时冲击成本 0.27% 开始显现。ETF 轮动对成本不敏感：单边 0/5/10/20bp 对应年化 15.70%/15.51%/15.33%/14.96%。</li>
    <li><strong>今天的风险刻度（2026-12-14）：</strong>沪深300 GARCH 年化波动 17.0%，处于近三年 66.7% 分位；20 日 90% 区间 3685–4341（现价 3999.61）；1 日 95% 历史 VaR −1.98%、ES −3.41%；按 15% 目标波动，仓位建议 88%。中证500 与创业板波动分位超过 90%，建议仓位仅 45% 与 33%。</li>
    <li><strong>不预测方向的 ETF 轮动原型：</strong>5 只 ETF、12 个月动量、200 日均线过滤、取前 2 名、不足则持国债，81 个月年化 15.63%、Sharpe 0.96、最大回撤 −20.8%；同期沪深300ETF 1.55%、−39.8%，五资产等权 5.53%。最新一期持国债ETF 100%。注意这是单一区间的常见参数，存在样本内选择偏差。</li>
  </ol>

  <h2 id="experiments"><span class="no">02</span>八组实验总览</h2>
  <div class="tablewrap">
  <table>
    <thead><tr><th>#</th><th>实验</th><th>回答的问题</th><th>数据 / 样本外</th><th>关键结果</th><th>报告</th></tr></thead>
    <tbody>
      <tr><td class="num">1</td><td class="nowrap">方向与波动率</td><td>日收益方向能预测吗？波动呢？</td><td>4 指数 + 基金，2015-01 起；GARCH 冻结于 2019-12-31，样本外 2020-01 起 1684 个交易日</td><td>AR(1) t=1.38；Ridge R² −2.63%；GARCH 方差 MSE 0.93×滚动 20 日；四类策略均未跑赢买入持有</td><td><a href="report.html">report.html</a></td></tr>
      <tr><td class="num">2</td><td class="nowrap">初版截面</td><td>260 只、7 因子能否跑赢等权？</td><td>新浪未复权日线；70 个样本外月（2021-02 至 2026-11）</td><td>模型 IC −0.015（t −0.48）；Q5 年化 12.9% vs 等权 11.2%，但波动 34.7% vs 16.9%、回撤 −53.3%；<strong>模型无效</strong></td><td><a href="cross_section_report.html">cross_section_report.html</a></td></tr>
      <tr><td class="num">3</td><td class="nowrap">xs2 升级截面</td><td>扩到 800 只、14 因子、中性化后呢？</td><td>雪球前复权 800 只；95 个样本外月</td><td>Ridge IC +0.006，手写 GBDT −0.012；Q5 Ridge 年化 25.87% vs 等权 21.62%，Sharpe 1.03 vs 1.08（旧口径，见勘误）</td><td><a href="xs2_report.html">xs2_report.html</a></td></tr>
      <tr><td class="num">4</td><td class="nowrap">xs3 模型生产化</td><td>sklearn HGB + 净化时序 CV 调参能更好吗？</td><td>同上，95 个月；6 组 HGB 网格、6 个 Ridge α；3 折净化 CV</td><td>所有模型 |t|&lt;0.8；Ridge CV IC +0.0051、HGB CV −0.0087；Q5 年化 25.2–25.9%；Sharpe 仍是等权最高</td><td><a href="xs3_report.html">xs3_report.html</a></td></tr>
      <tr><td class="num">5</td><td class="nowrap">风险工具包</td><td>现在风险多大？该拿多少仓位？</td><td>4 指数 + 基金；as of 2026-12-14</td><td>沪深300 GARCH 年化波动 17.0%、近三年 66.7% 分位；20 日 90% 区间 3685–4341；1 日 95% VaR −1.98%；15% 目标仓位 88%</td><td><a href="risk_report.html">risk_report.html</a></td></tr>
      <tr><td class="num">6</td><td class="nowrap">ETF 轮动原型</td><td>不预测、低换手能否改善持有体验？</td><td>5 只 ETF；新浪日线 2019-02 起；81 个月；5bp/边</td><td>年化 15.63%、Sharpe 0.96、回撤 −20.8%；沪深300ETF 1.55%／−39.8%；最新持国债ETF 100%</td><td><a href="etf_rotation.html">etf_rotation.html</a></td></tr>
      <tr><td class="num">7</td><td class="nowrap">交易摩擦细化</td><td>费用、整手、冲击吃掉多少？</td><td>同口径 Q5 信号；94 个完整持有月（信号 2019-01 至 2026-10，收益 2019-02 至 2026-11）；10 万 / 100 万 / 1000 万 / 1 亿</td><td>年化 5.86% / 25.57% / 27.32% / 27.32%；零摩擦理想 27.26%；ETF 折溢价敏感性小</td><td><a href="frictions_report.html">frictions_report.html</a></td></tr>
      <tr><td class="num">8</td><td class="nowrap">数据动画</td><td>这一切同时发生时是什么样子？</td><td>800 只 × 107 个月（2018-01 至 2026-11），暖场 12 个月，样本外 95 个月（第 95 月为 2026-12 部分月）</td><td>终点净值：Q5 HGB 6.17×、Q5 Ridge 5.92×、等权 4.71×、中位个股复利 0.99×</td><td><a href="data_story.html">data_story.html</a></td></tr>
    </tbody>
  </table>
  </div>
  <p class="tnote">注：xs2 为旧 15 列口径的结果，详见 <a href="methods.html#errata">数据与方法 · 勘误</a>；xs3 与数据动画使用修正后的 14 因子口径。各报告日期与口径略有差异，无法直接跨表比较净值。实验 7 与实验 3/4/8 的月份数差 1：95 个预测月里的第 95 个（信号 2026-11-30）次月只到 2026-12-14，未满月、无法结算，故摩擦回测为 94 个完整持有月；两套口径的对照见 3.4。</p>

  <h2 id="detail"><span class="no">03</span>实验细节</h2>

  <h3 id="exp-direction">3.1 方向与波动率：一个能测，一个不能测</h3>
  <p>第一组实验用沪深300、上证、中证500、创业板、300ETF 与一只基金的日频数据（2015-01-06 至 2026-12-14，2902 个交易日），GARCH 只用 2019-12-31 之前的数据估计后冻结，2020-01-01 起为样本外。</p>
  <div class="tablewrap">
  <table>
    <thead><tr><th>检验</th><th>衡量指标</th><th class="num">样本外结果</th><th>怎么读</th></tr></thead>
    <tbody>
      <tr><td>AR(1) 日收益自相关</td><td>系数 β（t 值）</td><td class="num">0.0256（1.38）</td><td>不显著，昨天的涨跌对今天几乎没有信息</td></tr>
      <tr><td>10 特征 Ridge，未来 5 日收益</td><td>OOS R² / 方向命中</td><td class="num">−2.63% / 47.6%</td><td>比用均值预测还差；2147 个预测日</td></tr>
      <tr><td>GARCH(1,1) 波动率</td><td>α / β / 持续性</td><td class="num">0.075 / 0.920 / 0.995</td><td>波动冲击消退很慢，约 200 个交易日的记忆</td></tr>
      <tr><td>方差预测误差</td><td>MSE ÷ 20 日滚动窗口</td><td class="num">0.930×</td><td>EWMA(0.94) 为 0.942×；GARCH 略好于两个基准</td></tr>
      <tr><td>方差预测损失</td><td>QLIKE（越低越好）</td><td class="num">−7.965</td><td>EWMA −7.933、滚动窗口 −7.891</td></tr>
    </tbody>
  </table>
  </div>
  <p>接着把这套预测变成四个可交易的仓位规则，同期对比（成本 5bp/边）：</p>
  <div class="tablewrap">
  <table>
    <thead><tr><th>策略（样本外 1684 日）</th><th class="num">年化收益</th><th class="num">年化波动</th><th class="num">Sharpe</th><th class="num">最大回撤</th><th class="num">平均仓位</th><th class="num">年化换手</th></tr></thead>
    <tbody>
      <tr><td>买入持有 沪深300</td><td class="num">−0.4%</td><td class="num">18.9%</td><td class="num">0.08</td><td class="num">−45.6%</td><td class="num">100%</td><td class="num">0</td></tr>
      <tr><td>MA20/60 趋势</td><td class="num">−1.5%</td><td class="num">13.1%</td><td class="num">−0.05</td><td class="num">−39.3%</td><td class="num">49%</td><td class="num">5.8×</td></tr>
      <tr><td>GARCH 波动率目标 15%</td><td class="num">−1.3%</td><td class="num">10.6%</td><td class="num">−0.07</td><td class="num">−35.9%</td><td class="num">42%</td><td class="num">7.4×</td></tr>
      <tr><td>Ridge 5 日方向</td><td class="num">−2.6%</td><td class="num">14.4%</td><td class="num">−0.11</td><td class="num">−38.1%</td><td class="num">70%</td><td class="num">12.3×</td></tr>
    </tbody>
  </table>
  </div>
  <p class="tnote">四类策略都没有跑赢买入持有。MA 与波动率目标把波动和回撤做小了，但那主要是因为平均仓位只有一半左右，而不是择时有效；2020–2026 的沪深300 本身是一段负收益区间。</p>

  <h3 id="exp-cross">3.2 截面模型 xs2 / xs3：IC 近零，换模型不分胜负</h3>
  <p>xs2 把截面从 260 只扩到市值前 800 只，因子扩到 14 个并做行业 + 市值中性化。xs3 在同一面板上加入 scikit-learn 的 <code>HistGradientBoostingRegressor</code> 与净化时序 CV 调参，并与 Ridge、手写 GBDT 以及集成做对照（样本外 2019-01 至 2026-11，95 个月，10bp/边×换手）：</p>
  <div class="tablewrap">
  <table>
    <thead><tr><th>模型（xs3，Q5 = 预测前 20% 等权）</th><th class="num">平均月度 IC</th><th class="num">t 值</th><th class="num">年化收益</th><th class="num">年化波动</th><th class="num">Sharpe</th><th class="num">最大回撤</th></tr></thead>
    <tbody>
      <tr><td>Ridge 固定 α=30</td><td class="num">+0.0052</td><td class="num">0.51</td><td class="num">25.19%</td><td class="num">25.97%</td><td class="num">1.00</td><td class="num">−28.1%</td></tr>
      <tr><td>Ridge 净化 CV 选 α</td><td class="num">+0.0051</td><td class="num">0.50</td><td class="num">25.31%</td><td class="num">25.89%</td><td class="num">1.01</td><td class="num">−28.2%</td></tr>
      <tr><td>HGB 固定参数</td><td class="num">−0.0053</td><td class="num">−0.48</td><td class="num">25.91%</td><td class="num">27.40%</td><td class="num">0.99</td><td class="num">−32.9%</td></tr>
      <tr><td>HGB 每 12 个月 CV 选参</td><td class="num">−0.0087</td><td class="num">−0.77</td><td class="num">25.84%</td><td class="num">27.40%</td><td class="num">0.98</td><td class="num">−30.6%</td></tr>
      <tr><td>集成（Ridge CV + HGB CV 截面 z 等权）</td><td class="num">−0.0021</td><td class="num">−0.18</td><td class="num">25.05%</td><td class="num">27.08%</td><td class="num">0.97</td><td class="num">−31.1%</td></tr>
      <tr><td><strong>等权基准 800 只</strong></td><td class="num">—</td><td class="num">—</td><td class="num"><strong>21.62%</strong></td><td class="num"><strong>19.98%</strong></td><td class="num"><strong>1.08</strong></td><td class="num"><strong>−21.0%</strong></td></tr>
    </tbody>
  </table>
  </div>
  <p>xs2 里还有两件事值得看：</p>
  <ul>
    <li><strong>十分位组合不单调。</strong>把股票按模型得分分成 10 组，各组的月均收益（%）从 D1 到 D10 为：1.66、1.95、1.34、1.56、1.68、1.74、1.78、1.74、1.99、2.61。最高分组确实最高，但最低分组排第二，中间组上下起伏——这不是一个干净的排序。</li>
    <li><strong>分段 IC 来回翻面。</strong>四个年度验证段（截至 2022/2023/2024/2025 年末）里，Ridge 的 IC 分别为 −1.8%、+1.2%、+4.7%、−1.9%；手写 GBDT 为 −7.1%、+2.8%、缺失、−0.7%。好年份与坏年份的差距，远大于不同模型之间的差距。</li>
    <li><strong>CV 选出来的参数自己在漂移。</strong>xs3 里 Ridge 的 α 从 2019 年的 1000/300，一路降到 2023–2026 年多数时候的 3（2026-07 又跳回 30）——如果存在一个稳定的最优正则化强度，它不会这样变。</li>
  </ul>
  <p class="tnote">xs2 报告的 IC、绩效与权重为旧 15 列口径（多带一列标准化市值残差 <code>size</code>，权重表的 <code>ind_mom</code> 实际是 <code>size</code> 的系数），数字保留原样，详见 <a href="methods.html#errata">勘误</a>。xs3 与数据动画已修正为 14 列。</p>

  <h3 id="exp-risk">3.3 风险仪表盘：不问方向，只问风险有多大</h3>
  <p>用 GARCH 条件波动、历史模拟、滚动相关与回撤给出「此刻的风险刻度」。除波动分位外，VaR/ES 均为单日损失的分位数（负值）：</p>
  <div class="tablewrap">
  <table>
    <thead><tr><th>指数（as of 2026-12-14）</th><th class="num">GARCH 年化波动</th><th class="num">近三年分位</th><th class="num">样本内最大回撤</th><th class="num">1 日 95% VaR（历史）</th><th class="num">1 日 95% ES（历史）</th><th class="num">1 日 95% VaR（GARCH）</th><th class="num">20 日 90% 区间下沿</th><th class="num">15% 目标仓位</th></tr></thead>
    <tbody>
      <tr><td>沪深300</td><td class="num">17.0%</td><td class="num">66.7%</td><td class="num">−46.7%</td><td class="num">−1.98%</td><td class="num">−3.41%</td><td class="num">−1.76%</td><td class="num">−8.19%</td><td class="num">88%</td></tr>
      <tr><td>上证指数</td><td class="num">16.9%</td><td class="num">77.4%</td><td class="num">−52.3%</td><td class="num">−1.83%</td><td class="num">−3.26%</td><td class="num">−1.75%</td><td class="num">−8.02%</td><td class="num">89%</td></tr>
      <tr><td>中证500</td><td class="num">33.4%</td><td class="num">90.2%</td><td class="num">−65.2%</td><td class="num">−2.51%</td><td class="num">−4.28%</td><td class="num">−3.46%</td><td class="num">−14.93%</td><td class="num">45%</td></tr>
      <tr><td>创业板指</td><td class="num">45.8%</td><td class="num">90.6%</td><td class="num">−69.7%</td><td class="num">−3.00%</td><td class="num">−4.87%</td><td class="num">−4.74%</td><td class="num">−20.49%</td><td class="num">33%</td></tr>
    </tbody>
  </table>
  </div>
  <p>沪深300 最新收盘 3999.61，GARCH 预测的 20 日 90% 波动区间为 <strong>3685–4341</strong>（零漂移对数正态近似，对应 20 日波动约 5.0%）；15% 目标波动仓位 = 15% ÷ 17.65% ≈ 88%。同一模型下，2026-12-14 的 60 日滚动相关：沪深300 与中证500 0.909、与创业板 0.940、与基金 110022 仅 0.103——后者说明「股基分散」并不自动成立，与基金持仓风格有关。</p>
  <p class="tnote">20 日 90% 区间是波动范围，不是价格预测；GARCH 假设波动会均值回归、收益近似正态，遇到跳空与厚尾时实际越界频率会高于名义的 10%。初版报告（更长的估计窗口）给出的同日区间是 3687–4338，量级一致。</p>

  <h3 id="exp-frictions">3.4 交易摩擦细化：资金规模比模型更重要</h3>
  <p>用与 xs2 同口径的 Q5 Ridge 信号（14 个命名因子、α=30、预测前 20% 等权），在 <strong>94 个完整持有月</strong>（信号 2019-01-31 至 2026-10-30，持有 2019-02 至 2026-11，收益日 2019-03-01 至 2026-12-01）里逐笔模拟：{100 股整手、T+1 开盘价成交、佣金万 2.5（每笔最低 5 元）、印花税（卖出；2023-08-28 前 0.1%、之后 0.05%）、过户费（2022-04-29 前 0.002%、之后 0.001%，双边）、单边 5bp 滑点、平方根冲击、涨跌停/停牌限制、现金无息}。</p>
  <div class="tablewrap">
  <table>
    <thead><tr><th>资金规模</th><th class="num">年化收益</th><th class="num">年化波动</th><th class="num">Sharpe</th><th class="num">最大回撤</th><th class="num">年化摩擦成本</th><th class="num">佣金</th><th class="num">印花税</th><th class="num">滑点</th><th class="num">冲击</th><th class="num">平均现金</th></tr></thead>
    <tbody>
      <tr><td>理想零摩擦（无约束）</td><td class="num">27.26%</td><td class="num">29.26%</td><td class="num">0.97</td><td class="num">−27.3%</td><td class="num">0</td><td class="num">—</td><td class="num">—</td><td class="num">—</td><td class="num">—</td><td class="num">0%</td></tr>
      <tr><td>xs2 口径：10bp/边×换手</td><td class="num">25.89%</td><td class="num">29.26%</td><td class="num">0.93</td><td class="num">−27.5%</td><td class="num">1.10%</td><td class="num">—</td><td class="num">—</td><td class="num">—</td><td class="num">—</td><td class="num">0%</td></tr>
      <tr><td>10 万</td><td class="num">5.86%</td><td class="num">5.54%</td><td class="num">1.06</td><td class="num">−3.75%</td><td class="num">1.98%</td><td class="num">1.70%</td><td class="num">0.12%</td><td class="num">0.14%</td><td class="num">0.00%</td><td class="num">82.8%</td></tr>
      <tr><td>100 万</td><td class="num">25.57%</td><td class="num">25.26%</td><td class="num">1.03</td><td class="num">−21.5%</td><td class="num">1.19%</td><td class="num">0.30%</td><td class="num">0.36%</td><td class="num">0.50%</td><td class="num">0.02%</td><td class="num">13.1%</td></tr>
      <tr><td>1000 万</td><td class="num">27.32%</td><td class="num">28.78%</td><td class="num">0.98</td><td class="num">−26.7%</td><td class="num">1.06%</td><td class="num">0.04%</td><td class="num">0.39%</td><td class="num">0.53%</td><td class="num">0.08%</td><td class="num">1.5%</td></tr>
      <tr><td>1 亿</td><td class="num">27.32%</td><td class="num">29.12%</td><td class="num">0.98</td><td class="num">−27.3%</td><td class="num">1.23%</td><td class="num">0.03%</td><td class="num">0.39%</td><td class="num">0.54%</td><td class="num">0.27%</td><td class="num">0.5%</td></tr>
    </tbody>
  </table>
  </div>
  <p class="tnote"><strong>为什么是 94 而不是 95 个月？</strong>xs2 / xs3 / 数据动画有 95 个样本外预测月（信号 2019-01-31 至 2026-11-30），第 95 个信号 2026-11-30 的「次月收益」只取到数据末日 2026-12-14（10 个交易日），是一个<strong>部分月</strong>（该月 Q5 毛收益为负：Ridge 固定 α=30 −1.45%、HGB 固定参数 −2.87%、等权 −0.38%）；仓位级摩擦模拟只结算已满月的 94 个持有月。所以 94 与 95 不是矛盾，而是截止口径不同。把 xs2/xs3 的评估逻辑同样截到 94 个完整月后（脚本 <code>src/window_alignment.py</code>，结果 <code>output/window_alignment.json</code>），数字变化如下——结论不变：IC 仍远不显著，等权 Sharpe 仍最高。</p>
  __ALIGN__
  <p>几个细节：</p>
  <ul>
    <li><strong>小资金不是「更灵活」，是被整手约束锁死。</strong>10 万账户平均 82.8% 的资产是现金，9,222 次下单因一手都买不起而被跳过；它的波动只有 5.5%、Sharpe 1.06 看似最高，实际是「大部分钱没投出去」的类现金结果，年化只有 5.86%。</li>
    <li><strong>100 万处在中间态：</strong>平均现金 13.1%、最低 5 元佣金占 0.30%/年，整手跳过 434 次，年化 25.57%，仍低于 1000 万的 27.32%。</li>
    <li><strong>规模增大后，主导成本换成了税与滑点，最后是冲击。</strong>1000 万的年化摩擦 1.06% 里印花 0.39% + 滑点 0.53% 是主体；到 1 亿，冲击成本从 0.08% 升到 0.27%/年，总摩擦 1.23%。</li>
    <li><strong>ETF 轮动的摩擦敏感性小得多：</strong>佣金万 1（最低 5 元）+ 2bp 滑点，折溢价单边冲击 0/5/10/20bp 对应年化 15.70%/15.51%/15.33%/14.96%、Sharpe 0.97/0.96/0.95/0.93；10 万至 1 亿四个规模在 10bp 口径下年化均为 15.33%——ETF 没有印花税与整手碎片化问题，容量瓶颈不在小资金。</li>
  </ul>
  <p class="tnote">摩擦模型为近似：涨跌停按开盘价对昨收判断（创业板 2020-08-24 起 20% 限制），未单独处理 ST（5%）与新股无涨跌幅限制日期；volume 单位未在源数据标注，冲击以 volume×close 作为成交额代理；平方根冲击系数 0.1；回测未计融资融券与分红税。</p>

  <h3 id="exp-etf">3.5 ETF 动量轮动原型：低换手、国债兜底</h3>
  <p>资产池 5 只 ETF：沪深300ETF、中证500ETF、创业板ETF、黄金ETF、国债ETF（未纳入纳指ETF，因 QDII 溢价与未复权瑕疵）。规则：每月末计算 12 个月动量（252 个交易日）；只保留动量 &gt; 0 且收盘价在 200 日均线上方的非国债 ETF；取动量前 2 名等权持有；若没有合格标的则 100% 持有国债ETF。月度调仓，5bp/边。</p>
  <div class="tablewrap">
  <table>
    <thead><tr><th>2019-02 至 2026-12（81 个月）</th><th class="num">累计净值</th><th class="num">年化收益</th><th class="num">年化波动</th><th class="num">Sharpe</th><th class="num">最大回撤</th><th class="num">持仓月胜率</th></tr></thead>
    <tbody>
      <tr><td>ETF 动量轮动</td><td class="num">1.66×</td><td class="num">15.63%</td><td class="num">16.62%</td><td class="num">0.96</td><td class="num">−20.8%</td><td class="num">64.2%</td></tr>
      <tr><td>沪深300ETF 买入持有</td><td class="num">1.11×</td><td class="num">1.55%</td><td class="num">19.02%</td><td class="num">0.17</td><td class="num">−39.8%</td><td class="num">53.1%</td></tr>
      <tr><td>五资产等权</td><td class="num">1.44×</td><td class="num">5.53%</td><td class="num">15.51%</td><td class="num">0.42</td><td class="num">−23.4%</td><td class="num">53.1%</td></tr>
    </tbody>
  </table>
  </div>
  <p class="tnote">最新一期（2026-12-14）持仓为国债ETF 100%。局限：单一区间、无独立样本外；参数（12 月动量、前 2 名、200 日线过滤、国债兜底）是常见设定而非搜索所得，但同一区间 top-1 的年化会更高（约 23%）——选择 top-2 出于分散而非最优；ETF 日线未计分红、股息税与折溢价微观结构。实盘落地摘要（规则、执行清单、风险叠加、数据与交易接口对比、合规、路线与预期）见 <a href="real_trading.html">实盘落地方案</a>，完整版本在仓库 <code>quant-lab/docs/real_trading_plan.md</code>。</p>

  <h2 id="factors"><span class="no">04</span>14 个因子表</h2>
  <p>月度截面因子先做 2.5% 缩尾与横截面 z-score，再对「行业哑变量 + log 市值」做 OLS 残差化并重新标准化。下表给出定义、xs2 样本外 95 个月的单因子平均 IC，以及数据动画里最近 6 个月（2026-06 至 2026-11）的平均月度 IC：</p>
  <div class="tablewrap">
  <table>
    <thead><tr><th>因子</th><th>含义（月末计算）</th><th class="num">xs2 样本外 IC</th><th class="num">近 6 个月 IC</th></tr></thead>
    <tbody>
      <tr><td class="nowrap">mom12_1</td><td>12 个月动量：月末价 / 252 个交易日前价 − 1</td><td class="num">−0.0088</td><td class="num">−0.0847</td></tr>
      <tr><td class="nowrap">mom6_1</td><td>6 个月动量：月末价 / 126 个交易日前价 − 1</td><td class="num">−0.0097</td><td class="num">−0.0335</td></tr>
      <tr><td class="nowrap">rev1m</td><td>1 个月反转：月末价 / 21 个交易日前价 − 1</td><td class="num">−0.0261</td><td class="num">−0.1152</td></tr>
      <tr><td class="nowrap">rev1w</td><td>1 周反转：月末价 / 6 个交易日前价 − 1</td><td class="num">−0.0195</td><td class="num">−0.0978</td></tr>
      <tr><td class="nowrap">vol20</td><td>过去 20 日收益率标准差</td><td class="num">−0.0230</td><td class="num">−0.1203</td></tr>
      <tr><td class="nowrap">vol60</td><td>过去 60 日收益率标准差</td><td class="num">−0.0277</td><td class="num">−0.1363</td></tr>
      <tr><td class="nowrap">volratio</td><td>量能放大：过去 20 日平均成交量 / 过去 60 日平均成交量</td><td class="num">−0.0014</td><td class="num">−0.0305</td></tr>
      <tr><td class="nowrap">rsi14</td><td>14 日相对强弱指标（过去 300 日窗口递推取末值）</td><td class="num">−0.0166</td><td class="num">−0.1230</td></tr>
      <tr><td class="nowrap">ma_gap</td><td>收盘价 / 60 日均线 − 1</td><td class="num">−0.0208</td><td class="num">−0.0555</td></tr>
      <tr><td class="nowrap">beta252</td><td>过去 252 日收益对当期股票池等权收益的 beta</td><td class="num">−0.0028</td><td class="num">−0.1495</td></tr>
      <tr><td class="nowrap">skew60</td><td>过去 60 日收益率偏度</td><td class="num">−0.0091</td><td class="num">−0.0065</td></tr>
      <tr><td class="nowrap">max20</td><td>过去 20 日最大单日收益（彩票偏好代理）</td><td class="num">−0.0204</td><td class="num">−0.1082</td></tr>
      <tr><td class="nowrap">illiq</td><td>Amihud 非流动性代理：20 日 |日收益| 均值 / 20 日平均成交量 × 10⁹（按成交量缩放）</td><td class="num">+0.0250</td><td class="num">+0.0700</td></tr>
      <tr><td class="nowrap">ind_mom</td><td>行业相对动量：12 个月动量 − 所属行业（雪球 F10）中位数</td><td class="num">−0.0088</td><td class="num">−0.0793</td></tr>
    </tbody>
  </table>
  </div>
  <p class="tnote">单因子样本外 IC 几乎全部在 ±0.03 内，符号在近 6 个月集体翻负——低波动、低 beta、反转在过去半年占优，而 Q5 组合长期偏向高波动与高非流动性。公式与中性化细节见 <a href="methods.html#factors">数据与方法 · 因子定义</a>。</p>

  <h2 id="faq"><span class="no">05</span>常见误读</h2>
  <dl class="faq">
    <dt>IC 是正的，所以模型能赚钱？</dt>
    <dd>IC +0.005 的 t 值只有 0.51。按 ICIR 0.053 推算年化 IR 约 0.18，扣掉 10bp/边×换手的成本后几乎不剩。Q5 年化比等权高约 3.6 个百分点，但波动高约 6 个百分点、回撤深约 7 个百分点，Sharpe 反而更低——多出来的收益是承担了更多风险，而不是选股能力。</dd>
    <dt>等权 4.71×、中位个股只有 0.99×，说明等权很强？</dt>
    <dd>「中位个股复利」是把每个月全部股票收益的中位数当作一个月收益复利，并不是「买入并持有一只中位股票」。收益分布右偏，少数暴涨股把算术平均拉高；等权每月再平衡不断卖出涨多的、买入跌多的，这两者的差距是再平衡溢价 + 偏度的数学结果，不是选股 alpha。</dd>
    <dt>HGB + CV 调参之后是不是更准了？</dt>
    <dd>没有。HGB CV 的 IC 是 −0.009（t=−0.77），集成 −0.002（t=−0.18），与 Ridge 的 +0.005 无法区分；Q5 年化上互有胜负（25.05%–25.91%），但波动与回撤更大。CV 选出的 α 与 HGB 配置还随年份漂移，这本身就是「没有稳定最优」的证据。</dd>
    <dt>GARCH 能预测价格吗？</dt>
    <dd>不能，它只建模条件方差。本实验用它得到 20 日 90% 区间、VaR/ES 与仓位建议。样本外它的方差预测比 20 日滚动窗口好约 7%（MSE 0.93×），但厚尾与跳空仍在，区间会偏窄。</dd>
    <dt>那直接买 Q5 组合不就行了？</dt>
    <dd>先看三件事：Q5 高波动高回撤（2026-05 的 7.66× 跌到 2026-09 的 5.51×，−28.1%，到样本末仍未收复）；换手高（xs2 年化 448%）；小资金被整手约束吃掉二十多个百分点的年化（10 万账户 5.86%）。再加上 2026-12 时点股票池的幸存者偏差，纸面净值与可投资结果之间还有很大距离。</dd>
    <dt>10 万账户 Sharpe 1.06 比 1000 万的 0.98 还高，小资金更优？</dt>
    <dd>那是 82.8% 资金买不起整手而闲置后的结果：年化 5.86%、波动 5.5%，本质是类现金。它描述的是约束下的实际结果，不是策略本身的优势。</dd>
    <dt>ETF 轮动年化 15.6%，是不是可以直接实盘？</dt>
    <dd>它是 2019-2026 单一区间、常见参数的原型，没有独立样本外；未建模 ETF 折溢价、流动性、分红税与申赎微观结构；规则本身也不同程度看过同一段历史。适合作为「低换手实盘原型 + 风控框架」的起点，需要纸面交易与更长样本外验证。具体执行清单、风险叠加与替代方案（方案 B/C）见 <a href="real_trading.html">实盘落地方案</a>。</dd>
  </dl>

  <h2 id="limits"><span class="no">06</span>边界</h2>
  <ul>
    <li><strong>幸存者与时点偏差：</strong>股票池、市值、行业都是 2026-12 的快照，退市或后来变小的公司不在池里，结果可能优于真实可投资组合。</li>
    <li><strong>统计功效很弱：</strong>95 个样本外月、一条市场路径；所有模型 |t|&lt;0.8，单月 IC ±0.3 都是噪声量级。</li>
    <li><strong>口径混用：</strong>初版用东财前复权、xs 初版用新浪未复权、xs2 之后用雪球前复权；不同报告的净值不可直接比较。</li>
    <li><strong>执行近似：</strong>涨跌停、停牌、税费与冲击都是近似，ETF 只有日线；回测偏乐观，实盘只会更差而不是更好。</li>
  </ul>
  <p>完整的数据来源、公式、名词解释与勘误见 <a href="methods.html">数据与方法</a>。</p>

  <h2 id="reports"><span class="no">07</span>报告索引</h2>
  <ol class="reports">
    <li><a href="xs3_report.html">xs3_report.html</a> <span class="d">— 目标四 · 模型生产化：Ridge / sklearn HGB / 集成，净化时序 CV 调参，IC 热力图、净值、分年表现（建议先读）</span></li>
    <li><a href="xs2_report.html">xs2_report.html</a> <span class="d">— 目标二 · 800 只 × 14 因子中性化，Ridge vs 手写 GBDT（旧口径，保留对照）</span></li>
    <li><a href="frictions_report.html">frictions_report.html</a> <span class="d">— 目标五 · 交易摩擦：四个资金规模的仓位级回测、成本分解、ETF 折溢价敏感性</span></li>
    <li><a href="risk_report.html">risk_report.html</a> <span class="d">— 目标一 · 风险工具包：GARCH 波动与区间、回撤、滚动相关、VaR/ES、15% 目标仓位</span></li>
    <li><a href="etf_rotation.html">etf_rotation.html</a> <span class="d">— 目标三 · ETF 动量轮动原型与实盘落地方案摘要</span></li>
    <li><a href="real_trading.html">real_trading.html</a> <span class="d">— 目标三 · 实盘落地方案：ETF 轮动规则与执行清单、风险叠加模块、方案 A/B/C、数据源与交易接口对比、合规、落地路线与预期、待人工确认</span></li>
    <li><a href="data_story.html">data_story.html</a> <span class="d">— 整体数据动画：800 只 × 107 个月可回放，含星图、净值竞速、IC 与因子风向、10 条自动批注</span></li>
    <li><a href="cross_section_report.html">cross_section_report.html</a> <span class="d">— 初版截面（260 只 × 7 因子，未复权，70 个样本外月；归档）</span></li>
    <li><a href="report.html">report.html</a> <span class="d">— 第一版：沪深300 方向/波动率、相关性、20 日区间（归档）</span></li>
    <li><a href="methods.html">methods.html</a> <span class="d">— 数据与方法：来源、数据文件、因子公式、样本外设计、模型与调参、名词速查、限制、勘误、复现命令</span></li>
  </ol>
  <p class="small">目标三的实盘落地摘要已上站：<a href="real_trading.html">real_trading.html</a>；更细的尽调清单、接口说明与合规提示见仓库 <code>quant-lab/docs/real_trading_plan.md</code>。</p>

  <h2 id="repro"><span class="no">08</span>复现</h2>
  <p>静态站点本身只是生成物。数据抓取与模型结果由仓库脚本产生，全部命令在 <code>quant-lab/</code> 下执行：</p>
<pre><code>rem 重新生成数据动画与网站（约 1 秒；需先跑过 run_xs3.py 或已有 data/xs3_preds.pkl）
python src/build_story.py
python src/build_site.py

rem 口径对齐：95 个预测月 vs 94 个完整持有月（约 4 秒，输出 output/window_alignment.json）
set PYTHONPATH=.libs &amp;&amp; python src/window_alignment.py

rem 本地预览（或直接双击 site/index.html）
python -m http.server 8770 --directory site</code></pre>
  <p>完整实验命令（run_all / run_cross_section / run_risk / run_xs2 / run_etf_rotation / run_frictions / run_xs3 / window_alignment）见 <a href="methods.html#repro">数据与方法 · 复现</a>。</p>
</div>
</main>

<footer>
  <div class="wrap wide">
    <div class="row">
      <div>quant-lab · A 股真实数据实验简报</div>
      <div><a href="methods.html">数据与方法</a> · <a href="real_trading.html">实盘落地</a> · <a href="data_story.html">数据动画</a> · <a href="#reports">报告索引</a></div>
    </div>
    <p>全部内容为历史数据的统计实验记录，不构成投资建议。价格方向不可可靠预测；回测存在幸存者偏差、时点偏差与执行近似，历史表现不代表未来。数字来源：<code>quant-lab/output/*_metrics.json</code> 与各报告脚本，更新于 2026-12-14。</p>
  </div>
</footer>
</body>
</html>
"""

# ---------------------------------------------------------------- 方法页

METHODS = r"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>数据与方法 · quant-lab</title>
<meta name="description" content="quant-lab 的数据来源、数据文件、股票池、因子定义、样本外设计、模型与调参、名词速查、限制、勘误与复现命令。">
<style>__CSS__</style>
</head>
<body>
<header class="top">
  <div class="wrap wide bar">
    <a class="name" href="index.html">quant-lab<span>A 股量化实验</span></a>
    <nav>
      <a href="index.html">首页</a>
      <a class="here" href="methods.html">数据与方法</a>
      <a href="real_trading.html">实盘落地</a>
      <a href="data_story.html">数据动画</a>
      <a href="index.html#reports">报告索引</a>
    </nav>
  </div>
</header>

<main>
<div class="wrap">
  <div class="title">
    <div class="kicker">Methods &amp; Data</div>
    <h1>数据与方法</h1>
    <p class="dek">这一页交代：数据从哪来、股票池怎么选、因子怎么算、样本外怎么划、模型怎么调、名词指什么、哪些地方不可靠，以及怎么在本地重跑一遍。</p>
    <div class="toc">
      <b>本页目录</b>
      <ol>
        <li><a href="#data">数据从哪来</a></li>
        <li><a href="#files">数据文件与产物</a></li>
        <li><a href="#universe">股票池与行业</a></li>
        <li><a href="#factors">因子定义与中性化</a></li>
        <li><a href="#design">样本外设计与成本口径</a></li>
        <li><a href="#models">模型与调参</a></li>
        <li><a href="#terms">名词速查</a></li>
        <li><a href="#limits">限制</a></li>
        <li><a href="#errata">已知勘误</a></li>
        <li><a href="#repro">复现与产物</a></li>
      </ol>
    </div>
  </div>

  <h2 id="data"><span class="no">01</span>数据从哪来</h2>
  <div class="tablewrap">
  <table>
    <thead><tr><th>用途</th><th>来源</th><th>范围与口径</th></tr></thead>
    <tbody>
      <tr><td class="nowrap">指数与基金（第一版）</td><td>东方财富公开行情接口</td><td>沪深300、上证指数、中证500、创业板指、300ETF、基金 110022；前复权日线 / 日频净值；2015-01-06 至 2026-12-14（2902 个交易日）。</td></tr>
      <tr><td class="nowrap">ETF 轮动原型</td><td>新浪财经 ETF 日线</td><td>沪深300ETF、中证500ETF、创业板ETF、黄金ETF、国债ETF；未复权；2019-02 起共 81 个月。纳指ETF 因 QDII 溢价与未复权瑕疵未纳入。</td></tr>
      <tr><td class="nowrap">初版截面（260 只）</td><td>新浪市值榜 + 新浪日线</td><td><strong>未复权</strong>；2017-10-31 至 2026-12-11（2214 个交易日）；7 因子；样本外 2021-02 至 2026-11（70 个月）。</td></tr>
      <tr><td class="nowrap">xs2 / xs3 / 数据动画（800 只）</td><td>新浪市值榜 + 雪球前复权日线 + 雪球 F10 行业</td><td>2026-12 时点总市值前 800；2018-01 起的月度截面（107 个月）；14 个因子；样本外 95 个月。44 只 2020 年后上市的次新股早期历史为空（不足 500 行）。</td></tr>
      <tr><td class="nowrap">交易摩擦回测</td><td>同 xs2 数据 + ETF 日线</td><td>复用 <code>data/full_prices.csv</code> 与 <code>data/xs2_cache.pkl</code>，94 个月（2019-03 至 2026-12）逐笔模拟。</td></tr>
      <tr><td class="nowrap">实时面板（独立小服务）</td><td>新浪实时行情</td><td>仅盘中展示：260 只旧因子池、每 5 秒刷新行情、每 45 秒按最新价重算得分；不参与回测，也不在本静态站内。</td></tr>
    </tbody>
  </table>
  </div>
  <p class="tnote">抓取时东财 / 腾讯 / baostock 等接口先后出现限流或挂起，xs2 之后的 800 只日线改用可稳定获取的雪球前复权接口。不同数据源的复权方式、行业分类与时间范围不同，跨报告比较数字前请先看口径。</p>

  <h2 id="files"><span class="no">02</span>数据文件与产物</h2>
  <div class="tablewrap">
  <table>
    <thead><tr><th>路径（quant-lab/ 下）</th><th>内容</th><th>生成方式</th></tr></thead>
    <tbody>
      <tr><td class="nowrap"><code>data/full_prices.csv</code></td><td>日线长表：<code>date, code, open, high, low, close, volume</code>（雪球前复权）</td><td><code>src/fetch_full.py</code>（增量断点续抓）</td></tr>
      <tr><td class="nowrap"><code>data/full_universe.csv</code></td><td>股票池：<code>code, name, mktcap, symbol</code>（2026-12 时点市值前 800）</td><td><code>src/fetch_full.py</code>（新浪市值榜）</td></tr>
      <tr><td class="nowrap"><code>data/xq_industries.csv</code></td><td>行业映射：<code>code, industry</code></td><td><code>src/fetch_full.py</code>（雪球 F10）</td></tr>
      <tr><td class="nowrap"><code>data/xs2_cache.pkl</code></td><td>107 个月中性化因子面板 + 次月收益目标（约 6 MB）</td><td><code>src/xs_cache.py</code>（约 7 分钟）</td></tr>
      <tr><td class="nowrap"><code>data/xs3_preds.pkl</code></td><td>xs3 各模型逐月预测、α 与 HGB 选参记录</td><td><code>run_xs3.py</code></td></tr>
      <tr><td class="nowrap"><code>data/xs_universe.csv</code> · <code>data/xs_prices.csv</code></td><td>旧版 260 只池与未复权日线</td><td><code>src/fetch_universe.py</code> / <code>run_cross_section.py</code></td></tr>
      <tr><td class="nowrap"><code>data/*.csv</code>（初版）· <code>data/etf_*.csv</code></td><td>指数 / 基金日线净值；5 只 ETF 日线</td><td><code>run_all.py</code> · <code>run_etf_rotation.py</code></td></tr>
      <tr><td class="nowrap"><code>output/*_metrics.json</code></td><td>各报告的全部数字（<code>metrics.json</code>、<code>risk_metrics.json</code>、<code>etf_rotation.json</code>、<code>xs2_metrics.json</code>、<code>xs3_metrics.json</code>、<code>frictions_metrics.json</code>、<code>story_metrics.json</code>…）</td><td>各 <code>run_*.py</code> / <code>build_story.py</code></td></tr>
      <tr><td class="nowrap"><code>output/*_report.html</code> · <code>*.svg</code></td><td>单文件自包含报告与单独图表</td><td>各 <code>run_*.py</code></td></tr>
      <tr><td class="nowrap"><code>output/data_story.html</code></td><td>数据动画（约 1.8 MB，内嵌全部数据与脚本）</td><td><code>src/build_story.py</code></td></tr>
      <tr><td class="nowrap"><code>site/</code></td><td>静态网站（首页、方法页、动画、7 份报告、小样式表；约 3.7 MB）</td><td><code>src/build_site.py</code>（生成物，可重建）</td></tr>
    </tbody>
  </table>
  </div>

  <h2 id="universe"><span class="no">03</span>股票池与行业</h2>
  <ul>
    <li><strong>800 只池：</strong>2026-12 时点 A 股总市值排名前 800（新浪市值榜）。这是<strong>当前时点</strong>的池，不是历史每期真实可投资池；当年更大、后来缩水或退市的公司不在其中，构成幸存者偏差。</li>
    <li><strong>次新股：</strong>800 只中 44 只在 2020 年之后上市，早期截面没有它们的数据，因此 2018–2020 年的有效股票数少于 800；早期横截面权重更集中。</li>
    <li><strong>行业：</strong>来自雪球 F10，共 87 个行业；不足 5 只的小行业并入「其他」。</li>
    <li><strong>初版 260 只池：</strong>2026-12 时点总市值前 260（新浪市值榜），价格未复权；7 因子、样本外 70 个月，与 800 只池结果不可直接比较。</li>
    <li><strong>数据校验：</strong>对 800 只日线做过异常跳变检查——样本期内未发现单日涨幅 &gt;50% 或跌幅 &lt;−38% 的孤立跳变（这类跳变通常来自送转 / 拆股未复权）；2026 年单月个股涨跌幅可达 +117% / −34%，属于真实行情而非脏数据。</li>
  </ul>

  <h2 id="factors"><span class="no">04</span>因子定义与中性化</h2>
  <p>月末对每只股票计算下列 14 个因子。计算顺序：原始值 → 横截面 2.5% 缩尾（winsor）→ 横截面 z-score → 在每期截面上对「行业哑变量 + 标准化 log 市值」做 OLS 取残差 → 残差再标准化。这样每期每个因子在截面上均值约为 0、标准差约为 1，且已剔除行业与市值的线性影响。</p>
  <div class="tablewrap">
  <table>
    <thead><tr><th>因子</th><th>代码中的计算</th><th class="num">xs2 样本外月均 IC</th></tr></thead>
    <tbody>
      <tr><td class="nowrap">mom12_1</td><td><code>px / hist[-252] − 1</code>：12 个月价格动量</td><td class="num">−0.0088</td></tr>
      <tr><td class="nowrap">mom6_1</td><td><code>px / hist[-126] − 1</code>：6 个月价格动量</td><td class="num">−0.0097</td></tr>
      <tr><td class="nowrap">rev1m</td><td><code>px / hist[-21] − 1</code>：过去约 1 个月涨幅（反转因子取负向含义）</td><td class="num">−0.0261</td></tr>
      <tr><td class="nowrap">rev1w</td><td><code>px / hist[-6] − 1</code>：过去约 1 周涨幅</td><td class="num">−0.0195</td></tr>
      <tr><td class="nowrap">vol20</td><td>过去 20 日收益率标准差</td><td class="num">−0.0230</td></tr>
      <tr><td class="nowrap">vol60</td><td>过去 60 日收益率标准差</td><td class="num">−0.0277</td></tr>
      <tr><td class="nowrap">volratio</td><td><code>mean(volume[-20:]) / mean(volume[-60:])</code>：量能放大倍数</td><td class="num">−0.0014</td></tr>
      <tr><td class="nowrap">rsi14</td><td>14 日 RSI，用过去 300 日窗口递推后取末值</td><td class="num">−0.0166</td></tr>
      <tr><td class="nowrap">ma_gap</td><td><code>px / mean(close[-60:]) − 1</code>：相对 60 日均线乖离</td><td class="num">−0.0208</td></tr>
      <tr><td class="nowrap">beta252</td><td>过去 252 日收益对当期股票池等权组合日收益的 beta（<code>cov / var</code>）</td><td class="num">−0.0028</td></tr>
      <tr><td class="nowrap">skew60</td><td>过去 60 日收益率偏度</td><td class="num">−0.0091</td></tr>
      <tr><td class="nowrap">max20</td><td>过去 20 日最大单日收益（彩票偏好代理）</td><td class="num">−0.0204</td></tr>
      <tr><td class="nowrap">illiq</td><td><code>mean(|ret[-20:]|) / mean(volume[-20:]) × 1e9</code>：Amihud 非流动性代理（以成交量缩放）</td><td class="num">+0.0250</td></tr>
      <tr><td class="nowrap">ind_mom</td><td><code>mom12_1 − 行业中位数(mom12_1)</code>：行业相对动量</td><td class="num">−0.0088</td></tr>
    </tbody>
  </table>
  </div>
  <p class="tnote">xs2 的 <code>build_features</code> 还额外生成了一列 <code>size</code>（log 市值），也被写入缓存；xs3 与数据动画只使用上述 14 个命名因子，xs2 旧报告的权重表因此有误（见勘误）。初版 260 只的 7 因子为 mom12_1、rev1m、vol60、volratio、rsi14、ma_gap、beta252，口径相同但没有行业 / 市值中性化。</p>
  <h3>直接可见的因子事实</h3>
  <ul>
    <li>样本外 95 个月里，14 个单因子月均 IC 全部落在 ±0.03 内，最大的是 vol60（−0.0277）与 illiq（+0.0250），方向符合「低波动、低流动性溢价」的常见叙事，但量级不足以覆盖成本。</li>
    <li>2026-06 至 2026-11 的最近 6 个月，13 个因子 IC 转负，只有 illiq 为正（+0.070）；beta252、vol60、rsi14、vol20、rev1m 分别低至 −0.15 至 −0.115。Q5 组合平均暴露于高波动（vol60 +0.51σ）、高非流动性（illiq +0.78σ）、高 6 月动量（mom6_1 +0.38σ），在这段逆风中回撤 −28.1%。</li>
  </ul>

  <h2 id="design"><span class="no">05</span>样本外设计与成本口径</h2>
  <h3>日频（第一版）</h3>
  <ul>
    <li>GARCH 参数只用 2019-12-31 之前的数据估计后冻结；2020-01-01 至 2026-12-14 为样本外（1684 个交易日）。</li>
    <li>Ridge 用 10 个价量特征（r1、r2、r3、r5、mom20、mom60、vol20、vol60、ma_gap、rsi14）预测未来 5 日收益，每 20 个交易日滚动重训，最少 750 个训练日，α=10，且训练标签只用当时已知的收益。</li>
    <li>策略成本 5bp/边；MA20/60、GARCH 15% 波动率目标、Ridge 5 日方向各自的仓位与换手见报告表。</li>
  </ul>
  <h3>月频截面（xs2 / xs3 / 数据动画 / 摩擦）</h3>
  <ul>
    <li>因子面板 2018-01 至 2026-11 共 107 个月（计算第一个因子需要 252 个交易日历史，日线从 2017-10-31 开始）。</li>
    <li>前 12 个月只用于训练；样本外为 2019-01 至 2026-11 共 95 个月。每月末用之前所有已知月份扩张窗口重训（xs2 / xs3 中每月都重训），训练标签是「当月因子 → 次月收益」，预测月不使用未来数据。</li>
    <li>xs2 / xs3 / 数据动画的净值口径：Q5 多头 = 预测得分最高的 20% 等权（约 120–160 只），月度调仓；<strong>成本 10bp/边 × 换手</strong>（买入与卖出各按成交额 10bp；换手 = 相邻两期持仓权重差的绝对值之和）。不含印花税、冲击、涨跌停与整手约束——这些由目标五的摩擦模型单独处理。</li>
  </ul>
  <h3>摩擦（目标五）与 ETF（目标三）</h3>
  <ul>
    <li>股票逐笔：100 股整手；T+1 开盘价成交；佣金万 2.5（每笔最低 5 元）；印花税卖出单边（2023-08-28 前 0.1%、之后 0.05%）；过户费双边（2022-04-29 前 0.002%、之后 0.001%）；滑点单边 5bp；冲击成本 = 成交额 × 0.1 × 日波动 × √(成交额 / 日均成交额)，其中日均成交额用 <code>volume × close</code> 代理；开盘涨停不买、跌停不卖、停牌不交易；现金无息。信号为 xs2 同口径的 Q5 Ridge（α=30、14 个命名因子、20% 等权），94 个月（2019-03 至 2026-12）。</li>
    <li>ETF 轮动：5 只 ETF 月度调仓，12 个月动量（252 日）、200 日均线过滤、取前 2 名等权、无合格标的则 100% 国债ETF；佣金万 1（最低 5 元）+ 2bp 滑点，无印花税与过户费；折溢价情景按单边 0/5/10/20bp 计入。</li>
  </ul>

  <h2 id="models"><span class="no">06</span>模型与调参</h2>
  <h3>Ridge（闭式解）</h3>
  <p>最小化 <code>‖y − Xw‖² + α‖w‖²</code>，特征与标签均为月末截面数据；截距项被保留在方程中（xs3 修复了早期 xs2 对截距误加零惩罚导致数值爆炸的问题）。xs2 / 摩擦使用固定 α=30；xs3 的 Ridge CV 每月在 α ∈ {3, 10, 30, 100, 300, 1000} 中用下文的净化 CV 选一个。</p>
  <h3>手写梯度提升树（xs2，numpy）</h3>
  <p>25 棵树、学习率 0.08、树深 2、叶节点最少 200 个样本，逐轮拟合残差；用于与线性模型和 sklearn 实现对照。xs2 的等权打分版本把 Ridge 与手写 GBDT 的预测组合。</p>
  <h3>sklearn HistGradientBoosting（xs3）</h3>
  <p><code>HistGradientBoostingRegressor(random_state=0, early_stopping=False)</code>。固定参数版用网格第 0 组；HGB CV 每 12 个月用净化 CV 从 6 组配置里选一组：</p>
  <div class="tablewrap">
  <table>
    <thead><tr><th class="num">#</th><th class="num">max_iter</th><th class="num">learning_rate</th><th class="num">max_leaf_nodes</th><th class="num">min_samples_leaf</th><th class="num">l2_regularization</th></tr></thead>
    <tbody>
      <tr><td class="num">0（固定默认）</td><td class="num">150</td><td class="num">0.06</td><td class="num">15</td><td class="num">100</td><td class="num">1.0</td></tr>
      <tr><td class="num">1</td><td class="num">150</td><td class="num">0.06</td><td class="num">7</td><td class="num">200</td><td class="num">1.0</td></tr>
      <tr><td class="num">2</td><td class="num">300</td><td class="num">0.03</td><td class="num">31</td><td class="num">50</td><td class="num">1.0</td></tr>
      <tr><td class="num">3</td><td class="num">150</td><td class="num">0.03</td><td class="num">15</td><td class="num">100</td><td class="num">5.0</td></tr>
      <tr><td class="num">4</td><td class="num">100</td><td class="num">0.10</td><td class="num">15</td><td class="num">100</td><td class="num">1.0</td></tr>
      <tr><td class="num">5</td><td class="num">300</td><td class="num">0.06</td><td class="num">15</td><td class="num">200</td><td class="num">0.0</td></tr>
    </tbody>
  </table>
  </div>
  <h3>净化时间序列 CV（避免未来信息泄漏）</h3>
  <p>在预测月 k 之前取最近 3 个验证块，每块 12 个月（分别覆盖 k−12..k、k−24..k−12、k−36..k−24 的月份区间，且起点不早于第 12 个月）。对每个验证块，训练集只用它开始之前 2 个月及更早的月份——因为训练样本 j 的标签是 j→j+1 月收益，这样训练标签与验证块首月之间至少空出 1 个月，不会重叠。以 3 个验证块的平均截面 Spearman IC 为得分，选最高者。Ridge CV 每月选 α；HGB CV 每 12 个月选一次配置（其余月份沿用上次选择，首个调参月训练样本不足时退回第 0 组）。</p>
  <h3>集成</h3>
  <p>每月把 Ridge CV 与 HGB CV 的预测分别做截面 z-score 后等权相加（报告图例称「集成(排序平均)」），再取前 20% 构建 Q5。它的 IC 与收益都介于两者之间，没有产生额外增量。</p>

  <h2 id="terms"><span class="no">07</span>名词速查</h2>
  <div class="tablewrap">
  <table>
    <thead><tr><th>名词</th><th>含义</th></tr></thead>
    <tbody>
      <tr><td class="nowrap"><strong>IC</strong></td><td>当月截面 Spearman 秩相关：因子值（或模型得分）与<strong>次月</strong>实际收益的排序一致性。均值接近 0 说明没有稳定排序能力；|IC| ≥ 0.03–0.05 才算有些量级。</td></tr>
      <tr><td class="nowrap"><strong>ICIR / t 值</strong></td><td>ICIR = 平均 IC / IC 标准差；t ≈ ICIR × √月数。|t| &gt; 2 才谈得上统计显著，本实验所有模型的 |t| 都小于 0.8。</td></tr>
      <tr><td class="nowrap"><strong>命中率</strong></td><td>IC 表中指 IC 为正的月份占比（约 50% 即无方向稳定性）；绩效表中指持仓月份取得正收益的占比。</td></tr>
      <tr><td class="nowrap"><strong>Q5 多头</strong></td><td>每月末按得分取前 20% 等权持有（约 120–160 只），次月调仓；不是多空组合，不含做空与融券。</td></tr>
      <tr><td class="nowrap"><strong>等权基准</strong></td><td>当月全部有效股票等权持有、同样计成本与换手；比 Q5 更分散，是判断「模型有没有用」的参照。</td></tr>
      <tr><td class="nowrap"><strong>十分位组合</strong></td><td>按得分从低到高把股票分成 10 组（D1 最低、D10 最高）等权持有，看各组月均收益是否单调；单调性比最高组的绝对收益更能说明排序能力。</td></tr>
      <tr><td class="nowrap"><strong>中位个股复利</strong></td><td>把每个月全部股票收益的<strong>中位数</strong>当作月收益复利。它远低于等权，因为分布右偏 + 再平衡：少数暴涨股拉高算术平均，而中位股票长期接近零。</td></tr>
      <tr><td class="nowrap"><strong>GARCH(1,1)</strong></td><td>条件方差模型：σ²<sub>t</sub> = ω + α·r²<sub>t−1</sub> + β·σ²<sub>t−1</sub>。参数用方差目标法 + 网格/细化估计；α+β 越接近 1 说明波动记忆越长。</td></tr>
      <tr><td class="nowrap"><strong>EWMA(0.94)</strong></td><td>指数加权移动平均方差，λ=0.94；没有均值回归项的波动基准。</td></tr>
      <tr><td class="nowrap"><strong>QLIKE</strong></td><td>方差预测的损失函数：对预测方差与已实现收益平方（或已实现方差）的对数似然偏离，<strong>越低越好</strong>（本报告为负值）。</td></tr>
      <tr><td class="nowrap"><strong>VaR / ES</strong></td><td>Value-at-Risk / Expected Shortfall：给定置信度下未来 1 日损失的分位数，以及超过该分位后的平均损失。报告同时给历史模拟法与 GARCH 参数法。</td></tr>
      <tr><td class="nowrap"><strong>20 日 90% 区间</strong></td><td>以最新收盘为起点、零漂移、用 GARCH 方差逐日外推累加得到的对数正态近似区间；只描述波动范围，不是价格预测。</td></tr>
      <tr><td class="nowrap"><strong>目标波动仓位</strong></td><td>仓位 = 目标年化波动 ÷ 当前预测年化波动，上限 100%。报告用 15% 目标；例如沪深300 预测 17.65% 时建议仓位约 88%。</td></tr>
      <tr><td class="nowrap"><strong>最大回撤</strong></td><td>净值从历史高点到随后最低点的最大跌幅；数据动画里 Q5 Ridge 的 −28.1% 发生于 2026-05 的 7.66× → 2026-09 的 5.51×，到样本末仍未收复。</td></tr>
      <tr><td class="nowrap"><strong>年化换手</strong></td><td>一年内买卖权重绝对值之和（双边）；xs2 的 Q5 组合年化换手约 448%，即大约每季度把持仓换掉一遍。</td></tr>
      <tr><td class="nowrap"><strong>整手约束 / 容量</strong></td><td>A 股买入以 100 股为一手。资金越小、股价越高，越多股票买不起一手——10 万账户 9,222 次下单被跳过，82.8% 资金闲置。策略容量指策略在多大资金规模下仍能按设计执行。</td></tr>
      <tr><td class="nowrap"><strong>冲击成本</strong></td><td>大额成交推动价格的不利变动，本模型用平方根形式：成交额 × 0.1 × 日波动 × √(成交额 / 日均成交额)；1 亿资金时年化约 0.27%。</td></tr>
      <tr><td class="nowrap"><strong>幸存者偏差 / 时点偏差</strong></td><td>用「今天还活着、今天很大」的股票去回测过去：退市股与当年的大公司缺席，市值与行业用的是当前快照。</td></tr>
    </tbody>
  </table>
  </div>

  <h2 id="limits"><span class="no">08</span>限制</h2>
  <ol>
    <li><strong>幸存者与时点偏差：</strong>股票池、市值、行业都是 2026-12 的快照；退市或后来变小的公司不在池里。800 只中含 2020 年后上市的次新股，更早年份没有数据，导致早期截面股票数少于 800、权重更集中。</li>
    <li><strong>统计功效不足：</strong>95 个样本外月、一条市场路径。均值 +0.005 的 IC 与 0 无法区分；多段 walk-forward 的 IC 在 −7% 到 +5% 之间来回变号。不要把某一年的高 IC 当作模型有效。</li>
    <li><strong>研究过程本身的选择：</strong>14 个因子来自常见文献而非穷举搜索，但仍是在同一份数据上挑选；手写 GBDT 与 sklearn HGB 没有做大规模超参搜索，结论只对当前配置有效。ETF 轮动的参数与区间也没有独立样本外。</li>
    <li><strong>数据口径混用：</strong>初版用东财前复权；260 只截面用新浪未复权（未做除权调整，可能产生假的涨跌跳变）；xs2 之后用雪球前复权。复权方式与样本区间不同，跨报告的净值与收益不能直接对比。</li>
    <li><strong>摩擦与执行是近似：</strong>涨跌停用开盘价对昨收近似判断，未区分 ST（5%）与新股无涨跌幅限制日期；volume 单位未在源数据标注，冲击用 volume×close 作成交额代理；ETF 只有日线收盘价，按月末收盘换仓，略偏乐观；现金无息、未计分红税与融券成本。</li>
    <li><strong>回测不是实盘：</strong>单一路径、无市场冲击下的流动性枯竭情景、无强平与赎回压力测试。凡是要动钱的场景，请先纸面交易或小资金验证。</li>
  </ol>

  <h2 id="errata"><span class="no">09</span>已知勘误</h2>
  <ul>
    <li><strong>xs2 权重表（2026-12 发现）：</strong>旧版训练矩阵实际为 15 列（14 个命名因子 + 标准化市值残差 <code>size</code>），报告「最新权重」把 <code>size</code> 的系数误标成 <code>ind_mom</code>。xs2 的 IC / 绩效数字保留为旧口径；修正后的 14 因子口径见 xs3 报告与数据动画（数据动画使用 <code>ridge_fix</code>（α=30）与 <code>hgb_cv</code>，终点 5.92× / 6.17×）。</li>
    <li><strong>数据动画与 xs3 的口径差别：</strong>数据动画中 Q5 Ridge 用固定 α=30 的 <code>ridge_fix</code>（IC +0.0052，年化 25.19%），xs3 的「Ridge CV」是每月在训练窗口内选 α 的版本（+0.0051，年化 25.31%）；两者不可混用。数据动画的 Q5 HGB 用每 12 个月 CV 选参的 <code>hgb_cv</code>（年化 25.84%）。</li>
    <li><strong>截距惩罚：</strong>xs2 早期闭式解曾把常数列的 gram 对角设为 0（无截距惩罚）导致参数爆炸、预测到 1e25，已改为保留截距惩罚；xs3 使用修复后的版本。</li>
    <li><strong>数据源差异：</strong>初版指数/基金来自东财，xs2 之后个股来自雪球；同一交易日两个来源的复权价可能不同，勿混用。</li>
    <li><strong>94 vs 95 个月（2026-12 口径对齐）：</strong>月度因子面板的最后一个预测月是信号 2026-11-30，它的「次月收益」只取到数据末日 2026-12-14（10 个交易日），是部分月，所以 xs2 / xs3 / 数据动画有 95 个预测月、其中第 95 个不满月；仓位级摩擦回测（<code>run_frictions.py</code>）只结算已满月的 94 个持有月（信号 2019-01-31 至 2026-10-30，收益日 2019-03-01 至 2026-12-01）。对齐脚本 <code>src/window_alignment.py</code> 输出 <code>output/window_alignment.json</code>：同一 94 个月区间下 Ridge 固定 α=30 的 IC 为 +0.0067（t=0.66）、Q5 年化 25.74%，HGB 固定参数 IC −0.0037（t=−0.34）、年化 26.70%，等权 21.90%；结论与 95 个月口径一致（IC 不显著、等权 Sharpe 最高）。</li>
  </ul>

  <h2 id="repro"><span class="no">10</span>复现与产物</h2>
  <p>环境：Python 3.10+、numpy、pandas；xs3 另需 scikit-learn（装在 <code>quant-lab/.libs/</code>，不污染全局，已被 gitignore；安装方式见 README：<code>pip download … -i https://pypi.org/simple</code> 后 <code>pip install --no-index --find-links .wheels --no-deps --target .libs scikit-learn scipy joblib threadpoolctl cloudpickle narwhals</code>）。全部命令在 <code>quant-lab/</code> 目录下执行：</p>
<pre><code>rem 基础：波动率实验 + 初版 260 只截面 + 风险工具包 + ETF 轮动 + 摩擦细化
python run_all.py
python run_cross_section.py
python run_risk.py
python run_etf_rotation.py
python run_frictions.py

rem 升级版 800 只截面数据（首次约 15–20 分钟，支持断点续抓）
python src/fetch_full.py
python run_xs2.py

rem 模型生产化（先缓存面板，再跑 xs3；约 5–8 分钟）
python src/xs_cache.py
set PYTHONPATH=.libs &amp;&amp; python run_xs3.py

rem 口径对齐（95 个预测月 vs 94 个完整持有月；约 4 秒）
set PYTHONPATH=.libs &amp;&amp; python src/window_alignment.py

rem 数据动画与网站
python src/build_story.py
python src/build_site.py
python -m http.server 8770 --directory site

rem 实时面板（独立服务，盘中展示用）
python live/live_server.py --port 8765</code></pre>
  <p><strong>产物：</strong>每份报告都有同名 <code>output/*_metrics.json</code>（零依赖可读，本页所有数字的来源）；<code>output/window_alignment.json</code> 是 94/95 个月口径对齐的对照数字；<code>output/data_story.html</code> 与 <code>story_metrics.json</code> 是数据动画及其批注数字；<code>site/</code> 是由 <code>src/build_site.py</code> 生成的静态网站（含本页、首页、实盘落地页 <code>real_trading.html</code>、数据动画与 7 份报告）。详细目录、字段与每份报告的数字见仓库内 <code>quant-lab/README.md</code>，实盘落地方案的完整版见 <code>quant-lab/docs/real_trading_plan.md</code>。</p>

  <div class="tnote" style="border-top:1px solid var(--line);padding-top:14px;margin-top:30px"><strong>定位声明：</strong>本站是一个可复现的统计实验与可视化作品，记录的是历史数据里「什么能被预测、什么不能」。它不推荐任何股票、基金或交易策略，也不构成投资建议。</div>
</div>
</main>

<footer>
  <div class="wrap">
    <div class="row">
      <div>quant-lab · 数据与方法</div>
      <div><a href="index.html">← 返回首页</a> · <a href="data_story.html">数据动画</a></div>
    </div>
  </div>
</footer>
</body>
</html>
"""


# ---------------------------------------------------------------- 实盘落地页

REAL_TRADING = r"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>实盘落地方案 · quant-lab</title>
<meta name="description" content="目标三实盘落地方案摘要：ETF 动量轮动规则与回测、执行清单、风险叠加模块、方案 A/B/C、数据源与交易接口对比、合规提示、落地路线与预期、待人工确认。">
<style>__CSS__</style>
</head>
<body>
<header class="top">
  <div class="wrap wide bar">
    <a class="name" href="index.html">quant-lab<span>A 股量化实验</span></a>
    <nav>
      <a href="index.html">首页</a>
      <a href="methods.html">数据与方法</a>
      <a class="here" href="real_trading.html">实盘落地</a>
      <a href="data_story.html">数据动画</a>
      <a href="index.html#reports">报告索引</a>
    </nav>
  </div>
</header>

<main>
<div class="wrap">
  <div class="title">
    <div class="kicker">Target 3 · Real Trading</div>
    <h1>实盘落地：从研究到可执行</h1>
    <p class="dek">研究给出的是概率与成本，不是下单指令。这一页把目标三的实盘落地方案压缩成可读摘要：先做什么、怎么执行、有哪些替代方案、用什么接口、合规边界在哪、合理预期是什么，以及仍需人工确认的事。完整版在仓库 <code>quant-lab/docs/real_trading_plan.md</code>。</p>
    <div class="toc">
      <b>本页目录</b>
      <ol>
        <li><a href="#position">定位：三个目标</a></li>
        <li><a href="#plan-a">方案 A：ETF 动量轮动</a></li>
        <li><a href="#exec">执行清单</a></li>
        <li><a href="#risk-overlay">风险叠加模块</a></li>
        <li><a href="#plan-bc">方案 B 与 C：替代方法</a></li>
        <li><a href="#data-src">数据源对比</a></li>
        <li><a href="#brokers">交易接口对比</a></li>
        <li><a href="#compliance">合规提示</a></li>
        <li><a href="#roadmap">落地路线与预期</a></li>
        <li><a href="#open">仍待人工确认</a></li>
      </ol>
    </div>
  </div>

  <div class="key">
    <p><strong>先结论：</strong>对个人而言，最稳妥的起步不是直接上选股模型（IC 不显著、换手高、小资金被整手约束吃掉年化），而是 <strong>ETF 动量轮动原型</strong>——低换手、规则透明、成本敏感度低——叠加严格的风险模块，先纸面交易/小资金验证。方案 B（指数增强、量化私募、FOF）与 C（半自动条件单/纪律定投）是可替代路径。任何程序化交易，先向券商报备。</p>
  </div>

  <h2 id="position"><span class="no">01</span>定位：三个目标里的「最后一公里」</h2>
  <div class="tablewrap">
  <table>
    <thead><tr><th>目标</th><th>回答的问题</th><th>产物</th><th>状态</th></tr></thead>
    <tbody>
      <tr><td class="nowrap">一 · 风险工具包</td><td>现在风险多大？该拿多少仓位？</td><td><a href="risk_report.html">risk_report.html</a></td><td>已交付</td></tr>
      <tr><td class="nowrap">二 · 升级研究截面</td><td>扩到 800 只、14 因子、中性化、模型生产化后能否选出 alpha？</td><td><a href="xs2_report.html">xs2_report.html</a> · <a href="xs3_report.html">xs3_report.html</a></td><td>已交付（结论：IC 近零）</td></tr>
      <tr><td class="nowrap">三 · 实盘落地</td><td>如果真要动钱：做什么、怎么做、用什么接口、预期多少？</td><td>本页 + <code>docs/real_trading_plan.md</code></td><td>方案与清单已出；接口开通、合规报备与资金决策待人工确认</td></tr>
    </tbody>
  </table>
  </div>

  <h2 id="plan-a"><span class="no">02</span>方案 A（推荐入门）：ETF 动量轮动 + 风险叠加</h2>
  <p><strong>资产池（5 只 ETF）：</strong>沪深300ETF（510300）、中证500ETF（510500）、创业板ETF（159915）、黄金ETF（518880）、国债ETF（511010）。未纳入纳指 ETF：QDII 溢价与未复权瑕疵。</p>
  <p><strong>规则：</strong>每月最后一个交易日计算 12 个月动量（252 个交易日）与 200 日均线；只保留「动量 &gt; 0 且收盘价站上 200 日线」的非国债 ETF；取动量前 2 名等权持有；若没有合格标的，100% 持有国债 ETF。次月首个交易日调仓，单边成本 5bp。</p>
  <div class="tablewrap">
  <table>
    <thead><tr><th>2019-02 至 2026-12（81 个月）</th><th class="num">累计净值</th><th class="num">年化收益</th><th class="num">年化波动</th><th class="num">Sharpe</th><th class="num">最大回撤</th><th class="num">持仓月胜率</th></tr></thead>
    <tbody>
      <tr><td>ETF 动量轮动（top-2）</td><td class="num">1.66×</td><td class="num">15.63%</td><td class="num">16.62%</td><td class="num">0.96</td><td class="num">−20.8%</td><td class="num">64.2%</td></tr>
      <tr><td>沪深300ETF 买入持有</td><td class="num">1.11×</td><td class="num">1.55%</td><td class="num">19.02%</td><td class="num">0.17</td><td class="num">−39.8%</td><td class="num">53.1%</td></tr>
      <tr><td>五资产等权</td><td class="num">1.44×</td><td class="num">5.53%</td><td class="num">15.51%</td><td class="num">0.42</td><td class="num">−23.4%</td><td class="num">53.1%</td></tr>
    </tbody>
  </table>
  </div>
  <p class="tnote"><strong>局限（先读再决定）：</strong>单一区间、无独立样本外；12 个月动量、前 2 名、200 日线过滤、国债兜底都是常见设定而非搜索所得，但规则也看过同一段历史；同一区间 top-1 的年化更高（约 23%），选 top-2 是出于分散而非最优；ETF 日线未计分红、股息税与申赎微观结构。参见 <a href="etf_rotation.html">etf_rotation.html</a> 与摩擦敏感性报告 <a href="frictions_report.html">frictions_report.html</a>（折溢价 0/5/10/20bp 对应年化 15.70%/15.51%/15.33%/14.96%，100 万含 10bp 为 15.33%）。</p>
  <h3>为什么它比「选股打分直接买」更适合实盘起步</h3>
  <ul>
    <li>月频、低换手（top-2、最多 5 个标的），交易与跟踪成本低、可容量大；</li>
    <li>规则只有 3 条（动量 &gt; 0、200 日线、取前 2），可手工复核，不存在模型漂移；</li>
    <li>国债 ETF 兜底让「不合格就空仓到类现金」成为制度，而不是临场情绪；</li>
    <li>没有个股整手碎片化问题：10 万到 1 亿在 10bp 口径下年化均约 15.33%（摩擦报告）。</li>
  </ul>

  <h2 id="exec"><span class="no">03</span>执行清单</h2>
  <ol>
    <li><strong>时点：</strong>每月最后一个交易日 14:50 后计算信号（用当日收盘价近似）；次月首个交易日 10:00 后交易，避开开盘集合竞价异常。</li>
    <li><strong>下单：</strong>优先限价单或简单 TWAP 拆单；单只 ETF 单笔不超过其近 5 日日均成交量的 1%；流动性差时放宽到 3 笔。</li>
    <li><strong>记录：</strong>每期记录信号、实际成交价、滑点、份额、净值；与回测按月对账，偏差 &gt; 0.3%/月要能解释。</li>
    <li><strong>异常暂停：</strong>ETF 停牌、折溢价 &gt; 2%、单日成交额骤降 &gt; 70% 或券商接口故障时，当期不交易并记录原因。</li>
    <li><strong>验证节奏：</strong>先模拟盘完整跑 3 个月，或用不超过净资产 1% 的小资金实盘 3 个月；再决定是否放大。</li>
  </ol>

  <h2 id="risk-overlay"><span class="no">04</span>风险叠加模块（建议叠加在方案 A 上）</h2>
  <div class="tablewrap">
  <table>
    <thead><tr><th>模块</th><th>规则</th><th>作用</th></tr></thead>
    <tbody>
      <tr><td class="nowrap">波动率目标（建议）</td><td>20 日年化波动 &gt; 20% 时，按 20% / 实际波动降仓；单边上限 100%</td><td>控制极端波动期的敞口，与 <a href="risk_report.html">risk_report.html</a> 的 15% 目标波动口径同源</td></tr>
      <tr><td class="nowrap">回撤熔断（建议）</td><td>组合回撤 &gt; 15% 时风险资产减半；&gt; 25% 时清空风险资产，季度复核后再恢复</td><td>避免回撤期的情绪化决策，但会牺牲部分反弹收益（未在本站回测中验证）</td></tr>
      <tr><td class="nowrap">相关性合并（建议）</td><td>权益类 ETF 60 日滚动相关 &gt; 0.9 时视为同一敞口，不重复分配权重</td><td>避免 top-2 实际是同一风格的杠杆——2026-12-14 沪深300 与创业板 60 日相关 0.940</td></tr>
      <tr><td class="nowrap">定期复核（建议）</td><td>每季度检查规则是否仍被遵守、成本假设是否变化、规模是否影响执行</td><td>把「规则漂移」与「市场环境漂移」分开</td></tr>
    </tbody>
  </table>
  </div>
  <p class="tnote">上面的叠加规则是落地方案里的<strong>建议</strong>，不是本站已回测的结论；它们会改变收益分布。风险工具报告给出的是当下刻度：2026-12-14 沪深300 GARCH 年化波动 17.0%（近三年 66.7% 分位），15% 目标仓位 88%；中证500 与创业板波动分位超过 90%，建议仓位仅 45% 与 33%。</p>

  <h2 id="plan-bc"><span class="no">05</span>方案 B 与 C：如果不想/不能自己执行</h2>
  <div class="tablewrap">
  <table>
    <thead><tr><th>路径</th><th>是什么</th><th>适合谁</th><th>尽调 / 注意</th></tr></thead>
    <tbody>
      <tr><td class="nowrap">方案 B1 · 指数增强 ETF / 公募</td><td>在指数基础上做有限主动偏离，费用低、透明</td><td>想省心、能接受跟踪误差与阶段性跑输</td><td>看超额来源、跟踪误差、规模与费率；不要只看近 1 年排名</td></tr>
      <tr><td class="nowrap">方案 B2 · 量化私募</td><td>交给专业管理人，策略多样（中性、指增、CTA）</td><td>可承受锁定期与回撤、资金门槛达标</td><td>尽调：超额来源、是否加杠杆、持仓集中度、锁定期/赎回条款、费率、规模衰减、极端行情表现（如 2024-02 小微盘流动性危机）</td></tr>
      <tr><td class="nowrap">方案 B3 · FOF / 组合</td><td>用 2–3 个低相关策略做组合</td><td>不想押注单一策略</td><td>看底层穿透与双重收费；分散不等于保本</td></tr>
      <tr><td class="nowrap">方案 C · 半自动与纪律定投</td><td>券商条件单 / 止损 / 网格 + 宽基定投；信号由脚本提示、人工下单</td><td>不想写程序化接口、或达不到量化私募门槛</td><td>半自动无法做月度排名切换；定投不择时，需清楚其收益来源是长期持有而非策略 alpha</td></tr>
    </tbody>
  </table>
  </div>
  <p class="tnote"><strong>警惕危险信号：</strong>承诺年化 20%+ 且低回撤、拒绝提供底层净值或托管证明、要求把钱转到个人账户、频繁更换产品名称或管理人、催促尽快签约。</p>

  <h2 id="data-src"><span class="no">06</span>数据源对比（研究/信号层）</h2>
  <div class="tablewrap">
  <table>
    <thead><tr><th>数据源</th><th>类型 / 费用</th><th>覆盖与频率</th><th>本次项目实测 / 备注</th></tr></thead>
    <tbody>
      <tr><td class="nowrap">雪球 kline</td><td>非官方公开接口，免费，需 cookie</td><td>A 股/ETF 日线前复权，1000 根/请求</td><td>本次 xs2/xs3 的 800 只日线与数据动画数据来源，稳定可用；非官方接口可能变动</td></tr>
      <tr><td class="nowrap">新浪财经</td><td>非官方公开接口，免费</td><td>日线约 1900 根（2019-02 起）不复权；市值榜 / 行业</td><td>本次 260 只初版截面、ETF 轮动、市值榜使用；前复权因子需自行用 <code>adj=raw/f</code> 计算（已用 600519 对比雪球 1001.27 验证）</td></tr>
      <tr><td class="nowrap">东方财富 push2</td><td>非官方公开接口，免费</td><td>日线前复权 fqt=1；实时快照</td><td>第一版指数/基金数据来源；本次抓取 800 只个股时全量接口限流/断连，限流前可用</td></tr>
      <tr><td class="nowrap">腾讯 ifzq/appstock</td><td>非官方公开接口，免费</td><td>日线，640 根/请求，前复权 qfqday</td><td>本次批量抓取时返回 501 / 限流，未能承担全量任务</td></tr>
      <tr><td class="nowrap">Tushare Pro</td><td>官方 API，积分/付费</td><td>全市场行情、财务、因子</td><td>需注册 token；适合需要稳定 SLA 与财务数据的场景</td></tr>
      <tr><td class="nowrap">AkShare</td><td>开源聚合库，免费</td><td>聚合以上公开源</td><td>底层仍依赖公开接口，可用性随上游波动；建议只作备用</td></tr>
      <tr><td class="nowrap">聚宽 / 米筐 / 掘金</td><td>商业量化平台</td><td>数据 + 回测 + 模拟/实盘接入</td><td>历史与财务数据质量更稳定，通常按年付费；科研/机构常用</td></tr>
      <tr><td class="nowrap">Wind / 同花顺 iFinD</td><td>机构终端，贵</td><td>全品类、Level-1/2、因子库</td><td>个人成本高；机构与量化私募常用</td></tr>
    </tbody>
  </table>
  </div>

  <h2 id="brokers"><span class="no">07</span>交易接口对比（执行层）</h2>
  <div class="tablewrap">
  <table>
    <thead><tr><th>方式</th><th>类型</th><th>门槛 / 条件</th><th>适合</th><th>备注</th></tr></thead>
    <tbody>
      <tr><td class="nowrap">miniQMT / QMT（迅投券商版）</td><td>券商官方 Python API（券商采购的 QMT）</td><td>需向券商申请开通，通常有资产门槛，需程序化交易报备</td><td>月频调仓自动化，中小资金可承受</td><td>API 能力随券商版本差异大；先用模拟环境验证</td></tr>
      <tr><td class="nowrap">PTrade（恒生，券商托管）</td><td>券商托管量化平台</td><td>视券商开通政策与资产要求</td><td>不想自建服务器</td><td>策略运行在券商环境，注意版本与回测一致性</td></tr>
      <tr><td class="nowrap">同花顺 iFinD / 交易接口</td><td>商业行情与交易网关</td><td>付费；交易接口视券商合作</td><td>机构 / 多策略</td><td>费用高，个人不划算</td></tr>
      <tr><td class="nowrap">easytrader 等模拟客户端</td><td>非官方 GUI 自动化</td><td>无官方授权</td><td>不推荐</td><td>脆弱、随客户端升级失效，且有合规风险</td></tr>
      <tr><td class="nowrap">人工下单 + 信号推送</td><td>脚本只负责算信号与提醒</td><td>零门槛</td><td>月频低换手的方案 A 完全足够</td><td>最简单可靠；代价是执行延迟与人为纪律，需要记录对账</td></tr>
    </tbody>
  </table>
  </div>

  <h2 id="compliance"><span class="no">08</span>合规提示</h2>
  <ul>
    <li>程序化交易需按券商要求报备（策略类型、接口、资金规模等），以所在券商与当地监管的最新规定为准；本页不是法律意见。</li>
    <li>不得进行异常交易、频繁撤单、自成交、对倒等行为；月频策略本身不涉及高频，但仍需遵守交易所与券商规则。</li>
    <li>不承诺收益、不代客理财、不为他人提供收益保证；若涉及他人资金需相应资质。</li>
    <li>ETF 与基金投资有风险，回测不代表未来；本页不推荐任何具体股票、基金或交易策略。</li>
  </ul>

  <h2 id="roadmap"><span class="no">09</span>落地路线与合理预期</h2>
  <div class="tablewrap">
  <table>
    <thead><tr><th>阶段</th><th>时间</th><th>动作</th><th>进入下一阶段的条件</th></tr></thead>
    <tbody>
      <tr><td class="nowrap">0 · 认知</td><td>第 0–1 月</td><td>读完报告与风险刻度，确定自己的风险预算、可承受回撤与资金期限</td><td>能说清策略在什么行情会失效、为什么仍要用它</td></tr>
      <tr><td class="nowrap">1 · 模拟盘</td><td>第 1–4 月</td><td>按规则模拟 3–4 个月，记录信号价 vs 成交价、滑点、月度偏差</td><td>平均偏差可解释且 &lt; 0.3%/月，无纪律违规</td></tr>
      <tr><td class="nowrap">2 · 小资金实盘</td><td>第 4–7 月</td><td>投入不超过净资产 5–10%，按月对账</td><td>实盘与模拟/回测偏差在可解释范围</td></tr>
      <tr><td class="nowrap">3 · 放大或回退</td><td>第 7–12 月</td><td>偏差可解释则按原计划放大；否则停止并回到方案 B/C</td><td>—</td></tr>
      <tr><td class="nowrap">全程纪律</td><td>始终</td><td>无杠杆；单一策略不超过风险资产 50%；季度复核</td><td>—</td></tr>
    </tbody>
  </table>
  </div>
  <p><strong>合理预期：</strong>长期年化约 5–10%、最大回撤 15–25%、Sharpe 0.4–0.8（这是对「可落地个人策略」的谨慎区间，不是本公司或本站的收益承诺）；月频策略可能连续 12 个月跑输指数，这是低换手的代价，不是规则失效的充分证据，但需设定失效判断标准（如规则连续多年无效、或回撤超过预算）。</p>

  <h2 id="open"><span class="no">10</span>仍待人工确认的空白点</h2>
  <ol>
    <li>你所在券商是否支持 miniQMT / PTrade？具体资产门槛、接口费用与开通流程是什么？</li>
    <li>程序化交易报备的具体流程与所需材料（以你的券商与当地监管为准）。</li>
    <li>实盘资金规模与可承受最大回撤（决定是否值得用方案 A 或直接选方案 B/C）。</li>
    <li>你是否接受月频低换手策略可能连续 12 个月跑输指数，以及回撤熔断/波动率目标会牺牲部分反弹收益。</li>
    <li>数据源预算与合规要求：是否愿意为 Tushare Pro / 商业数据付费？是否需要 Level-2？</li>
    <li>ETF 分红/税费、折溢价、停牌的实盘处理细则，以及分红再投资假设对回测的影响。</li>
    <li>落地方案中的风险叠加规则（波动率目标、回撤熔断、相关性合并）尚未在本站回测中验证；上线前需纸面跟踪。</li>
  </ol>

  <div class="tnote" style="border-top:1px solid var(--line);padding-top:14px;margin-top:30px"><strong>定位声明：</strong>本站是一个可复现的统计实验与可视化作品，记录的是历史数据里「什么能被预测、什么不能」。它不推荐任何股票、基金或交易策略，也不构成投资建议。任何实盘决策请先纸面交易/小资金验证并咨询持牌专业人士。</div>
</div>
</main>

<footer>
  <div class="wrap">
    <div class="row">
      <div>quant-lab · 实盘落地方案（目标三摘要）</div>
      <div><a href="index.html">← 返回首页</a> · <a href="methods.html">数据与方法</a> · <a href="data_story.html">数据动画</a></div>
    </div>
    <p>完整版（更细的尽调清单、接口与合规说明）见仓库 <code>quant-lab/docs/real_trading_plan.md</code>。数字来源：<code>quant-lab/output/*_metrics.json</code> 与各报告脚本。</p>
  </div>
</footer>
</body>
</html>
"""


def alignment_table():
    """把 output/window_alignment.json 渲染成 94 vs 95 个月对照表。"""
    with open(os.path.join(OUT, "window_alignment.json"), encoding="utf-8") as fh:
        wa = json.load(fh)
    names = ["ridge_fix", "ridge_cv", "hgb_fix", "hgb_cv", "ens"]
    rows = []
    for n in names:
        w95, w94 = wa["w95"]["models"][n], wa["w94"]["models"][n]
        rows.append(
            "<tr><td>%s</td><td class=\"num\">%+.4f (t %+.2f)</td><td class=\"num\">%.2f%%</td><td class=\"num\">%.2f</td>"
            "<td class=\"num\">%.1f%%</td><td class=\"num\">%+.4f (t %+.2f)</td><td class=\"num\">%.2f%%</td>"
            "<td class=\"num\">%.2f</td><td class=\"num\">%.1f%%</td></tr>" % (
                wa["labels"][n], w95["ic"]["mean"], w95["ic"]["t"], w95["perf"]["cagr"] * 100, w95["perf"]["sharpe"],
                w95["perf"]["mdd"] * 100, w94["ic"]["mean"], w94["ic"]["t"], w94["perf"]["cagr"] * 100,
                w94["perf"]["sharpe"], w94["perf"]["mdd"] * 100))
    e95, e94 = wa["w95"]["ew"]["perf"], wa["w94"]["ew"]["perf"]
    rows.append(
        "<tr><td><strong>等权基准 800 只</strong></td><td class=\"num\">—</td><td class=\"num\">%.2f%%</td><td class=\"num\">%.2f</td>"
        "<td class=\"num\">%.1f%%</td><td class=\"num\">—</td><td class=\"num\">%.2f%%</td><td class=\"num\">%.2f</td>"
        "<td class=\"num\">%.1f%%</td></tr>" % (
            e95["cagr"] * 100, e95["sharpe"], e95["mdd"] * 100, e94["cagr"] * 100, e94["sharpe"], e94["mdd"] * 100))
    return (
        "  <div class=\"tablewrap\">\n  <table>\n    <thead><tr><th rowspan=\"2\">模型</th>"
        "<th colspan=\"4\" style=\"text-align:center\">95 个预测月（含 2026-12 部分月）</th>"
        "<th colspan=\"4\" style=\"text-align:center\">94 个完整月（对齐摩擦回测）</th></tr>"
        "<tr><th class=\"num\">平均月 IC (t)</th><th class=\"num\">年化收益</th><th class=\"num\">Sharpe</th><th class=\"num\">最大回撤</th>"
        "<th class=\"num\">平均月 IC (t)</th><th class=\"num\">年化收益</th><th class=\"num\">Sharpe</th><th class=\"num\">最大回撤</th></tr></thead>\n"
        "    <tbody>\n      " + "\n      ".join(rows) + "\n    </tbody>\n  </table>\n  </div>\n"
        "  <p class=\"tnote\">95 个月窗口：信号 2019-01-31 至 2026-11-30，末月收益只到 2026-12-14；94 个月窗口：信号 2019-01-31 至 2026-10-30，持有 2019-02 至 2026-11。"
        "Q5 = 每月预测前 20% 等权、10bp/边×换手、月末收盘价计算收益（不含整手/冲击/税费，后者见上表逐笔模拟）。两窗口的差异只来自剔除部分月，不是模型变了。来源：<code>output/window_alignment.json</code>。</p>\n"
    )


def _inject_back(html_text, snippet):
    i = html_text.rfind("</body>")
    if i < 0:
        return html_text + snippet
    return html_text[:i] + snippet + html_text[i:]


def build():
    if os.path.isdir(SITE):
        shutil.rmtree(SITE)
    os.makedirs(os.path.join(SITE, "assets"))

    css = CSS.lstrip("\n")
    with open(os.path.join(SITE, "assets", "site.css"), "w", encoding="utf-8") as fh:
        fh.write(css)
    align_html = alignment_table()
    for name, tpl in (("index.html", INDEX), ("methods.html", METHODS), ("real_trading.html", REAL_TRADING)):
        html = tpl.lstrip("\n").replace("__CSS__", css)
        if name == "index.html":
            html = html.replace("__ALIGN__", align_html)
        with open(os.path.join(SITE, name), "w", encoding="utf-8") as fh:
            fh.write(html)

    # 报告与数据动画（原样拷贝 + 返回首页胶囊）
    with open(os.path.join(OUT, "data_story.html"), encoding="utf-8") as fh:
        story = fh.read()
    with open(os.path.join(SITE, "data_story.html"), "w", encoding="utf-8") as fh:
        fh.write(_inject_back(story, BACK_DARK))
    for fn in REPORT_FILES:
        with open(os.path.join(OUT, fn), encoding="utf-8") as fh:
            html = fh.read()
        with open(os.path.join(SITE, fn), "w", encoding="utf-8") as fh:
            fh.write(_inject_back(html, BACK_LIGHT))

    total = 0
    n = 0
    for base, _, files in os.walk(SITE):
        for f in files:
            n += 1
            total += os.path.getsize(os.path.join(base, f))
    print("site ->", SITE, "| files:", n, "| MB:", round(total / 1e6, 2))
    print("open  :", "file:///" + os.path.join(SITE, "index.html").replace("\\", "/"))


if __name__ == "__main__":
    build()
