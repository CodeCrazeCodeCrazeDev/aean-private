"""Landing-page builder (landing-v1): deterministic site renderer.

Inputs: the venture's positioning artifact (markdown) + the evidence
ids its claims rest on. Output: a static ``site/`` (index, thanks,
privacy — inline CSS, no JS) plus ``manifest.json`` carrying a
per-file sha256, the cited evidence ids and a single content hash.

Determinism is the point: identical inputs produce identical bytes,
so a ``page_deploy`` approval can bind the zip hash and the executor
can prove it deploys exactly what was approved. No timestamps are
embedded anywhere. Every rendered page passes through copylint — a
lint hit aborts the build.
"""
from __future__ import annotations

import hashlib
import html
import json
import os
import re

from .copylint import lint_or_raise

BUILDER_VERSION = "landing-v1"

CSS = """body{font-family:system-ui,sans-serif;max-width:44em;margin:0 auto;
padding:2em 1em;line-height:1.55;color:#1a1a1a;background:#fdfdfb}
h1{line-height:1.2} label{display:block;margin:.9em 0}
input[type=email],textarea,input[type=text]{width:100%;padding:.5em;
box-sizing:border-box}
button{padding:.6em 1.4em;font-size:1em;cursor:pointer}
.small{font-size:.85em;color:#555}
section{margin:1.6em 0} a{color:#0645ad}
"""

# the consent checkbox wording is fixed — it names the exact data use
# and is part of the hashed page, so it cannot be weakened after approval
CONSENT_LABEL = (
    "I consent to being contacted about this waitlist — at most one "
    "follow-up email — and to my answers being stored for that "
    "purpose. I can ask for deletion at any time.")

FORM_FIELDS = (
    ('<input type="hidden" name="form-name" value="waitlist">'
     '<p class="small" style="display:none"><label>Leave empty: '
     '<input name="bot-field"></label></p>'
     '<label>Email (required) <input type="email" name="email" '
     'required></label>'
     '<label>What are you building? (optional) '
     '<input type="text" name="building"></label>'
     '<label>Biggest validation headache? (optional) '
     '<textarea name="headache" rows="3"></textarea></label>'
     f'<label><input type="checkbox" name="consent" required '
     f'value="yes"> {html.escape(CONSENT_LABEL)}</label>'
     '<button type="submit">Join the waitlist</button>'))


def parse_sections(md: str) -> dict[str, str]:
    """'## Heading' -> body text, in document order."""
    out, cur, buf = {}, None, []
    for line in md.splitlines():
        m = re.match(r"^##\s+(.+?)\s*$", line)
        if m:
            if cur is not None:
                out[cur] = "\n".join(buf).strip()
            cur, buf = m.group(1), []
        elif cur is not None:
            buf.append(line)
    if cur is not None:
        out[cur] = "\n".join(buf).strip()
    return out


def md_inline(text: str) -> str:
    t = html.escape(text)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"\*(.+?)\*", r"<em>\1</em>", t)
    return t


def md_block(md: str) -> str:
    """Tiny md subset -> html: paragraphs, '- ' bullets."""
    parts, in_list = [], False
    for raw in md.splitlines():
        line = raw.rstrip()
        if line.startswith("- "):
            if not in_list:
                parts.append("<ul>")
                in_list = True
            parts.append(f"<li>{md_inline(line[2:])}</li>")
            continue
        if in_list:
            parts.append("</ul>")
            in_list = False
        if line.strip():
            parts.append(f"<p>{md_inline(line)}</p>")
    if in_list:
        parts.append("</ul>")
    return "\n".join(parts)


def _page(title: str, body: str) -> str:
    return ("<!doctype html>\n<html lang=\"en\">\n<head>\n"
            "<meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width,"
            "initial-scale=1\">\n"
            f"<title>{html.escape(title)}</title>\n"
            f"<style>{CSS}</style>\n</head>\n<body>\n{body}\n"
            "</body>\n</html>\n")


def _pick(sections: dict, *prefixes: str) -> str:
    for heading, body in sections.items():
        if any(heading.lower().startswith(p) for p in prefixes):
            return body
    return ""


