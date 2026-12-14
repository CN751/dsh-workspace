"""Extra SVG primitives for the cross-sectional report: heatmap, bar chart, model diagram."""
import numpy as np

from .charts import INK, MUTED, GRID, PALETTE, _esc

POS = (185, 28, 28)
NEG = (21, 128, 61)


def _mix(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def _rgb(c):
    return f"rgb({c[0]},{c[1]},{c[2]})"


def heatmap(path, title, subtitle, matrix, row_labels, col_labels,
            fmt="{:+.3f}", note="", vmax=None, width=980):
    rows, cols = len(row_labels), len(col_labels)
    left, top = 150, 116
    cw = (width - left - 28) / cols
    ch = 36
    height = top + rows * ch + 86
    flat = [v for row in matrix for v in row if np.isfinite(v)]
    vmax = vmax or (max(abs(v) for v in flat) if flat else 1.0)
    vmax = max(vmax, 1e-9)

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="Segoe UI, Microsoft YaHei, Arial, sans-serif">',
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
        f'<text x="24" y="38" font-size="20" font-weight="700" fill="{INK}">{_esc(title)}</text>',
    ]
    if subtitle:
        out.append(f'<text x="24" y="62" font-size="12.5" fill="{MUTED}">{_esc(subtitle)}</text>')

    for j, lab in enumerate(col_labels):
        x = left + j * cw + cw / 2
        out.append(f'<text x="{x:.1f}" y="{top - 12}" font-size="12.5" fill="{MUTED}" '
                   f'text-anchor="middle">{_esc(lab)}</text>')

    for i, rlab in enumerate(row_labels):
        y = top + i * ch
        out.append(f'<text x="24" y="{y + ch / 2 + 4.5:.1f}" font-size="13" fill="{INK}">'
                   f'{_esc(rlab)}</text>')
        for j in range(cols):
            v = matrix[i][j]
            x = left + j * cw
            if not np.isfinite(v):
                out.append(f'<rect x="{x + 1.5:.1f}" y="{y + 1.5:.1f}" width="{cw - 3:.1f}" '
                           f'height="{ch - 3:.1f}" fill="#f1f5f9"/>')
                out.append(f'<text x="{x + cw / 2:.1f}" y="{y + ch / 2 + 4.5:.1f}" '
                           f'font-size="12" fill="{MUTED}" text-anchor="middle">—</text>')
                continue
            t = min(1.0, abs(v) / vmax)
            base = POS if v >= 0 else NEG
            col = _mix((255, 255, 255), base, 0.10 + 0.85 * t)
            txt = "#ffffff" if t > 0.55 else "#1f2a44"
            out.append(f'<rect x="{x + 1.5:.1f}" y="{y + 1.5:.1f}" width="{cw - 3:.1f}" '
                       f'height="{ch - 3:.1f}" rx="2" fill="{_rgb(col)}"/>')
            out.append(f'<text x="{x + cw / 2:.1f}" y="{y + ch / 2 + 4.5:.1f}" '
                       f'font-size="12" fill="{txt}" text-anchor="middle">{fmt.format(v)}</text>')

    ly = top + rows * ch + 26
    out.append(f'<text x="24" y="{ly}" font-size="12" fill="{MUTED}">'
               f'<tspan fill="{_rgb(POS)}">■</tspan> 正 <tspan fill="{_rgb(NEG)}">■</tspan> 负 · '
               f'颜色深浅=绝对值大小</text>')
    if note:
        out.append(f'<text x="24" y="{height - 22}" font-size="12" fill="{MUTED}">{_esc(note)}</text>')
    out.append("</svg>")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(out))
    return path


def bar_chart(path, title, subtitle, labels, values, fmt="{:+.2%}",
              note="", width=980, height=420, hline=0.0):
    vals = [float(v) for v in values]
    lo = min(0.0, min(vals))
    hi = max(0.0, max(vals))
    pad = (hi - lo) * 0.18 or 0.01
    lo, hi = lo - pad, hi + pad
    left, right, top, bottom = 78, 28, 112, height - 62
    plot_w, plot_h = width - left - right, bottom - top

    def sx(i):
        return left + (i + 0.5) * plot_w / len(vals)

    def sy(v):
        return top + (hi - v) / (hi - lo) * plot_h

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="Segoe UI, Microsoft YaHei, Arial, sans-serif">',
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
        f'<text x="24" y="38" font-size="20" font-weight="700" fill="{INK}">{_esc(title)}</text>',
    ]
    if subtitle:
        out.append(f'<text x="24" y="62" font-size="12.5" fill="{MUTED}">{_esc(subtitle)}</text>')

    from .charts import _nice_ticks
    for tv in _nice_ticks(lo, hi, 4):
        y = sy(tv)
        lab = "0" if abs(tv) < 1e-12 else fmt.format(tv)
        out.append(f'<line x1="{left}" y1="{y:.1f}" x2="{width - right}" y2="{y:.1f}" '
                   f'stroke="{GRID}" stroke-width="1"/>')
        out.append(f'<text x="{left - 10}" y="{y + 4.5:.1f}" font-size="12" fill="{MUTED}" '
                   f'text-anchor="end">{lab}</text>')

    y0 = sy(0.0)
    bw = plot_w / len(vals) * 0.62
    for i, v in enumerate(vals):
        x = sx(i) - bw / 2
        y = sy(v)
        col = "#dc2626" if v >= 0 else "#16a34a"
        ytop, h = (y, y0 - y) if v >= 0 else (y0, y - y0)
        out.append(f'<rect x="{x:.1f}" y="{ytop:.1f}" width="{bw:.1f}" height="{max(1, h):.1f}" '
                   f'fill="{col}" opacity="0.88"/>')
        ty = y - 6 if v >= 0 else y + 16
        out.append(f'<text x="{sx(i):.1f}" y="{ty:.1f}" font-size="11.5" fill="{col}" '
                   f'text-anchor="middle">{fmt.format(v)}</text>')
        out.append(f'<text x="{sx(i):.1f}" y="{bottom + 20}" font-size="12" fill="{MUTED}" '
                   f'text-anchor="middle">{_esc(labels[i])}</text>')

    out.append(f'<line x1="{left}" y1="{y0:.1f}" x2="{width - right}" y2="{y0:.1f}" '
               f'stroke="#94a3b8" stroke-width="1"/>')
    if note:
        out.append(f'<text x="24" y="{height - 18}" font-size="12" fill="{MUTED}">{_esc(note)}</text>')
    out.append("</svg>")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(out))
    return path


