# DocuAgent — AI evaluation report

_Run 2026-12-06T00:52:57+00:00 on 7 examples of the held-out test split (never seen in training)._

## Modes

| Mode | Status | Model | Mean latency (ms) | Errors |
|---|---|---|---:|---:|
| static | completed | — | 7.3 | 0 |
| ollama_base | completed | qwen2.5-coder:7b | 187806.5 | 0 |
| finetuned | not_run | docuagent-coder | — | — |

**finetuned** not evaluated: Model 'docuagent-coder' is not installed in Ollama. No fine-tuned model exists yet: training has not been run on a GPU machine.

## api_documentation

| Metric | static | ollama_base |
|---|---:|---:|
| endpoint_f1 | 1.0 | 0.0 |
| endpoint_precision | 1.0 | 0.0 |
| endpoint_recall | 1.0 | 0.0 |
| format_valid | 1.0 | 1.0 |
| path_params_em | 1.0 | — |
| rouge_l | 0.8369 | 0.2832 |
| status_f1 | 1.0 | — |

## architecture_explanation

| Metric | static | ollama_base |
|---|---:|---:|
| format_valid | 1.0 | 1.0 |
| invented_file_rate | 0.0 | 0.0 |
| rouge_l | 1.0 | 0.1772 |

## class_documentation

| Metric | static | ollama_base |
|---|---:|---:|
| format_valid | 1.0 | 1.0 |
| hallucination_rate | 0.0 | — |
| method_f1 | 1.0 | 0.0 |
| rouge_l | 1.0 | 0.4022 |

## drift_detection

| Metric | static | ollama_base |
|---|---:|---:|
| issue_f1 | 1.0 | 0.0 |
| issue_precision | 1.0 | 0.0 |
| issue_recall | 1.0 | 0.0 |
| json_valid | 1.0 | 1.0 |
| status_accuracy | 1.0 | 0.0 |

## function_documentation

| Metric | static | ollama_base |
|---|---:|---:|
| format_valid | 1.0 | 0.0 |
| hallucination_rate | 0.0 | — |
| param_f1 | 1.0 | 0.0 |
| param_precision | 1.0 | 0.0 |
| param_recall | 1.0 | 0.0 |
| param_type_accuracy | 1.0 | 0.0 |
| raises_f1 | 1.0 | 1.0 |
| return_type_em | 1.0 | 0.0 |
| rouge_l | 1.0 | 0.2436 |

## module_documentation

| Metric | static | ollama_base |
|---|---:|---:|
| format_valid | 1.0 | 1.0 |
| hallucination_rate | 0.0 | — |
| rouge_l | 0.5049 | 0.2938 |

## readme_generation

| Metric | static | ollama_base |
|---|---:|---:|
| endpoint_f1 | 1.0 | 0.0 |
| format_valid | 1.0 | 0.0 |
| rouge_l | 0.9155 | 0.1718 |

## All tasks

| Metric | static | ollama_base |
|---|---:|---:|
| endpoint_f1 | 1.0 | 0.0 |
| endpoint_precision | 1.0 | 0.0 |
| endpoint_recall | 1.0 | 0.0 |
| format_valid | 1.0 | 0.6667 |
| hallucination_rate | 0.0 | — |
| invented_file_rate | 0.0 | 0.0 |
| issue_f1 | 1.0 | 0.0 |
| issue_precision | 1.0 | 0.0 |
| issue_recall | 1.0 | 0.0 |
| json_valid | 1.0 | 1.0 |
| method_f1 | 1.0 | 0.0 |
| param_f1 | 1.0 | 0.0 |
| param_precision | 1.0 | 0.0 |
| param_recall | 1.0 | 0.0 |
| param_type_accuracy | 1.0 | 0.0 |
| path_params_em | 1.0 | — |
| raises_f1 | 1.0 | 1.0 |
| return_type_em | 1.0 | 0.0 |
| rouge_l | 0.8762 | 0.262 |
| status_accuracy | 1.0 | 0.0 |
| status_f1 | 1.0 | — |

## Reading these numbers

- Fact metrics (parameters, types, endpoints, status codes, drift types) are computed by parsing the answer and comparing with the reference built from static analysis.
- The `static` mode shares its analyzer with the reference builder: its fact scores show consistency, and its lower ROUGE-L shows the missing descriptions — not a superiority of static analysis.
- ROUGE-L measures text overlap only and is not proof of technical correctness.
- Human evaluation: fill `human_evaluation.csv` (1–5 per criterion) and submit it from the AI Evaluation page.
