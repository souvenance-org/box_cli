"""The look-ups (box_cli/ask.py) and the MCP server over them (box_cli/mcp.py). Run from the repository:
python3 -m unittest discover tests"""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from box_cli import __version__, ask, mcp
from box_cli.ask import Desk
from box_cli.box import Box
from box_cli.cli import main

HERE = os.path.dirname(os.path.abspath(__file__))
SIBLINGS = os.path.dirname(os.path.dirname(HERE))
SAMPLE = os.path.join(SIBLINGS, "box-maker/sample/Box maker sample.mem")
FIXTURES = os.path.join(SIBLINGS, "box-fixtures/mem")


class AskTests(unittest.TestCase):
    """As AskToolsTests in the app: each look-up against a Box, here box-maker's sample."""

    @classmethod
    def setUpClass(cls):
        cls.desk = Desk(Box(SAMPLE))

    def test_the_desk_names_what_the_box_has(self):
        kinds = [title for _, title in self.desk.kinds]
        self.assertLess(kinds.index("Planet"), kinds.index("note"), "classes first, then the types of item")
        self.assertEqual(self.desk.properties["Diameter"], {"name": "Diameter", "kind": "number", "unit": "km"})
        self.assertIn("orbits", self.desk.word_titles())
        self.assertNotIn("is a", self.desk.word_titles())
        model = self.desk.model()[0]
        self.assertIn("- Moon: 2; is a kind of Celestial body; Diameter (number, km), Discovered (date)", model)
        self.assertIn("- orbits (is orbited by; Celestial body → Celestial body; 3)", model)

    def test_members_lists_and_counts(self):
        members = self.desk.members
        self.assertEqual(members("planet"), ("Planet: 2 in this Box: Earth, Jupiter.", None))
        self.assertEqual(members("Celestial body", "none")[0].split(":")[1], " 4 in this Box", "a kind's members are its kinds' too")
        self.assertEqual(members("Celestial body", "Has rings", "", "yes")[0], "Celestial body, Has rings is yes: 1 in this Box: Jupiter.")
        self.assertEqual(members("celestial body", "diameter", "more", "10000")[0],
                         "Celestial body, Diameter more 10000 km: 2 in this Box: Earth, Jupiter.")
        self.assertEqual(members("Celestial body", "Diameter", "", "10000")[0][:36], "Celestial body, Diameter more 10000 ", "a number starts with more")
        self.assertEqual(members("Moon", "Discovered", "less", "1700-01-01")[0], "Moon, Discovered less 1700-01-01: 1 in this Box: Io.")
        self.assertEqual(members("note")[0][:5], "note:")
        # What does not read is not a fact: a hint says what to try.
        for arguments in (("Sofa",), ("Planet", "Colour"), ("Planet", "Has rings", "is", "maybe"), ("Moon", "Discovered", "is", "before")):
            fact, hint = members(*arguments)
            self.assertIsNone(fact)
            self.assertTrue(hint)
        self.assertIn("Its kinds: Celestial body, Mission", members("Sofa")[1])

    def test_ranking_and_value(self):
        ranked = self.desk.ranking("Celestial body", "Diameter")[0]
        self.assertTrue(ranked.startswith("Celestial body by Diameter, the highest first: 1. Jupiter (139820 km), 2. Earth (12742 km)"), ranked)
        self.assertIn("The lowest Diameter is The Moon's (3474.8 km). 4 have one.", ranked)
        self.assertIn("the latest first", self.desk.ranking("Moon", "Discovered")[0])
        self.assertEqual(self.desk.ranking("Mission", "Diameter")[0], "No Mission in this Box has a Diameter that can be ranked.")
        self.assertIsNone(self.desk.ranking("Planet", "Colour")[0])
        # "Jupiter" is the planet, not the page or the photo that have its name: they have no Diameter.
        self.assertEqual(self.desk.value("jupiter", "Diameter"), ("Jupiter, Diameter: 139820 km.", None))
        self.assertEqual(self.desk.value("Jupiter")[0], "Jupiter, Diameter: 139820 km; Has rings: yes; Moons: 95.")
        self.assertEqual(self.desk.value("Io", "Moons")[0], "This Box has no Moons for Io.")
        self.assertIsNone(self.desk.value("Voyager 1", "Diameter")[0])
        self.assertIn("Its properties:", self.desk.value("Jupiter", "Colour")[1])

    def test_related_reads_either_end(self):
        related = self.desk.related
        self.assertEqual(related("Io", "orbits")[0], "Io orbits: Jupiter (1).")
        self.assertEqual(related("Jupiter", "orbits")[0], "Io (1) orbits Jupiter.")
        self.assertEqual(related("Jupiter", "is orbited by"), related("Jupiter", "orbits"), "the backward word is the same word")
        self.assertEqual(related("Jupiter", "is related to")[0], None, "orbits is a word of its own, not also is related to")
        self.assertEqual(related("Sizes compared", "is the source for")[0], "Sizes compared is the source for: Jupiter (1).", "a built-in type by its words")
        every = related("Jupiter")[0]
        self.assertIn("Io (1) orbits Jupiter.", every)
        self.assertIn("visited Jupiter.", every)
        fact, hint = related("Earth", "visited")
        self.assertIsNone(fact)
        self.assertIn("call the value tool", hint)
        self.assertIn("Its relations:", related("Jupiter", "is taller than")[1])
        self.assertIsNone(related("Voyager 1", "orbits")[0])

    def test_search_is_the_one_search(self):
        found = self.desk.search("JUPITER")[0]
        self.assertTrue(found.startswith('"JUPITER": 5 in this Box: '), found)
        self.assertIn("Jupiter (Planet)", found)
        self.assertEqual(self.desk.search("zzz")[0], '"zzz": 0 in this Box.')
        self.assertTrue(self.desk.search("")[0].startswith(f'"": {len(self.desk.box.items)} in this Box'), "an empty query finds everything")

    def test_values_compare_as_the_app_compares_them(self):
        self.assertEqual(ask.number("PT1H30M"), 5400)
        self.assertEqual(ask.number("12:30"), 45000)
        self.assertEqual(ask.number("12.50"), 12.5)
        self.assertIsNone(ask.number(True))
        self.assertEqual(ask.instant("1970-01-02"), 86400)
        self.assertEqual(ask.instant("1970-01-01T01:00:00+01:00"), 0)
        self.assertTrue(ask.holds("is", 3, 3.0) and ask.holds("is", "Yes", "yes") and not ask.holds("is", True, 1))
        self.assertTrue(ask.holds("contains", ["red", "Dark blue"], "blue"), "several values: any one of them")
        self.assertTrue(ask.holds("less", "1969-07-16", "1969-07-16T12:00:00Z"))
        self.assertFalse(ask.holds("more", "soon", 3))
        self.assertEqual(ask.parse("3,5", "number"), 3.5)
        self.assertIsNone(ask.parse("three", "number"))
        self.assertIsNone(ask.parse("nan", "number"))
        self.assertEqual(sorted(["Apollo 11", "apollo 9", "Apollo 10"], key=ask.natural), ["apollo 9", "Apollo 10", "Apollo 11"])
        self.assertTrue(ask.whole("apollo 1", "apollo 1 – the fire") and not ask.whole("apollo 1", "apollo 11"))

    def test_every_fixture_answers(self):
        for name in sorted(os.listdir(FIXTURES)):
            desk = Desk(Box(os.path.join(FIXTURES, name)))
            self.assertTrue(desk.model()[0].startswith("Box: "), name)
            for _, kind in desk.kinds:
                self.assertIsNotNone(desk.members(kind)[0], f"{name}: {kind}")
            for thing in desk.things:
                self.assertIsNotNone(desk.related(desk.title(thing))[0], f"{name}: {desk.title(thing)}")
                self.assertIsNotNone(desk.value(desk.title(thing))[0], f"{name}: {desk.title(thing)}")


class McpTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)

    def ask(self, server, name, **arguments):
        answer = server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments}})
        return answer["result"]["content"][0]["text"], answer["result"]["isError"]

    def test_the_protocol(self):
        server = mcp.Server(SAMPLE)
        hello = server.handle({"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}})["result"]
        self.assertEqual(hello["protocolVersion"], "2025-06-18")
        self.assertEqual(hello["serverInfo"]["version"], __version__)
        self.assertEqual(hello["capabilities"], {"tools": {}})
        later = server.handle({"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {"protocolVersion": "2099-01-01"}})
        self.assertEqual(later["result"]["protocolVersion"], mcp.VERSIONS[0], "a version it does not know: its newest")
        self.assertIsNone(server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}), "a notification is not answered")
        self.assertEqual(server.handle({"jsonrpc": "2.0", "id": "a", "method": "ping"}), {"jsonrpc": "2.0", "id": "a", "result": {}})
        tools = server.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"]
        self.assertEqual([t["name"] for t in tools], ["model", "members", "ranking", "value", "related", "search"])
        for tool in tools:
            # Each tool's arguments are the look-up's own, so a call cannot name one the look-up does not take.
            parameters = getattr(Desk, tool["name"]).__code__.co_varnames[1:getattr(Desk, tool["name"]).__code__.co_argcount]
            self.assertEqual(sorted(tool["inputSchema"]["properties"]), sorted(parameters + ("box",)), tool["name"])
            self.assertTrue(set(tool["inputSchema"]["required"]) <= set(parameters))
            self.assertTrue(tool["annotations"]["readOnlyHint"])
        self.assertEqual(server.handle({"jsonrpc": "2.0", "id": 3, "method": "resources/list"})["error"]["code"], -32601)
        self.assertEqual(server.handle({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "delete"}})["error"]["code"], -32602)
        self.assertEqual(server.handle([])["error"]["code"], -32600)
        self.assertIsNone(server.handle({"jsonrpc": "2.0", "id": 9, "result": {}}))

    def test_one_box_needs_no_name(self):
        server = mcp.Server(SAMPLE)
        self.assertEqual(self.ask(server, "members", kind="Planet"), ("Planet: 2 in this Box: Earth, Jupiter.", False))
        self.assertEqual(self.ask(server, "value", thing="Jupiter", property="Moons"), ("Jupiter, Moons: 95.", False))
        self.assertTrue(self.ask(server, "model")[0].startswith("Box: Box maker sample."))
        text, failed = self.ask(server, "members", kind="Sofa")
        self.assertTrue(failed and "no kind named Sofa" in text, "a hint is the tool's error, for the model to try again")
        # An argument of the wrong type, or one the tool does not have, is not a crash.
        self.assertEqual(self.ask(server, "members", kind="Planet", property=None, colour="red")[1], False)
        self.assertEqual(self.ask(server, "ranking", kind=3)[1], True)

    def test_a_folder_of_boxes(self):
        folder = os.path.join(self.tmp, "boxes")
        os.makedirs(os.path.join(folder, ".hidden"))
        shutil.copy(SAMPLE, os.path.join(folder, "sample.mem"))
        apollo = os.path.join(FIXTURES, "Apollo Moon flights.mem")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["unpack", apollo, folder]), 0)       # a Box folder beside a .mem
        with open(os.path.join(folder, "notes.txt"), "w") as f:
            f.write("not a Box")
        with open(os.path.join(folder, "broken.mem"), "w") as f:
            f.write("not a zip")
        server = mcp.Server(folder)
        listing, failed = self.ask(server, "model")
        self.assertFalse(failed)
        self.assertIn("Apollo Moon flights: ", listing)
        self.assertIn("Box maker sample: Celestial body", listing)
        self.assertIn("broken: cannot be read", listing)
        self.assertNotIn("notes", listing)
        text, failed = self.ask(server, "members", kind="Planet")
        self.assertTrue(failed and "The Boxes: Apollo Moon flights, Box maker sample." in text, text)
        self.assertEqual(self.ask(server, "members", kind="Planet", box="box maker sample")[1], False)
        self.assertEqual(self.ask(server, "members", kind="Planet", box="SAMPLE")[1], False, "also by its file's name")
        self.assertEqual(self.ask(server, "search", query="armstrong", box="Apollo Moon flights"),
                         ('"armstrong": 1 in this Box: Neil Armstrong (person).', False))
        self.assertIn("no Box named Sofa", self.ask(server, "model", box="Sofa")[0])
        # A Box written again, or added, is there at the next call: nothing is kept that the files do not say.
        os.remove(os.path.join(folder, "sample.mem"))
        self.assertNotIn("Box maker sample", self.ask(server, "model")[0])
        empty = mcp.Server(os.path.join(folder, ".hidden"))
        self.assertEqual(self.ask(empty, "model"), ("There is no Box here.", True))

    def test_served_on_standard_input_and_output(self):
        lines = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
                 {"jsonrpc": "2.0", "method": "notifications/initialized"},
                 [{"jsonrpc": "2.0", "id": 2, "method": "ping"}, {"jsonrpc": "2.0", "method": "notifications/cancelled"}],
                 {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "related", "arguments": {"thing": "Io", "relation": "orbits"}}}]
        sent = "\n".join(json.dumps(line) for line in lines) + "\n\nnot json\n"
        out = io.BytesIO()
        self.assertEqual(mcp.serve(SAMPLE, io.BytesIO(sent.encode()), out), 0)
        answers = [json.loads(line) for line in out.getvalue().decode().splitlines()]
        self.assertEqual([a["id"] if isinstance(a, dict) else [b["id"] for b in a] for a in answers], [1, [2], 3, None])
        self.assertEqual(answers[2]["result"]["content"][0]["text"], "Io orbits: Jupiter (1).")
        self.assertEqual(answers[3]["error"]["code"], -32700)
        # The command itself: standard output carries the protocol only, and a path that is not there is exit 3.
        run = subprocess.run([sys.executable, "-m", "box_cli", "mcp", SAMPLE], input=json.dumps(lines[0]) + "\n", capture_output=True,
                             text=True, cwd=os.path.dirname(HERE))
        self.assertEqual((run.returncode, run.stderr), (0, ""))
        self.assertEqual(json.loads(run.stdout)["result"]["protocolVersion"], "2024-11-05")
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(["mcp", os.path.join(self.tmp, "nowhere")]), 3)


if __name__ == "__main__":
    unittest.main()
