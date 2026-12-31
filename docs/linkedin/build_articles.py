#!/usr/bin/env python3
"""Build LinkedIn paste pages from docs/ARTICLES.md.

Writes one HTML file per article, an index, and the Mermaid sources under
figures/. Render the sources with mermaid-cli after this script. The article
wording stays in docs/ARTICLES.md. This file only changes the shape LinkedIn
can accept: no Mermaid, no table, and a marked line where each picture goes.
A Markdown image in the article is a screenshot already stored under figures/.
"""

from __future__ import annotations

import html
import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "docs" / "ARTICLES.md"
OUT = Path(__file__).resolve().parent
FIGURES = OUT / "figures"
HEADERS_SRC = ROOT / "docs" / "headers"
HEADERS_OUT = OUT / "headers"
URLS_FILE = OUT / "urls.json"
ARTICLES_ON_GITHUB = "https://github.com/marifort/syndic/blob/main/docs/ARTICLES.md"


def article_urls() -> dict[str, str]:
    """LinkedIn URL for each article id, once published. Empty means not yet."""
    if not URLS_FILE.exists():
        return {}
    data = json.loads(URLS_FILE.read_text())
    return {key: value for key, value in data.items() if value}

# File stem for each Mermaid block, in the order it appears in that article.
FIGURE_NAMES = {
    "password": [
        "password-concept",
        "password-architecture",
        "password-one-question",
    ],
    "two-names": ["two-names"],
    "rule": ["rule"],
    "question": ["question"],
    "record": ["record"],
    "image": ["image"],
    "entity": ["entity"],
    "owner": ["owner-split", "owner-roles"],
    "approve": ["approve-write", "approve-chain"],
    "hops": [
        "hops-verdict",
        "hops-read",
        "hops-lanes",
        "hops-payroll",
        "hops-vault",
        "login-okta",
        "login-entra",
    ],
    "stops": [
        "stops-walks",
        "stops-bob",
        "stops-bob-hops",
        "stops-payroll",
        "stops-payroll-hops",
        "stops-planner",
    ],
    "record-hops": [
        "record-hops-pending",
        "record-hops-walk",
        "record-hops-open",
        "record-hops-wait",
        "record-hops-approve",
        "record-hops-recorded",
        "record-hops-vault",
        "record-hops-replay-open",
        "record-hops-replay-hops",
        "record-hops-deny",
        "record-hops-deny-open",
        "record-hops-deny-hops",
    ],
    "binding": ["binding-bearer", "binding-dpop"],
    "step-up": ["step-up-today", "step-up-next", "step-up-prod"],
}

