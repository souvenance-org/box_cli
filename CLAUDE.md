# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

`box-cli` is a command-line tool for Souvenance Boxes (`.mem` zip files or unpacked Box folders): `info`, `ls`,
`validate`, and `export` to an RO-Crate (`ro-crate-metadata.json` + `ro-crate-preview.html`). Python 3.9+,
**standard library only at runtime** — do not add dependencies.

## Commands

```
python3 -m box_cli info|ls|show|validate|record|export|unpack|pack|web|catalogue|mcp …   # run without installing
python3 -m unittest discover tests                 # all tests (runs the Node tests too, when node is there)
node --test tests/                                 # the viewer's Box model alone
python3 -m unittest tests.test_box_cli.BoxCliTests.test_exit_codes   # one test
UPDATE_FIXTURES=1 python3 -m unittest tests.test_box_cli.BoxCliTests.test_exports_are_as_expected
                                                   # rewrite ../box-fixtures/expected/*.ro-crate-metadata.json
python3 tools/compare_jsonld.py a.json b.json      # two exports, compared after parsing
python3 tools/check_exports.py                     # pyld, RO-Crate 1.3 validator, html5lib over the fixtures' exports
                                                   # (first run installs them in tools/.venv; needs network)
python3 tools/check_records.py                     # DataCite's and LOM's schemas, InvenioRDM's vocabularies over the fixtures' records
```

A change to the JSON-LD export changes the expected exports: regenerate them and read the diff in box-fixtures.

The tests need two sibling repositories cloned next to this one: `../box-maker` (uses
`sample/Box maker sample.mem`) and `../box-fixtures` (uses `mem/*.mem`). They raise at import if missing.

## Sources of truth

- `box-cli-plan.md` is the plan. Its **Status** section lists what is built and where the code departs from
  the plan; where they differ, the code and `../box-fixtures/Format.md` win. Sections 1–2 (goal, decisions)
  are not to be reopened without asking Bas; items marked **to confirm** mean stop and ask.
- Never invent a field of the Box format. Known fields come from box-maker's output and `Format.md`.
- A vocabulary change touches `OWN` in `jsonld.py`, `vocabulary.md` and `context.jsonld` together, then regenerate the
  website's pages (the vocabulary and the profile): `python3 tools/w3id_pages.py ../Website/souvenance` (a test fails
  while they are stale). A change to what an export MUST hold is a new profile version (`PROFILE` in `jsonld.py` and
  `ROCrate.swift`). Tests check
  `context.jsonld` against the table, each meaning against `vocabulary.md`, and that no key overrides the
  RO-Crate context (saved in `tests/ro-crate-1.3-context.jsonld`).

## Architecture

The package is flat (the multi-package layout in plan §5.2 was not adopted):

- `box.py` — `Box` reads a `.mem` or folder (`boxes(path)` finds those in a folder); **the only module that touches files**, and it never writes.
  Everything is kept as the raw JSON it came from so unknown fields survive. Reading is tolerant: problems
  met while loading become `box.findings` rather than exceptions; only an unreadable Box raises `BoxError`.
  Ids are normalised with `uid()` (upper case). It also derives the class graph (`is_a`, `kind_of`,
  `classes`, `classes_of`) and the content digest (plan §6.5) used to tell whether an export is current.
- `diff.py` — `changes(a, b)`: what was added, removed or changed between two Boxes, per field, matched by id.
- `validate.py` — `findings(box)` returns `(rule, where, message)` tuples; `E..` are errors, `W..` warnings
  (rules in plan §4.3). Each rule has a broken-Box case in `test_each_broken_box_trips_its_rule`.
- `jsonld.py` / `html.py` / `cypher.py` — pure functions `export(box) -> bytes`, deterministic (no clock, no environment),
  following the mapping in plan §6.3 (`cypher.py`: a Box for Neo4j, Souvenance `Design/GraphExport.md`; the app's
  port must give the same bytes, `box-fixtures/expected/<name>.cypher`). The app (Souvenance) implements the same export; the two must agree
  after JSON parsing (D12). `html.py` contains its own small Markdown/RTF renderers that must emit only safe
  HTML (`test_a_hostile_box_renders_as_text`).
