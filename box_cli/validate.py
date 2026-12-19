"""The rules of plan 4.3. Errors are E.., warnings W..; a finding is (rule, where, message)."""
import datetime
import ipaddress
import re

from .box import CATALOGUE, catalogue, plain, several, types, uid

ITEM_TYPES = {"note", "link", "image", "voice_memo", "person", "event", "place", "data", "pdf", "sketch",
              "sheet", "record", "file", "class"}
RELATION_TYPES = {"contains_person", "at_place", "at_event", "is_source_for", "related", "reacted_with",
                  "with_person", "parent_of", "instance_of", "subclass_of", "cites"}
SCHEMA_VERSION = 6
# What a cites relation may say of the value it is the source of, and how each is written (Format.md §6).
VALUE_SOURCE = {"property": "text", "address": "link", "read": "date", "year": "integer"}
HOW = {"summary": "a text", "audience": "a text", "language": "a language tag such as nl or en-GB",
       "subjects": "a list of subjects, each with a name and, when it has one, an iri that is a web address",
       "level": "ISCED 2011 levels, whole numbers from 0 to 8", "kind": "one of course, reference, collection, research, talk"}


def fits(value, kind):
    """As PropertyValue.reads(as:) in BoxesCore; an unknown kind reads as text."""
    number = isinstance(value, (int, float)) and not isinstance(value, bool)
    if kind == "yes_no":
        return isinstance(value, bool)
    if kind == "integer":
        return number and float(value).is_integer()
    if kind == "number":
        return number
    if kind == "link":
        # A web address: a scheme, then no spaces (https://…, mailto:…).
        return isinstance(value, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9+.-]*:\S+", value) is not None
    if kind == "date":
        try:
            datetime.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
            return isinstance(value, str)
        except ValueError:
            return False
    # The kinds written as strings (Format.md §9): an exact decimal, a time of day, an ISO 8601 duration, a network address.
    if kind in ("decimal", "money"):
        return isinstance(value, str) and re.fullmatch(r"-?\d+(\.\d+)?", value) is not None
    if kind == "time":
        return isinstance(value, str) and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d(:[0-5]\d)?", value) is not None
    if kind == "duration":
        return isinstance(value, str) and value not in ("P", "PT") and \
            re.fullmatch(r"P(\d+D)?(T(\d+H)?(\d+M)?(\d+(\.\d+)?S)?)?", value) is not None and not value.endswith("T")
    if kind == "network":
        if not isinstance(value, str):
            return False
        if re.fullmatch(r"[0-9a-f]{2}(:[0-9a-f]{2}){5}", value):
            return True
        try:
            ipaddress.ip_interface(value)
            return True
        except ValueError:
            return False
    return isinstance(value, str)


