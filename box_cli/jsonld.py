"""A Box as RO-Crate JSON-LD: the mapping of plan 6.3. Pure: the same Box always gives the same bytes."""
import json
import plistlib
import re

from . import __version__, classify
from .classify import QUANTIFIERS, quantifier
from .box import ISCED, catalogue, READS, STUBS, place as place_of, plain, reads, several, types, uid

NS = "https://w3id.org/souvenance/ns#"
RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
OWL = "http://www.w3.org/2002/07/owl#"
CRATE = "https://w3id.org/ro/crate/1.3"
# What a crate that is a Souvenance Box conforms to, beside RO-Crate (its rules, later its SHACL shapes).
PROFILE, PROFILE_VERSION = "https://w3id.org/souvenance/profile/1.0", "1.0"
XSD = "http://www.w3.org/2001/XMLSchema#"
# The licenses the app offers (its BoxLicense.choices), by URL: their names, as RO-Crate describes a license entity.
LICENSES = {
    "https://creativecommons.org/licenses/by/4.0/": ("Creative Commons Attribution 4.0 International", "CC BY 4.0"),
    "https://creativecommons.org/licenses/by-sa/4.0/": ("Creative Commons Attribution-ShareAlike 4.0 International", "CC BY-SA 4.0"),
    "https://creativecommons.org/licenses/by-nc/4.0/": ("Creative Commons Attribution-NonCommercial 4.0 International", "CC BY-NC 4.0"),
    "https://creativecommons.org/licenses/by-nc-sa/4.0/": ("Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International", "CC BY-NC-SA 4.0"),
    "https://creativecommons.org/publicdomain/zero/1.0/": ("CC0 1.0 Universal", "CC0 1.0: no rights reserved"),
    "https://creativecommons.org/publicdomain/mark/1.0/": ("Public Domain Mark 1.0", "Free of known copyright restrictions"),
}
# A license's SPDX identifier, as its page at spdx.org: what a repository takes a license by.
SPDX = {"https://creativecommons.org/licenses/by/4.0/": "CC-BY-4.0", "https://creativecommons.org/licenses/by-sa/4.0/": "CC-BY-SA-4.0",
        "https://creativecommons.org/licenses/by-nc/4.0/": "CC-BY-NC-4.0", "https://creativecommons.org/licenses/by-nc-sa/4.0/": "CC-BY-NC-SA-4.0",
        "https://creativecommons.org/publicdomain/zero/1.0/": "CC0-1.0"}
ISCED_2011 = "https://uis.unesco.org/sites/default/files/documents/international-standard-classification-of-education-isced-2011-en.pdf"

# Standard terms the crate points to, described in it as RO-Crate asks: a namespace's terms are properties, XML Schema's
# are datatypes. An IRI elsewhere (a Wikidata item) is left to its own site.
# Each with its schema.org type too, as RO-Crate wants one on every entity.
DATATYPE, PROPERTY = ["rdfs:Datatype", "DataType"], ["rdf:Property", "Property"]
TERM_KINDS = [("http://www.w3.org/2001/XMLSchema#", DATATYPE), ("http://www.w3.org/1999/02/22-rdf-syntax-ns#", PROPERTY),
              ("http://www.w3.org/2000/01/rdf-schema#", PROPERTY), ("http://schema.org/", PROPERTY),
              ("http://purl.org/dc/terms/", PROPERTY), ("http://xmlns.com/foaf/0.1/", PROPERTY)]

# The vocabulary, one table: context.jsonld and the definitions in every export are this, and tests say so.
# Each meaning is as vocabulary.md words it.
OWN = {
    "contentDigest": "A digest of the Box files the export was made from, so a tool can tell when the export is out of date.",
    "itemType": "The item's type exactly as the Box stores it",
    "edgeType": "The relation's type or types exactly as the Box stores them",
    "emoji": "The emoji shown with the word.",
    "required": "Every member of the domain class must have a value.",
    "preset": "The value a new member starts with.",
    "many": "A member may have several values.",
    "choices": "The values a member may choose from, in the order offered.",
    "quantifier": "How the relation holds for every member of its from class, exactly as the Box stores it",
    "quantifierCount": "The number of an atLeast, atMost or exactly quantifier.",
    "related": "is related to",
    "atPlace": "is at (a place)",
    "atEvent": "is part of (an event)",
    "containsPerson": "shows (a person)",
    "withPerson": "with (a person)",
    "isSourceFor": "is a source for",
    "parentOf": "is a parent of",
}
# Built-in words that read the same from either end (Format.md §6), as the app's OWL export says too.
SYMMETRIC = {"related", "withPerson"}
# How a built-in word stands to a standard one, so a tool that knows only the standard still reads it (Bas, 2026-11-26).
STANDARD = {"related": ("rdfs:subPropertyOf", "http://purl.org/dc/terms/relation"),
            "containsPerson": ("rdfs:subPropertyOf", "http://xmlns.com/foaf/0.1/depicts"),
            "atPlace": ("rdfs:subPropertyOf", "http://schema.org/contentLocation"),
            "isSourceFor": ("owl:inverseOf", "http://schema.org/isBasedOn")}
# A relation row's characteristics (Format.md §9) and the OWL kind of property each makes it.
CHARACTERISTIC = {"symmetric": "owl:SymmetricProperty", "transitive": "owl:TransitiveProperty", "functional": "owl:FunctionalProperty"}
# A value property's kind as an XML Schema type, as the app's OWL export writes it; a date is a day only when every value is.
VALUE_TYPE = {"text": "string", "integer": "integer", "number": "decimal", "yes_no": "boolean", "link": "anyURI", "choice": "string",
              "decimal": "decimal", "money": "decimal", "time": "time", "duration": "duration", "network": "string"}
