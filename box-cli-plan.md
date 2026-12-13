# `box-cli`: a command-line tool for Souvenance Boxes

Plan for Claude Code. Draft 1, 2026-11-25.

Read with `vocabulary.md` (the terms) and `context.jsonld` (the JSON-LD context). Start from the box-maker
skill: `scripts/build_box.py` writes the format, `reference/spec.md` describes the spec it builds from, and
`sample/Box maker sample.mem` is the first fixture.

## Status, 2026-11-30

Built in `box_cli/` (run from the repository: `python3 -m box_cli …`, tests `python3 -m unittest discover tests`):
the reader, `info`, `ls`, `show`, `path`, `diff`, `validate`, `export` to JSON-LD, HTML, Cypher and SQLite,
`unpack`, `pack` and the viewer: milestones M0–M5 and, from the list after version 1, the graph view and the
SQLite export. Not built: `build` and `spec` (M6, dropped), the writer, the search box, import from JSON-LD,
Obsidian export.

Where the code departs from the text below, the code and `box-fixtures/Format.md` are right:

- Five repositories are cloned next to each other: `Souvenance` (the app), `Website`, `box_cli`, `box-maker` and
  `box-fixtures`. The tests read `../box-maker/sample` and `../box-fixtures/mem` and fail when those are missing.
  This answers Q9. box-maker keeps `build_box.py`: `box-cli build` and `box-cli spec` (M6) are dropped.
- Q1 is answered by `../box-fixtures/Format.md` and `../box-fixtures/mem/`.
- Q2: the app unpacked unknown files as items. It now skips the two export files (`MemoryPackage.exportNames`).
- 6.5: hidden files (a name or folder starting with `.`) are not part of the digest, as they are not part of a Box.
- 6.3: a word row with a `parent` row is `rdfs:subPropertyOf` that row. Item types the vocabulary does not
  list (`pdf`, `voice_memo`, `sketch`, `sheet`, `file`) are `Thing`.
- 6.3: the vocabulary definitions follow the root, one per term with `rdfs:label`, `rdfs:comment` (the meaning)
  and, for a class, `rdfs:subClassOf`, as RO-Crate words ad-hoc terms; not `name` and `description` as
  `vocabulary.md` §6 says. The sample's 56 entities do not count them.
- 4.4: the timeline shows events by start date and items whose date the person chose (`dateChosen`).
- Q6: `Format.md` §4 and §6 answer `with_person`, `is_source_for`, `circle`, `actions` and `types`. The guide is
  the RTF notes whose title starts with a number, in number order, `0` being "Start here" (Bas, 2026-11-25; 4.4).
- Q4: Python. Q7: `souv`, until D9 changed it to `box-cli` (below). Q5: `box-cli`'s own code is MIT; a Box's content, see the license below.
- M1: `unpack` extracts the Box folder as it is in the zip (skipping `__MACOSX/` and `._` entries, with the
  limits of `Format.md` §10 rule 1); it does not merge like the app. `pack` gives each entry its file's
  modified time; it puts a fresh export in the zip and leaves the folder as it is (4.1: never write to the
  input), and refuses what `unpack` would refuse, a folder without `memory.json`, naming the Box folder in it
  (issue 10: `unpack` makes the Box folder inside the folder it is given), and a Box with E01. M1 is done when unpack then pack keeps every byte of every file of every `.mem` fixture, and
  `box-cli` reads each package as `../box-fixtures/expected/mem.json` records.
- M3: each term's meaning sits beside it in the table in `box_cli/jsonld.py`, which gives both `context.jsonld` and
  the vocabulary definitions block; a test checks the table against `vocabulary.md`. The expected exports go to
  `../box-fixtures/expected/`, next to `mem.json`, written by a regenerate command, never by hand. No CI: a local
  script runs a JSON-LD processor and an RO-Crate validator over the exports: `tools/check_exports.py`, with
  pyld 3.3.0 and roc-validator 0.14.0 (the `rocrate-validator` command). On 2026-11-25 every export expands
  without losing a key, and every Box fails two REQUIRED checks of RO-Crate 1.3: the root has no `license`
  (Q5), and a property key written as a bare `urn:uuid:…` is not a term or compact IRI (§4.1; Q8, D10).
- Q5 for Boxes: an optional `license` in `memory.json` (`Format.md` §10), carried to the root. Q8: keys are
  `uuid:` + id, with `"uuid": "urn:uuid:"` in the context. Since then a Box with a license passes every REQUIRED
  check. The fixtures carry CC BY 4.0 (`https://creativecommons.org/licenses/by/4.0/`) and all five pass every
  REQUIRED check (2026-11-25).
- M4: UC1 passed by hand (Bas, 2026-11-25) on the box-maker sample and the app-made Boxes. "The HTML validates"
  is checked in Python by `tools/check_exports.py`: html5lib reports no HTML5 parse error, no id is used twice,
  and every link and image resolves. A HEIC image shows only in Safari, so `export` and `pack` warn of one on
  stderr; the preview keeps it as it is.