FIGURE_ALT = {
    "password-concept": (
        "A person asks through an agent. Syndic checks who asked, which program called, "
        "and which rule applied, reads the ledger, and gives the password back before the "
        "model writes the sentence. The ERP pays after a person acts."
    ),
    "password-architecture": (
        "The repository holds the rules, the connectors, who may call, and where the gateway looks. "
        "The image runs the gateway, the Rules process, and the demo page. The identity provider, "
        "SPIRE, OpenFGA, Vault, Postgres, and the model stay outside."
    ),
    "password-one-question": (
        "The clerk asks Syndic. Vault mints a temporary Postgres password. Postgres returns the row. "
        "Syndic tells Vault to take the password back. The answer leaves, and the model writes the "
        "sentence. The ERP sends the payment after a person decides."
    ),
    "two-names": (
        "The identity provider signs the person. SPIRE names the program. Syndic asks OpenFGA about both. "
        "When both are allowed, Syndic issues a two-minute token. Bob, and a program OpenFGA never granted, "
        "receive no token."
    ),
    "rule": (
        "The controller submits the YAML. The auditor publishes it. The model returns a where list. "
        "The connector holds the query. Postgres returns the rows. The hit policy sets the flag. "
        "The model writes the sentence under that flag."
    ),
    "question": (
        "The agent brings the person and its SPIFFE JWT. OpenFGA allows both and Syndic issues a token. "
        "search_policy returns the clause. tools/list gives the filter schema. The model returns a where list. Vault reads Postgres and the role "
        "is revoked. The rule sets payable. One audit line is written. The model writes the sentence."
    ),
    "record": (
        "A clerk asks to record a row. The model returns a JSON object of the write columns. OpenFGA allows "
        "the person and the program. The person approves those exact fields. The connector role inserts one row "
        "and is revoked. The card names the row. Payable waits."
    ),
    "image": (
        "The image holds the gateway, the Rules process, and the demo page. You keep the identity provider, "
        "SPIRE, OpenFGA, Vault, Postgres, and the model."
    ),
    "owner-split": (
        "The agent and its model choose the tool, the filter values, the wording of the prompt, and the sentence. "
        "The gateway decides which tools exist, which columns a filter may name, the query, the database login "
        "and its revoke, and payable, the reasons, and the audit line."
    ),
    "owner-roles": (
        "Platform or security owns the gateway's configuration. The data owner owns the connectors and the "
        "database role. The business process owner owns the rules. The directory team owns the OpenFGA tuples. "
        "The auditor owns the decision log and approval to publish. The agent developer owns the prompt and "
        "defines no tool."
    ),
    "entity": (
        "The operator applies the table and the Vault role. The directory editor publishes who may call. "
        "The controller submits the rule. The auditor publishes it. Accounts payable asks and records."
    ),
    "approve-write": (
        "A clerk asks to record an invoice. The model returns the write columns. The gateway returns the fields "
        "and an approval id without calling Vault. The person approves or denies. On approve the Vault role "
        "inserts one row and is revoked. The same token presented again is refused."
    ),
    "approve-chain": (
        "The planner agent exchanges Alice's token with its SPIFFE JWT. The AP agent exchanges that token with "
        "its own. The new token keeps Alice as the subject and nests the planner inside the actor. The AP agent "
        "calls match_invoice. A third agent is refused."
    ),
    "hops-read": (
        "Alice asks. The front door checks the person token, the SPIRE JWT, and OpenFGA on tool:console. "
        "The resource door runs search_policy, keeps payroll closed, and opens corpus:ap. The model names "
        "the filter. Vault mints a one-query role, the SELECT runs, and the role is revoked. The rule sets "
        "payable, and the model writes the sentence."
    ),
    "stops-walks": (
        "Bob's pay question stops after nine hops with no tool token. Alice's payroll question keeps the "
        "memo closed and does not read the ledger. Alice through the planner still pays invoice 4411, and "
        "the chain is named. The auditor then opens the signed audit file."
    ),
    "hops-verdict": (
        "The Ask screen after Alice's Northwind 9800 question. The headline is Pay invoice 4411. "
        "payable is true. Policy, Explanation, and Query sit under the facts."
    ),
    "hops-lanes": (
        "The first hops of that call. Eight lanes run across the top. Hop 1 is the question. "
        "The model has not been asked yet."
    ),
    "hops-payroll": (
        "Hops 19, 20, and 21 on the same call. Each caption is red. The note under each hop says "
        "the deny is required."
    ),
    "hops-vault": (
        "Hop 36. Vault minted a one-query login, then took it back. The SELECT and the rule follow. "
        "The model writes the sentence on hop 39."
    ),
    "login-okta": (
        "The Ask page with Okta login on, before sign-in. The header reads Not signed in. Login is "
        "the action. The card says Sign in to ask."
    ),
    "login-entra": (
        "The Ask page with Entra login on, before sign-in. The same Login card is on the page. "
        "Login opens the Entra issuer."
    ),
    "stops-bob": (
        "Bob's Northwind 9800 question. The headline is No tool token. payable is not reached."
    ),
    "stops-bob-hops": (
        "The end of Bob's sequence. Hop 7 and hop 8 are red. Hop 9 still draws the AP agent's "
        "executor check. The call stops."
    ),
    "stops-payroll": (
        "Alice's staff compensation question. The headline is Outside accounts payable. "
        "payable is not evaluated."
    ),
    "stops-payroll-hops": (
        "The payroll denies on that question. The three corpus:payroll checks are red. The note "
        "says the deny is required."
    ),
    "stops-planner": (
        "Alice's Northwind 9800 question through the planner. The headline is still Pay invoice 4411. "
        "The asked line names the planner agent, then the AP agent."
    ),
    "record-hops-pending": (
        "The Record screen after Alice's 4416 sentence. The headline is Approve these fields before "
        "the row is written. The credential line is Not minted. Waiting for approval."
    ),
    "record-hops-walk": (
        "Alice records invoice 4416. The pending card draws nineteen hops, and Vault is not drawn. "
        "Hop 19 is the wait. Approve draws thirty hops, and Vault inserts then revokes. Replay draws "
        "thirty-eight hops and refuses the write token. Deny on 4418 draws twenty-seven hops and writes nothing."
    ),
    "record-hops-open": (
        "Hops 1 to 5 on the pending card. Hop 1 is the 4416 prompt. Hop 2 is the model filling the "
        "write columns. Six lanes run across the top."
    ),
    "record-hops-wait": (
        "Hops 16 to 19 on the pending card. Hops 16, 17, and 18 check tool:record_invoice. Hop 19 is "
        "the wait. Vault is not on that sequence."
    ),
    "record-hops-approve": (
        "Hops 19 to 21 on the recorded card. Hop 20 is the person approving these fields. The lanes "
        "now include Vault and Ledger."
    ),
    "record-hops-recorded": (
        "The Record screen after Approve. The headline is Invoice 4416 recorded. The Vault role was "
        "revoked before the result returned."
    ),
    "record-hops-vault": (
        "Hops 27 to 30 on the recorded card. The person approved these fields. Vault minted a write "
        "login, then took it back. The gateway inserted the row."
    ),
    "record-hops-replay-open": (
        "Hop 31 on the replay sequence. The caption is red. The same write token was presented again."
    ),
    "record-hops-replay-hops": (
        "Hop 38 at the end of the replay sequence. The caption is red. A write token writes once."
    ),
    "record-hops-deny": (
        "The Record screen after Deny on invoice 4418. The headline is The person denied this write. "
        "The ledger line is Not written."
    ),
    "record-hops-deny-open": (
        "Hop 20 on the Deny sequence. The caption is red. The person denied this write."
    ),
    "record-hops-deny-hops": (
        "The end of the Deny sequence. Hop 27 is red. The note says Deny writes nothing. Vault is not called."
    ),
    "binding-bearer": (
        "Bearer on-behalf-of token and workload JWT on POST /mcp. A stolen pair can replay a read until expiry."
    ),
    "binding-dpop": (
        "DPoP proof at token exchange and on each MCP call. The proof key has to match cnf.jkt."
    ),
    "step-up-today": (
        "Record pending at the gateway. Approve arrives on the same agent MCP path without a fresh person proof."
    ),
    "step-up-next": (
        "A lab stamp binds the person and the approval id before Vault mints the write role."
    ),
    "step-up-prod": (
        "Production Approve. The gateway challenges with RFC 9470. Entra or Okta issues a new access token after MFA. The gateway verifies that token, then Vault writes the row."
    ),
}

