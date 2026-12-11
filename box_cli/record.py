"""A catalogue record from a Box (Souvenance Design/Librarians.md, piece 3): what a repository's form asks, each field
with the part of the Box it came from, and that record as DataCite XML and as Dublin Core for OAI-PMH. Pure and
deterministic, as the exports: no clock, no environment, no file but through the Box. What the Box does not say is an
empty field, never a guess."""
import re

from .box import ISCED, catalogue, types, uid
from .jsonld import ISCED_2011, LICENSES, SPDX, address_of, link_url, urn

DATACITE = "http://datacite.org/schema/kernel-4"
DATACITE_XSD = "https://schema.datacite.org/meta/kernel-4.6/metadata.xsd"     # the lowest kernel in use that says all of it
OAI_DC = "http://www.openarchives.org/OAI/2.0/oai_dc/"
# DataCite's standard values for what is not known (its documentation, appendix 3): a mandatory property is never left out.
TO_BE_ASSIGNED, UNKNOWN = ":tba", ":unkn"
DOI = r"10\.\d{4,9}/\S+"


def fields(box, doi=None):
    """The record as a list of {"field", "value", "from"}, in a form's order. `value` is None where the Box does not
    say it; `from` then names where it would be said."""
    memory, said = box.memory, catalogue(box.memory)
    sent = re.match(r"(\d{4})-\d{2}-\d{2}", str(memory.get("exportedAt") or ""))
    found = []

    def field(name, value, source):
        found.append({"field": name, "value": value or None, "from": source})

    field("doi", doi, "--doi: the repository gives it")
    field("title", memory.get("name") or box.root_name,
          'memory.json "name"' if memory.get("name") else "the Box folder's name")
    maker = memory.get("madeBy") if isinstance(memory.get("madeBy"), str) else None
    creator = {"name": maker} if maker else None
    if creator:
        # Their ORCID iD and their organisation's ROR ID as the Box writes them, a URL each (Format.md §10): their word.
        if str(memory.get("orcid") or "").startswith("https://orcid.org/"):
            creator["orcid"] = memory["orcid"]
        if isinstance(memory.get("affiliation"), str) and memory["affiliation"]:
            creator["affiliation"] = memory["affiliation"]
            if str(memory.get("ror") or "").startswith("https://ror.org/"):
                creator["ror"] = memory["ror"]
    field("creators", [creator] if creator else None, 'memory.json "madeBy", "orcid", "affiliation", "ror"')
    # Whoever sends a Box out publishes it, as in the crate (Bas, 2026-11-26).
    field("publisher", maker, 'memory.json "madeBy": who sends a Box out publishes it')
    field("year", sent.group(1) if sent else None, 'memory.json "exportedAt"')
    field("date", sent.group() if sent else None, 'memory.json "exportedAt"')
    field("type", "Dataset", "every Box, as its RO-Crate says")
    field("kind", said.get("kind"), 'memory.json "kind"')
    field("description", said.get("summary"), 'memory.json "summary"')
    field("subjects", said.get("subjects"), 'memory.json "subjects"')
    field("language", said.get("language"), 'memory.json "language"')
    field("level", [{"code": n, "name": ISCED[n]} for n in said.get("level", [])], 'memory.json "level", ISCED 2011')
    field("audience", said.get("audience"), 'memory.json "audience"')
    field("version", sent.group() if sent else None, 'memory.json "exportedAt": the day the Box was sent')
    license = memory.get("license")
    if re.match(r"https?://\S+$", str(license)):
        terms = {"name": LICENSES.get(license, (license,))[0], "url": license}
        if license in SPDX:
            terms["spdx"] = SPDX[license]
        field("license", terms, 'memory.json "license"')
    elif isinstance(license, str) and license.strip():
        field("license", {"name": license.strip()}, 'memory.json "license"')
    else:
        # No license is all rights reserved (Format.md §2): a record says its terms.
        field("license", {"name": "All rights reserved"}, 'no "license" in memory.json (Format.md §2)')
    # What the Box rests on, as the crate's citation, here only what has an address a catalogue can follow.
    sources = {uid(r["to"]) for r in box.relations if r.get("to") and "cites" in types(r)} \
        | {uid(r["from"]) for r in box.relations if "is_source_for" in types(r)}
    references = []
    for i in sorted(sources):
        item = box.items.get(i)
        url = link_url(box, item) if item and item["meta"]["type"] == "link" else None
        if isinstance(url, str) and re.fullmatch(r"https?://[^\s<>\"]+", url) and not any(r["url"] == url for r in references):
            references.append({"title": item["meta"]["title"], "url": url})
    field("references", references, "the link items that are cited or are a source")
    field("identifier", urn(memory["id"]) if memory.get("id") else None, 'memory.json "id"')
    field("address", address_of(memory.get("address")), 'memory.json "address"')
    return found


def x(text):
    """Text for XML: what XML 1.0 does not allow is left out, what it reads as markup is escaped. A Box is data."""
    text = re.sub("[^\t\n\r\x20-퟿-�\U00010000-\U0010ffff]", "", str(text))
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def element(name, text, **attributes):
    said = "".join(f' {key}="{x(value)}"' for key, value in attributes.items() if value)
    return f"<{name}{said}>{x(text)}</{name}>"


