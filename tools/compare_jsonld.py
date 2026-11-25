"""Compare two RO-Crate exports of a Box after parsing (plan 5.4): python3 compare_jsonld.py a.json b.json

Entities are matched by @id, a value and a list of one are the same, lists are compared as sets, 1 and 1.0 are
equal. Prints each difference, or "equal". Exit 0 equal, 1 different. Standard library only, so it runs anywhere.
"""
import json
import sys


def canonical(value):
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, dict):
        return {k: canonical(v) for k, v in value.items()}
    if isinstance(value, list):
        return [canonical(v) for v in value]
    return value


def values(value):
    """A property's values as a set of their JSON, whatever their order."""
    return {json.dumps(canonical(v), sort_keys=True, ensure_ascii=False) for v in (value if isinstance(value, list) else [value])}


def differences(a, b):
    out = []
    if a.get("@context") != b.get("@context"):
        out.append("@context differs")
    left, right = ({e["@id"]: e for e in d.get("@graph", [])} for d in (a, b))
    for i in sorted(left.keys() - right.keys()):
        out.append(f"{i}: only in the first")
    for i in sorted(right.keys() - left.keys()):
        out.append(f"{i}: only in the second")
    for i in sorted(left.keys() & right.keys()):
        for key in sorted(left[i].keys() | right[i].keys()):
            first, second = values(left[i].get(key, [])), values(right[i].get(key, []))
            if first != second:
                out.append(f"{i} {key}: {', '.join(sorted(first - second)) or '-'} → {', '.join(sorted(second - first)) or '-'}")
    return out


def main(argv):
    if len(argv) != 2:
        print(__doc__.splitlines()[0], file=sys.stderr)
        return 2
    documents = []
    for path in argv:
        with open(path, encoding="utf-8") as f:
            documents.append(json.load(f))
    found = differences(*documents)
    print("\n".join(found) if found else "equal")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
