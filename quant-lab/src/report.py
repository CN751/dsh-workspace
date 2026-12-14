"""Static HTML report builder (no server, no JavaScript)."""
import html
import os


def esc(value):
    return html.escape(str(value), quote=True)


def _cards(cards):
    out = []
    for label, value, hint in cards:
        out.append(
            f'<div class="card"><div class="card-label">{esc(label)}</div>'
            f'<div class="card-value">{esc(value)}</div>'
            f'<div class="card-hint">{esc(hint)}</div></div>'
        )
    return '<div class="cards">' + "".join(out) + "</div>"


def _table(headers, rows, note=""):
    th = "".join(f"<th>{esc(h)}</th>" for h in headers)
    body = "".join(
        "<tr>" + "".join(f"<td>{esc(cell)}</td>" for cell in row) + "</tr>"
        for row in rows
    )
    note_html = f'<p class="tnote">{esc(note)}</p>' if note else ""
    return f'<table><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table>{note_html}'


def build(path, title, subtitle, meta_rows, cards, sections, tables, notes):
    meta = " · ".join(f"{esc(k)}：{esc(v)}" for k, v in meta_rows)
    body_sections = []
    for sec_title, svg, caption in sections:
        body_sections.append(
            f'<section><h2>{esc(sec_title)}</h2><div class="fig">{svg}</div>'
            f'<p class="caption">{esc(caption)}</p></section>'
        )
    tables_html = []
    for item in tables:
        tables_html.append(
            f'<section><h2>{esc(item["title"])}</h2>'
            + _table(item["headers"], item["rows"], item.get("note", ""))
            + "</section>"
        )
    notes_html = "".join(f"<li>{esc(n)}</li>" for n in notes)

    html_doc = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<style>
  :root {{ color-scheme: light; }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; background: #f1f5f9; color: #0f172a;
        font: 15px/1.65 "Segoe UI", "Microsoft YaHei", Arial, sans-serif; }}
  main {{ max-width: 1060px; margin: 0 auto; padding: 36px 22px 64px; }}
  h1 {{ font-size: 30px; margin: 0 0 6px; letter-spacing: .5px; }}
  .sub {{ color: #475569; margin: 0 0 10px; }}
  .meta {{ color: #64748b; font-size: 12.5px; margin: 0 0 26px; }}
  .cards {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
           gap: 12px; margin-bottom: 28px; }}
  .card {{ background: #fff; border: 1px solid #e2e8f0; border-radius: 12px;
           padding: 14px 16px; box-shadow: 0 1px 2px rgba(15,23,42,.04); }}
  .card-label {{ font-size: 12px; color: #64748b; }}
  .card-value {{ font-size: 22px; font-weight: 700; margin: 2px 0; }}
  .card-hint {{ font-size: 11.5px; color: #94a3b8; }}
  section {{ background: #fff; border: 1px solid #e2e8f0; border-radius: 14px;
            padding: 20px 22px; margin-bottom: 20px; }}
  section h2 {{ font-size: 17px; margin: 0 0 12px; }}
  .fig svg {{ width: 100%; height: auto; display: block; }}
  .caption {{ color: #64748b; font-size: 12.5px; margin: 10px 0 0; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13.5px; }}
  th, td {{ padding: 8px 10px; border-bottom: 1px solid #eef2f7; text-align: right; }}
  th:first-child, td:first-child {{ text-align: left; }}
  th {{ color: #475569; font-weight: 600; background: #f8fafc; }}
  tr:last-child td {{ border-bottom: 0; }}
  .tnote {{ color: #94a3b8; font-size: 12px; margin: 8px 0 0; }}
  .warn {{ background: #fffbeb; border: 1px solid #fde68a; border-radius: 14px;
          padding: 18px 22px; }}
  .warn h2 {{ font-size: 16px; margin: 0 0 8px; color: #92400e; }}
  .warn li {{ color: #78350f; font-size: 13.5px; margin: 4px 0; }}
</style>
</head>
<body>
<main>
  <h1>{esc(title)}</h1>
  <p class="sub">{esc(subtitle)}</p>
  <p class="meta">{meta}</p>
  {_cards(cards)}
  {"".join(body_sections)}
  {"".join(tables_html)}
  <section class="warn"><h2>边界与风险提示</h2><ul>{notes_html}</ul></section>
</main>
</body>
</html>
"""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(html_doc)
    return path