def model_diagram(path, title, subtitle, factor_weights, note="", width=980, height=430):
    """Schematic: factor chips -> standardization -> ridge -> score -> quintile."""
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="Segoe UI, Microsoft YaHei, Arial, sans-serif">',
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
        f'<text x="24" y="38" font-size="20" font-weight="700" fill="{INK}">{_esc(title)}</text>',
    ]
    if subtitle:
        out.append(f'<text x="24" y="62" font-size="12.5" fill="{MUTED}">{_esc(subtitle)}</text>')
    out.append('<defs><marker id="ar" markerWidth="7" markerHeight="7" refX="5" refY="3" '
               'orient="auto"><path d="M0,0 L6,3 L0,6 z" fill="#94a3b8"/></marker></defs>')

    bx, bw, bh, gap = 32, 250, 34, 7
    y0 = 96
    for i, (label, wt) in enumerate(factor_weights):
        y = y0 + i * (bh + gap)
        out.append(f'<rect x="{bx}" y="{y}" width="{bw}" height="{bh}" rx="6" '
                   f'fill="#f8fafc" stroke="#cbd5e1"/>')
        out.append(f'<text x="{bx + 12}" y="{y + 22}" font-size="13" fill="{INK}">{_esc(label)}</text>')
        col = "#dc2626" if wt >= 0 else "#16a34a"
        out.append(f'<text x="{bx + bw - 12}" y="{y + 22}" font-size="13" font-weight="600" '
                   f'fill="{col}" text-anchor="end">w={wt:+.3f}</text>')

    # bracket from factor chips into the first stage
    first_y = y0 + bh / 2
    last_y = y0 + (len(factor_weights) - 1) * (bh + gap) + bh / 2
    out.append(f'<path d="M {bx + bw} {first_y} H 300 V {last_y} H {bx + bw}" '
               f'fill="none" stroke="#94a3b8" stroke-width="1.2"/>')
    out.append(f'<line x1="300" y1="{first_y}" x2="336" y2="{first_y}" stroke="#94a3b8" '
               f'stroke-width="1.2" marker-end="url(#ar)"/>')

    def box(x, y, w, h, head, sub, fill="#f1f5f9"):
        out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="{fill}" stroke="#cbd5e1"/>')
        out.append(f'<text x="{x + w / 2}" y="{y + 25}" font-size="13.5" font-weight="600" '
                   f'fill="{INK}" text-anchor="middle">{_esc(head)}</text>')
        out.append(f'<text x="{x + w / 2}" y="{y + 45}" font-size="11.5" fill="{MUTED}" '
                   f'text-anchor="middle">{_esc(sub)}</text>')

    box(340, 108, 210, 62, "截面标准化", "winsor 2.5% → z-score")
    box(340, 206, 210, 62, "Ridge 合成权重", "α=30，每期重训")
    box(612, 108, 336, 62, "综合得分", "score = Σ wᵢ · zᵢ")
    box(612, 206, 336, 62, "五分组 · Q5 多头", "每月末换仓，等权持有")

    out.append('<line x1="550" y1="139" x2="606" y2="139" stroke="#94a3b8" stroke-width="1.2" marker-end="url(#ar)"/>')
    out.append('<line x1="445" y1="174" x2="445" y2="202" stroke="#94a3b8" stroke-width="1.2" marker-end="url(#ar)"/>')
    out.append('<line x1="552" y1="237" x2="608" y2="162" stroke="#94a3b8" stroke-width="1.2" marker-end="url(#ar)"/>')
    out.append('<line x1="780" y1="170" x2="780" y2="202" stroke="#94a3b8" stroke-width="1.2" marker-end="url(#ar)"/>')

    if note:
        out.append(f'<text x="24" y="{height - 20}" font-size="12" fill="{MUTED}">{_esc(note)}</text>')
    out.append("</svg>")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(out))
    return path
