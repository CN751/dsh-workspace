# -*- coding: utf-8 -*-
"""把 quant-lab 的产物组装成一个可直接托管的静态网站（site/）。

用法：
    python src/build_site.py

输入（都在 quant-lab/output/ 与仓库内）：
    data_story.html, xs3_report.html, frictions_report.html, xs2_report.html,
    risk_report.html, etf_rotation.html, cross_section_report.html, report.html,
    preview_*.png
输出：
    quant-lab/site/
        index.html              首页（叙事 / 数据动画 / 报告卡片）
        methods.html            方法与边界
        data_story.html         交互数据动画（原样拷贝 + 右上角返回首页）
        *_report.html ...       各报告（原样拷贝 + 右下角返回首页）
        assets/site.css         首页与方法页样式
        img/*.png               缩略图

所有页面使用相对链接，既可以直接 file:// 打开，也可以放到任意静态托管
（GitHub Pages / 对象存储 / `python -m http.server`）。
"""
import os
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)          # quant-lab/
OUT = os.path.join(ROOT, "output")
SITE = os.path.join(ROOT, "site")

# ---------------------------------------------------------------- 被注入的返回条

BACK_LIGHT = (
    '<a class="ql-back" href="index.html" title="返回 quant-lab 首页">← quant-lab 首页</a>'
    '<style>.ql-back{position:fixed;right:16px;bottom:16px;z-index:2147483647;'
    'font:600 12.5px/1 system-ui,-apple-system,"Segoe UI","Microsoft YaHei",sans-serif;'
    'padding:10px 14px;border-radius:999px;background:#0f172a;color:#fff;text-decoration:none;'
    'box-shadow:0 6px 20px rgba(15,23,42,.28);opacity:.92}'
    '.ql-back:hover{background:#2f5bea;opacity:1}</style>'
)
BACK_DARK = (
    '<a class="ql-back" href="index.html" title="返回 quant-lab 首页">← quant-lab 首页</a>'
    '<style>.ql-back{position:fixed;right:18px;top:16px;z-index:2147483647;'
    'font:600 12.5px/1 system-ui,-apple-system,"Segoe UI","Microsoft YaHei",sans-serif;'
    'padding:8px 14px;border-radius:999px;background:rgba(18,26,44,.86);color:#dbe5f5;'
    'border:1px solid #2b3b58;text-decoration:none;backdrop-filter:blur(6px)}'
    '.ql-back:hover{border-color:#5b7bd8;color:#fff}</style>'
)

REPORT_FILES = [
    # (源文件, 首页卡片是否使用)
    "xs3_report.html", "frictions_report.html", "xs2_report.html",
    "risk_report.html", "etf_rotation.html", "cross_section_report.html", "report.html",
]
STORIES = ["data_story.html"]
IMG_MAP = {
    "story.png": "preview_story_2026-06.png",
    "story_final.png": "preview_story_final.png",
    "xs3.png": "preview_xs3_equity.png",
    "frictions.png": "preview_frictions_cost.png",
    "frictions_eq.png": "preview_frictions_equity.png",
    "xs2.png": "preview_xs2_equity.png",
    "xs2_heat.png": "preview_xs2_heatmap.png",
    "risk.png": "preview_risk_vol.png",
    "etf.png": "preview_etf_equity.png",
    "xs.png": "preview_xs_01_ic_heatmap.png",
    "report.png": "preview_price.png",
}

# ---------------------------------------------------------------- CSS

