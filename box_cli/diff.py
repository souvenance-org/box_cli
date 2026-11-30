"""What changed between two Boxes, matched by id (plan 4.2): the Box, items, relations, words and properties.

A change is {"kind", "change": added|removed|changed, "id", "title", "fields": {name: [before, after]}}. Fields are
the JSON as stored, a property value as "property <name>", and an item's own file as "file", compared by its bytes
and shown by its size.
The export files and exportedAt are left out: they are made from the rest.
"""
from .box import uid
from .html import reading

MISSING = None


def fields(a, b, skip=()):
    """{name: [before, after]} for every top-level key whose value differs."""
    return {k: [a.get(k, MISSING), b.get(k, MISSING)] for k in sorted(a.keys() | b.keys())
            if k not in skip and a.get(k, MISSING) != b.get(k, MISSING)}


def item_fields(a, b, old, new):
    found = fields(old["meta"], new["meta"], skip=("id", "properties"))
    found.update({f"property {k}": v for k, v in fields(old["meta"].get("properties") or {},
                                                        new["meta"].get("properties") or {}).items()})
    if old["path"] != new["path"]:
        found["path"] = [old["path"], new["path"]]
    before, after = a.read(old["path"]), b.read(new["path"])
    if before != after:
        found["file"] = [f"{len(before)} bytes", f"{len(after)} bytes"]
    return found


def changes(a, b):
    title = lambda box, i: box.items[i]["meta"]["title"] if i in box.items else i
    sentence = lambda box, r: " ".join([title(box, uid(r["from"])), reading(box, r, False), title(box, uid(r.get("to") or ""))]).strip()
    out = []

    def compare(kind, before, after, name, differ):
        for i in sorted(before.keys() | after.keys()):
            if i not in after:
                out.append({"kind": kind(before[i]), "change": "removed", "id": i, "title": name(a, before[i]), "fields": {}})
            elif i not in before:
                out.append({"kind": kind(after[i]), "change": "added", "id": i, "title": name(b, after[i]), "fields": {}})
            else:
                found = differ(before[i], after[i])
                if found:
                    out.append({"kind": kind(after[i]), "change": "changed", "id": i, "title": name(b, after[i]), "fields": found})

    box = fields(a.memory, b.memory, skip=("exportedAt",))
    if box:
        out.append({"kind": "box", "change": "changed", "id": uid(b.memory.get("id") or ""),
                    "title": b.memory.get("name") or b.root_name, "fields": box})
    compare(lambda row: "property" if "value" in row else "word", a.rows, b.rows,
            lambda box, row: row.get("label") or row["id"], lambda x, y: fields(x, y, skip=("id",)))
    compare(lambda it: "item", a.items, b.items, lambda box, it: it["meta"]["title"],
            lambda x, y: item_fields(a, b, x, y))
    compare(lambda r: "relation", {uid(r["id"]): r for r in a.relations}, {uid(r["id"]): r for r in b.relations},
            sentence, lambda x, y: fields(x, y, skip=("id",)))
    return out
