"""Make each fixture Box's DataCite record and validate it against DataCite's own XML schemas.

    python3 tools/check_records.py [box.mem …]

Without Boxes it checks the box-maker sample and ../box-fixtures/mem/*.mem, each without a DOI and with one. The
first run makes tools/.venv, installs lxml from PyPI and clones DataCite's schema repository from GitHub into it, so
it needs the network. Exit 0 when every record is valid in every kernel listed, 1 otherwise.
"""
import glob
import os
import subprocess
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(TOOLS)
SIBLINGS = os.path.dirname(REPO)
VENV = os.path.join(TOOLS, ".venv")
PYTHON = os.path.join(VENV, "bin", "python")
PINNED = ["lxml==6.2.1"]
SCHEMAS = os.path.join(VENV, "datacite-schema")       # https://github.com/datacite/schema
KERNELS = ["4.4", "4.5", "4.6", "4.7"]                # the record uses nothing newer than 4.4; 4.6 is the one it names


def problems(kernel, paths):
    """Run inside the venv: each record against one kernel's metadata.xsd, one line per problem."""
    from lxml import etree
    schema = etree.XMLSchema(etree.parse(os.path.join(SCHEMAS, "source", "meta", f"kernel-{kernel}", "metadata.xsd")))
    for path in paths:
        if not schema.validate(etree.parse(path)):
            for error in schema.error_log:
                print(f"{os.path.basename(path)}: kernel {kernel}, line {error.line}: {error.message}")


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--problems":
        return problems(sys.argv[2], sys.argv[3:])
    if not os.path.exists(PYTHON):
        print(f"Making {VENV}")
        subprocess.run([sys.executable, "-m", "venv", VENV], check=True)
    subprocess.run([PYTHON, "-m", "pip", "install", "--quiet", *PINNED], check=True)
    if not os.path.isdir(SCHEMAS):
        subprocess.run(["git", "clone", "--quiet", "--depth", "1", "https://github.com/datacite/schema", SCHEMAS], check=True)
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
        for kernel in KERNELS:
            found = subprocess.run([PYTHON, os.path.abspath(__file__), "--problems", kernel, *made],
                                   capture_output=True, text=True, check=True).stdout
            failed = failed or bool(found)
            print(found, end="") if found else print(f"DataCite kernel {kernel}: {len(made)} records valid")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
