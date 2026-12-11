"""A Box, or a folder of them, on a web server (Souvenance Design/Librarians.md, pieces 6 and 8): what a reader's
browser, a reference manager, a search engine and a harvester each read from the page. Pure: text in, bytes out, no
clock; `cli.web` and `cli.catalogue` write the files.

- `signposting(box, address, mem)`: the <link> and <meta> elements for a Box's page. Signposting (signposting.org,
  level 1, in HTML) names its persistent address, type, author, license, the file and the records that describe it;
  Highwire <meta> tags are what Google Scholar and Zotero read.
- `citation(box, address)`: the Box as a reader cites it.
- `index(entries, name, address)`, `sitemap`, `oai_static`: a folder of Boxes as a catalogue without a backend: a page
  that lists and searches them, a sitemap, and an OAI-PMH static repository a harvester takes through a gateway."""
import html
import json
import re

from . import record
from .box import ISCED, catalogue

STATIC = "http://www.openarchives.org/OAI/2.0/static-repository"
OAI = "http://www.openarchives.org/OAI/2.0/"
DESCRIBED = (("datacite.xml", "application/vnd.datacite.datacite+xml", "http://datacite.org/schema/kernel-4"),
             ("oai_dc.xml", "application/xml", "http://www.openarchives.org/OAI/2.0/oai_dc/"),
             ("lom.xml", "application/xml", "http://ltsc.ieee.org/xsd/LOM"))


def a(text):
    return html.escape(str(text), quote=True)


def records(box):
    """The catalogue records that go beside a Box's page, by file name. DataCite needs the year the Box was sent."""
    made = {"datacite.xml": record.datacite(box), "oai_dc.xml": record.dublin_core(box), "lom.xml": record.lom(box)}
    return {name: data for name, data in made.items() if data is not None}


def signposting(box, address, mem, described):
    """The head's links and meta for a Box at `address`, with the .mem `mem` and the records `described` beside it."""
    r = {f["field"]: f["value"] for f in record.fields(box)}
    links = [("cite-as", address, None, None), ("type", "https://schema.org/Dataset", None, None),
             ("type", "https://schema.org/AboutPage", None, None)]
    links += [("author", c["orcid"], None, None) for c in r["creators"] or [] if c.get("orcid")]
    if r["license"].get("url"):
        links.append(("license", r["license"]["url"], None, None))
    links.append(("item", mem, "application/zip", None))
    links.append(("describedby", "ro-crate-metadata.json", "application/ld+json", "https://w3id.org/ro/crate/1.3"))
    links += [("describedby", name, kind, profile) for name, kind, profile in DESCRIBED if name in described]
    out = [f'<link rel="{rel}" href="{a(href)}"' + (f' type="{kind}"' if kind else "") + (f' profile="{profile}"' if profile else "") + ">"
           for rel, href, kind, profile in links]
    meta = [("citation_title", r["title"])] + [("citation_author", c["name"]) for c in r["creators"] or []]
    meta += [("citation_publication_date", r["date"].replace("-", "/") if r["date"] else None), ("citation_publisher", r["publisher"]),
             ("citation_language", r["language"]), ("citation_abstract_html_url", address), ("description", r["description"])]
    meta += [("citation_keywords", "; ".join(s["name"] for s in r["subjects"] or []) or None)]
    out += [f'<meta name="{name}" content="{a(value)}">' for name, value in meta if value]
    return "\n".join(out) + "\n"


def citation(box, address):
    """The Box as a reader cites it, in the shape of APA's data sets: Maker (year). Title (version) [Data set]. Where.
    Without a maker the title comes first, as APA puts a work without an author."""
    r = {f["field"]: f["value"] for f in record.fields(box)}
    year = f'({r["year"]})' if r["year"] else "(n.d.)"
    work = r["title"] + (f' (Version {r["version"]})' if r["version"] else "") + " [Data set]"
    who = "; ".join(c["name"] for c in r["creators"] or [])
    return f"{who} {year}. {work}. {address}" if who else f"{work}. {year}. {address}"