ARTICLE_RE = re.compile(
    r'<a id="(?P<id>[^"]+)"></a>\s*'
    r"Cover: \[(?P<cover>[^\]]+)\]\([^)]+\)\s*"
    r"## (?P<title>[^\n]+)\n\n"
    r"(?P<body>.*?)(?=\n<a id=\"|\Z)",
    re.S,
)

CSS = """
:root { color-scheme: light; }
* { box-sizing: border-box; }
body {
  margin: 0 auto;
  max-width: 44rem;
  padding: 2rem 1.25rem 4rem;
  color: #1c2430;
  background: #fff;
  font: 1.125rem/1.55 Georgia, "Iowan Old Style", Palatino, serif;
}
.banner {
  margin: 0 0 2rem;
  padding: 1rem 1.1rem;
  background: #f7f4ee;
  border: 1px solid #e4dccb;
  font: 0.95rem/1.45 "Helvetica Neue", Helvetica, Arial, sans-serif;
}
.banner h1, .banner h2 { font-family: "Helvetica Neue", Helvetica, Arial, sans-serif; }
.banner h1 { margin: 0 0 0.6rem; font-size: 1.35rem; line-height: 1.3; font-weight: 600; }
.banner p { margin: 0.45rem 0; }
.banner button {
  margin-top: 0.4rem;
  font: inherit;
  padding: 0.35rem 0.7rem;
  background: #1e3a5f;
  color: #fff;
  border: 0;
  border-radius: 4px;
  cursor: pointer;
}
.cover { margin: 0.8rem 0 0; }
.cover img { display: block; width: 100%; height: auto; }
.cover figcaption { margin-top: 0.35rem; font-size: 0.85rem; color: #3d4a5c; }
article p { margin: 0 0 1rem; }
article ul, article ol { margin: 0 0 1rem; padding-left: 1.4rem; }
article li { margin: 0.25rem 0; }
article a { color: #1e3a5f; }
figure.diagram { margin: 0 0 1.25rem; }
figure.diagram .marker {
  margin: 0;
  padding: 0.45rem 0.6rem;
  background: #fff6d8;
  border: 1px dashed #a6842a;
  font: 0.95rem/1.4 "Helvetica Neue", Helvetica, Arial, sans-serif;
}
figure.diagram img {
  display: block;
  width: 100%;
  height: auto;
  margin-top: 0.45rem;
  background: #fff;
}
.nav { font: 0.95rem/1.45 "Helvetica Neue", Helvetica, Arial, sans-serif; }
.nav a { color: #1e3a5f; }
.nav li { margin: 0.35rem 0; }
"""