CONTEXT = {**{term: NS + term for term in OWN},
           "from": RDF + "subject", "word": RDF + "predicate", "to": RDF + "object", "uuid": "urn:uuid:", "owl": OWL, "xsd": XSD}

# sourceApp → the app's Wikidata item, so the name still says which app in decades. Only Apple's apps the value
# can name; "Files" is left out, as the core also writes it for any file found without a sidecar (Indexer).
WIKIDATA = {"Photos": ["Q19788937"], "Finder": ["Q910951"], "Voice Memos": ["Q70810932"], "Calendar": ["Q306184"],
            "Contacts": ["Q621217", "Q69949224"], "Maps": ["Q70050414"], "Notes": ["Q4653740"], "Numbers": ["Q1056778"],
            "Safari": ["Q35773"], "Camera": ["Q131278445"], "Shortcuts": ["Q30602204"]}
# sourceApp values that name no app: made by hand (the default), or shared in from an app the share sheet does not name.
NO_APP = {"Manual": "Made by hand", "Shared": "Shared in from another app"}

SCHEMA_TYPE = {"class": "DefinedTerm", "note": "NoteDigitalDocument", "link": "WebPage", "person": "Person", "event": "Event",
               "place": "Place", "image": "ImageObject", "data": "SpreadsheetDigitalDocument"}
# Relation type → (the key on the item, the word's full IRI).
BUILT_IN = {"instance_of": ("@type", RDF + "type"),
            "subclass_of": ("rdfs:subClassOf", "http://www.w3.org/2000/01/rdf-schema#subClassOf"),
            "cites": ("citation", "http://schema.org/citation"),
            **{t: (term, NS + term) for t, term in [
                ("related", "related"), ("at_place", "atPlace"), ("at_event", "atEvent"),
                ("contains_person", "containsPerson"), ("with_person", "withPerson"),
                ("is_source_for", "isSourceFor"), ("parent_of", "parentOf")]}}
MEDIA = {"md": "text/markdown", "markdown": "text/markdown", "txt": "text/plain", "rtf": "application/rtf",
         "vcf": "text/vcard", "ics": "text/calendar", "csv": "text/csv", "tsv": "text/tab-separated-values",
         "json": "application/json", "jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png",
         "heic": "image/heic", "gif": "image/gif", "pdf": "application/pdf", "m4a": "audio/mp4",
         "html": "text/html", "webloc": "application/x-apple-plist"}


def urn(value):
    return "urn:uuid:" + str(value).lower()


def address_of(text):
    """A Box's web address as its names start (Format.md §10): http or https, without query or fragment, ending in a
    slash as the folder it is. None for anything else."""
    if isinstance(text, str) and re.fullmatch(r'https?://[^\s/?#<>"{}|\\^`][^\s?#<>"{}|\\^`]*', text):
        return text.rstrip("/") + "/"


def renamed(value, names):
    """The graph with its names replaced where a name stands, in @id and @type; a value that looks like one stays."""
    if isinstance(value, list):
        return [renamed(v, names) for v in value]
    if not isinstance(value, dict):
        return value
    def name(v):
        return names.get(v, v) if isinstance(v, str) else renamed(v, names)
    return {k: ([name(x) for x in v] if isinstance(v, list) else name(v)) if k in ("@id", "@type") else renamed(v, names)
            for k, v in value.items()}


def key_of(value):
    """An id as a JSON-LD key: RO-Crate allows only terms and compact IRIs there, so uuid: and not urn:uuid:."""
    return "uuid:" + str(value).lower()


def ref(value):
    return {"@id": value}


def file_id(path):
    """A path as a relative IRI: a space and what would end the path are escaped, other letters stay."""
    return re.sub(r'[ %#?"<>\\^`{|}\[\]]', lambda m: "%%%02X" % ord(m.group()), path)


def add(entity, key, value):
    """A property with one value is written without an array."""
    if value is None or value == "" or value == []:
        return
    if key not in entity:
        entity[key] = value
    else:
        had = entity[key] if isinstance(entity[key], list) else [entity[key]]
        entity[key] = had + [v for v in (value if isinstance(value, list) else [value]) if v not in had]


def one(values):
    return values[0] if len(values) == 1 else values


def ics_dates(text):
    """DTSTART and DTEND of the first event as ISO 8601; a time without a zone stays without one. Only inside VEVENT: a
    calendar file's time zones come first and have DTSTART lines of their own (when summer time began)."""
    event = re.search(r"BEGIN:VEVENT(.*?)END:VEVENT", text, re.S)
    text = event.group(1) if event else text
    found = {}
    for key, day, time, zone in re.findall(r"^(DTSTART|DTEND)[^:\r\n]*:(\d{8})(?:T(\d{6})(Z?))?", text, re.M):
        iso = f"{day[:4]}-{day[4:6]}-{day[6:]}"
        if time:
            iso += f"T{time[:2]}:{time[2:4]}:{time[4:]}{zone}"
        found.setdefault(key, iso)
    return found.get("DTSTART"), found.get("DTEND")


def link_url(box, item):
    """The address of a link: the sidecar's, else the .webloc's, else the URL the file holds (Format.md §3)."""
    url = item["meta"].get("originalURL")
    if url or item["meta"]["type"] != "link":
        return url
    try:
        data = box.read(item["path"])
        if item["path"].endswith(".webloc"):
            return plistlib.loads(data).get("URL")
        text = data.decode("utf-8").strip()
        return text if re.match(r"https?://\S+$", text) else None
    except Exception:
        return None


