"""A Box as RO-Crate JSON-LD: the mapping of plan 6.3. Pure: the same Box always gives the same bytes."""
import json
import plistlib
import re

from . import __version__
from .box import STUBS, place as place_of, plain, reads, several, types, uid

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
           "from": RDF + "subject", "word": RDF + "predicate", "to": RDF + "object", "uuid": "urn:uuid:", "owl": OWL}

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
    add(root, "description", f"A Souvenance Box with {len(box.items)} items and {len(box.relations)} relations.")
    add(root, "datePublished", memory.get("exportedAt"))
    license = memory.get("license")
    licensed = None
    if re.match(r"https?://", str(license)):
        name, description = LICENSES.get(license, (license, None))
        licensed = {"@id": license, "@type": "CreativeWork", "name": name}
        add(licensed, "description", description)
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

    for e in items.values():
        e["@type"] = one(e["@type"])
    descriptor = {"@id": "ro-crate-metadata.json", "@type": "CreativeWork",
                  "conformsTo": ref(CRATE), "about": ref("./")}
    by_id = lambda group: sorted(group, key=lambda e: e["@id"])
    made = by_id(provenance(box)) + list(exported())
    # RO-Crate asks that the root mention each action.
    # RO-Crate asks that the profile the root conforms to is described in the crate.
    profile = {"@id": PROFILE, "@type": ["CreativeWork", "Profile"], "name": "Souvenance Box", "version": PROFILE_VERSION}
    extras = [e for e in (identifier, licensed, contact, organisation) if e]
    entities = [descriptor, root, profile] + extras + ([author] if author else []) + by_id(definitions()) + by_id(sets.values()) + by_id(words + inverses) + by_id(items.values()) + by_id(geos) + by_id(values) + by_id(relations) + lists + by_id(files) + made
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
    document = {"@context": [CRATE + "/context", CONTEXT], "@graph": graph(box)}
    return (json.dumps(document, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
