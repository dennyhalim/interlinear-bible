#!/usr/bin/env python3
"""
Tiny, dependency-free Markdown to XHTML converter for the EPUB preface (export_epub.py --preface).

Supported subset: # to ###### headings, paragraphs (a line ending in two spaces or a backslash is a line break), - * +
bullet lists, 1. numbered lists (one line per item), > block quotes, --- rules, `code`, **bold**, *italic* (or _italic_),
and [text](url) links for http, https and mailto only. Everything else is plain text. All text is escaped first, so raw
HTML in the file is shown, never executed. Images, tables, nested lists and fenced code are not supported.
"""
import re
from xml.sax.saxutils import escape

HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
RULE = re.compile(r"^\s*([-*_])(\s*\1){2,}\s*$")
BULLET = re.compile(r"^\s*[-*+]\s+(.*)$")
NUMBERED = re.compile(r"^\s*\d+[.)]\s+(.*)$")
QUOTE = re.compile(r"^\s*>\s?(.*)$")
LINK = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")
CODE = re.compile(r"`([^`]+)`")
BOLD = re.compile(r"\*\*(.+?)\*\*|__(.+?)__")
ITALIC = re.compile(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])|(?<![\w_])_(?!\s)(.+?)(?<!\s)_(?![\w_])")


def inline(text):
    """Escaped text with code, links, bold and italic turned into XHTML."""
    text = escape(text)
    keep = []                                                 # markup set aside so later rules cannot touch it

    def hold(markup):
        keep.append(markup)
        return f"\x00{len(keep) - 1}\x00"

    text = CODE.sub(lambda m: hold(f"<code>{m[1]}</code>"), text)

    def link(m):
        url = m[2]
        if not re.match(r"(https?://|mailto:)", url, re.I):
            return m[0]                                       # not a safe scheme: leave it as visible text
        return hold(f'<a href="{url.replace(chr(34), "&quot;")}">') + m[1] + hold("</a>")

    text = LINK.sub(link, text)
    text = BOLD.sub(lambda m: f"<strong>{m[1] or m[2]}</strong>", text)
    text = ITALIC.sub(lambda m: f"<em>{m[1] or m[2]}</em>", text)
    return re.sub(r"\x00(\d+)\x00", lambda m: keep[int(m[1])], text)


def paragraph(lines):
    """Lines of one paragraph -> XHTML; a line ending in two spaces or a backslash is followed by a line break."""
    html = ""
    for n, line in enumerate(lines):
        hard = line.endswith(("  ", "\\")) and n < len(lines) - 1
        html += inline(line.strip().rstrip("\\").rstrip()) + ("<br/>" if hard else " ")
    return f"<p>{html.strip()}</p>"


def md_to_html(text):
    """Markdown text -> (xhtml body, title) where title is the first heading's plain text, or None."""
    lines, out, title, i = text.replace("\r\n", "\n").replace("\r", "\n").split("\n"), [], None, 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        m = HEADING.match(line)
        if m:
            level = len(m[1])
            title = title or re.sub(r"<[^>]+>", "", inline(m[2]))
            out.append(f"<h{level}>{inline(m[2])}</h{level}>")
            i += 1
        elif RULE.match(line):
            out.append("<hr/>")
            i += 1
        elif BULLET.match(line) or NUMBERED.match(line):
            kind, pat = ("ul", BULLET) if BULLET.match(line) else ("ol", NUMBERED)
            items = []
            while i < len(lines) and pat.match(lines[i]):
                items.append(f"<li>{inline(pat.match(lines[i])[1])}</li>")
                i += 1
            out.append(f"<{kind}>{''.join(items)}</{kind}>")
        elif QUOTE.match(line):
            quoted = []
            while i < len(lines) and QUOTE.match(lines[i]):
                quoted.append(QUOTE.match(lines[i])[1].strip())
                i += 1
            out.append(f"<blockquote>{paragraph(quoted)}</blockquote>")
        else:
            para = []
            while i < len(lines) and lines[i].strip() and not (HEADING.match(lines[i]) or RULE.match(lines[i]) or BULLET.match(lines[i])
                                                             or NUMBERED.match(lines[i]) or QUOTE.match(lines[i])):
                para.append(lines[i])
                i += 1
            out.append(paragraph(para))
    return "".join(out), title
