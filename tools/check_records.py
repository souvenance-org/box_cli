"""Make each fixture Box's catalogue records and check them against what their readers publish.

    python3 tools/check_records.py [box.mem …]

Without Boxes it checks the box-maker sample and ../box-fixtures/mem/*.mem. The DataCite record, without a DOI and
with one, is validated against DataCite's own XML schemas, the LOM record against the strict schema of IEEE LOM's
XML binding (lomv1.0, the copy ILIAS carries: IEEE's own address no longer serves it). The InvenioRDM draft is held to InvenioRDM's own lists: the
keys its record schema allows, the ids of its vocabularies (resource type, relation, license, language) and its
checks of identifiers (idutils). That is not a repository accepting it: only a deposit in a sandbox shows that.

The first run makes tools/.venv, installs lxml and idutils from PyPI and clones DataCite's schema repository,
invenio-rdm-records and the LOM schema's folder of ILIAS from GitHub into it, so it needs the network. Exit 0 when every record passes, 1 otherwise.
"""
import glob
import json
import os
import re
import subprocess
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(TOOLS)
SIBLINGS = os.path.dirname(REPO)
VENV = os.path.join(TOOLS, ".venv")
PYTHON = os.path.join(VENV, "bin", "python")
PINNED = ["lxml==6.2.1", "idutils==1.7.2"]
SCHEMAS = os.path.join(VENV, "datacite-schema")       # https://github.com/datacite/schema
KERNELS = ["4.4", "4.5", "4.6", "4.7"]                # the record uses nothing newer than 4.4; 4.6 is the one it names
RDM = os.path.join(VENV, "invenio-rdm-records")       # https://github.com/inveniosoftware/invenio-rdm-records
ILIAS = os.path.join(VENV, "ilias")                   # https://github.com/ILIAS-eLearning/ILIAS, one folder of it
LOM_XSD = "vendor/ilias/Scorm2004/xsd/ieeelom_100"    # lom.xsd with unique/strict, vocab/strict and extend/strict


def draft_problems(paths):
    """Run inside the venv: each InvenioRDM draft against invenio-rdm-records' own schema keys and vocabularies."""
    import idutils
    package = os.path.join(RDM, "invenio_rdm_records")
    schemas = os.path.join(package, "records", "jsonschemas", "records")
    newest = sorted(glob.glob(os.path.join(schemas, "record-v*.json")), key=lambda p: int(re.search(r"v(\d+)", p).group(1)))[-1]
    with open(newest, encoding="utf-8") as f:
        allowed = set(json.load(f)["properties"]["metadata"]["properties"])
    vocabularies = os.path.join(package, "fixtures", "data", "vocabularies")

    def ids(name):
        with open(os.path.join(vocabularies, name), encoding="utf-8") as f:
            return set(re.findall(r"^- id: (\S+)$", f.read(), re.M)) if name.endswith(".yaml") \
                else {line.split(",")[0] for line in f.read().splitlines()[1:]}
    kinds, relations, licenses, languages = (ids(n) for n in ("resource_types.yaml", "relation_types.yaml", "licenses.csv", "languages.yaml"))
    checks = {"urn": idutils.is_urn, "url": idutils.is_url, "orcid": idutils.is_orcid, "ror": idutils.is_ror}
    for path in paths:
        with open(path, encoding="utf-8") as f:
            metadata = json.load(f)["metadata"]
        found = [f"InvenioRDM has no {key}" for key in metadata if key not in allowed]
        found += [] if metadata["resource_type"]["id"] in kinds else ["the resource type is none of InvenioRDM's"]
        found += [] if len(metadata["title"]) >= 3 else ["InvenioRDM asks a title of three characters or more"]
        found += [f'{r["relation_type"]["id"]} is no relation of InvenioRDM\'s' for r in metadata.get("related_identifiers", [])
                  if r["relation_type"]["id"] not in relations]
        found += [f'{r["id"]} is no license InvenioRDM knows' for r in metadata["rights"] if "id" in r and r["id"] not in licenses]
        found += [f'{r} names a license twice over' for r in metadata["rights"] if "id" in r and len(r) > 1]
        found += [f'{l["id"]} is no language InvenioRDM knows' for l in metadata.get("languages", []) if l["id"] not in languages]
        named = metadata.get("identifiers", []) + metadata.get("related_identifiers", [])
        for creator in metadata.get("creators", []):
            named += creator["person_or_org"].get("identifiers", [])
            named += [{"scheme": "ror", "identifier": a["id"]} for a in creator.get("affiliations", []) if "id" in a]
            found += [] if creator["person_or_org"].get("family_name") else ["a person without a family name"]
        found += [f'{i["identifier"]} is no {i["scheme"]}' for i in named if not checks[i["scheme"]](i["identifier"])]
        for problem in found:
            print(f"{os.path.basename(path)}: {problem}")