CSS = r"""
:root{
  --ink:#0b1220;--body:#3b4759;--mut:#6b7789;--line:#e3e8f0;--bg:#f5f7fb;--card:#fff;
  --acc:#2f5bea;--acc-d:#1e3fae;--teal:#0e9f8a;--amber:#c48a16;--red:#d64545;--green:#158f6b;
}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Hiragino Sans GB","Microsoft YaHei","Noto Sans SC",sans-serif;color:var(--ink);background:var(--bg);line-height:1.65;-webkit-font-smoothing:antialiased;text-rendering:optimizeLegibility}
a{color:inherit}
img{max-width:100%}
.wrap{max-width:1120px;margin:0 auto;padding:0 24px}
.wrap.narrow{max-width:900px}
/* ---------------- header ---------------- */
header.site{position:sticky;top:0;z-index:50;backdrop-filter:saturate(160%) blur(12px);-webkit-backdrop-filter:saturate(160%) blur(12px);background:rgba(245,247,251,.84);border-bottom:1px solid rgba(226,232,240,.9)}
.nav{display:flex;align-items:center;gap:22px;min-height:62px}
.brand{display:flex;align-items:center;gap:10px;text-decoration:none;font-weight:750;letter-spacing:-.01em;font-size:16px;white-space:nowrap}
.brand .mark{width:30px;height:30px;border-radius:9px;background:linear-gradient(135deg,#2f5bea,#0e9f8a);display:grid;place-items:center;color:#fff;font-size:12px;font-weight:800;letter-spacing:.02em}
.brand small{font-weight:500;color:var(--mut);font-size:12.5px;margin-left:2px}
.nav .links{display:flex;gap:2px;margin-left:auto;align-items:center}
.nav .links a{padding:8px 13px;border-radius:999px;text-decoration:none;color:#475569;font-size:13.5px;font-weight:550;white-space:nowrap}
.nav .links a:hover{background:#e9eefb;color:var(--acc-d)}
.nav .links a.go{background:#0f172a;color:#fff;margin-left:8px;padding:8px 15px}
.nav .links a.go:hover{background:var(--acc)}
@media(max-width:780px){
  .nav{flex-wrap:wrap;padding:10px 0 8px;gap:6px;min-height:0}
  .nav .links{margin-left:0;width:100%;overflow-x:auto;-webkit-overflow-scrolling:touch}
  .nav .links a.go{margin-left:0}
}
/* ---------------- hero ---------------- */
.hero{position:relative;overflow:hidden;padding:58px 0 30px}
.hero:before{content:"";position:absolute;top:-300px;right:-160px;width:760px;height:760px;border-radius:50%;background:radial-gradient(closest-side,rgba(47,91,234,.15),rgba(14,159,138,.06) 55%,transparent 72%);pointer-events:none}
.hero .grid{display:grid;grid-template-columns:1.02fr .98fr;gap:46px;align-items:center;position:relative}
.eyebrow{display:inline-flex;align-items:center;gap:8px;font-size:11.5px;font-weight:700;letter-spacing:.13em;color:var(--acc-d);text-transform:uppercase;background:#e8eefc;border:1px solid #d3e0fb;padding:6px 12px;border-radius:999px}
.eyebrow i{width:6px;height:6px;border-radius:50%;background:var(--teal);display:inline-block}
h1{font-size:clamp(33px,4.4vw,52px);line-height:1.15;letter-spacing:-.022em;margin:18px 0 16px;font-weight:800}
h1 em{font-style:normal;background:linear-gradient(100deg,#2f5bea 0%,#0e9f8a 78%);-webkit-background-clip:text;background-clip:text;color:transparent}
.lede{font-size:16.5px;color:#475569;max-width:560px;margin:0 0 26px}
.lede b{color:var(--ink);font-weight:650}
.cta{display:flex;gap:11px;flex-wrap:wrap;margin-bottom:24px}
.btn{display:inline-flex;align-items:center;gap:8px;padding:12px 20px;border-radius:12px;text-decoration:none;font-weight:650;font-size:14px;transition:transform .15s,background .15s,border-color .15s,box-shadow .15s;border:1px solid transparent;cursor:pointer}
.btn.p{background:#0f172a;color:#fff;box-shadow:0 10px 26px -10px rgba(15,23,42,.45)}
.btn.p:hover{background:var(--acc);transform:translateY(-1px)}
.btn.s{background:#fff;color:#0f172a;border-color:#d8e0ec}
.btn.s:hover{border-color:var(--acc);color:var(--acc-d)}
.btn.amber{background:#ffd166;color:#1a2233}
.btn.amber:hover{background:#ffe08f;transform:translateY(-1px)}
.btn.ghost{color:#dbe5f5;border-color:#2b3a57;background:rgba(255,255,255,.03)}
.btn.ghost:hover{border-color:#5b7bd8;color:#fff}
.facts{display:flex;gap:20px;flex-wrap:wrap;font-size:12.5px;color:var(--mut)}
.facts span b{color:var(--ink);font-weight:700}
.shot{position:relative;border-radius:18px;overflow:hidden;box-shadow:0 34px 64px -30px rgba(15,23,42,.55),0 0 0 1px rgba(15,23,42,.1);background:#0b1220}
.shot img{display:block;width:100%;height:auto}
.shot .cap{position:absolute;left:14px;bottom:14px;background:rgba(11,18,32,.84);color:#e2e8f0;font-size:11.5px;padding:6px 11px;border-radius:999px;backdrop-filter:blur(6px)}
@media(max-width:920px){.hero .grid{grid-template-columns:1fr;gap:30px}.hero{padding-top:40px}}
/* ---------------- stats strip ---------------- */
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-top:38px}
.stat{background:#fff;border:1px solid var(--line);border-radius:16px;padding:18px 20px 16px}
.stat .v{font-size:28px;font-weight:800;letter-spacing:-.02em;font-variant-numeric:tabular-nums;line-height:1.2}
.stat .v small{font-size:13.5px;font-weight:600;color:var(--mut);margin-left:2px}
.stat .k{font-size:12.5px;color:var(--mut);margin-top:3px}
@media(max-width:760px){.stats{grid-template-columns:repeat(2,1fr)}}
/* ---------------- sections ---------------- */
section{padding:54px 0 6px}
.sec-head{max-width:760px;margin-bottom:24px}
.sec-head .tag{font-size:11.5px;font-weight:700;letter-spacing:.14em;color:var(--teal);text-transform:uppercase}
.sec-head h2{font-size:clamp(23px,3vw,32px);letter-spacing:-.02em;line-height:1.25;margin:7px 0 9px;font-weight:800}
.sec-head p{color:#5b6879;margin:0;font-size:15px}
/* ---------------- feature (story) ---------------- */
.feature{display:grid;grid-template-columns:1.22fr .78fr;border-radius:22px;overflow:hidden;background:#0b1220;color:#e6edf9;box-shadow:0 34px 70px -38px rgba(15,23,42,.65)}
.feature .img{position:relative;background:#0b1220;min-height:300px}
.feature .img img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;object-position:left top;display:block}
.feature .img .badge{position:absolute;left:16px;top:16px;background:rgba(255,209,102,.95);color:#1a2233;font-size:11.5px;font-weight:750;padding:5px 11px;border-radius:999px;letter-spacing:.02em}
.feature .txt{padding:34px 32px 32px;background:linear-gradient(180deg,#0f172a,#0b1220)}
.feature .kick{font-size:11.5px;font-weight:700;letter-spacing:.14em;color:#ffd166;text-transform:uppercase}
.feature h3{font-size:24px;line-height:1.3;letter-spacing:-.015em;margin:8px 0 10px;font-weight:750;color:#f3f6fc}
.feature p.sub{color:#a9b8d0;font-size:14px;margin:0 0 18px}
.feature ul{list-style:none;padding:0;margin:0 0 22px}
.feature li{padding-left:18px;position:relative;margin-bottom:10px;color:#c3cfe3;font-size:13.5px;line-height:1.6}
.feature li b{color:#fff;font-weight:650}
.feature li:before{content:"";position:absolute;left:0;top:9px;width:6px;height:6px;border-radius:50%;background:#ffd166}
@media(max-width:920px){.feature{grid-template-columns:1fr}.feature .img{min-height:0;aspect-ratio:16/10}}
/* ---------------- report cards ---------------- */
.cards{display:grid;grid-template-columns:repeat(3,1fr);gap:20px}
.card{position:relative;background:#fff;border:1px solid var(--line);border-radius:18px;overflow:hidden;display:flex;flex-direction:column;transition:transform .18s,box-shadow .18s,border-color .18s}
.card:hover{transform:translateY(-3px);box-shadow:0 22px 46px -26px rgba(15,23,42,.38);border-color:#cfd9ea}
.card .thumb{aspect-ratio:1000/470;background:#0b1220;overflow:hidden;border-bottom:1px solid var(--line)}
.card .thumb img{width:100%;height:100%;object-fit:cover;display:block}
.card .body{padding:17px 20px 19px;display:flex;flex-direction:column;flex:1}
.card .kicker{font-size:11px;font-weight:700;letter-spacing:.1em;color:var(--acc);text-transform:uppercase}
.card h3{font-size:17.5px;margin:5px 0 7px;letter-spacing:-.01em;line-height:1.35;font-weight:750}
.card p{font-size:13.5px;color:#5b6879;margin:0 0 13px;line-height:1.62}
.card .chips{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:15px}
.chip{font-size:11.5px;font-weight:600;padding:4px 8px;border-radius:8px;background:#f1f5fb;color:#334155;border:1px solid #e3eaf5;font-variant-numeric:tabular-nums;line-height:1.45}
.card .go{margin-top:auto;font-size:13.5px;font-weight:700;color:var(--acc-d);display:inline-flex;align-items:center;gap:6px}
.card a.stretch{position:absolute;inset:0;font-size:0;color:transparent;text-decoration:none}
@media(max-width:1000px){.cards{grid-template-columns:repeat(2,1fr)}}
@media(max-width:640px){.cards{grid-template-columns:1fr}}
/* ---------------- limits / cta band ---------------- */
.limits{display:grid;grid-template-columns:repeat(2,1fr);gap:14px}
.limit{background:#fff;border:1px solid var(--line);border-radius:16px;padding:20px 22px;display:flex;gap:14px}
.limit .ic{flex:0 0 34px;width:34px;height:34px;border-radius:10px;background:#eef3fe;color:var(--acc-d);display:grid;place-items:center;font-weight:800;font-size:13px}
.limit h4{margin:0 0 4px;font-size:15px;font-weight:700;letter-spacing:-.005em}
.limit p{margin:0;font-size:13.5px;color:#5b6879;line-height:1.62}
@media(max-width:760px){.limits{grid-template-columns:1fr}}
.band{margin-top:30px;border-radius:20px;background:linear-gradient(120deg,#0f172a,#1b2c55 60%,#0e3a4d);color:#e6edf9;padding:34px 36px;display:flex;align-items:center;justify-content:space-between;gap:24px;flex-wrap:wrap}
.band h3{margin:0 0 6px;font-size:21px;letter-spacing:-.01em;font-weight:750}
.band p{margin:0;color:#b7c4da;font-size:14px;max-width:620px}
/* ---------------- footer ---------------- */
footer.foot{margin-top:60px;border-top:1px solid var(--line);padding:26px 0 42px;color:var(--mut);font-size:12.5px}
footer.foot .row{display:flex;justify-content:space-between;gap:18px;flex-wrap:wrap}
footer.foot a{color:#475569;text-decoration:none}
footer.foot a:hover{color:var(--acc-d)}
footer.foot .fine{margin-top:10px;color:#8a95a6;max-width:860px;line-height:1.7}
/* ---------------- doc (methods) ---------------- */
.doc-head{padding:46px 0 8px}
.doc-head h1{font-size:clamp(30px,4vw,42px);margin:12px 0 12px}
.doc-head p{color:#5b6879;font-size:16px;max-width:700px;margin:0}
.doc{background:#fff;border:1px solid var(--line);border-radius:20px;padding:10px 46px 26px;margin-top:26px}
.doc h2{font-size:21px;letter-spacing:-.01em;margin:36px 0 10px;padding-top:8px;font-weight:750}
.doc h3{font-size:15.5px;margin:22px 0 6px;font-weight:700}
.doc p,.doc li{font-size:14.5px;color:#3f4c5e;line-height:1.8}
.doc ul{padding-left:20px}
.doc li{margin-bottom:6px}
.doc code{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:12.5px;background:#f1f5fb;border:1px solid #e3eaf5;border-radius:6px;padding:1px 6px;color:#1e3fae}
.doc pre{background:#0f172a;color:#dbe5f5;border-radius:12px;padding:16px 18px;overflow:auto;font-size:12.5px;line-height:1.7}
.doc pre code{background:none;border:0;color:inherit;padding:0;font-size:12.5px}
.doc table{width:100%;border-collapse:collapse;margin:14px 0 6px;font-size:13.5px}
.doc th,.doc td{text-align:left;padding:9px 12px;border-bottom:1px solid var(--line);vertical-align:top}
.doc th{font-size:12px;color:var(--mut);font-weight:700;letter-spacing:.04em;text-transform:uppercase;background:#f8fafd}
.doc .note{background:#fff8e6;border:1px solid #f3e2b8;color:#6b5218;border-radius:12px;padding:14px 18px;font-size:13.5px;margin:18px 0}
.doc a{color:var(--acc-d);font-weight:600}
.toc{display:flex;flex-wrap:wrap;gap:8px;margin-top:18px}
.toc a{font-size:12.5px;text-decoration:none;background:#f1f5fb;border:1px solid #e3eaf5;border-radius:999px;padding:5px 12px;color:#334155;font-weight:550}
.toc a:hover{border-color:var(--acc);color:var(--acc-d)}
@media(max-width:640px){.doc{padding:6px 22px 20px}.doc table{font-size:12.5px}.doc th,.doc td{padding:8px 8px}}
.kv{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:16px 0 6px}
.kv div{border:1px solid var(--line);border-radius:12px;padding:14px 16px;background:#fbfcfe}
.kv b{display:block;font-size:18px;font-weight:750;letter-spacing:-.01em}
.kv span{font-size:12.5px;color:var(--mut)}
@media(max-width:640px){.kv{grid-template-columns:1fr}}
"""

