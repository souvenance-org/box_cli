"""A Box as Cypher, for Neo4j (Souvenance Design/GraphExport.md): one statement a line, run as it is by cypher-shell,
Neo4j Browser or Aura. MERGE throughout, so running it twice changes nothing and a second Box adds to the first. Pure:
the same Box always gives the same bytes, and the app's port must give them too."""
import json
import re

from .box import place as place_of, types, uid
from .jsonld import ics_dates, urn

# A built-in relation type by its word (Format.md §6), as a relationship type reads it.
WORDS = {"contains_person": "shows", "at_place": "is at", "at_event": "is part of", "is_source_for": "is the source for",
         "related": "is related to", "with_person": "is with", "parent_of": "is parent of", "instance_of": "is a",
         "subclass_of": "is a kind of", "cites": "cites"}
# The keys every item may have; a property of the Box with one of these names gets " (property)" after it.
FIXED = {"id", "box", "title", "type", "created", "modified", "note", "tags", "url", "location", "start", "end"}


def name(text):
    """A label, relationship type or key, between backticks, which Cypher takes with any letters in it."""
    return "`" + str(text).replace("`", "``") + "`"


def literal(value):
    """A string, number, boolean or list of them as Cypher writes it; JSON's escapes are Cypher's."""
    return json.dumps(value, ensure_ascii=False)


def when(text):
    """A date as Cypher's date() or datetime(): a day alone is a date."""
    return f"date({literal(text)})" if len(text) == 10 else f"datetime({literal(text)})"


def word_type(label):
    """A word as a relationship type, as Neo4j writes them: upper case, words joined by underscores."""
    return re.sub(r"[^\w]+", "_", label).strip("_").upper() or "RELATED"


def kind_label(kind):
    return "".join(part.capitalize() for part in str(kind).split("_"))


def values(box, properties, taken):
    """The Box's values on an item or a relation, each with the type its row gives it."""
    out = []
    for key, value in sorted((properties or {}).items()):
        if isinstance(value, (dict, list)) or value is None:
            continue
        row = box.by_label.get(key)
        if row and row.get("value") == "date" and isinstance(value, str):
            text = when(value)
        elif row and row.get("value") == "yes_no" and isinstance(value, bool):
            text = literal(value)
        else:
            text = literal(value)
        out.append(f"{name(key + ' (property)' if key in taken else key)}: {text}")
    return out


def box_id(box):
    return urn(box.memory.get("id") or box.root_name)


def item_map(box, item):
    meta = item["meta"]
    # The Box it came from, so two Boxes in one database stay apart.
    fields = [f"box: {literal(box_id(box))}", f"title: {literal(meta['title'])}", f"type: {literal(meta['type'])}"]
    for key in ("created", "modified"):
        if isinstance(meta.get(key), str) and meta[key]:
            fields.append(f"{key}: {when(meta[key])}")
    if meta.get("note"):
        fields.append(f"note: {literal(meta['note'])}")
    if meta.get("tags"):
        fields.append(f"tags: {literal(meta['tags'])}")
    if meta.get("originalURL"):
        fields.append(f"url: {literal(meta['originalURL'])}")
    p = place_of(meta)
    if "lat" in p and "lng" in p:
        fields.append(f"location: point({{latitude: {literal(p['lat'])}, longitude: {literal(p['lng'])}}})")
    if meta["type"] == "event" and item["path"].endswith(".ics"):
        start, end = ics_dates(box.read(item["path"]).decode("utf-8", "replace"))
        for key, value in (("start", start), ("end", end)):
            if value:
                fields.append(f"{key}: {when(value)}")
    return fields + values(box, meta.get("properties"), FIXED)


def statements(box):
    yield "CREATE CONSTRAINT souvenance_id IF NOT EXISTS FOR (n:Souvenance) REQUIRE n.id IS UNIQUE;"
    memory = box.memory
    box_fields = [f"name: {literal(memory.get('name') or box.root_name)}"]
    if memory.get("license"):
        box_fields.append(f"license: {literal(memory['license'])}")
    yield f"MERGE (b:Souvenance:Box {{id: {literal(box_id(box))}}}) SET b += {{{', '.join(box_fields)}}};"
    titles = {i: it["meta"]["title"] for i, it in box.items.items()}
    for i in sorted(box.items):
        item = box.items[i]
        labels = [kind_label(item["meta"]["type"])] + (["Class"] if i in box.classes else [])
        labels += sorted({titles[c] for c in box.classes_of(i)})
        yield (f"MERGE (n:Souvenance:Item {{id: {literal(urn(i))}}}) SET n:{':'.join(name(l) for l in labels)}, "
               f"n += {{{', '.join(item_map(box, item))}}};")
    for i in sorted(box.rows):
        row = box.rows[i]
        if "value" in row:
            fields = [f"label: {literal(row.get('label', ''))}", f"kind: {literal(row['value'])}"]
            fields += [f"{k}: {literal(row[k])}" for k in ("unit", "required", "preset") if row.get(k) not in (None, "")]
            yield f"MERGE (w:Souvenance:Property {{id: {literal(urn(i))}}}) SET w += {{{', '.join(fields)}}};"
        else:
            fields = [f"label: {literal(row.get('label', ''))}"]
            fields += [f"{k}: {literal(row[k])}" for k in ("inverse", "emoji") if row.get(k)]
            yield f"MERGE (w:Souvenance:Word {{id: {literal(urn(i))}}}) SET w += {{{', '.join(fields)}}};"
        for key, kind in (("domain", "DOMAIN"), ("range", "RANGE")):
            if row.get(key) and uid(row[key]) in box.items:
                yield (f"MATCH (w:Souvenance {{id: {literal(urn(i))}}}), (c:Souvenance {{id: {literal(urn(row[key]))}}}) "
                       f"MERGE (w)-[:{kind}]->(c);")
    for r in sorted(box.relations, key=lambda r: uid(r["id"])):
        source, target = uid(r["from"]), uid(r["to"]) if r.get("to") else None
        if source not in box.items or target not in box.items:
            continue
        row = box.row_of(r)
        kind = r.get("type") or (types(r) or ["related"])[0]
        said = row.get("label") if row else WORDS.get(kind, "is related to")
        fields = [f"word: {literal(said)}"]
        if isinstance(r.get("created"), str) and r["created"]:
            fields.append(f"created: {when(r['created'])}")
        if r.get("note"):
            fields.append(f"note: {literal(r['note'])}")
        fields += values(box, r.get("properties"), {"id", "word", "created", "note"})
        yield (f"MATCH (a:Souvenance {{id: {literal(urn(source))}}}), (b:Souvenance {{id: {literal(urn(target))}}}) "
               f"MERGE (a)-[r:{name(word_type(said))} {{id: {literal(urn(r['id']))}}}]->(b) SET r += {{{', '.join(fields)}}};")


def export(box):
    head = f"// {box.memory.get('name') or box.root_name}: a Souvenance Box as Cypher, for Neo4j 5. Run it as it is; twice changes nothing.\n"
    return (head + "\n".join(statements(box)) + "\n").encode("utf-8")
