"""Run from the repository: python3 -m unittest discover tests"""
import contextlib
import glob
import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
import zipfile

from souv import html, jsonld, validate
from souv.box import EXPORT, Box, uid
from souv.cli import main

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


class SouvTests(unittest.TestCase):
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

    def test_the_sample_exports_56_entities_that_all_resolve(self):
        graph = json.loads(jsonld.export(Box(SAMPLE)))["@graph"]
        own = [e for e in graph if e["@id"].startswith(jsonld.NS)]
        self.assertEqual((len(graph) - len(own), len(own)), (56, len(jsonld.OWN)))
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
                                 ("All rights reserved", "All rights reserved"), (None, None)]:
            with self.subTest(license):
                memory = {"id": "B0", "name": "Box", **({"license": license} if license else {})}
                root = json.loads(jsonld.export(Box(self.box({"memory.json": memory}))))["@graph"][1]
                self.assertEqual(root.get("license"), written)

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

    def test_no_term_overrides_the_ro_crate_context(self):
        with open(os.path.join(HERE, "ro-crate-1.3-context.jsonld"), encoding="utf-8") as f:
            crate = json.load(f)["@context"]
        self.assertEqual(set(jsonld.CONTEXT) & set(crate), set())

    def test_exports_are_as_expected(self):
        """UPDATE_FIXTURES=1 rewrites ../box-fixtures/expected/<name>.ro-crate-metadata.json; read the difference."""
        for path in APP_MADE:
            name = os.path.splitext(os.path.basename(path))[0] + ".ro-crate-metadata.json"
            expected = os.path.join(SIBLINGS, "box-fixtures/expected", name)
            made = jsonld.export(Box(path))
            if os.environ.get("UPDATE_FIXTURES"):
                with open(expected, "wb") as f:
                    f.write(made)
            with self.subTest(name), open(expected, encoding="utf-8") as f:
                self.assertEqual(differences(json.load(f), json.loads(made)), [])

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
        self.assertEqual(len(after), len(before) + 2)
        self.assertEqual(Box(mem).export_state(), "current")
        self.assertEqual(main(["validate", mem]), 0)

    def test_export_in_place_keeps_names_the_zip_does_not_mark_as_utf8(self):
        mem = shutil.copy(os.path.join(SIBLINGS, "box-fixtures/mem/US presidents and wars.mem"), self.tmp)
        before = Box(mem).names
        self.assertIn("Spanish–American War.ics", before)
        self.assertEqual(main(["export", mem, "--in-place"]), 0)
        self.assertEqual(sorted(set(Box(mem).names) - set(before)), sorted(EXPORT))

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
        self.assertNotIn("<script", page)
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
        }
        more = [  # the other ways a rule can fail
            ("E02", {"a.md": "", "a.md.meta.json": "{"}),
            ("E02", {"a.md": "", "a.md.meta.json": {"id": "A1", "type": "note"}}),
            ("E03", {**two, "relations.jsonl": relation() + "\n" + relation(type="cites")}),
            ("W06", {**two, "relations.jsonl": relation(type="teleports")}),
            ("W06", {**two, "a.md.meta.json": note("A1", schemaVersion=4)}),
        ]
        for rule, files in list(cases.items()) + more:
            with self.subTest(rule):
                shutil.rmtree(os.path.join(self.tmp, "Box"), ignore_errors=True)
                self.assertIn(rule, self.rules(self.box(files)))

        shutil.rmtree(os.path.join(self.tmp, "Box"))
        words = [{"id": "W1", "label": "w"}, {"id": "P1", "label": "p", "value": "integer", "domain": "W1"}]
        self.assertNotIn("E06", self.rules(self.box({**two, "relation-labels.json": words})))
        stale = {"ro-crate-metadata.json": {"@graph": [{"@id": "./", "contentDigest": "sha256:0"}]}}
        self.assertEqual(Box(self.box(stale)).export_state(), "stale")
        self.assertIn(("W05", "ro-crate-metadata.json", "the export is stale"), validate.findings(Box(self.box(stale))))

    def test_unpack_then_pack_keeps_every_file_and_date(self):
        for path in [SAMPLE] + APP_MADE:
            with self.subTest(os.path.basename(path)):
                out = os.path.join(self.tmp, os.path.basename(path))
                self.assertEqual(main(["unpack", path, out]), 0)
                folder = os.path.join(out, Box(path).root_name)
                self.assertEqual(main(["pack", folder, "--no-export"]), 0)
                read = lambda box: {n: (box.read(n), box.modified(n)) for n in box.names}
                self.assertEqual(read(Box(folder + ".mem")), read(Box(path)))

    def test_pack_adds_a_current_export_and_leaves_the_folder(self):
        folder = self.box({"a.md": "", "a.md.meta.json": {"id": "A1", "type": "note", "title": "a"}})
        self.assertEqual(main(["pack", folder]), 0)
        self.assertEqual(Box(folder + ".mem").export_state(), "current")
        self.assertEqual(Box(folder).export_state(), "missing")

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

    def test_exit_codes(self):
        self.assertEqual(main(["validate", SAMPLE]), 0)
        self.assertEqual(main(["validate", "--strict", SAMPLE]), 1)
        self.assertEqual(main(["info", os.path.join(self.tmp, "nothing.mem")]), 3)


if __name__ == "__main__":
    unittest.main()
