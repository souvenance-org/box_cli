"""The pages https://w3id.org/souvenance leads to: python3 tools/w3id_pages.py ../Website/souvenance

ns/: index.html (a term's anchor is its name, so ns#atPlace lands on it), context.jsonld (the repository's copy),
vocabulary.jsonld (the definitions every export carries, as one DefinedTermSet) and vocabulary.ttl (the same as Turtle). Everything comes from the table in
box_cli/jsonld.py, so the page cannot say other than the exports.
profile/<version>/: the profile every export conformsTo, as a page (index.html) and a Profile Crate
(ro-crate-metadata.json), as RO-Crate 1.3 asks of a profile.
"""
import json
import os
import sys
from html import escape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from box_cli import jsonld  # noqa: E402

NAMES = {"rdfs:subPropertyOf": "a kind of", "owl:inverseOf": "the inverse of"}
PREFIXES = {"http://purl.org/dc/terms/": "dcterms:", "http://xmlns.com/foaf/0.1/": "foaf:", "http://schema.org/": "schema:",
            "http://www.w3.org/1999/02/22-rdf-syntax-ns#": "rdf:", "http://www.w3.org/2000/01/rdf-schema#": "rdfs:"}
STYLE = """:root { --bg: #fbfaf7; --ink: #1d1d1b; --muted: #6f6d66; --rule: #e3e0d8; --panel: #f2f0ea; --accent: #b8285b; }
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) { --bg: #17171a; --ink: #ebe8e1; --muted: #a09d94; --rule: #2d2d33; --panel: #202026; --accent: #ec6b98; }
}
:root[data-theme="dark"] { --bg: #17171a; --ink: #ebe8e1; --muted: #a09d94; --rule: #2d2d33; --panel: #202026; --accent: #ec6b98; }
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--ink); font: 19px/1.55 Charter, "Iowan Old Style", Georgia, serif; }
main { max-width: 860px; margin: 0 auto; padding: 0 16px 120px; }
h1 { font-size: 2.6rem; line-height: 1.1; font-weight: 600; margin: 96px 0 8px; }
h2 { font-size: 1.5rem; font-weight: 600; margin: 64px 0 12px; }
.lede { font-size: 1.25rem; color: var(--muted); margin-bottom: 40px; }
a { color: var(--accent); text-underline-offset: 2px; }
a code { background: none; padding: 0; color: inherit; }
:focus-visible { outline: 3px solid var(--accent); outline-offset: 2px; }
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
<link rel="icon" href="../../assets/souvenance-icon.png" type="image/png">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Souvenance vocabulary</title>
<meta name="description" content="The terms a Souvenance Box adds to schema.org when it is exported as an RO-Crate, under {jsonld.NS}">
<link rel="alternate" type="application/ld+json" href="vocabulary.jsonld">
<link rel="alternate" type="text/turtle" href="vocabulary.ttl">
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
<tr><th>Definitions</th><td><a href="vocabulary.jsonld"><code>vocabulary.jsonld</code></a>, the same as in every Box; as Turtle, <a href="vocabulary.ttl"><code>vocabulary.ttl</code></a></td></tr>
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
  <p>Souvenance is a private, on-device memory keeper for iPhone, iPad and Mac by Sunshine IT. This page is generated from the vocabulary table of <code>box-cli</code>, the open-source command-line tool for Souvenance Boxes, as are the definitions in every export.</p>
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


def turtle():
    """vocabulary() as Turtle, for tools that read no JSON-LD: the same triples."""
    whole, *terms = vocabulary()["@graph"]
    prefixes = {"rdf": jsonld.RDF, "rdfs": "http://www.w3.org/2000/01/rdf-schema#", "owl": jsonld.OWL,
                "schema": "http://schema.org/", "souv": jsonld.NS}

    def name(iri):
        if ":" not in iri:                  # a bare type of the RO-Crate context
            return "schema:" + iri
        if iri.split(":")[0] in prefixes:   # already prefixed
            return iri
        return next((f"{p}:{iri[len(ns):]}" for p, ns in prefixes.items() if iri.startswith(ns)), f"<{iri}>")

    def quoted(text):
        return json.dumps(text, ensure_ascii=False)

    out = [f"@prefix {p}: <{ns}> ." for p, ns in prefixes.items()]
    out += ["", f'<{whole["@id"]}> a schema:DefinedTermSet ;', f'    schema:name {quoted(whole["name"])} ;',
            f'    schema:description {quoted(whole["description"])} ;',
            "    schema:hasDefinedTerm " + ",\n        ".join(name(t["@id"]) for t in whole["hasDefinedTerm"]) + " ."]
    for term in terms:
        lines = [f'{name(term["@id"])} a {", ".join(dict.fromkeys(name(t) for t in term["@type"]))} ;']
        lines += [f'    schema:name {quoted(term["name"])} ;', f'    rdfs:label {quoted(term["rdfs:label"])} ;',
                  f'    rdfs:comment {quoted(term["rdfs:comment"])} ;']
        lines += [f'    {k} {name(term[k]["@id"])} ;' for k in NAMES if k in term]
        out += [""] + lines[:-1] + [lines[-1][:-1] + "."]
    return ("\n".join(out) + "\n").encode()


PROFILE_DIR = "profile/" + jsonld.PROFILE_VERSION
PUBLISHED = "2026-11-27"
# What the profile says, with links to where each part is defined. The rules are the exports' (jsonld.py); a change to
# what an export MUST hold is a new profile version, a new folder, and old Boxes keep naming theirs.
PROFILE_BODY = """
<h2>1 · The package</h2>
<p>A Box travels as a <code>.mem</code>: a ZIP file holding one folder, and that folder is the RO-Crate Root, as in the <code>.eln</code> format of electronic lab notebooks. An unpacked Box is that folder.</p>
<ul>
<li>The Root MUST hold <code>ro-crate-metadata.json</code>. It SHOULD hold <code>ro-crate-preview.html</code>, a page without script, and MAY hold <code>index.html</code>, a viewer that reads the Box from its folder, with its files in <code>ro-crate-preview_files/</code>. A Box's own <code>index.html</code>, when it has one, is an item like any other and there is no viewer.</li>
<li>The Box's files: <code>memory.json</code> (the Box), <code>relations.jsonl</code> (one relation a line), <code>relation-labels.json</code> (its words and properties), and each item's file with a sidecar <code>&lt;file&gt;.meta.json</code>. These stay as they are; the crate describes them and changes nothing.</li>
<li>The metadata document uses the RO-Crate 1.3 context by reference and the <a href="../../ns/context.jsonld">Souvenance context</a> embedded, so it reads offline.</li>
</ul>