# ---------------------------------------------------------------- 首页

INDEX = r"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>quant-lab · A 股全市场量化实验</title>
<meta name="description" content="800 只 A 股 × 107 个月的因子动画，Ridge / HistGradientBoosting / 交易摩擦 / 风险工具的真实数据实验。">
<style>__CSS__</style>
</head>
<body>
<header class="site">
  <div class="wrap nav">
    <a class="brand" href="index.html"><span class="mark">ql</span>quant-lab <small>A 股量化实验</small></a>
    <nav class="links">
      <a href="#story">数据动画</a>
      <a href="#reports">研究报告</a>
      <a href="#limits">边界</a>
      <a href="methods.html">方法与复现</a>
      <a class="go" href="data_story.html">▶ 打开动画</a>
    </nav>
  </div>
</header>

<main>
<section class="hero" style="padding-bottom:0">
  <div class="wrap">
    <div class="grid">
      <div>
        <span class="eyebrow"><i></i>REAL-DATA RESEARCH · A-SHARE</span>
        <h1>把 A 股全市场放进一个<em>可回放的实验室</em></h1>
        <p class="lede">不做收益承诺。用真实日线数据检验<b>波动率能不能预测</b>、<b>因子有没有截面区分度</b>、<b>策略被交易摩擦吃掉多少</b>，再用一段可以拖着看的动画，把「同时发生了什么」摆到一屏里。</p>
        <div class="cta">
          <a class="btn p" href="data_story.html">▶ 打开数据动画</a>
          <a class="btn s" href="#reports">浏览研究报告 ↓</a>
        </div>
        <div class="facts">
          <span><b>800</b> 只 A 股</span>
          <span><b>107</b> 个月面板 · 2018-01 至 2026-11</span>
          <span><b>95</b> 个样本外月</span>
          <span><b>纯静态</b> · 离线可开</span>
        </div>
      </div>
      <div class="shot">
        <img src="img/story.png" alt="数据动画界面预览：全市场星图、净值竞速、IC 与因子风向" width="1440" height="1330">
        <span class="cap">data_story.html · 2026-06 画面</span>
      </div>
    </div>
    <div class="stats">
      <div class="stat"><div class="v">6.17<small>×</small></div><div class="k">Q5 HGB 样本外累计净值 · 2019-01 起</div></div>
      <div class="stat"><div class="v">4.71<small>×</small></div><div class="k">等权 800 只同期累计 · 中位个股只有 0.99×</div></div>
      <div class="stat"><div class="v">+0.005</div><div class="k">Ridge 平均月度 IC · t≈0.51，不显著</div></div>
      <div class="stat"><div class="v">−28.1<small>%</small></div><div class="k">Q5 Ridge 2026-05→09 回撤 · 尚未收复</div></div>
    </div>
  </div>