JS = """
function selectArticle() {
  const article = document.getElementById("article");
  const range = document.createRange();
  range.selectNodeContents(article);
  const selection = window.getSelection();
  selection.removeAllRanges();
  selection.addRange(range);
}
"""


def github_href(url: str) -> str | None:
    if url.startswith("http://") or url.startswith("https://"):
        return url
    if url.startswith("#"):
        # A link to another article. Use its LinkedIn URL when urls.json has one.
        # Until then point at the section in ARTICLES.md on GitHub, so the link
        # is absolute and does not break when pasted.
        article_id = url[1:]
        return article_urls().get(article_id) or f"{ARTICLES_ON_GITHUB}#{article_id}"
    path = url[2:] if url.startswith("./") else url
    base, _, fragment = path.partition("#")
    href = "https://github.com/marifort/syndic/blob/main/docs/" + base
    if fragment:
        href += "#" + fragment
    return href


def inline(source: str) -> str:
    out: list[str] = []
    i = 0
    while i < len(source):
        if source.startswith("**", i):
            end = source.find("**", i + 2)
            if end == -1:
                out.append(html.escape(source[i:]))
                break
            out.append("<strong>" + inline(source[i + 2 : end]) + "</strong>")
            i = end + 2
            continue
        if source.startswith("`", i):
            end = source.find("`", i + 1)
            if end == -1:
                out.append(html.escape(source[i:]))
                break
            content = source[i + 1 : end]
            out.append(html.escape(content))
            i = end + 1
            if content.endswith(".") and i < len(source) and source[i] == ".":
                i += 1
            continue
        if source.startswith("[", i):
            match = re.match(r"\[([^\]]+)\]\(([^)]+)\)", source[i:])
            if match:
                label = inline(match.group(1))
                href = github_href(match.group(2))
                if href is None:
                    out.append(label)
                else:
                    out.append(f'<a href="{html.escape(href, quote=True)}">{label}</a>')
                i += match.end()
                continue
        nxt = len(source)
        for mark in ("**", "`", "["):
            found = source.find(mark, i + 1)
            if found != -1:
                nxt = min(nxt, found)
        out.append(html.escape(source[i:nxt]))
        i = nxt
    return "".join(out)