<h2>2 · The Box</h2>
<p>The root data entity, <code>./</code>:</p>
<ul>
<li>MUST be a <code>Dataset</code> that <code>conformsTo</code> this profile, <code>{uri}</code>, and the crate MUST describe the profile as a <code>Profile</code> with its <code>version</code>.</li>
<li>MUST have a <code>name</code>, a <code>datePublished</code> (when the Box was sent) and a <code>license</code>: an entity named by the license's URL, with its <code>name</code> and <code>description</code>, or the license's words as text when it has no URL. A Box without a license says so: <code>#all-rights-reserved</code>, a <code>CreativeWork</code> named “All rights reserved”.</li>
<li>SHOULD have an <code>identifier</code>, a <code>PropertyValue</code> whose <code>propertyID</code> is RFC 9562 and whose <code>value</code> is the Box id as <code>urn:uuid:</code>; a <code>description</code>; a <code>contentDigest</code>, <code>sha256:</code> over the Box's files, to tell whether the crate is current; and <code>schemaVersion</code>, the Box format's.</li>
<li>When the Box names its sender: <code>author</code> and <code>publisher</code> are the same <code>Person</code>, identified by their ORCID iD when given, with a <code>ContactPoint</code> for an email and an <code>affiliation</code>, an <code>Organization</code> identified by its ROR ID when given. The sender's word; nothing checks it.</li>
<li><code>hasPart</code> lists the items' files; <code>mentions</code> lists the actions and whatever nothing else points to, so every entity is reachable from the root.</li>
</ul>