</section>

<section id="story">
  <div class="wrap">
    <div class="sec-head">
      <span class="tag">DATA STORY</span>
      <h2>一段能拖着看的数据动画</h2>
      <p>静态报告只给终点数字。动画把 800 只股票 × 107 个月逐月铺开：星图上谁在涨、模型圆环圈住了谁、净值曲线每个月怎么走、IC 和因子风向怎么翻面。</p>
    </div>
    <div class="feature">
      <div class="img">
        <img src="img/story_final.png" alt="数据动画终点画面：2026-11 全市场星图与净值竞速" width="1440" height="1330">
        <span class="badge">单文件 · 离线可开 · 107 帧</span>
      </div>
      <div class="txt">
        <span class="kick">交互 · 自动批注</span>
        <h3>全市场星图 · 净值竞速 · 因子风向</h3>
        <p class="sub">每个点是一只股票、每一帧是一个月；颜色表示次月实际收益（事后复盘，不是预测）。</p>
        <ul>
          <li><b>星图</b>：横轴 6-1 月动量、纵轴 60 日波动（可切到「模型得分分位」视角）；金圈 = Ridge 选中的 Q5 前 20%；悬停看单只股票。</li>
          <li><b>净值竞速</b>：Q5 Ridge α=30、Q5 HGB（CV 选参）与等权 800 只，同口径 10bp/边×换手。</li>
          <li><b>IC 与风向</b>：月度 IC 柱 + 累计 ΣIC 线，14 个因子当月截面 IC 一览。</li>
          <li><b>自动批注</b>：10 条由数据算出来的重点，播到对应月份自动高亮。</li>
        </ul>
        <div class="cta" style="margin-bottom:0">
          <a class="btn amber" href="data_story.html">▶ 播放动画</a>
          <a class="btn ghost" href="data_story.html#m=0&pause=1">直接看暖场 2018-01</a>
        </div>
      </div>
    </div>
  </div>
