"""The vocabulary's page, where https://w3id.org/souvenance/ns leads: python3 tools/vocabulary_page.py <dir>

Writes index.html (a term's anchor is its name, so ns#atPlace lands on it), context.jsonld (the repository's copy) and
vocabulary.jsonld (the definitions every export carries, as one DefinedTermSet). Everything comes from the table in
souv/jsonld.py, so the page cannot say other than the exports. The website's copy: ../Website/souvenance/ns.
"""
import json
import os
import sys
from html import escape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from souv import jsonld  # noqa: E402

NAMES = {"rdfs:subPropertyOf": "a kind of", "owl:inverseOf": "the inverse of"}
PREFIXES = {"http://purl.org/dc/terms/": "dcterms:", "http://xmlns.com/foaf/0.1/": "foaf:", "http://schema.org/": "schema:",
            "http://www.w3.org/1999/02/22-rdf-syntax-ns#": "rdf:", "http://www.w3.org/2000/01/rdf-schema#": "rdfs:"}
STYLE = """:root { --bg: #fbfaf7; --ink: #1d1d1b; --muted: #6f6d66; --rule: #e3e0d8; --panel: #f2f0ea; --accent: #d0346b; }
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) { --bg: #17171a; --ink: #ebe8e1; --muted: #a09d94; --rule: #2d2d33; --panel: #202026; }
}
:root[data-theme="dark"] { --bg: #17171a; --ink: #ebe8e1; --muted: #a09d94; --rule: #2d2d33; --panel: #202026; }
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--ink); font: 19px/1.55 Charter, "Iowan Old Style", Georgia, serif; }
main { max-width: 860px; margin: 0 auto; padding: 0 16px 120px; }
h1 { font-size: 2.6rem; line-height: 1.1; font-weight: 600; margin: 96px 0 8px; }
h2 { font-size: 1.5rem; font-weight: 600; margin: 64px 0 12px; }
.lede { font-size: 1.25rem; color: var(--muted); margin-bottom: 40px; }
a { color: var(--accent); }
code { font: 0.82rem/1.5 ui-monospace, "SF Mono", Menlo, Consolas, monospace; background: var(--panel); padding: 1px 5px; border-radius: 4px; overflow-wrap: anywhere; }
.scroll { overflow-x: auto; }
table { border-collapse: collapse; width: 100%; font: 0.9rem/1.45 ui-sans-serif, system-ui, sans-serif; }
th, td { text-align: left; vertical-align: top; padding: 8px 10px; border-bottom: 1px solid var(--rule); }
th { color: var(--muted); font-weight: 600; }
td:first-child code { white-space: nowrap; }
tr:target { background: var(--panel); }
footer { margin-top: 96px; color: var(--muted); font-size: 0.9rem; border-top: 1px solid var(--rule); padding-top: 20px; }"""


def short(iri):
    return next((p + iri[len(ns):] for ns, p in PREFIXES.items() if iri.startswith(ns)), iri)


def term_cell(term):
    return f'<td><a href="#{term}"><code>{term}</code></a></td>'


def page():
    box_type = {key: t for t, (key, _) in jsonld.BUILT_IN.items()}
    words = [t for t in jsonld.OWN if t in box_type]
    rows = []
    for term in jsonld.OWN:
        if term not in words:
            rows.append(f'<tr id="{term}">{term_cell(term)}<td>{escape(jsonld.OWN[term])}</td></tr>')
    word_rows = []
    for term in words:
        how = []
        if term in jsonld.SYMMETRIC:
            how.append("reads the same from either end")
        if term in jsonld.STANDARD:
            link, iri = jsonld.STANDARD[term]
            how.append(f'{NAMES[link]} <a href="{escape(iri)}"><code>{short(iri)}</code></a>')
        word_rows.append(f'<tr id="{term}">{term_cell(term)}<td>{escape(jsonld.OWN[term])}</td>'
                         f'<td><code>{box_type[term]}</code></td><td>{"; ".join(how)}</td></tr>')
    names = [f'<tr id="{k}"><td><code>{k}</code></td><td><code>{escape(v)}</code></td></tr>'
             for k, v in jsonld.CONTEXT.items() if k not in jsonld.OWN]
    standard = "".join(f'<li><code>{t}</code> → <code>{short(iri)}</code></li>' for t, (_, iri) in jsonld.BUILT_IN.items()
                       if not iri.startswith(jsonld.NS))
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Souvenance vocabulary</title>
<meta name="description" content="The terms a Souvenance Box adds to schema.org when it is exported as an RO-Crate, under {jsonld.NS}">
<link rel="alternate" type="application/ld+json" href="vocabulary.jsonld">
<style>
{STYLE}
</style>
</head>
<body>
<main>