def datacite(box, doi=None):
    """The record as DataCite XML (kernel 4). Its mandatory properties are always there: a DOI not yet given is
    ":tba", a maker the Box does not name ":unkn", DataCite's own words for these. A Box that was never sent has no
    year, and no record: None."""
    r = {f["field"]: f["value"] for f in fields(box, doi)}
    if not r["year"]:
        return None
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             f'<resource xmlns="{DATACITE}" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
             f'xsi:schemaLocation="{DATACITE} {DATACITE_XSD}">',
             "  " + element("identifier", r["doi"] or TO_BE_ASSIGNED, identifierType="DOI"),
             "  <creators>"]
    for creator in r["creators"] or [{"name": UNKNOWN}]:
        lines += ["    <creator>", "      " + element("creatorName", creator["name"])]
        if creator.get("orcid"):
            lines.append("      " + element("nameIdentifier", creator["orcid"], nameIdentifierScheme="ORCID", schemeURI="https://orcid.org"))
        if creator.get("affiliation"):
            lines.append("      " + element("affiliation", creator["affiliation"], affiliationIdentifier=creator.get("ror"),
                                            affiliationIdentifierScheme="ROR" if creator.get("ror") else None,
                                            schemeURI="https://ror.org" if creator.get("ror") else None))
        lines.append("    </creator>")
    lines += ["  </creators>", "  <titles>", "    " + element("title", r["title"]), "  </titles>",
              "  " + element("publisher", r["publisher"] or UNKNOWN),
              "  " + element("publicationYear", r["year"]),
              # What kind of Box it is, in its author's word, beside the general type every Box has.
              "  " + element("resourceType", r["kind"] or "Souvenance Box", resourceTypeGeneral=r["type"])]
    subjects = [element("subject", s["name"], valueURI=s.get("iri")) for s in r["subjects"] or []]
    # DataCite has no property for the stage of education: a subject from ISCED 2011, its level as the code.
    subjects += [element("subject", level["name"], subjectScheme="ISCED 2011", schemeURI=ISCED_2011,
                         classificationCode=str(level["code"])) for level in r["level"] or []]
    related = [element("relatedIdentifier", ref["url"], relatedIdentifierType="URL", relationType="References")
               for ref in r["references"] or []]
    other = [element("alternateIdentifier", value, alternateIdentifierType=kind)
             for value, kind in ((r["identifier"], "UUID"), (r["address"], "URL")) if value]
    terms = r["license"]
    rights = [element("rights", terms["name"], rightsURI=terms.get("url"), rightsIdentifier=terms.get("spdx"),
                      rightsIdentifierScheme="SPDX" if terms.get("spdx") else None,
                      schemeURI="https://spdx.org/licenses/" if terms.get("spdx") else None)]

    def group(name, members):
        return ([f"  <{name}>"] + ["    " + m for m in members] + [f"  </{name}>"]) if members else []

    lines += group("subjects", subjects)
    lines += group("dates", [element("date", r["date"], dateType="Issued")])
    lines += ["  " + element("language", r["language"])] if r["language"] else []
    lines += group("alternateIdentifiers", other) + group("relatedIdentifiers", related)
    lines += ["  " + element("version", r["version"])]
    lines += group("rightsList", rights)
    lines += group("descriptions", [element("description", r["description"], descriptionType="Abstract")] if r["description"] else [])
    return ("\n".join(lines + ["</resource>"]) + "\n").encode("utf-8")


def dublin_core(box, doi=None):
    """The record in Dublin Core's fifteen elements, as a repository gives it over OAI-PMH (`oai_dc`). It has no
    element for the audience or the stage of education: those stay in the fuller records."""
    r = {f["field"]: f["value"] for f in fields(box, doi)}
    terms = r["license"]
    said = [("title", r["title"])] + [("creator", c["name"]) for c in r["creators"] or []]
    said += [("subject", s["name"]) for s in r["subjects"] or []]
    said += [("description", r["description"]), ("publisher", r["publisher"]), ("date", r["date"]),
             ("type", r["type"]), ("type", r["kind"]),
             ("identifier", "https://doi.org/" + r["doi"] if r["doi"] else None),
             ("identifier", r["identifier"]), ("identifier", r["address"]), ("language", r["language"])]
    said += [("relation", ref["url"]) for ref in r["references"] or []]
    said += [("rights", terms["name"]), ("rights", terms.get("url"))]
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             f'<oai_dc:dc xmlns:oai_dc="{OAI_DC}" xmlns:dc="http://purl.org/dc/elements/1.1/" '
             'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
             f'xsi:schemaLocation="{OAI_DC} http://www.openarchives.org/OAI/2.0/oai_dc.xsd">']
    lines += ["  " + element("dc:" + name, value) for name, value in said if value]
    return ("\n".join(lines + ["</oai_dc:dc>"]) + "\n").encode("utf-8")


FORMS = {"datacite": datacite, "dc": dublin_core}
