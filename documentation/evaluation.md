# Evaluation: original vs fine-tuned model

> DocGen (model trained from scratch) has its own evaluation on a repository-disjoint test split
> (`python -m training.docgen.evaluate` → `reports/docgen_evaluation.json`), described in
> [docgen-pipeline.md](docgen-pipeline.md).

```powershell
.\.venv\Scripts\python -m training.scripts.evaluate --num-samples 100
```
It can also be started from the **Dataset & Entraînement** page.

## Protocol
- **Data**: a random sample (seed 42) of the CodeSearchNet **test** partition, which is never used for training or
  model selection (deduplicated against train/validation, see [dataset.md](dataset.md)).
- **Same samples for every model**, same prompt, same greedy decoding (`max_new_tokens` 48, repetition penalty 1.1),
  same post-processing (first sentence of the first line).
- **Original model** = `Qwen2.5-Coder-0.5B-Instruct` with the LoRA adapter *disabled*; **fine-tuned model** = the
  same weights with the promoted adapter (`models/finetuned`). The comparison isolates the effect of fine-tuning.
- If no adapter has been promoted, `finetuned` is reported as `not_available`; if a model fails (e.g. it
  cannot be loaded) it is reported as `failed` with the error. No number is ever filled in by hand.

## Metrics
| Metric | Meaning |
|---|---|
| ROUGE-L F1 | Longest-common-subsequence overlap with the reference sentence (`rouge-score`, stemming) |
| BLEU-4 | Smoothed sentence BLEU averaged over samples (`nltk`, method 4) and corpus BLEU |
| Exact match | Prediction equals the reference after lower-casing and removing punctuation |
| Validation loss | Cross-entropy on the description tokens of the validation subset (local models only) |
| Empty rate, mean words | Generation quality checks (empty answers, verbosity) |
| Inference time | Mean seconds per sample on the evaluation device |

ROUGE-L and BLEU measure similarity to the original author's first docstring sentence, not factual correctness.
Per-sample predictions are kept so a human can judge generation quality.

## Outputs (`reports/`)
- `evaluation_results.csv` — one row per model with every metric.
- `evaluation_predictions.csv` — per sample: id, repo, function, URL, reference, each model's prediction, ROUGE-L, time.
- `evaluation_summary.json`, `evaluation_report.md` — the same with the run context (samples, seed, device, model card).
- `training_loss.csv`, `training_summary.json` — loss curve and summary of the last training run.

## Results
See [Results of the current run](#results-of-the-current-run) below (copied from `reports/evaluation_results.csv`).