<h1>Souvenance vocabulary</h1>
<p class="lede">The few terms a Souvenance Box adds to schema.org and RDF when it travels as an <a href="https://www.researchobject.org/ro-crate/">RO-Crate</a>. Every Box carries their definitions in its <code>ro-crate-metadata.json</code>; this page is where their names lead.</p>

<div class="scroll"><table>
<tr><th>Namespace</th><td><code>{jsonld.NS}</code></td></tr>
<tr><th>Context</th><td><a href="context.jsonld"><code>context.jsonld</code></a>, embedded in every Box so it reads offline</td></tr>
<tr><th>Definitions</th><td><a href="vocabulary.jsonld"><code>vocabulary.jsonld</code></a>, the same as in every Box</td></tr>
<tr><th>Used with</th><td><a href="https://w3id.org/ro/crate/1.3">RO-Crate 1.3</a>, which is based on <a href="https://schema.org/">schema.org</a></td></tr>
<tr><th>Rule</th><td>Terms are only added. The meaning of a published term never changes.</td></tr>
</table></div>

<h2>Properties</h2>
<p>On a Box, an item, a relation, or a relation word or value property of a Box.</p>
<div class="scroll"><table>
<tr><th>Term</th><th>Meaning</th></tr>
{chr(10).join(rows)}
</table></div>

<h2>Built-in relation words</h2>
<p>A Box can relate two items without defining a word, with one of the app's built-in types. These are the terms for them; a word a Box defines is a sub-property of the one it sits on. Three types use a standard term and are not here:</p>
<ul>{standard}</ul>
<div class="scroll"><table>
<tr><th>Term</th><th>Reads as</th><th>Box type</th><th>How it stands</th></tr>
{chr(10).join(word_rows)}
</table></div>

<h2>Names in the context</h2>
<p>Short names the context gives to standard terms. A relation is an <code>rdf:Statement</code>, so a tool that knows RDF reads it without knowing Souvenance.</p>
<div class="scroll"><table>
<tr><th>Name</th><th>Stands for</th></tr>
{chr(10).join(names)}
</table></div>

<h2>What is not here</h2>
<p>The classes, relation words and value properties an author makes inside a Box. They travel in that Box under its own ids, written <code>urn:uuid:</code> plus the id, each defined in its crate with a name, what it joins and what kind of value it takes, as RO-Crate asks of terms of one's own. A key such as <code>uuid:45fad64b-…</code> is one of them.</p>

<footer>
  <p>Souvenance is a private, on-device memory keeper for iPhone, iPad and Mac by Sunshine IT. This page is generated from the vocabulary table of <code>souv</code>, the open-source command-line tool for Souvenance Boxes, as are the definitions in every export.</p>
</footer>
</main>
</body>
</html>
"""


def vocabulary():
    terms = list(jsonld.definitions())
    whole = {"@id": jsonld.NS.rstrip("#"), "@type": "DefinedTermSet", "name": "Souvenance vocabulary",
             "description": "The terms a Souvenance Box adds to schema.org when it is exported as an RO-Crate.",
             "hasDefinedTerm": [jsonld.ref(t["@id"]) for t in terms]}
    return {"@context": [jsonld.CRATE + "/context", {"owl": jsonld.OWL}], "@graph": [whole] + terms}


def files():
    with open(os.path.join(ROOT, "context.jsonld"), "rb") as f:
        context = f.read()
    return {"index.html": page().encode(), "context.jsonld": context,
            "vocabulary.jsonld": (json.dumps(vocabulary(), ensure_ascii=False, indent=2) + "\n").encode()}


def main(argv):
    if len(argv) != 1:
        raise SystemExit(__doc__)
    os.makedirs(argv[0], exist_ok=True)
    for name, data in files().items():
        with open(os.path.join(argv[0], name), "wb") as f:
            f.write(data)
        print(os.path.join(argv[0], name))


if __name__ == "__main__":
    main(sys.argv[1:])
