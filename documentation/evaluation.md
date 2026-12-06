# Evaluation

```powershell
.\.venv\Scripts\python -m training.scripts.evaluate --modes static ollama_base finetuned
```
The command can also be run from the **AI Evaluation** page. Results are written to `dataset/evaluation/` (`latest.json`, `results_*.json`, `predictions_*.jsonl`, `final_report.md`, `human_evaluation.csv`).

| Metric | Meaning |
|---|---|
| Parameter / exception / endpoint P, R, F1 | Facts in the output compared with the code facts. These measure technical correctness. |
| Exact match (drift JSON) | Detected issues compared with the expected issues |
| ROUGE-L | Text similarity to the reference. It is **not** proof of correctness. |
| Hallucination rate | Share of symbols named in headings that do not exist in the code |
| Human ratings | Ratings entered in the UI, stored in `human_ratings.jsonl` |

A mode whose model is not available (no Ollama, or no fine-tuned model) is reported as `not_run` with the reason; it never gets fake scores. The `static` mode is a reference baseline built from the same analyzer the validator uses, so its fact scores of 1.0 are expected and do not show that it beats an LLM.

Fine-tuning has **not** been run on this machine (no CUDA GPU), so no `finetuned` results exist yet.
