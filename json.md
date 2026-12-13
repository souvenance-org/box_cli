# box-cli's `--json` output

`info`, `ls`, `show`, `validate`, `path` and `diff` take `--json` and then print one JSON document on stdout, for
`jq` and scripts. It is UTF-8, indented, and never shortened; the plain output fits 80 columns and may cut a long
line with `…`. The exit code means the same with or without `--json`.

**Stable:** a field is only added, never renamed or removed, and keeps its meaning. A field that has nothing to say
is `null` (or an empty list or object), not left out. Ids are the Box's own, in upper case.

The examples are the box-maker sample (`../box-maker/sample/Box maker sample.mem`), shortened where it says `…`.

## `box-cli info <box> --json`

```json
{
  "name": "Box maker sample",
  "id": "8F1CC762-DBD5-590A-A35E-630341F8359C",
  "madeBy": null,
  "license": "https://creativecommons.org/licenses/by/4.0/",
  "exportedAt": "2026-11-25T16:15:39Z",
  "catalogue": {},
  "formatVersion": 3,
  "items": {"data": 1, "event": 1, "image": 1, "link": 1, "note": 7, "person": 1, "place": 1, "record": 3},
  "relations": 17,
  "words": 3,
  "properties": 5,
  "export": "missing"
}
```

| Field | |
|---|---|
| `name`, `id`, `madeBy`, `license`, `exportedAt` | As in `memory.json` |
| `catalogue` | What a catalogue asks of the Box (`Format.md` §2), as it reads: `summary`, `language`, `subjects` (each a `name` and, when it has one, an `iri`), `audience`, `level` (ISCED 2011 levels) and `kind`. A member the Box does not say, or that does not read, is left out |
| `formatVersion` | The highest `schemaVersion` of the Box's sidecars and relations |
| `items` | Item type → how many |
| `relations`, `words`, `properties` | How many relations (every one, "is a" and "is a kind of" included), the Box's own relation words (in `relation-labels.json`; the built-in ones, such as "is in", are not counted) and value properties |
| `export` | `missing`, `current`, `stale`, or `unknown` when the export carries no digest |

## `box-cli ls <box> [--type T] [--class C] --json`

```json
[
  {"id": "3AE54573-AB55-5F16-8AC0-6AA6EB1D3182", "type": "record", "title": "Jupiter", "classes": ["Planet"]},
  …
]
```

One object per item, by title: its `id`, `type` and `title`, and in `classes` the titles of what it "is a",
directly.

## `box-cli show <box> <item> --json`

```json
{
  "id": "3AE54573-AB55-5F16-8AC0-6AA6EB1D3182",
  "type": "record",
  "title": "Jupiter",
  "path": "Jupiter.record.json",
  "classes": ["Planet"],
  "fields": {"actions": [], "circle": "all", "created": "2026-11-24T12:00:00Z", …},
  "properties": {"Diameter": {"value": 139820, "unit": "km"}, …},
  "relations": [
    {"id": "246752A9-008F-5C8A-9B7C-EF91399FBB5F", "reads": "is based on",
     "other": "D09F9496-CC09-5BDD-991B-C26BCF6F8FE1", "title": "Sizes compared", "note": null, "properties": null},
    …
  ]
}
```

| Field | |
|---|---|
| `id`, `type`, `title` | As in the item's sidecar |
| `path` | The item's file, relative to the Box folder |
| `classes` | Titles of what the item "is a", directly |
| `fields` | Every other field of the sidecar, as stored |
| `properties` | Property name → its `value` and the `unit` of its row (`null` without one) |
| `relations` | Each relation at the item, out and in. `reads` is how it reads from this item (the word, or its inverse for one coming in); `other` and `title` name the item at the other end (`null` for a reaction); `note` and `properties` are the relation's own |

## `box-cli validate <box>… --json`

```json
[
  {"box": "Box maker sample.mem", "rule": "W01", "where": "relation AC7FE246-6E5F-50D1-8041-4435AF57BAB7",
   "message": "\"Galileo Galilei orbits Earth\": Galileo Galilei is not a Celestial body"},
  {"box": "Box maker sample.mem", "rule": "W05", "where": "ro-crate-metadata.json", "message": "the export is missing"}
]
```

One object per finding, for every Box named: the `box` as named on the command line, the `rule` of plan §4.3 (`E..` an
error, `W..` a warning), `where` (the file, line or relation) and the `message`.

## `box-cli record <box> [--doi DOI] --json`

```json
[
  {"field": "doi", "value": null, "from": "--doi: the repository gives it"},
  {"field": "title", "value": "Apollo Moon flights", "from": "memory.json \"name\""},
  {"field": "subjects", "value": [{"name": "Apollo program", "iri": "http://www.wikidata.org/entity/Q46611"}],
   "from": "memory.json \"subjects\""},
  {"field": "license", "value": {"name": "Creative Commons Attribution 4.0 International",
   "url": "https://creativecommons.org/licenses/by/4.0/", "spdx": "CC-BY-4.0"}, "from": "memory.json \"license\""}
]
```