</section>

<section id="reports">
  <div class="wrap">
    <div class="sec-head">
      <span class="tag">REPORTS</span>
      <h2>研究报告</h2>
      <p>每一份报告都是自包含的单页 HTML（图表内嵌），数字来自本目录的脚本实测；点开后右下角有「返回首页」。</p>
    </div>
    <div class="cards">
      <article class="card">
        <div class="thumb"><img src="img/xs3.png" alt="Q5 多头净值对比" loading="lazy"></div>
        <div class="body">
          <span class="kicker">目标四 · 模型生产化</span>
          <h3>xs3：sklearn HGB + 净化时序 CV 调参</h3>
          <p>用手写 GBDT、sklearn <code>HistGradientBoostingRegressor</code>（固定参数 / 每 12 个月净化 CV 选参）与 Ridge 在 800 只 × 14 因子上做样本外对照，并给出集成。</p>
          <div class="chips"><span class="chip">Q5 Ridge 年化 +25.19%</span><span class="chip">Q5 HGB +25.91%</span><span class="chip">等权 +21.62%</span><span class="chip">IC |t|&lt;0.8</span></div>
          <span class="go">打开报告 →</span>
        </div>
        <a class="stretch" href="xs3_report.html">xs3 报告</a>
      </article>

      <article class="card">
        <div class="thumb"><img src="img/frictions.png" alt="年化摩擦成本 vs 资金规模" loading="lazy"></div>
        <div class="body">
          <span class="kicker">目标五 · 交易摩擦</span>
          <h3>交易摩擦细化：10 万、100 万、1000 万、1 亿</h3>
          <p>逐笔仓位级回测：100 股整手、T+1 开盘成交、佣金最低 5 元、印花税、过户费、滑点、平方根冲击、涨跌停与停牌；外加 ETF 折溢价敏感性。</p>
          <div class="chips"><span class="chip">10 万 → 年化 5.86%</span><span class="chip">100 万 → 25.57%</span><span class="chip">年化摩擦 1.06–1.98%</span></div>
          <span class="go">打开报告 →</span>
        </div>
        <a class="stretch" href="frictions_report.html">交易摩擦报告</a>
      </article>

      <article class="card">
        <div class="thumb"><img src="img/xs2.png" alt="xs2 Q5 多头净值对比" loading="lazy"></div>
        <div class="body">
          <span class="kicker">目标二 · 升级版截面</span>
          <h3>xs2：800 只 × 14 因子中性化，Ridge vs 手写 GBDT</h3>
          <p>把截面从 260 只扩到市值前 800 只，因子扩到 14 个并做行业 + 市值中性化；与手写梯度提升树做多段 walk-forward 对照。</p>
          <div class="chips"><span class="chip">Ridge IC +0.006</span><span class="chip">手写 GBDT −0.012</span><span class="chip">Q5 Ridge 年化 25.87%</span></div>
          <span class="go">打开报告 →</span>
        </div>
        <a class="stretch" href="xs2_report.html">xs2 报告</a>
      </article>

      <article class="card">
        <div class="thumb"><img src="img/risk.png" alt="沪深300 GARCH 条件波动率" loading="lazy"></div>
        <div class="body">
          <span class="kicker">目标一 · 风险工具包</span>
          <h3>风险仪表：GARCH 波动、20 日区间、回撤、VaR/ES</h3>
          <p>只回答「风险有多大、该拿多少仓位」，不猜方向：GARCH(1,1) 条件波动与概率区间、当前回撤、滚动相关、历史与参数法 VaR/ES、15% 目标波动仓位建议。</p>
          <div class="chips"><span class="chip">沪深300 年化波动 17.0%</span><span class="chip">20 日 90% 区间 3685–4341</span><span class="chip">1 日 95% VaR −1.98%</span></div>
          <span class="go">打开报告 →</span>
        </div>
        <a class="stretch" href="risk_report.html">风险工具包报告</a>
      </article>

      <article class="card">
        <div class="thumb"><img src="img/etf.png" alt="ETF 动量轮动净值" loading="lazy"></div>
        <div class="body">
          <span class="kicker">目标三 · 实盘原型与方案</span>
          <h3>ETF 动量轮动原型（低换手、国债兜底）</h3>
          <p>5 只 ETF、12 个月动量、200 日均线过滤、top-2、不足则持国债 ETF，月度调仓。另配一份实盘落地方案：接口对比、风控、合规与路线图。</p>
          <div class="chips"><span class="chip">轮动年化 +15.63%</span><span class="chip">Sharpe 0.96</span><span class="chip">最大回撤 −20.8%</span><span class="chip">沪深300ETF +1.55%</span></div>
          <span class="go">打开报告 →</span>
        </div>
        <a class="stretch" href="etf_rotation.html">ETF 轮动报告</a>
      </article>

      <article class="card" style="background:linear-gradient(160deg,#0f172a,#16294c);color:#e6edf9;border-color:#1b2b47">
        <div class="body" style="padding:26px 24px 24px">
          <span class="kicker" style="color:#ffd166">方法 · 口径 · 复现</span>
          <h3 style="color:#f3f6fc;font-size:20px;margin-top:8px">方法与边界：这些数字是怎么算出来的</h3>
          <p style="color:#a9b8d0">数据来源与复权口径、样本外怎么划、IC / Q5 / 换手 / 回撤等名词、五条不能忽略的限制、已知勘误与本地复现命令，都在这一页。</p>
          <span class="go" style="color:#ffd166">阅读方法与边界 →</span>
        </div>
        <a class="stretch" href="methods.html">方法与边界</a>
      </article>
    </div>
  </div>
