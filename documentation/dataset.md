# Dataset: CodeSearchNet-Python

> **Multi-source corpus for DocGen.** The from-scratch model (`training/docgen/`) uses a separate, multi-source
> corpus: Python Code Docstring AST Corpus (mandatory), CodeSearchNet-Python, Code2Doc (Python subset) and
> DistilKaggle (optional), with AST metadata and a repository-level split shared by all sources. See
> [docgen-pipeline.md](docgen-pipeline.md) and `reports/docgen_dataset_report.md`. This page describes the
> CodeSearchNet pipeline of the LoRA fine-tuning.

DocuMind AI uses one dataset: [`khemprogrammer/code-search-net-python`](https://huggingface.co/datasets/khemprogrammer/code-search-net-python),
the Python part of CodeSearchNet (real functions from open-source GitHub repositories, with their docstrings).
The former synthetic DocuAgent-CodeDoc dataset (`dataset/`) and its scripts were removed.

## Source
- 455,243 rows, 4 parquet files (about 600 MB), one Hub split whose `partition` column holds the real split:
  `train` 410,175, `valid` 22,977, `test` 22,091. CodeSearchNet splits by repository, so a repository never
  appears in two partitions.
- Columns used: `repo`, `path`, `func_name`, `code`, `docstring`, `summary`, `partition`, `url`
  (`code_tokens`, `docstring_tokens`, `original_string`, `sha`, `language` are ignored).
- The `summary` column is not human-written: according to the dataset card it was produced from the docstring
  by Salesforce T5 summarisation models, then filtered for repetitions and meaningless summaries. The reference
  used for training and evaluation is therefore a machine summary of the author's docstring.
- Licence: Apache-2.0 (dataset card).

## Download (once)
```powershell
.\.venv\Scripts\python -m training.scripts.download_dataset
```
- `huggingface_hub.snapshot_download` into `data/raw/code-search-net-python/` with a progress bar; interrupted
  downloads resume.
- Network errors are retried with exponential backoff (`dataset.download_retries`), then reported clearly.
- The files are validated (readable parquet, expected columns, row count) and listed with their sizes in
  `download_manifest.json`. When the manifest matches the files on disk, the script exits **without any network
  access**: the dataset is never downloaded twice. `--force` re-checks against the Hub.

## Preprocessing
```powershell
.\.venv\Scripts\python -m training.scripts.preprocess
```
For every row (`training/scripts/preprocess.py`, settings in `training/config.yaml > dataset.preprocessing`):
1. **Validity**: string columns present, known partition, non-empty code, no NUL / replacement characters.
2. **Code cleaning**: method bodies re-indented; the **docstring is removed from `code`** (with `ast`, and a
   regex fallback for Python 2 code), otherwise the input would contain the answer. Rows whose docstring cannot
   be removed are rejected (`docstring_not_removable`).
3. **Target**: the `summary` column, cleaned (tokenisation artefacts such as `values ; return` or `k - nearest`
   fixed, capital letter, final period). When `summary` is empty, the first sentence of `docstring`
   (parameter sections and doctests ignored).
4. **Filters**: code larger than 3,000 characters or 120 lines, targets shorter than 3 or longer than 48 words,
   non-English targets, functions whose body is empty once the docstring is removed.
5. **Deduplication**: exact duplicates on the code without comments and whitespace. Splits are processed
   test → validation → train, so a function present in the test split is never kept in train.
6. **Split**: from the `partition` column (`valid` becomes `validation`). Test data is never used for training.

Metadata (`repo`, `path`, `func_name`, `url`) is kept. Outputs: `data/processed/{train,validation,test}.parquet`,
`data/processed/manifest.json` and `reports/dataset_statistics.json`. Running the command again does nothing
unless the raw files or the preprocessing settings changed (`--force` rebuilds).

## Statistics (run of 2026-12-08, from `reports/dataset_statistics.json`)
| | Count |
|---|---|
| Raw rows | 455,243 (598.8 MB) |
| Invalid / filtered | 17,530 |
| Duplicates removed | 2 |
| **Kept** | **437,711** |
| Train | 394,428 |
| Validation | 21,993 |
| Test | 21,290 |
| Processed size (parquet, zstd) | 125.1 MB |

Rejections: too large 12,906 · target too short 3,071 · docstring not removable 528 · non-English target 487 ·
target too long 328 · empty body 206 · corrupted code 4.

## Limits
- CodeSearchNet is function-level: it teaches *function → one-sentence description*, not READMEs or architecture.
- References are the first docstring sentence written by the original authors: some are terse or imprecise,
  which caps ROUGE/BLEU for any model.
- Only exact duplicates are removed (CodeSearchNet was already deduplicated by its authors); near-duplicates
  (renamed copies) may remain.
