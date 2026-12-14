"""Minimal dependency-free SVG charts (the bundled runtime has no matplotlib).

Every chart is a standalone SVG string; report.py embeds them into one HTML file
so the result can be opened without any server or JS.
"""
import os

import numpy as np

INK = "#0f172a"
MUTED = "#64748b"
GRID = "#e2e8f0"
PALETTE = ["#2563eb", "#dc2626", "#16a34a", "#9333ea", "#ea580c", "#0891b2", "#64748b"]


def _esc(text):
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _auto_fmt(v):
    av = abs(v)
    if av >= 1000:
        return f"{v:,.0f}"
    if av >= 10:
        return f"{v:,.1f}"
    return f"{v:.2f}"


def _nice_ticks(lo, hi, target=4):
    span = hi - lo
    if span <= 0:
        return [lo]
    mag = 10.0 ** np.floor(np.log10(span / target))
    step = mag
    for mult in (1, 2, 2.5, 5, 10):
        step = mult * mag
        if span / step <= target + 0.5:
            break
    start = np.ceil(lo / step - 1e-9) * step
    ticks, v = [], start
    while v <= hi + step * 1e-9:
        ticks.append(round(float(v), 10))
        v += step
    return ticks


def line_chart(path, title, subtitle, series, xlabels=None, ylabel="", note="",
               width=980, height=440, bands=None, hlines=None, fmt=None,
               ymin=None, ymax=None):
    """Render a multi-line chart to `path`.

    series: [{name, values, color?, dash?, width?}]
    xlabels: [(index, "2020-01"), ...]
    bands:  [{lo, hi, color?, opacity?}] filled areas drawn first
    hlines: [(value, "label"), ...]
    """
    fmt = fmt or _auto_fmt
    series = [dict(s) for s in series]
    bands = [dict(b) for b in (bands or [])]
    n = max(len(np.asarray(s["values"], dtype=float)) for s in series)

    vals = []
    for s in series:
        vals.extend(v for v in np.asarray(s["values"], dtype=float) if np.isfinite(v))
    for b in bands:
        vals.extend(v for v in np.asarray(b["lo"], dtype=float) if np.isfinite(v))
        vals.extend(v for v in np.asarray(b["hi"], dtype=float) if np.isfinite(v))
    lo, hi = min(vals), max(vals)
    span = (hi - lo) or 1.0
    lo = ymin if ymin is not None else lo - span * 0.08
    hi = ymax if ymax is not None else hi + span * 0.08

    x0, x1 = 88, width - 26
    y0, y1 = 108, height - 54

    def px(i):
        return x0 + (x1 - x0) * (i / (n - 1)) if n > 1 else x0

    def py(v):
        return y1 - (v - lo) / (hi - lo) * (y1 - y0)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="Segoe UI, Microsoft YaHei, Arial, sans-serif">',
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
        f'<text x="26" y="34" font-size="19" font-weight="700" fill="{INK}">{_esc(title)}</text>',
        f'<text x="26" y="56" font-size="12" fill="{MUTED}">{_esc(subtitle)}</text>',
    ]
    if ylabel:
        parts.append(f'<text x="26" y="{y0 - 10}" font-size="11" fill="{MUTED}">{_esc(ylabel)}</text>')

    # horizontal grid + y labels
    for v in _nice_ticks(lo, hi):
        yy = py(v)
        parts.append(f'<line x1="{x0}" y1="{yy:.1f}" x2="{x1}" y2="{yy:.1f}" stroke="{GRID}" stroke-width="1"/>')
        parts.append(f'<text x="{x0 - 10}" y="{yy + 4:.1f}" font-size="11" fill="{MUTED}" text-anchor="end">{_esc(fmt(v))}</text>')

    # zero / reference lines
    for value, label in hlines or []:
        yy = py(value)
        parts.append(f'<line x1="{x0}" y1="{yy:.1f}" x2="{x1}" y2="{yy:.1f}" stroke="{MUTED}" '
                     f'stroke-width="1" stroke-dasharray="4 4"/>')
        parts.append(f'<text x="{x1 - 4}" y="{yy - 5:.1f}" font-size="10" fill="{MUTED}" text-anchor="end">{_esc(label)}</text>')

    # bands
    for b in bands:
        lo_v = np.asarray(b["lo"], dtype=float)
        hi_v = np.asarray(b["hi"], dtype=float)
        pts = [f"{px(i):.1f},{py(hi_v[i]):.1f}" for i in range(n) if np.isfinite(hi_v[i])]
        pts += [f"{px(i):.1f},{py(lo_v[i]):.1f}" for i in range(n - 1, -1, -1) if np.isfinite(lo_v[i])]
        if pts:
            color = b.get("color", PALETTE[0])
            op = b.get("opacity", 0.14)
            parts.append(f'<polygon points="{" ".join(pts)}" fill="{color}" fill-opacity="{op}" stroke="none"/>')

    # lines (split at NaN)
    for idx, s in enumerate(series):
        color = s.get("color", PALETTE[idx % len(PALETTE)])
        dash = f' stroke-dasharray="{s["dash"]}"' if s.get("dash") else ""
        width_ = s.get("width", 2.0)
        values = np.asarray(s["values"], dtype=float)
        seg = []
        for i in range(n):
            v = values[i] if i < len(values) else np.nan
            if np.isfinite(v):
                seg.append(f"{px(i):.1f},{py(v):.1f}")
            else:
                if len(seg) > 1:
                    parts.append(f'<polyline points="{" ".join(seg)}" fill="none" stroke="{color}" '
                                 f'stroke-width="{width_}"{dash} stroke-linejoin="round"/>')
                seg = []
        if len(seg) > 1:
            parts.append(f'<polyline points="{" ".join(seg)}" fill="none" stroke="{color}" '
                         f'stroke-width="{width_}"{dash} stroke-linejoin="round"/>')

    # x labels
    for i, label in xlabels or []:
        parts.append(f'<text x="{px(i):.1f}" y="{y1 + 20}" font-size="11" fill="{MUTED}" text-anchor="middle">{_esc(label)}</text>')

    # legend
    lx = 88
    for idx, s in enumerate(series):
        color = s.get("color", PALETTE[idx % len(PALETTE)])
        dash = f' stroke-dasharray="{s["dash"]}"' if s.get("dash") else ""
        parts.append(f'<line x1="{lx}" y1="80" x2="{lx + 18}" y2="80" stroke="{color}" stroke-width="3"{dash}/>')
        parts.append(f'<text x="{lx + 24}" y="84" font-size="12" fill="{INK}">{_esc(s["name"])}</text>')
        lx += 34 + 13 * len(s["name"])

    if note:
        parts.append(f'<text x="26" y="{height - 14}" font-size="10.5" fill="{MUTED}">{_esc(note)}</text>')

    parts.append("</svg>")
    svg = "\n".join(parts)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(svg)
    return svg