</section>

<section id="limits">
  <div class="wrap">
    <div class="sec-head">
      <span class="tag">HONEST LIMITS</span>
      <h2>先看边界，再看结论</h2>
      <p>这些实验能说明「什么不可靠」，却不足以证明「什么能稳定赚钱」。下面几件事会系统性影响数字，读任何一张表之前都该记住。</p>
    </div>
    <div class="limits">
      <div class="limit"><div class="ic">01</div><div><h4>幸存者偏差与时点偏差</h4><p>股票池是 2026-12 时点市值前 800 名（xs2/xs3）或前 260 名（初版），行业分类与市值快照也是当前值。退市股、当年更小市值的公司没被纳入，结果可能优于真实可投资组合。</p></div></div>
      <div class="limit"><div class="ic">02</div><div><h4>统计功效很弱</h4><p>样本外只有 95 个月、一条市场路径；模型 IC 均值 +0.005（t≈0.51），所有模型 |t|&lt;0.8。月度 IC 的噪声标准差约 0.10，单月 ±0.3 的波动并不罕见。</p></div></div>
      <div class="limit"><div class="ic">03</div><div><h4>「更好的模型」没有自动带来超额</h4><p>sklearn HGB + CV 调参的 IC 仍不显著，风险调整后（Sharpe）等权 800 只反而更稳；Q5 多头的领先主要来自高波动、小市值暴露，而非选股能力。</p></div></div>
      <div class="limit"><div class="ic">04</div><div><h4>摩擦与执行还会吃掉一截</h4><p>整手约束让 10 万资金年化从 27% 掉到 5.9%（多数高价股买不起 1 手）；1 亿资金冲击成本开始显现。涨跌停、停牌、分红、税费与 ETF 折溢价都做了近似，回测偏乐观。</p></div></div>
    </div>
    <div class="band">
      <div><h3>想自己跑一遍，或者读原始数字？</h3><p>复现命令、数据来源、字段说明与已知勘误都在「方法与复现」页；仓库里保留了脚本、报告、指标 JSON 与全部图片。</p></div>
      <div class="cta" style="margin-bottom:0"><a class="btn amber" href="methods.html">方法与复现 →</a></div>
    </div>
  </div>
</section>
</main>

<footer class="foot">
  <div class="wrap">
    <div class="row">
      <div>quant-lab · A 股指数、基金与全市场截面的真实数据实验</div>
      <div><a href="data_story.html">数据动画</a> · <a href="methods.html">方法与复现</a> · <a href="#reports">研究报告</a></div>
    </div>
    <div class="fine">本网站全部内容为历史数据的统计实验记录，不构成投资建议。价格方向不可可靠预测；回测存在幸存者偏差、时点偏差与执行近似，历史表现不代表未来。</div>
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
<title>方法与复现 · quant-lab</title>
<style>__CSS__</style>
</head>
<body>
<header class="site">
  <div class="wrap nav">
    <a class="brand" href="index.html"><span class="mark">ql</span>quant-lab <small>A 股量化实验</small></a>
    <nav class="links">
      <a href="index.html#story">数据动画</a>
      <a href="index.html#reports">研究报告</a>
      <a href="methods.html">方法与复现</a>
      <a class="go" href="data_story.html">▶ 打开动画</a>
    </nav>
  </div>
</header>

