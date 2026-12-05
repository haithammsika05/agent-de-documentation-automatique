"""Exportateurs Markdown, HTML et PDF autonomes pour la documentation générée."""

from __future__ import annotations

import html
import re
import textwrap


def build_combined_markdown(
    project_name: str,
    readme_md: str,
    modules_md: str,
    architecture_md: str,
    openapi_yaml: str,
) -> str:
    """Assemble l'ensemble de la documentation générée dans un document Markdown complet."""
    return (
        f"# Documentation Complète — {project_name}\n\n"
        f"{readme_md.strip()}\n\n---\n\n"
        f"{modules_md.strip()}\n\n---\n\n"
        f"{architecture_md.strip()}\n\n---\n\n"
        f"## Spécification OpenAPI 3 (YAML)\n\n```yaml\n{openapi_yaml.strip()}\n```\n"
    )


def _simple_md_to_html(md_text: str) -> str:
    """Convertit un texte Markdown technique en HTML propre sans dépendance externe."""
    lines = md_text.splitlines()
    out: list[str] = []
    in_code = False
    in_list = False

    def _close_list() -> None:
        nonlocal in_list
        if in_list:
            out.append("</ul>")
            in_list = False

    def _inline(txt: str) -> str:
        esc = html.escape(txt)
        esc = re.sub(r"`([^`]+)`", r"<code>\1</code>", esc)
        esc = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", esc)
        return esc

    for raw in lines:
        stripped = raw.strip()
        if stripped.startswith("```"):
            _close_list()
            if not in_code:
                out.append("<pre><code>")
                in_code = True
            else:
                out.append("</code></pre>")
                in_code = False
            continue
        if in_code:
            out.append(html.escape(raw))
            continue
        if not stripped:
            _close_list()
            continue
        if stripped.startswith("### "):
            _close_list()
            out.append(f"<h3>{_inline(stripped[4:])}</h3>")
        elif stripped.startswith("## "):
            _close_list()
            out.append(f"<h2>{_inline(stripped[3:])}</h2>")
        elif stripped.startswith("# "):
            _close_list()
            out.append(f"<h1>{_inline(stripped[2:])}</h1>")
        elif stripped.startswith("- "):
            if not in_list:
                out.append("<ul>")
                in_list = True
            out.append(f"<li>{_inline(stripped[2:])}</li>")
        elif stripped == "---":
            _close_list()
            out.append("<hr/>")
        else:
            _close_list()
            out.append(f"<p>{_inline(stripped)}</p>")

    _close_list()
    if in_code:
        out.append("</code></pre>")
    return "\n".join(out)


def export_documentation_html(
    project_name: str,
    readme_md: str,
    modules_md: str,
    architecture_md: str,
    openapi_yaml: str,
) -> bytes:
    """Exporte la documentation complète au format HTML autonome."""
    combined = build_combined_markdown(project_name, readme_md, modules_md, architecture_md, openapi_yaml)
    body = _simple_md_to_html(combined)
    doc = f"""<!DOCTYPE html>
<html lang="fr">
<head>
  <meta charset="utf-8" />
  <title>{html.escape(project_name)} — Documentation AutoDoc AI</title>
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; max-width: 960px; margin: 2rem auto; padding: 0 1.5rem; color: #0f172a; line-height: 1.6; }}
    h1, h2, h3 {{ color: #1e3a8a; margin-top: 1.6rem; }}
    code {{ background: #f1f5f9; padding: 0.15rem 0.35rem; border-radius: 4px; font-family: Consolas, monospace; font-size: 0.9em; }}
    pre {{ background: #0f172a; color: #e2e8f0; padding: 1rem; border-radius: 8px; overflow-x: auto; }}
    pre code {{ background: transparent; color: inherit; padding: 0; }}
    hr {{ border: none; border-top: 1px solid #cbd5e1; margin: 2rem 0; }}
    ul {{ padding-left: 1.4rem; }}
  </style>
</head>
<body>
{body}
</body>
</html>
"""
    return doc.encode("utf-8")


def _pdf_escape(text: str) -> str:
    latin = text.encode("latin-1", errors="replace").decode("latin-1")
    return latin.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def export_documentation_pdf(
    project_name: str,
    readme_md: str,
    modules_md: str,
    architecture_md: str,
    openapi_yaml: str,
) -> bytes:
    """Génère un document PDF 1.4 multi-pages valide sans dépendance système externe."""
    combined = build_combined_markdown(project_name, readme_md, modules_md, architecture_md, openapi_yaml)
    wrapped_lines: list[str] = []
    for raw in combined.splitlines():
        clean = raw.strip()
        if not clean:
            wrapped_lines.append("")
            continue
        wrapped_lines.extend(textwrap.wrap(clean, width=92, replace_whitespace=False) or [""])

    lines_per_page = 48
    pages = [
        wrapped_lines[i : i + lines_per_page]
        for i in range(0, max(1, len(wrapped_lines)), lines_per_page)
    ]

    objects: list[bytes] = []
    # 1: Catalog, 2: Pages, 3: Font
    objects.append(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")
    page_obj_ids = [4 + 2 * i for i in range(len(pages))]
    kids_refs = " ".join(f"{pid} 0 R" for pid in page_obj_ids)
    objects.append(f"2 0 obj\n<< /Type /Pages /Kids [{kids_refs}] /Count {len(pages)} >>\nendobj\n".encode("ascii"))
    objects.append(b"3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n")

    for i, page_lines in enumerate(pages):
        page_id = 4 + 2 * i
        content_id = 5 + 2 * i
        stream_cmds = ["BT", "/F1 10 Tf", "45 785 Td", "14 TL"]
        for idx, line in enumerate(page_lines):
            escaped = _pdf_escape(line)
            if idx == 0:
                stream_cmds.append(f"({escaped}) Tj")
            else:
                stream_cmds.append(f"T* ({escaped}) Tj")
        stream_cmds.append("ET")
        stream_bytes = "\n".join(stream_cmds).encode("latin-1", errors="replace")

        objects.append(
            f"{page_id} 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_id} 0 R >>\nendobj\n".encode("ascii")
        )
        objects.append(
            f"{content_id} 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream\nendobj\n"
        )

    out = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = [0]
    for obj in objects:
        offsets.append(len(out))
        out.extend(obj)

    xref_pos = len(out)
    out.extend(f"xref\n0 {len(offsets)}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return bytes(out)
