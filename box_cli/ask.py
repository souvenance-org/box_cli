"""Look-ups in a Box by its own names: members, ranking, value and related, as Ask's on the device (Souvenance
App/Ask/AskTools.swift, Design/Intelligence.md §2), the one search (Format.md §7) and the model. Pure: a `Desk` is
given a Box and reads no file. Each look-up returns (fact, hint): what the Box says, or, when it found no fact (a name
the Box does not have), what to try.

Where it departs from the app: no list of 24 names (that fits a small model's instructions), a look-up lists 200
titles and a ranking all it ranked (the app 40 and 10), a property that is not the Box's is said so, a relation is
also found by its backward word, and one with a word of its own not by "is related to" as well, "is" compares any kind
of value, a value is written as the Box has it, not in a locale's way, and `value` without a property and `related`
without a relation give all the thing has."""
import collections
import datetime
import re
import unicodedata

from .box import READS, plain, several, types, uid
from .html import reading
from .validate import fits

LISTED = 200
ITEM, TYPE = "item:", "type:"       # a type of item in place of a class, a built-in relation type in place of a word
NOT_WORDS = {"instance_of", "subclass_of", "reacted_with"}


def folded(text):
    """Without case and accents, as a name is compared."""
    return "".join(c for c in unicodedata.normalize("NFD", str(text)) if unicodedata.category(c) != "Mn").casefold().strip()


def natural(text):
    """Order by title as a person reads it: Apollo 9 before Apollo 11."""
    return [int(p) if p.isdigit() else folded(p) for p in re.split(r"(\d+)", str(text))]


def whole(part, text):
    """Whether `part` stands in `text` as whole words."""
    return re.search(r"(?<![^\W_])" + re.escape(part) + r"(?![^\W_])", text) is not None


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


def kind_of(value):
    """The kind a value without a row has, by what it is; a list's is its first value's."""
    value = several(value)[0]
    if isinstance(value, bool):
        return "yes_no"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    return "date" if instant(value) is not None else "text"


def shown(value, unit=None):
    """A value for the answer: yes or no, several with commas, the unit after it."""
    if isinstance(value, list):
        return ", ".join(shown(v, unit) for v in value)
    if isinstance(value, bool):
        return "yes" if value else "no"
    return text(value) + (f" {unit}" if unit else "")


def comparisons(kind):
    """The comparisons a kind of property takes, the first the one it starts with (AskCondition.comparisons)."""
    if kind in ("integer", "number", "decimal", "money", "duration"):
        return ["more", "less", "is"]
    if kind in ("date", "time"):
        return ["less", "more", "is"]
    if kind == "yes_no":
        return ["is"]
    return ["contains", "is"]


def holds(comparison, value, asked):
    """Whether a value meets a comparison (Comparison.holds); several values: any one of them."""
    if isinstance(value, list):
        return any(holds(comparison, v, asked) for v in value)
    if comparison == "contains":
        return text(asked).casefold() in text(value).casefold()
    a, v = order(asked), order(value)
    if comparison == "is":
        return (type(asked) is type(value) and asked == value) or text(asked).casefold() == text(value).casefold() \
            or (a is not None and a == v)
    if a is None or v is None:
        return False
    return v < a if comparison == "less" else v > a


def parse(written, kind):
    """What was written, as `kind` (PropertyValue.parse): None when it does not read so ("three" as a number)."""
    s = written.strip()
    if kind in ("integer", "number"):
        try:
            return int(s)
        except ValueError:
            pass
        try:
            found = float(s.replace(",", ".")) if kind == "number" else None
        except ValueError:
            return None
        return found if found is not None and found == found and abs(found) != float("inf") else None
    if kind == "date":
        return s if instant(s) is not None else None
    if kind in ("decimal", "money"):
        return s.replace(",", ".") if fits(s.replace(",", "."), "decimal") else None
    if kind in ("time", "duration"):
        return s if fits(s, kind) else None
    return s or None


def listed(titles):
    return ", ".join(titles[:LISTED]) + (f", and {len(titles) - LISTED} more" if len(titles) > LISTED else "")