<div class="wrap narrow">
  <div class="doc-head">
    <span class="eyebrow"><i></i>METHODS &amp; LIMITS</span>
    <h1>方法与边界</h1>
    <p>这一页回答三件事：数据从哪来、每个数字怎么算、哪些东西这套实验还证明不了。读完再回头看任何一张图，会更有底。</p>
    <div class="toc">
      <a href="#data">数据从哪来</a><a href="#oos">样本外怎么划</a><a href="#terms">名词速查</a>
      <a href="#limits">五条限制</a><a href="#errata">已知勘误</a><a href="#repro">本地复现</a>
    </div>
  </div>

  <article class="doc">
    <h2 id="data">1 · 数据从哪来</h2>
    <table>
      <thead><tr><th>用途</th><th>来源</th><th>口径与范围</th></tr></thead>
      <tbody>
        <tr><td>指数与基金（第一版）</td><td>东方财富公开行情接口</td><td>沪深300 / 上证指数 / 中证500 / 创业板 / 300ETF，前复权日线；基金 110022 日频净值。2015-01 起。</td></tr>
        <tr><td>初版截面（260 只）</td><td>新浪财经市值榜 + 日线</td><td>价格<strong>未复权</strong>，2017-10 起；7 因子，样本外 2021-02 至 2026-11（70 个月）。</td></tr>
        <tr><td>xs2 / xs3 / 数据动画（800 只）</td><td>新浪市值榜 + 雪球前复权日线 + 雪球 F10 行业</td><td>2026-12 时点总市值前 800；日线 2018-01 起，部分 2020 年后上市次新股历史为空；行业少于 5 只的并入「其他」。14 个因子。</td></tr>
        <tr><td>实时面板（独立小服务）</td><td>新浪实时行情</td><td>仅盘中展示：260 只旧因子池、每 5 秒刷新行情、每 45 秒按最新价重算得分；不参与任何回测，也不在本静态站内。</td></tr>
      </tbody>
    </table>
    <div class="note">抓取时东财 / 腾讯 / baostock 等接口先后出现限流或挂起，xs2 之后的 800 只日线改用可稳定获取的雪球前复权接口；不同数据源的复权方式与行业分类不同，跨报告比较数字时请注意口径。</div>

    <h2 id="oos">2 · 样本外怎么划</h2>
    <p>所有结论都以「样本外」为准：</p>
    <ul>
      <li><b>第一版波动率实验</b>：GARCH 参数只用 2019-12-31 之前的数据估计后冻结；2020-01-01 起为样本外。Ridge 每 20 个交易日滚动重训，每个训练样本的目标期收益必须已知。</li>
      <li><b>xs2</b>：因子面板从 2018-01 起，前 12 个可用截面月做训练，之后月度扩张窗口重训；样本外 2019-01 至 2026-11（95 个月）。</li>
      <li><b>xs3 与数据动画</b>：同一份 107 个月面板；暖场 12 个月后，每月只用之前已知的数据重训。调参使用「净化时间序列 CV」：每 12 个月用训练窗口内最近 3 折（每折 12 个月）挑参数，训练集截止到验证块开始前 2 个月，留出 1 个月间隔，避免训练目标与验证收益重叠。</li>
    </ul>
    <h3>成本口径</h3>
    <p>xs2 / xs3 / 数据动画的净值用 <b>10bp / 边 × 换手</b>（买入与卖出各按成交额计 10bp，换手为相邻两期持仓权重差的绝对值之和）。目标五又做了逐笔仓位级模拟：100 股整手、T+1 开盘价成交、佣金万 2.5（最低 5 元/笔）、印花税（卖出，2023-08-28 前 0.1%、之后 0.05%）、过户费、单边 5bp 滑点、平方根冲击、涨跌停与停牌约束、现金无息。</p>

    <h2 id="terms">3 · 名词速查</h2>
    <table>
      <thead><tr><th>名词</th><th>含义</th></tr></thead>
      <tbody>
        <tr><td><b>IC</b></td><td>当月截面 Spearman 秩相关：因子值（或模型得分）与<b>次月</b>实际收益的排序一致性。均值接近 0 说明没有稳定排序能力；|IC| ≥ 0.03–0.05 才算有些量级。</td></tr>
        <tr><td><b>ICIR / t 值</b></td><td>ICIR = 平均 IC / IC 标准差；t ≈ ICIR × √月数。|t| &gt; 2 才谈得上统计显著，本实验所有模型的 |t| 都小于 0.8。</td></tr>
        <tr><td><b>Q5 多头</b></td><td>每月末按得分取前 20% 等权持有（约 120–160 只），次月开盘调仓；不是多空组合，不含做空与融券。</td></tr>
        <tr><td><b>等权基准</b></td><td>当全部有效股票等权持有、同样计成本与换手。它比 Q5 更分散，是判断「模型有没有用」的参照。</td></tr>
        <tr><td><b>中位个股复利</b></td><td>把每个月全部股票收益的<b>中位数</b>当作一个月收益复利起来。它远低于等权，因为收益右偏 + 再平衡：少数暴涨股拉高均值，而中位股票长期接近零。</td></tr>
        <tr><td><b>GARCH(1,1)</b></td><td>条件方差模型：σ²<sub>t</sub> = ω + α·r²<sub>t−1</sub> + β·σ²<sub>t−1</sub>。参数用方差目标法网格估计，α+β 越接近 1 说明波动越有记忆。</td></tr>
        <tr><td><b>EWMA(0.94)</b></td><td>指数加权移动平均方差，λ=0.94；比 GARCH 少一个均值回归项，是常见的波动基准。</td></tr>
        <tr><td><b>VaR / ES</b></td><td>Value-at-Risk / Expected Shortfall：给定置信度下未来 1 日的最大损失分位与超过分位的平均损失；报告同时给历史模拟法与参数法。</td></tr>
        <tr><td><b>20 日 90% 区间</b></td><td>以最新收盘为起点、零漂移、用 GARCH 方差逐日外推累加得到的对数正态近似区间；只描述波动范围，不是价格预测。</td></tr>
        <tr><td><b>目标波动仓位</b></td><td>仓位 = 目标年化波动 ÷ 当前预测年化波动，上限 100%。本报告用 15% 目标。</td></tr>
        <tr><td><b>最大回撤</b></td><td>净值从历史高点到随后最低点的最大跌幅；本实验 Q5 Ridge 的 -28.1% 发生于 2026-05 → 2026-09。</td></tr>
      </tbody>
    </table>

    <h2 id="limits">4 · 五条不能忽略的限制</h2>
    <ul>
      <li><b>幸存者与时点偏差</b>：股票池、市值、行业都是 2026-12 的快照；退市或后来变小的公司不在池里。800 只里含 2020 年后上市的次新股，它们更早年份没有数据，导致早期截面股票数少于 800。</li>
      <li><b>统计功效不足</b>：95 个样本外月、一条市场路径。均值 +0.005 的 IC 与 0 无法区分；多段 walk-forward 的 IC 在 -0.018 到 +0.047 之间来回变号。不要把某一年的高 IC 当作模型有效。</li>
      <li><b>因子与模型选择仍受研究过程影响</b>：14 个因子来自常见文献而非穷举搜索，但仍是在同一份数据上挑选；手写 GBDT 与 sklearn HGB 没有做大规模超参搜索，结论只对当前配置有效。</li>
      <li><b>摩擦与执行是近似</b>：涨跌停用开盘价对昨收近似判断，未区分 ST（5%）与新股无涨跌幅限制日期；volume 单位未在源数据标注，冲击用 volume×close 作成交额代理；ETF 只有日线收盘价，按月末收盘换仓，略偏乐观；基金为价格指数口径、不含分红。</li>
      <li><b>回测不是实盘</b>：单一路径、无滑点微观结构、无税费细项（xs2/xs3 口径）、无强平与流动性枯竭情景。凡是要动钱的场景，请先纸面或小资金验证。</li>
    </ul>

    <h2 id="errata">5 · 已知勘误</h2>
    <ul>
      <li><b>xs2（2026-12 发现）</b>：旧版训练矩阵实际为 15 列（14 个命名因子 + 标准化市值残差 <code>size</code>），报告「最新权重」把 <code>size</code> 的系数误标成 <code>ind_mom</code>。xs2 的 IC / 绩效数字保留为旧口径；修正后的 14 因子口径见 xs3 报告与数据动画（数据动画使用 <code>ridge_fix</code>（α=30）与 <code>hgb_cv</code>，净值终点 5.92× / 6.17×）。</li>
      <li><b>数据动画与 xs3 的小差别</b>：数据动画中 Q5 Ridge 用的是固定 α=30 的 <code>ridge_fix</code>（IC +0.0052，年化 25.19%），而 xs3 的「Ridge CV」是每 12 个月在训练窗口内选 α 的版本（+0.0051，年化 25.31%）；两者不可混用。<code>Q5 HGB</code> 用的是每 12 个月 CV 选参的 <code>hgb_cv</code>（年化 25.84%）。</li>
      <li><b>东方财富与雪球口径</b>：初版报告的指数/基金来自东财，xs2 之后的个股来自雪球前复权；复权因子与分红处理不同，勿直接比较初版与 xs2 的 Q5 净值。</li>
    </ul>

    <h2 id="repro">6 · 本地复现</h2>
    <p>环境：Python 3.10+、numpy、pandas；xs3 另需 scikit-learn（装在 <code>quant-lab/.libs/</code>，见 README）。全部命令在 <code>quant-lab/</code> 目录下执行：</p>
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

