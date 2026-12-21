"""Run from the repository: python3 -m unittest discover tests"""
import contextlib
import glob
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile

import box_cli
from box_cli import cypher, diff, html, jsonld, record, sqlite, validate
from box_cli import box as box_module
from box_cli.ask import Desk
from box_cli.box import EXPORT, Box, uid
from box_cli.cli import main

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
from compare_jsonld import differences  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
SIBLINGS = os.path.dirname(os.path.dirname(HERE))     # box-fixtures and box-maker are cloned next to this repository
SAMPLE = os.path.join(SIBLINGS, "box-maker/sample/Box maker sample.mem")
APP_MADE = sorted(glob.glob(os.path.join(SIBLINGS, "box-fixtures/mem/*.mem")))
if not (os.path.exists(SAMPLE) and APP_MADE):
    raise RuntimeError(f"clone box-maker and box-fixtures next to this repository, in {SIBLINGS}")


def references(value):
    if isinstance(value, dict):
        if set(value) == {"@id"}:
            yield value["@id"]
        for v in value.values():
            yield from references(v)
    elif isinstance(value, list):
        for v in value:
            yield from references(v)


class BoxCliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)

    def box(self, files):
        """A Box folder from name → text; a sidecar is made for a (type, title, id) tuple under name + '.meta'."""
        folder = os.path.join(self.tmp, "Box")
        os.makedirs(folder, exist_ok=True)
        files = {"memory.json": json.dumps({"id": "B0", "name": "Box"}), **files}
        for name, text in files.items():
            with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
                f.write(text if isinstance(text, str) else json.dumps(text))
        return folder

    def rules(self, folder):
        return sorted(rule for rule, _, _ in validate.findings(Box(folder)) if rule != "W05")

    def test_the_sample_has_its_two_findings(self):
        found = validate.findings(Box(SAMPLE))
        self.assertEqual(sorted(rule for rule, _, _ in found), ["W01", "W05"])
        self.assertIn("Galileo Galilei orbits Earth", found[0][2])

    def test_the_sample_exports_78_entities_that_all_resolve(self):
        graph = json.loads(jsonld.export(Box(SAMPLE)))["@graph"]
        own = [e for e in graph if e["@id"].startswith(jsonld.NS)]
        # Plan 6.3's 56; how its items came in (the app and the action, every item says Souvenance); the three words'
        # other ends as properties of their own; Padua's reach in metres; the Souvenance profile; the Box id; the 12
        # standard terms the crate points to (RO-Crate at RECOMMENDED, Design/Interop.md I1); box-cli and its export (C8).
        # And what a catalogue asks, when the sample says it: an entity a subject, its audience, a level and their scale.
        said = box_module.catalogue(Box(SAMPLE).memory)
        asked = len(said.get("subjects", [])) + ("audience" in said) + len(said.get("level", [])) + ("level" in said)
        self.assertEqual((len(graph) - len(own) - asked, len(own)), (78, len(jsonld.OWN)))
        root = graph[1]
        mentioned = {m["@id"] for m in (root["mentions"] if isinstance(root["mentions"], list) else [root["mentions"]])}
        pointed = {r for e in graph for k, v in e.items() if k != "@id" for r in references({k: v})}
        # The metadata file too: it is the export's result.
        self.assertEqual({e["@id"] for e in graph} - pointed - mentioned, set(), "every entity is reached")
        inverse = next(e for e in graph if e["@id"] == "urn:souvenance:inverse:a0e991dd-3be8-53d9-969d-a41285de492b")
        self.assertEqual((inverse["rdfs:label"], inverse["owl:inverseOf"]), ("was visited by", {"@id": "urn:uuid:a0e991dd-3be8-53d9-969d-a41285de492b"}))
        self.assertTrue(all(e.get("rdfs:range", {}).get("@id", "").startswith(jsonld.XSD) for e in graph if "owl:DatatypeProperty" in e["@type"]))
        ids = {e["@id"] for e in graph}
        self.assertEqual(len(ids), len(graph))
        loose = {r for e in graph for r in references(e)} - ids
        self.assertTrue(all(r.startswith(("http://", "https://")) for r in loose), loose)
        jupiter = next(e for e in graph if e.get("name") == "Jupiter")
        self.assertEqual(jupiter["@type"], ["Thing", "urn:uuid:4cfc95f5-5330-5c65-ab41-7cda78e484e5"])
        self.assertEqual(jupiter["uuid:3b1f2c7d-ceb4-5d3d-af8d-d1e4e290fcf6"], 139820)
        visit = next(e for e in graph if e["@id"] == "urn:uuid:b8b2ded6-1580-5b3d-9185-531a41da3c66")
        self.assertEqual(visit["word"], {"@id": "urn:uuid:a0e991dd-3be8-53d9-969d-a41285de492b"})
        self.assertEqual(visit["uuid:89d7c1e3-a992-555e-8faa-7744442c1832"], 4200)

    def test_the_license_in_memory_json_is_the_crates(self):
        for license, written in [("https://creativecommons.org/licenses/by/4.0/", {"@id": "https://creativecommons.org/licenses/by/4.0/"}),
                                 ("Ask me first.", "Ask me first."), (None, {"@id": "#all-rights-reserved"})]:
            with self.subTest(license):
                memory = {"id": "B0", "name": "Box", **({"license": license} if license else {})}
                root = json.loads(jsonld.export(Box(self.box({"memory.json": memory}))))["@graph"][1]
                self.assertEqual(root.get("license"), written)

    def test_the_sender_is_the_crates_author(self):
        def graph(**memory):
            return {e["@id"]: e for e in json.loads(jsonld.export(Box(self.box({"memory.json": {"id": "B0", "name": "Box", **memory}}))))["@graph"]}
        orcid = "https://orcid.org/0000-0002-1825-0097"
        g = graph(madeBy="Anna", email="anna@example.org", orcid=orcid)
        self.assertEqual(g["./"]["author"], {"@id": orcid})
        self.assertEqual(g[orcid], {"@id": orcid, "@type": "Person", "name": "Anna", "email": "anna@example.org", "contactPoint": {"@id": "#contact"}})
        self.assertEqual((g["./"]["publisher"], g["#contact"]["email"]), ({"@id": orcid}, "anna@example.org"))
        self.assertEqual(graph(madeBy="Anna", orcid="0000-0002-1825-0097")["./"]["author"], {"@id": "#author"},
                         "an iD not written as its URL names nobody")
        self.assertNotIn("author", graph()["./"])
        # Where the sender belongs: an Organization, named by its ROR ID when there is one.
        g = graph(madeBy="Anna", affiliation="Utrecht University", ror="https://ror.org/04pp8hn57")
        self.assertEqual(g["#author"]["affiliation"], {"@id": "https://ror.org/04pp8hn57"})
        self.assertEqual(g["https://ror.org/04pp8hn57"], {"@id": "https://ror.org/04pp8hn57", "@type": "Organization", "name": "Utrecht University"})
        self.assertEqual(graph(madeBy="Anna", affiliation="A school", ror="04pp8hn57")["#author"]["affiliation"], {"@id": "#affiliation"},
                         "an ID not written as its URL names nothing")

    def test_the_context_file_is_the_table(self):
        with open(os.path.join(HERE, "..", "context.jsonld"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["@context"], jsonld.CONTEXT)

    def test_the_table_says_what_vocabulary_md_says(self):
        with open(os.path.join(HERE, "..", "vocabulary.md"), encoding="utf-8") as f:
            words = f.read()
        for term, meaning in jsonld.OWN.items():
            with self.subTest(term):
                self.assertIn(f"`{term}`", words)
                self.assertIn(meaning, words)

    def test_a_place_reads_alike_in_either_shape(self):
        feature = {"type": "Feature", "geometry": {"type": "Point", "coordinates": [3.5683, 51.4433]},
                   "properties": {"radius": 80, "name": "Lighthouse"}}
        before = {"lat": 51.4433, "lng": 3.5683, "radiusM": 80, "name": "Lighthouse"}
        self.assertEqual(box_module.place({"place": feature}), {"lat": 51.4433, "lng": 3.5683, "radiusM": 80})
        self.assertEqual(box_module.place({"place": before}), before)
        self.assertEqual(box_module.place({"place": {**feature, "geometry": {"type": "LineString"}}}), {"radiusM": 80}, "no point, no place")

        def crate(place):
            shutil.rmtree(os.path.join(self.tmp, "Box"), ignore_errors=True)
            sidecar = {"id": "P1", "type": "place", "title": "Lighthouse", "created": "2026-03-01T08:00:00+01:00", "place": place}
            graph = json.loads(jsonld.export(Box(self.box({"Lighthouse.place.json": {"id": "P1"}, "Lighthouse.place.json.meta.json": sidecar}))))["@graph"]
            return [e for e in graph if e["@id"].startswith("#geo-") or e.get("name") == "radius"], html.export(Box(os.path.join(self.tmp, "Box")))
        self.assertEqual(crate(feature), crate(before), "the crate and the page do not care which shape")

    def test_the_cypher_names_every_item_relation_and_word(self):
        box = Box(os.path.join(SIBLINGS, "Website/souvenance/research/apollo.mem")) if os.path.exists(
            os.path.join(SIBLINGS, "Website/souvenance/research/apollo.mem")) else Box(SAMPLE)
        lines = cypher.export(box).decode().splitlines()
        statements = lines[1:]
        self.assertTrue(lines[0].startswith("// ") and all(l.endswith(";") for l in statements))
        self.assertEqual(sum(l.startswith("MERGE (n:Souvenance:Item ") for l in statements), len(box.items))
        self.assertEqual(sum(l.startswith("MERGE (w:Souvenance:") for l in statements), len(box.rows))
        both = [r for r in box.relations if uid(r["from"]) in box.items and r.get("to") and uid(r["to"]) in box.items]
        self.assertEqual(sum("]->(b) SET r += " in l for l in statements), len(both))
        self.assertEqual(cypher.word_type("has commander"), "HAS_COMMANDER")
        self.assertEqual(cypher.word_type("wohnte in Köln?"), "WOHNTE_IN_KÖLN")
        self.assertEqual(cypher.name("odd `name`"), "`odd ``name```")

    def test_the_database_holds_the_box(self):
        import sqlite3
        box = Box(SAMPLE)
        path = os.path.join(self.tmp, "box.sqlite")
        with open(path, "wb") as f:
            f.write(sqlite.export(box))
        db = sqlite3.connect(path)
        self.addCleanup(db.close)
        self.assertEqual(db.execute("SELECT count(*) FROM items").fetchone()[0], len(box.items))
        self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
        views = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'view'")]
        self.assertEqual(len(views), len(box.classes), "a view per class")
        for view in views:
            db.execute(f"SELECT * FROM {sqlite.quote(view)}").fetchall()
        self.assertEqual(sqlite.literal("it's"), "'it''s'")
        self.assertEqual((sqlite.literal(True), sqlite.literal(8.1), sqlite.literal(None)), ("1", "8.1", "NULL"))

    def test_a_stray_hidden_file_beside_the_box_folder_is_ignored(self):
        # zip -r from the folder above can take its .DS_Store along: the Box is still the one folder.
        mem = os.path.join(self.tmp, "stray.mem")
        with zipfile.ZipFile(SAMPLE) as src, zipfile.ZipFile(mem, "w") as out:
            out.writestr(".DS_Store", b"\0")
            for info in src.infolist():
                out.writestr(info, src.read(info))
        box = Box(mem)
        self.assertEqual((box.prefix, box.memory.get("name")), (Box(SAMPLE).prefix, "Box maker sample"))

    def test_a_packed_box_unpacks_readable_by_everyone(self):
        # A web server serving the unpacked Box runs as another user: owner-only files would not open there.
        self.assertEqual(self.run_quiet("unpack", SAMPLE, self.tmp)[0], 0)
        folder = os.path.join(self.tmp, "Box maker sample")
        self.assertEqual(self.run_quiet("pack", folder)[0], 0)
        with zipfile.ZipFile(folder + ".mem") as z:
            self.assertEqual({oct(i.external_attr >> 16) for i in z.infolist()}, {oct(0o644)})

    def test_a_failed_export_in_place_leaves_the_box_as_it_was(self):
        mem = os.path.join(self.tmp, "sample.mem")
        shutil.copy(SAMPLE, mem)
        with open(mem, "rb") as f:
            before = f.read()
        real = zipfile.ZipFile.writestr
        def full_disk(self, *args, **kwargs):
            raise OSError(28, "No space left on device")
        zipfile.ZipFile.writestr = full_disk
        try:
            self.assertNotEqual(self.run_quiet("export", mem, "--in-place")[0], 0, "the CLI reports the failure")
        finally:
            zipfile.ZipFile.writestr = real
        with open(mem, "rb") as f:
            self.assertEqual(f.read(), before)
        self.assertFalse(os.path.exists(mem + ".partial"))

    def test_a_file_size_needs_no_reading(self):
        box = Box(SAMPLE)
        self.assertEqual({p: box.size(p) for p in box.content}, {p: len(box.read(p)) for p in box.content})

    # Files as Apple's apps write them, not as our scripts do: RTF with \uc0 and an emoji, a calendar with its time zone.
    APPLE_RTF = "{\\rtf1\\ansi\\ansicpg1252\\cocoartf2822\n\\f0\\fs24 \\cf0 \\uc0\\u8220 Hello\\u8221  from Caf\\'e9 \\u55357 \\u56832 \\par}"
    APPLE_ICS = "\r\n".join(["BEGIN:VCALENDAR", "BEGIN:VTIMEZONE", "TZID:Europe/Amsterdam", "BEGIN:DAYLIGHT",
                             "DTSTART:19810329T020000", "END:DAYLIGHT", "END:VTIMEZONE", "BEGIN:VEVENT",
                             "DTSTART;TZID=Europe/Amsterdam:20260712T140000", "DTEND;TZID=Europe/Amsterdam:20260712T170000",
                             "END:VEVENT", "END:VCALENDAR"])

    def test_rtf_as_apple_writes_it(self):
        self.assertEqual(html.rtf(self.APPLE_RTF), "<p>“Hello” from Café \U0001F600</p>")
        self.assertEqual(html.rtf("{\\rtf1\\uc1 a\\u55357?b\\par}"), "<p>a�b</p>", "half an emoji is a replacement character")
        folder = self.box({"Trip.rtf": self.APPLE_RTF, "Trip.rtf.meta.json": {"id": "N1", "type": "note", "title": "Trip"}})
        html.export(Box(folder))     # an emoji does not stop the page

    def test_a_calendar_with_its_time_zone(self):
        self.assertEqual(jsonld.ics_dates(self.APPLE_ICS), ("2026-07-12T14:00:00", "2026-07-12T17:00:00"))

    def test_a_table_with_semicolons(self):
        # Excel and Numbers write semicolons where a decimal is a comma; a tie, or one column, stays a comma.
        self.assertEqual(html.separator("csv", "Naam;Leeftijd\r\nOma;90\r\n"), ";")
        self.assertEqual((html.separator("csv", "a,b;c"), html.separator("csv", "alone"), html.separator("tsv", "a;b")), (",", ",", "\t"))
        self.assertEqual(html.separator("csv", "Plantings, 2021 to 2024\n\nSoort;SLG;MBN\nBeuk;1;2\n"), ";", "a title over the table")
        folder = self.box({"Leden.csv": "Naam;Leeftijd\nOma;90\n", "Leden.csv.meta.json": {"id": "D1", "type": "data", "title": "Leden"}})
        self.assertIn("<th>Naam</th><th>Leeftijd</th>", html.export(Box(folder)).decode())

    def test_a_time_without_a_zone_is_local_in_neo4j(self):
        self.assertEqual([cypher.when(t) for t in ("2026-07-12", "2026-07-12T14:00:00Z", "2026-07-12T14:00:00+02:00", "2026-07-12T14:00:00")],
                         ['date("2026-07-12")', 'datetime("2026-07-12T14:00:00Z")', 'datetime("2026-07-12T14:00:00+02:00")',
                          'localdatetime("2026-07-12T14:00:00")'])

    def test_the_version_is_pyprojects(self):
        import box_cli
        with open(os.path.join(HERE, "..", "pyproject.toml"), encoding="utf-8") as f:
            self.assertIn(f'version = "{box_cli.__version__}"', f.read(), "every export names box-cli's version")

    def test_the_w3id_pages_are_the_tables(self):
        import w3id_pages
        made = w3id_pages.files()
        for term in jsonld.OWN:
            self.assertIn(f'<tr id="{term}">', made["ns/index.html"].decode(), "ns#term must land on the term")
        self.assertEqual(json.loads(made["ns/vocabulary.jsonld"])["@graph"][1:], list(jsonld.definitions()))
        turtle = made["ns/vocabulary.ttl"].decode()
        for term in jsonld.OWN:
            self.assertIn(f"\nsouv:{term} a rdf:Property", turtle)
        profile = {e["@id"]: e for e in json.loads(made[w3id_pages.PROFILE_DIR + "/ro-crate-metadata.json"])["@graph"]}
        self.assertEqual((profile["#identifier"]["value"], profile["./"]["version"]), (jsonld.PROFILE, jsonld.PROFILE_VERSION))
        self.assertTrue(jsonld.PROFILE.endswith("/" + w3id_pages.PROFILE_DIR), "the profile's folder is its URI's path")
        site = os.path.join(SIBLINGS, "Website/souvenance")
        if os.path.isdir(site):     # the website's copy, when it is cloned beside this one
            for name, data in made.items():
                with open(os.path.join(site, name), "rb") as f:
                    self.assertEqual(f.read(), data, f"{name} is stale: python3 tools/w3id_pages.py ../Website/souvenance")

    def test_no_term_overrides_the_ro_crate_context(self):
        with open(os.path.join(HERE, "ro-crate-1.3-context.jsonld"), encoding="utf-8") as f:
            crate = json.load(f)["@context"]
        self.assertEqual(set(jsonld.CONTEXT) & set(crate), set())

    def test_new_kinds_fit(self):
        """The kinds written as strings: what fits and what does not, as BoxesCore reads them."""
        from box_cli.validate import fits
        good = {"decimal": ["12.50", "-3", "0.001"], "money": ["19.99"], "time": ["09:00", "23:59:59"],
                "duration": ["PT2H30M", "P3D", "P1DT12H", "PT45S", "PT1.5S"],
                "network": ["192.168.1.10", "10.0.0.0/8", "2001:db8::1", "08:00:2b:01:02:03"]}
        bad = {"decimal": ["12,50", "1e3", ".5", 12.5], "money": ["€19.99"], "time": ["24:00", "9:00", "09:60"],
               "duration": ["2h", "P", "PT", "P1DT"], "network": ["300.1.1.1", "example.org", "08:00:2B:01:02:03"]}
        for kind, values in good.items():
            for value in values:
                self.assertTrue(fits(value, kind), f"{kind}: {value}")
        for kind, values in bad.items():
            for value in values:
                self.assertFalse(fits(value, kind), f"{kind}: {value}")
        self.assertEqual(jsonld.VALUE_TYPE["duration"], "duration")

    def test_the_stack_is_an_item_list(self):
        """A package's stack.json is the crate's ItemList: a ListItem a Sheet, in its position; what is not in the Box is left out."""
        with tempfile.TemporaryDirectory() as folder:
            with zipfile.ZipFile(APP_MADE[0]) as z:
                z.extractall(folder)
            top = os.path.join(folder, os.listdir(folder)[0])
            ids = list(Box(top).items)[:2]
            with open(os.path.join(top, "stack.json"), "w", encoding="utf-8") as f:
                json.dump([ids[1], "00000000-0000-0000-0000-000000000000", ids[0]], f)
            with open(os.path.join(top, "questions.json"), "w", encoding="utf-8") as f:
                json.dump([], f)
            box = Box(top)
            self.assertNotIn("questions.json", box.content, "one of the package's own files, no content")
            graph = {e["@id"]: e for e in jsonld.graph(box)}
            self.assertEqual(graph["#stack"]["numberOfItems"], 2)
            self.assertEqual(graph["#stack"]["itemListElement"], [{"@id": "#stack-1"}, {"@id": "#stack-2"}])
            self.assertEqual([graph[f"#stack-{n}"]["item"]["@id"] for n in (1, 2)], [jsonld.urn(ids[1]), jsonld.urn(ids[0])])
            self.assertEqual([graph[f"#stack-{n}"]["position"] for n in (1, 2)], [1, 2])
            self.assertIn({"@id": "#stack"}, graph["./"]["mentions"])
            with open(os.path.join(folder, "with-stack.json"), "wb") as f:
                f.write(jsonld.export(box))
            if os.environ.get("KEEP_STACK_EXPORT"):
                shutil.copytree(top, os.environ["KEEP_STACK_EXPORT"], dirs_exist_ok=True)
                shutil.copy(os.path.join(folder, "with-stack.json"), os.environ["KEEP_STACK_EXPORT"] + ".json")

    def sentences_box(self):
        """A small Pizza with every kind of sentence: quantified relations, a definition, conditions."""
        top = os.path.join(self.tmp, "Pizza")
        os.makedirs(top)
        names = ["Pizza", "Topping", "Meat", "Fish", "Mozzarella", "Tomato", "Margherita", "Vegetarian", "Base", "Italy", "Cheap",
                 "My margherita", "Mozzarella slice", "Tomato slice", "Hawaii", "Ham slice"]
        things = {"Italy": "place", "My margherita": "note", "Mozzarella slice": "note", "Tomato slice": "note", "Hawaii": "note", "Ham slice": "note"}
        values = {"My margherita": {"Price": 8, "Label": "Fresh (a.b)"}, "Hawaii": {"Price": 12}}
        ids = {name: f"00000000-0000-0000-0000-0000000000{n:02X}".upper() for n, name in enumerate(names, 1)}
        definitions = {
            "Vegetarian": {"definition": {"and": [{"class": ids["Pizza"]},
                                                  {"not": {"some": {"relation": "AA", "to": {"class": ids["Meat"]}}}},
                                                  {"not": {"some": {"relation": "AA", "to": {"class": ids["Fish"]}}}}]}},
            # What a property holds is a restriction on the property; a word that is no row cannot be said, and stays out.
            "Cheap": {"definition": {"and": [{"class": ids["Pizza"]}, {"property": {"name": "Price", "op": "less", "value": 10}}]},
                      "conditions": [{"oneOf": [ids["Italy"]]}, {"some": {"relation": "no such word"}},
                                     {"some": {"relation": "AB"}},
                                     {"atMost": {"relation": "inverse:AA", "n": 2, "to": {"or": [{"class": ids["Pizza"]}, {"thing": ids["Italy"]}]}}}]},
            "Mozzarella": {"conditions": [{"value": {"relation": "type:at_place", "to": {"thing": ids["Italy"]}}}]},
            "Topping": {"conditions": [{"property": {"name": "Price", "op": "between", "value": 1, "to": 2.5}},
                                       {"property": {"name": "Price", "op": "is", "value": 2}},
                                       {"property": {"name": "Label", "op": "contains", "value": "a.b"}},
                                       {"property": {"name": "No such property", "op": "is", "value": 1}}]},
        }
        for name in names:
            with open(os.path.join(top, name + ".md"), "w", encoding="utf-8") as f:
                f.write(name)
            with open(os.path.join(top, name + ".md.meta.json"), "w", encoding="utf-8") as f:
                json.dump({"id": ids[name], "type": things.get(name, "class"), "title": name, **definitions.get(name, {}),
                           **({"properties": values[name]} if name in values else {})}, f)
        with open(os.path.join(top, "memory.json"), "w", encoding="utf-8") as f:
            json.dump({"id": "00000000-0000-0000-0000-0000000000B0", "name": "Pizza", "exportedAt": "2026-12-08T12:00:00Z", "madeBy": "Anna",
                       "license": "https://creativecommons.org/licenses/by/4.0/"}, f)
        with open(os.path.join(top, "relation-labels.json"), "w", encoding="utf-8") as f:
            json.dump([{"id": "AA", "label": "has topping", "inverse": "is topping of"}, {"id": "AB", "label": "has base"},
                       {"id": "AC", "label": "Price", "value": "number"}, {"id": "AD", "label": "Label", "value": "text"}], f)
        relations = [("r1", "Margherita", "Pizza", {"type": "subclass_of"}),
                     ("r2", "Margherita", "Tomato", {"relation": "AA", "quantifier": {"kind": "only"}, "created": "2026-12-02T00:00:00Z"}),
                     ("r3", "Margherita", "Mozzarella", {"relation": "AA", "quantifier": {"kind": "only"}, "created": "2026-12-03T00:00:00Z"}),
                     ("r4", "Margherita", "Mozzarella", {"relation": "AA", "quantifier": {"kind": "some"}, "created": "2026-12-01T00:00:00Z"}),
                     ("r5", "Pizza", "Base", {"relation": "AB", "quantifier": {"kind": "exactly", "n": 1}}),
                     ("r6", "Pizza", None, {"relation": "AA", "quantifier": {"kind": "atLeast", "n": 1}}),
                     ("r7", "Mozzarella", "Italy", {"type": "at_place"}),
                     ("r8", "My margherita", "Margherita", {"type": "instance_of"}), ("r9", "Hawaii", "Pizza", {"type": "instance_of"}),
                     ("r10", "Mozzarella slice", "Mozzarella", {"type": "instance_of"}), ("r11", "Tomato slice", "Tomato", {"type": "instance_of"}),
                     ("r12", "Ham slice", "Meat", {"type": "instance_of"}), ("r13", "My margherita", "Mozzarella slice", {"relation": "AA"}),
                     ("r14", "My margherita", "Tomato slice", {"relation": "AA"}), ("r15", "Hawaii", "Ham slice", {"relation": "AA"})]
        with open(os.path.join(top, "relations.jsonl"), "w", encoding="utf-8") as f:
            for i, source, target, more in relations:
                line = {"id": i, "from": ids[source], "type": "related", **more}
                if target:
                    line["to"] = ids[target]
                f.write(json.dumps(line) + "\n")
        return top, ids

    def test_what_a_catalogue_asks_is_on_the_root(self):
        """The six catalogue members of memory.json (Format.md §2, §10) in schema.org's words on the crate's root, with
        the subjects as keywords too, the day of export as the version, the cited links as references and the
        license's SPDX identifier: what a repository's deposit tool reads."""
        note = lambda i, **more: {"id": i, "type": "note", "title": i, **more}
        link = lambda i, url: {"id": i, "type": "link", "title": i, "originalURL": url}
        files = {"a.md": "", "a.md.meta.json": note("A1"),
                 "s.md": "", "s.md.meta.json": link("C1", "https://example.org/source"),
                 "t.md": "", "t.md.meta.json": link("C2", "https://example.org/not-cited"),
                 "u.md": "", "u.md.meta.json": note("C3"),
                 "relations.jsonl": "\n".join(json.dumps(r) for r in (
                     {"id": "R1", "from": "A1", "to": "C1", "type": "cites"},
                     {"id": "R2", "from": "C3", "to": "A1", "type": "is_source_for"}))}
        said = {"summary": " The moons of Jupiter, for a class. ", "language": "en-GB", "audience": "Lower secondary school",
                "subjects": [{"name": "Jupiter", "iri": "http://www.wikidata.org/entity/Q319"}, "Moons", {"name": "Moons"}],
                "level": [3, 2, 2], "kind": "course"}
        memory = {"id": "B0", "name": "Box", "exportedAt": "2026-12-11T08:30:00+01:00",
                  "license": "https://creativecommons.org/licenses/by-sa/4.0/", **said}
        box = Box(self.box({**files, "memory.json": memory}))
        self.assertEqual(box_module.catalogue(box.memory),
                         {"summary": "The moons of Jupiter, for a class.", "language": "en-GB",
                          "subjects": [{"name": "Jupiter", "iri": "http://www.wikidata.org/entity/Q319"}, {"name": "Moons"}],
                          "audience": "Lower secondary school", "level": [2, 3], "kind": "course"})
        self.assertEqual(self.rules(box.path), [], "a subject as a string and a level said twice read")
        graph = {e["@id"]: e for e in json.loads(jsonld.export(box))["@graph"]}
        root = graph["./"]
        self.assertEqual(root["description"], "The moons of Jupiter, for a class.")
        self.assertEqual((root["version"], root["inLanguage"], root["learningResourceType"]), ("2026-12-11", "en-GB", "course"))
        self.assertEqual(root["about"], [{"@id": "http://www.wikidata.org/entity/Q319"}, {"@id": "#subject-2"}])
        self.assertEqual(root["keywords"], ["Jupiter", "Moons"], "the names a deposit tool reads")
        self.assertEqual(graph["http://www.wikidata.org/entity/Q319"], {"@id": "http://www.wikidata.org/entity/Q319", "@type": "Thing", "name": "Jupiter"})
        self.assertEqual(graph[root["audience"]["@id"]]["audienceType"], "Lower secondary school")
        self.assertEqual(root["educationalLevel"], [{"@id": "#isced-2"}, {"@id": "#isced-3"}])
        self.assertEqual((graph["#isced-3"]["name"], graph["#isced-3"]["termCode"], graph["#isced-3"]["inDefinedTermSet"]),
                         ("Upper secondary education", "3", {"@id": "#isced-2011"}))
        self.assertEqual(graph["#isced-2011"]["name"], "ISCED 2011")
        # A reference is a link with an address that an item cites or has as its source: not every link, not a note.
        self.assertEqual(root["citation"], {"@id": "urn:uuid:c1"})
        self.assertEqual(graph["https://creativecommons.org/licenses/by-sa/4.0/"]["identifier"], "https://spdx.org/licenses/CC-BY-SA-4.0")
        # Every term is schema.org's: the crate's context has them all, and the Box needs no vocabulary of its own for them.
        with open(os.path.join(HERE, "ro-crate-1.3-context.jsonld"), encoding="utf-8") as f:
            context = json.load(f)["@context"]
        for term in ("version", "inLanguage", "about", "keywords", "audience", "audienceType", "educationalLevel", "learningResourceType",
                     "citation", "identifier", "termCode", "inDefinedTermSet", "Audience", "DefinedTerm", "DefinedTermSet", "Thing"):
            self.assertEqual(context.get(term), "http://schema.org/" + term, term)

        # Without them the root is as before, but for the version; what does not read is left out, the rest stays.
        shutil.rmtree(box.path)
        plain_box = Box(self.box({**files, "memory.json": {"id": "B0", "name": "Box"}}))
        root = {e["@id"]: e for e in json.loads(jsonld.export(plain_box))["@graph"]}["./"]
        self.assertEqual(root["description"], "A Souvenance Box with 4 items and 2 relations.")
        for key in ("version", "inLanguage", "about", "keywords", "audience", "educationalLevel", "learningResourceType"):
            self.assertNotIn(key, root)
        self.assertEqual(box_module.catalogue({"language": "Dutch, mostly", "level": [2, 9, "3", True], "kind": "novel", "summary": " ",
                                               "subjects": [{"iri": "http://example.org/x"}, {"name": "A", "iri": "not an address"}, 3]}),
                         {"subjects": [{"name": "A"}], "level": [2]})
        self.assertEqual(box_module.catalogue({"level": 6}), {"level": [6]}, "one level alone is a level")
        code, out = self.run_quiet("info", "../box-fixtures/mem/Apollo Moon flights.mem")
        self.assertIn("level:         2 Lower secondary education", out)

    def test_show_says_a_rule_and_its_sentences(self):
        """The look-up `show` (ask.py) says a class's definition, conditions and quantified relations in words, and
        the members a definition finds, as the crate writes them."""
        top, _ = self.sentences_box()
        show = lambda name: Desk(Box(top)).show(name)[0].split("\n")
        vegetarian = show("Vegetarian")
        self.assertIn("Rule: a Vegetarian is exactly Pizza and not has topping some Meat and not has topping some Fish", vegetarian)
        self.assertIn("The rule finds 1 more in this Box: My margherita. They follow from the facts; the Box does not write them.", vegetarian)
        self.assertIn('Members written "is a": 0 (the members tool lists them)', vegetarian)
        cheap = show("Cheap")
        self.assertIn("Rule: a Cheap is exactly Pizza and Price is less than 10", cheap)
        # A part that names what the Box does not have is said as it is written, never left out.
        self.assertIn("Every Cheap also (the model's claim, not checked): one of Italy; no such word some thing; has base some thing; "
                      "is topping of at most 2 (Pizza or Italy)", cheap)
        self.assertIn("Every Topping also (the model's claim, not checked): Price is between 1 and 2.5; Price is 2; Label contains a.b; "
                      "No such property is 1", show("Topping"))
        self.assertIn("Every Mozzarella also (the model's claim, not checked): is at Italy", show("Mozzarella"))
        # A sentence is the model's claim about every member: apart from the relations, and a kind has its kinds' too.
        margherita = show("Margherita")
        at = margherita.index("Sentences about every Margherita (the model's claim, not a fact about two things):")
        self.assertEqual(margherita[at + 1:], ["- every Margherita has topping only Tomato", "- every Margherita has topping only Mozzarella",
                                               "- every Margherita has topping some Mozzarella", "- every Pizza has base exactly 1 Base",
                                               "- every Pizza has topping at least 1"])
        self.assertNotIn("Relations", " ".join(margherita), "a sentence is no relation of the class")
        self.assertIn("- Mozzarella is at Italy", show("Mozzarella"), "a plain relation of a class is one")
        desk = Desk(Box(top))
        self.assertEqual(desk.path("Margherita", "Italy")[0],
                         "Margherita to Italy, 2 steps: Margherita has topping Mozzarella (a sentence about two classes, only: the "
                         "model's claim, not a fact). Mozzarella is at Italy.")
        self.assertIn("No chain", desk.path("My margherita", "Italy")[0])
        self.assertEqual(desk.path("My margherita", "Italy", "yes")[0],
                         "My margherita to Italy, 3 steps: My margherita has topping Mozzarella slice. Mozzarella slice is a "
                         "Mozzarella. Mozzarella is at Italy.")
        # What the rule cannot decide is counted, never passed over as a no: here a comparison this version does not read.
        self.assertFalse(any("undecided" in line for line in cheap))
        sidecar = os.path.join(top, "Cheap.md.meta.json")
        with open(sidecar, encoding="utf-8") as f:
            meta = json.load(f)
        meta["definition"]["and"][1]["property"]["op"] = "sounds like"
        with open(sidecar, "w", encoding="utf-8") as f:
            json.dump(meta, f)
        cheap = show("Cheap")
        self.assertIn("The rule finds 0 more in this Box. They follow from the facts; the Box does not write them.", cheap)
        self.assertIn("The rule leaves 2 undecided: the Box does not say enough of them, or a part of the rule cannot be read here.", cheap)
        # A tree that does not read is said so.
        self.assertEqual(desk._said({"and": [{"class": "nowhere"}, {"sum": 1}, {"not": 3}]}),
                         "(not in this Box) and (a part that cannot be read) and not (a part that cannot be read)")

    def test_class_expressions_travel_in_the_crate(self):
        """A definition, a condition and a quantified relation are the OWL class expressions of the app's OWL export
        (Bas, 2026-12-08): flat entities with blank ids numbered a class, lists as RDF's cells, counts and values with
        their type. The relation stays a plain triple and its node says its quantifier; what a property holds is a
        restriction on the property; and a thing a definition makes a member is one."""
        top, ids = self.sentences_box()
        box = Box(top)
        graph = {e["@id"]: e for e in jsonld.graph(box)}
        urn, blank = (lambda name: jsonld.urn(ids[name])), (lambda name, n: {"@id": f"_:{ids[name].lower()}-{n}"})
        part = lambda name, n: graph[blank(name, n)["@id"]]
        word, nil, xsd = {"@id": "urn:uuid:aa"}, {"@id": jsonld.RDF + "nil"}, "http://www.w3.org/2001/XMLSchema#"

        # The sentences by date, beside the kind of class it is. The plain triple stays (D3), and the node says how it holds.
        margherita = graph[urn("Margherita")]
        self.assertEqual(margherita["rdfs:subClassOf"], [{"@id": urn("Pizza")}, blank("Margherita", 1), blank("Margherita", 2)])
        self.assertEqual(margherita["uuid:aa"], [{"@id": urn("Tomato")}, {"@id": urn("Mozzarella")}])
        self.assertEqual(part("Margherita", 1), {"@id": blank("Margherita", 1)["@id"], "@type": "owl:Restriction", "name": "has topping some Mozzarella",
                                                 "owl:onProperty": word, "owl:someValuesFrom": {"@id": urn("Mozzarella")}})
        self.assertEqual((graph["urn:uuid:r2"]["to"], graph["urn:uuid:r2"]["quantifier"]), ({"@id": urn("Tomato")}, "only"))
        self.assertNotIn("quantifierCount", graph["urn:uuid:r2"])
        self.assertEqual((graph["urn:uuid:r5"]["quantifier"], graph["urn:uuid:r5"]["quantifierCount"]), ("exactly", 1))
        self.assertNotIn("quantifier", graph["urn:uuid:r7"], "a plain relation has none")
        # "Only" of one word is one restriction to the union, the ends in the order of their ids.
        only = part("Margherita", 2)
        self.assertEqual((only["name"], only["owl:allValuesFrom"]), ("has topping only (Mozzarella or Tomato)", blank("Margherita", 3)))
        self.assertEqual(part("Margherita", 3)["owl:unionOf"], blank("Margherita", 4))
        self.assertEqual(part("Margherita", 4), {"@id": blank("Margherita", 4)["@id"], "@type": "rdf:List", "name": "Part 1 of 2",
                                                 "rdf:first": {"@id": urn("Mozzarella")}, "rdf:rest": blank("Margherita", 5)})
        self.assertEqual(part("Margherita", 5)["rdf:rest"], nil)
        self.assertEqual(graph[nil["@id"]]["@type"], ["rdf:List", "ItemList"])

        # Counts: with an other end qualified, without one plain; the number with its type.
        one = {"@value": "1", "@type": xsd + "nonNegativeInteger"}
        pizza = [graph[r["@id"]] for r in graph[urn("Pizza")]["rdfs:subClassOf"]]
        self.assertEqual([p["name"] for p in pizza], ["has base exactly 1 Base", "has topping at least 1 anything"])
        self.assertEqual((pizza[0]["owl:qualifiedCardinality"], pizza[0]["owl:onClass"]), (one, {"@id": urn("Base")}))
        self.assertEqual(pizza[1]["owl:minCardinality"], one)
        self.assertNotIn("owl:onClass", pizza[1])

        # A definition: the class is an owl:Class too, equivalent to the expression.
        vegetarian = graph[urn("Vegetarian")]
        self.assertEqual(vegetarian["@type"], ["DefinedTerm", "rdfs:Class", "owl:Class"])
        both = graph[vegetarian["owl:equivalentClass"]["@id"]]
        self.assertEqual(both["name"], "Pizza and not (has topping some Meat) and not (has topping some Fish)")
        self.assertEqual(both["@type"], "owl:Class")
        cell = graph[both["owl:intersectionOf"]["@id"]]
        self.assertEqual(cell["rdf:first"], {"@id": urn("Pizza")})
        no_meat = graph[graph[cell["rdf:rest"]["@id"]]["rdf:first"]["@id"]]
        self.assertEqual(graph[no_meat["owl:complementOf"]["@id"]]["owl:someValuesFrom"], {"@id": urn("Meat")})

        # What a property holds: a restriction on the property, to a range of its datatype by XML Schema's facets.
        cheap = graph[urn("Cheap")]
        self.assertEqual((cheap["@type"], cheap["owl:equivalentClass"]), (["DefinedTerm", "rdfs:Class", "owl:Class"], blank("Cheap", 1)))
        self.assertEqual(part("Cheap", 1)["name"], "Pizza and (Price less than 10)")
        self.assertEqual(part("Cheap", 2), {"@id": blank("Cheap", 2)["@id"], "@type": "owl:Restriction", "name": "Price less than 10",
                                            "owl:onProperty": {"@id": "urn:uuid:ac"}, "owl:someValuesFrom": blank("Cheap", 3)})
        self.assertEqual(part("Cheap", 3), {"@id": blank("Cheap", 3)["@id"], "@type": "rdfs:Datatype", "name": "less than 10",
                                            "owl:onDatatype": {"@id": xsd + "decimal"}, "owl:withRestrictions": blank("Cheap", 5)})
        self.assertEqual(part("Cheap", 4)["xsd:maxExclusive"], {"@value": "10", "@type": xsd + "decimal"})
        self.assertEqual(part("Cheap", 5)["rdf:first"], blank("Cheap", 4))
        topping = [graph[r["@id"]] for r in graph[urn("Topping")]["rdfs:subClassOf"]]
        self.assertEqual([t["name"] for t in topping], ["Price between 1 and 2.5", "Price is 2", "Label contains a.b"],
                         "a property that is no row of the Box is not said")
        self.assertEqual((part("Topping", 3)["xsd:minInclusive"]["@value"], part("Topping", 4)["xsd:maxInclusive"]["@value"]), ("1", "2.5"))
        self.assertEqual(topping[1]["owl:hasValue"], {"@value": "2", "@type": xsd + "decimal"})
        self.assertEqual((part("Topping", 9)["owl:onDatatype"], part("Topping", 10)["xsd:pattern"]), ({"@id": xsd + "string"}, ".*a\\.b.*"))
        self.assertEqual(jsonld.CONTEXT["xsd"], xsd)

        # What cannot be said whole stays out whole, and takes no number: the word that is no row.
        self.assertEqual(cheap["rdfs:subClassOf"], [blank("Cheap", 8), blank("Cheap", 10), blank("Cheap", 11)])
        self.assertEqual(part("Cheap", 8)["name"], "one of Italy")
        self.assertEqual(part("Cheap", 10)["owl:someValuesFrom"], {"@id": jsonld.OWL + "Thing"}, "some anything")
        self.assertEqual(graph[jsonld.OWL + "Thing"]["name"], "Thing")
        backwards = part("Cheap", 11)
        self.assertEqual(backwards["owl:onProperty"], {"@id": "urn:souvenance:inverse:aa"})
        self.assertEqual(backwards["name"], "is topping of at most 2 (Pizza or Italy)")
        self.assertEqual(backwards["owl:maxQualifiedCardinality"]["@value"], "2")
        # "Is this thing" points at the thing; a built-in word by its own address.
        italian = graph[graph[urn("Mozzarella")]["rdfs:subClassOf"]["@id"]]
        self.assertEqual((italian["owl:onProperty"], italian["owl:hasValue"]), ({"@id": jsonld.NS + "atPlace"}, {"@id": urn("Italy")}))
        self.assertEqual(graph[urn("Mozzarella")]["atPlace"], {"@id": urn("Italy")})

        # The tables say what the crate says: the Vegetarian pizza the Box does not name as one.
        row = f"INSERT INTO classes VALUES ('{urn('My margherita')}', '{urn('Vegetarian')}');"
        self.assertIn(row, sqlite.script(box).decode())
        line = next(l for l in cypher.export(box).decode().splitlines() if l.startswith("MERGE (n:") and urn("My margherita") in l)
        self.assertIn("Vegetarian", line.split(" SET ")[1].split(",")[0])

        # The members a definition works out are members: mozzarella and tomato are no meat, and 8 is less than 10.
        self.assertEqual(graph[urn("My margherita")]["@type"], ["NoteDigitalDocument", urn("Margherita"), urn("Vegetarian"), urn("Cheap")])
        self.assertEqual(graph[urn("Hawaii")]["@type"], ["NoteDigitalDocument", urn("Pizza")], "ham is meat, and 12 is not less than 10")
        self.assertEqual(graph[urn("Italy")]["@type"], "Place", "what is in a list of things is not thereby of the class that lists it")

        # Every part is pointed to: the root mentions none of them.
        mentioned = [m["@id"] for m in graph["./"].get("mentions", [])]
        self.assertFalse([m for m in mentioned if m.startswith("_:")])
        self.assertEqual(jsonld.export(box), jsonld.export(Box(top)), "the same Box, the same bytes")
        if os.environ.get("KEEP_SENTENCES_BOX"):
            shutil.copytree(top, os.environ["KEEP_SENTENCES_BOX"], dirs_exist_ok=True)

    def test_a_box_with_an_address_names_its_things_there(self):
        """UPDATE_FIXTURES=1 rewrites ../box-fixtures/expected/<name>.web.ro-crate-metadata.json."""
        path = next(p for p in APP_MADE if p.endswith("Apollo Moon flights.mem"))
        box = Box(path)
        box.memory["address"] = "https://example.org/boxes/apollo"
        made = jsonld.export(box)
        expected = os.path.join(SIBLINGS, "box-fixtures/expected/Apollo Moon flights.web.ro-crate-metadata.json")
        if os.environ.get("UPDATE_FIXTURES"):
            with open(expected, "wb") as f:
                f.write(made)
        with open(expected, encoding="utf-8") as f:
            self.assertEqual(differences(json.load(f), json.loads(made)), [])
        graph = {e["@id"]: e for e in json.loads(made)["@graph"]}
        self.assertEqual(graph["./"]["url"], "https://example.org/boxes/apollo/")
        for i in list(box.items) + list(box.rows) + [r["id"] for r in box.relations]:
            self.assertIn("https://example.org/boxes/apollo/#" + i.lower(), graph)
        # The Box id is the one urn:uuid left, and nothing points at a name the crate no longer has.
        self.assertEqual(made.decode().count("urn:uuid:"), 1)
        self.assertEqual([r for r in references(list(graph.values())) if r.startswith("urn:")], [])

    def test_web_writes_a_folder_to_upload(self):
        out = os.path.join(self.tmp, "web")
        quiet = io.StringIO()
        with contextlib.redirect_stdout(quiet), contextlib.redirect_stderr(quiet):
            self.assertEqual(main(["web", SAMPLE, out]), 2)          # no address anywhere
            self.assertEqual(main(["web", SAMPLE, out, "--address", "ftp://example.org/x"]), 2)
            self.assertFalse(os.path.exists(out))
            self.assertEqual(main(["web", SAMPLE, out, "--address", "https://example.org/boxes/s"]), 0)
            self.assertEqual(main(["web", SAMPLE, out, "--address", "https://example.org/boxes/s"]), 2)     # not empty
        mem = os.path.join(out, Box(SAMPLE).root_name + ".mem")
        for name in ("index.html", "ro-crate-metadata.json", "memory.json"):
            self.assertTrue(os.path.isfile(os.path.join(out, name)), name)
        with open(os.path.join(out, "index.html"), encoding="utf-8") as f:
            self.assertIn('type="application/ld+json" href="ro-crate-metadata.json"', f.read())
        sent = Box(mem)
        self.assertEqual(sent.memory["address"], "https://example.org/boxes/s/")
        self.assertEqual(sent.export_state(), "current")
        # The Box's own address serves the next time.
        with contextlib.redirect_stdout(quiet), contextlib.redirect_stderr(quiet):
            self.assertEqual(main(["web", mem, os.path.join(self.tmp, "again")]), 0)

    def test_an_address_is_a_web_folder(self):
        self.assertEqual(jsonld.address_of("https://example.org/a"), "https://example.org/a/")
        for bad in (None, 3, "", "https://", "https:///a", "example.org/a", "https://example.org/a#b",
                    "https://example.org/?a", "https://example.org/a b", 'https://example.org/"'):
            self.assertIsNone(jsonld.address_of(bad), bad)

    def test_exports_are_as_expected(self):
        """UPDATE_FIXTURES=1 rewrites ../box-fixtures/expected/<name>.ro-crate-metadata.json and .ro-crate-preview.html."""
        for path in APP_MADE:
            name = os.path.splitext(os.path.basename(path))[0] + ".ro-crate-metadata.json"
            expected = os.path.join(SIBLINGS, "box-fixtures/expected", name)
            made = jsonld.export(Box(path))
            if os.environ.get("UPDATE_FIXTURES"):
                with open(expected, "wb") as f:
                    f.write(made)
            with self.subTest(name), open(expected, encoding="utf-8") as f:
                self.assertEqual(differences(json.load(f), json.loads(made)), [])
            # The page too, byte for byte: the app's port of html.py is held to it (BoxesCore ROCrateTests).
            page = os.path.join(SIBLINGS, "box-fixtures/expected", name.replace("metadata.json", "preview.html"))
            made = html.export(Box(path))
            if os.environ.get("UPDATE_FIXTURES"):
                with open(page, "wb") as f:
                    f.write(made)
            with self.subTest(page), open(page, "rb") as f:
                self.assertEqual(f.read(), made)
            # The SQL too, byte for byte: the app's port is held to it.
            script = os.path.join(SIBLINGS, "box-fixtures/expected", name.replace(".ro-crate-metadata.json", ".sql"))
            made = sqlite.script(Box(path))
            if os.environ.get("UPDATE_FIXTURES"):
                with open(script, "wb") as f:
                    f.write(made)
            with self.subTest(script), open(script, "rb") as f:
                self.assertEqual(f.read(), made)
            # The Cypher too, byte for byte: the app's port is held to it.
            script = os.path.join(SIBLINGS, "box-fixtures/expected", name.replace(".ro-crate-metadata.json", ".cypher"))
            made = cypher.export(Box(path))
            if os.environ.get("UPDATE_FIXTURES"):
                with open(script, "wb") as f:
                    f.write(made)
            with self.subTest(script), open(script, "rb") as f:
                self.assertEqual(f.read(), made)
            # The catalogue records too, byte for byte, without a DOI: any port of record.py is held to them.
            for form, ending in (("datacite", ".datacite.xml"), ("dc", ".oai_dc.xml"), ("inveniordm", ".inveniordm.json"),
                                 ("lom", ".lom.xml")):
                written = os.path.join(SIBLINGS, "box-fixtures/expected", name.replace(".ro-crate-metadata.json", ending))
                made = record.FORMS[form](Box(path))
                if os.environ.get("UPDATE_FIXTURES"):
                    with open(written, "wb") as f:
                        f.write(made)
                with self.subTest(written), open(written, "rb") as f:
                    self.assertEqual(f.read(), made)

    def test_a_record_says_where_each_field_came_from(self):
        """What a repository's catalogue asks (Librarians.md, piece 3): every field with its part of the Box, an empty
        field where the Box does not say it, and the same record as DataCite XML and as Dublin Core."""
        link = lambda i, url: {"id": i, "type": "link", "title": i, "originalURL": url}
        files = {"a.md": "", "a.md.meta.json": {"id": "A1", "type": "note", "title": "a"},
                 "s.md": "", "s.md.meta.json": link("C1", "https://example.org/source?a=1&b=2"),
                 "t.md": "", "t.md.meta.json": link("C2", "javascript:alert(1)"),
                 "relations.jsonl": "\n".join(json.dumps(r) for r in (
                     {"id": "R1", "from": "A1", "to": "C1", "type": "cites"}, {"id": "R2", "from": "A1", "to": "C2", "type": "cites"}))}
        memory = {"id": "B0", "name": 'A <b>"Box"</b> & \x0b more', "exportedAt": "2026-12-11T08:30:00+01:00",
                  "madeBy": "<script>alert(1)</script>", "orcid": "https://orcid.org/0000-0002-1825-0097",
                  "affiliation": "A&B", "ror": "https://ror.org/04aj4c181", "address": "https://example.org/boxes/a",
                  "license": "https://creativecommons.org/licenses/by-sa/4.0/", "summary": "x & y < z", "language": "en-GB",
                  "subjects": [{"name": "Jupiter", "iri": "http://www.wikidata.org/entity/Q319"}, "Moons"],
                  "audience": "A class", "level": [3, 2], "kind": "course"}
        box = Box(self.box({**files, "memory.json": memory}))
        found = {f["field"]: f for f in record.fields(box, "10.5072/zenodo.1")}
        self.assertTrue(all(f["from"] for f in found.values()), "every field says where it came from, or would")
        self.assertEqual(found["creators"]["value"], [{"name": memory["madeBy"], "orcid": memory["orcid"],
                                                       "affiliation": "A&B", "ror": memory["ror"]}])
        self.assertEqual((found["year"]["value"], found["date"]["value"], found["version"]["value"]), ("2026", "2026-12-11", "2026-12-11"))
        self.assertEqual(found["level"]["value"], [{"code": 2, "name": "Lower secondary education"},
                                                   {"code": 3, "name": "Upper secondary education"}])
        self.assertEqual(found["license"]["value"]["spdx"], "CC-BY-SA-4.0")
        self.assertEqual(found["references"]["value"], [{"title": "C1", "url": "https://example.org/source?a=1&b=2"}],
                         "only an address a catalogue can follow")
        self.assertEqual(found["address"]["value"], "https://example.org/boxes/a/")
        # DataCite: well-formed whatever the Box says, every mandatory property there.
        ns = {"d": record.DATACITE}
        tree = ET.fromstring(record.datacite(box, "10.5072/zenodo.1"))
        text = lambda path: [e.text for e in tree.findall(path, ns)]
        self.assertEqual(text("d:identifier"), ["10.5072/zenodo.1"])
        self.assertEqual(text("d:titles/d:title"), ['A <b>"Box"</b> &  more'], "what XML does not allow is left out")
        self.assertEqual(text("d:creators/d:creator/d:creatorName"), ["<script>alert(1)</script>"])
        self.assertEqual(tree.find("d:creators/d:creator/d:affiliation", ns).get("affiliationIdentifier"), memory["ror"])
        self.assertEqual(text("d:subjects/d:subject"), ["Jupiter", "Moons", "Lower secondary education", "Upper secondary education"])
        self.assertEqual([e.get("classificationCode") for e in tree.findall("d:subjects/d:subject", ns)], [None, None, "2", "3"])
        self.assertEqual(text("d:relatedIdentifiers/d:relatedIdentifier"), ["https://example.org/source?a=1&b=2"])
        self.assertEqual(tree.find("d:resourceType", ns).get("resourceTypeGeneral"), "Dataset")
        self.assertEqual(tree.find("d:rightsList/d:rights", ns).get("rightsIdentifier"), "CC-BY-SA-4.0")
        # Dublin Core: only its fifteen elements.
        dc = ET.fromstring(record.dublin_core(box, "10.5072/zenodo.1"))
        fifteen = {"title", "creator", "subject", "description", "publisher", "contributor", "date", "type", "format",
                   "identifier", "source", "language", "relation", "coverage", "rights"}
        self.assertTrue({e.tag.split("}")[1] for e in dc} <= fifteen)
        self.assertEqual([e.text for e in dc if e.tag.endswith("}identifier")],
                         ["https://doi.org/10.5072/zenodo.1", "urn:uuid:b0", "https://example.org/boxes/a/"])
        # InvenioRDM's draft (Zenodo): a person by the name as written, ids without their address, the language by its
        # three letters, a known license by its id, a summary that stays text in a field read as HTML.
        draft = json.loads(record.inveniordm(box, "10.5072/zenodo.1"))
        self.assertEqual(sorted(draft), ["access", "files", "metadata"], "the DOI is the repository's own")
        told = draft["metadata"]
        self.assertEqual(told["creators"], [{"person_or_org": {"type": "personal", "family_name": "<script>alert(1)</script>",
                                                               "identifiers": [{"scheme": "orcid", "identifier": "0000-0002-1825-0097"}]},
                                             "affiliations": [{"id": "04aj4c181", "name": "A&B"}]}])
        self.assertEqual((told["title"], told["description"]), ('A <b>"Box"</b> &  more', "x &amp; y &lt; z"))
        self.assertEqual((told["languages"], told["rights"], told["resource_type"], told["publication_date"]),
                         ([{"id": "eng"}], [{"id": "cc-by-sa-4.0"}], {"id": "dataset"}, "2026-12-11"))
        self.assertEqual([s["subject"] for s in told["subjects"]],
                         ["Jupiter", "Moons", "Lower secondary education", "Upper secondary education"])
        self.assertEqual(told["identifiers"], [{"identifier": "urn:uuid:b0", "scheme": "urn"},
                                               {"identifier": "https://example.org/boxes/a/", "scheme": "url"}])
        self.assertEqual(told["related_identifiers"], [{"identifier": "https://example.org/source?a=1&b=2", "scheme": "url",
                                                        "relation_type": {"id": "references"}}])
        # IEEE LOM: the author's text in the Box's language, the maker as a vCard in both roles, the license by its
        # address, the references as relations, the stages of education as a classification.
        l = {"l": record.LOM}
        tree = ET.fromstring(record.lom(box, "10.5072/zenodo.1"))
        text = lambda path: [e.text for e in tree.findall(path, l)]
        self.assertEqual(text("l:general/l:identifier/l:entry"), ["urn:uuid:b0", "10.5072/zenodo.1"])
        self.assertEqual(tree.find("l:general/l:title/l:string", l).get("language"), "en-GB")
        self.assertEqual(text("l:general/l:keyword/l:string"), ["Jupiter", "Moons"])
        self.assertEqual(text("l:lifeCycle/l:contribute/l:role/l:value"), ["author", "publisher"])
        self.assertEqual(text("l:lifeCycle/l:contribute/l:entity")[0].split("\n"),
                         ["BEGIN:VCARD", "VERSION:3.0", "N:<script>alert(1)</script>;;;;", "FN:<script>alert(1)</script>",
                          "ORG:A&B", "URL:https://orcid.org/0000-0002-1825-0097", "END:VCARD"])
        self.assertEqual(text("l:rights/l:copyrightAndOtherRestrictions/l:value"), ["yes"])
        self.assertEqual(text("l:rights/l:description/l:string"), ["https://creativecommons.org/licenses/by-sa/4.0/"])
        self.assertEqual(text("l:relation/l:resource/l:identifier/l:entry"), ["https://example.org/source?a=1&b=2"])
        self.assertEqual(text("l:classification/l:taxonPath/l:taxon/l:id"), ["2", "3"])
        self.assertEqual(text("l:technical/l:location"), ["https://example.org/boxes/a/"])
        self.assertEqual(tree.findall("l:educational", l), [], "no word of LOM's lists is chosen for the kind or the audience")
        text = lambda path: [e.text for e in tree.findall(path, ns)]
        # The command: the DOI as people paste it.
        code, out = self.run_quiet("record", box.path, "--doi", "https://doi.org/10.5072/zenodo.1", "--json")
        self.assertEqual((code, json.loads(out)[0]["value"]), (0, "10.5072/zenodo.1"))
        self.assertEqual(self.run_quiet("record", box.path, "--doi", "nonsense")[0], 2)
        self.assertEqual(self.run_quiet("record", box.path, "--as", "dc")[1].encode(), record.dublin_core(box))
        # A Box that says little: empty fields, DataCite's words for what is unknown, and all rights reserved.
        bare = Box(self.box({**files, "memory.json": {"id": "B0", "name": "Box", "exportedAt": "2026-12-11T08:30:00Z"}}))
        empty = [f["field"] for f in record.fields(bare) if f["value"] is None]
        self.assertEqual(empty, ["doi", "creators", "publisher", "kind", "description", "subjects", "language", "level",
                                 "audience", "address"])
        tree = ET.fromstring(record.datacite(bare))
        self.assertEqual((text("d:identifier"), text("d:creators/d:creator/d:creatorName"), text("d:publisher")),
                         ([":tba"], [":unkn"], [":unkn"]))
        self.assertEqual(text("d:rightsList/d:rights"), ["All rights reserved"])
        told = json.loads(record.inveniordm(bare))["metadata"]
        self.assertEqual(sorted(told), ["identifiers", "publication_date", "related_identifiers", "resource_type", "rights", "title", "version"],
                         "what the Box does not say is left for the form, not filled with a word for unknown")
        self.assertEqual(told["rights"], [{"title": {"en": "All rights reserved"}}])
        self.assertEqual((record.ISO_639_3["nl"], record.ISO_639_3["de"], len(record.ISO_639_3)), ("nld", "deu", 184))
        for form in record.FORMS:
            for path in [SAMPLE] + APP_MADE:
                (json.loads if form == "inveniordm" else ET.fromstring)(record.FORMS[form](Box(path)))
        # A Box never sent has no date, and so no DataCite record and no draft.
        unsent = self.box({**files, "memory.json": {"id": "B0", "name": "Box"}})
        self.assertIsNone(record.datacite(Box(unsent)))
        self.assertIsNone(record.inveniordm(Box(unsent)))
        self.assertEqual(self.run_quiet("record", unsent, "--as", "datacite")[0], 2)
        self.assertEqual(self.run_quiet("record", unsent, "--as", "inveniordm")[0], 2)
        self.assertEqual(self.run_quiet("record", unsent, "--as", "dc")[0], 0)
        tree = ET.fromstring(record.lom(Box(unsent)))
        self.assertEqual([e.tag.split("}")[1] for e in tree], ["general", "metaMetadata", "rights", "relation"],
                         "a Box never sent has a LOM record: without a version, a maker or a date")
        self.assertEqual([e.text for e in tree.findall("l:rights/l:description/l:string", l)], ["All rights reserved"])

    def test_a_published_box_says_what_it_is_and_a_folder_of_them_is_a_catalogue(self):
        """Librarians.md, pieces 6 and 8: Signposting, Highwire meta and a citation on a Box's page, its records beside
        it; a folder of Boxes as a page, a sitemap and an OAI-PMH static repository, all from files on a server."""
        out = os.path.join(self.tmp, "cat")
        code = self.run_quiet("catalogue", os.path.join(SIBLINGS, "box-fixtures", "mem"), out, "--address", "https://example.org/b",
                              "--name", "A <library>", "--email", "lib@example.org", "--gateway", "https://gw.example.org/oai")[0]
        self.assertEqual(code, 0)
        apollo = os.path.join(out, "apollo-moon-flights")
        with open(os.path.join(apollo, "index.html"), encoding="utf-8") as f:
            page = f.read()
        for link in ('<link rel="cite-as" href="https://example.org/b/apollo-moon-flights/">', '<link rel="type" href="https://schema.org/Dataset">',
                     '<link rel="item" href="Apollo%20Moon%20flights.mem" type="application/zip">',
                     '<link rel="license" href="https://creativecommons.org/licenses/by/4.0/">',
                     '<link rel="describedby" href="datacite.xml" type="application/vnd.datacite.datacite+xml"',
                     '<meta name="citation_title" content="Apollo Moon flights">', '<meta name="citation_publication_date" content="2026/11/11">'):
            self.assertIn(link, page)
        self.assertIn("Cite as: Apollo Moon flights (Version 2026-11-11) [Data set]. (2026). https://example.org/b/apollo-moon-flights/", page)
        for name in ("datacite.xml", "oai_dc.xml", "lom.xml", "ro-crate-metadata.json", "Apollo Moon flights.mem"):
            self.assertTrue(os.path.isfile(os.path.join(apollo, name)), name)
        self.assertEqual(Box(os.path.join(apollo, "Apollo Moon flights.mem")).memory["address"], "https://example.org/b/apollo-moon-flights/")
        with open(os.path.join(out, "index.html"), encoding="utf-8") as f:
            index = f.read()
        self.assertIn("<title>A &lt;library&gt;</title>", index)
        graph = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', index, re.S).group(1))
        self.assertEqual((graph["@type"], len(graph["dataset"])), ("DataCatalog", 4))
        self.assertEqual(graph["dataset"][0]["url"], "https://example.org/b/apollo-moon-flights/")
        oai = ET.parse(os.path.join(out, "oai.xml")).getroot()
        o = "{http://www.openarchives.org/OAI/2.0/}"
        self.assertEqual(oai.find(f".//{o}baseURL").text, "https://gw.example.org/oai/example.org/b/oai.xml")
        self.assertEqual(len(oai.findall(f".//{o}record")), 4)
        self.assertEqual(len(ET.parse(os.path.join(out, "sitemap.xml")).getroot()), 5)
        # A hostile maker reads as text on the page, and the folder is never written into twice.
        self.assertEqual(self.run_quiet("catalogue", os.path.join(SIBLINGS, "box-fixtures", "mem"), out, "--address", "https://example.org/b")[0], 2)
        folder = self.box({"memory.json": {"id": "B0", "name": "Box", "exportedAt": "2026-12-11T00:00:00Z", "madeBy": '"><script>x</script>'}})
        self.assertEqual(self.run_quiet("web", folder, os.path.join(self.tmp, "w"), "--address", "https://e.org/x")[0], 0)
        with open(os.path.join(self.tmp, "w", "index.html"), encoding="utf-8") as f:
            page = f.read()
        self.assertNotIn("<script>x", page)
        self.assertIn('content="&quot;&gt;&lt;script&gt;x&lt;/script&gt;"', page)

    def test_compare_jsonld_matches_by_id_and_ignores_order(self):
        a = {"@graph": [{"@id": "x", "k": [1, 2], "n": 1.0}, {"@id": "y"}]}
        self.assertEqual(differences(a, {"@graph": [{"@id": "y"}, {"@id": "x", "k": [2, 1], "n": 1}]}), [])
        self.assertEqual(differences(a, {"@graph": [{"@id": "x", "k": 2, "n": 1}]}),
                         ["y: only in the first", "x k: 1 → -"])

    def test_export_in_place_is_current_repeatable_and_keeps_every_entry(self):
        mem = shutil.copy(SAMPLE, os.path.join(self.tmp, "sample.mem"))
        before = {i.filename: (i.CRC, i.compress_type) for i in zipfile.ZipFile(mem).infolist()}
        self.assertEqual(main(["export", mem, "--in-place"]), 0)
        with open(mem, "rb") as f:
            first = f.read()
        self.assertEqual(main(["export", mem, "--in-place"]), 0)
        with open(mem, "rb") as f:
            self.assertEqual(f.read(), first)
        after = {i.filename: (i.CRC, i.compress_type) for i in zipfile.ZipFile(mem).infolist()}
        self.assertEqual({k: v for k, v in after.items() if k in before}, before)
        self.assertEqual(len(after), len(before) + 2 + 5)     # the page, the JSON-LD, index.html and the viewer's four files
        self.assertEqual(Box(mem).export_state(), "current")
        self.assertEqual(main(["validate", mem]), 0)

    def test_export_in_place_keeps_names_the_zip_does_not_mark_as_utf8(self):
        mem = shutil.copy(os.path.join(SIBLINGS, "box-fixtures/mem/US presidents and wars.mem"), self.tmp)
        before = Box(mem).names
        self.assertIn("Spanish–American War.ics", before)
        self.assertEqual(main(["export", mem, "--in-place"]), 0)
        viewer = ["index.html"] + [html.VIEWER + n for n in ("box.js",) + html.VIEWER_FILES]
        self.assertEqual(sorted(set(Box(mem).names) - set(before)), sorted(list(EXPORT) + viewer))

    def test_a_folder_and_its_package_have_one_digest(self):
        folder = os.path.join(self.tmp, "unpacked")
        zipfile.ZipFile(SAMPLE).extractall(folder)
        self.assertEqual(Box(os.path.join(folder, "Box maker sample")).digest(), Box(SAMPLE).digest())

    def test_app_made_boxes_read_and_export_without_errors(self):
        for path in APP_MADE:
            with self.subTest(os.path.basename(path)):
                box = Box(path)
                self.assertEqual([f for f in validate.findings(box) if f[0].startswith("E")], [])
                graph = json.loads(jsonld.export(box))["@graph"]
                ids = [e["@id"] for e in graph]
                self.assertEqual(len(ids), len(set(ids)))
                loose = {r for e in graph for r in references(e)} - set(ids)
                self.assertTrue(all(r.startswith(("http://", "https://")) for r in loose), loose)
                self.assertIn(b"</html>", html.export(box))

    def test_where_items_came_from_is_provenance(self):
        meta = lambda i, app: {"id": i, "type": "note", "title": i, **({"sourceApp": app} if app else {})}
        files = {}
        for i, app in [("A1", "Photos"), ("A2", "Photos"), ("A3", "Shared"), ("A4", None), ("A5", "Souvenance"), ("A6", "Files")]:
            files.update({f"{i}.md": "", f"{i}.md.meta.json": meta(i, app)})
        folder = self.box(files)
        graph = {e["@id"]: e for e in json.loads(jsonld.export(Box(folder)))["@graph"]}
        photos = graph["#from-photos"]
        self.assertEqual((photos["@type"], photos["instrument"]), ("CreateAction", {"@id": "#app-photos"}))
        self.assertEqual(photos["result"], [{"@id": "urn:uuid:a1"}, {"@id": "urn:uuid:a2"}])
        self.assertEqual(graph["#app-photos"]["sameAs"], {"@id": "http://www.wikidata.org/entity/Q19788937"})
        # Shared and the default name no app: no instrument, and nothing guessed.
        self.assertEqual([("instrument" in graph[a], graph[a]["name"]) for a in ("#from-shared", "#from-manual")],
                         [(False, "Shared in from another app"), (False, "Made by hand")])
        self.assertEqual(graph["#from-souvenance"]["name"], "Made in Souvenance")
        self.assertNotIn("sameAs", graph["#app-files"])     # the core's Files is any file found, not Apple's app
        actions = ["#from-files", "#from-manual", "#from-photos", "#from-shared", "#from-souvenance"]
        self.assertEqual([r["@id"] for r in graph["./"]["mentions"]][:5], actions, "the root mentions the actions first")

    def test_a_hostile_box_renders_as_text(self):
        folder = self.box({
            "x.md": "# <script>alert(1)</script>\n\n[go](javascript:alert(1)) <img src=x onerror=alert(1)> [ok](https://example.org/?a=1&b=2)",
            "x.md.meta.json": {"id": "A1", "type": "note", "title": "<script>alert(2)</script>", "note": "\"><script>"},
            "l.md": "javascript:alert(3)",
            "l.md.meta.json": {"id": "A2", "type": "link", "title": "l", "originalURL": "javascript:alert(3)"},
            "r.rtf": "{\\rtf1 {\\b <script>alert(4)</script>}\\par}",
            "r.rtf.meta.json": {"id": "A3", "type": "note", "title": "r"},
        })
        page = html.export(Box(folder)).decode()
        # No script at all: the viewer is index.html beside it; the Box's own stay text.
        self.assertNotIn("<script", page)
        self.assertIn("&lt;script&gt;alert(2)&lt;/script&gt;", page)
        self.assertNotIn("<img src=x", page)
        self.assertNotIn('href="javascript', page)
        self.assertIn('href="https://example.org/?a=1&amp;b=2"', page)

    def test_the_guide_is_the_numbered_rtf_notes_from_0(self):
        rtf = lambda title, **more: {"id": title[:2].strip() or "X", "type": "note", "title": title, **more}
        folder = self.box({"b.rtf": "{\\rtf1 b}", "b.rtf.meta.json": rtf("10 · Last"),
                           "a.rtf": "{\\rtf1 a}", "a.rtf.meta.json": rtf("2 · Second"),
                           "s.rtf": "{\\rtf1 s}", "s.rtf.meta.json": rtf("0 · Start here"),
                           "o.rtf": "{\\rtf1 o}", "o.rtf.meta.json": {**rtf("Old start", stars=5), "id": "O"}})
        page = html.export(Box(folder)).decode()
        guide = page[page.index('<section id="guide">'):page.index("</section>")]
        self.assertEqual(re.findall(r"<h3>([^<]+)</h3>", guide), ["0 · Start here", "2 · Second", "10 · Last"])

    def test_rtf_as_box_maker_writes_it(self):
        out = html.rtf(r"{\rtf1\uc1{\fonttbl{\f0 Georgia;}}\pard\b\fs40 1 \u183? Title\b0\fs24\par"
                       r"\pard \u8226?\tab One {\b bold} caf\'e9\par}")
        self.assertEqual(out, "<h4>1 · Title</h4>\n<ul>\n<li>One <strong>bold</strong> café</li>\n</ul>")

    def test_each_broken_box_trips_its_rule(self):
        note = lambda i, **more: {"id": i, "type": "note", "title": i, **more}
        relation = lambda **r: json.dumps({"id": "R1", "from": "A1", "to": "A2", "type": "related", **r})
        two = {"a.md": "", "a.md.meta.json": note("A1"), "b.md": "", "b.md.meta.json": note("A2")}
        cases = {
            "E01": {"memory.json": "{"},
            "E02": {"a.md.meta.json": note("A1")},
            "E03": {**two, "b.md.meta.json": note("A1")},
            "E04": {**two, "relations.jsonl": relation(to="NOPE")},
            "E05": {**two, "relations.jsonl": relation(relation="W9")},
            "E06": {**two, "relation-labels.json": [{"id": "W1", "label": "w", "domain": "NOPE"}]},
            "E07": {**two, "a.md.meta.json": note("A1", picture={"item": "A2"})},
            "W01": {**two, "c.md": "", "c.md.meta.json": note("C1"),
                    "relation-labels.json": [{"id": "W1", "label": "w", "domain": "C1"}],
                    "relations.jsonl": relation(relation="W1")},
            "W02": {**two, "relation-labels.json": [{"id": "P1", "label": "p", "value": "text", "domain": "A2", "required": True}],
                    "relations.jsonl": relation(type="instance_of")},
            "W03": {**two, "a.md.meta.json": note("A1", properties={"p": "many"}),
                    "relation-labels.json": [{"id": "P1", "label": "p", "value": "integer"}]},
            "W04": {**two, "a.md.meta.json": note("A1", properties={"p": 1})},
            "W06": {**two, "a.md.meta.json": {**note("A1"), "type": "hologram"}},
            "W07": {**two, "relations.jsonl": relation(type="subclass_of") + "\n" + relation(id="R2", **{"from": "A2"}, to="A1", type="subclass_of")},
            "W08": {"a.md": ""},
            "W09": {**two, "a.md.meta.json": note("A1", properties={"p": [1, 2]}),
                    "relation-labels.json": [{"id": "P1", "label": "p", "value": "integer"}]},
            "W12": {**two, "memory.json": {"id": "B0", "name": "Box", "kind": "novel"}},
        }
        more = [  # the other ways a rule can fail
            ("E02", {"a.md": "", "a.md.meta.json": "{"}),
            ("E02", {"a.md": "", "a.md.meta.json": {"id": "A1", "type": "note"}}),
            ("E03", {**two, "relations.jsonl": relation() + "\n" + relation(type="cites")}),
            ("W06", {**two, "relations.jsonl": relation(type="teleports")}),
            ("W06", {**two, "a.md.meta.json": note("A1", schemaVersion=7)}),
            ("W03", {**two, "a.md.meta.json": note("A1", properties={"p": [1, "two"]}),
                     "relation-labels.json": [{"id": "P1", "label": "p", "value": "integer", "many": True}]}),
            ("W12", {**two, "memory.json": {"id": "B0", "name": "Box", "level": [2, 9]}}),
            ("W12", {**two, "memory.json": {"id": "B0", "name": "Box", "language": "Dutch, mostly"}}),
            ("W12", {**two, "memory.json": {"id": "B0", "name": "Box", "subjects": [{"iri": "http://example.org/x"}]}}),
            ("W12", {**two, "memory.json": {"id": "B0", "name": "Box", "summary": 3}}),
        ]
        for rule, files in list(cases.items()) + more:
            with self.subTest(rule):
                shutil.rmtree(os.path.join(self.tmp, "Box"), ignore_errors=True)
                self.assertIn(rule, self.rules(self.box(files)))

        shutil.rmtree(os.path.join(self.tmp, "Box"))
        many = [{"id": "P1", "label": "p", "value": "integer", "many": True}]
        self.assertEqual(self.rules(self.box({**two, "a.md.meta.json": note("A1", properties={"p": [1, 2]}), "relation-labels.json": many})),
                         [], "several values under a row that says many")
        shutil.rmtree(os.path.join(self.tmp, "Box"))
        words = [{"id": "W1", "label": "w"}, {"id": "P1", "label": "p", "value": "integer", "domain": "W1"}]
        self.assertNotIn("E06", self.rules(self.box({**two, "relation-labels.json": words})))
        stale = {"ro-crate-metadata.json": {"@graph": [{"@id": "./", "contentDigest": "sha256:0"}]}}
        self.assertEqual(Box(self.box(stale)).export_state(), "stale")
        self.assertIn(("W05", "ro-crate-metadata.json", "the export is stale"), validate.findings(Box(self.box(stale))))

    def test_a_sentence_between_classes_is_held_to_its_row_as_classes(self):
        """Format.md §6: a relation with a quantifier is between two classes, so W01 asks a class end to be the row's
        class or a kind of it, not one of its members; a `value` sentence leads to a thing, a member as any end."""
        cls = lambda i: {"id": i, "type": "class", "title": i}
        note = lambda i: {"id": i, "type": "note", "title": i}
        files = {"m.md": "", "m.md.meta.json": cls("Moon"), "p.md": "", "p.md.meta.json": cls("Planet"),
                 "g.md": "", "g.md.meta.json": cls("Giant"), "s.md": "", "s.md.meta.json": cls("Star"),
                 "e.md": "", "e.md.meta.json": note("Earth"),
                 "relation-labels.json": [{"id": "W1", "label": "orbits", "domain": "Moon", "range": "Planet"}]}
        def sentence(i, frm, to, kind="some"):
            return json.dumps({"id": i, "from": frm, "to": to, "type": "related", "relation": "W1", "quantifier": {"kind": kind}})
        kind_of = json.dumps({"id": "K1", "from": "Giant", "to": "Planet", "type": "subclass_of"})
        earth = json.dumps({"id": "I1", "from": "Earth", "to": "Planet", "type": "instance_of"})
        fits = [sentence("S1", "Moon", "Planet"), sentence("S2", "Moon", "Giant"), sentence("S3", "Moon", "Earth", "value"), kind_of, earth]
        self.assertEqual(self.rules(self.box({**files, "relations.jsonl": "\n".join(fits)})), [], "a class, a kind of it, a member for value")
        shutil.rmtree(os.path.join(self.tmp, "Box"))
        wrong = [sentence("S4", "Star", "Planet"), sentence("S5", "Moon", "Star", "value")]
        found = validate.findings(Box(self.box({**files, "relations.jsonl": "\n".join(wrong)})))
        self.assertEqual(sorted(where for rule, where, _ in found if rule == "W01"), ["relation S4", "relation S5"])

    def test_a_values_source_on_cites_asks_no_row(self):
        """Format.md §6, a value's source: property, address, read and year on a cites relation are its own, checked
        by how each is written; on another relation, or any other name on cites, a row is still asked."""
        note = lambda i: {"id": i, "type": "note", "title": i}
        two = {"a.md": "", "a.md.meta.json": note("A1"), "s.md": "", "s.md.meta.json": note("S1")}
        def cites(**properties):
            return json.dumps({"id": "R1", "from": "A1", "to": "S1", "type": "cites", "properties": properties})
        good = cites(property="Height", address="https://www.wikidata.org/wiki/Q155", read="2026-12-18", year=2021)
        self.assertEqual(self.rules(self.box({**two, "relations.jsonl": good})), [])
        shutil.rmtree(os.path.join(self.tmp, "Box"))
        bad = cites(property="Height", address="the museum's page", read="yesterday", year="2021")
        found = validate.findings(Box(self.box({**two, "relations.jsonl": bad})))
        self.assertEqual(sorted(m.split('"')[1] for rule, _, m in found if rule == "W03"), ["address", "read", "year"])
        shutil.rmtree(os.path.join(self.tmp, "Box"))
        other = json.dumps({"id": "R1", "from": "A1", "to": "S1", "type": "related", "properties": {"address": "https://x.org"}})
        self.assertEqual(self.rules(self.box({**two, "relations.jsonl": other})), ["W04"])
        shutil.rmtree(os.path.join(self.tmp, "Box"))
        self.assertEqual(self.rules(self.box({**two, "relations.jsonl": cites(page=3)})), ["W04"])

    def test_a_name_from_elsewhere_and_several_values_are_exported(self):
        """Format.md §4 and §9: an item's and a row's iri are said beside their own names; a list is several values, in
        every export, with what is not a plain value dropped from it."""
        crew = {"id": "P1", "label": "Crew", "value": "text", "many": True, "iri": "https://example.org/crew"}
        days = {"id": "P2", "label": "Landed on", "value": "date", "many": True}
        word = {"id": "W1", "label": "flew on", "iri": "https://example.org/flewOn"}
        meta = {"id": "A1", "type": "note", "title": "Apollo 11", "iri": "https://example.org/apollo11",
                "properties": {"Crew": ["Armstrong", {"no": 1}, "Aldrin"], "Landed on": ["1969-07-20"], "Gone": [{"no": 1}]}}
        folder = self.box({"a.md": "", "a.md.meta.json": meta, "relation-labels.json": [crew, days, word]})
        box = Box(folder)
        g = {e["@id"]: e for e in json.loads(jsonld.export(box))["@graph"]}
        item = g["urn:uuid:a1"]
        self.assertEqual(item["sameAs"], {"@id": "https://example.org/apollo11"})
        self.assertEqual(item["uuid:p1"], ["Armstrong", "Aldrin"])
        self.assertEqual(item["uuid:p2"], ["1969-07-20"])
        self.assertNotIn("additionalProperty", item, "a list with nothing plain in it is no value")
        self.assertEqual((g["urn:uuid:p1"]["many"], g["urn:uuid:p1"]["owl:equivalentProperty"]), (True, {"@id": "https://example.org/crew"}))
        self.assertEqual(g["urn:uuid:w1"]["owl:equivalentProperty"], {"@id": "https://example.org/flewOn"})
        self.assertEqual(g["https://example.org/flewOn"]["@type"], jsonld.PROPERTY, "a term the crate points to is described in it")
        sql = sqlite.script(box).decode()
        self.assertIn("INSERT INTO item_values VALUES ('urn:uuid:a1', 'Crew', 'Armstrong', NULL, NULL, NULL);\n"
                      "INSERT INTO item_values VALUES ('urn:uuid:a1', 'Crew', 'Aldrin', NULL, NULL, NULL);", sql)
        self.assertIn("NULL, NULL, NULL, NULL, 'https://example.org/apollo11');", sql)
        self.assertIn("'urn:uuid:p1', 'Crew', 'property', 'text', NULL, NULL, NULL, NULL, NULL, NULL, NULL, 1, 'https://example.org/crew', NULL);", sql)
        cypher_text = cypher.export(box).decode()
        self.assertIn('`Crew`: ["Armstrong", "Aldrin"]', cypher_text)
        self.assertIn('`Landed on`: [date("1969-07-20")]', cypher_text)
        self.assertIn('iri: "https://example.org/apollo11"', cypher_text)
        self.assertIn('many: true, iri: "https://example.org/crew"', cypher_text)
        page = html.export(box).decode()
        self.assertIn("<td>Armstrong, Aldrin</td>", page)

    def test_a_link_and_a_choice_are_kinds_of_value(self):
        """Format.md §9: a link is a web address, a choice one of its row's choices, in order."""
        site = {"id": "P1", "label": "Site", "value": "link"}
        outcome = {"id": "P2", "label": "Outcome", "value": "choice", "choices": ["Landed", "Aborted", "Orbit only"]}
        rows = [site, outcome]
        def box(properties):
            meta = {"id": "A1", "type": "note", "title": "a", "created": "2026-01-01T00:00:00Z", "properties": properties}
            return self.box({"a.md": "", "a.md.meta.json": meta, "relation-labels.json": rows})
        good = box({"Site": "https://www.nasa.gov/apollo-11", "Outcome": "Landed"})
        self.assertEqual(self.rules(good), [])
        self.assertEqual(self.rules(box({"Site": "nasa gov", "Outcome": "Crashed"})), ["W03", "W10"])
        good = Box(good)
        g = {e["@id"]: e for e in json.loads(jsonld.export(good))["@graph"]}
        self.assertEqual(g["urn:uuid:p1"]["rdfs:range"], {"@id": "http://www.w3.org/2001/XMLSchema#anyURI"})
        self.assertEqual(g["urn:uuid:p2"]["choices"], ["Landed", "Aborted", "Orbit only"])
        self.assertIn("""'choice', NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, '["Landed", "Aborted", "Orbit only"]');""",
                      sqlite.script(good).decode())
        self.assertIn('choices: ["Landed", "Aborted", "Orbit only"]', cypher.export(good).decode())

    def test_how_relations_behave(self):
        """Format.md §9: symmetric, transitive and functional, as OWL's kinds of property; only one is checked."""
        married = {"id": "W1", "label": "is married to", "symmetric": True, "functional": True}
        part = {"id": "W2", "label": "is part of", "transitive": True}
        def meta(i):
            return {"id": i, "type": "note", "title": i, "created": "2026-01-01T00:00:00Z"}
        def rel(i, a, b, row):
            return json.dumps({"id": i, "from": a, "to": b, "types": ["related"], "relation": row})
        files = {f"{i}.md": "" for i in ("A1", "A2", "A3")}
        files.update({f"{i}.md.meta.json": meta(i) for i in ("A1", "A2", "A3")})
        files["relation-labels.json"] = [married, part]
        files["relations.jsonl"] = rel("R1", "A1", "A2", "W1") + "\n" + rel("R2", "A2", "A3", "W2") + "\n"
        self.assertEqual(self.rules(self.box(files)), [])
        g = {e["@id"]: e for e in json.loads(jsonld.export(Box(self.box(files))))["@graph"]}
        self.assertIn("owl:SymmetricProperty", g["urn:uuid:w1"]["@type"])
        self.assertIn("owl:FunctionalProperty", g["urn:uuid:w1"]["@type"])
        self.assertIn("owl:TransitiveProperty", g["urn:uuid:w2"]["@type"])
        self.assertIn('symmetric: true, functional: true', cypher.export(Box(self.box(files))).decode())
        # A3 married to A2, who is married to A1 already: read both ways, A2 has two.
        files["relations.jsonl"] += rel("R3", "A3", "A2", "W1") + "\n"
        self.assertEqual(self.rules(self.box(files)), ["W11"])

    def test_a_class_is_an_item_of_its_own(self):
        """Format.md §3: an item of type class is a class before anything is one, in every export; a note something is a
        stays one too (a Box from before the type)."""
        folder = self.box({"Mission.md": "# Mission\n\nA flight with a crew.\n",
                           "Mission.md.meta.json": {"id": "C1", "type": "class", "title": "Mission"},
                           "Rocket.md": "", "Rocket.md.meta.json": {"id": "N1", "type": "note", "title": "Rocket"},
                           "Saturn V.md": "", "Saturn V.md.meta.json": {"id": "A1", "type": "note", "title": "Saturn V"},
                           "relations.jsonl": json.dumps({"id": "R1", "from": "A1", "to": "N1", "types": ["instance_of"]})})
        box = Box(folder)
        self.assertEqual(box.classes, {"C1", "N1"})
        self.assertEqual(self.rules(folder), [])
        g = {e["@id"]: e for e in json.loads(jsonld.export(box))["@graph"]}
        self.assertEqual(g["urn:uuid:c1"]["@type"], ["DefinedTerm", "rdfs:Class"])
        self.assertEqual(g["urn:uuid:c1"]["description"], "A flight with a crew.")
        self.assertIn("SET n:`Class`, n += {", cypher.export(box).decode())
        self.assertIn("<h3>Classes</h3>", html.export(box).decode())

    def test_unpack_then_pack_keeps_every_file_and_date(self):
        for path in [SAMPLE] + APP_MADE:
            with self.subTest(os.path.basename(path)):
                out = os.path.join(self.tmp, os.path.basename(path))
                self.assertEqual(main(["unpack", path, out]), 0)
                folder = os.path.join(out, Box(path).root_name)
                self.assertEqual(main(["pack", folder, "--no-export"]), 0)
                read = lambda box: {n: (box.read(n), box.modified(n)) for n in box.names}
                self.assertEqual(read(Box(folder + ".mem")), read(Box(path)))
                self.assertEqual(diff.changes(Box(path), Box(folder + ".mem")), [])     # UC5

    def test_pack_refuses_a_folder_that_is_not_a_box_and_names_the_ones_inside(self):
        # unpack makes the Box folder inside the folder it is given: packing that one gave a Box without a name (#10).
        # Nor is a memory.json without its id and name a Box to send (E01).
        out = os.path.join(self.tmp, "unpacked")
        self.assertEqual(self.run_quiet("unpack", APP_MADE[0], out)[0], 0)
        folder = os.path.join(out, Box(APP_MADE[0]).root_name)
        said = io.StringIO()
        with contextlib.redirect_stderr(said):
            self.assertEqual(main(["pack", out, "-o", os.path.join(self.tmp, "repacked.mem")]), 3)
        self.assertEqual(said.getvalue(), f"box-cli: {out}: no memory.json, so not a Box folder; the Box folder is {folder}\n")
        empty = os.path.join(self.tmp, "empty")
        os.makedirs(empty)
        said = io.StringIO()
        with contextlib.redirect_stderr(said):
            self.assertEqual(main(["pack", empty]), 3)
        self.assertEqual(said.getvalue(), f"box-cli: {empty}: no memory.json, so not a Box folder\n")
        two = os.path.join(self.tmp, "two")
        for path in APP_MADE[:2]:
            self.assertEqual(self.run_quiet("unpack", path, two)[0], 0)
        named = ", ".join(os.path.join(two, Box(p).root_name) for p in APP_MADE[:2])
        said = io.StringIO()
        with contextlib.redirect_stderr(said):
            self.assertEqual(main(["pack", two]), 3)
        self.assertEqual(said.getvalue(), f"box-cli: {two}: no memory.json, so not a Box folder; the Box folders in it are {named}\n")
        for memory in ('{"id": "B0"}', "{"):
            with self.subTest(memory):
                os.makedirs(empty, exist_ok=True)
                with open(os.path.join(empty, "memory.json"), "w", encoding="utf-8") as f:
                    f.write(memory)
                said = io.StringIO()
                with contextlib.redirect_stderr(said):
                    self.assertEqual(main(["pack", empty]), 3, "E01: no Box to send")
                self.assertIn(f"box-cli: {empty}: memory.json: ", said.getvalue())
        self.assertEqual(sorted(os.listdir(self.tmp)), ["empty", "two", "unpacked"], "nothing was written")
        self.assertEqual(self.run_quiet("pack", folder, "-o", os.path.join(self.tmp, "repacked.mem"))[0], 0)
        self.assertEqual(diff.changes(Box(APP_MADE[0]), Box(os.path.join(self.tmp, "repacked.mem"))), [])

    def test_ro_crate_and_web_refuse_what_pack_refuses(self):
        # What goes to an archive or a web server is a Box with its id and name, as for pack (#17, #19).
        out = os.path.join(self.tmp, "unpacked")
        self.assertEqual(self.run_quiet("unpack", APP_MADE[0], out)[0], 0)
        folder = os.path.join(out, Box(APP_MADE[0]).root_name)
        nameless = os.path.join(self.tmp, "nameless")
        os.makedirs(nameless)
        with open(os.path.join(nameless, "memory.json"), "w", encoding="utf-8") as f:
            f.write('{"id": "B0"}')
        nameless_mem = os.path.join(self.tmp, "nameless.mem")
        with zipfile.ZipFile(nameless_mem, "w") as z:
            z.writestr("Box/memory.json", '{"id": "B0"}')
        crate = os.path.join(self.tmp, "crate.zip")
        with open(crate, "wb") as f:
            f.write(b"before")
        cases = {out: f"box-cli: {out}: no memory.json, so not a Box folder; the Box is {folder}\n",
                 nameless: f"box-cli: {nameless}: memory.json: ", nameless_mem: f"box-cli: {nameless_mem}: memory.json: "}
        for given, message in cases.items():
            for argv in (["ro-crate", given, "-o", crate], ["web", given, os.path.join(self.tmp, "site"),
                                                            "--address", "https://example.org/box/"]):
                with self.subTest(argv):
                    said = io.StringIO()
                    with contextlib.redirect_stderr(said):
                        self.assertEqual(main(argv), 3)
                    self.assertTrue(said.getvalue().startswith(message), said.getvalue())
        # Nor does export --in-place write into either nameless Box.
        for given in (nameless, nameless_mem):
            with self.subTest(given):
                before = sorted(os.listdir(nameless)), os.path.getmtime(nameless_mem)
                said = io.StringIO()
                with contextlib.redirect_stderr(said):
                    self.assertEqual(main(["export", given, "--in-place"]), 3)
                self.assertTrue(said.getvalue().startswith(f"box-cli: {given}: memory.json: "), said.getvalue())
                self.assertEqual((sorted(os.listdir(nameless)), os.path.getmtime(nameless_mem)), before)
        with open(crate, "rb") as f:
            self.assertEqual(f.read(), b"before", "an existing crate is left as it was")
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "site")))
        self.assertFalse(any(n.endswith(".partial") for n in os.listdir(self.tmp)))
        # A catalogue leaves the nameless Box out and publishes the rest.
        boxes_dir = os.path.join(self.tmp, "boxes")
        os.makedirs(boxes_dir)
        shutil.copy(nameless_mem, boxes_dir)
        shutil.copy(APP_MADE[0], boxes_dir)
        said = io.StringIO()
        with contextlib.redirect_stderr(said):
            self.assertEqual(main(["catalogue", boxes_dir, os.path.join(self.tmp, "cat"), "--address", "https://example.org/"]), 0)
        self.assertIn("nameless.mem: memory.json: ", said.getvalue())
        self.assertIn("(left out)", said.getvalue())
        with open(os.path.join(self.tmp, "cat", "catalogue.json"), encoding="utf-8") as f:
            self.assertEqual(len(json.load(f)), 1)
        # The Box folder itself still makes its crate.
        self.assertEqual(self.run_quiet("ro-crate", folder, "-o", crate)[0], 0)
        self.assertEqual(Box(crate).memory["id"], Box(APP_MADE[0]).memory["id"])

    def test_diff_finds_each_kind_of_edit(self):
        main_quiet = lambda *argv: self.run_quiet(*argv)[0]
        folder = os.path.join(self.tmp, "Box maker sample")
        self.assertEqual(main_quiet("unpack", SAMPLE, self.tmp), 0)

        def edit(name, change):
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                data = json.load(f)
            change(data)
            with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False)
        edit("Jupiter.record.json.meta.json", lambda d: (d.update(tags=["sample", "gas giant"]), d["properties"].update(Diameter=142984)))
        edit("memory.json", lambda d: d.update(license="All rights reserved", exportedAt="2030-01-01T00:00:00Z"))
        edit("relation-labels.json", lambda rows: rows[0].update(label="circles"))
        with open(os.path.join(folder, "Moon.md"), "a", encoding="utf-8") as f:
            f.write("One more line.\n")
        with open(os.path.join(folder, "relations.jsonl"), encoding="utf-8") as f:
            first, *rest = f.read().splitlines()
        with open(os.path.join(folder, "relations.jsonl"), "w", encoding="utf-8") as f:
            f.write("\n".join(rest) + "\n")
        with open(os.path.join(folder, "Saturn.md"), "w", encoding="utf-8") as f:
            f.write("# Saturn\n")
        with open(os.path.join(folder, "Saturn.md.meta.json"), "w", encoding="utf-8") as f:
            json.dump({"id": "5A7C0000-0000-4000-8000-000000000001", "type": "note", "title": "Saturn"}, f)

        changes = diff.changes(Box(SAMPLE), Box(folder))
        found = {(c["kind"], c["change"], c["title"]): c["fields"] for c in changes}
        self.assertEqual(found[("box", "changed", "Box maker sample")],
                         {"license": ["https://creativecommons.org/licenses/by/4.0/", "All rights reserved"]})
        self.assertEqual(found[("item", "changed", "Jupiter")], {"tags": [["sample"], ["sample", "gas giant"]], "property Diameter": [139820, 142984]})
        self.assertEqual(list(found[("item", "changed", "Moon")]), ["file"])
        self.assertIn(("item", "added", "Saturn"), found)
        self.assertEqual([k for k in found if k[0] == "word"][0][1:], ("changed", "circles"))
        self.assertEqual([(c["change"], c["id"]) for c in changes if c["kind"] == "relation"],
                         [("removed", json.loads(first)["id"].upper())])
        self.assertEqual(len(found), 6)
        self.assertEqual(main_quiet("diff", SAMPLE, folder), 1)
        self.assertEqual(main_quiet("diff", SAMPLE, SAMPLE), 0)

    def test_path_reads_the_shortest_chain(self):
        def path(*argv):
            code, out = self.run_quiet("path", SAMPLE, *argv, "--json")
            return code, [(s["reads"], s["title"]) for s in json.loads(out)["steps"]] if code == 0 else None
        self.assertEqual(path("io", "juno arrives at jupiter"),
                         (0, [("orbits", "Jupiter"), ("was visited by", "Juno arrives at Jupiter")]))
        self.assertEqual(path("earth", "jupiter", "--classes"), (0, [("is a", "Planet"), ("has the example", "Jupiter")]))
        self.assertNotIn("is a", [reads for reads, _ in path("earth", "jupiter")[1]])
        self.assertEqual(path("io", "io"), (0, []))
        folder = self.box({"a.md": "", "a.md.meta.json": {"id": "A1", "type": "note", "title": "a"},
                           "b.md": "", "b.md.meta.json": {"id": "B1", "type": "note", "title": "b"}})
        self.assertEqual(self.run_quiet("path", folder, "a", "b")[0], 1)

    def test_json_fields_are_documented_and_plain_output_fits_80_columns(self):
        with open(os.path.join(HERE, "..", "json.md"), encoding="utf-8") as f:
            documented = f.read()

        def keys(value):
            if isinstance(value, dict):
                for k, v in value.items():
                    yield k
                    if k not in ("items", "fields", "properties") or isinstance(v, list):
                        yield from keys(v)
            elif isinstance(value, list):
                for v in value:
                    yield from keys(v)
        commands = [["info", SAMPLE], ["ls", SAMPLE], ["show", SAMPLE, "jupiter"], ["validate", SAMPLE], ["record", SAMPLE],
                    ["path", SAMPLE, "io", "juno arrives at jupiter"], ["diff", SAMPLE, APP_MADE[0]]]
        for argv in commands:
            with self.subTest(argv[0]):
                for k in set(keys(json.loads(self.run_quiet(*argv, "--json")[1]))):
                    self.assertTrue(f"`{k}`" in documented, f"json.md does not explain `{k}`")
        for path in [SAMPLE] + APP_MADE:
            for argv in (["info", path], ["ls", path], ["record", path], ["show", path, Box(path).relations[0]["from"]],
                         ["path", path, Box(path).relations[0]["from"], Box(path).relations[-1]["to"]]):
                with self.subTest(argv[0], box=os.path.basename(path)):
                    self.assertTrue(all(len(line) <= 80 for line in self.run_quiet(*argv)[1].splitlines()))

    def run_quiet(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = main(list(argv))
        return code, out.getvalue()

    def test_pack_adds_a_current_export_and_leaves_the_folder(self):
        folder = self.box({"a.md": "", "a.md.meta.json": {"id": "A1", "type": "note", "title": "a"}})
        self.assertEqual(main(["pack", folder]), 0)
        self.assertEqual(Box(folder + ".mem").export_state(), "current")
        self.assertEqual(Box(folder).export_state(), "missing")

    def test_ro_crate_puts_the_crate_at_the_zips_root_with_utf8_names(self):
        folder = self.box({"Hadley–Apennine.md": "", "Hadley–Apennine.md.meta.json": {"id": "A1", "type": "note", "title": "a"}})
        self.assertEqual(main(["pack", folder]), 0)
        self.assertEqual(self.run_quiet("ro-crate", folder + ".mem")[0], 0)
        with zipfile.ZipFile(folder + ".zip") as z:
            names = z.namelist()
            self.assertIn("ro-crate-metadata.json", names)
            self.assertIn("Hadley–Apennine.md", names)
            # Without the UTF-8 flag a reader that follows the zip standard (Python, Windows) garbles the name.
            self.assertTrue(all(i.flag_bits & 0x800 for i in z.infolist() if not i.filename.isascii()))

    def test_what_the_app_would_refuse_is_neither_read_nor_packed(self):
        bomb = os.path.join(self.tmp, "bomb.mem")
        with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("Box/memory.json", '{"id": "B0", "name": "Box"}')
            z.writestr("Box/zeros.txt", bytes(2 << 20))
        self.assertEqual(main(["info", bomb]), 3)
        many = os.path.join(self.tmp, "many.mem")
        with zipfile.ZipFile(many, "w") as z:
            for n in range(10_001):
                z.writestr(f"Box/{n}", "")
        self.assertEqual(main(["info", many]), 3)
        folder = self.box({"zeros.txt": "\0" * (2 << 20)})
        self.assertEqual(main(["pack", folder]), 3)
        self.assertFalse(any(n.startswith("Box.mem") for n in os.listdir(self.tmp)))

    def test_packages_read_as_the_app_unpacks_them(self):
        with open(os.path.join(SIBLINGS, "box-fixtures/expected/mem.json"), encoding="utf-8") as f:
            expected = json.load(f)
        self.assertEqual(sorted(expected), [os.path.basename(p) for p in APP_MADE])
        for path in APP_MADE:
            with self.subTest(os.path.basename(path)):
                box, want = Box(path), expected[os.path.basename(path)]
                self.assertEqual(box.root_name, want["folder"])
                self.assertEqual(sorted((i["id"], f'{box.root_name}/{i["path"]}', i["meta"]["title"], i["meta"]["type"])
                                        for i in box.items.values()),
                                 sorted((i["id"], i["path"], i["title"], i["type"]) for i in want["items"]))
                self.assertEqual([uid(r["id"]) for r in box.relations], want["relations"])
                self.assertEqual(json.loads(box.read("film.json")) if "film.json" in box.names else [], want["film"])

    def test_show_and_ls_name_items_by_id_prefix_or_title(self):
        def run(*argv):
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                code = main(list(argv))
            return code, out.getvalue()
        code, out = run("show", SAMPLE, "JUPITER", "--json")
        jupiter = json.loads(out)
        self.assertEqual((code, jupiter["classes"]), (0, ["Planet"]))
        self.assertEqual(jupiter["properties"]["Diameter"]["value"], 139820)
        self.assertIn({"is orbited by", "Io"}, [{r["reads"], r["title"]} for r in jupiter["relations"]])
        self.assertEqual(run("show", SAMPLE, jupiter["id"][:6].lower())[0], 0)
        self.assertEqual(run("show", SAMPLE, "a")[0], 2)          # several ids start with A
        self.assertEqual(run("show", SAMPLE, "Pluto")[0], 2)
        code, out = run("ls", SAMPLE, "--class", "planet", "--json")
        self.assertEqual(sorted(r["title"] for r in json.loads(out)), ["Earth", "Jupiter"])

    def test_export_and_pack_warn_of_heic_images(self):
        folder = self.box({"a.heic": "", "a.heic.meta.json": {"id": "A1", "type": "image", "title": "a"}})
        for argv in (["export", folder, "--in-place"], ["pack", folder], ["export", folder, "--stdout", "html"]):
            with self.subTest(argv[-1]):
                err = io.StringIO()
                with contextlib.redirect_stdout(io.TextIOWrapper(io.BytesIO())), contextlib.redirect_stderr(err):
                    self.assertEqual(main(argv), 0)
                self.assertIn("1 HEIC image in the preview show only in Safari: a.heic", err.getvalue())
        err = io.StringIO()
        with contextlib.redirect_stdout(io.TextIOWrapper(io.BytesIO())), contextlib.redirect_stderr(err):
            main(["export", folder, "--stdout", "jsonld"])
        self.assertEqual(err.getvalue(), "")

    def test_the_export_carries_the_viewer_and_the_boxs_text(self):
        made = dict(html.viewer_files(Box(SAMPLE)))
        self.assertEqual(sorted(made), sorted(["index.html"] + [html.VIEWER + n for n in ("box.js",) + html.VIEWER_FILES]))
        self.assertIn(box_module.VIEWER_MARK, made["index.html"].decode())
        source = made[html.VIEWER + "box.js"].decode()
        self.assertTrue(source.startswith("window.SOUV_BOX = ") and source.endswith(";\n"))
        data = json.loads(source[len("window.SOUV_BOX = "):-2])
        self.assertEqual(data["name"], "Box maker sample")
        self.assertIn("Jupiter and its shrunken Great Red Spot.jpg", data["names"])       # an image: named, not carried
        self.assertNotIn("Jupiter and its shrunken Great Red Spot.jpg", data["text"])
        self.assertIn("relations.jsonl", data["text"])
        self.assertFalse([n for n in data["names"] if n.startswith(html.VIEWER) or n in EXPORT])
        out = os.path.join(self.tmp, "site")
        self.assertEqual(self.run_quiet("viewer", out)[0], 0)
        self.assertEqual(sorted(os.listdir(out)), sorted(("index.html",) + html.VIEWER_FILES + ("desk.html", "desk.css", "desk.js", "record.js")))

    def test_a_boxs_own_index_html_is_kept(self):
        folder = self.box({"index.html": "<p>My page</p>", "index.html.meta.json": {"id": "A1", "type": "file", "title": "My page"}})
        box = Box(folder)
        self.assertIn("A1", box.items, "an index.html without the viewer's mark is the Box's")
        self.assertEqual(html.viewer_files(box), {}, "and no viewer is written over it")
        self.assertEqual(main(["export", folder, "--in-place"]), 0)
        with open(os.path.join(folder, "index.html"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "<p>My page</p>")

    @unittest.skipUnless(shutil.which("node"), "the viewer's model is tested with Node")
    def test_the_viewer_model_in_node(self):
        result = subprocess.run(["node", "--test", os.path.join(HERE, "viewer.test.js")], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout[-3000:] + result.stderr[-2000:])

    def test_validate_says_the_outcome_and_show_reads_in_order(self):
        # #16: a line a Box on stdout; an item's properties before the app's fields, its relations by how they read.
        clean = self.box({})
        self.assertEqual(main(["export", clean, "--in-place"]), 0)
        code, out = self.run_quiet("validate", SAMPLE, clean)
        self.assertEqual((code, out), (0, f"{SAMPLE}: 0 errors, 2 warnings\n{clean}: ok\n"))
        self.assertEqual(self.run_quiet("validate", "--json", clean)[1], "[]\n", "--json is only the JSON")
        lines = self.run_quiet("show", APP_MADE[0], "Neil Armstrong")[1].splitlines()
        item = Box(APP_MADE[0]).items[uid(next(i for i, it in Box(APP_MADE[0]).items.items()
                                               if it["meta"]["title"] == "Neil Armstrong"))]["meta"]
        keys = [line.split(":")[0] for line in lines[1:] if not line.startswith("  ")]
        for name in item.get("properties") or {}:
            self.assertLess(keys.index(name), keys.index("sourceApp"))
        relations = [line.strip() for line in lines if line.startswith("  ")]
        self.assertEqual(relations, sorted(relations, key=str.casefold))
    def test_the_counts_say_what_they_count(self):
        # info counts every relation, the MCP model those between items: each says how the two meet (#15).
        out = self.run_quiet("info", SAMPLE)[1]
        self.assertIn("relations:     17, of which 7 say what kind an item is (is a, is a kind of)\n", out)
        self.assertIn("words:         3 of the Box's own, besides the built-in ones\n", out)
        first = Desk(Box(SAMPLE)).model()[0].splitlines()[0]
        self.assertTrue(first.endswith("10 relations between them, besides 7 that say what kind of thing an item is "
                                       "(is a, is a kind of)."), first)
    def test_version(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as done:
            main(["--version"])
        self.assertEqual(done.exception.code, 0)
        self.assertEqual(out.getvalue(), f"box-cli {box_cli.__version__}\n")

    def test_help(self):
        for args, usage in ((["--help"], "box-cli"), (["export", "--help"], "box-cli export")):
            with self.subTest(args=args):
                out = io.StringIO()
                with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as done:
                    main(args)
                self.assertEqual(done.exception.code, 0)
                self.assertIn(usage, out.getvalue())

    def test_short_output_to_a_closed_pipe(self):
        # A short write may first hit the pipe at interpreter exit, so run the CLI in a child process (#33).
        for args in (["--help"], ["export", "--help"], ["--version"], ["info", SAMPLE]):
            with self.subTest(args=args):
                read, write = os.pipe()
                os.close(read)
                with os.fdopen(write, "wb") as pipe:
                    result = subprocess.run([sys.executable, "-m", "box_cli", *args], cwd=os.path.dirname(HERE),
                                            stdout=pipe, stderr=subprocess.PIPE)
                self.assertEqual((result.returncode, result.stderr), (0, b""))

    def test_a_closed_pipe_ends_quietly(self):
        """A downstream `head` closes the pipe: the export ends with no error message and exit 0 (issue #14)."""
        folder = self.box({})
        read, write = os.pipe()
        os.close(read)                      # the reader has gone, as after `head`
        saved = os.dup(1)
        os.dup2(write, 1)
        os.close(write)
        errors = io.StringIO()
        try:
            with contextlib.redirect_stderr(errors):
                code = main(["export", folder, "--stdout", "jsonld"])
        finally:
            os.dup2(saved, 1)
            os.close(saved)
        self.assertEqual(code, 0)
        self.assertEqual(errors.getvalue(), "")

    def test_exit_codes(self):
        self.assertEqual(main(["validate", SAMPLE]), 0)
        self.assertEqual(main(["validate", "--strict", SAMPLE]), 1)
        self.assertEqual(main(["info", os.path.join(self.tmp, "nothing.mem")]), 3)


if __name__ == "__main__":
    unittest.main()
