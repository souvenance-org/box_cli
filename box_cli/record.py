"""A catalogue record from a Box (Souvenance Design/Librarians.md, piece 3): what a repository's form asks, each field
with the part of the Box it came from, and that record as DataCite XML, as Dublin Core for OAI-PMH, as IEEE LOM and
as the draft InvenioRDM's interface takes (Zenodo). Pure and
deterministic, as the exports: no clock, no environment, no file but through the Box. What the Box does not say is an
empty field, never a guess."""
import json
import re

from .box import ISCED, catalogue, types, uid
from .jsonld import ISCED_2011, LICENSES, SPDX, address_of, link_url, urn

DATACITE = "http://datacite.org/schema/kernel-4"
DATACITE_XSD = "https://schema.datacite.org/meta/kernel-4.6/metadata.xsd"     # the lowest kernel in use that says all of it
OAI_DC = "http://www.openarchives.org/OAI/2.0/oai_dc/"
LOM = "http://ltsc.ieee.org/xsd/LOM"
# Whether a license leaves restrictions on use, where that is known: LOM asks yes or no.
RESTRICTS = {"CC-BY-4.0": "yes", "CC-BY-SA-4.0": "yes", "CC-BY-NC-4.0": "yes", "CC-BY-NC-SA-4.0": "yes", "CC0-1.0": "no"}
# DataCite's standard values for what is not known (its documentation, appendix 3): a mandatory property is never left out.
TO_BE_ASSIGNED, UNKNOWN = ":tba", ":unkn"
DOI = r"10\.\d{4,9}/\S+"
# A language's two-letter code to the three-letter one InvenioRDM names it by: from its own list of languages
# (invenio-rdm-records, fixtures/data/vocabularies/languages.yaml, the entries with an alpha_2).
ISO_639_3 = dict(pair.split(":") for pair in (
    "aa:aar ab:abk ae:ave af:afr ak:aka am:amh an:arg ar:ara as:asm av:ava ay:aym az:aze ba:bak be:bel bg:bul bi:bis "
    "bm:bam bn:ben bo:bod br:bre bs:bos ca:cat ce:che ch:cha co:cos cr:cre cs:ces cu:chu cv:chv cy:cym da:dan de:deu "
    "dv:div dz:dzo ee:ewe el:ell en:eng eo:epo es:spa et:est eu:eus fa:fas ff:ful fi:fin fj:fij fo:fao fr:fra fy:fry "
    "ga:gle gd:gla gl:glg gn:grn gu:guj gv:glv ha:hau he:heb hi:hin ho:hmo hr:hrv ht:hat hu:hun hy:hye hz:her ia:ina "
    "id:ind ie:ile ig:ibo ii:iii ik:ipk io:ido is:isl it:ita iu:iku ja:jpn jv:jav ka:kat kg:kon ki:kik kj:kua kk:kaz "
    "kl:kal km:khm kn:kan ko:kor kr:kau ks:kas ku:kur kv:kom kw:cor ky:kir la:lat lb:ltz lg:lug li:lim ln:lin lo:lao "
    "lt:lit lu:lub lv:lav mg:mlg mh:mah mi:mri mk:mkd ml:mal mn:mon mr:mar ms:msa mt:mlt my:mya na:nau nb:nob nd:nde "
    "ne:nep ng:ndo nl:nld nn:nno no:nor nr:nbl nv:nav ny:nya oc:oci oj:oji om:orm or:ori os:oss pa:pan pi:pli pl:pol "
    "ps:pus pt:por qu:que rm:roh rn:run ro:ron ru:rus rw:kin sa:san sc:srd sd:snd se:sme sg:sag sh:hbs si:sin sk:slk "
    "sl:slv sm:smo sn:sna so:som sq:sqi sr:srp ss:ssw st:sot su:sun sv:swe sw:swa ta:tam te:tel tg:tgk th:tha ti:tir "
    "tk:tuk tl:tgl tn:tsn to:ton tr:tur ts:tso tt:tat tw:twi ty:tah ug:uig uk:ukr ur:urd uz:uzb ve:ven vi:vie vo:vol "
    "wa:wln wo:wol xh:xho yi:yid yo:yor za:zha zh:zho zu:zul ").split())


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