def first_paragraph(markdown):
    for block in re.split(r"\n\s*\n", markdown):
        if block.strip() and not block.lstrip().startswith("#"):
            return " ".join(block.split())


def reading(box, relation, iri):
    """How the relation's word reads from its start: the row's label, else the built-in word as the page reads it."""
    row = box.row_of(relation)
    if row:
        return row.get("label")
    return reads(relation)


def word_key(box, relation):
    """(the key of the plain triple, the word's full IRI), in the order of plan 6.3."""
    kind = relation.get("type") or (types(relation) or ["related"])[0]
    if kind in ("instance_of", "subclass_of", "cites"):
        return BUILT_IN[kind]
    if box.row_of(relation):
        return key_of(relation["relation"]), urn(relation["relation"])
    return BUILT_IN.get(kind, BUILT_IN["related"])


def property_values(box, entity, properties, values):
    """A value with a row under the row's key; one without as a PropertyValue of its own in `values` (RO-Crate wants
    the graph flat: no object inside another)."""
    for name, value in (properties or {}).items():
        value = plain(value)
        if value is None:
            continue
        row = box.by_label.get(name)
        if row:
            add(entity, key_of(row["id"]), value)
        else:
            measured(entity, values, name, value)


def measured(entity, values, name, value, unit=None):
    """A named value as a PropertyValue entity the entity points to: `#value-<id>-<name>`."""
    slug = re.sub(r"[^a-z0-9]+", "-", str(name).lower()).strip("-") or "value"
    e = {"@id": f"#value-{entity['@id'].rsplit(':', 1)[-1].lower()}-{slug}", "@type": "PropertyValue", "name": name, "value": value}
    add(e, "unitCode", unit)
    values.append(e)
    add(entity, "additionalProperty", ref(e["@id"]))


def provenance(box):
    """How the items came into the Box (sourceApp), as RO-Crate provenance: one CreateAction per app, its result the
    items, its instrument the app. A value is kept as the Box has it, an old name included."""
    by_app = {}
    for item in box.items.values():
        by_app.setdefault(item["meta"].get("sourceApp") or "Manual", []).append(urn(item["id"]))
    for app, results in sorted(by_app.items()):
        slug = re.sub(r"[^a-z0-9]+", "-", app.lower()).strip("-") or "app"
        action = {"@id": f"#from-{slug}", "@type": "CreateAction",
                  "name": NO_APP.get(app, "Made in Souvenance" if app == "Souvenance" else f"Brought into the Box from {app}"), "result": one([ref(r) for r in sorted(results)])}
        if app not in NO_APP:
            # Not SoftwareApplication: RO-Crate then requires a version, and no Box knows which version shared an item.
            tool = {"@id": f"#app-{slug}", "@type": "CreativeWork", "name": app}
            add(tool, "sameAs", one([ref("http://www.wikidata.org/entity/" + q) for q in WIKIDATA.get(app, [])]))
            action["instrument"] = ref(tool["@id"])
            yield tool
            for q in WIKIDATA.get(app, []):
                yield {"@id": "http://www.wikidata.org/entity/" + q, "@type": "CreativeWork", "name": f"{app} on Wikidata"}
        yield action



def exported():
    """Which software made this crate, as RO-Crate's provenance names software (C8, Bas 2026-11-27): box-cli here, Souvenance
    in the app's port, so the one entity in which the two crates differ is #exporter."""
    # RO-Crate requires a url. shortcut: box-cli has no public home of its own yet; its own repository's, when it has one.
    yield {"@id": "#exporter", "@type": "SoftwareApplication", "name": "box-cli", "version": __version__,
           "url": "https://sunshine-it.eu/souvenance/index.html"}
    yield {"@id": "#export", "@type": "CreateAction", "name": "Exported as an RO-Crate", "instrument": ref("#exporter"),
           "result": ref("ro-crate-metadata.json")}


def value_type(box, row):
    """The XML Schema type of a value property's values (VALUE_TYPE)."""
    if row["value"] != "date":
        return VALUE_TYPE.get(row["value"], "string")
    values = [v for p in (item["meta"].get("properties") or {} for item in box.items.values()) for v in several(p.get(row.get("label")))]
    return "date" if all(len(v) == 10 for v in values if isinstance(v, str)) else "dateTime"


# A count's OWL words: plain, with an other end, and how it reads.
COUNTS = {"atLeast": ("owl:minCardinality", "owl:minQualifiedCardinality", "at least"),
          "atMost": ("owl:maxCardinality", "owl:maxQualifiedCardinality", "at most"),
          "exactly": ("owl:cardinality", "owl:qualifiedCardinality", "exactly")}


# What a property holds (Format.md §4's `property`): how each comparison reads, and XML Schema's facets for a range.
COMPARISONS = {"is": "is", "less": "less than", "more": "more than", "between": "between", "contains": "contains"}
FACETS = {"less": ["maxExclusive"], "more": ["minExclusive"], "between": ["minInclusive", "maxInclusive"]}


class Unwritten(Exception):
    """An expression the crate does not say: a word or a property without a row, a class that is no item of the Box."""


def said(value):
    """A value as it is written in a literal and in a name."""
    return ("true" if value else "false") if isinstance(value, bool) else str(value)


