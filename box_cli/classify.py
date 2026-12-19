"""Which things are of a set described rather than named: the app's `Classifier` (BoxesCore `Sets.swift`, Design/OWL.md
§5), over a Box as it is on disk. Structural, no reasoner: kinds are described and read openly, things are known and
read as the Box has them. Pure. The crate writes the members it works out for a defined class (`members`), so the app's
port and this must answer alike (D12)."""
import datetime
import re

from .box import plain, several, types, uid
from .validate import fits

QUANTIFIERS = ("some", "only", "value", "atLeast", "atMost", "exactly")
INVERSE, TYPE, ITEM = "inverse:", "type:", "item:"
DEPTH = 12


def quantifier(relation):
    """The relation's quantifier when it is a sentence about every member of its from class (Format.md §6), else None."""
    q = relation.get("quantifier")
    return q if isinstance(q, dict) and q.get("kind") in QUANTIFIERS else None


def ident(name):
    """An id as it is compared: without case. A prefix keeps its own letters (`inverse:`, `type:`, `item:`)."""
    if not isinstance(name, str):
        return None
    if name.startswith(INVERSE):
        return INVERSE + (ident(name[len(INVERSE):]) or "")
    return name if name.startswith((TYPE, ITEM)) else uid(name)


def number(value):
    """What a value is ordered by (PropertyValue.number): a number, or a string that is a decimal, a time of day (its
    seconds) or a duration (its length)."""
    value = several(value)[0] if value != [] else None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if not isinstance(value, str) or not value or not (value[0].isdigit() or value[0] in "-P"):
        return None
    if fits(value, "decimal"):
        return float(value)
    if fits(value, "time"):
        parts = [int(p) for p in value.split(":")]
        return float(parts[0] * 3600 + parts[1] * 60 + (parts[2] if len(parts) > 2 else 0))
    if fits(value, "duration"):
        found = re.fullmatch(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?)?", value)
        return sum(float(n or 0) * s for n, s in zip(found.groups(), (86400, 3600, 60, 1)))
    return None


def instant(value):
    """A date written as a day or an instant in ISO 8601, as seconds since 1970; a day is its midnight in UTC."""
    value = several(value)[0] if value != [] else None
    if not isinstance(value, str) or len(value) < 10:
        return None
    try:
        found = datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return (found if found.tzinfo else found.replace(tzinfo=datetime.timezone.utc)).timestamp()


def order(value):
    found = number(value)
    return instant(value) if found is None else found


def text(value):
    """A value as one string (PropertyValue.text)."""
    if isinstance(value, list):
        return "; ".join(text(v) for v in value)
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def holds(comparison, value, asked, far=None):
    """Whether a value meets a comparison (Comparison.holds); several values: any one of them. `far` is the other end
    of "between"."""
    if isinstance(value, list):
        return any(holds(comparison, v, asked, far) for v in value)
    if asked is None:
        return False
    if comparison == "contains":
        return text(asked).casefold() in text(value).casefold()
    a, v = order(asked), order(value)
    if comparison == "is":
        return (type(asked) is type(value) and asked == value) or text(asked).casefold() == text(value).casefold() \
            or (a is not None and a == v)
    if a is None or v is None:
        return False
    if comparison == "between":
        b = order(far)
        return b is not None and min(a, b) <= v <= max(a, b)
    return v < a if comparison == "less" else v > a


