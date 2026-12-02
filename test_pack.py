import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import make_review
import pack


class PackTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(__file__).resolve().parent
        self.raw = (self.root / "example-locator.json").read_bytes()
        self.mapped = make_review.make(self.raw)

    def build(self, raw=None, mapping=None):
        return pack.build(self.raw if raw is None else raw,
                          json.dumps(self.mapped if mapping is None else mapping).encode())

    def test_roundtrip_preserves_lexemes_address_and_conflict(self):
        p = self.build()
        self.assertEqual(p["mapped_rows"], 5)
        relevant = [r for r in p["gate_input"]["records"] if r["model"] == "MOCK-A" and r["revision"] == "R2"]
        self.assertEqual([(r["value"],r["unit"]) for r in relevant], [("3.00","bar"),("4.00","bar")])
        self.assertIn(":p2:t1:r2:c3,c4", relevant[0]["source"])
        self.assertIn(":p3:t1:r2:c3,c4", relevant[1]["source"])

    def test_locator_edit_requires_review_again(self):
        with self.assertRaises(pack.Invalid):
            self.build(raw=self.raw.replace(b"3.00", b"3.01"))

    def test_resigned_export_with_wrong_cell_text_still_rejected(self):
        altered = self.raw.replace(b"3.00", b"3.01")
        self.mapped["locator_sha256"] = pack.fingerprint(altered)
        with self.assertRaises(pack.Invalid):
            self.build(raw=altered)

    def test_bad_pdf_digest_rejected_even_when_export_is_exact(self):
        self.mapped["document_sha256"] = "0" * 64
        with self.assertRaises(pack.Invalid):
            self.build()

    def test_stale_cell_selection_is_not_guessed(self):
        for update in ({"parameter_text":"Wrong"}, {"row":1}, {"page":999}, {"columns":[1,2,3,3]}, {"columns":[1,2,4,3]}):
            mapping = copy.deepcopy(self.mapped)
            mapping["rows"][0].update(update)
            with self.assertRaises(pack.Invalid):
                self.build(mapping=mapping)

    def test_mapping_cannot_choose_same_source_row_twice(self):
        self.mapped["rows"].append(self.mapped["rows"][0])
        with self.assertRaises(pack.Invalid):
            self.build()

    def test_model_window_must_be_consistent(self):
        self.mapped["rows"][-1]["from"] = "2026-07-02"
        with self.assertRaises(pack.Invalid):
            self.build()

    def test_rejected_input_shapes(self):
        for raw in (b"{}", b'{"a":1,"a":2}', b"[]", b"\xff", b"a" * (pack.MAX + 1)):
            with self.assertRaises(pack.Invalid):
                self.build(raw=raw)

    def test_real_cli_stdout_can_be_piped_to_gate(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/"review.json"
            path.write_text(json.dumps(self.mapped), encoding="utf-8")
            args = [sys.executable,str(self.root/"pack.py"),str(self.root/"example-locator.json"),str(path),"--format","gate"]
            out = subprocess.run(args, capture_output=True, check=True)
            self.assertEqual(json.loads(out.stdout),self.build()["gate_input"])
            path.write_text("{}", encoding="utf-8")
            bad = subprocess.run(args, capture_output=True)
            self.assertEqual((bad.returncode,bad.stdout), (2,b""))
