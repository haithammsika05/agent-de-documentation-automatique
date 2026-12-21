# DocGen: documentation model trained from scratch

DocGen is the project's own documentation generator: an encoder-decoder Transformer **trained from random
initialisation** on code/documentation pairs. It does not use Ollama, any external LLM API or any pretrained
language model, either for training or as the final generator. The BPE tokenizer is also learned from scratch,
on the training split only.

```
training/docgen/
  config.yaml        sources, preprocessing, split, tokenizer, model, training, evaluation
  sources.py         one adapter per dataset -> common raw schema (+ provenance)
  ast_features.py    normalisation, docstring stripping, AST metadata, flattened AST, model input
  docstrings.py      Google / NumPy / Sphinx / plain / flattened docstring parser -> one target format
  prepare.py         download, clean, deduplicate, repo-level split, JSONL + dataset report
  model.py           byte-level BPE tokenizer + pre-LN encoder-decoder Transformer (greedy / beam search)
  data.py            JSONL loading, per-source caps, length-bucketed batches
  train.py           training loop: per-epoch validation, best checkpoint, early stopping, loss history
  metrics.py         BLEU-4, ROUGE-L, section F1, parameter-name recall / precision vs signature
  evaluate.py        test-split evaluation + non-learned baseline
  inference.py       DocGenerator (used by the backend "docgen" generation mode)
```

## Commands

```powershell
.\.venv\Scripts\python -m training.docgen.prepare            # 17 min measured on 6 workers (CodeSearchNet = 455k rows)
.\.venv\Scripts\python -m training.docgen.train              # CPU run, see "Training" below
.\.venv\Scripts\python -m training.docgen.evaluate
.\.venv\Scripts\python -m pytest tests/test_docgen.py
```

Useful options: `prepare --limit 2000` (quick run), `prepare --sources ast_corpus code2doc`,
`train --smoke` (tiny model, checks the loop in seconds), `train --no-ast` (ablation without AST input),
`train --max-codesearchnet 10000`, `evaluate --beam 4`.

## Sources (inspected before implementation)