def findings(box):
    out = list(box.findings)
    title = lambda i: box.items[i]["meta"]["title"] if i in box.items else i

    def values(where, properties, domains, card_born=False):
        for name, value in (properties or {}).items():
            row = box.by_label.get(name)
            value = plain(value)
            if row is None and card_born and name == "Born":
                continue    # the card's own, which asks no row
            if row is None:
                out.append(("W04", where, f'property "{name}" has no row'))
            elif value is None:
                continue
            elif not all(fits(v, row.get("value")) for v in several(value)):
                out.append(("W03", where, f'"{name}" is {value!r}, not a {row.get("value")}'))
            elif row.get("value") == "choice" and isinstance(row.get("choices"), list) \
                    and not all(v in row["choices"] for v in several(value)):
                out.append(("W10", where, f'"{name}" is {value!r}, not one of its choices'))
            elif isinstance(value, list) and row.get("many") is not True:
                out.append(("W09", where, f'"{name}" has several values; its row does not say many'))
        for row in box.by_label.values():
            if row.get("required") and not row.get("hidden") and uid(row.get("domain") or "") in domains \
                    and row["label"] not in (properties or {}):
                out.append(("W02", where, f'lacks the required "{row["label"]}"'))

    for item in box.items.values():
        meta = item["meta"]
        if meta["type"] not in ITEM_TYPES:
            out.append(("W06", item["path"], f'unknown item type "{meta["type"]}"'))
        if isinstance(meta.get("schemaVersion"), int) and meta["schemaVersion"] > SCHEMA_VERSION:
            out.append(("W06", item["path"], f'schemaVersion {meta["schemaVersion"]} is newer than this tool'))
        picture = uid((meta.get("picture") or {}).get("item") or "")
        # The image may be in another Box, and one that is not there reads as absent (Format.md §4).
        if picture and picture in box.items and box.items[picture]["meta"]["type"] != "image":
            out.append(("E07", item["path"], "its picture is not an image item of the Box"))
        values(item["path"], meta.get("properties"), box.classes_of(item["id"]), item.get("card_born", False))

    for relation in box.relations:
        where = f'relation {relation["id"]}'
        ends = [uid(relation.get(k) or "") for k in ("from", "to")]
        for end in ends:
            if end not in box.items:
                out.append(("E04", where, f"{end or 'an end'} is not an item of the Box"))
        for kind in types(relation):
            if kind not in RELATION_TYPES:
                out.append(("W06", where, f'unknown relation type "{kind}"'))
        row = box.row_of(relation)
        if relation.get("relation") and row is None:
            out.append(("E05", where, f'its word {relation["relation"]} is not in relation-labels.json'))
        if row and all(e in box.items for e in ends):
            # A sentence is between two classes (Format.md §6, quantifier): a class end is the row's class or a kind
            # of it, not one of its members; the thing a `value` sentence leads to is a member as any end is.
            sentence = relation.get("quantifier") if isinstance(relation.get("quantifier"), dict) else None
            for n, (end, wanted) in enumerate(zip(ends, (uid(row.get("domain") or ""), uid(row.get("range") or "")))):
                is_class = sentence and (n == 0 or sentence["kind"] != "value")
                fits_as = {end} | box.kinds_of(end) if is_class else box.classes_of(end)
                # A row whose class is no longer in the Box asks nothing (Ontology.misfits).
                if wanted in box.items and wanted not in fits_as:
                    out.append(("W01", where, f'"{title(ends[0])} {row.get("label")} {title(ends[1])}": '
                                              f'{title(end)} is not a {title(wanted)}'))
        # A value's source (Format.md §6): a cites relation's own four properties, which ask no row.
        properties = relation.get("properties")
        if "cites" in types(relation) and isinstance(properties, dict):
            for name, kind in VALUE_SOURCE.items():
                if name in properties and not fits(plain(properties[name]), kind):
                    out.append(("W03", where, f'"{name}" is {properties[name]!r}, not a {kind}'))
            properties = {k: v for k, v in properties.items() if k not in VALUE_SOURCE}
        # A property row's domain is a word's row, or a built-in type's name ("parent_of").
        values(where, properties, {uid(relation.get("relation") or ""), *map(uid, types(relation))})

    # A relation row that says "only one" (functional): an item has it to one other at most; one that also reads the
    # same both ways counts its other end too.
    partners = {}
    for relation in box.relations:
        row = box.row_of(relation)
        ends = [uid(relation.get(k) or "") for k in ("from", "to")]
        if row and row.get("functional") is True and "value" not in row and all(e in box.items for e in ends):
            pairs = [ends] + ([ends[::-1]] if row.get("symmetric") is True else [])
            for one, other in pairs:
                partners.setdefault((one, uid(row["id"])), set()).add(other)
    for (item, row_id), others in sorted(partners.items()):
        if len(others) > 1:
            out.append(("W11", box.items[item]["path"], f'has "{box.rows[row_id].get("label")}" to {len(others)}; only one is meant'))

    for row in box.rows.values():
        for key in ("domain", "range"):
            target = uid(row.get(key) or "")
            words = box.rows.keys() | {uid(t) for t in RELATION_TYPES}
            if target and target not in box.items and not (key == "domain" and "value" in row and target in words):
                out.append(("E06", f'row "{row.get("label")}"', f"its {key} {target} is not in the Box"))

    for start in sorted(box.kind_of):
        seen, todo = set(), list(box.kind_of[start])
        while todo:
            found = todo.pop()
            if found == start:
                out.append(("W07", box.items.get(start, {}).get("path", start), '"is a kind of" comes back to itself'))
                break
            if found not in seen:
                seen.add(found)
                todo += box.kind_of.get(found, [])

    # What a catalogue asks of the Box (Format.md §2): a member that is there and does not read as the format says,
    # or a part of it: a subject without a name, an iri that is no web address, a level that is none.
    def reads(key, written):
        if key == "subjects" and isinstance(written, list):
            parts = [catalogue({key: [x]}).get(key) for x in written]
            return all(p and ("iri" in p[0]) == (isinstance(x, dict) and x.get("iri") is not None) for p, x in zip(parts, written))
        if key == "level" and isinstance(written, list):
            return all(catalogue({key: x}) for x in written)
        return key in catalogue({key: written})

    for key in CATALOGUE:
        if box.memory.get(key) not in (None, []) and not reads(key, box.memory[key]):
            out.append(("W12", "memory.json", f'"{key}" does not read: {HOW[key]}'))

    state = box.export_state()
    if state in ("missing", "stale"):
        out.append(("W05", "ro-crate-metadata.json", f"the export is {state}"))
    return out