What a repository's catalogue asks of the Box, a `field` each, in a form's order. `value` is `null` where the Box does
not say it, and nothing is guessed. `from` names the part of the Box the value came from, or would come from.

| `field` | `value` |
|---|---|
| `doi` | The DOI given with `--doi`, without `https://doi.org/` |
| `title` | The Box's name |
| `creators` | Who made it: a `name` and, when the Box says them, their `orcid`, `affiliation` and its `ror`, as URLs |
| `publisher` | Who sent the Box out |
| `year`, `date`, `version` | The year and the day the Box was sent; the day is its version too |
| `type` | `Dataset`, for every Box |
| `kind` | `course`, `reference`, `collection`, `research` or `talk` |
| `description` | The author's summary |
| `subjects` | Each a `name` and, when it has one, an `iri` |
| `language` | A BCP 47 tag |
| `level` | The stages of education it is for: each the ISCED 2011 `code` and its `name` |
| `audience` | Who it is for, in the author's words |
| `license` | Its `name` and, for a license given as an address, its `url` and, when known, its `spdx` identifier. A Box without one says `All rights reserved` |
| `references` | The link items that are cited or are a source: each its `title` and `url` |
| `identifier` | The Box's id as `urn:uuid:` |
| `address` | Where the Box is on the web, when it carries an address |

`--as datacite`, `--as dc` and `--as lom` write the record itself as XML (DataCite, Dublin Core, IEEE LOM),
`--as inveniordm` as the JSON an InvenioRDM repository (Zenodo) takes as a draft; none takes `--json`.

## `box-cli path <box> <a> <b> [--classes] --json`

```json
{
  "from": {"id": "84E175B1-69C2-5BAB-8BCE-6571EA7544C6", "title": "Io"},
  "to": {"id": "E1BEA35E-E0B1-5E74-8AC1-054AFBB7EFF1", "title": "Juno arrives at Jupiter"},
  "steps": [
    {"relation": "586AF72F-FEEC-5B8D-A8F4-28AEABA762E7", "reads": "orbits",
     "id": "3AE54573-AB55-5F16-8AC0-6AA6EB1D3182", "title": "Jupiter"},
    {"relation": "B8B2DED6-1580-5B3D-9185-531A41DA3C66", "reads": "was visited by",
     "id": "E1BEA35E-E0B1-5E74-8AC1-054AFBB7EFF1", "title": "Juno arrives at Jupiter"}
  ]
}
```

`from` and `to` are the two items named (`id`, `title`). `steps` is a shortest chain between them, in reading order:
each step names the `relation` taken, how it `reads` in that direction, and the item it reaches (`id`, `title`). `steps` is empty when `a` and `b` are the same item. Without a path nothing is
printed on stdout and the exit code is 1. "Is a" and "is a kind of" count only with `--classes`.

## `box-cli diff <a> <b> --json`

```json
[
  {"kind": "box", "change": "changed", "id": "8F1CC762-DBD5-590A-A35E-630341F8359C", "title": "Box maker sample",
   "fields": {"license": ["https://creativecommons.org/licenses/by/4.0/", "All rights reserved"]}},
  {"kind": "item", "change": "changed", "id": "3AE54573-AB55-5F16-8AC0-6AA6EB1D3182", "title": "Jupiter",
   "fields": {"stars": [5, 4], "property Diameter": [139820, 142984]}},
  {"kind": "item", "change": "changed", "id": "ABB71CF2-5199-51A8-93D5-D1F353563859", "title": "Moon",
   "fields": {"file": ["37 bytes", "53 bytes"]}},
  {"kind": "item", "change": "added", "id": "5A7C0000-0000-4000-8000-000000000001", "title": "Saturn", "fields": {}},
  {"kind": "relation", "change": "removed", "id": "…", "title": "Planet is a kind of Celestial body", "fields": {}}
]
```

| Field | |
|---|---|
| `kind` | `box` (`memory.json`), `word`, `property`, `item` or `relation` |
| `change` | `added`, `removed` or `changed` |
| `id`, `title` | The thing, named as in the second Box (the first for one removed); a relation's title is its sentence |
| `fields` | For `changed`: field → `[before, after]`, `null` where a side has none. Sidecar, row and relation fields as stored; `property <name>` for a property value; `path` when an item's file moved; `file` (its sizes) when its bytes changed |

Matched by id. The export files and `exportedAt` are left out. An empty list means the Boxes are the same, and the
exit code is 0; any change makes it 1.