<h2>3 · Items</h2>
<ul>
<li>Each item MUST have the <code>@id</code> <code>urn:uuid:</code> plus its id in lower case, a <code>name</code>, and a schema.org <code>@type</code> for its kind: <code>NoteDigitalDocument</code>, <code>WebPage</code>, <code>Person</code>, <code>Event</code>, <code>Place</code>, <code>ImageObject</code>, <code>SpreadsheetDigitalDocument</code>, else <code>Thing</code>. The kind exactly as the Box has it is <code>itemType</code>.</li>
<li>An item that is a member of a class of the Box has the class's id as a further <code>@type</code>; a class is also an <code>rdfs:Class</code>.</li>
<li>Where the Box has them: <code>description</code>, <code>dateCreated</code>, <code>dateModified</code>, <code>keywords</code>, <code>url</code>, <code>image</code>, <code>width</code> and <code>height</code>, an event's <code>startDate</code> and <code>endDate</code>, a place's <code>geo</code> (one entity both <code>GeoCoordinates</code> and a GeoSPARQL <code>Geometry</code>) and its reach as a <code>PropertyValue</code> in metres (<code>MTR</code>).</li>
<li>A value of a property the Box defines is keyed by the property: <code>uuid:</code> plus its id (the context maps <code>uuid</code> to <code>urn:uuid:</code>). A value the Box has no property for is an <code>additionalProperty</code>.</li>
</ul>

<h2>4 · Relations</h2>
<ul>
<li>A relation is written twice. On the item it starts at, under its word: a built-in word's term (<a href="../../ns/index.html#related"><code>related</code></a>, <code>atPlace</code>, …; <code>rdf:type</code>, <code>rdfs:subClassOf</code> and <code>schema:citation</code> for three of them) or <code>uuid:</code> plus the id of a word the Box defines.</li>
<li>And as an entity of its own, an <code>rdf:Statement</code> and a schema.org <code>Statement</code>, its <code>@id</code> the relation's <code>urn:uuid:</code>: <code>from</code>, <code>word</code> and <code>to</code> (<code>rdf:subject</code>, <code>rdf:predicate</code>, <code>rdf:object</code>), named by its sentence, with its <code>edgeType</code>, <code>dateCreated</code>, <code>description</code> and values as the Box has them.</li>
</ul>

<h2>5 · The Box's own words and properties</h2>
<ul>
<li>Each MUST be defined in the crate: its <code>urn:uuid:</code>, the types <code>rdf:Property</code> and <code>Property</code>, and <code>owl:ObjectProperty</code> for a word or <code>owl:DatatypeProperty</code> for a value property; a <code>name</code> and <code>rdfs:label</code>.</li>
<li>Where the Box has them: <code>emoji</code>, <code>rdfs:domain</code> and <code>rdfs:range</code> (a class, or an XML Schema datatype for a value), <code>unitText</code>, <code>required</code> and <code>preset</code>. A word is <code>rdfs:subPropertyOf</code> the word it is a kind of, or the built-in word it sits on.</li>
<li>How a word reads backwards is a property of its own, <code>urn:souvenance:inverse:</code> plus the word's id, <code>owl:inverseOf</code> the word.</li>
<li>These terms are private to a Box and have no page: they are defined in its crate, as RO-Crate asks of terms of one's own.</li>
</ul>

<h2>6 · Vocabulary, files, provenance</h2>
<ul>
<li>The crate MUST define each term of the <a href="../../ns/index.html">Souvenance vocabulary</a> it uses, as the vocabulary's definitions say, and describe every standard term it points to.</li>
<li>Each item's file is a <code>File</code> with <code>name</code>, <code>contentSize</code>, <code>encodingFormat</code>, a <code>description</code> and <code>about</code> its item. The pages and the viewer are not in <code>hasPart</code>.</li>
<li>How items came in is a <code>CreateAction</code> per app, its <code>result</code> the items and its <code>instrument</code> the app, with <code>sameAs</code> its Wikidata item for Apple's apps.</li>
<li>Who made the crate is <code>#export</code>, a <code>CreateAction</code> whose <code>result</code> is <code>ro-crate-metadata.json</code> and whose <code>instrument</code> is <code>#exporter</code>, a <code>SoftwareApplication</code> with its <code>name</code>, <code>version</code> and <code>url</code>: Souvenance or <code>box-cli</code>.</li>
</ul>