def clean(text):
    """Text without what XML 1.0 does not allow (control characters, half pairs): no record carries those."""
    return re.sub("[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]", "", str(text))


def x(text):
    """Text for XML: cleaned, and what XML reads as markup escaped. A Box is data."""
    return clean(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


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


def lom(box, doi=None):
    """The record as IEEE LOM (1484.12.1, in the XML of 1484.12.3), the scheme the national profiles for learning
    material build on. Text in the author's words is marked with the Box's language, when it says one. The stage of
    education is a classification, ISCED 2011. LOM's own lists have no word for the Box's kind or for its audience,
    and none is chosen for them: both are left out, as are the lists the Box says nothing for (context, age range)."""
    r = {f["field"]: f["value"] for f in fields(box, doi)}
    own = r["language"]

    def string(text, language):
        return element("string", text, language=language)

    def vocabulary(name, value):
        return [f"<{name}>", "  <source>LOMv1.0</source>", "  " + element("value", value), f"</{name}>"]

    def identifier(catalog, entry):
        return ["<identifier>", "  " + element("catalog", catalog), "  " + element("entry", entry), "</identifier>"]

    def inside(name, lines):
        return ([f"<{name}>"] + ["  " + line for line in lines] + [f"</{name}>"]) if lines else []

    general = identifier("URI", r["identifier"]) if r["identifier"] else []
    general += identifier("DOI", r["doi"]) if r["doi"] else []
    general += inside("title", [string(r["title"], own)])
    general += [element("language", own)] if own else []
    general += inside("description", [string(r["description"], own)]) if r["description"] else []
    for subject in r["subjects"] or []:
        general += inside("keyword", [string(subject["name"], own)])
    life = inside("version", [string(r["version"], "x-none")]) if r["version"] else []
    for creator in r["creators"] or []:
        # A vCard, as LOM asks. It wants the name in parts: the name whole, as written, as in the draft for InvenioRDM.
        escaped = lambda text: clean(text).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")
        card = ["BEGIN:VCARD", "VERSION:3.0", f'N:{escaped(creator["name"])};;;;', f'FN:{escaped(creator["name"])}']
        card += [f'ORG:{escaped(creator["affiliation"])}'] if creator.get("affiliation") else []
        card += [f'URL:{creator["orcid"]}'] if creator.get("orcid") else []
        entity = element("entity", "\n".join(card + ["END:VCARD"]))
        # Who sends a Box out made it and publishes it (6.6): the same card in both roles.
        for role in ("author", "publisher"):
            life += inside("contribute", vocabulary("role", role) + [entity]
                           + (inside("date", [element("dateTime", r["date"])]) if r["date"] else []))
    terms = r["license"]
    rights = vocabulary("copyrightAndOtherRestrictions", RESTRICTS[terms["spdx"]]) if terms.get("spdx") in RESTRICTS \
        else vocabulary("copyrightAndOtherRestrictions", "yes") if terms["name"] == "All rights reserved" and not terms.get("url") else []
    # The license by its address, which a harvester reads; without one, by its name.
    rights += inside("description", [string(terms["url"], "x-none") if terms.get("url")
                                     else string(terms["name"], "en" if terms["name"] == "All rights reserved" else own)])
    body = inside("general", general) + inside("lifeCycle", life)
    body += inside("metaMetadata", [element("metadataSchema", "LOMv1.0")])
    body += inside("technical", [element("location", r["address"])]) if r["address"] else []
    body += inside("rights", rights)
    for ref in r["references"] or []:
        body += inside("relation", vocabulary("kind", "references")
                       + inside("resource", identifier("URI", ref["url"]) + inside("description", [string(ref["title"], own)])))
    if r["level"]:
        paths = []
        for level in r["level"]:
            paths += inside("taxonPath", inside("source", [string("ISCED 2011", "x-none")])
                            + inside("taxon", [element("id", level["code"])] + inside("entry", [string(level["name"], "en")])))
        body += inside("classification", vocabulary("purpose", "educational level") + paths)
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             f'<lom xmlns="{LOM}" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
             f'xsi:schemaLocation="{LOM} http://ltsc.ieee.org/xsd/lomv1.0/lom.xsd">']
    return ("\n".join(lines + ["  " + line for line in body] + ["</lom>"]) + "\n").encode("utf-8")