def cite_footer(box, address):
    return (f'<footer class="sv-cite"><p>Cite as: {a(citation(box, address))}</p></footer>\n')


def summary(box, slug):
    """What the catalogue page and its search say of one Box."""
    m, said = box.memory, catalogue(box.memory)
    r = {f["field"]: f["value"] for f in record.fields(box)}
    return {"slug": slug, "title": r["title"], "maker": m.get("madeBy") if isinstance(m.get("madeBy"), str) else None,
            "date": r["date"], "summary": said.get("summary"), "language": said.get("language"),
            "subjects": [s["name"] for s in said.get("subjects", [])], "level": [ISCED[n] for n in said.get("level", [])],
            "kind": said.get("kind"), "license": r["license"]["name"], "items": len(box.items)}


def index(entries, name, address):
    """The catalogue's page: every Box with what it says of itself, readable without JavaScript; with it, a search.
    Its head describes the whole as a schema.org DataCatalog for search engines."""
    graph = {"@context": "https://schema.org", "@type": "DataCatalog", "name": name, "url": address,
             "dataset": [{"@type": "Dataset", "name": e["title"], "url": address + e["slug"] + "/",
                          **({"description": e["summary"]} if e["summary"] else {}),
                          **({"creator": {"@type": "Person", "name": e["maker"]}} if e["maker"] else {}),
                          **({"datePublished": e["date"]} if e["date"] else {}),
                          **({"inLanguage": e["language"]} if e["language"] else {}),
                          **({"keywords": e["subjects"]} if e["subjects"] else {}),
                          **({"educationalLevel": e["level"]} if e["level"] else {})} for e in entries]}
    ld = json.dumps(graph, ensure_ascii=False, indent=1).replace("</", "<\\/")
    rows = []
    for e in entries:
        facts = [x for x in (e["maker"], e["date"], e["language"], e["kind"], ", ".join(e["level"]), e["license"],
                             f'{e["items"]} items') if x]
        words = " ".join([e["title"], e["summary"] or "", e["maker"] or "", " ".join(e["subjects"]), " ".join(e["level"])]).lower()
        rows.append(f'<li data-words="{a(words)}"><h2><a href="{a(e["slug"])}/">{a(e["title"])}</a></h2>'
                    + (f'<p>{a(e["summary"])}</p>' if e["summary"] else "")
                    + f'<p class="facts">{a(" · ".join(facts))}</p>'
                    + (f'<p class="facts">{a(", ".join(e["subjects"]))}</p>' if e["subjects"] else "") + "</li>")
    return (f'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'self'; style-src 'self'">
<title>{a(name)}</title>
<link rel="stylesheet" href="catalogue.css">
<link rel="alternate" type="application/json" href="catalogue.json">
<script type="application/ld+json">
{ld}
</script>
</head>
<body>
<main>
<h1>{a(name)}</h1>
<p class="facts">{len(entries)} Boxes · each opens in the browser, and can be taken away as a .mem</p>
<label class="search" hidden>Search <input type="search" id="q" autocomplete="off"></label>
<ol id="boxes">
{chr(10).join(rows)}
</ol>
</main>
<script src="catalogue.js"></script>
</body>
</html>
''').encode("utf-8")


SCRIPT = b"""// The catalogue's search: hides the Boxes whose words do not hold every word typed. The list reads without it.
(function () {
  var q = document.getElementById('q'), label = document.querySelector('.search');
  if (!q) return;
  label.hidden = false;
  q.addEventListener('input', function () {
    var words = q.value.toLowerCase().split(/\\s+/).filter(Boolean);
    document.querySelectorAll('#boxes > li').forEach(function (li) {
      var have = li.getAttribute('data-words');
      li.hidden = !words.every(function (w) { return have.indexOf(w) >= 0; });
    });
  });
})();
"""

STYLE = b"""body { margin: 0; background: #fbfaf7; color: #1d1d1b; font: 17px/1.5 Charter, Georgia, serif; }
main { max-width: 48rem; margin: 0 auto; padding: 2rem 1.25rem 4rem; }
a { color: #d0346b; } ol { list-style: none; padding: 0; } li { border-top: 1px solid #e3e0d8; padding: .75rem 0; }
h2 { font-size: 1.2rem; margin: 0 0 .25rem; } .facts { color: #6f6d66; font: 14px system-ui, sans-serif; margin: .2rem 0; }
.search { display: block; font: 15px system-ui, sans-serif; margin: 1rem 0; } .search input { width: 100%; font: inherit; padding: .4rem; }
@media (prefers-color-scheme: dark) { body { background: #17171a; color: #ebe8e1; } li { border-color: #2d2d33; } }
"""


def sitemap(address, slugs):
    urls = [address] + [address + s + "/" for s in slugs]
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + "".join(f"  <url><loc>{a(u)}</loc></url>\n" for u in urls) + "</urlset>\n").encode("utf-8")


def oai_static(boxes, name, address, email, gateway=None):
    """An OAI-PMH static repository (openarchives.org, "Specification for an OAI Static Repository"): the Dublin Core
    record of every Box in one file. A harvester reaches it through a static repository gateway, which the library
    names. Each record's identifier is the Box's id; its datestamp the day it was sent. The spec asks baseURL to be the
    gateway's address, a slash, and the file's address without http(s)://: without a gateway, the file's own."""
    base = (gateway.rstrip("/") + "/" + re.sub(r"^https?://", "", address) if gateway else address) + "oai.xml"
    days = [d for d in ({x["field"]: x["value"] for x in record.fields(b)}["date"] for b, _ in boxes) if d]
    earliest = min(days) if days else "2026-01-01"
    out = [f'<?xml version="1.0" encoding="UTF-8"?>',
           f'<Repository xmlns="{STATIC}" xmlns:oai="{OAI}" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
           f'xsi:schemaLocation="{STATIC} http://www.openarchives.org/OAI/2.0/static-repository.xsd">',
           "  <Identify>", f"    <oai:repositoryName>{a(name)}</oai:repositoryName>",
           f"    <oai:baseURL>{a(base)}</oai:baseURL>", "    <oai:protocolVersion>2.0</oai:protocolVersion>",
           f"    <oai:adminEmail>{a(email)}</oai:adminEmail>", f"    <oai:earliestDatestamp>{earliest}</oai:earliestDatestamp>",
           "    <oai:deletedRecord>no</oai:deletedRecord>", "    <oai:granularity>YYYY-MM-DD</oai:granularity>", "  </Identify>",
           "  <ListMetadataFormats>", "    <oai:metadataFormat>", "      <oai:metadataPrefix>oai_dc</oai:metadataPrefix>",
           "      <oai:schema>http://www.openarchives.org/OAI/2.0/oai_dc.xsd</oai:schema>",
           "      <oai:metadataNamespace>http://www.openarchives.org/OAI/2.0/oai_dc/</oai:metadataNamespace>",
           "    </oai:metadataFormat>", "  </ListMetadataFormats>", '  <ListRecords metadataPrefix="oai_dc">']
    for box, slug in boxes:
        f = {x["field"]: x["value"] for x in record.fields(box)}
        dc = record.dublin_core(box).decode("utf-8").split("\n", 1)[1].rstrip("\n")
        # Where the Box is on the web, as the record's first identifier a harvester can follow.
        dc = dc.replace("\n</oai_dc:dc>", f"\n  <dc:identifier>{a(address + slug)}/</dc:identifier>\n</oai_dc:dc>")
        out += ["    <oai:record>", "      <oai:header>",
                f"        <oai:identifier>{a(f['identifier'] or address + slug + '/')}</oai:identifier>",
                f"        <oai:datestamp>{f['date'] or earliest}</oai:datestamp>", "      </oai:header>", "      <oai:metadata>"]
        out += ["        " + line for line in dc.split("\n")]
        out += ["      </oai:metadata>", "    </oai:record>"]
    out += ["  </ListRecords>", "</Repository>"]
    return ("\n".join(out) + "\n").encode("utf-8")


def slug(name, taken):
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "box"
    out, n = base, 2
    while out in taken:
        out, n = f"{base}-{n}", n + 1
    taken.add(out)
    return out
