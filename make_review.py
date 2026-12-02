"""Create a reviewed map for the single known fictional sample, not arbitrary PDFs."""
import json
import sys
from pathlib import Path
from pack import fingerprint, MAPPING, decode, LOCATOR

EXPECTED_SHA = "e85e8db759f4bcff90f7e3b75dad49a28391b98db74d1bc29bd333fe53aab72d"


def make(raw):
    locator = decode(raw)
    if locator["schema"] != LOCATOR or locator["document_sha256"] != EXPECTED_SHA:
        raise ValueError("use the original fictional sample")
    values = {(1,"MOCK-A"):("2.00","bar"), (1,"MOCK-B"):("8.00","kPa"),
              (2,"MOCK-A"):("3.00","bar"), (2,"MOCK-B"):("8.00","kPa"),
              (3,"MOCK-A"):("4.00","bar")}
    rows = []
    for page, models in [(1, ("MOCK-A", "MOCK-B")), (2, ("MOCK-A", "MOCK-B")), (3, ("MOCK-A",))]:
        for row, model in enumerate(models, 2):
            value, unit = values[page, model]
            rows.append(dict(page=page, table=1, row=row, columns=[1,2,3,4], model_text=model,
                             parameter_text="Shadow index", value_text=value, unit_text=unit, model=model, parameter="shadow-index",
                             revision="R1" if page == 1 else "R2",
                             **{"from":"2026-01-01" if page == 1 else "2026-07-01",
                                "until":"2026-07-01" if page == 1 else None}))
    return {"schema":MAPPING,"locator_sha256":fingerprint(raw),"document_sha256":EXPECTED_SHA,"rows":rows}


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python make_review.py LOCATOR-FIXTURE.json")
    print(json.dumps(make(Path(sys.argv[1]).read_bytes()), indent=2))