- `record.py` — a catalogue record from a Box (plan §6.6): `fields(box, doi)` gives each field with the part of the Box
  it came from, `datacite`, `dublin_core` and `lom` the same record as XML, built by hand so a port gives the same bytes
  (`box-fixtures/expected/<name>.datacite.xml`, `.oai_dc.xml`, `.lom.xml`), `inveniordm` the draft Zenodo takes (`.inveniordm.json`,
  the same after parsing). Pure as the exports. A field the Box does not say is empty, never guessed.
- `site.py` — a Box, or a folder of them, on a web server (`web`, `catalogue`): Signposting and citation meta for a
  Box's page, its citation, and a catalogue's page, sitemap and OAI-PMH static repository. Pure.
- `ask.py` / `mcp.py` — `box-cli mcp <boxes-dir>`: `ask.Desk` is the app's Ask look-ups (`AskDesk` in Souvenance
  `App/Ask/AskTools.swift`: members, ranking, value, related) plus search (`Node.matches`), the model, and box-cli's
  own `show` (all of one item, a class's rule in words) and `path` (`chain`, which the `path` command uses), pure, each
  returning `(fact, hint)`; `mcp.Server` serves them as MCP tools over stdio, hand-written JSON-RPC. Standard output
  carries the protocol only: never print there. A tool's schema must name exactly its look-up's arguments (a test checks).
- `cli.py` — argparse, one function per command. Exit codes: 0 fine, 1 findings (or a difference, or no path),
  2 usage, 3 Box unreadable. Plain output goes through `fit()` to stay within 80 columns; `--json` output is never
  shortened, and every field of it must be explained in `json.md` (a test checks).
  `export --in-place` on a `.mem` rewrites the zip via a `.partial` file and `os.replace`, keeping every other
  entry, with a fixed timestamp so re-exporting is byte-identical. `unpack` and `pack` live here too; `pack`
  puts a fresh export in the zip without writing to the folder, and checks the result with `box.limits`.

- `viewer/` — the browser viewer, JavaScript without a framework or a build step: `model.js` (the Box model, a zip
  reader, and Markdown/RTF/CSV/ICS readers that return plain trees, no DOM, so Node tests it against the same fixtures),
  `viewer.js` (Records, Connect, Data), `viewer.css` (the website's look, everything under `.sv`), `index.html` (the
  standalone page). `html.viewer_files()` puts them and `box.js` into an export. No ES modules and no `fetch` of files
  beside the page: neither works from `file://`. Build the page from text nodes only; never `innerHTML` with Box
  text. `desk.html`, `desk.js`, `desk.css` and `record.js` are the librarian's desk; `record.js` is the port of
  `record.py` and must give the same bytes (`tests/viewer.test.js` holds it to the expected files and to `record.py`).
  After changing it, refresh the website copy: `python3 -m box_cli viewer ../Website/souvenance/viewer`.

Hidden files (any path part starting with `.`) are not part of a Box and are excluded from items and digest.

Zip entry names are UTF-8 even when the zip's flag doesn't say so (the app's packages don't), and Python would
read them as cp437. Get an entry's name through `box.entry_name(info)`, never `info.filename` directly.

## Publishing to PyPI

The package is `box-cli` on pypi.org; credentials are in `~/.pypirc` (an API token). Publishing is outward-facing
and a version can never be uploaded twice: ask Bas before uploading.

1. Raise the version in all three places: `pyproject.toml`, `box_cli/__init__.py` (`__version__`) and
   `CITATION.cff` (`version` and `date-released`). A test checks the first two agree.
2. Every export names the version, so regenerate the expected exports (`UPDATE_FIXTURES=1 …`, above) and commit
   them in box-fixtures. Run all tests.
3. Build from a clean tree, then check and upload (build and twine are not dependencies; use a throwaway venv):
   ```
   rm -rf dist build *.egg-info
   python3 -m venv /tmp/pub && /tmp/pub/bin/pip install build twine
   /tmp/pub/bin/python -m build                  # dist/box_cli-X.Y.Z.tar.gz and .whl
   /tmp/pub/bin/twine check dist/*
   /tmp/pub/bin/twine upload --repository testpypi dist/*   # optional dry run on test.pypi.org
   /tmp/pub/bin/twine upload dist/*
   ```
4. Check the wheel carries `box_cli/viewer/*` (`unzip -l dist/*.whl`), then tag: `git tag vX.Y.Z && git push --tags`.
