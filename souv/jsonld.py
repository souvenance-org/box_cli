"""A Box as RO-Crate JSON-LD: the mapping of plan 6.3. Pure: the same Box always gives the same bytes."""
import json
import plistlib
import re

from .box import STUBS, types, uid

NS = "https://w3id.org/souvenance/ns#"
RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
OWL = "http://www.w3.org/2002/07/owl#"
CRATE = "https://w3id.org/ro/crate/1.3"
# What a crate that is a Souvenance Box conforms to, beside RO-Crate (its rules, later its SHACL shapes).
PROFILE = "https://w3id.org/souvenance/profile"
XSD = "http://www.w3.org/2001/XMLSchema#"

# The vocabulary, one table: context.jsonld and the definitions in every export are this, and tests say so.
# Each meaning is as vocabulary.md words it.
OWN = {
    "contentDigest": "A digest of the Box files the export was made from, so a tool can tell when the export is out of date.",
    "itemType": "The item's type exactly as the Box stores it",
    "stars": "The author's rating of the item.",
    "edgeType": "The relation's type or types exactly as the Box stores them",
    "emoji": "The emoji shown with the word.",
    "required": "Every member of the domain class must have a value.",
    "preset": "The value a new member starts with.",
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
# A value property's kind as an XML Schema type, as the app's OWL export writes it; a date is a day only when every value is.
VALUE_TYPE = {"text": "string", "integer": "integer", "number": "decimal", "yes_no": "boolean"}
CONTEXT = {**{term: NS + term for term in OWN},
           "from": RDF + "subject", "word": RDF + "predicate", "to": RDF + "object", "uuid": "urn:uuid:", "owl": OWL}

# sourceApp → the app's Wikidata item, so the name still says which app in decades. Only Apple's apps the value
# can name; "Files" is left out, as the core also writes it for any file found without a sidecar (Indexer).
WIKIDATA = {"Photos": ["Q19788937"], "Finder": ["Q910951"], "Voice Memos": ["Q70810932"], "Calendar": ["Q306184"],
            "Contacts": ["Q621217", "Q69949224"], "Maps": ["Q70050414"], "Notes": ["Q4653740"], "Numbers": ["Q1056778"],
            "Safari": ["Q35773"], "Camera": ["Q131278445"], "Shortcuts": ["Q30602204"]}
# sourceApp values that name no app: made by hand (the default), or shared in from an app the share sheet does not name.
NO_APP = {"Manual": "Made by hand", "Shared": "Shared in from another app"}

SCHEMA_TYPE = {"note": "NoteDigitalDocument", "link": "WebPage", "person": "Person", "event": "Event",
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
    """DTSTART and DTEND as ISO 8601; a time without a zone stays without one."""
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


def word_key(box, relation):
    """(the key of the plain triple, the word's full IRI), in the order of plan 6.3."""
    kind = relation.get("type") or (types(relation) or ["related"])[0]
    if kind in ("instance_of", "subclass_of", "cites"):
        return BUILT_IN[kind]
    if box.row_of(relation):
        return key_of(relation["relation"]), urn(relation["relation"])
    return BUILT_IN.get(kind, BUILT_IN["related"])


def property_values(box, entity, properties):
    for name, value in (properties or {}).items():
        row = box.by_label.get(name)
        if row:
            add(entity, key_of(row["id"]), value)
        else:
            add(entity, "additionalProperty", {"@type": "PropertyValue", "name": name, "value": value})


def provenance(box):
    """How the items came into the Box (sourceApp), as RO-Crate provenance: one CreateAction per app, its result the
    items, its instrument the app. A value is kept as the Box has it, an old name included."""
    by_app = {}
    for item in box.items.values():
        by_app.setdefault(item["meta"].get("sourceApp") or "Manual", []).append(urn(item["id"]))
    for app, results in sorted(by_app.items()):
        slug = re.sub(r"[^a-z0-9]+", "-", app.lower()).strip("-") or "app"
        action = {"@id": f"#from-{slug}", "@type": "CreateAction",
                  "name": NO_APP.get(app, "Made in Souvenance" if app == "Souvenance" else f"Brought into the Box from {app}"), "result": [ref(r) for r in sorted(results)]}
        if app not in NO_APP:
            # Not SoftwareApplication: RO-Crate then requires a version, and no Box knows which version shared an item.
            tool = {"@id": f"#app-{slug}", "@type": "CreativeWork", "name": app}
            add(tool, "sameAs", one([ref("http://www.wikidata.org/entity/" + q) for q in WIKIDATA.get(app, [])]))
            action["instrument"] = ref(tool["@id"])
            yield tool
        yield action


def value_type(box, row):
    """The XML Schema type of a value property's values (VALUE_TYPE)."""
    if row["value"] != "date":
        return VALUE_TYPE.get(row["value"], "string")
    values = [p.get(row.get("label")) for p in (item["meta"].get("properties") or {} for item in box.items.values())]
    return "date" if all(len(v) == 10 for v in values if isinstance(v, str)) else "dateTime"


def definitions():
    """The vocabulary's own terms, as RO-Crate asks for terms outside its context."""
    for term, meaning in OWN.items():
        e = {"@id": NS + term, "@type": ["rdf:Property", "owl:SymmetricProperty"] if term in SYMMETRIC else "rdf:Property",
             "rdfs:label": term, "rdfs:comment": meaning}
        if term in STANDARD:
            e[STANDARD[term][0]] = ref(STANDARD[term][1])
        yield e


def graph(box):
    memory = box.memory
    root = {"@id": "./", "@type": "Dataset", "conformsTo": ref(PROFILE)}
    add(root, "identifier", urn(memory["id"]) if memory.get("id") else None)
    add(root, "name", memory.get("name") or box.root_name)
    add(root, "description", f"A Souvenance Box with {len(box.items)} items and {len(box.relations)} relations.")
    add(root, "datePublished", memory.get("exportedAt"))
    license = memory.get("license")
    add(root, "license", ref(license) if re.match(r"https?://", str(license)) else license)
    # The sender as schema.org's author: their ORCID iD names them when they gave one. Their word, not checked.
    author = None
    if memory.get("madeBy") or memory.get("email") or memory.get("orcid"):
        orcid = str(memory.get("orcid") or "")
        author = {"@id": orcid if orcid.startswith("https://orcid.org/") else "#author", "@type": "Person"}
        add(author, "name", memory.get("madeBy"))
        add(author, "email", memory.get("email"))
        add(root, "author", ref(author["@id"]))
    add(root, "schemaVersion", box.format_version())
    add(root, "contentDigest", box.digest())

    words, inverses = [], []
    for row in box.rows.values():
        prop = "value" in row
        e = {"@id": urn(row["id"]), "@type": ["rdf:Property", "owl:DatatypeProperty" if prop else "owl:ObjectProperty"]}
        add(e, "name", row.get("label"))
        add(e, "rdfs:label", row.get("label"))
        add(e, "emoji", row.get("emoji"))
        if row.get("inverse") and not prop:
            # The other end's reading is a property of its own, named as the app's OWL export names it.
            inverses.append({"@id": "urn:souvenance:inverse:" + row["id"].lower(), "@type": ["rdf:Property", "owl:ObjectProperty"],
                             "rdfs:label": row["inverse"], "owl:inverseOf": ref(urn(row["id"]))})
        for key in ("domain", "range"):
            add(e, "rdfs:" + key, ref(urn(row[key])) if row.get(key) else None)
        if prop:
            add(e, "rdfs:range", ref(XSD + value_type(box, row)))
            add(e, "unitText", row.get("unit"))
            for key in ("required", "preset"):
                if key in row:
                    e[key] = row[key]
        else:
            # A row that is a kind of another row sits on that row, else on its built-in word.
            parent = row.get("parent")
            add(e, "rdfs:subPropertyOf", ref(urn(parent) if parent else BUILT_IN.get(row.get("type"), BUILT_IN["related"])[1]))
        words.append(e)

    items, geos, files = {}, [], []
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
        add(e, "stars", meta.get("stars"))
        picture = (meta.get("picture") or {}).get("item")
        add(e, "image", ref(urn(picture)) if picture and uid(picture) in box.items else None)
        for key in ("width", "height"):
            add(e, key, (meta.get("media") or {}).get(key))
        if meta["type"] == "event" and item["path"].endswith(".ics"):
            start, end = ics_dates(box.read(item["path"]).decode("utf-8", "replace"))
            add(e, "startDate", start)
            add(e, "endDate", end)
        place = meta.get("place") or {}
        if "lat" in place and "lng" in place:
            point = {"@id": f"#geo-{i.lower()}", "@type": "GeoCoordinates", "latitude": place["lat"], "longitude": place["lng"]}
            geos.append(point)
            if place.get("radiusM") is not None:
                # A point with a reach is schema.org's circle around it.
                geos.append({"@id": f"#area-{i.lower()}", "@type": "GeoCircle", "geoMidpoint": ref(point["@id"]),
                             "geoRadius": place["radiusM"]})
            e["geo"] = ref(geos[-1]["@id"])
        if i in box.classes:
            add(e, "rdfs:label", meta["title"])
        property_values(box, e, meta.get("properties"))
        items[i] = e

    relations = []
    for r in box.relations:
        word, iri = word_key(box, r)
        source, target = uid(r["from"]), r.get("to")
        if source in items and target:
            add(items[source], word, urn(target) if word == "@type" else ref(urn(target)))
        e = {"@id": urn(r["id"]), "@type": "rdf:Statement", "from": ref(urn(r["from"])), "word": ref(iri)}
        add(e, "to", ref(urn(target)) if target else None)
        add(e, "edgeType", one(types(r)))
        add(e, "dateCreated", r.get("created"))
        add(e, "description", r.get("note"))
        property_values(box, e, r.get("properties"))
        relations.append(e)

    for path in box.content:
        if path.endswith(STUBS):
            continue
        e = {"@id": file_id(path), "@type": "File", "name": path.rsplit("/", 1)[-1]}
        add(e, "encodingFormat", MEDIA.get(path.rsplit(".", 1)[-1].lower()))
        add(e, "about", ref(urn(by_path[path]["id"])) if path in by_path else None)
        files.append(e)
    add(root, "hasPart", [ref(f["@id"]) for f in sorted(files, key=lambda f: f["@id"])])

    for e in items.values():
        e["@type"] = one(e["@type"])
    descriptor = {"@id": "ro-crate-metadata.json", "@type": "CreativeWork",
                  "conformsTo": ref(CRATE), "about": ref("./")}
    by_id = lambda group: sorted(group, key=lambda e: e["@id"])
    made = by_id(provenance(box))
    # RO-Crate asks that the root mention each action.
    add(root, "mentions", [ref(e["@id"]) for e in made if e["@type"] == "CreateAction"])
    # RO-Crate asks that the profile the root conforms to is described in the crate.
    profile = {"@id": PROFILE, "@type": ["CreativeWork", "Profile"], "name": "Souvenance Box"}
    return [descriptor, root, profile] + ([author] if author else []) + by_id(definitions()) + by_id(words + inverses) + by_id(items.values()) + by_id(geos) + by_id(relations) + by_id(files) + made


def export(box):
    document = {"@context": [CRATE + "/context", CONTEXT], "@graph": graph(box)}
    return (json.dumps(document, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
