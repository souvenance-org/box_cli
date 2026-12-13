"""Look-ups in a Box by its own names: members, ranking, value and related, as Ask's on the device (Souvenance
App/Ask/AskTools.swift, Design/Intelligence.md §2), the one search (Format.md §7) and the model. Pure: a `Desk` is
given a Box and reads no file. Each look-up returns (fact, hint): what the Box says, or, when it found no fact (a name
the Box does not have), what to try.

Where it departs from the app: no list of 24 names (that fits a small model's instructions), a look-up lists 200
titles and a ranking all it ranked (the app 40 and 10), a property that is not the Box's is said so, a relation is
also found by its backward word, and one with a word of its own not by "is related to" as well, "is" compares any kind
of value, a value is written as the Box has it, not in a locale's way, and `value` without a property and `related`
without a relation give all the thing has.

Two look-ups are not Ask's but box-cli's own, for a reader that has these tools and not the files: `show`, all the Box
holds of one item (its note, its text, a link's address, its sources, a class's rule and the sentences about it), and
`path`, the shortest chain of relations between two items (`chain`, which the `path` command uses too)."""
import collections
import datetime
import json
import re
import unicodedata
from html import unescape

from .box import READS, plain, reads, several, types, uid
from .classify import INVERSE, QUANTIFIERS, Classifier, holds, instant, number, order, quantifier, text
from .html import reading, rtf
from .jsonld import link_url
from .validate import fits

LISTED = 200
SHOWN = 4000        # the characters of an item's own text that show gives
TEXTS = ("md", "markdown", "txt", "rtf", "csv", "tsv", "ics", "vcf", "vcard")
ITEM, TYPE = "item:", "type:"       # a type of item in place of a class, a built-in relation type in place of a word
NOT_WORDS = {"instance_of", "subclass_of", "reacted_with"}
IS_A = {"instance_of", "subclass_of"}
COMPARES = {"is": "is", "less": "is less than", "more": "is more than", "contains": "contains", "empty": "has no value"}
COUNTS = {"atLeast": "at least", "atMost": "at most", "exactly": "exactly"}


def folded(text):
    """Without case and accents, as a name is compared."""
    return "".join(c for c in unicodedata.normalize("NFD", str(text)) if unicodedata.category(c) != "Mn").casefold().strip()


def natural(text):
    """Order by title as a person reads it: Apollo 9 before Apollo 11."""
    return [int(p) if p.isdigit() else folded(p) for p in re.split(r"(\d+)", str(text))]


def whole(part, text):
    """Whether `part` stands in `text` as whole words."""
    return re.search(r"(?<![^\W_])" + re.escape(part) + r"(?![^\W_])", text) is not None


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


def cut(words, most=SHOWN):
    words = words.strip()
    return words if len(words) <= most else f"{words[:most].rstrip()}… ({len(words) - most} more characters)"