def blocks(body: str):
    lines = body.strip("\n").split("\n")
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.strip() == "":
            i += 1
            continue
        image = re.fullmatch(r"!\[([^\]]*)\]\(([^)]+)\)", line.strip())
        if image:
            yield ("image", image.group(2))
            i += 1
            continue
        if line.startswith("```") and not line.startswith("```mermaid"):
            i += 1
            buf = []
            while i < len(lines) and not lines[i].startswith("```"):
                buf.append(lines[i])
                i += 1
            if i < len(lines):
                i += 1
            text = " ".join(part.strip() for part in buf if part.strip())
            if text:
                yield ("p", text)
            continue
        if line.startswith("```mermaid"):
            i += 1
            buf: list[str] = []
            while i < len(lines) and not lines[i].startswith("```"):
                buf.append(lines[i])
                i += 1
            if i < len(lines):
                i += 1
            yield ("mermaid", "\n".join(buf).strip("\n"))
            continue
        if line.startswith("|"):
            buf = []
            while i < len(lines) and lines[i].startswith("|"):
                buf.append(lines[i])
                i += 1
            yield ("table", buf)
            continue
        if re.match(r"- ", line):
            buf = []
            while i < len(lines) and re.match(r"- ", lines[i]):
                buf.append(lines[i][2:])
                i += 1
            yield ("ul", buf)
            continue
        if re.match(r"\d+\. ", line):
            buf = []
            while i < len(lines) and re.match(r"\d+\. ", lines[i]):
                buf.append(re.sub(r"^\d+\. ", "", lines[i]))
                i += 1
            yield ("ol", buf)
            continue
        buf = [line.strip()]
        i += 1
        while i < len(lines) and lines[i].strip() != "":
            if (
                lines[i].startswith("```")
                or lines[i].startswith("|")
                or lines[i].startswith("![")
                or re.match(r"- ", lines[i])
                or re.match(r"\d+\. ", lines[i])
            ):
                break
            buf.append(lines[i].strip())
            i += 1
        yield ("p", " ".join(buf))


def table_items(rows: list[str]) -> list[str]:
    items = []
    for row in rows:
        cells = [cell.strip() for cell in row.strip().strip("|").split("|")]
        if not cells or set(cells[0]) <= {"-", ":"} or cells[0] in {"Order", "---"}:
            continue
        if all(set(cell) <= {"-", ":"} for cell in cells):
            continue
        check = re.sub(r"`([^`]*)`", r"\1", cells[1])
        reason = re.sub(r"`([^`]*)`", r"\1", cells[2])
        items.append(f"{check}. Reason when it fails: {reason}.")
    return items


def page(title: str, banner: str, article: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(title)}</title>
  <style>{CSS}</style>
