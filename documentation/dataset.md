# Dataset DocuAgent-CodeDoc

The full data card is in [`dataset/README.md`](../dataset/README.md), and the up-to-date figures are in `dataset/reports/quality_report.md` and `statistics.json`.

## Pipeline
```powershell
.\.venv\Scripts\python -m dataset.scripts.run_pipeline
```
generate -> clean -> deduplicate (Jaccard >= 0.9 on 5-gram shingles) -> validate (each input is re-analysed statically and the output is checked against it) -> split 80/10/10 with no leakage (union-find over `group_keys`) -> export to JSONL, Alpaca and ShareGPT -> statistics.

## Current status
There are **1,214 verified examples**, below the 1,500 target. Category counts and targets are in the quality report. Synthetic examples are labelled `source: synthetic`; examples taken from open-source repositories are labelled `source: github`, with their license and provenance. To grow the dataset, add specs in `dataset/scripts/specs/` or repositories to collect, then run the pipeline again. The report never claims the target is reached unless it really is.
