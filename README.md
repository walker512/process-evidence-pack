# Process Evidence Pack

Bind a PDF table export to a reviewed cell map before sending it to a revision
linter. If the export changed, the selected cells moved, or the reviewed
model, parameter, value or unit do not match those cells exactly, stop instead of
quietly shipping a different set of facts.

## Try it (Python 3.10+, standard library only)

```sh
python make_review.py example-locator.json > review.json
python pack.py example-locator.json review.json > bundle.json
python pack.py example-locator.json review.json --format gate > gate-input.json
python -m unittest -v
```

The export is an original fictional fixture. The demo helper has a single
fixed reviewed mapping, not a PDF auto-mapper. The pack records the SHA-256 of
the exact locator export and mapping, the quoted source PDF fingerprint,
and the mapping output for [Process Revision Gate](https://github.com/walker512/process-revision-gate).
The [Process Table Locator](https://github.com/walker512/process-table-locator)
produces the supported export schema but is not a runtime dependency.

## Your own files

Use the emitted review JSON as a template. An authorized reviewer specifies the
exact export and PDF digests, one-based page/table/row and four distinct columns
in order: model, parameter, raw value, raw unit. Record the exact extracted
model, parameter, value and unit text, plus the desired stable identifiers for model and parameter; assign the
revision and start-inclusive/end-exclusive dates. Files up to 4 MiB each and
1,200 mapped rows are supported. Overlapping revisions and conflicting values
are preserved for the downstream gate, not repaired or converted. Exit 0
means mapping succeeded; exit 2 means no output was generated. Use a trusted
directory and do not share evidence inputs or outputs unless authorized.

A copied PDF digest is not proof of authenticity. Replay the selected cells
against the original PDF with the locator for that independent check. This
program does not interpret a document, approve an effective version or
recommend equipment settings. It verifies a specific handoff, not the authority
of the reviewer. No network, dashboard, upload, sign-in, or API key.

## Same-input comparison

A first-hit text search on this fictional example can pick the superseded
2.00 bar cell. This tool instead preserves 3.00 bar and 4.00 bar as two cited
R2 records. It also rejects a changed export without a new review. A normal
parser gives extracted cells, not an approved handoff. This is a bounded
workflow comparison, not a general parser ranking.

MIT · walker512