### Python Code Docstring AST Corpus (mandatory)
[`Mir-2002/python_code_docstring_ast_corpus`](https://huggingface.co/datasets/Mir-2002/python_code_docstring_ast_corpus),
pinned to revision `d53ce635a79ac74a08e919c67f753c16357d92d6`.

What the files actually contain (read from the downloaded files, not from the card):

| Item | Observed |
|---|---|
| Format | three JSON arrays: `train.json` (24,175 rows), `val.json` (5,180), `test.json` (5,182) = 34,537 |
| Columns | 7, all strings: `library`, `name`, `source_code`, `docstring`, `type`, `file_path`, `ast_data` |
| Language | Python only |
| `type` | method 12,682 / function 8,733 / class 2,760 (train split) |
| Libraries | 18 present (the card lists 26): tensorflow, pytorch, matplotlib, django, scipy, pandas, ... |
| `source_code` | docstrings and comments already removed; 125 rows do not parse with `ast.parse` |
| `docstring` | **flattened to one line** (no newline anywhere); inline code references were removed, leaving holes such as "the Hessian of with respect to in ." |
| `ast_data` | a **flattened string** (`FunctionDef name:f arg:self arguments arg Assign Call Return return:yes`), not a dict |
| `file_path` | Windows separators |
| Duplicates | 700 rows with duplicate code, 417 duplicate (code, docstring) pairs, 146 test codes also in train |
| Splits | random: **every library appears in train, val and test** -> repository-level leakage |
| License | no license field on the dataset card; code comes from upstream repositories with their own licenses |

Consequences for the pipeline: the original splits are not used (re-split by repository); docstrings are parsed
with a parser that works on flattened text; docstrings with two or more "holes" are removed
(`doc_stripped_references`); our own AST representation is recomputed for every example (the agent must
recompute it on user code at inference), and the corpus' `ast_data` is preserved as `ast_data_original`.

### CodeSearchNet-Python
`khemprogrammer/code-search-net-python` (downloaded by `python -m training.scripts.download_dataset` into `data/raw/code-search-net-python`):
455,243 rows, parquet; `code` still contains the docstring (stripped here), `repo` gives the repository.
License on the card: Apache-2.0.

### Code2Doc
[`kaanrkaraman/code2doc`](https://huggingface.co/datasets/kaanrkaraman/code2doc), revision
`6dce42c9807563904ffdf0b95545bfaaf49140e5`, CC-BY-4.0. 13,358 rows in 5 languages (Java 8,200, Python 3,607,
TypeScript 852, JavaScript 536, C++ 163). `function_code` **includes the docstring** (it would leak the target:
it is stripped) and methods lose only the indentation of their first line (re-indented). Only Python is
compatible with the AST representation; other languages are counted as `excluded_incompatible_language`.

### DistilKaggle
Not published on the Hugging Face Hub (Zenodo). The adapter is optional: put code-cell CSV/parquet files in
`data/raw/distilkaggle/`. The schema is detected (a code column and a notebook id column are required), and only
Python functions/classes **with a docstring** defined inside code cells are compatible; the notebook is the
leakage group. When the files are absent the source is reported as unavailable with 0 examples.

## Preparation

For every raw record, in this order (the first failing check gives the removal reason in the report):

1. language must be Python (`excluded_incompatible_language`); invalid UTF-8 text (`invalid_unicode`);
2. normalise code: CRLF -> LF, tabs, dedent, re-indent methods extracted without their first-line indentation;
3. parse with `ast` (`unparsable_code`); the first function/class is the documented object (`no_function_or_class`);
4. docstring = the one in the code, else the dataset field (`missing_docstring`);
5. strip **every** docstring from the code (no target leakage), keep comments;
6. size limits (`code_too_long`), trivial bodies such as `pass` / `...` / `raise NotImplementedError` (`trivial_code`);
7. parse the docstring and check its quality: URLs/HTML (`doc_contains_url_or_html`), non-English
   (`non_english`), placeholders like "TODO" (`placeholder_doc`), summary under 3 words (`summary_too_short`),
   stripped references (`doc_stripped_references`), rendered target over 220 words (`doc_too_long`);
8. exact deduplication on `ast.unparse(code)` (formatting/comment insensitive) across all sources, the AST
   corpus first (`duplicate_within_source`, `duplicate_of_<source>`).

### Target format
All docstring styles are rendered into one Google-style target; examples, doctests, notes, references and
"See Also" are dropped, parameter names are anchored on the real signature:

```
Return an iterator over module parameters, yielding both the name of the parameter as well as the parameter itself.
Args:
    prefix (str): prefix to prepend to all parameter names.
    recurse (bool): if True, then yields parameters of this module and all submodules. ...
Returns:
    (str, Parameter): Tuple containing the name and parameter.
```

### Input format (AST-enhanced)
Structure first, so it survives truncation of long code:

```
<kind> method
<sig> def is_counterclockwise(self)
<params> none
<returns> yes
<raises> GEOSException
<ast> FunctionDef name:is_counterclockwise decorator:property arguments arg:self Assign Call call:c_byte If ... Return return:yes Compare
<code> @property
def is_counterclockwise(self):
    ...
```

The flattened AST keeps the corpus' node set (`FunctionDef, AsyncFunctionDef, ClassDef, arguments, arg, Return,
If, For, While, Try, With, Assign, Call, Raise, ExceptHandler, Compare, BoolOp`) and adds `name:`, `arg:`,
`return:yes|no`, `raise:<Exc>`, `call:<name>`, `decorator:` tokens; classes list `base:` and `def:<method>`.
`train --no-ast` trains on `<code>` only, for an ablation.

### JSONL record
`data/docgen/{train,validation,test}.jsonl`, one object per line: `id, source, source_id, original_split, repo,
repo_group, path, name, language, kind, signature, code, ast{params, returns_annotation, returns_value,
is_generator, is_async, decorators, bases, methods, raises, calls, loc, ast_flat}, ast_data_original,
docstring_raw, doc{summary, params, returns, raises, style}, input, target, quality{...}, license, split`.

### Repository-level split
Repository names are normalised across sources (`pandas-dev/pandas`, `pandas` -> `pandas`), so a repository
lands in a single split for **all** sources. Repositories are assigned source by source (AST corpus, Code2Doc,
DistilKaggle, CodeSearchNet), largest first, to the split furthest below its 80/10/10 target. The report checks
that no repository appears in two splits; training and evaluation re-check it and abort on leakage.

## Training

- Tokenizer: byte-level BPE, 8k vocabulary, trained on the training split only.
- Model: pre-LayerNorm encoder-decoder Transformer, d_model 256, 4 heads, 2+2 layers, FFN 1024, learned
  positions, tied embeddings, no dropout; source 192 tokens (flattened AST cut to its first 40 tokens,
  `training.max_ast_words`), target 96 tokens.
- Why this size: the configuration is sized for the machine the run was made on, a 4-core laptop CPU
  (i5-1145G7) on battery, where torch reaches ~35 GFLOPS. Measured cost of one batch of 32 at full length:
  24.8 s for the first design (16k vocab, 4+4 layers, 384/160 tokens), 9.6 s for 8k vocab and 3+3 layers,
  2.9 s for the final one. Profiling showed CPU dropout masks (`aten::bernoulli_`) taking 52 % of a step, so
  dropout is 0; with three epochs the model underfits rather than overfits. On a GPU, restore a larger model,
  dropout 0.1 and more epochs in `config.yaml`.
- Loss: cross-entropy with label smoothing 0.1; AdamW, linear warmup then cosine decay, gradient clipping.
- Mix: all AST-corpus and Code2Doc training rows, CodeSearchNet capped at 10,000 (`training.max_train_per_source`).
- After **every epoch**: validation loss / perplexity / token accuracy (no label smoothing) and greedy-decoding
  ROUGE-L / BLEU-4 on a fixed validation subset.
- **Best checkpoint** = lowest validation loss (`training/docgen_runs/<run>/best.pt`, copied to `models/docgen/`).
- **Early stopping** after 2 epochs without improvement of at least 0.005 (`config.yaml` plans 3 epochs; the
  reported run used `--epochs 10 --max-codesearchnet 30000`).
- Losses: `training/docgen_runs/<run>/loss_history.csv`, copied to `reports/docgen_training_loss.csv`;
  summary in `reports/docgen_training_summary.json`.

## Evaluation
`evaluate.py` runs on the test split (repositories unseen in training): loss, perplexity, token accuracy,
BLEU-4, ROUGE-L, summary ROUGE-L, section presence F1 (Args / Returns / Raises), parameter-name recall against
the reference and parameter-name precision against the real signature (hallucinated parameters). The same
metrics are computed for a non-learned "signature template" baseline. Output: `reports/docgen_evaluation.json`
and `reports/docgen_test_samples.jsonl`.

## Use in the agent
Generation mode `docgen` (Settings page, or `mode="docgen"` on the generation API, or model `docgen:scratch` in
the playground). `DocGenDocumenter` writes the summary and Args / Returns / Raises descriptions of Python
functions, methods and classes; parameters and exceptions absent from the analysed code are discarded and
reported. Signatures, types and endpoints always come from static analysis.

- **Repetition guard** (`model.repetition_guard`): when documenting a project, a token may not directly repeat and no
  trigram may occur twice within a line. On 200 validation examples, outputs with a degenerate loop
  ("an an an an") went from 2.5 % to 0 %, and summary ROUGE-L from 23.2 to 23.8. It prevents loops, not wrong
  descriptions. The test results below were measured **without** the guard (plain greedy decoding).
- **Existing docstrings win**: DocGen text only fills what the author left undocumented.
- **Module summaries** list the classes and functions of the module; the model, trained on single objects, is not used.

## Measured results (dataset of 2026-12-18, training run `docgen_long` of 2026-12-19/20)

### Dataset (`reports/docgen_dataset_report.md`, `data/docgen/dataset_report.json`)

| Dataset | Original | Valid | Removed | Duplicates | Train | Validation | Test | |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| ast_corpus | 34,537 | 30,848 | 3,689 | 587 | 24,641 | 3,052 | 3,155 |  |
| code2doc | 13,358 | 2,583 | 10,775 | 854 | 1,424 | 646 | 513 |  |
| distilkaggle | - | - | - | - | - | - | - | unavailable (files not provided) |
| codesearchnet | 455,243 | 411,623 | 43,620 | 93 | 329,299 | 41,162 | 41,162 |  |
| **total** | 503,138 | 445,054 | 58,084 | 1,534 | 355,364 (79.8%) | 44,860 (10.1%) | 44,830 (10.1%) | |

13,150 repository groups, **0** shared between any two splits. Only Python is kept
(Code2Doc Java / TypeScript / JavaScript / C++ rows are counted as `excluded_incompatible_language`). The largest
removal reasons are URL/HTML in the docstring, summaries under 3 words, unparsable code and code over
the size limit; per-source counts are in the report.

### Training (`reports/docgen_training_summary.json`, `reports/docgen_training_loss.csv`)
Run `docgen_long` on CPU: 5,809,152 parameters, 56,065 training examples (AST corpus 24,641, Code2Doc 1,424,
CodeSearchNet capped at 30,000), 3,400 validation examples, 1,753 steps per epoch, 49.6 % of the inputs truncated.
10 epochs were planned (`--epochs 10 --max-codesearchnet 30000`); **the process stopped during epoch 6** after about
8 h of compute, so `train.py` never reached its promotion step. The best checkpoint (epoch 5) was promoted by hand
with the same procedure (`models/docgen/model.pt`, `tokenizer.json`, `model_card.json` with `"interrupted": true`,
copies in `reports/`).

| Epoch | Train loss | Val loss | Val perplexity | Token acc. | ROUGE-L | BLEU-4 |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 5.856 | 4.679 | 107.7 | 24.4 % | 14.6 | 0.2 |
| 2 | 4.769 | 4.261 | 70.9 | 28.2 % | 17.3 | 0.1 |
| 3 | 4.378 | 4.097 | 60.2 | 30.1 % | 18.3 | 0.5 |
| 4 | 4.118 | 3.996 | 54.4 | 31.1 % | 18.7 | 1.6 |
| **5** | 3.900 | **3.972** | 53.1 | 31.6 % | 17.7 | 0.7 |

ROUGE-L / BLEU-4 here are greedy decoding on 160 fixed validation examples. The validation loss was still going
down: the model has not converged.

### Test evaluation (`reports/docgen_evaluation.json`, `reports/docgen_test_samples.jsonl`)
2,300 test examples from 814 repositories absent from training (overlap checked: 0), greedy decoding, 23 min on CPU.

| | BLEU-4 | ROUGE-L | Summary ROUGE-L | F1 Args | F1 Returns | F1 Raises | Param. recall | Param. precision |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| DocGen | 1.4 | 19.0 | **21.7** | 43.1 | **38.3** | **2.5** | 19.1 | 79.8 |
| Signature template (not learned) | 1.4 | **20.5** | 17.7 | **66.0** | 0.0 | 0.0 | **98.9** | **100.0** |

Test loss 3.733, perplexity 41.8, token accuracy 34.8 %. Per source, summary ROUGE-L is 20.4 (AST corpus), 20.6
(Code2Doc) and 23.2 (CodeSearchNet); methods (21.4 ROUGE-L) are handled better than classes (11.6).

**Reading.** DocGen writes better summaries than the template and learns the Returns / Raises sections, but it is
below the template on overall ROUGE-L and on parameters: it documents only 19 % of the expected parameters, and
20 % of the parameter names it writes do not exist in the signature. The agent discards those invented names
(`rejected`), so they never reach the generated documentation, but parameter coverage stays low. These are the
results of a small model trained five epochs on a laptop CPU; training longer on a GPU is the next step.

## Limits (honest scope)
- The model is trained on object-level documentation (functions, methods, classes). README files, module pages
  and architecture documents are assembled by the existing generators from these descriptions and from static
  analysis; the training data contains no README/architecture targets, so the model does not write them itself.
- The AST corpus docstrings are flattened and partly stripped of code references; the worst cases are removed,
  but single holes remain in some targets.
- CPU training with a capped CodeSearchNet subset, interrupted after 5 of 10 planned epochs: the model has not
  converged (see the figures above).