def literal(row, value):
    """A value as its property's kind says, with its type; one that does not read as it stays plain text, as written."""
    text = said(value)
    kind = ("date" if len(text) == 10 else "dateTime") if row.get("value") == "date" else VALUE_TYPE.get(row.get("value"), "string")
    reads_ = {"string": False, "integer": re.fullmatch(r"-?[0-9]+", text) is not None,
              "decimal": re.fullmatch(r"-?[0-9]+(\.[0-9]+)?", text) is not None, "boolean": isinstance(value, bool)}
    return {"@value": text, "@type": XSD + kind} if reads_.get(kind, isinstance(value, str)) else text


def count(n):
    """A count as OWL asks it: a whole number that is not negative, with its type by its full address."""
    whole = isinstance(n, (int, float)) and not isinstance(n, bool) and n >= 0 and n == int(n)
    return {"@value": str(int(n) if whole else 0), "@type": XSD + "nonNegativeInteger"}


def expressions(box, items, title):
    """What a class says of every member, as the OWL class expressions the app's OWL export makes (Bas, 2026-12-08): a
    definition (owl:equivalentClass), a condition and a quantified relation (rdfs:subClassOf). Each part is an entity of
    its own with a blank id, `_:<class id>-<n>`, numbered a class in the order written: the definition, the conditions,
    the sentences by date; a part before its parts, a list's cells after them. What a property holds is a restriction
    on the property: its value, or a range of them by XML Schema's facets. Optional content of the profile: an
    expression that cannot be said whole is left out whole, and the sidecar still has it."""
    out = []
    for cls in sorted(items):
        meta, made, n = box.items[cls]["meta"], [], 0

        def new(kind, name=None):
            nonlocal n
            n += 1
            e = {"@id": f"_:{cls.lower()}-{n}", "@type": kind}
            add(e, "name", name)
            made.append(e)
            return e

        def known(i):
            if not isinstance(i, str) or uid(i) not in items:
                raise Unwritten(i)
            return uid(i)

        def word(relation):
            """(the word's IRI, how it reads) of a restriction's relation: a row, a row read backwards, a built-in type."""
            if not isinstance(relation, str):
                raise Unwritten(relation)
            row = box.rows.get(uid(relation))
            if row:
                return urn(relation), row.get("label") or ""
            if relation.startswith("inverse:"):
                row = box.rows.get(uid(relation[8:]))
                if row and row.get("inverse") and "value" not in row:
                    return "urn:souvenance:inverse:" + relation[8:].lower(), row["inverse"]
            if relation.startswith("type:") and relation[5:] in BUILT_IN:
                return BUILT_IN[relation[5:]][1], READS[relation[5:]][0]
            raise Unwritten(relation)

        def cells(refs):
            """RDF's own list: RO-Crate's JSON-LD is flat and its @graph has no order, so no @list."""
            # A cell has nothing to say of itself, and RO-Crate wants every entity named: its place in the list.
            ids = [new("rdf:List", f"Part {k} of {len(refs)}") for k in range(1, len(refs) + 1)]
            for k, cell in enumerate(ids):
                cell["rdf:first"] = refs[k]
                cell["rdf:rest"] = ref(ids[k + 1]["@id"] if k + 1 < len(ids) else RDF + "nil")
            return ref(ids[0]["@id"])

        def held(tree):
            """(the property's row, the comparison, its value, the far end of "between") of what a property holds."""
            part = tree["property"]
            row = box.by_label.get(part.get("name")) if isinstance(part, dict) and isinstance(part.get("name"), str) else None
            if not row or part.get("op") not in COMPARISONS:
                raise Unwritten(tree)
            value, far = (v if isinstance(v, (str, int, float)) else None for v in (part.get("value"), part.get("to")))
            return row, part["op"], value, far if part["op"] == "between" else None

        def range_words(op, value, far):
            return f"{COMPARISONS[op]} {said(value)}" + (f" and {said(far)}" if far is not None else "")

        def words(tree, inner=False):
            """The expression in plain words, as a name: "has commander some Astronaut"."""
            if not isinstance(tree, dict):
                raise Unwritten(tree)
            if "class" in tree or "thing" in tree:
                return title(known(tree.get("class", tree.get("thing"))))
            if "and" in tree or "or" in tree:
                key = "and" if "and" in tree else "or"
                if not isinstance(tree[key], list) or not tree[key]:
                    raise Unwritten(tree)
                text = f" {key} ".join(words(x, True) for x in tree[key])
            elif "not" in tree:
                return "not " + words(tree["not"], True)
            elif "oneOf" in tree:
                if not isinstance(tree["oneOf"], list) or not tree["oneOf"]:
                    raise Unwritten(tree)
                return "one of " + ", ".join(title(known(i)) for i in tree["oneOf"])
            elif "property" in tree:
                row, op, value, far = held(tree)
                text = row.get("label") + (" " + range_words(op, value, far) if value is not None else "")
            else:
                kind = next((k for k in QUANTIFIERS if k in tree), None)
                if kind is None or not isinstance(tree[kind], dict):
                    raise Unwritten(tree)
                part = tree[kind]
                text = sentence(word(part.get("relation"))[1], kind, part.get("n"),
                                words(part["to"], True) if part.get("to") is not None else None)
            return f"({text})" if inner else text

        def sentence(reading, kind, n, other):
            how = f"{COUNTS[kind][2]} {count(n)['@value']}" if kind in COUNTS else kind
            return " ".join(x for x in (reading, how, other or "anything") if x)

        def restriction(kind, iri, name, n, filler):
            """`filler` gives the other end once the restriction has its number, so a part comes before its parts."""
            e = new("owl:Restriction", name)
            e["owl:onProperty"] = ref(iri)
            to = filler()
            if kind == "some":
                e["owl:someValuesFrom"] = to or ref(OWL + "Thing")
            elif kind == "only":
                e["owl:allValuesFrom"] = to or ref(OWL + "Thing")
            elif kind == "value":
                add(e, "owl:hasValue", to)
            else:
                e[COUNTS[kind][1 if to else 0]] = count(n)
                add(e, "owl:onClass", to)
            return ref(e["@id"])

        def expression(tree):
            name = words(tree)
            if "class" in tree:
                return ref(urn(known(tree["class"])))
            if "thing" in tree or "oneOf" in tree:
                e = new("owl:Class", name)
                e["owl:oneOf"] = cells([ref(urn(known(i))) for i in tree.get("oneOf", [tree.get("thing")])])
            elif "and" in tree or "or" in tree:
                e = new("owl:Class", name)
                parts = [expression(x) for x in tree.get("and", tree.get("or"))]
                e["owl:intersectionOf" if "and" in tree else "owl:unionOf"] = cells(parts)
            elif "not" in tree:
                e = new("owl:Class", name)
                e["owl:complementOf"] = expression(tree["not"])
            elif "property" in tree:
                # OWL 2's data restrictions, as the app's OWL export: one value, or a range of them.
                row, op, value, far = held(tree)
                e = new("owl:Restriction", name)
                e["owl:onProperty"] = ref(urn(row["id"]))
                if value is not None and op == "is":
                    e["owl:hasValue"] = literal(row, value)
                elif value is not None:
                    if op in FACETS:
                        facets = [(FACETS[op][0], value)] + ([(FACETS[op][1], far)] if far is not None else [])
                        facets = [(key, literal(row, v)) for key, v in facets]
                    else:
                        facets = [("pattern", ".*" + re.sub(r"[\\.^$|?*+()\[\]{}]", lambda m: "\\" + m.group(), said(value)) + ".*")]
                    first = facets[0][1]
                    span = new("rdfs:Datatype", range_words(op, value, far))
                    span["owl:onDatatype"] = ref(first["@type"] if isinstance(first, dict) else XSD + "string")
                    parts = []
                    for key, found in facets:
                        facet = new("rdfs:Resource", f"{key} {found['@value'] if isinstance(found, dict) else found}")
                        facet["xsd:" + key] = found
                        parts.append(ref(facet["@id"]))
                    span["owl:withRestrictions"] = cells(parts)
                    e["owl:someValuesFrom"] = ref(span["@id"])
            else:
                kind = next(k for k in QUANTIFIERS if k in tree)
                part = tree[kind]
                to = part.get("to")

                def filler():
                    if to is None:
                        return None
                    # "Is this thing" points at the thing itself, not at the class of it alone.
                    return ref(urn(known(to["thing"]))) if kind == "value" and "thing" in to else expression(to)
                return restriction(kind, word(part.get("relation"))[0], name, part.get("n"), filler)
            return ref(e["@id"])

        def whole(write):
            """All of an expression or none of it: what cannot be said takes its number back."""
            nonlocal n
            kept, at = len(made), n
            try:
                return write()
            except Unwritten:
                del made[kept:]
                n = at
                return None

        e = items[cls]
        if isinstance(meta.get("definition"), dict):
            found = whole(lambda: expression(meta["definition"]))
            if found:
                e["@type"] = e["@type"] + [t for t in ["owl:Class"] if t not in e["@type"]]
                add(e, "owl:equivalentClass", found)
        for condition in meta.get("conditions") if isinstance(meta.get("conditions"), list) else []:
            add(e, "rdfs:subClassOf", whole(lambda: expression(condition)) if isinstance(condition, dict) else None)
        # The quantified relations by date; the "only" ones of one word are one restriction, to their union.
        sentences = sorted((r for r in box.relations if quantifier(r) and uid(r["from"]) == cls),
                           key=lambda r: (str(r.get("created") or ""), str(r["id"]).lower()))
        done = set()
        for r in sentences:
            q, iri = quantifier(r), word_key(box, r)[1]
            reading_ = reading(box, r, iri) or ""
            if q["kind"] != "only":
                to = uid(r["to"]) if r.get("to") else None
                if to and to not in items:
                    continue
                found = restriction(q["kind"], iri, sentence(reading_, q["kind"], q.get("n"), title(to) if to else None),
                                    q.get("n"), lambda: ref(urn(to)) if to else None)
            elif iri in done:
                continue
            else:
                done.add(iri)
                ends = sorted({urn(x["to"]) for x in sentences if quantifier(x)["kind"] == "only" and word_key(box, x)[1] == iri
                               and x.get("to") and uid(x["to"]) in items})
                union = " or ".join(title(x.rsplit(":", 1)[-1]) or "" for x in ends)

                def filler():
                    if len(ends) < 2:
                        return ref(ends[0]) if ends else None
                    u = new("owl:Class", union)
                    u["owl:unionOf"] = cells([ref(x) for x in ends])
                    return ref(u["@id"])
                found = restriction("only", iri, sentence(reading_, "only", None, f"({union})" if len(ends) > 1 else union or None), None, filler)
            add(e, "rdfs:subClassOf", found)
        out += made
    if any(x["@type"] == "rdf:List" for x in out):
        # Where every list ends: named here, or it would be taken for one of RDF's properties (TERM_KINDS). With its
        # schema.org type too, as RO-Crate wants one on every entity that has an address.
        out.append({"@id": RDF + "nil", "@type": ["rdf:List", "ItemList"], "name": "nil"})
    if any(x.get(k) == ref(OWL + "Thing") for x in out for k in ("owl:someValuesFrom", "owl:allValuesFrom")):
        # "Some anything": OWL's class of everything, described as RO-Crate asks of what the crate points to.
        out.append({"@id": OWL + "Thing", "@type": ["rdfs:Class", "DefinedTerm"], "name": "Thing"})
    return out


