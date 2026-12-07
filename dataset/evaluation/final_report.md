# DocuAgent — AI evaluation report

_Run 2026-12-06T13:44:02+00:00 on 35 examples of the held-out test split (never seen in training)._

## Modes

| Mode | Status | Model | Mean latency (ms) | Errors |
|---|---|---|---:|---:|
| static | completed | — | 66.0 | 0 |
| ollama_base | not_run | — | — | — |
| finetuned | not_run | — | — | — |

**ollama_base** not evaluated: Ollama not reachable at http://127.0.0.1:11434.

**finetuned** not evaluated: Ollama not reachable at http://127.0.0.1:11434.

## api_documentation

| Metric | static |
|---|---:|
| endpoint_f1 | 1.0 |
| endpoint_precision | 1.0 |
| endpoint_recall | 1.0 |
| format_valid | 1.0 |
| path_params_em | 1.0 |
| rouge_l | 0.7965 |
| status_f1 | 1.0 |

## architecture_explanation

| Metric | static |
|---|---:|
| format_valid | 1.0 |
| invented_file_rate | 0.0 |
| rouge_l | 0.9492 |

## class_documentation

| Metric | static |
|---|---:|
| format_valid | 1.0 |
| hallucination_rate | 0.0 |
| method_f1 | 1.0 |
| rouge_l | 0.8791 |

## drift_detection

| Metric | static |
|---|---:|
| issue_f1 | 1.0 |
| issue_precision | 1.0 |
| issue_recall | 1.0 |
| json_valid | 1.0 |
| status_accuracy | 1.0 |

## function_documentation

| Metric | static |
|---|---:|
| format_valid | 1.0 |
| hallucination_rate | 0.0 |
| param_f1 | 1.0 |
| param_precision | 1.0 |
| param_recall | 1.0 |
| param_type_accuracy | 1.0 |
| raises_f1 | 1.0 |
| return_type_em | 1.0 |
| rouge_l | 0.594 |

## module_documentation

| Metric | static |
|---|---:|
| format_valid | 1.0 |
| hallucination_rate | 0.0 |
| rouge_l | 0.7627 |

## readme_generation

| Metric | static |
|---|---:|
| endpoint_f1 | 1.0 |
| format_valid | 1.0 |
| rouge_l | 0.9261 |

## All tasks

| Metric | static |
|---|---:|
| endpoint_f1 | 1.0 |
| endpoint_precision | 1.0 |
| endpoint_recall | 1.0 |
| format_valid | 1.0 |
| hallucination_rate | 0.0 |
| invented_file_rate | 0.0 |
| issue_f1 | 1.0 |
| issue_precision | 1.0 |
| issue_recall | 1.0 |
| json_valid | 1.0 |
| method_f1 | 1.0 |
| param_f1 | 1.0 |
| param_precision | 1.0 |
| param_recall | 1.0 |
| param_type_accuracy | 1.0 |
| path_params_em | 1.0 |
| raises_f1 | 1.0 |
| return_type_em | 1.0 |
| rouge_l | 0.8179 |
| status_accuracy | 1.0 |
| status_f1 | 1.0 |

## Reading these numbers

- Fact metrics (parameters, types, endpoints, status codes, drift types) are computed by parsing the answer and comparing with the reference built from static analysis.
- The `static` mode shares its analyzer with the reference builder: its fact scores show consistency, and its lower ROUGE-L shows the missing descriptions — not a superiority of static analysis.
- ROUGE-L measures text overlap only and is not proof of technical correctness.
- Human evaluation: fill `human_evaluation.csv` (1–5 per criterion) and submit it from the AI Evaluation page.