</head>
<body>
{banner}
{article}
<script>{JS}</script>
</body>
</html>
"""


def main() -> None:
    text = SOURCE.read_text()
    found = list(ARTICLE_RE.finditer(text))
    if [match.group("id") for match in found] != list(FIGURE_NAMES):
        raise SystemExit("Article ids do not match FIGURE_NAMES. Check docs/ARTICLES.md.")

    FIGURES.mkdir(parents=True, exist_ok=True)
    HEADERS_OUT.mkdir(parents=True, exist_ok=True)
    index_items = []

    for match in found:
        article_id = match.group("id")
        title = match.group("title").strip()
        cover = match.group("cover")
        names = FIGURE_NAMES[article_id]
        cover_src = HEADERS_SRC / cover
        if not cover_src.is_file():
            raise SystemExit(f"missing cover docs/headers/{cover}")
        shutil.copy2(cover_src, HEADERS_OUT / cover)
        parts = ['<article id="article">']
        figure_index = 0
        for kind, payload in blocks(match.group("body")):
            if kind == "p":
                if re.fullmatch(r"https?://\S+", payload):
                    url = html.escape(payload, quote=True)
                    parts.append(f'<p><a href="{url}">{url}</a></p>')
                else:
                    parts.append(f"<p>{inline(payload)}</p>")
            elif kind == "ul":
                items = "".join(f"<li>{inline(item)}</li>" for item in payload)
                parts.append(f"<ul>{items}</ul>")
            elif kind == "ol":
                items = "".join(f"<li>{inline(item)}</li>" for item in payload)
                parts.append(f"<ol>{items}</ol>")
            elif kind == "table":
                items = "".join(f"<li>{html.escape(item)}</li>" for item in table_items(payload))
                parts.append(f"<ol>{items}</ol>")
            elif kind in {"mermaid", "image"}:
                if figure_index >= len(names):
                    raise SystemExit(f"{article_id} has more diagrams than FIGURE_NAMES")
                stem = names[figure_index]
                figure_index += 1
                if kind == "mermaid":
                    (FIGURES / f"{stem}.mmd").write_text(payload + "\n")
                else:
                    image_stem = Path(payload).stem
                    if image_stem != stem:
                        raise SystemExit(
                            f"{article_id} image {image_stem} does not match FIGURE_NAMES {stem}"
                        )
                    if not (FIGURES / f"{stem}.png").exists():
                        raise SystemExit(f"missing screenshot figures/{stem}.png")
                alt = html.escape(FIGURE_ALT[stem], quote=True)
                parts.append(
                    "<figure class=\"diagram\">"
                    f"<p class=\"marker\">Insert image: {stem}.png</p>"
                    f"<img src=\"figures/{stem}.png\" alt=\"{alt}\">"
                    "</figure>"
                )
            else:
                raise SystemExit(f"Unknown block {kind}")
        if figure_index != len(names):
            raise SystemExit(f"{article_id} used {figure_index} diagrams, expected {len(names)}")
        parts.append("</article>")

        figure_list = ", ".join(f"figures/{name}.png" for name in names)
        banner = f"""<section class="banner">
  <h1>{html.escape(title)}</h1>
  <p>Do not paste this box. Paste the title into LinkedIn's Title field. Click Select article text, copy, and paste into Write here.</p>
  <p>Cover, uploaded above the title, not into the body: <code>docs/headers/{html.escape(cover)}</code></p>
  <p>Each yellow line is where a picture goes. LinkedIn drops the picture on paste. Delete the yellow line, leave the cursor on that empty line, then use the Media icon to upload the named file. The picture sits between the paragraph above it and the paragraph below it.</p>
  <p>Pictures: {html.escape(figure_list)}</p>
  <figure class="cover">
    <img src="headers/{html.escape(cover)}" alt="">
    <figcaption>Cover. This is the banner above the title.</figcaption>
  </figure>
  <button type="button" onclick="selectArticle()">Select article text</button>
</section>"""
        (OUT / f"{article_id}.html").write_text(page(title, banner, "\n".join(parts)))
        index_items.append((article_id, title, cover, names))

    items_html = []
    for article_id, title, cover, names in index_items:
        figures = "".join(f"<li><code>figures/{html.escape(name)}.png</code></li>" for name in names)
        items_html.append(
            "<li>"
            f"<a href=\"{article_id}.html\">{html.escape(title)}</a>"
            f"<div>Cover: <code>docs/headers/{html.escape(cover)}</code></div>"
            f"<ul>{figures}</ul>"
            "</li>"
        )
    follow = len(index_items) - 1
    follow_words = [
        "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen",
    ]
    follow_word = follow_words[follow - 1] if 0 < follow <= len(follow_words) else str(follow)
    index_banner = f"""<section class="banner">
  <h1>LinkedIn articles</h1>
  <p>Open an article, select its text, and paste it into LinkedIn. The steps for placing a diagram in the middle of the text are in <a href="PUBLISHING.md">PUBLISHING.md</a>.</p>
  <p>Publish the main article first, then the {follow_word} that follow.</p>
</section>"""
    index_body = '<ol class="nav">' + "".join(items_html) + "</ol>"
    (OUT / "index.html").write_text(page("LinkedIn articles", index_banner, index_body))
    print(f"Wrote {len(index_items)} articles and {sum(len(n) for _, _, _, n in index_items)} diagrams.")


if __name__ == "__main__":
    main()