def definitions():
    """The vocabulary's own terms, as RO-Crate asks for terms outside its context."""
    for term, meaning in OWN.items():
        e = {"@id": NS + term, "@type": PROPERTY + (["owl:SymmetricProperty"] if term in SYMMETRIC else []),
             "name": term, "rdfs:label": term, "rdfs:comment": meaning}
        if term in STANDARD:
            e[STANDARD[term][0]] = ref(STANDARD[term][1])
        yield e


def graph(box):
    memory = box.memory
    root = {"@id": "./", "@type": "Dataset", "conformsTo": ref(PROFILE)}
    # The Box id as RO-Crate prefers an identifier: a PropertyValue saying what kind of id it is (a UUID, RFC 9562).
    identifier = {"@id": "#identifier", "@type": "PropertyValue", "name": "Box id", "propertyID": "https://www.rfc-editor.org/rfc/rfc9562",
                  "value": urn(memory["id"])} if memory.get("id") else None
    add(root, "identifier", ref("#identifier") if identifier else None)
    add(root, "name", memory.get("name") or box.root_name)
    # What a catalogue asks of the Box, as its author says it (Format.md §2): in schema.org's words, so a repository's
    # tools read them. The summary is the description; without one, what the Box holds.
    said = catalogue(memory)
    add(root, "description", said.get("summary") or f"A Souvenance Box with {len(box.items)} items and {len(box.relations)} relations.")
    add(root, "datePublished", memory.get("exportedAt"))
    # The Box as it was sent on a day is a version of it: the day, as a catalogue words a version.
    day = re.match(r"\d{4}-\d{2}-\d{2}", str(memory.get("exportedAt") or ""))
    add(root, "version", day.group() if day else None)
    add(root, "inLanguage", said.get("language"))
    described_so = []
    for n, subject in enumerate(said.get("subjects", []), 1):
        e = {"@id": subject.get("iri") or f"#subject-{n}", "@type": "Thing", "name": subject["name"]}
        if not any(x["@id"] == e["@id"] for x in described_so):
            described_so.append(e)
    add(root, "about", one([ref(e["@id"]) for e in described_so]))
    # The subjects' names as keywords too: what a deposit tool reads (rocrate-inveniordm), `about` it does not.
    add(root, "keywords", one([subject["name"] for subject in said.get("subjects", [])]))
    if said.get("audience"):
        described_so.append({"@id": "#audience", "@type": "Audience", "name": said["audience"], "audienceType": said["audience"]})
        add(root, "audience", ref("#audience"))
    if said.get("level"):
        described_so.append({"@id": "#isced-2011", "@type": "DefinedTermSet", "name": "ISCED 2011", "url": ISCED_2011})
    for level in said.get("level", []):
        described_so.append({"@id": f"#isced-{level}", "@type": "DefinedTerm", "name": ISCED[level], "termCode": str(level),
                             "inDefinedTermSet": ref("#isced-2011")})
    add(root, "educationalLevel", one([ref(f"#isced-{level}") for level in said.get("level", [])]))
    add(root, "learningResourceType", said.get("kind"))
    # What the Box rests on: the links its items cite or have as their source, as the root's references.
    sources = {uid(r["to"]) for r in box.relations if r.get("to") and "cites" in types(r)} \
        | {uid(r["from"]) for r in box.relations if "is_source_for" in types(r)}
    add(root, "citation", one([ref(urn(i)) for i in sorted(sources)
                               if i in box.items and box.items[i]["meta"]["type"] == "link" and link_url(box, box.items[i])]))
    license = memory.get("license")
    licensed = None
    if re.match(r"https?://", str(license)):
        name, description = LICENSES.get(license, (license, None))
        licensed = {"@id": license, "@type": "CreativeWork", "name": name}
        add(licensed, "description", description)
        add(licensed, "identifier", "https://spdx.org/licenses/" + SPDX[license] if license in SPDX else None)
        add(root, "license", ref(license))
    elif license:
        add(root, "license", license)
    else:
        # No license is all rights reserved (Format.md §2), and RO-Crate requires the root to say what its terms are.
        licensed = {"@id": "#all-rights-reserved", "@type": "CreativeWork", "name": "All rights reserved",
                    "description": "No license: others may look, not reuse, without asking the author."}
        add(root, "license", ref(licensed["@id"]))
    # The sender as schema.org's author: their ORCID iD names them when they gave one. Their word, not checked.
    author = contact = organisation = None
    if memory.get("madeBy") or memory.get("email") or memory.get("orcid") or memory.get("affiliation"):
        orcid = str(memory.get("orcid") or "")
        author = {"@id": orcid if orcid.startswith("https://orcid.org/") else "#author", "@type": "Person"}
        add(author, "name", memory.get("madeBy"))
        add(author, "email", memory.get("email"))
        if memory.get("email"):
            # RO-Crate asks for a way to reach the author: their address as a ContactPoint.
            contact = {"@id": "#contact", "@type": "ContactPoint", "name": f"Contact {memory.get('madeBy') or memory['email']}",
                       "contactType": "Author", "email": memory["email"]}
            add(author, "contactPoint", ref("#contact"))
        if memory.get("affiliation"):
            # Where the sender belongs, named by its ROR ID when they gave one, as RO-Crate asks of an Organization.
            ror = str(memory.get("ror") or "")
            organisation = {"@id": ror if ror.startswith("https://ror.org/") else "#affiliation", "@type": "Organization",
                            "name": memory["affiliation"]}
            add(author, "affiliation", ref(organisation["@id"]))
        add(root, "author", ref(author["@id"]))
        # Whoever sends a Box out publishes it (Bas, 2026-11-26).
        add(root, "publisher", ref(author["@id"]))
    add(root, "url", address_of(memory.get("address")))
    add(root, "schemaVersion", box.format_version())
    add(root, "contentDigest", box.digest())

    words, inverses, sets = [], [], {}

    def copied(e, source):
        # A copy of a vocabulary's (Format.md §4, §9): the term says whose set it is from, the set is described once.
        url = source.get("vocabulary")
        if isinstance(url, str) and url:
            add(e, "inDefinedTermSet", ref(url))
            sets[url] = {"@id": url, "@type": "DefinedTermSet", "name": url}

    for row in box.rows.values():
        prop = "value" in row
        e = {"@id": urn(row["id"]), "@type": PROPERTY + ["owl:DatatypeProperty" if prop else "owl:ObjectProperty"]
             # How its relations behave (Format.md §9), as OWL's kinds of property.
             + [CHARACTERISTIC[k] for k in CHARACTERISTIC if not prop and row.get(k) is True]}
        add(e, "name", row.get("label"))
        add(e, "rdfs:label", row.get("label"))
        add(e, "emoji", row.get("emoji"))
        # Its name where it came from (Format.md §9): the row stays itself, and says it is that one too.
        add(e, "owl:equivalentProperty", ref(row["iri"]) if isinstance(row.get("iri"), str) and row["iri"] else None)
        if isinstance(row.get("iri"), str) and row["iri"]:
            # RO-Crate asks that a term the crate points to is described in it, with a type and a name.
            sets[row["iri"]] = {"@id": row["iri"], "@type": PROPERTY, "name": row["iri"]}
        copied(e, row)
        if row.get("inverse") and not prop:
            # The other end's reading is a property of its own, named as the app's OWL export names it.
            inverses.append({"@id": "urn:souvenance:inverse:" + row["id"].lower(), "@type": PROPERTY + ["owl:ObjectProperty"],
                             "name": row["inverse"], "rdfs:label": row["inverse"], "owl:inverseOf": ref(urn(row["id"]))})
        for key in ("domain", "range"):
            add(e, "rdfs:" + key, ref(urn(row[key])) if row.get(key) else None)
        if prop:
            add(e, "rdfs:range", ref(XSD + value_type(box, row)))
            add(e, "unitText", row.get("unit"))
            for key in ("required", "preset", "many", "choices"):
                if key in row:
                    e[key] = row[key]
        else:
            # A row that is a kind of another row sits on that row, else on its built-in word.
            parent = row.get("parent")
            add(e, "rdfs:subPropertyOf", ref(urn(parent) if parent else BUILT_IN.get(row.get("type"), BUILT_IN["related"])[1]))
        words.append(e)

    items, geos, files, values = {}, [], [], []
    by_path = {i["path"]: i for i in box.items.values()}
    for item in box.items.values():
        meta, i = item["meta"], item["id"]
        e = {"@id": urn(i), "@type": [SCHEMA_TYPE.get(meta["type"], "Thing")] + (["rdfs:Class"] if i in box.classes else [])}
        add(e, "itemType", meta["type"])
        add(e, "name", meta["title"])
        note = meta.get("note")
        if not note and i in box.classes and item["path"].endswith((".md", ".markdown")):
            note = first_paragraph(box.read(item["path"]).decode("utf-8", "replace"))
        add(e, "description", note)
        add(e, "dateCreated", meta.get("created"))
        add(e, "dateModified", meta.get("modified"))
        add(e, "keywords", one(meta.get("tags") or []))
        add(e, "url", link_url(box, item))
        # Its name where it came from (Format.md §4): the item stays itself, and is that one too.
        add(e, "sameAs", ref(meta["iri"]) if isinstance(meta.get("iri"), str) and meta["iri"] else None)
        copied(e, meta)
        picture = (meta.get("picture") or {}).get("item")
        add(e, "image", ref(urn(picture)) if picture and uid(picture) in box.items else None)
        for key in ("width", "height"):
            add(e, key, (meta.get("media") or {}).get(key))
        if meta["type"] == "event" and item["path"].endswith(".ics"):
            start, end = ics_dates(box.read(item["path"]).decode("utf-8", "replace"))
            add(e, "startDate", start)
            add(e, "endDate", end)
        place = place_of(meta)
        if "lat" in place and "lng" in place:
            # schema.org's coordinates and GeoSPARQL's geometry in one, as RO-Crate 1.3 asks a place's geo to be.
            geos.append({"@id": f"#geo-{i.lower()}", "@type": ["GeoCoordinates", "Geometry"], "name": f"Where {meta['title']} is",
                         "latitude": place["lat"], "longitude": place["lng"], "asWKT": f"POINT ({place['lng']} {place['lat']})"})
            e["geo"] = ref(geos[-1]["@id"])
            if place.get("radiusM") is not None:
                # RO-Crate wants geo a point; the reach is a measured value, in metres (UN/CEFACT MTR).
                measured(e, values, "radius", place["radiusM"], "MTR")
        if i in box.classes:
            add(e, "rdfs:label", meta["title"])
        property_values(box, e, meta.get("properties"), values)
        items[i] = e

    def title(i):
        item = box.items.get(uid(i)) if i else None
        return (item["meta"].get("title") or item["path"].rsplit("/", 1)[-1]) if item else None

    relations = []
    for r in box.relations:
        word, iri = word_key(box, r)
        source, target = uid(r["from"]), r.get("to")
        if source in items and target:
            add(items[source], word, urn(target) if word == "@type" else ref(urn(target)))
        # Named by its sentence, "Apollo 11 shows Neil Armstrong", as RO-Crate wants every entity named.
        e = {"@id": urn(r["id"]), "@type": ["rdf:Statement", "Statement"],
             "name": " ".join(x for x in (title(source), reading(box, r, iri), title(uid(target)) if target else None) if x),
             "from": ref(urn(r["from"])), "word": ref(iri)}
        add(e, "to", ref(urn(target)) if target else None)
        add(e, "edgeType", one(types(r)))
        # A sentence about every member of its from class (Format.md §6): the node says so, its restriction says what.
        if quantifier(r):
            e["quantifier"] = quantifier(r)["kind"]
            if e["quantifier"] in COUNTS:
                e["quantifierCount"] = int(count(quantifier(r).get("n"))["@value"])
        add(e, "dateCreated", r.get("created"))
        add(e, "description", r.get("note"))
        property_values(box, e, r.get("properties"), values)
        relations.append(e)

    # The Stack: the Box told in the order someone chose. schema.org's ItemList, each Sheet a ListItem with its
    # position: a JSON-LD array is a set, and only the position keeps the order as RDF.
    told = [s for s in box.stack if s in items]
    lists = []
    if told:
        lists.append({"@id": "#stack", "@type": "ItemList", "name": "Stack", "numberOfItems": len(told),
                      "itemListElement": one([ref(f"#stack-{n}") for n in range(1, len(told) + 1)])})
        lists += [{"@id": f"#stack-{n}", "@type": "ListItem", "name": f"{n}. {title(s)}", "position": n, "item": ref(urn(s))}
                  for n, s in enumerate(told, 1)]

    for path in box.content:
        if path.endswith(STUBS):
            continue
        e = {"@id": file_id(path), "@type": "File", "name": path.rsplit("/", 1)[-1], "contentSize": str(box.size(path)),
             "description": f"The file of “{title(by_path[path]['id'])}”" if path in by_path else "A file of the Box"}
        add(e, "encodingFormat", MEDIA.get(path.rsplit(".", 1)[-1].lower()))
        add(e, "about", ref(urn(by_path[path]["id"])) if path in by_path else None)
        files.append(e)
    add(root, "hasPart", one([ref(f["@id"]) for f in sorted(files, key=lambda f: f["@id"])]))

    stated = expressions(box, items, title)
    # What a definition makes a thing, the Box not saying so: a member like any other (Bas, 2026-12-08).
    for cls, thing in classify.members(box):
        add(items[thing], "@type", urn(cls))
    for e in items.values():
        e["@type"] = one(e["@type"])
    descriptor = {"@id": "ro-crate-metadata.json", "@type": "CreativeWork",
                  "conformsTo": ref(CRATE), "about": ref("./")}
    by_id = lambda group: sorted(group, key=lambda e: e["@id"])
    made = by_id(provenance(box)) + list(exported())
    # RO-Crate asks that the root mention each action.
    # RO-Crate asks that the profile the root conforms to is described in the crate.
    profile = {"@id": PROFILE, "@type": ["CreativeWork", "Profile"], "name": "Souvenance Box", "version": PROFILE_VERSION}
    extras = [e for e in (identifier, licensed, contact, organisation) if e] + described_so
    entities = [descriptor, root, profile] + extras + ([author] if author else []) + by_id(definitions()) + by_id(sets.values()) + by_id(words + inverses) + by_id(items.values()) + by_id(stated) + by_id(geos) + by_id(values) + by_id(relations) + lists + by_id(files) + made
    return described(entities, root)