def problems(kernel, paths):
    """Run inside the venv: each record against one kernel's metadata.xsd, or LOM's lom.xsd, one line per problem."""
    from lxml import etree
    xsd = os.path.join(ILIAS, LOM_XSD, "lom.xsd") if kernel == "LOM" \
        else os.path.join(SCHEMAS, "source", "meta", f"kernel-{kernel}", "metadata.xsd")
    schema = etree.XMLSchema(etree.parse(xsd))
    for path in paths:
        if not schema.validate(etree.parse(path)):
            for error in schema.error_log:
                print(f"{os.path.basename(path)}: {kernel}, line {error.line}: {error.message}")


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--problems":
        return problems(sys.argv[2], sys.argv[3:])
    if len(sys.argv) > 1 and sys.argv[1] == "--draft-problems":
        return draft_problems(sys.argv[2:])
    if not os.path.exists(PYTHON):
        print(f"Making {VENV}")
        subprocess.run([sys.executable, "-m", "venv", VENV], check=True)
    subprocess.run([PYTHON, "-m", "pip", "install", "--quiet", *PINNED], check=True)
    for folder, source in ((SCHEMAS, "https://github.com/datacite/schema"), (RDM, "https://github.com/inveniosoftware/invenio-rdm-records")):
        if not os.path.isdir(folder):
            subprocess.run(["git", "clone", "--quiet", "--depth", "1", source, folder], check=True)
    if not os.path.isdir(ILIAS):
        # ILIAS is large: only the tree, then the one folder.
        subprocess.run(["git", "clone", "--quiet", "--depth", "1", "--filter=blob:none", "--sparse",
                        "https://github.com/ILIAS-eLearning/ILIAS", ILIAS], check=True)
        subprocess.run(["git", "-C", ILIAS, "sparse-checkout", "set", LOM_XSD], check=True)
    boxes = sys.argv[1:] or [os.path.join(SIBLINGS, "box-maker", "sample", "Box maker sample.mem")] \
        + sorted(glob.glob(os.path.join(SIBLINGS, "box-fixtures", "mem", "*.mem")))
    sys.path.insert(0, REPO)
    from box_cli import record
    from box_cli.box import Box
    import tempfile
    failed = False
    with tempfile.TemporaryDirectory() as work:
        made = []
        for n, path in enumerate(boxes):
            for doi in (None, "10.5072/example." + str(n)):
                xml = record.datacite(Box(path), doi)
                if xml is None:
                    print(f"{os.path.basename(path)}: no record, the Box was never sent (no exportedAt)")
                    continue
                made.append(os.path.join(work, f"{os.path.basename(path)}{' with a DOI' if doi else ''}.xml"))
                with open(made[-1], "wb") as f:
                    f.write(xml)
        drafts = []
        for path in boxes:
            draft = record.inveniordm(Box(path))
            if draft is not None:
                drafts.append(os.path.join(work, os.path.basename(path) + ".json"))
                with open(drafts[-1], "wb") as f:
                    f.write(draft)
        found = subprocess.run([PYTHON, os.path.abspath(__file__), "--draft-problems", *drafts],
                               capture_output=True, text=True, check=True).stdout
        failed = failed or bool(found)
        print(found, end="") if found else print(f"InvenioRDM's schema keys, vocabularies and identifier checks: {len(drafts)} drafts pass")
        learning = []
        for n, path in enumerate(boxes):
            for doi in (None, "10.5072/example." + str(n)):
                learning.append(os.path.join(work, f"{os.path.basename(path)}{' with a DOI' if doi else ''}.lom.xml"))
                with open(learning[-1], "wb") as f:
                    f.write(record.lom(Box(path), doi))
        found = subprocess.run([PYTHON, os.path.abspath(__file__), "--problems", "LOM", *learning],
                               capture_output=True, text=True, check=True).stdout
        failed = failed or bool(found)
        print(found, end="") if found else print(f"IEEE LOM, the strict schema: {len(learning)} records valid")
        for kernel in KERNELS:
            found = subprocess.run([PYTHON, os.path.abspath(__file__), "--problems", kernel, *made],
                                   capture_output=True, text=True, check=True).stdout
            failed = failed or bool(found)
            print(found, end="") if found else print(f"DataCite kernel {kernel}: {len(made)} records valid")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