class Classifier:
    def __init__(self, box):
        self.box = box
        self.sentences, self.out, self.back = {}, {}, {}
        for r in box.relations:
            q, to = quantifier(r), uid(r["to"]) if r.get("to") else None
            if q:
                word = ident(r.get("relation") or r.get("label") or "")
                self.sentences.setdefault(uid(r["from"]), []).append((word, q["kind"], to, q.get("n")))
            elif to:
                self.out.setdefault(uid(r["from"]), []).append(r)
                self.back.setdefault(to, []).append(r)

    def lineage(self, kind):
        return {kind} | self.box.kinds_of(kind)

    def classes(self, thing):
        item = self.box.items.get(thing)
        return (self.box.classes_of(thing) | {ITEM + str(item["meta"].get("type"))}) if item else set()

    def definition(self, cls):
        item = self.box.items.get(cls) if isinstance(cls, str) else None
        found = item["meta"].get("definition") if item else None
        return found if isinstance(found, dict) else None

    def related(self, thing, word):
        """A thing's plain relations of a word: the other ends. `inverse:` reads the word from its other end, `type:`
        is a built-in type."""
        back = word.startswith(INVERSE)
        key = word[len(INVERSE):] if back else word
        found = []
        for r in (self.back if back else self.out).get(thing, []):
            if key.startswith(TYPE):
                fits_ = key[len(TYPE):] in types(r)
            else:
                fits_ = key in (ident(r.get("relation")), ident(r.get("label")))
            if fits_:
                found.append(uid(r["from"] if back else r["to"]))
        return found

    def value(self, thing, name):
        """A thing's value of a property; the sidecar's own fields read as properties."""
        meta = self.box.items[thing]["meta"] if thing in self.box.items else {}
        if name == ITEM + "title":
            return meta.get("title")
        if name == ITEM + "tags":
            return plain(meta.get("tags"))
        if name in (ITEM + "note", ITEM + "created"):
            return meta.get(name[len(ITEM):]) or None
        properties = meta.get("properties")
        return plain(properties.get(name)) if isinstance(properties, dict) and isinstance(name, str) else None

    def verdict(self, tree, subject, depth=0):
        """True in, False out, None undecided. `subject` is ("kind", id) or ("thing", id)."""
        if depth >= DEPTH or not isinstance(tree, dict):
            return None
        is_thing, i = subject[0] == "thing", subject[1]
        if isinstance(tree.get("class"), str):
            return self.named(ident(tree["class"]), subject, depth)
        if isinstance(tree.get("thing"), str):
            return ident(tree["thing"]) == i if is_thing else None
        if isinstance(tree.get("and"), list) or isinstance(tree.get("or"), list):
            both = isinstance(tree.get("and"), list)
            found = [self.verdict(x, subject, depth + 1) for x in tree["and" if both else "or"]]
            if (not both) in found:
                return not both
            return None if None in found else both
        if "not" in tree:
            found = self.verdict(tree["not"], subject, depth + 1)
            return None if found is None else not found
        if isinstance(tree.get("oneOf"), list):
            return i in [ident(x) for x in tree["oneOf"]] if is_thing else None
        if isinstance(tree.get("property"), dict):
            part = tree["property"]
            value = self.value(i, part.get("name")) if is_thing else None
            # A kind has no values, and a thing without one is not known to fail: both are undecided.
            if value is None or part.get("op") not in ("is", "less", "more", "between", "contains"):
                return None
            return holds(part["op"], value, plain(part.get("value")), plain(part.get("to")))
        kind = next((k for k in QUANTIFIERS if isinstance(tree.get(k), dict)), None)
        if kind is None or not isinstance(tree[kind].get("relation"), str):
            return None
        part = tree[kind]
        to = part.get("to") if isinstance(part.get("to"), dict) else None
        return self.restriction(kind, ident(part["relation"]), to, part.get("n"), subject, depth)

    def named(self, cls, subject, depth):
        if cls in (self.classes(subject[1]) if subject[0] == "thing" else self.lineage(subject[1])):
            return True
        # A defined class holds what its definition holds; a named one only what is told to be one.
        definition = self.definition(cls)
        return self.verdict(definition, subject, depth + 1) if definition else False

    def fillers(self, relation, subject):
        """What a subject has of a word: the other ends, those when that is all of them, and the things among them."""
        if subject[0] == "thing":
            # A thing is known: what the Box has is all it has.
            ends = self.related(subject[1], relation)
            return [("thing", e) for e in ends], [("thing", e) for e in ends], ends
        told = [s for k in sorted(self.lineage(subject[1])) for s in self.sentences.get(k, []) if s[0] == relation]
        some = [("kind", s[2]) for s in told if s[1] in ("some", "atLeast", "exactly") and s[2]]
        values = [s[2] for s in told if s[1] == "value" and s[2]]
        onlys = [("kind", s[2]) for s in told if s[1] == "only" and s[2]]
        return some + [("thing", v) for v in values], onlys or None, values

    def restriction(self, kind, relation, to, n, subject, depth):
        some, only, values = self.fillers(relation, subject)
        closed = subject[0] == "thing"

        def fits_(filler):
            return True if to is None else self.verdict(to, filler, depth + 1)
        if kind == "value":
            if not isinstance((to or {}).get("thing"), str):
                return None
            return True if ident(to["thing"]) in values else (False if closed else None)
        if kind == "some":
            if any(fits_(f) is True for f in some):
                return True
            if only is not None:
                answers = [fits_(f) for f in only]
                if all(a is False for a in answers):
                    return False
                # Closed, and one of the closure's ends is of the set: a thing has that one.
                if closed and True in answers:
                    return True
            return None
        if kind == "only":
            if any(fits_(f) is False for f in some):
                return False
            if only is not None:
                answers = [fits_(f) for f in only]
                if all(a is True for a in answers):
                    return True
                if closed and False in answers:
                    return False
            return None
        n = int(n) if isinstance(n, (int, float)) and not isinstance(n, bool) and n == int(n) else 0
        count = len({f for f in some if fits_(f) is True})
        if kind == "atLeast" and count >= n:
            return True
        if not closed:
            # A kind's named ends say which, not how many.
            return None
        return {"atLeast": False, "atMost": count <= n, "exactly": count == n}[kind]


def members(box):
    """(class, thing) for every thing the Box does not say is of a defined class, and its definition does."""
    classify = Classifier(box)
    for cls in sorted(box.items):
        definition = classify.definition(cls)
        if not definition:
            continue
        for thing in sorted(box.items):
            if thing not in box.classes and cls not in box.classes_of(thing) and classify.verdict(definition, ("thing", thing)) is True:
                yield cls, thing


def classes(box):
    """Each thing's classes, told or worked out, and all those are a kind of: what a table of classes lists."""
    found = {i: box.classes_of(i) for i in box.items}
    for cls, thing in members(box):
        found[thing] = found[thing] | {cls} | box.kinds_of(cls)
    return found