def described(entities, root):
    """RO-Crate at RECOMMENDED: every entity is referenced by another (the root mentions those nothing else points to),
    and every standard term pointed to is described (TERM_KINDS)."""
    def pointed(value):
        if isinstance(value, dict):
            if set(value) == {"@id"}:
                yield value["@id"]
            for v in value.values():
                yield from pointed(v)
        elif isinstance(value, list):
            for v in value:
                yield from pointed(v)
    ids = {e["@id"] for e in entities}
    to = {i for e in entities for k, v in e.items() if k != "@id" for i in pointed(v)}
    actions = [e["@id"] for e in entities if e["@type"] == "CreateAction"]
    loose = sorted(ids - to - {"./", "ro-crate-metadata.json"} - set(actions))
    add(root, "mentions", one([ref(i) for i in actions + loose]))
    terms = []
    for iri in sorted(to - ids):
        kind = next((k for ns, k in TERM_KINDS if iri.startswith(ns)), None)
        if kind:
            terms.append({"@id": iri, "@type": kind, "name": re.split(r"[#/]", iri)[-1]})
    return entities + terms


def export(box):
    context, entities = CONTEXT, graph(box)
    address = address_of(box.memory.get("address"))
    if address:
        # A Box with a web address names its things there, <address>#<id>, so a name can be looked up. The Box id
        # stays a urn:uuid (#identifier's value): it says which Box, wherever it is.
        ids = list(box.items) + list(box.rows) + [r["id"] for r in box.relations]
        names = {urn(i): address + "#" + str(i).lower() for i in ids}
        names.update({"urn:souvenance:inverse:" + r["id"].lower(): address + "#inverse-" + r["id"].lower() for r in box.rows.values()})
        context, entities = {**CONTEXT, "uuid": address + "#"}, renamed(entities, names)
    document = {"@context": [CRATE + "/context", context], "@graph": entities}
    return (json.dumps(document, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
