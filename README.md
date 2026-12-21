# box-cli

A command-line tool for Souvenance Boxes (`.mem`). Python 3.9+, standard library only. The format it reads is
published as [The Box format: a Souvenance Box](https://doi.org/10.5281/zenodo.25497074).
Cite as: Bas Meijer, *box-cli*, Zenodo, [doi:10.5281/zenodo.25501992](https://doi.org/10.5281/zenodo.25501992) (all versions).

    pip install box-cli

Or run it once without installing: `uvx box-cli info Apollo.mem` (or `pipx run box-cli …`). The newest, from this
repository: `pip install git+https://github.com/souvenance-org/box_cli`.

    box-cli info <box>                 what a Box holds, and whether its export is current
    box-cli ls <box> [--type T] [--class C]   one line per item
    box-cli show <box> <item>          an item's fields, properties and relations; by id, id prefix or title
    box-cli path <box> <a> <b> [--classes]   the shortest chain of relations between two items
    box-cli diff <a> <b>               what changed between two Boxes; exit 1 when they differ
    box-cli validate <box>… [--strict] check Boxes: findings on stderr, `ok` or the counts a Box on stdout;
                                       exit 1 on errors (with --strict, on warnings too)
    box-cli export <box> --in-place    add ro-crate-metadata.json and ro-crate-preview.html to the Box
    box-cli unpack <box.mem> <dir>     extract the Box folder into dir, as dir/<Box name>; prints that folder
    box-cli pack <folder> [-o OUT.mem] [--no-export]   zip a Box folder (the one unpack prints), with a fresh export
    box-cli ro-crate <box> [-o OUT.zip]   zip a Box as an RO-Crate for an archive: the crate at the zip's root
    box-cli web <box> <dir> [--address URL]   a folder to put on a web server at the Box's address
    box-cli viewer <dir>               write the standalone Box viewer (index.html) into dir
    box-cli mcp <boxes-dir>            an MCP server over a .mem, a Box folder or a folder of them
    box-cli --version                  the installed version, to put in a bug report

A Box is a `.mem` file or an unpacked Box folder. Add `--json` to `info`, `ls`, `show`, `validate`, `path` and `diff`
for machine output; `json.md` describes it. Plain output fits 80 columns.

The export's `ro-crate-preview.html` reads without JavaScript. Beside it, `index.html` is a viewer that shows the Box
as Records, Connect (graph and List) and Data, each with filter, group, show and sort. It works from `file://`, so a
double-click on `index.html` in an unpacked Box is enough. A Box with an `index.html` of its own keeps it, and gets no
viewer. `box-cli viewer` writes the same viewer as a page of its own that
opens any `.mem` dropped on it, or `?box=<url of a .mem>` on a website. A Box on another site has to be on https, and
that site has to allow it (`Access-Control-Allow-Origin`).

To ask Claude about your Boxes: `box-cli mcp <boxes-dir>` is an MCP server on standard input and output. Claude
looks up in the Boxes with eight tools, each by the Box's own names: `model` (its kinds of things, properties and
relation words), `members` (the things of a kind, optionally those whose property meets a condition), `ranking` (a
kind by a number or date property), `value` (a thing's property), `related` (what a thing is related to by a word,
from either end), `search`, `show` (all of one item: its note, its text, a link's address, the sources it cites, and
for a class its rule and the sentences about it) and `path` (how two items connect). It only reads. In Claude Code: `claude mcp add boxes -- box-cli mcp ~/Boxes`; in
Claude Desktop's `claude_desktop_config.json`:
`{"mcpServers": {"boxes": {"command": "box-cli", "args": ["mcp", "/Users/you/Boxes"]}}}`.

To give a Box and what is in it web addresses: `box-cli web box.mem apollo --address
https://example.org/boxes/apollo/`, then upload the folder `apollo` there. It holds the Box's files, the viewer,
`ro-crate-metadata.json` with every item, word and relation named `<address>#<id>`, and the `.mem`, which carries the
address along. box-cli uploads nothing, and writes only into a new or empty folder. Everything in the folder is public
once uploaded.

To keep a Box in git: `box-cli unpack`, edit or review, `box-cli pack`; `box-cli diff old.mem new.mem` lists what changed.
`unpack` makes the Box folder inside the folder you give it, and prints it: that printed folder is the one to pack.

    box-cli unpack apollo.mem work          # prints work/Apollo Moon flights
    box-cli pack "work/Apollo Moon flights" -o apollo-repacked.mem
    box-cli diff apollo.mem apollo-repacked.mem

To deposit a Box in Zenodo or another repository: `box-cli ro-crate box.mem` writes `box.zip`, which those tools
recognise as an RO-Crate. Zip a Box by hand with Python, not the Mac's `zip` or Finder: they leave out the flag that
marks file names as UTF-8, and a name with an accent or a dash arrives garbled on Windows.

For a repository's catalogue: `box-cli record box.mem` lists what its form asks (title, maker, license, subjects,
language, references and more), each with the part of the Box it came from, and what the Box does not say as an empty
field. `--as datacite` writes that record as DataCite XML, `--as dc` as Dublin Core, `--as lom` as IEEE LOM for
catalogues of learning material, `--as inveniordm` as the draft Zenodo and other InvenioRDM repositories take; `--doi`
adds the DOI the repository gave.

For a library: `box-cli viewer DIR` also writes `desk.html`, the librarian's desk: drop a Box on it and get an intake
report, the same record as `box-cli record` (DataCite, InvenioRDM, IEEE LOM, Dublin Core), with what the Box does not
say to fill in, and a link that opens the Box for readers. It reads the Box in the browser and sends it nowhere.
The desk is also a repository of its own, [librarians-desk](https://github.com/souvenance-org/librarians-desk), and runs at
<https://sunshine-it.eu/souvenance/viewer/desk.html>; guides per repository: <https://sunshine-it.eu/souvenance/librarians.html>.
`box-cli web` now puts the records beside the Box's page and Signposting links, citation meta tags and a citation on
it. `box-cli catalogue boxes/ out --address https://example.org/boxes/ --name "My library" --email me@example.org`
makes a folder of Boxes into a catalogue for any web server: each Box at its address, a page that lists and searches
them with a schema.org DataCatalog in it, a sitemap, and an OAI-PMH static repository (`oai.xml`) for a harvester.

From a clone: `python3 -m box_cli …` in this folder. Tests: `python3 -m unittest discover tests`.

Compare two exports after parsing: `python3 tools/compare_jsonld.py a.json b.json`. The expected exports in
`../box-fixtures/expected/` are rewritten with `UPDATE_FIXTURES=1` before the test command.

Check the exports with a JSON-LD processor (pyld), the RO-Crate 1.3 validator and an HTML5 parser (html5lib): `python3 tools/check_exports.py
[--severity recommended]`. The first run installs both in `tools/.venv` and needs the network.

Check the DataCite and LOM records against their XML schemas (lxml), and the InvenioRDM drafts against InvenioRDM's
own vocabularies and identifier checks: `python3 tools/check_records.py`.

The plan is `box-cli-plan.md`, the terms `vocabulary.md` and `context.jsonld`.

MIT, see `LICENSE`.

More for developers: <https://sunshine-it.eu/souvenance/developers/>