<h2>7 · Makers</h2>
<p>Souvenance (the app) and <code>box-cli</code> (an open-source command-line tool) write this profile. The same Box gives the same crate, byte for byte, and the two agree after JSON parsing, but for <code>#exporter</code>, where each names itself.</p>
"""


# The Box about the Box format, deposited in Zenodo: the profile's example.
EXAMPLE = "https://doi.org/10.5281/zenodo.25497075"


def profile_page():
    uri = jsonld.PROFILE
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<link rel="icon" href="../../../assets/souvenance-icon.png" type="image/png">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Souvenance Box profile</title>
<meta name="description" content="The RO-Crate profile of a Souvenance Box, version {jsonld.PROFILE_VERSION}: what a Box's crate holds.">
<link rel="alternate" type="application/ld+json" href="ro-crate-metadata.json">
<style>
{STYLE}
ul {{ padding-left: 1.2em; }} li {{ margin-bottom: 0.6em; }}
</style>
</head>
<body>
<main>

<h1>Souvenance Box profile</h1>
<p class="lede">What the <a href="https://www.researchobject.org/ro-crate/">RO-Crate</a> of a Souvenance Box holds, so a tool or an archive knows what to expect. Every Box says it follows this profile.</p>

<div class="scroll"><table>
<tr><th>Profile</th><td><code>{uri}</code></td></tr>
<tr><th>Version</th><td>{jsonld.PROFILE_VERSION}, {PUBLISHED}</td></tr>
<tr><th>Profile of</th><td><a href="{jsonld.CRATE}">RO-Crate 1.3</a>: Sefton, Ó Carragáin, Soiland-Reyes et al., RO-Crate Metadata Specification 1.3, <a href="https://doi.org/10.5281/zenodo.20720080">doi:10.5281/zenodo.20720080</a></td></tr>
<tr><th>Vocabulary</th><td><a href="../../ns/index.html">Souvenance vocabulary</a>, <code>{jsonld.NS}</code></td></tr>
<tr><th>As data</th><td><a href="ro-crate-metadata.json"><code>ro-crate-metadata.json</code></a>, this profile as a Profile Crate</td></tr>
<tr><th>Example</th><td>The Box format: a Souvenance Box, in Zenodo as a <code>.mem</code> and as a ZIP with the crate at its root: <a href="{EXAMPLE}">doi:{EXAMPLE.split("doi.org/")[1]}</a></td></tr>
</table></div>

<p>MUST, SHOULD and MAY are meant as in RFC 2119. What RO-Crate 1.3 already requires is not repeated here.</p>
{PROFILE_BODY.replace("{uri}", uri)}
<footer>
  <p>Souvenance is a private, on-device memory keeper for iPhone, iPad and Mac by Sunshine IT. This page is generated by <code>box-cli</code>, the open-source command-line tool for Souvenance Boxes, from the same tables as its exports.</p>
</footer>
</main>
</body>
</html>
"""