def render(venture: str, positioning_md: str,
           evidence_ids: list[str]) -> dict[str, str]:
    """Return {filename: content}. Deterministic for fixed inputs."""
    sections = parse_sections(positioning_md)
    product = _pick(sections, "product")
    who = _pick(sections, "who")
    pitch = _pick(sections, "the honest pitch", "pitch")
    cta = _pick(sections, "call to action", "cta")
    if not product or not cta:
        raise ValueError("positioning artifact needs '## Product' and "
                         "'## Call to action' sections")
    index = _page(f"{venture} — evidence-first co-founder", "\n".join([
        f"<h1>{md_inline(product)}</h1>" if not product.startswith(
            "#") else md_block(product),
        "<section>" + md_block(who) + "</section>" if who else "",
        "<section>" + md_block(pitch) + "</section>" if pitch else "",
        "<section>" + md_block(cta) + "</section>",
        '<section><form name="waitlist" method="POST" '
        'action="/thanks.html" data-netlify="true" '
        f'netlify-honeypot="bot-field">\n{FORM_FIELDS}\n</form>'
        "</section>",
        '<p class="small"><a href="/privacy.html">How your data is '
        "used</a></p>",
    ]))
    thanks = _page("thanks", "\n".join([
        "<h1>Thanks — you're on the list.</h1>",
        "<p>At most one follow-up email, honest answers, unsubscribe "
        "always honored.</p>",
        '<p><a href="/">Back</a></p>']))
    privacy = _page("privacy", "\n".join([
        "<h1>How your data is used</h1>",
        "<ul>"
        "<li>Your email is used only to contact you about this "
        "waitlist — at most one follow-up.</li>"
        "<li>Your answers are stored in a private store; public "
        "records reference a salted alias, never your address.</li>"
        "<li>Nothing is shared with third parties, sold, or used to "
        "train a model.</li>"
        "<li>Ask for deletion any time — reply STOP to any email or "
        "contact the operator.</li>"
        "</ul>",
        '<p><a href="/">Back</a></p>']))
    files = {"index.html": index, "thanks.html": thanks,
             "privacy.html": privacy}
    # copy lint over the visible text of every page
    text = "\n".join(re.sub(r"<[^>]+>", " ", c) for c in
                     files.values()) + "\n" + CONSENT_LABEL
    lint_or_raise(text)
    manifest = {"builder": BUILDER_VERSION, "venture": venture,
                "files": {n: hashlib.sha256(c.encode()).hexdigest()
                          for n, c in files.items()},
                "evidence_ids": sorted(set(evidence_ids))}
    manifest["content_hash"] = hashlib.sha256(json.dumps(
        manifest["files"], sort_keys=True).encode()).hexdigest()
    files["manifest.json"] = json.dumps(manifest, indent=2,
                                        sort_keys=True) + "\n"
    return files


def evidence_ids_from_ledger(ws) -> list[str]:
    """The evidence event ids this venture's claims rest on."""
    return [e["id"] for e in getattr(ws, "events", [])
            if e.get("kind") == "evidence"]


def build(venture: str, positioning_path: str, out_dir: str,
          evidence_ids: list[str]) -> dict:
    with open(positioning_path, encoding="utf-8") as f:
        md = f.read()
    files = render(venture, md, evidence_ids)
    os.makedirs(out_dir, exist_ok=True)
    for name, content in files.items():
        with open(os.path.join(out_dir, name), "w",
                  encoding="utf-8", newline="") as f:
            f.write(content)
    return {"out_dir": out_dir,
            "manifest": json.loads(files["manifest.json"]),
            "files": sorted(files)}


def deterministic_zip(site_dir: str, out_path: str | None = None):
    """Zip with fixed mtimes + sorted entries -> stable sha256.
    Returns (zip_bytes, sha256). The page_deploy approval binds this
    sha; the deploy adapter re-derives and verifies it."""
    import io
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name in sorted(os.listdir(site_dir)):
            p = os.path.join(site_dir, name)
            if not os.path.isfile(p):
                continue
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            with open(p, "rb") as f:
                z.writestr(info, f.read())
    data = buf.getvalue()
    sha = hashlib.sha256(data).hexdigest()
    if out_path:
        os.makedirs(os.path.dirname(os.path.abspath(out_path)),
                    exist_ok=True)
        with open(out_path, "wb") as f:
            f.write(data)
    return data, sha
