"""Export each fixture Box and check it with a JSON-LD processor, an RO-Crate validator and an HTML5 parser.

    python3 tools/check_exports.py [--severity required|recommended|optional] [box.mem …]

Without Boxes it checks the box-maker sample and ../box-fixtures/mem/*.mem. The first run makes tools/.venv and
installs the tools below from PyPI, so it needs the network. Exit 0 when every Box passes, 1 otherwise.
"""
import argparse
import collections
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.parse

TOOLS = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(TOOLS)
SIBLINGS = os.path.dirname(REPO)
VENV = os.path.join(TOOLS, ".venv")
PYTHON = os.path.join(VENV, "bin", "python")
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"   # where it is on a Mac; elsewhere, on the PATH
PINNED = ["pyld==3.3.0", "roc-validator==0.14.0", "html5lib==1.1"]     # roc-validator is the rocrate-validator command


def jsonld_problems(path):
    """Run inside the venv: expand the export with pyld, the RO-Crate context read from tests/, not the web."""
    from pyld import jsonld
    with open(os.path.join(REPO, "tests", "ro-crate-1.3-context.jsonld"), encoding="utf-8") as f:
        context = json.load(f)
    with open(path, encoding="utf-8") as f:
        document = json.load(f)
    # The crate's relative ids (./, files, #geo-…) resolve against a base; any base will do.
    options = {"base": "http://crate.invalid/",
               "documentLoader": lambda url, options=None: {"contextUrl": None, "documentUrl": url, "document": context}}
    expanded = {n["@id"]: n for n in jsonld.expand(document, options)}
    triples = jsonld.to_rdf(document, {**options, "format": "application/n-quads"}).count("\n")
    problems = []
    for node in document["@graph"]:
        # A key the context does not define is dropped by expansion without a word.
        keys = [k for k in node if not k.startswith("@")]
        # A blank id (a part of a class expression) is no address: it stays as it is.
        address = node["@id"] if node["@id"].startswith("_:") else urllib.parse.urljoin(options["base"], node["@id"])
        kept = [k for k in expanded.get(address, {}) if not k.startswith("@")]
        if len(kept) != len(keys):
            problems.append(f'{node["@id"]}: {len(keys) - len(kept)} of its keys mean nothing to JSON-LD')
    print(json.dumps({"triples": triples, "problems": problems}))


def html_problems(folder):
    """Run inside the venv: parse the preview as the HTML5 spec does, and follow every link and image it holds."""
    import html5lib
    with open(os.path.join(folder, "ro-crate-preview.html"), "rb") as f:
        parser = html5lib.HTMLParser()
        tree = parser.parse(f.read())
    problems = [f"line {line}: {code} {data or ''}" for (line, _), code, data in parser.errors]
    elements = list(tree.iter())
    ids = collections.Counter(e.get("id") for e in elements if e.get("id"))
    problems += [f'id "{i}" is used {n} times' for i, n in ids.items() if n > 1]
    for e in elements:
        for target in (e.get("href"), e.get("src")):
            if not target or re.match(r"(https?|mailto):", target):
                continue
            if target.startswith("#"):
                if target[1:] not in ids:
                    problems.append(f"{target} points to nothing on the page")
            elif not os.path.isfile(os.path.join(folder, urllib.parse.unquote(target))):
                problems.append(f"{target} is not a file of the Box")
    print(json.dumps({"problems": problems}))


def setup():
    if not os.path.exists(PYTHON):
        print(f"Making {VENV}", file=sys.stderr)
        subprocess.run([sys.executable, "-m", "venv", VENV], check=True)
    subprocess.run([PYTHON, "-m", "pip", "install", "-q", "--disable-pip-version-check", *PINNED], check=True)


def check(mem, severity, work):
    subprocess.run([sys.executable, "-m", "box_cli", "unpack", mem, work], cwd=REPO, check=True, stdout=subprocess.DEVNULL)
    folder = os.path.join(work, os.listdir(work)[0])
    subprocess.run([sys.executable, "-m", "box_cli", "export", folder, "--in-place"], cwd=REPO, check=True)
    passed = True

    found = json.loads(subprocess.run([PYTHON, __file__, "--jsonld", os.path.join(folder, "ro-crate-metadata.json")],
                                      check=True, capture_output=True, text=True).stdout)
    print(f"  JSON-LD: {found['triples']} triples" + "".join(f"\n    {p}" for p in found["problems"]))
    passed &= not found["problems"]

    found = json.loads(subprocess.run([PYTHON, __file__, "--html", folder], check=True, capture_output=True, text=True).stdout)
    print("  HTML: " + ("valid, every link and image found" if not found["problems"] else "")
          + "".join(f"\n    {p}" for p in found["problems"]))
    passed &= not found["problems"]

    chrome = CHROME if os.path.exists(CHROME) else shutil.which("google-chrome") or shutil.which("chromium")
    if chrome:
        # The page from file://, as someone double-clicking it would see it once its scripts have run.
        page = "file://" + urllib.parse.quote(os.path.join(folder, "index.html"))
        dom = subprocess.run([chrome, "--headless=new", "--disable-gpu", "--virtual-time-budget=5000", "--dump-dom", page],
                             capture_output=True, text=True).stdout
        ran = 'class="sv"' in dom and dom.count('role="tab"') == 3 and "sv-error" not in dom
        print(f"  Viewer from file://: {'runs, with Records, Connect and Data' if ran else 'does not run'}")
        passed &= ran
    else:
        print("  Viewer: not checked, no Chrome found")

    report = os.path.join(work, "report.json")
    subprocess.run([os.path.join(VENV, "bin", "rocrate-validator"), "validate", "-p", "ro-crate-1.3", "-l", severity,
                    "-f", "json", "-o", report, "--skip-availability-check", folder],
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    with open(report, encoding="utf-8") as f:
        result = json.load(f)
    issues = collections.defaultdict(list)
    for issue in result.get("issues", []):
        issues[(issue["severity"], issue["check"]["identifier"], issue["check"]["name"])].append(issue["message"])
    print(f"  RO-Crate 1.3, {severity}: {'passes' if result['passed'] else 'fails'}")
    for (level, identifier, name), messages in sorted(issues.items()):
        print(f"    {level} {identifier} {name}: {len(messages)}×, such as: {messages[0]}")
    return passed and result["passed"]


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("box", nargs="*")
    parser.add_argument("--severity", choices=["required", "recommended", "optional"], default="required")
    parser.add_argument("--jsonld", help=argparse.SUPPRESS)
    parser.add_argument("--html", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.jsonld:
        return jsonld_problems(args.jsonld)
    if args.html:
        return html_problems(args.html)
    setup()
    boxes = args.box or [os.path.join(SIBLINGS, "box-maker/sample/Box maker sample.mem")] + \
        sorted(glob.glob(os.path.join(SIBLINGS, "box-fixtures/mem/*.mem")))
    failed = []
    for mem in boxes:
        print(os.path.basename(mem))
        with tempfile.TemporaryDirectory() as work:
            if not check(mem, args.severity, work):
                failed.append(mem)
    print(f"{len(boxes) - len(failed)} of {len(boxes)} pass")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