rem 数据动画与网站
python src/build_story.py
python src/build_site.py
python -m http.server 8770 --directory site

rem 实时面板（独立服务，盘中展示用）
python live/live_server.py --port 8765</code></pre>
    <p>详细目录、字段、每个报告的数字与限制见仓库内 <code>quant-lab/README.md</code>；报告里的每个数字都有对应的 <code>output/*_metrics.json</code>。目标三的实盘落地方案（数据源 / 接口对比、替代方法、风控、合规与路线）见 <code>quant-lab/docs/real_trading_plan.md</code>。</p>

    <div class="kv">
      <div><b>800</b><span>只 A 股（2026-12 时点市值前 800）</span></div>
      <div><b>2018-01 → 2026-11</b><span>107 个月因子面板 · 暖场 12 个月</span></div>
      <div><b>95</b><span>个样本外月（2019-01 至 2026-11）</span></div>
    </div>

    <div class="note"><b>定位声明：</b>本站是一个可复现的统计实验与可视化作品，记录的是历史数据里「什么能被预测、什么不能」。它不推荐任何股票、基金或交易策略，也不构成投资建议。</div>
  </article>
</div>

<footer class="foot">
  <div class="wrap narrow">
    <div class="row"><div>quant-lab · 方法与复现</div><div><a href="index.html">← 返回首页</a> · <a href="data_story.html">数据动画</a></div></div>
  </div>
</footer>
</body>
</html>
"""


def _inject_back(html_text, snippet):
    i = html_text.rfind("</body>")
    if i < 0:
        return html_text + snippet
    return html_text[:i] + snippet + html_text[i:]


def build():
    if os.path.isdir(SITE):
        shutil.rmtree(SITE)
    os.makedirs(os.path.join(SITE, "assets"))
    os.makedirs(os.path.join(SITE, "img"))

    # 样式与页面
    css = CSS.lstrip("\n")
    with open(os.path.join(SITE, "assets", "site.css"), "w", encoding="utf-8") as fh:
        fh.write(css)
    for name, tpl in (("index.html", INDEX), ("methods.html", METHODS)):
        html = tpl.lstrip("\n").replace("__CSS__", css)
        with open(os.path.join(SITE, name), "w", encoding="utf-8") as fh:
            fh.write(html)

    # 报告与数据动画（原样拷贝 + 返回首页）
    for fn in STORIES:
        src = os.path.join(OUT, fn)
        with open(src, encoding="utf-8") as fh:
            html = fh.read()
        with open(os.path.join(SITE, fn), "w", encoding="utf-8") as fh:
            fh.write(_inject_back(html, BACK_DARK))
    for fn in REPORT_FILES:
        src = os.path.join(OUT, fn)
        with open(src, encoding="utf-8") as fh:
            html = fh.read()
        with open(os.path.join(SITE, fn), "w", encoding="utf-8") as fh:
            fh.write(_inject_back(html, BACK_LIGHT))

    # 缩略图
    for dst, src in IMG_MAP.items():
        shutil.copyfile(os.path.join(OUT, src), os.path.join(SITE, "img", dst))

    total = 0
    for base, _, files in os.walk(SITE):
        for f in files:
            total += os.path.getsize(os.path.join(base, f))
    n = sum(len(fs) for _, _, fs in os.walk(SITE))
    print("site ->", SITE, "| files:", n, "| MB:", round(total / 1e6, 2))
    print("open  :", "file:///" + os.path.join(SITE, "index.html").replace("\\", "/"))


if __name__ == "__main__":
    build()