def chain(box, start, goal, classes=False):
    """The shortest chain of relations from one item to another: (relation, whether it is read backwards, the item it
    leads to) a step, none from an item to itself, None when nothing joins them. Both directions of every relation
    between two items; "is a" and "is a kind of" only when `classes`."""
    steps = collections.defaultdict(list)
    for r in sorted(box.relations, key=lambda r: uid(r["id"])):
        ends = uid(r["from"]), uid(r.get("to") or "")
        if all(e in box.items for e in ends) and (classes or not IS_A & set(types(r))):
            steps[ends[0]].append((r, False, ends[1]))
            steps[ends[1]].append((r, True, ends[0]))
    came, todo = {start: None}, collections.deque([start])     # breadth first: the first way found is a shortest
    while todo and goal not in came:
        here = todo.popleft()
        for r, backwards, there in steps[here]:
            if there not in came:
                came[there] = (here, r, backwards)
                todo.append(there)
    if goal not in came:
        return None
    found, here = [], goal
    while came[here]:
        before, r, backwards = came[here]
        found.append((r, backwards, here))
        here = before
    return found[::-1]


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

    def _named(self, name, among):
        """Those of `among` a name fits, the likeliest first: the same title, then the shortest title that has the name
        as whole words ("Apollo 11" is "Apollo 11 – first landing", never "Apollo 1"), then the longest title the
        name has."""
        asked = folded(name)
        if not asked:
            return []
        titles = [(i, folded(self.title(i))) for i in among]
        titles = [(i, t) for i, t in titles if t]
        return [i for i, t in titles if t == asked] \
            + [i for i, t in sorted(titles, key=lambda p: len(p[1])) if t != asked and whole(asked, t)] \
            + [i for i, t in sorted(titles, key=lambda p: -len(p[1])) if t != asked and not whole(asked, t) and whole(t, asked)]

    def _thing(self, name, has):
        """A thing by its name (`_named`). Several share a name's words (a mission and the page about it): the one
        that `has` what is asked."""
        named = self._named(name, self.things)
        return next((i for i in named if has(i)), named[0] if named else None)

    def _item(self, name):
        """Any item by its id or its name, a class too: (the item, the others that have exactly its name, None), a
        class before a thing of the same name. A name that is no title and fits several is not guessed at:
        (None, [], a hint that names them). `value` and `related` can tell such items apart by what is asked; here
        nothing is."""
        if uid(name.strip()) in self.box.items:
            return uid(name.strip()), [], None
        named = self._named(name, sorted(self.box.classes, key=self._by_title) + self.things)
        exact = [i for i in named if folded(self.title(i)) == folded(name)]
        if exact or len(named) == 1:
            return (exact or named)[0], exact[1:], None
        if not named:
            return None, [], (f"This Box has nothing named {name}. Give the name of a thing or a class as model, members or "
                              "search write it, or its id.")
        return None, [], (f"Several items have {name.strip()} in their name: {listed([self._called(i) for i in named])}. "
                          "Give the whole name of one of them, or its id.")

    def _called(self, i):
        """An item as a list names it apart from others: its title, with its classes or its type of item."""
        classes = sorted((self.title(c) for c in self.box.is_a.get(i, []) if c in self.box.items), key=natural)
        return f"{self.title(i)} ({', '.join(classes) or self.box.items[i]['meta']['type']})"

    def _reads(self, r, backwards):
        """How a relation reads from one end; a row without a word reads as its type does."""
        return str(reading(self.box, r, backwards) or reads(r, backwards))

    def _title(self, i):
        """The title of an id a rule or a relation names; one that is not in the Box is said so."""
        i = uid(i) if isinstance(i, str) else ""
        return self.title(i) if i in self.box.items else "(not in this Box)"

    def _word(self, key):
        """A relation as a rule names it (a row's id, a word, `type:` a built-in one, `inverse:` its other end), read."""
        back = key.startswith(INVERSE)
        key = key[len(INVERSE):] if back else key
        if key.startswith(TYPE):
            label, inverse = READS.get(key[len(TYPE):], (key[len(TYPE):], None))
        else:
            row = self.box.rows.get(uid(key)) or {}
            label, inverse = row.get("label") or key, row.get("inverse")
        return (inverse or f"← {label}") if back else label

    def _said(self, tree, depth=0):
        """A set expression (a definition, a condition: Format.md §4) in words. A part that does not read is said so,
        never left out: what is left of a rule would say something else."""
        unread = "(a part that cannot be read)"
        if not isinstance(tree, dict) or depth > 12:
            return unread
        if isinstance(tree.get("class"), str):
            return f"a {tree['class'][len(ITEM):]}" if tree["class"].startswith(ITEM) else self._title(tree["class"])
        if isinstance(tree.get("thing"), str):
            return self._title(tree["thing"])
        for joiner in ("and", "or"):
            if isinstance(tree.get(joiner), list):
                parts = [self._said(x, depth + 1) for x in tree[joiner]]
                said = f" {joiner} ".join(parts) or unread
                return f"({said})" if depth and len(parts) > 1 else said
        if "not" in tree:
            return f"not {self._said(tree['not'], depth + 1)}"
        if isinstance(tree.get("oneOf"), list):
            return "one of " + (", ".join(self._title(x) for x in tree["oneOf"]) or "nothing")
        if isinstance(tree.get("property"), dict):
            part = tree["property"]
            name = str(part.get("name") or "")
            name = name[len(ITEM):] if name.startswith(ITEM) else name
            unit = (self.box.by_label.get(name) or {}).get("unit")
            value = lambda key: shown(plain(part.get(key)), unit) if plain(part.get(key)) is not None else "?"
            if part.get("op") == "between":
                return f"{name} is between {value('value')} and {value('to')}"
            if part.get("op") == "empty":
                return f"{name} {COMPARES['empty']}"
            return f"{name} {COMPARES.get(part.get('op'), part.get('op'))} {value('value')}"
        kind = next((k for k in QUANTIFIERS if isinstance(tree.get(k), dict)), None)
        if kind is None or not isinstance(tree[kind].get("relation"), str):
            return unread
        part = tree[kind]
        to = self._said(part["to"], depth + 1) if isinstance(part.get("to"), dict) else None
        return self._restricted(self._word(part["relation"]), kind, part.get("n"), to)

    @staticmethod
    def _restricted(word, kind, n, to):
        """A word with its quantifier and what it leads to: "has topping only Tomato", "has base exactly 1 Base"."""
        if kind == "value":
            return f"{word} {to or '(nothing named)'}"
        if kind in COUNTS:
            return f"{word} {COUNTS[kind]} {text(n) if isinstance(n, (int, float)) and not isinstance(n, bool) else '?'}" + (f" {to}" if to else "")
        return f"{word} {kind} {to or 'thing'}"

    def _text(self, item):
        """An item's own text, when its file is one of text: RTF as its words, anything else as it is written."""
        extension = item["path"].rsplit(".", 1)[-1].lower() if "." in item["path"] else ""
        if extension not in TEXTS:
            return None
        written = self.box.read(item["path"]).decode("utf-8", "replace")
        if extension == "rtf":
            try:
                written = re.sub(r"\n{2,}", "\n", unescape(re.sub(r"<[^>]+>", "", rtf(written))))     # a paragraph a line
            except Exception:      # never fail on RTF (plan 4.4)
                written = re.sub(r"\\[a-z]+-?\d* ?|[{}]", "", written)
        return written.strip() or None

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

    def show(self, thing=""):
        """All the Box holds of one item, a class too: what it is, its note, a link's address, its values, its own
        text, its relations with their notes and values, the sources it cites with their addresses, and for a class
        its rule, its conditions and the sentences about it."""
        box = self.box
        i, same, hint = self._item(thing)
        if i is None:
            return None, hint
        item, title = box.items[i], self.title(i)
        meta = item["meta"]
        is_class = i in box.classes
        titles = lambda ids: sorted((self.title(c) for c in ids if c in box.items), key=natural)
        lines = [title]
        if is_class:
            lines.append("A class: a kind of thing, not one of the things.")
            above, below = titles(box.kind_of.get(i, [])), titles(c for c in box.classes if i in box.kind_of.get(c, []))
            if above:
                lines.append(f"Is a kind of: {', '.join(above)}")
            if below:
                lines.append(f"Has the kinds: {listed(below)}")
        if titles(box.is_a.get(i, [])):
            lines.append(f"Is a: {', '.join(titles(box.is_a[i]))}")
        lines.append(f"Type of item: {meta['type']}; id {i}; file {item['path']}")

        if is_class:
            written = [t for t in self.things if i in box.classes_of(t)]
            lines.append(f'Members written "is a": {len(written)} (the members tool lists them)')
            classify = Classifier(box)
            if isinstance(meta.get("definition"), dict):
                lines.append(f"Rule: a {title} is exactly {self._said(meta['definition'])}")
                verdicts = {t: classify.verdict(meta["definition"], ("thing", t)) for t in self.things if t not in written}
                found = [t for t in self.things if verdicts.get(t) is True]
                more = f": {listed([self.title(t) for t in found])}" if found else ""
                lines.append(f"The rule finds {len(found)} more in this Box{more}. They follow from the facts; the Box does not write them.")
                unsure = sum(v is None for v in verdicts.values())
                if unsure:
                    # Never a silent no: a value that is not set, or a part of the rule this version does not read.
                    lines.append(f"The rule leaves {unsure} undecided: the Box does not say enough of them, or a part of the rule cannot be read here.")
            conditions = [c for c in meta.get("conditions") if isinstance(c, dict)] if isinstance(meta.get("conditions"), list) else []
            if conditions:
                lines.append(f"Every {title} also (the model's claim, not checked): " + "; ".join(self._said(c) for c in conditions))
            sentences = []
            for c in [i] + sorted(box.kinds_of(i) - {i}, key=self._by_title):
                for r in sorted(box.relations, key=lambda r: uid(r["id"])):
                    q = quantifier(r)
                    if q and uid(r["from"]) == c and c in box.items:
                        to = self._title(r["to"]) if r.get("to") else None
                        said = self._restricted(self._reads(r, False), q["kind"], q.get("n"), to)
                        sentences.append(f"- every {self.title(c)} {said}")
            if sentences:
                lines.append(f"Sentences about every {title} (the model's claim, not a fact about two things):")
                lines += sentences[:LISTED] + ([f"- and {len(sentences) - LISTED} more"] if len(sentences) > LISTED else [])

        if isinstance(meta.get("note"), str) and meta["note"].strip():
            lines.append(f"Note: {cut(meta['note'])}")
        address = link_url(box, item)
        if isinstance(address, str) and address:
            lines.append(f"{'Address' if meta['type'] == 'link' else 'Came from'}: {address}")
        for key, said in (("iri", "Its name elsewhere"), ("vocabulary", "From the vocabulary")):
            if isinstance(meta.get(key), str) and meta[key]:
                lines.append(f"{said}: {meta[key]}")
        dates = [f"{said} {meta[key]}" for key, said in (("created", "created"), ("modified", "changed"))
                 if isinstance(meta.get(key), str) and meta[key]]
        if dates:
            lines.append("Dates: " + "; ".join(dates))
        picture = meta["picture"].get("item") if isinstance(meta.get("picture"), dict) else None
        if isinstance(picture, str) and uid(picture) in box.items:
            lines.append(f"Its picture: {self.title(uid(picture))}")
        tags = [t for t in meta["tags"] if isinstance(t, str)] if isinstance(meta.get("tags"), list) else []
        if tags:
            lines.append(f"Tags: {', '.join(tags)}")
        values = self.values(i)
        if values:
            lines.append("Properties: " + "; ".join(f"{n}: {shown(v, self.properties[n]['unit'])}"
                                                    for n, v in sorted(values.items(), key=lambda p: natural(p[0]))))
        for key, name, said in (("media", "text", "Text in the picture"), ("audio", "transcript", "Transcript")):
            inner = meta[key].get(name) if isinstance(meta.get(key), dict) else None
            if isinstance(inner, str) and inner.strip():
                lines.append(f"{said}: {cut(inner)}")
        known = {"id", "type", "title", "note", "originalURL", "iri", "vocabulary", "created", "modified", "tags", "properties",
                 "definition", "conditions"} | ({"picture"} if isinstance(picture, str) and uid(picture) in box.items else set())
        other = {k: v for k, v in meta.items() if k not in known and v not in (None, "", [], {})}
        if other:
            lines.append("Other fields: " + "; ".join(f"{k}: {cut(v if isinstance(v, str) else json.dumps(v, ensure_ascii=False), 300)}"
                                                      for k, v in other.items()))
        own = self._text(item)
        if own and not (is_class and own == title):
            lines.append(f"Text ({item['path'].rsplit('/', 1)[-1]}):\n{cut(own)}")

        relations, sources = [], {}
        for r in sorted(box.relations, key=lambda r: uid(r["id"])):
            ends = uid(r["from"]), uid(r.get("to") or "")
            if quantifier(r) or not ends[1] or IS_A & set(types(r)):
                continue
            for backwards in (False, True):
                if ends[backwards] != i:
                    continue
                other_end = ends[not backwards]
                extra = [r["note"]] if isinstance(r.get("note"), str) and r["note"].strip() else []
                if isinstance(r.get("properties"), dict):
                    extra += [f"{n}: {shown(plain(v), (box.by_label.get(n) or {}).get('unit'))}"
                              for n, v in r["properties"].items() if plain(v) is not None]
                relations.append(f"- {title} {self._reads(r, backwards)} {self._title(other_end)}" + (f" ({'; '.join(extra)})" if extra else ""))
                # What the item rests on: what it cites, and what is the source for it.
                if other_end in box.items and (("cites" in types(r) and not backwards) or ("is_source_for" in types(r) and backwards)):
                    sources[other_end] = None
        if relations:
            lines.append(f"Relations ({len(relations)}):")
            lines += relations[:LISTED] + ([f"- and {len(relations) - LISTED} more"] if len(relations) > LISTED else [])
        if sources:
            lines.append(f"Sources ({len(sources)}):")
            for source in sorted(sources, key=self._by_title):
                at, note = link_url(box, box.items[source]), box.items[source]["meta"].get("note")
                lines.append(f"- {self.title(source)}: {at if isinstance(at, str) and at else 'no address'}"
                             + (f" ({cut(note, 300)})" if isinstance(note, str) and note.strip() else ""))
        elif not is_class and meta["type"] != "link":
            lines.append("Sources: none. The item cites nothing in this Box.")
        if same:
            lines.append(f"{len(same)} more in this Box {'has' if len(same) == 1 else 'have'} this name; show one by its id: "
                         + "; ".join(f"{self._called(j)}, id {j}" for j in same[:LISTED]))
        return "\n".join(lines), None

    def path(self, start="", end="", classes=""):
        """The shortest chain of relations between two items, a sentence a step. "Is a" and "is a kind of" join
        nearly everything, so they count only when `classes` says yes."""
        (a, _, hint), (b, _, other) = self._item(start), self._item(end)
        if a is None or b is None:
            return None, hint or other
        also = classes.strip().lower() in ("yes", "true", "1")
        found = chain(self.box, a, b, also)
        if found is None:
            return f"No chain of relations joins {self.title(a)} and {self.title(b)} in this Box" \
                + ("." if also else ', not counting "is a" and "is a kind of" (call path again with classes yes for those too).'), None
        if not found:
            return f"{self.title(a)} is where the chain starts and ends: it is one item.", None
        steps, here = [], a
        for r, backwards, there in found:
            q = quantifier(r)
            steps.append(f"{self.title(here)} {self._reads(r, backwards)} {self.title(there)}"
                         + (f" (a sentence about two classes, {q['kind']}: the model's claim, not a fact)" if q else ""))
            here = there
        return f"{self.title(a)} to {self.title(b)}, {len(steps)} {'step' if len(steps) == 1 else 'steps'}: " + ". ".join(steps) + ".", None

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

        classed = sum(r.get("type") in IS_A for r in box.relations)
        lines = [f"Box: {self.name}. {len(box.items)} items, {sum(w['count'] for w in self.words.values())} relations between them"
                 + (f", besides {classed} that say what kind of thing an item is (is a, is a kind of)." if classed else ".")]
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
