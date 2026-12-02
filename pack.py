"""Bind reviewed dates and identifiers to the exact bytes of a PDF cell export."""
import argparse
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

MAX = 4 * 1024 * 1024
MAX_GATE = 1024 * 1024
IDENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", re.ASCII)
HASH = re.compile(r"[a-f0-9]{64}", re.ASCII)
MAPPING = "process-review-mapping/v1"
LOCATOR = "process-table-evidence/v1"
PACK = "process-evidence-pack/v1"


class Invalid(ValueError):
    """Evidence inputs cannot be bound."""


def unique(items):
    out = {}
    for key, value in items:
        if key in out:
            raise Invalid("duplicate JSON key")
        out[key] = value
    return out


def no_constant(_):
    raise Invalid("non-finite JSON constant")


def decode(data):
    if len(data) > MAX:
        raise Invalid("input too large")
    try:
        return json.loads(data.decode("utf-8"), object_pairs_hook=unique, parse_constant=no_constant)
    except (UnicodeError, RecursionError, ValueError) as exc:
        raise Invalid("invalid UTF-8 JSON or repeated field") from exc


def read(path):
    if path.is_symlink() or not path.is_file():
        raise Invalid("expected a regular input file")
    with path.open("rb") as f:
        return f.read(MAX + 1)


def fingerprint(raw):
    return sha256(raw).hexdigest()


def strict_keys(obj, names):
    if not isinstance(obj, dict) or set(obj) != set(names.split()):
        raise Invalid("invalid record shape")


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")) + "\n").encode()


def text(value, maxlen=240):
    if not isinstance(value, str) or not value or len(value) > maxlen or value != value.strip() or not value.isprintable():
        raise Invalid("expected nonempty exact cell text")
    return value


def identifier(value):
    if not isinstance(value, str) or not IDENT.fullmatch(value):
        raise Invalid("invalid identifier")
    return value


def digest(value):
    if not isinstance(value, str) or not HASH.fullmatch(value):
        raise Invalid("invalid SHA-256")
    return value


def day(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise Invalid("expected ISO calendar date")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise Invalid("invalid calendar date") from exc


def wire_index(value):
    if type(value) is not int or not 1 <= value <= 99999:
        raise Invalid("invalid one-based index")
    return value


def by_index(sequence, name, index):
    if not isinstance(sequence, list):
        raise Invalid("invalid locator collection")
    matches = [obj for obj in sequence if isinstance(obj, dict) and type(obj.get(name)) is int
               and obj[name] == index]
    if len(matches) != 1:
        raise Invalid("source address absent or repeated")
    return matches[0]


def extract_row(locator, spec):
    page = by_index(locator["pages"], "page", spec["page"])
    if page.get("status") != "located":
        raise Invalid("source page has no supported table")
    table = by_index(page.get("tables"), "table", spec["table"])
    row = by_index(table.get("rows"), "row", spec["row"])
    values = []
    for column in spec["columns"]:
        cell = by_index(row.get("cells"), "column", column)
        if cell.get("status") != "text":
            raise Invalid("source cell does not contain supported text")
        values.append(text(cell.get("text")))
    return values


def build(locator_raw, mapping_raw):
    locator, reviewed = decode(locator_raw), decode(mapping_raw)
    strict_keys(locator, "schema document_sha256 parser pages")
    strict_keys(reviewed, "schema locator_sha256 document_sha256 rows")
    if locator["schema"] != LOCATOR or reviewed["schema"] != MAPPING:
        raise Invalid("unsupported format")
    locator_hash = fingerprint(locator_raw)
    pdf_hash = digest(locator["document_sha256"])
    if (digest(reviewed["locator_sha256"]) != locator_hash or
            digest(reviewed["document_sha256"]) != pdf_hash):
        raise Invalid("review is for a different locator export or PDF fingerprint")
    raw_rows = reviewed["rows"]
    if not isinstance(raw_rows, list) or not 1 <= len(raw_rows) <= 1200:
        raise Invalid("expected 1 to 1200 reviewed rows")
    seen, windows, items = set(), {}, []
    for spec in raw_rows:
        strict_keys(spec, "page table row columns model_text parameter_text value_text unit_text model parameter revision from until")
        source = tuple(wire_index(spec[f]) for f in ("page", "table", "row"))
        columns = spec["columns"]
        if not isinstance(columns, list) or len(columns) != 4 or len(set(map(wire_index, columns))) != 4:
            raise Invalid("four different source columns are required")
        if source in seen:
            raise Invalid("source row selected more than once")
        seen.add(source)
        model, parameter, rev = (identifier(spec[k]) for k in ("model", "parameter", "revision"))
        start, end = day(spec["from"]), None if spec["until"] is None else day(spec["until"])
        if end is not None and end <= start:
            raise Invalid("end must be after start")
        window = (spec["from"], spec["until"])
        if (model, rev) in windows and windows[model, rev] != window:
            raise Invalid("inconsistent dates for the same model and revision")
        windows[model, rev] = window
        model_text, parameter_text, value, unit = extract_row(locator, spec)
        selected = (model_text, parameter_text, value, unit)
        expected = tuple(text(spec[key]) for key in ("model_text", "parameter_text", "value_text", "unit_text"))
        if selected != expected:
            raise Invalid("reviewed cell text does not match the selected row")
        page, table, row = source
        ref = f"sha256:{pdf_hash}:p{page}:t{table}:r{row}:c{columns[2]},c{columns[3]}"
        items.append({"model": model, "revision": rev, "parameter": parameter,
                      "value": value, "unit": unit, "source": ref})
    result = {"schema": 1, "revisions": [{"model": m, "revision": r, "from": f, "until": t}
              for (m,r),(f,t) in sorted(windows.items())], "records": items}
    if len(json_bytes(result)) > MAX_GATE:
        raise Invalid("mapped records exceed Revision Gate's input limit")
    return {"schema": PACK, "locator_sha256": locator_hash, "mapping_sha256": fingerprint(mapping_raw),
            "document_sha256": pdf_hash, "mapped_rows": len(items), "gate_input": result}


def cli(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("locator", type=Path)
    p.add_argument("mapping", type=Path)
    p.add_argument("--format", choices=("pack","gate"), default="pack")
    args = p.parse_args(argv)
    try:
        result = build(read(args.locator), read(args.mapping))
        print(json_bytes(result if args.format == "pack" else result["gate_input"]).decode(), end="")
        return 0
    except (Invalid, OSError):
        print("Evidence pack not built: invalid input, source binding or reviewed cell selection.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(cli())