def inveniordm(box, doi=None):
    """The record as InvenioRDM's interface takes a draft (Zenodo and other repositories built on it): the body of
    `POST /api/records`, and what `rocrate-inveniordm -d` reads. What the Box does not say is left out, for the
    librarian to fill in the form: a draft is kept with its gaps, and is not published with them. The DOI is the
    repository's own and not sent. A Box that was never sent has no date, and no record: None."""
    def cleaned(value):
        return clean(value) if isinstance(value, str) else [cleaned(v) for v in value] if isinstance(value, list) \
            else {k: cleaned(v) for k, v in value.items()} if isinstance(value, dict) else value

    r = {f["field"]: cleaned(f["value"]) for f in fields(box, doi)}
    if not r["date"]:
        return None
    metadata = {"resource_type": {"id": "dataset"}, "title": r["title"], "publication_date": r["date"]}
    creators = []
    for creator in r["creators"] or []:
        # A person, as the crate says. InvenioRDM asks a person's family name and shows it as the name when no given
        # name is beside it: the name whole, as written, not split by guessing.
        person = {"type": "personal", "family_name": creator["name"]}
        if creator.get("orcid"):
            person["identifiers"] = [{"scheme": "orcid", "identifier": creator["orcid"][len("https://orcid.org/"):]}]
        made = {"person_or_org": person}
        if creator.get("affiliation"):
            # InvenioRDM names an organisation by the last part of its ROR ID.
            made["affiliations"] = [{**({"id": creator["ror"][len("https://ror.org/"):]} if creator.get("ror") else {}),
                                     "name": creator["affiliation"]}]
        creators.append(made)
    if creators:
        metadata["creators"] = creators
    if r["publisher"]:
        metadata["publisher"] = r["publisher"]
    if r["description"]:
        # InvenioRDM reads a description as HTML: the summary is text, and stays text.
        metadata["description"] = r["description"].replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    # Free keywords: InvenioRDM takes an address only for a subject of a vocabulary it holds. The stages of education
    # by their ISCED names, as in the DataCite record.
    subjects = [{"subject": s["name"]} for s in r["subjects"] or []] + [{"subject": level["name"]} for level in r["level"] or []]
    if subjects:
        metadata["subjects"] = subjects
    first = (r["language"] or "").split("-")[0].lower()
    language = ISO_639_3.get(first) or (first if first in ISO_639_3.values() else None)
    if language:
        metadata["languages"] = [{"id": language}]
    other = [{"identifier": value, "scheme": scheme} for value, scheme in ((r["identifier"], "urn"), (r["address"], "url")) if value]
    if other:
        metadata["identifiers"] = other
    if r["references"]:
        metadata["related_identifiers"] = [{"identifier": ref["url"], "scheme": "url", "relation_type": {"id": "references"}}
                                           for ref in r["references"]]
    metadata["version"] = r["version"]
    terms = r["license"]
    # A license InvenioRDM knows goes by its id, the SPDX identifier in small letters; another by its name and address.
    metadata["rights"] = [{"id": terms["spdx"].lower()} if terms.get("spdx")
                          else {"title": {"en": terms["name"]}, **({"link": terms["url"]} if terms.get("url") else {})}]
    record = {"access": {"record": "public", "files": "public"}, "files": {"enabled": True}, "metadata": metadata}
    return (json.dumps(record, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


FORMS = {"datacite": datacite, "dc": dublin_core, "inveniordm": inveniordm, "lom": lom}