def profile_crate():
    """The profile as RO-Crate 1.3 asks a Profile Crate to be: the page as its part, its resources by role (W3C PROF)."""
    role = "http://www.w3.org/ns/dx/prof/role/"
    vocabulary_id, context_id = jsonld.NS.rstrip("#"), "https://w3id.org/souvenance/context"
    graph = [
        {"@id": "ro-crate-metadata.json", "@type": "CreativeWork", "conformsTo": jsonld.ref(jsonld.CRATE), "about": jsonld.ref("./")},
        {"@id": "./", "@type": ["Dataset", "Profile"], "name": "Souvenance Box profile",
         "description": "What the RO-Crate of a Souvenance Box holds.", "version": jsonld.PROFILE_VERSION,
         "identifier": jsonld.ref("#identifier"), "datePublished": PUBLISHED, "isProfileOf": jsonld.ref(jsonld.CRATE),
         "license": jsonld.ref("https://creativecommons.org/licenses/by/4.0/"), "publisher": jsonld.ref("https://sunshine-it.eu/"),
         "hasPart": jsonld.ref("index.html"), "hasResource": [jsonld.ref("#specification"), jsonld.ref("#vocabulary"), jsonld.ref("#context"), jsonld.ref("#example")]},
        {"@id": "#identifier", "@type": "PropertyValue", "name": "Profile URI", "propertyID": "https://w3id.org/",
         "value": jsonld.PROFILE, "url": jsonld.PROFILE},
        {"@id": "index.html", "@type": "File", "name": "Souvenance Box profile", "encodingFormat": "text/html",
         "contentSize": str(len(profile_page().encode())), "description": "The profile, for people."},
        {"@id": jsonld.CRATE, "@type": ["CreativeWork", "Profile"], "name": "RO-Crate Metadata Specification 1.3", "version": "1.3",
         "identifier": "https://doi.org/10.5281/zenodo.20720080"},
        {"@id": "https://creativecommons.org/licenses/by/4.0/", "@type": "CreativeWork", "name": "Creative Commons Attribution 4.0 International",
         "description": "CC BY 4.0: share and adapt, with credit."},
        {"@id": "https://sunshine-it.eu/", "@type": "Organization", "name": "Sunshine IT", "url": "https://sunshine-it.eu/"},
        {"@id": "#specification", "@type": ["ResourceDescriptor", "CreativeWork"], "name": "The profile, for people",
         "hasRole": jsonld.ref(role + "specification"), "hasArtifact": jsonld.ref("index.html")},
        {"@id": "#vocabulary", "@type": ["ResourceDescriptor", "CreativeWork"], "name": "The Souvenance vocabulary",
         "hasRole": jsonld.ref(role + "vocabulary"), "hasArtifact": jsonld.ref(vocabulary_id)},
        {"@id": "#context", "@type": ["ResourceDescriptor", "CreativeWork"], "name": "The Souvenance JSON-LD context",
         "hasRole": jsonld.ref(role + "vocabulary"), "hasArtifact": jsonld.ref(context_id)},
        {"@id": "#example", "@type": ["ResourceDescriptor", "CreativeWork"], "name": "A Box that follows the profile",
         "hasRole": jsonld.ref(role + "example"), "hasArtifact": jsonld.ref(EXAMPLE)},
        {"@id": EXAMPLE, "@type": "Dataset", "name": "The Box format: a Souvenance Box", "conformsTo": jsonld.ref(jsonld.PROFILE)},
        {"@id": vocabulary_id, "@type": "DefinedTermSet", "name": "Souvenance vocabulary"},
        {"@id": context_id, "@type": "CreativeWork", "name": "Souvenance JSON-LD context", "encodingFormat": "application/ld+json"},
        {"@id": role + "specification", "@type": "DefinedTerm", "name": "Specification"},
        {"@id": role + "vocabulary", "@type": "DefinedTerm", "name": "Vocabulary"},
        {"@id": role + "example", "@type": "DefinedTerm", "name": "Example"},
    ]
    return {"@context": jsonld.CRATE + "/context", "@graph": graph}


def as_json(document):
    return (json.dumps(document, ensure_ascii=False, indent=2) + "\n").encode()


def files():
    """Path under the site's souvenance folder → bytes."""
    with open(os.path.join(ROOT, "context.jsonld"), "rb") as f:
        context = f.read()
    return {"ns/index.html": page().encode(), "ns/context.jsonld": context, "ns/vocabulary.jsonld": as_json(vocabulary()),
            "ns/vocabulary.ttl": turtle(),
            PROFILE_DIR + "/index.html": profile_page().encode(), PROFILE_DIR + "/ro-crate-metadata.json": as_json(profile_crate())}


def main(argv):
    if len(argv) != 1:
        raise SystemExit(__doc__)
    for name, data in files().items():
        path = os.path.join(argv[0], name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
        print(path)


if __name__ == "__main__":
    main(sys.argv[1:])