- M5: `diff` reports each change per field (a sidecar field, a property value, a relation's word, note or values,
  a row's label, unit, domain…), and an edit to an item's own file as "file changed", by its bytes. `path` leaves
  out "is a" and "is a kind of" unless `--classes`, so members of one class are not all two steps apart. The
  `--json` output of every command is documented in `json.md`, linked from the README (Bas, 2026-11-25).
  Built: `diff` also compares `memory.json` (as `box`, without `exportedAt`); `path` exits 1 when there is none;
  `info` shows `license` and `formatVersion` (4.2 asked for the format version). Plain output fits 80 columns:
  `info` wraps a long line, the other commands cut it with `…`.
- The viewer (Bas, 2026-11-25; reopens §1, which left a graph view out of version 1, and §4.4, which asked that
  everything work without JavaScript). `box_cli/viewer/` shows any Box as **Records** (one by one), **Connect** (a graph,
  and the List of sentences grouped by relation word) and **Data** (a class's members, its properties as columns),
  each with filter, group, show and sort, after the app's Home and Data (`Design/Home.md`, `Design/Properties.md` §4).
  One viewer, two ways in, both from `file://` and `http(s)://`:
  - `box-cli export` and `pack` put it in every Box: `ro-crate-preview_files/` holds `model.js`, `viewer.js`,
    `viewer.css` and `box.js` (the Box's text files as data: a page from `file://` may load a script beside it but
    not fetch a file), and `index.html` at the Box's top is the viewer's page, known by its mark (`box.VIEWER_MARK`;
    Bas, 2026-11-26). `ro-crate-preview.html` is the page without JavaScript (UC1), with no script at all. A Box with an
    `index.html` of its own keeps it, as an item, and gets no viewer. The digest leaves the viewer out (6.5).
  - `box-cli viewer DIR` writes the standalone page, `index.html`, that opens a dropped or chosen `.mem` in the
    browser (its own zip reader over `DecompressionStream`), or `?box=<url>` on a website. It is on the website at
    `Website/souvenance/viewer/`, where `?box=../research/apollo.mem` opens the research page's Box.
  A Box is untrusted: the viewer builds the page from text nodes, a link goes only to http, https or mailto, and the
  Content-Security-Policy allows only the page's own scripts. `tests/viewer.test.js` (Node, run by the Python tests)
  reads the fixtures as the app does; `tools/check_exports.py` opens each preview in headless Chrome from `file://`.
  The standalone page takes a Box as a `.mem` only, dropped or chosen: no folder chooser.
- Q3 (Bas, 2026-11-30): the layout stays. The unpacked Box folder is the RO-Crate. A `.mem` is for archiving and
  file transfer, not for work: Souvenance unpacks it into a folder. No `export --crate`, no change to the `.mem`.
- D6: the namespace is registered: https://github.com/perma-id/w3id.org/pull/7326, merged, live on 2026-12-01. `tools/w3id_pages.py` writes the pages it redirects to, the vocabulary and the profile, into the
  website; a test fails while the website's copy is stale.
- D9 (Bas, 2026-11-30): the command is `box-cli`, was `souv`: the command, the package (`python3 -m box_cli`) and the
  exporter's name in every crate (`#exporter`), so the expected exports changed. The repository is `box_cli`
  (github.com/souvenance-org/box_cli), this plan `box-cli-plan.md`, the tests `tests/test_box_cli.py`.
- The profile is versioned: `https://w3id.org/souvenance/profile/1.0`, with its version in every crate (`PROFILE` in
  `jsonld.py`). A change to what an export MUST hold is a new profile version.
- 6.3, since 2026-11-26: the crate names the software that made it, `#export` (a `CreateAction`) and `#exporter`
  (box-cli and its version), the one entity in which the app's crate and the CLI's differ; the sender's affiliation is
  an `Organization`, named by its ROR ID when given; a place is read in either shape of `Format.md` §4 (a GeoJSON
  Feature or the shape before it) and exported the same; a relation with a built-in word reads as on the page, from
  one table of built-in words for every export (`box.READS`).
- 6.3, since 2026-12-08 (Bas): what a class says of every member travels in the crate, as the OWL class expressions
  the app's OWL export makes (`jsonld.expressions`). A class's `definition` is `owl:equivalentClass` (the class is an
  `owl:Class` too), a `conditions` entry and a relation with a `quantifier` are `rdfs:subClassOf`, each pointing to
  an expression: an `owl:Restriction` (`owl:onProperty` the word; `owl:someValuesFrom`, `owl:allValuesFrom`,
  `owl:hasValue`, or a count with its type, qualified with `owl:onClass` when it has an other end), or an `owl:Class`
  with `owl:intersectionOf`, `owl:unionOf`, `owl:complementOf` or `owl:oneOf`. Every part is an entity of its own
  (the graph is flat) with a blank id, `_:<class id>-<n>`, numbered a class in the order written: the definition, the
  conditions, the sentences by date and id; a part before its parts, a list's cells after them. A list is RDF's own
  (`rdf:first`, `rdf:rest`, ending in `rdf:nil`). A part is named by its sentence in plain words ("has topping only
  (Mozzarella or Tomato)"), a cell by its place ("Part 1 of 2"), as the validator wants a name on each. The "only"
  relations of one class and word are one restriction, to their union. D3 holds without exception: a quantified
  relation keeps its plain triple (read as RDF it says the class itself has a topping, the price of every relation
  being found the same way), and its relation node says how it holds, by the own terms `quantifier` and
  `quantifierCount`. What a property holds is an `owl:Restriction` on the property's row: `owl:hasValue` for "is",
  else `owl:someValuesFrom` an `rdfs:Datatype` with `owl:onDatatype` and a list of facets in `owl:withRestrictions`
  (`xsd:maxExclusive`, `xsd:minExclusive`, `xsd:minInclusive` with `xsd:maxInclusive`, `xsd:pattern` for
  "contains"); a value has the type of the property's kind when it reads as one, else it is plain text. The things a
  definition makes members, the Box not saying so, have the class in `@type` (`classify.py`, a port of the app's
  `Classifier`: structural, no reasoner). Optional content of profile 1.0: a reader may skip it. An expression that
  cannot be said whole is left out whole (6.4). The context gained `xsd` (`owl` was in it, `rdf` and `rdfs` are
  RO-Crate's). Checked: the test's
  Pizza passes `tools/check_exports.py` at RECOMMENDED but for what its data lacks, and the gallery's Pizza as the
  app wrote it has the same 188 restrictions in its crate as in its OWL export (read with rdflib).
- `export --stdout cypher` gives the Box as Cypher for Neo4j (one statement a line, `MERGE` throughout; a time
  without a zone is a `localdatetime`), `--stdout sqlite` a SQLite database with a view per class, `--stdout sql` its
  script (Bas, 2026-11-27; reopens §1, which left SQLite out of version 1). The app's port must give the same bytes:
  the expected files are `../box-fixtures/expected/<name>.cypher` and the SQL script beside it. The expected preview
  page of each fixture is held there too, byte for byte.
- Reading files as Apple writes them (2026-11-28): RTF honours `\ucN` and reads an emoji's two `\u` halves as one
  character; an event's dates are read inside `VEVENT`, not from the time zone before it; a table's separator
  (comma, semicolon or tab) is what its first ten lines have most of, as the app chooses.
- A failed `export --in-place` leaves the Box as it was and no `.partial`, as `pack` does. The w3id pages and the
  preview meet WCAG 2.2 AA for contrast and focus.
- The MCP server (Bas, 2026-12-07; not in §1's scope, nor in the app's `Design/Interop.md`): `box-cli mcp <boxes-dir>`
  serves a `.mem`, a Box folder or a folder of them to Claude Desktop or Claude Code on standard input and output
  (`box_cli/mcp.py`: JSON-RPC a line, protocol versions 2024-11-05 to 2025-11-25, tools only, standard library only).
  Its tools are Ask's look-ups in the app (`AskDesk` in `App/Ask/AskTools.swift`, Souvenance `Design/Intelligence.md`
  §2), ported in `box_cli/ask.py`: `members`, `ranking`, `value` and `related`, plus `search` (`Node.matches`,
  `Format.md` §7) and `model` (kinds, properties, relation words). Each takes the Box's own names and answers a
  sentence, or a hint when a name is not the Box's. It only reads, and reads a Box again when its file changed. Where
  it departs from the app is listed at the top of `ask.py`. It does not read the app's own boxes folder (`Format.md`
  §2: relations in `.boxes/` logs), only packages and unpacked Box folders. Checked against the app's Apollo example:
  the answers `AskToolsTests` expects (6 missions landed, 24 astronauts, Apollo 17 the most samples).
- `show` and `path` as MCP tools (Bas, 2026-12-11): the six look-ups answer in sentences and leave out what a reader
  with the tools and not the files needs to say how far a fact can be trusted. `show` gives all the Box holds of one
  item, a class too: its note, a link's address, its values, its own text (RTF as its words, at most 4,000 characters),
  its relations with their notes and values, the sources it cites with their addresses, and for a class its
  definition and conditions in words, the members the definition finds (as the crate writes them; those it cannot
  decide are counted, never passed over as a no) and the quantified
  relations of the class and of those it is a kind of, apart from its plain relations. `path` is the `path` command
  as a look-up (one `chain` for both), and says of a step that is a quantified relation that it is the model's claim.
  Both take an item's title or id. A name that is no title and fits several items is not guessed at: the hint names
  them. They are box-cli's own, not Ask's. In a release since 0.2.0; `mcp` in 0.1.4 has six tools.
- For libraries (Souvenance `Design/Librarians.md`, pieces 4, 6 and 8; 2026-12-11): the librarian's desk
  (`viewer/desk.html`, written by `box-cli viewer`), with `record.js`, a port of `record.py` tested to give its bytes;
  `web` puts the records beside a Box's page with Signposting links, Highwire citation meta and a citation (`site.py`);
  `catalogue` writes a folder of Boxes as a catalogue page with a schema.org DataCatalog, a sitemap and an OAI-PMH
  static repository. Checked: html5lib, lxml well-formedness, the desk in headless Chrome. Not checked: the static
  repository through a gateway or against its schema, a Signposting checker, search engines reading the catalogue.
- A catalogue record from a Box (Souvenance `Design/Librarians.md`, piece 3; 2026-12-11): `record.py`, pure as the
  exports, and the `record` command. `fields(box, doi)` is the record with, for each field, the part of the Box it
  came from; `datacite` and `dublin_core` write it as DataCite XML (kernel 4) and as `oai_dc` (6.6). What the Box
  does not say is an empty field; in DataCite's XML a mandatory one is DataCite's own `:tba` or `:unkn`. The expected
  records are `box-fixtures/expected/<name>.datacite.xml` and `.oai_dc.xml`, byte for byte, for the ports to come
  (the librarian's desk in JavaScript, the app in Swift). `tools/check_records.py` validates the DataCite records
  against DataCite's schemas, kernels 4.4 to 4.7. `inveniordm` writes the draft InvenioRDM's interface takes
  (Zenodo; `expected/<name>.inveniordm.json`, the same after parsing); the tool holds it to invenio-rdm-records' own
  schema keys, vocabularies and identifier checks. Zenodo's sandbox took the Apollo fixture's as a draft (Bas,
  2026-12-11): every field kept, and a creator, a publisher and a file asked for; and one of a Box
  from the app with a maker: the person shown by the name as written, with ORCID and affiliation by name, and only
  the file asked for. An affiliation by its ROR ID is not yet tried there. `lom` writes IEEE LOM (Bas, 2026-12-11;
  `expected/<name>.lom.xml`), valid in the strict schema of its XML binding. Not built: Dataverse's and DSpace's own
  forms, the national profiles of LOM, DataCite JSON.
- What a catalogue asks of a Box (Bas, 2026-12-11; Souvenance `Design/Librarians.md`, Format.md §2 and §10): six
  optional members of `memory.json`, `summary`, `language`, `subjects`, `audience`, `level` (ISCED 2011) and `kind`,
  read by `box.catalogue`, shown by `info`, checked by W12, and said on the crate's root in schema.org's words (6.3).
  The root also has a `version` (the day of export), `citation` (the links the Box cites) and the subjects as
  `keywords`, and a known license its SPDX `identifier`. None needs a term of the Box's own, and all are optional, so
  the vocabulary and the profile version stay. Run on the Apollo fixture, rocrate-inveniordm 2.2.0 now fills the
  description, subjects, language, version and the license's link; it reads no references, audience, level or kind.
  The app's port (`ROCrate.swift`) must give the same root. Since 0.2.0 (2026-12-13) the preview says them under the
  header (the summary in the Box's language, then kind, language, ISCED levels, audience and subjects, a subject with
  an `iri` as a link), the SQL in the `box` table (the levels as JSON) and a `subjects` table (`name`, `iri`), and the
  Cypher on the `Box` node, a subject as a `Subject` node (by name, with its `iri`) the Box points to with `SUBJECT`.

## 0. How to use this plan

- Sections 1–2 say what is decided. Do not reopen those without asking Bas.
- Anything marked **assumed** is my choice, not Bas's. Anything marked **to confirm** is unknown: stop and
  ask, do not guess.
- Work one milestone at a time (section 7). A milestone is done when its tests pass on every fixture.
- Never invent a field of the Box format. What is known comes from box-maker's output (section 6.1). Boxes
  made in the app may hold more. Unknown fields must survive a read and a write untouched.
- A change to a vocabulary term changes `vocabulary.md`, `context.jsonld` and the tests together.

## 1. Goal and scope

**Goal.** Make a Box usable without Souvenance, on Mac and Linux:

1. a terminal tool to inspect, check, unpack, pack and compare Boxes;
2. an export that puts two files inside the Box, so anyone can read it: `ro-crate-metadata.json` (JSON-LD,
   for tools) and `ro-crate-preview.html` (for people, in any browser).

**Not in scope for version 1:** importing changes back from JSON-LD, a graph view in the HTML, Obsidian or
SQLite export, Windows packaging, editing a Box from the terminal.

## 2. Decisions

| # | Decision | Status |
|---|---|---|
| D1 | The export is an RO-Crate: `ro-crate-metadata.json` plus `ro-crate-preview.html`, in the Box folder next to `memory.json`. | Decided |
| D2 | The reader unzips the `.mem` to view the HTML. No single-file or hosted variant. | Decided |
| D3 | Every relation is exported twice: as a plain triple, and as a `Relation` node with id, date, note and properties. A relation with a quantifier has both too, and a restriction on its class beside them (2026-12-08). | Decided |
| D4 | Souvenance regenerates both files itself on export. The CLI is the second implementation. | Decided |
| D5 | The CLI exports any Box, including Boxes made in the app. | Decided |
| D6 | The format's own terms live under one namespace, `https://w3id.org/souvenance/ns#`. | Decided; registered in [perma-id/w3id.org#7326](https://github.com/perma-id/w3id.org/pull/7326), live on 2026-12-01 |
| D7 | Target RO-Crate 1.3 (newest release on 2026-11-25). | Decided (Bas, 2026-11-30) |
| D8 | Python 3.9+, standard library only at runtime. Reasons: `build_box.py` already is, it runs in Claude's sandbox without network, and Mac and most Linux systems have it. | Decided (Bas, 2026-11-30) |
| D9 | The command is `box-cli` (was `souv`). `box` is already the name of Box.com's CLI. | Decided (Bas, 2026-11-30); see the Status |
| D10 | Ids are `urn:uuid:` plus the Box's own id in lower case. Custom words and properties are JSON-LD keys by that IRI, written `uuid:` + id (a prefix in the context), not by label. | Decided (Q8) |
| D11 | The Box's own files stay the source of truth. The export is derived and may be deleted and regenerated at any time. Exporting a `.mem` for archiving, backup and file transfer is the user's responsibility. | Decided (Bas, 2026-11-30) |
| D12 | The app's export and the CLI's export must be equal after JSON parsing, not byte for byte. | Decided (Bas, 2026-11-26): the app has its own exporter (`ROCrate` in BoxesCore), held to the expected exports by `ROCrateTests`; a mapping change is made here first |

## 3. Use cases

Each has an acceptance test.

**UC1. A teacher without an Apple device reads a Box.**
She unzips the `.mem` and opens `ro-crate-preview.html`. She reads the guide and lessons, opens an item, and
follows its relations in both directions.
*Accept:* works from `file://` with no network and with JavaScript off; images show; every relation is a link.

**UC2. A researcher loads a Box into linked-data tools or deposits it.**
He opens `ro-crate-metadata.json` in an RDF tool, or uploads the unpacked folder to a repository.
*Accept:* the file parses with a JSON-LD processor; an RO-Crate validator reports no errors; every item,
relation, word and property of the Box is in the graph.

**UC3. An author's pipeline builds, checks and exports.**
Claude with box-maker, or a script: `box-cli build … && box-cli validate … && box-cli export …`.
*Accept:* exit codes alone decide success; no prompt ever waits for input.

**UC4. An author inspects a Box in the terminal.**
`box-cli info`, `box-cli ls`, `box-cli show`, `box-cli path`, piped to `jq` with `--json`.
*Accept:* `--json` output is stable and documented; human output fits 80 columns.

**UC5. A maintainer keeps a Box in git.**
`box-cli unpack` to a folder, edit or review, `box-cli pack` back. `box-cli diff` shows what changed between two
versions in terms of items and relations, not bytes.
*Accept:* unpack then pack gives a Box that `box-cli diff` reports as identical to the original.

**UC6. Bas checks the app's exporter against the CLI's.**
He exports a Box from the app and runs the comparison tool against the CLI's output for the same Box.
*Accept:* the tool lists differences by entity id and property, or reports "equal".

**UC7. A site or CI job checks Boxes before publishing.**
`box-cli validate --strict *.mem`.
*Accept:* one line per finding with a rule id; exit 1 when any Box fails.

**UC8. Someone receives a Box with no export inside, or a stale one.**
`box-cli info` says so; `box-cli export --in-place` adds or refreshes it.
*Accept:* running export twice gives the same files.

## 4. Design

### 4.1 Conventions

- **Input.** Every command takes a Box as a `.mem` file or as an unpacked Box folder (the folder that holds
  `memory.json`). In a `.mem`, that folder is the single top-level directory of the zip.
- **Output.** Human text on stdout by default; `--json` for machine output; findings and errors on stderr.
  No colour unless stdout is a terminal. Never write to the input unless told to.
- **Exit codes.** `0` success. `1` findings: validation errors, or a difference in `diff`. `2` wrong usage or
  an ambiguous item. `3` the Box cannot be read.
- **Naming an item.** By id (full, or a unique prefix, any case) or by exact title (any case). If several
  match, exit `2` and list them with ids.
- **No network**, except `box-cli build` fetching images, as `build_box.py` does today.

### 4.2 Commands

| Command | Does |
|---|---|
| `box-cli info <box>` | Name, id, maker, export date, format version; counts per item type, relations, words, properties; whether the export is present and current. |
| `box-cli ls <box> [--type T] [--class C]` | One line per item: short id, type, classes, title. |
| `box-cli show <box> <item>` | The item's fields, property values with units, and its relations out and in, read with the word's label or inverse label. |
| `box-cli path <box> <a> <b>` | The shortest chain of relations between two items, ignoring direction, printed in reading order. |
| `box-cli validate <box>… [--strict]` | Checks the rules in 4.3. `--strict` turns warnings into failures. |
| `box-cli export <box> (--in-place \| -o OUT \| --stdout jsonld\|html)` | Writes `ro-crate-metadata.json` and `ro-crate-preview.html`. One of the three targets is required. |
| `box-cli unpack <box.mem> <dir>` | Extracts the Box folder. |
| `box-cli pack <dir> [-o OUT.mem] [--no-export]` | Zips a Box folder as box-maker does: under `<name>/`, images stored, the rest deflated. Refreshes the export first unless `--no-export`. |
| `box-cli diff <a> <b>` | Items, relations, words and properties added, removed or changed, matched by id. Ignores the export files and `exportedAt`. |
| `box-cli record <box> [--doi DOI] [--as datacite\|dc\|lom\|inveniordm]` | What a repository's catalogue asks of the Box, each field with the part of the Box it came from; with `--as`, the record itself as DataCite XML, as Dublin Core, as IEEE LOM or as the draft an InvenioRDM repository takes (6.6). |
| `box-cli build <spec.json>… -o <dir>` | The existing `build_box.py`, moved in unchanged in behaviour. |
| `box-cli spec <box>` | Later: writes a box-maker spec from a Box, so it can be edited and rebuilt. |

`export --in-place` on a `.mem` writes a new zip beside it and renames it over the original only when
complete. Existing entries are copied as they are, in their order, with their compression. Old export files
are replaced.

### 4.3 Validation rules

Errors (exit 1):

| Id | Rule |
|---|---|
| E01 | `memory.json` is missing or is not valid JSON with `id` and `name`. |
| E02 | A sidecar has no content file, or its JSON is invalid, or it has no `id`, `type` or `title`. |
| E03 | Two items, or two relations, share an id. |
| E04 | A relation's `from` or `to` is not an item of the Box. |
| E05 | A relation names a `relation` row that is not in `relation-labels.json`. |
| E06 | A row's `domain` or `range` is neither an item nor, for a property's domain, a relation word. |
| E07 | An item's `picture` points to an item of the Box that is not an image (one in another Box reads as absent). |

Warnings (exit 1 only with `--strict`):

| Id | Rule |
|---|---|
| W01 | A relation's ends are outside its word's domain or range, following "is a kind of". box-maker leaves such loose ends on purpose as exercises, so this is not an error. |
| W02 | A member of a class lacks a required property. |
| W03 | A property value does not fit its `valueType`. |
| W04 | A property name on an item or relation has no row. |
| W05 | The export is missing, or its `contentDigest` does not match the Box. |
| W06 | An item type, relation type or `schemaVersion` this tool does not know. |
| W07 | "Is a kind of" forms a cycle. |
| W08 | A content file has no sidecar. |
| W09 | A property has several values (a list) and its row does not say `many`. |
| W10 | A `choice` property has a value that is not one of its row's `choices`. |
| W11 | An item has a `functional` ("only one") relation to more than one other. |
| W12 | A catalogue member of `memory.json` (`summary`, `language`, `subjects`, `audience`, `level`, `kind`) is there and does not read as Format.md §2 says, or a part of it does not. |

### 4.4 The HTML preview

One self-contained file. No external requests, no web fonts, no CDN. Styles and any script are inline.

Content, in this order:

1. **Header:** Box name, maker, export date, counts.
2. **Guide:** the "Start here" note and the lessons, in order. They are the RTF notes whose title starts with a
   number, in number order: `0` is "Start here" ("0 · Start here"), `1`, `2`, … the lessons ("1 · What orbits
   what"). Stars play no part. Any other note is an item like the rest.
3. **Model:** the classes as a tree; the relation words with label, inverse, domain and range; the value
   properties with type, unit and required.
4. **Items:** grouped by class, then by type for items without a class. Each item has an anchor (its id) and
   shows: title, classes, picture, note, the body of a note, a property table with units, relations out and
   in as links (with the relation's own note and property values), its sources, and a link to its file.
5. **Tables:** each CSV item as an HTML table.
6. **Timeline:** items in date order, using event start dates and item dates.
7. **Places:** name and coordinates, with a link to a public map.

Rules:

- Everything must work with JavaScript off. A script may add a search box that filters items. A graph view is
  out of scope for version 1.
- Images use relative paths into the Box folder and `loading="lazy"`.
- A Box is untrusted input. Escape all text. Render Markdown with a small built-in renderer for headings,
  paragraphs, lists, bold, italic, links and code; treat anything else, including raw HTML, as text. Allow
  only `http`, `https` and `mailto` links. Add a Content-Security-Policy meta tag that forbids remote loads.
- RTF: read the subset box-maker writes (title, lede, headings, bullets, bold, italic, `\uN` escapes). For
  richer RTF from the app, fall back to plain text with paragraphs. Never fail on RTF.
- Valid HTML5, semantic elements, readable when printed.
- RO-Crate 1.3 no longer recommends copying the JSON-LD into the preview, so the preview does not embed it.

## 5. Architecture

### 5.1 Layers

```
cli            argparse, one function per command, exit codes, text and --json output
  │
features       validate · query (index, neighbours, path) · diff · export.jsonld · export.html
  │
model          Box, Item, Relation, RelationWord, ValueProperty  (plain dataclasses, no I/O)
  │
mem            reader (zip or folder → model) · writer (model → folder or zip) · digest
```

- `mem` is the only layer that touches files. `features` are pure functions from a model to data or bytes.
  That keeps them testable and makes the exporters easy to compare with the app's.
- Exporters take a `Box` and return bytes. They do not read the clock or the environment, so the same Box
  always gives the same files.
- Renderers (`render.markdown`, `render.rtf`) turn text into a small safe HTML subset and are used only by
  `export.html`.

### 5.2 Package layout

```
box_cli/
  __main__.py        python -m box_cli
  cli.py
  model.py
  mem/reader.py  mem/writer.py  mem/digest.py
  validate.py  query.py  diff.py
  export/jsonld.py  export/html.py  export/terms.py   (the vocabulary, from one table)
  render/markdown.py  render/rtf.py  render/ics.py
  build.py           (build_box.py, moved)
tests/
  fixtures/          *.mem, and expected/<name>.ro-crate-metadata.json
  tools/compare_jsonld.py
vocabulary/          vocabulary.md, context.jsonld
```

### 5.3 Rules for the code

- **Lossless reading.** Each model object keeps the raw JSON it came from. The writer writes that raw JSON
  back, changed only where the model was changed. Unknown fields, types and files pass through.
- **Tolerant reading.** An unknown item type or relation type is data, not an error (W06).
- **Safe unpacking.** Reject zip entries with absolute paths or `..`. Refuse archives over a size limit that
  can be raised with a flag.
- **Errors.** One line, naming the file and the reason. A traceback only with `--debug`.
- **Tests.** `unittest`, so the suite runs without installing anything. Where network is available (CI),
  also run a JSON-LD processor and an RO-Crate validator over the exported fixtures.
- **Context collisions.** A test fails if any key of `context.jsonld` is also a key of the RO-Crate 1.3
  context, because the later context would silently override the standard meaning. A copy of the RO-Crate
  context is kept in `tests/` for this.
- **Distribution.** `python -m box_cli`, a `box-cli` console script, and a single-file `box-cli.pyz` (zipapp) that
  box-maker can carry. Homebrew and pipx later.

### 5.4 Keeping the app and the CLI the same

- `tests/fixtures/expected/` holds the agreed JSON-LD for each fixture Box. Both implementations test
  against it.
- `tools/compare_jsonld.py a.json b.json` compares two exports after parsing: entities matched by `@id`,
  multi-valued properties compared as sets, order ignored.
- The mapping in 6.3 is the specification. If the app and the CLI differ, fix the one that departs from 6.3,
  or change 6.3 and both.

## 6. Data model

### 6.1 A Box on disk, as box-maker writes it

A `.mem` is a zip with one top-level folder named after the Box.

| File | Content |
|---|---|
| `memory.json` | `id`, `name`, `exportedAt`, optional `madeBy`. |
| `<title>.<ext>` | An item's content. The extension follows the type: `.md` or `.rtf` (note), `.webloc` (link), `.vcf` (person), `.ics` (event), `.place.json` (place), `.record.json` (record), `.csv` (data), `.jpg` or `.png` (image). Place and record files hold only `{"id": …}`. |
| `<title>.<ext>.meta.json` | The item's sidecar. Always: `schemaVersion` (3), `id`, `type`, `title`, `created`, `modified`, `sourceApp`, `tags`, `circle`, `actions`. Optional: `note`, `originalURL`, `stars`, `properties` (name → value), `picture` (`{"item": id}`), `place` (`lat`, `lng`, `radiusM`, `name`), `media` (`width`, `height`). |
| `relations.jsonl` | One relation per line: `schemaVersion`, `id`, `from`, `to`, `type`, `types`, `emoji`, `created`. With a word of the Box: `relation` (row id), `label`, optional `inverse`. Optional: `note`, `properties`. |
| `relation-labels.json` | A list of rows. A relation word: `id`, `emoji`, `label`, optional `inverse`, `domain`, `range`, `type`. A value property has `value` as well: `id`, `emoji`, `label`, `value`, optional `domain`, `unit`, `required`, `preset`. |

Facts that follow from this:

- Ids are upper-case UUIDs. box-maker derives them from the Box name and the spec key, so a rebuild updates
  the same Box.
- A class is an ordinary note. An item is a class when a relation of type `instance_of` points to it, when it
  is at either end of a `subclass_of` relation, or when a row names it as domain or range.
- A relation with a word of the Box has type `related` unless the row puts it on a built-in type. The word is
  found through `relation`.
- Property values are keyed by the property's label, not its id. One label is one row in the whole Box.
- A property's domain is a class or a relation word.
- Item types box-maker writes: `note`, `link`, `person`, `event`, `place`, `record`, `data`, `image`.
  Relation types: `related`, `instance_of`, `subclass_of`, `cites`, `at_place`, `at_event`, `contains_person`,
  `with_person`, `is_source_for`, `parent_of`.
- **To confirm (Q1):** what else Boxes made in the app contain.

### 6.2 In memory

```
Box            id, name, exported_at, made_by, root_name,
               items{id→Item}, relations[Relation], words{id→RelationWord}, properties{id→ValueProperty},
               other_files[path], raw
Item           id, type, title, created, modified, note, url, tags, stars, picture_id,
               values{label→value}, place(lat, lng, radius_m), media(width, height),
               file (path in the Box folder), raw
Relation       id, from_id, to_id, type, types, word_id, label, inverse, emoji, created, note,
               values{label→value}, raw
RelationWord   id, label, inverse, emoji, domain_id, range_id, builtin_type, raw
ValueProperty  id, label, value_type, unit, required, preset, domain_id, emoji, raw
```

Derived, computed once per Box: the set of classes, each class's ancestors, each item's classes, relations
by item in both directions, properties by label.

### 6.3 The mapping to RO-Crate JSON-LD

General form:

- `@context` is an array: `"https://w3id.org/ro/crate/1.3/context"`, then the object from `context.jsonld`,
  written out in the file so it reads offline.
- The graph is flat: every entity is a direct member of `@graph`. A reference is always `{"@id": "…"}`.
- A property with one value is written without an array.
- Order in `@graph`: metadata descriptor, root, vocabulary definitions, words and properties, items,
  coordinates, relations, files. Within a group, by `@id`. The comparison ignores order; the order is for
  readable diffs.

**Metadata descriptor**

```json
{"@id": "ro-crate-metadata.json", "@type": "CreativeWork",
 "conformsTo": {"@id": "https://w3id.org/ro/crate/1.3"}, "about": {"@id": "./"}}
```

**Root: the Box**

| Property | From |
|---|---|
| `@id` | `./` |
| `@type` | `Dataset`, with `conformsTo` the Souvenance profile, `https://w3id.org/souvenance/profile/1.0`, described in the crate as a `Profile` (Bas, 2026-11-26; was the own class `Box`) |
| `identifier` | `#identifier`, a `PropertyValue`: `propertyID` RFC 9562, `value` `urn:uuid:` + `memory.json` id |
| `name` | `memory.json` name |
| `description` | `memory.json` summary; without one, "A Souvenance Box with N items and M relations." |
| `datePublished` | `exportedAt` |
| `version` | the day of `exportedAt`, `2026-11-11`: the Box as it was sent that day (Bas, 2026-12-11) |
| `inLanguage` | `memory.json` language, a BCP 47 tag |
| `about` | `memory.json` subjects: a `Thing` each with its `name`, its `@id` the subject's `iri` or `#subject-<n>` |
| `keywords` | the subjects' names again, as text: a deposit tool (rocrate-inveniordm) reads these and not `about` (Bas, 2026-12-11) |
| `audience` | `#audience`, an `Audience` whose `name` and `audienceType` are `memory.json` audience |
| `educationalLevel` | `memory.json` level: a `DefinedTerm` each, `#isced-<n>`, with the stage's `name`, `termCode` the number, `inDefinedTermSet` `#isced-2011` |
| `learningResourceType` | `memory.json` kind |
| `citation` | the link items with an address that an item `cites` or that are the source for one: the Box's references |
| `license` | `memory.json` license: a reference when it is a URL, else the text; none is `#all-rights-reserved` (all rights reserved, Format.md §2). A license with an SPDX identifier says it, `identifier` `https://spdx.org/licenses/CC-BY-4.0` (Bas, 2026-12-11) |
| `author` | the sender, when `memory.json` has `madeBy`, `email` or `orcid`: a `Person` with `name` and `email`, its `@id` the ORCID iD or `#author` (Bas, 2026-11-26; was the own term `madeBy`) |
| `schemaVersion` | highest `schemaVersion` in the Box (was the own term `formatVersion`) |
| `contentDigest` | see 6.5 |
| `hasPart` | the File entities |
| `mentions` | the provenance actions (below), then every entity nothing else points to |
| `publisher` | the author (Bas, 2026-11-26) |

The two export files are not listed in `hasPart`.

**Item**

| Property | From |
|---|---|
| `@id` | `urn:uuid:` + id |
| `@type` | the schema.org type for `type` (see `vocabulary.md` section 4), then `rdfs:Class` if the item is a class, then the id of each class it is a member of |
| `itemType` | `type`, as stored |
| `name` | `title` |
| `description` | `note`; for a class without a note, the first paragraph of its Markdown body |
| `dateCreated`, `dateModified` | `created`, `modified` |
| `keywords` | `tags` |
| `url` | `originalURL`; for a link without one, the URL in the `.webloc` |
| `image` | `picture.item`, as a reference to the image item |
| `width`, `height` | `media` |
| `startDate`, `endDate` | `DTSTART`, `DTEND` of an event's `.ics`, as ISO 8601 |
| `geo` | a reference to `{"@id": "#geo-<id>", "@type": ["GeoCoordinates", "Geometry"], "name", "latitude", "longitude", "asWKT"}` |
| `additionalProperty` | the reach, `place.radiusM`, as `#value-<id>-radius`, a `PropertyValue` with `unitCode` `MTR` (was the own term `radius`); a property without a row the same way |
| `rdfs:label` | `title`, for a class |
| `uuid:<property id>` | each property value, by the row with that label. Text as a string, numbers as numbers, yes/no as true/false, dates as ISO strings. |
| `additionalProperty` | a value whose label has no row: `{"@type": "PropertyValue", "name", "value"}` |
| one key per relation | see "Relation" below |

Sidecar fields `circle`, `actions` and `stars` (an old favourite) are not exported; `sourceApp` is provenance, below.

**Relation word and value property**

| Property | From |
|---|---|
| `@id` | `urn:uuid:` + row id |
| `@type` | `["rdf:Property", "owl:ObjectProperty"]` or `["rdf:Property", "owl:DatatypeProperty"]` |
| `name`, `rdfs:label` | `label` |
| `emoji` | `emoji`, when not empty |
| (the other end) | `inverse` as a property of its own, `urn:souvenance:inverse:<row id>`, with `rdfs:label` and `owl:inverseOf` the word, as the app's OWL export names it (was the own term `inverseLabel`) |
| `rdfs:domain`, `rdfs:range` | `domain`, `range`, as references |
| `rdfs:subPropertyOf` | for a word: the built-in term for the row's `type`, or `related` |
| `rdfs:range`, `unitText`, `required`, `preset` | `value` as an XML Schema type (`xsd:string`, `integer`, `decimal`, `date` or `dateTime`, `boolean`; was the own term `valueType`), `unit`, `required`, `preset` |

**Relation: always both (D3)**

1. *The plain triple*, on the `from` item. The key is:

   | Relation | Key | Value |
   |---|---|---|
   | type `instance_of` | `@type` | the class id, as a string |
   | type `subclass_of` | `rdfs:subClassOf` | reference |
   | type `cites` | `citation` | reference |
   | has a `relation` row | `uuid:<row id>` | reference |
   | another built-in type | its term: `related`, `atPlace`, `atEvent`, `containsPerson`, `withPerson`, `isSourceFor`, `parentOf` | reference |
   | an unknown type | `related` | reference |

2. *The node*:

   | Property | From |
   |---|---|
   | `@id` | `urn:uuid:` + relation id |
   | `@type` | `rdf:Statement` (was the own class `Relation`) |
   | `from`, `to` | references to the two items |
   | `word` | a reference to the full IRI of the key above: the word's `urn:uuid:`, the namespace term, `rdf:type`, `rdfs:subClassOf` or `schema:citation` written in full |
   | `edgeType` | `types` as stored (one string, or a list) |
   | `dateCreated` | `created` |
   | `description` | `note` |
   | `uuid:<property id>` | each property value of the relation |

A relation whose `from` is not in the Box gets only the node.

**File**

One per content file, except the `.place.json` and `.record.json` stubs, the sidecars and the three index
files.

```json
{"@id": "Galileo%20Galilei.vcf", "@type": "File", "name": "Galileo Galilei.vcf",
 "encodingFormat": "text/vcard", "about": {"@id": "urn:uuid:3bb1a3bb-a775-5103-a14d-d06699c3976e"}}
```

In the `@id`, a space becomes `%20`; letters outside ASCII stay as UTF-8.

**Provenance: how the items came in** (`sourceApp`; Bas, 2026-11-26)

One `CreateAction` per `sourceApp` value, `#from-<value>`, its `result` the items with that value (absent is
`Manual`). A value naming an app gets an `instrument`, `#app-<value>`: a `CreativeWork` with the value as `name`
and, for Apple's apps, `sameAs` its Wikidata item (`WIKIDATA` in `jsonld.py`). Not a `SoftwareApplication`: RO-Crate
1.3 then requires a `version`, which no Box knows. `Manual` ("Made by hand") and `Shared` ("Shared in from another
app": the share sheet does not name the app) get no instrument; `Souvenance` reads
"Made in Souvenance". `Files` gets no Wikidata item: the core writes it for any file found without a sidecar. A value is
kept as the Box has it.

**Vocabulary definitions**

RO-Crate asks that terms outside its context are defined in the crate. Include the definitions of the
vocabulary's terms as a fixed block, generated from the same table as `context.jsonld`.

**Example, from the sample Box**

```json
{"@id": "urn:uuid:3ae54573-ab55-5f16-8ac0-6aa6eb1d3182",
 "@type": ["Thing", "urn:uuid:4cfc95f5-5330-5c65-ab41-7cda78e484e5"],
 "itemType": "record", "name": "Jupiter", "keywords": "sample",
 "dateCreated": "2026-11-24T12:00:00Z", "dateModified": "2026-11-24T12:00:00Z",
 "image": {"@id": "urn:uuid:ad70599b-a7d2-5d68-917e-5ec623d56c51"},
 "citation": {"@id": "urn:uuid:cc9a758a-4c2f-57f6-8cd9-8162b7db57eb"},
 "uuid:3b1f2c7d-ceb4-5d3d-af8d-d1e4e290fcf6": 139820,
 "uuid:431c937c-b289-5681-abb1-2d84e5c58446": true,
 "uuid:4a2ebfdb-3363-517c-91b6-4992bf678a9f": 95}

{"@id": "urn:uuid:e1bea35e-e0b1-5e74-8ac1-054afbb7eff1",
 "@type": ["Event", "urn:uuid:3bf9b20d-605e-5b52-8ab1-b906719e16fd"],
 "itemType": "event", "name": "Juno arrives at Jupiter", "startDate": "2016-07-05T03:53:00Z",
 "uuid:a0e991dd-3be8-53d9-969d-a41285de492b": {"@id": "urn:uuid:3ae54573-ab55-5f16-8ac0-6aa6eb1d3182"}}

{"@id": "urn:uuid:b8b2ded6-1580-5b3d-9185-531a41da3c66", "@type": "rdf:Statement",
 "from": {"@id": "urn:uuid:e1bea35e-e0b1-5e74-8ac1-054afbb7eff1"},
 "word": {"@id": "urn:uuid:a0e991dd-3be8-53d9-969d-a41285de492b"},
 "to": {"@id": "urn:uuid:3ae54573-ab55-5f16-8ac0-6aa6eb1d3182"},
 "edgeType": "related", "dateCreated": "2026-11-24T12:00:00Z",
 "uuid:89d7c1e3-a992-555e-8faa-7744442c1832": 4200}

{"@id": "urn:uuid:a0e991dd-3be8-53d9-969d-a41285de492b",
 "@type": ["rdf:Property", "owl:ObjectProperty"], "name": "visited", "rdfs:label": "visited",
 "emoji": "🚀",
 "rdfs:domain": {"@id": "urn:uuid:3bf9b20d-605e-5b52-8ab1-b906719e16fd"},
 "rdfs:range": {"@id": "urn:uuid:e585e3cd-b29f-5259-a90f-989c27454038"},
 "rdfs:subPropertyOf": {"@id": "https://w3id.org/souvenance/ns#related"}}
```

The first two show an item with its classes, property values and plain triples. The third is the relation
node for "Juno arrives at Jupiter *visited* Jupiter", with its "Closest approach" of 4200 km. The fourth is
the word. (The event is shortened here.)

A trial run of this mapping on the sample Box gave 56 entities (58 since provenance: one app, one action): 16 items, 17 relations, 8 words and
properties, 12 files, 1 coordinate, the root and the descriptor. Every reference resolved inside the graph or
to a standard or vocabulary term. On 2026-11-30 the sample's export holds 91 entities: the vocabulary's
definitions, the license, the profile, the author and the provenance came since.

### 6.4 What the export does not carry

- Sidecar fields `circle`, `actions` and `stars`.
- The `emoji`, `label` and `inverse` copied onto each relation, when the word's row has them.
- The fields of a `.vcf` beyond the title, and of an `.ics` beyond start and end.
- Of class expressions (since 2026-12-08): a word or a property that is no row of the Box (the sidecar's own fields,
  `item:title` and the like, among them), and a class or thing that is no item of it. The whole definition or
  condition such a part stands in stays out; the sidecar has it.
- Anything in a Box the tool does not know. It stays in the Box files and is not lost, only not exported.

### 6.5 The content digest

So a tool can tell that an export is out of date:

1. Take every file in the Box folder except `ro-crate-metadata.json`, `ro-crate-preview.html` and anything
   under `ro-crate-preview_files/`.
2. For each, write a line: the SHA-256 of its bytes in hex, two spaces, its path relative to the Box folder
   (UTF-8, NFC, `/` as separator), a newline.
3. Sort the lines by path, as bytes.
4. `contentDigest` is `sha256:` plus the SHA-256 of the joined lines in hex.

The app may leave `contentDigest` out. Then the freshness of the export is unknown, and `box-cli info` says so.

### 6.6 The catalogue record

`record.fields` reads only `memory.json` and the relations: the same parts the crate's root is made of (6.3).

| Field | From the Box | DataCite (kernel 4) | Dublin Core (`oai_dc`) |
|---|---|---|---|
| `doi` | not in the Box: `--doi` | `identifier`; `:tba` without one | `identifier`, as `https://doi.org/…` |
| `title` | `name`, else the folder's name | `title` | `title` |
| `creators` | `madeBy`, `orcid`, `affiliation`, `ror` | `creator` with `nameIdentifier` (ORCID) and `affiliation` (ROR); `:unkn` without a maker | `creator`, the name |
| `publisher` | `madeBy`: who sends a Box out publishes it | `publisher`; `:unkn` without a maker | `publisher` |
| `year`, `date` | `exportedAt` | `publicationYear`; `date` Issued | `date` |
| `type`, `kind` | every Box is a Dataset; `kind` | `resourceType`: general Dataset, the text the kind, else "Souvenance Box" | `type`, twice |
| `description` | `summary` | `description` Abstract | `description` |
| `subjects` | `subjects` | `subject`, the `iri` as `valueURI` | `subject`, the name |
| `language` | `language` | `language` | `language` |
| `level` | `level` | `subject` in the scheme ISCED 2011, the level as `classificationCode` | none |
| `audience` | `audience` | none | none |
| `version` | the day of `exportedAt` | `version` | none |
| `license` | `license`; without one, all rights reserved | `rights` with `rightsURI` and the SPDX `rightsIdentifier` | `rights`, the name and the address |
| `references` | link items that are the `to` of a `cites` or the `from` of an `is_source_for`, with an `http` or `https` address | `relatedIdentifier` URL, References | `relation` |
| `identifier` | `id` | `alternateIdentifier` UUID | `identifier` |
| `address` | `address` | `alternateIdentifier` URL | `identifier` |

The draft for InvenioRDM (`POST /api/records`; what `rocrate-inveniordm -d` reads) says the same, in its own form:

| Field | InvenioRDM draft |
|---|---|
| `doi` | not sent: the repository's own |
| `title`, `date`, `version` | `title`, `publication_date`, `version` |
| `creators` | `creators`: a person, the name as written as `family_name` (InvenioRDM shows it as the name), the ORCID iD and the ROR ID without their address; left out without a maker |
| `publisher` | `publisher`; left out without a maker, and the form asks: Zenodo needs one to register a DOI |
| `type`, `kind` | `resource_type` `dataset`; the kind has no place |
| `description` | `description`, escaped: InvenioRDM reads it as HTML |
| `subjects`, `level` | `subjects`, free keywords: the names, and each level's ISCED name. A subject's `iri` has no place |
| `language` | `languages`, the three-letter code (`ISO_639_3`, from InvenioRDM's own list) |
| `license` | `rights`: the SPDX identifier in small letters as `id`; another license its name as `title` and its address as `link` |
| `references` | `related_identifiers`, scheme `url`, relation `references` |
| `identifier`, `address` | `identifiers`, schemes `urn` and `url` |
| `audience` | none |

IEEE LOM (1484.12.1, in the XML of 1484.12.3) says it so:

| Field | IEEE LOM |
|---|---|
| `identifier`, `doi` | `general/identifier`, catalogs `URI` and `DOI` |
| `title`, `description`, `subjects` | `general/title`, `description`, `keyword`, each marked with the Box's language |
| `language` | `general/language` |
| `version` | `lifeCycle/version` |
| `creators`, `publisher`, `date` | `lifeCycle/contribute`, twice: role `author` and role `publisher`, the maker as a vCard (the name whole as its family name, the organisation, the ORCID iD as `URL`), the day as its date |
| `address` | `technical/location` |
| `license` | `rights/description`: its address, else its name; `copyrightAndOtherRestrictions` `yes` or `no` where the license is known (`RESTRICTS`), `yes` for all rights reserved, absent for any other |
| `references` | `relation`, kind `references`, the address as the resource's identifier and the link's title as its description |
| `level` | `classification`, purpose `educational level`, a `taxonPath` of ISCED 2011 for each level |
| `kind`, `audience`, `type` | none: LOM's lists (`learningResourceType`, `intendedEndUserRole`, `context`) have no word for them, and none is chosen |

A Box that was never sent still has a LOM record: LOM asks no date.

- **Never a guess.** A maker's name is given as written, not split into family and given name, and not said to be a
  person. A Box that was never sent has no year: it has no DataCite record until it is packed.
- **A Box is data.** Text goes into XML escaped, and what XML 1.0 does not allow is left out.
- **The audience has no place** in DataCite or in Dublin Core's fifteen elements: it is in `fields` and in the crate.
- **A gap stays a gap in the draft.** DataCite's XML must name a creator and a publisher, so it says `:unkn`; a draft
  may lack them, and the repository's form then asks the librarian.

## 7. Milestones

| # | Delivers | Done when |
|---|---|---|
| M0 | Fixtures and `FORMAT.md`: the sample Box, plus Boxes made in the app from Bas (Q1). Every field seen is written down. | Each fixture's files and fields are listed; unknowns are sent to Bas. |
| M1 | `mem` reader and writer, the model, `info`, `ls`, `show`, `unpack`, `pack`. | Unpack then pack keeps every byte of every Box file, for every fixture. |
| M2 | `validate`. | The sample Box gives exactly two findings: W01 for its deliberate loose end ("Galileo Galilei orbits Earth") and W05 because it has no export yet. A broken fixture per rule triggers that rule. |
| M3 | `export` to JSON-LD, the vocabulary block, the digest, `compare_jsonld.py`, expected files. | The sample Box gives the 56 entities of 6.3. In CI the output passes a JSON-LD processor and an RO-Crate validator. |
| M4 | `export` to HTML, with the Markdown, RTF and ICS readers. | UC1 passes by hand on the sample Box and one app-made Box; the HTML validates; a hostile Box (script in a title, `javascript:` link) renders as text. |
| M5 | `path`, `diff`. | UC4 and UC5 pass. |
| M6 | `build` (box-maker's script moved in), `spec`. | box-maker's sample spec builds the same Box as today; `spec` then `build` gives a Box `diff` calls identical. |

After version 1, in this order: import from JSON-LD, Obsidian export. The graph view (the viewer) and the
SQLite export, once on this list, are built: see the Status.

## 8. Questions for Bas, most important first

1. **App-made Boxes.** *Answered: `../box-fixtures/Format.md` and `../box-fixtures/mem/`; see the Status.* Which item types, relation types and sidecar fields does the app write beyond the ones
   in 6.1? Two or three real Boxes as fixtures would answer most of it (Apollo, and one using every kind of
   item). M0 waits on this.
2. **Unknown files.** *Answered: the app skips the two export files; see the Status.* Does Souvenance keep, drop or choke on files it does not know when it opens a `.mem`?
   D1 depends on "ignores them".
3. **Zip layout.** *Answered: accepted, the unpacked folder is the RO-Crate; see the Status.* RO-Crate 1.3 expects `ro-crate-metadata.json` at the root of a zip. A `.mem` has one
   folder inside, so the unpacked folder is an RO-Crate and the `.mem` itself is not. Options: accept that;
   or add `box-cli export --crate OUT.zip` for repositories; or change the `.mem` layout in the app.
4. **Language.** *Answered: Python.* Python is assumed (D8). If the app's format code is Swift and free of UI, one shared Swift
   package would remove the second implementation, at the cost of a heavier install on Linux.
5. **License.** *Answered: an optional `license` in `memory.json`; see the Status.* RO-Crate expects a license on the root, and a repository will ask for one. A Box has none.
   An optional `license` in `memory.json` would solve it.
6. **Meanings.** *Answered: see the Status.* `with_person`; the direction of `is_source_for`; `circle`; `actions`; when `types` holds
   more than one type; how the app marks the "Start here" note and the lessons.
7. **Name.** *Answered: `box-cli`.* `souv` (D9), or something else.
8. **Readable keys.** *Answered: the `uuid:` prefix.* D10 writes a custom property as `"urn:uuid:…": 139820`. It is always valid and needs no
   rules. The alternative is `"Diameter": 139820` with the label mapped in a per-Box context, which reads
   better but needs shared rules for labels that clash, repeat or contain odd characters.
9. **Where the code lives.** *Answered: repositories side by side, M6 dropped; see the Status.* A new repository is assumed, with box-maker's script moved in at M6.
