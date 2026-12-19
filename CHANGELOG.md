# Changelog

What changed in each release of `box-cli` on PyPI. The format follows [Keep a Changelog](https://keepachangelog.com/).

## Unreleased

### Changed
- The SQL's `classes` table and class views and the Cypher's labels have the members a class's definition works out, as
  the RO-Crate has.

### Fixed
- `validate` no longer gives W01 for a sentence between two classes (a relation with a `quantifier`): a class end
  is held to be its row's class or a kind of it, not one of its members ("Moon is not a Moon").
- `validate` no longer gives W04 for a value's source: `property`, `address`, `read` and `year` on a `cites`
  relation (Format.md §6) ask no row, and W03 says when one is not written as a text, a link, a day or a whole year.

## 0.2.0, 2026-12-13

### Added
- `record`: a catalogue record from a Box, each field with the part of the Box it came from; `--as datacite`
  (DataCite XML, kernel 4), `--as dc` (Dublin Core, `oai_dc`), `--as inveniordm` (the draft Zenodo takes) and
  `--as lom` (IEEE LOM); `--doi` adds the DOI the repository gave.
- What a catalogue asks of a Box, six optional members of `memory.json` (`summary`, `language`, `subjects`,
  `audience`, `level`, `kind`): shown by `info`, checked by W12, and said on the crate's root, with `version`,
  `citation` and `keywords`. The preview, the SQL (`box` columns and a `subjects` table) and the Cypher (`Box`
  properties and `Subject` nodes) say them too.
- The MCP server has `show` and `path` as tools: eight tools, was six.
- The librarian's desk, a Box's own page, and `catalogue`: a folder of Boxes as a catalogue for a web server.
- The viewer opens a Box from another site over https.
- `box-cli --version`.

### Changed
- `info` and the MCP `model` say what the relation and word counts count.
- `validate` ends with an outcome line; `show` lists properties before fields, and relations by how they read.

### Fixed
- `pack`, `export --in-place`, `ro-crate`, `web` and `catalogue` refuse a Box without `memory.json`, its id or name.
- The desk shows no "null" under the Box picker.

## 0.1.4 and before

See the tags on GitHub.
