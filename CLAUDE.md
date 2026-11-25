# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

`souv` is a command-line tool for Souvenance Boxes (`.mem` zip files or unpacked Box folders): `info`, `ls`,
`validate`, and `export` to an RO-Crate (`ro-crate-metadata.json` + `ro-crate-preview.html`). Python 3.9+,
**standard library only at runtime** — do not add dependencies.

## Commands

```
python3 -m souv info|ls|validate|export …          # run without installing
python3 -m unittest discover tests                 # all tests
python3 -m unittest tests.test_souv.SouvTests.test_exit_codes   # one test
```

The tests need two sibling repositories cloned next to this one: `../box-maker` (uses
`sample/Box maker sample.mem`) and `../box-fixtures` (uses `mem/*.mem`). They raise at import if missing.

## Sources of truth

- `souv-cli-plan.md` is the plan. Its **Status** section lists what is built and where the code departs from
  the plan; where they differ, the code and `../box-fixtures/Format.md` win. Sections 1–2 (goal, decisions)
  are not to be reopened without asking Bas; items marked **to confirm** mean stop and ask.
- Never invent a field of the Box format. Known fields come from box-maker's output and `Format.md`.
- A vocabulary change touches `vocabulary.md`, `context.jsonld` and the tests together
  (`test_the_context_file_is_the_table` checks `context.jsonld` against `jsonld.CONTEXT`).

## Architecture

The package is flat (the multi-package layout in plan §5.2 was not adopted):

- `box.py` — `Box` reads a `.mem` or folder; **the only module that touches files**, and it never writes.
  Everything is kept as the raw JSON it came from so unknown fields survive. Reading is tolerant: problems
  met while loading become `box.findings` rather than exceptions; only an unreadable Box raises `BoxError`.
  Ids are normalised with `uid()` (upper case). It also derives the class graph (`is_a`, `kind_of`,
  `classes`, `classes_of`) and the content digest (plan §6.5) used to tell whether an export is current.
- `validate.py` — `findings(box)` returns `(rule, where, message)` tuples; `E..` are errors, `W..` warnings
  (rules in plan §4.3). Each rule has a broken-Box case in `test_each_broken_box_trips_its_rule`.
- `jsonld.py` / `html.py` — pure functions `export(box) -> bytes`, deterministic (no clock, no environment),
  following the mapping in plan §6.3. The app (Souvenance) implements the same export; the two must agree
  after JSON parsing (D12). `html.py` contains its own small Markdown/RTF renderers that must emit only safe
  HTML (`test_a_hostile_box_renders_as_text`).
- `cli.py` — argparse, one function per command. Exit codes: 0 fine, 1 findings, 2 usage, 3 Box unreadable.
  `export --in-place` on a `.mem` rewrites the zip via a `.partial` file and `os.replace`, keeping every other
  entry, with a fixed timestamp so re-exporting is byte-identical. `unpack` and `pack` live here too; `pack`
  puts a fresh export in the zip without writing to the folder, and checks the result with `box.limits`.

Hidden files (any path part starting with `.`) are not part of a Box and are excluded from items and digest.

Zip entry names are UTF-8 even when the zip's flag doesn't say so (the app's packages don't), and Python would
read them as cp437. Get an entry's name through `box.entry_name(info)`, never `info.filename` directly.
