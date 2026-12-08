# Souvenance vocabulary

First draft, 2026-11-25. Published: the namespace is registered at w3id.org and live since 2026-12-01
(`box-cli-plan.md`, D6); its pages are on sunshine-it.eu/souvenance/ns/.

This is the list of terms the Souvenance Box format adds to existing vocabularies when a Box is exported as
linked data (JSON-LD inside an RO-Crate). It holds only the fixed words of the format. The classes, relation
words and properties an author defines inside a Box are not listed here: they travel inside each Box under
their own ids.

| | |
|---|---|
| Namespace | `https://w3id.org/souvenance/ns#` |
| Context file | `context.jsonld`, embedded in every exported Box so it reads offline |
| Target | RO-Crate 1.3, which is based on schema.org (RO-Crate Metadata Specification 1.3, https://doi.org/10.5281/zenodo.20720080) |
| Rule | Terms are only added. The meaning of a published term never changes. |

## 1. Classes

None of its own (Bas, 2026-11-26). A Box is an RO-Crate whose root `schema:Dataset` `conformsTo` the profile
`https://w3id.org/souvenance/profile/1.0` (versioned, Bas 2026-11-27), described in the crate as a `Profile`: RO-Crate's own way to say what kind of
crate it is, and where the Box's rules can live later as SHACL shapes. A relation is an `rdf:Statement`.

The words and properties an author defines in a Box take OWL's classes, as the app's OWL export does: a relation
word, such as "orbits", is an `owl:ObjectProperty`; a typed value that members of a class, or relations made with
a word, can carry, such as "Diameter" in km, is an `owl:DatatypeProperty`. Both are also `rdf:Property`, as
RO-Crate asks of ad-hoc terms. The context maps `owl` to `http://www.w3.org/2002/07/owl#`.

## 2. Properties

### On a Box

| Term | Value | Meaning |
|---|---|---|
| `contentDigest` | text | A digest of the Box files the export was made from, so a tool can tell when the export is out of date. Form: `sha256:<hex>`. |

### On an item

| Term | Value | Meaning |
|---|---|---|
| `itemType` | text | The item's type exactly as the Box stores it: `note`, `link`, `person`, `event`, `place`, `record`, `data`, `image`, or a newer one. |

### On a Relation

| Term | Maps to | Meaning |
|---|---|---|
| `from` | `rdf:subject` | The item the relation starts at. |
| `word` | `rdf:predicate` | The relation word: a relation word of this Box, or one of the built-in words in section 3. |
| `to` | `rdf:object` | The item the relation points to. |
| `edgeType` | own term, text | The relation's type or types exactly as the Box stores them, such as `related` or `at_place`. Kept so nothing is lost when a newer app writes a type this vocabulary does not know. |
| `quantifier` | own term, text | How the relation holds for every member of its from class, exactly as the Box stores it: `some`, `only`, `value`, `atLeast`, `atMost` or `exactly`. A relation with one is a sentence about a class ("every Margherita has some Mozzarella as topping"), and the class also says it as an OWL restriction. |
| `quantifierCount` | own term, whole number | The number of an atLeast, atMost or exactly quantifier. |

`from`, `word` and `to` are friendly names for the three standard RDF reification terms, so tools that know
`rdf:Statement` understand a relation without knowing Souvenance.

### On a relation word or a value property

| Term | Value | On | Meaning |
|---|---|---|---|
| `emoji` | text | both | The emoji shown with the word. |
| `required` | true/false | value property | Every member of the domain class must have a value. |
| `preset` | any | value property | The value a new member starts with. |
| `many` | true/false | value property | A member may have several values. |
| `choices` | list of text | value property | The values a member may choose from, in the order offered. |

## 3. Built-in relation words

A Box can relate items without defining a word, using one of the app's built-in types. Three of them have an
exact standard equivalent and use it. The other seven are terms of this vocabulary.

| Box type | Term used | Reads as | Emoji |
|---|---|---|---|
| `instance_of` | `rdf:type` (`@type` in JSON-LD) | is a | 🏷️ |
| `subclass_of` | `rdfs:subClassOf` | is a kind of | 🗂️ |
| `cites` | `schema:citation` | cites | 📚 |
| `related` | `related` | is related to | ↔️ |
| `at_place` | `atPlace` | is at (a place) | 📍 |
| `at_event` | `atEvent` | is part of (an event) | 📅 |
| `contains_person` | `containsPerson` | shows (a person) | 👤 |
| `with_person` | `withPerson` | with (a person) | 🏃 |
| `is_source_for` | `isSourceFor` | is a source for | 🔗 |
| `parent_of` | `parentOf` | is a parent of | 🌳 |

A relation word of a Box is declared a sub-property of the built-in word it sits on (`rdfs:subPropertyOf`).
A word with no built-in type sits on `related`.

`related` and `withPerson` read the same from either end (`owl:SymmetricProperty`; `box-fixtures/Format.md` §6).
Four say how they stand to a standard term, so a tool that knows only the standard still reads them: `related` is a
kind of `dcterms:relation`, `containsPerson` of `foaf:depicts`, `atPlace` of `schema:contentLocation` (what an item
shows or is about), and `isSourceFor` is the inverse of `schema:isBasedOn`. `atEvent` and `parentOf` (between any
two items, not only people) have none.
The app's OWL export (`Design/Ontology.md`) names these words by the same terms.

## 4. Standard terms reused

Nothing below is new. It is listed so the whole mapping is in one place.

| Box data | Term |
|---|---|
| Box name, item title, word label | `schema:name` (words and classes also `rdfs:label`) |
| Item note, relation note | `schema:description` |
| Item created, modified | `schema:dateCreated`, `schema:dateModified` |
| Item tags | `schema:keywords` |
| Item source page | `schema:url` |
| Item picture | `schema:image`, pointing to the image item |
| Image width, height | `schema:width`, `schema:height` |
| Event start, end | `schema:startDate`, `schema:endDate` |
| Place coordinates | `schema:geo`, one entity both a `schema:GeoCoordinates` (`latitude`, `longitude`) and a GeoSPARQL `Geometry` (`asWKT` `POINT (lng lat)`), as RO-Crate 1.3 asks |
| Property unit | `schema:unitText` |
| Class | `rdfs:Class` |
| Domain and range of a word or property | `rdfs:domain`, `rdfs:range` |
| A file of the Box and the item it holds | RO-Crate `File` with `schema:about` |
| Box id | `schema:identifier`, a `schema:PropertyValue` (`propertyID` RFC 9562, `value` the `urn:uuid:`) |
| Box export date | `schema:datePublished` |
| The Box's license | `schema:license`: a URL is a `schema:CreativeWork` with its `name` and `description`; a sentence stays text; none is `#all-rights-reserved`, a `CreativeWork` named "All rights reserved" (RO-Crate requires a license) |
| Who publishes the Box | `schema:publisher`: the sender, the same `Person` as `author`; their email also as a `schema:ContactPoint` |
| Box format version (the highest `schemaVersion` in its files) | `schema:schemaVersion` |
| Place reach (`radiusM`) | `schema:additionalProperty`, a `schema:PropertyValue` named `radius` with `unitCode` `MTR` (metres, UN/CEFACT) |
| How a relation word reads from the other end (`inverse`) | a property of its own, `urn:souvenance:inverse:<row id>`, with `rdfs:label` and `owl:inverseOf` the word, as the app's OWL export names it |
| A value property's kind (`text`, `integer`, `number`, `date`, `yes_no`) | `rdfs:range` `xsd:string`, `xsd:integer`, `xsd:decimal`, `xsd:date` (every value a day) or `xsd:dateTime`, `xsd:boolean` |
| Who sent the Box (`madeBy`, `email`, `orcid`, `affiliation`, `ror` in `memory.json`) | `schema:author`, a `schema:Person` with `schema:name` and `schema:email`, named by its ORCID iD when there is one (else `#author`), with `schema:affiliation` a `schema:Organization` named by its ROR ID when there is one (else `#affiliation`); the sender's word, not checked |
| Who made the crate | `#export`, a `schema:CreateAction` with `schema:result` `ro-crate-metadata.json` and `schema:instrument` `#exporter`, a `schema:SoftwareApplication` (box-cli or Souvenance, its `version` and `url`) |
| How items came in (`sourceApp`) | `schema:CreateAction` with `schema:result` (the items) and `schema:instrument` (the app, a `schema:CreativeWork` with `schema:sameAs` its Wikidata item), mentioned by the root (`schema:mentions`) |

Item types map to: `note` → `schema:NoteDigitalDocument`, `link` → `schema:WebPage`, `person` →
`schema:Person`, `event` → `schema:Event`, `place` → `schema:Place`, `image` → `schema:ImageObject`, `data` →
`schema:SpreadsheetDigitalDocument`, `record` and any unknown type → `schema:Thing`. The exact type is always
kept in `itemType`.

Every entity has a `name` and a schema.org type (a relation is also a `schema:Statement` named by its sentence, a
word a `schema:Property`), every term the crate points to is described in it, and the root `mentions` what nothing
else points to: RO-Crate 1.3 at RECOMMENDED (`Design/Interop.md` I1).

## 5. Identifiers

- Items, relations, relation words and value properties keep the id they have in the Box, written as
  `urn:uuid:` followed by the id in lower case.
- Where such an id is a key (a property value, a relation word on an item), it is written `uuid:` followed by
  the id: the context maps the prefix `uuid` to `urn:uuid:`, so the meaning is the same. RO-Crate 1.3 allows
  only terms and compact IRIs as keys.
- Files are identified by their path relative to the Box folder.
- Terms of this vocabulary are identified by the namespace plus the term: `https://w3id.org/souvenance/ns#Relation`.

## 6. To publish

1. Agree this list.
2. Put a human-readable page and `context.jsonld` on `sunshine-it.eu/souvenance/ns`. *Built 2026-11-27:*
   `tools/w3id_pages.py` writes it, with `vocabulary.jsonld`, into `../Website/souvenance/ns/`, and the profile into
   `../Website/souvenance/profile/1.0/`.
3. Claim `https://w3id.org/souvenance/` with a pull request to `perma-id/w3id.org` that redirects to that page.
   *Done:* perma-id/w3id.org#7326, merged, live on 2026-12-01.
4. Generate the machine-readable definitions (`rdfs:Class` and `rdf:Property` entries with `name`,
   `description`, `rdfs:label`, `rdfs:comment`) from this list, so the exporters can include them in each Box
   as RO-Crate recommends.

## 7. Open points

1. *Answered by `box-fixtures/Format.md` §6:* the meaning of `with_person` and the direction of `is_source_for`.
2. *Decided (Bas, 2026-11-26):* no own classes for a Box's words and properties: `owl:ObjectProperty` and
   `owl:DatatypeProperty` (section 1), replacing the working names `RelationWord` and `ValueProperty`.
3. *Decided (Bas, 2026-11-26):* sidecar fields `circle` (reserved, no meaning yet), `actions` (app behaviour) and
   `stars` (an old favourite the app no longer gives, `Format.md` §4) have no term and the export leaves them out; they stay in the Box files. `sourceApp` is exported as provenance
   with standard terms only (section 4), no term of its own.