class Desk:
    """A Box as the look-ups see it: its kinds, properties and relation words by name."""

    def __init__(self, box):
        self.box = box
        self.name = str(box.memory.get("name") or box.root_name)
        self.things = sorted((i for i in box.items if i not in box.classes), key=self._by_title)
        counts = collections.Counter(str(box.items[i]["meta"]["type"]) for i in self.things)
        # What can be asked of: the Box's classes, then the types of item it holds, those it has most of first.
        self.kinds = [(c, self.title(c)) for c in sorted(box.classes, key=self._by_title)] \
            + [(ITEM + t, t) for t, _ in sorted(counts.items(), key=lambda p: (-p[1], p[0]))]

        self.properties = {}        # name → {name, kind, unit}: the properties items have, the kind as the row says
        for i in sorted(box.items):
            for name, value in self.values(i).items():
                if name not in self.properties:
                    row = box.by_label.get(name) or {}
                    unit = row.get("unit").strip() if isinstance(row.get("unit"), str) else ""
                    self.properties[name] = {"name": name, "kind": row.get("value") or kind_of(value), "unit": unit or None}
        self.properties = {n: self.properties[n] for n in sorted(self.properties, key=natural)}

        # A relation between two items, read from either end. Its word is its row, else its own label, else its type.
        self.words, self.out, self.back = {}, collections.defaultdict(list), collections.defaultdict(list)
        for r in sorted(box.relations, key=lambda r: uid(r["id"])):
            ends = uid(r["from"]), uid(r.get("to") or "")
            if r.get("quantifier") or not all(e in box.items for e in ends) or NOT_WORDS & set(types(r)):
                continue
            primary = next((t for t in [r.get("type")] + types(r) if t in READS), "related")
            label = r.get("label") if isinstance(r.get("label"), str) and r.get("label") else None
            key = uid(r["relation"]) if r.get("relation") else label or TYPE + primary
            # A relation with a word of its own is "related" underneath (Format.md §6): it is found by its word only.
            keys = {key} | ({label} if label else {TYPE + t for t in types(r) if t in READS} if key.startswith(TYPE) else set())
            self.out[ends[0]].append((keys, ends[1]))
            self.back[ends[1]].append((keys, ends[0]))
            word = self.words.setdefault(key, {"label": str(reading(box, r, False)), "inverse": str(reading(box, r, True)),
                                               "row": box.row_of(r), "count": 0})
            word["count"] += 1

    def title(self, i):
        return str(self.box.items[i]["meta"]["title"])

    def _by_title(self, i):
        return natural(self.title(i)), i

    def values(self, i):
        """An item's properties, each as the format reads it; what is no value is left out."""
        found = self.box.items[i]["meta"].get("properties")
        return {n: plain(v) for n, v in found.items() if plain(v) is not None} if isinstance(found, dict) else {}

    def subjects(self, kind):
        """What a question is asked of: the class's members by title; a class without any (a model of kinds alone)
        its kinds, those that have none of their own."""
        box = self.box
        if kind.startswith(ITEM):
            return [i for i in self.things if box.items[i]["meta"]["type"] == kind[len(ITEM):]]
        things = [i for i in self.things if kind in box.classes_of(i)]
        if things:
            return things
        below = {c for c in box.classes if kind in box.kinds_of(c)}
        parents = {p for c in below for p in box.kind_of.get(c, [])}
        return sorted((c for c in below - parents if not box.items[c]["meta"].get("definition")), key=self._by_title)

    def _kind(self, name):
        return next(((i, t) for i, t in self.kinds if folded(t) == folded(name)), None)

    def _property(self, name):
        return next((p for p in self.properties.values() if folded(p["name"]) == folded(name)), None)

    def _words(self, name):
        """The words of that name, each a key: by how it reads forwards, else backwards."""
        asked = folded(name)
        return [k for k, w in self.words.items() if folded(w["label"]) == asked] \
            or [k for k, w in self.words.items() if folded(w["inverse"]) == asked and not w["inverse"].startswith("←")]

    def word_titles(self):
        return sorted({w["label"] for w in self.words.values()}, key=natural)

    def _ends(self, i, keys, backwards=False):
        seen = set()
        found = [o for ks, o in (self.back if backwards else self.out)[i] if ks & set(keys) and not (o in seen or seen.add(o))]
        return sorted((self.title(o) for o in found), key=natural)

    def _thing(self, name, has):
        """A thing by its name: the same title first, then the shortest title that has the name as whole words
        ("Apollo 11" is "Apollo 11 – first landing", never "Apollo 1"), then the longest title the name has. Several
        share a name's words (a mission and the page about it): the one that `has` what is asked."""
        asked = folded(name)
        if not asked:
            return None
        titles = [(i, folded(self.title(i))) for i in self.things]
        titles = [(i, t) for i, t in titles if t]
        named = [i for i, t in titles if t == asked] \
            + [i for i, t in sorted(titles, key=lambda p: len(p[1])) if t != asked and whole(asked, t)] \
            + [i for i, t in sorted(titles, key=lambda p: -len(p[1])) if t != asked and not whole(asked, t) and whole(t, asked)]
        return next((i for i in named if has(i)), named[0] if named else None)

    def _no_kind(self, name):
        return None, f"This Box has no kind named {name}. Its kinds: {', '.join(t for _, t in self.kinds)}."

    def _no_property(self, name):
        return None, f"This Box has no property named {name}. Its properties: {', '.join(self.properties) or '(none)'}."

    def members(self, kind="", property="", comparison="", value=""):
        """The things of one kind, and how many; only those whose property meets a condition, when one is given."""
        found = self._kind(kind)
        if not found:
            return self._no_kind(kind)
        kind_id, said = found
        subjects = self.subjects(kind_id)
        if property.strip() and folded(property) != "none":
            p = self._property(property)
            if not p:
                return self._no_property(property)
            written = value.strip()
            if p["kind"] == "yes_no":
                if written.lower() not in ("yes", "no", "true", "false"):
                    return None, f"{p['name']} is yes or no. Call members again with the value yes or no."
                comparison, asked = "is", written.lower() in ("yes", "true")
            else:
                allowed = comparisons(p["kind"])
                comparison = comparison.strip().lower() if comparison.strip().lower() in allowed else allowed[0]
                asked = parse(written, p["kind"])
                if asked is None:
                    return None, (f"{written or 'That'} does not read as {p['name']}. Call members again with the comparison "
                                  "is, more or less and the value alone: a number as digits, a date as YYYY-MM-DD.")
            said += f", {p['name']} {comparison} {shown(asked, p['unit'])}"
            subjects = [i for i in subjects if p["name"] in self.values(i) and holds(comparison, self.values(i)[p["name"]], asked)]
        titles = [self.title(i) for i in subjects]
        return f"{said}: {len(titles)} in this Box" + (f": {listed(titles)}." if titles else "."), None

    def ranking(self, kind="", property=""):
        """The things of one kind by a number or date property, the highest first, each with its value."""
        found, p = self._kind(kind), self._property(property)
        if not found:
            return self._no_kind(kind)
        if not p:
            return self._no_property(property)
        ranked = [(order(v), self.title(i), v) for i in self.subjects(found[0]) for v in [self.values(i).get(p["name"])]
                  if v is not None and order(v) is not None]
        ranked.sort(key=lambda r: -r[0])        # stable: equal values stay by title
        if not ranked:
            return f"No {found[1]} in this Box has a {p['name']} that can be ranked.", None
        date = p["kind"] == "date"
        rows = [f"{n}. {title} ({shown(v, p['unit'])})" for n, (_, title, v) in enumerate(ranked, 1)]
        return (f"{found[1]} by {p['name']}, {'the latest' if date else 'the highest'} first: {listed(rows)}. "
                f"The {'earliest' if date else 'lowest'} {p['name']} is {ranked[-1][1]}'s ({shown(ranked[-1][2], p['unit'])}). "
                f"{len(ranked)} have one."), None

    def value(self, thing="", property=""):
        """One property of one named thing; all it has when no property is named."""
        p = self._property(property)
        i = self._thing(thing, lambda i: p["name"] in self.values(i) if p else bool(self.values(i)))
        if i is None:
            return None, f"This Box has nothing named {thing}. Give the name of one thing the question names."
        if not property.strip():
            has = [f"{n}: {shown(v, self.properties[n]['unit'])}" for n, v in sorted(self.values(i).items(), key=lambda p: natural(p[0]))]
            return f"{self.title(i)}, {'; '.join(has)}." if has else f"This Box has no property for {self.title(i)}.", None
        if not p:
            return self._no_property(property)
        if p["name"] not in self.values(i):
            return f"This Box has no {p['name']} for {self.title(i)}.", None
        return f"{self.title(i)}, {p['name']}: {shown(self.values(i)[p['name']], p['unit'])}.", None

    def related(self, thing="", relation=""):
        """The other things related to one named thing by a relation, each end the way the word reads: "Apollo 11
        flew Columbia" is not "Columbia flew Apollo 11"."""
        every = not relation.strip()
        keys = list(self.words) if every else self._words(relation)
        i = self._thing(thing, lambda i: bool(self._ends(i, keys) or self._ends(i, keys, True)))
        if i is None:
            return None, f"This Box has nothing named {thing}. Give the name of one thing the question names."
        if every:
            # Every word the thing has, a sentence each way.
            facts = [fact for label in self.word_titles() for fact in [self.related(self.title(i), label)[0]] if fact]
            return " ".join(facts) if facts else f"Nothing is related to {self.title(i)} in this Box.", None
        if not keys:
            return None, f"This Box has no relation named {relation}. Its relations: {', '.join(self.word_titles()) or '(none)'}."
        word, title = self.words[keys[0]]["label"], self.title(i)
        out, back = self._ends(i, keys), self._ends(i, keys, True)
        if not out and not back:
            # A relation is reached for where a property was asked: say which this thing has.
            has = ", ".join(self.values(i))
            return None, f"Nothing is related to {title} by {word}." \
                + (f" If the question asks for a property of {title} ({has}), call the value tool." if has else "")
        facts = ([f"{title} {word}: {listed(out)} ({len(out)})."] if out else []) \
            + ([f"{listed(back)} ({len(back)}) {word} {title}."] if back else [])
        return " ".join(facts), None

    def search(self, query=""):
        """The one search (Format.md §7, Node.matches): the items a query occurs in, ignoring case, in the title, note,
        link, tags, file name, the text in a photo, a voice memo's transcript or a text property; newest first."""
        needle = query.strip().casefold()

        def fields(item):
            meta = item["meta"]
            inner = lambda key, name: (meta.get(key) or {}).get(name) if isinstance(meta.get(key), dict) else None
            tags = meta.get("tags") if isinstance(meta.get("tags"), list) else []
            return [meta.get("title"), meta.get("note"), meta.get("originalURL"), " ".join(t for t in tags if isinstance(t, str)),
                    item["path"].rsplit("/", 1)[-1], inner("media", "text"), inner("audio", "transcript"),
                    " ".join(v for v in self.values(item["id"]).values() if isinstance(v, str))]

        found = [i for i, item in self.box.items.items() if any(isinstance(f, str) and needle in f.casefold() for f in fields(item))]
        found.sort(key=lambda i: (instant(self.box.items[i]["meta"].get("created")) or 0, i), reverse=True)

        def line(i):
            classes = sorted((self.title(c) for c in self.box.is_a.get(i, []) if c in self.box.items), key=natural)
            return f"{self.title(i)} ({', '.join(classes) or self.box.items[i]['meta']['type']})"

        said = f'"{query.strip()}": {len(found)} in this Box'
        return said + (f": {listed([line(i) for i in found])}." if found else "."), None

    def model(self):
        """What the Box has: its kinds with their properties, and its relation words."""
        box = self.box

        def described(p):
            return f"{p['name']} ({p['kind']}{', ' + p['unit'] if p['unit'] else ''})"

        lines = [f"Box: {self.name}. {len(box.items)} items, {sum(w['count'] for w in self.words.values())} relations between them."]
        if isinstance(box.memory.get("license"), str) and box.memory["license"]:
            lines.append(f"License: {box.memory['license']}")
        lines.append("Kinds of things (a class, or a type of item), with how many there are and their properties:")
        for kind, title in self.kinds:
            subjects = self.subjects(kind)
            names = {n for i in subjects for n in self.values(i)}
            above = "" if kind.startswith(ITEM) else ", ".join(sorted((self.title(c) for c in box.kind_of.get(kind, []) if c in box.items), key=natural))
            lines.append(f"- {title}{' (a type of item)' if kind.startswith(ITEM) else ''}: {len(subjects)}"
                         + (f"; is a kind of {above}" if above else "")
                         + (f"; {', '.join(described(p) for p in self.properties.values() if p['name'] in names)}" if names else ""))
        lines.append("Relations between things (how the word reads backwards; from → to; how many):")
        for label in self.word_titles():
            words = [w for w in self.words.values() if w["label"] == label]
            row = next((w["row"] for w in words if w["row"]), None) or {}
            ends = [self.title(uid(row[k])) if row.get(k) and uid(row[k]) in box.items else "anything" for k in ("domain", "range")]
            lines.append(f"- {label} ({words[0]['inverse']}; {ends[0]} → {ends[1]}; {sum(w['count'] for w in words)}"
                         + "".join(f"; {c}" for c in ("symmetric", "transitive", "functional") if row.get(c) is True) + ")")
        if not self.words:
            lines.append("(none)")
        return "\n".join(lines), None
