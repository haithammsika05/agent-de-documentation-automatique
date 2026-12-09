"""Compare the original model and the fine-tuned model on the same unseen test samples.

    python -m training.scripts.evaluate                          # evaluation.num_test_samples test rows
    python -m training.scripts.evaluate --num-samples 200
    python -m training.scripts.evaluate --ollama-model qwen2.5-coder:7b --num-samples 20   # + the app's Ollama model

Models
------
* ``base``      - Qwen2.5-Coder-0.5B-Instruct as downloaded (LoRA adapter disabled).
* ``finetuned`` - the same weights + the promoted LoRA adapter (models/finetuned).  Reported as ``not_available``
  when no adapter has been promoted - never with invented numbers.
* ``ollama:<name>`` (optional) - the larger model DocuMind uses through Ollama, same prompt.

Metrics: ROUGE-L F1, BLEU-4 (smoothed sentence average and corpus BLEU), exact match (normalised), validation loss
(local models only), empty-output rate, mean output length, mean inference time per sample.
Outputs (reports/): evaluation_results.csv, evaluation_predictions.csv, evaluation_summary.json, evaluation_report.md
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import string
import sys
import time
from typing import Any, Callable

from training.scripts.common import REPORTS, load_config, now, resolve, write_json
from training.scripts.preprocess import load_split

EVAL_STATUS = resolve("training/logs/eval_status.json")


# --------------------------------------------------------------------------- metrics

def normalize(text: str) -> str:
    text = text.lower().strip()
    text = text.translate(str.maketrans("", "", string.punctuation))
    return re.sub(r"\s+", " ", text).strip()


def tokens(text: str) -> list[str]:
    return re.findall(r"\w+|[^\w\s]", text.lower())


def rouge_l(pred: str, ref: str) -> float:
    from rouge_score import rouge_scorer

    return rouge_scorer.RougeScorer(["rougeL"], use_stemmer=True).score(ref, pred)["rougeL"].fmeasure


def bleu(pred: str, ref: str) -> float:
    from nltk.translate.bleu_score import SmoothingFunction, sentence_bleu

    p, r = tokens(pred), tokens(ref)
    if not p or not r:
        return 0.0
    return sentence_bleu([r], p, smoothing_function=SmoothingFunction().method4)


def corpus_bleu_score(preds: list[str], refs: list[str]) -> float:
    from nltk.translate.bleu_score import SmoothingFunction, corpus_bleu

    pairs = [(tokens(p), tokens(r)) for p, r in zip(preds, refs)]
    if not pairs:
        return 0.0
    return corpus_bleu([[r] for _, r in pairs], [p for p, _ in pairs], smoothing_function=SmoothingFunction().method4)


def exact_match(pred: str, ref: str) -> bool:
    return normalize(pred) == normalize(ref) and bool(normalize(ref))


def aggregate(preds: list[str], refs: list[str], times: list[float]) -> dict[str, float]:
    n = len(preds)
    if not n:
        return {}
    return {"n": n,
            "rouge_l_f1": round(sum(rouge_l(p, r) for p, r in zip(preds, refs)) / n, 4),
            "bleu4_sentence_avg": round(sum(bleu(p, r) for p, r in zip(preds, refs)) / n, 4),
            "bleu4_corpus": round(corpus_bleu_score(preds, refs), 4),
            "exact_match": round(sum(exact_match(p, r) for p, r in zip(preds, refs)) / n, 4),
            "empty_rate": round(sum(not p.strip() for p in preds) / n, 4),
            "mean_words": round(sum(len(p.split()) for p in preds) / n, 2),
            "mean_inference_sec": round(sum(times) / n, 3)}


# --------------------------------------------------------------------------- optional Ollama model

def ollama_generator(model: str, cfg: dict, url: str) -> Callable[[str], tuple[str, float]]:
    import httpx

    from training.scripts.summarizer import clean_generation, messages

    def gen(code: str) -> tuple[str, float]:
        started = time.perf_counter()
        r = httpx.post(f"{url.rstrip('/')}/api/chat", timeout=600,
                       json={"model": model, "messages": messages(code[:4000], cfg), "stream": False,
                             "options": {"temperature": 0, "num_predict": cfg["evaluation"]["max_new_tokens"]}})
        r.raise_for_status()
        return clean_generation(r.json()["message"]["content"]), round(time.perf_counter() - started, 3)

    return gen


# --------------------------------------------------------------------------- run

def _progress(done: int, total: int, model: str) -> None:
    write_json(EVAL_STATUS, {"state": "running", "done": done, "total": total, "model": model, "updated_at": now()})
    print(f"\r{model}: {done}/{total}   ", end="", file=sys.stderr, flush=True)


def run(cfg: dict, num_samples: int | None = None, ollama_model: str | None = None,
        ollama_url: str = "http://127.0.0.1:11434", skip_loss: bool = False) -> dict[str, Any]:
    from training.scripts.summarizer import Summarizer, finetuned_available, finetuned_dir

    ev = cfg["evaluation"]
    n = num_samples or ev["num_test_samples"]
    test = load_split(cfg, "test", n, ev["seed"])  # identical sample for every model (fixed seed)
    refs = [r["target"] for r in test]
    has_ft = finetuned_available(cfg)
    s = Summarizer(cfg, adapter_dir=finetuned_dir(cfg) if has_ft else None)
    models: dict[str, Callable[[str], tuple[str, float]]] = {"base": lambda c: s.generate(c, use_adapter=False)}
    if has_ft:
        models["finetuned"] = lambda c: s.generate(c, use_adapter=True)
    if ollama_model:
        models[f"ollama:{ollama_model}"] = ollama_generator(ollama_model, cfg, ollama_url)

    preds: dict[str, list[str]] = {}
    times: dict[str, list[float]] = {}
    errors: dict[str, str] = {}
    for name, gen in models.items():
        preds[name], times[name] = [], []
        for i, r in enumerate(test):
            try:
                text, sec = gen(r["code"])
            except Exception as exc:  # e.g. Ollama not running: reported, not invented
                errors[name] = f"{type(exc).__name__}: {exc}"
                break
            preds[name].append(text)
            times[name].append(sec)
            _progress(i + 1, len(test), name)
        print(file=sys.stderr)

    results: dict[str, Any] = {}
    val_rows = None if skip_loss else load_split(cfg, "validation", cfg["training"]["max_eval_samples"], cfg["training"]["seed"])
    for name in models:
        if name in errors:
            results[name] = {"status": "failed", "error": errors[name]}
            continue
        m = aggregate(preds[name], refs, times[name])
        if val_rows is not None and name in ("base", "finetuned"):
            m["validation_loss"] = s.loss(val_rows, use_adapter=name == "finetuned")
        results[name] = {"status": "completed", **m}
    if not has_ft:
        results["finetuned"] = {"status": "not_available", "reason": "No validated adapter in models/finetuned. "
                                                                     "Run training.scripts.train first."}

    REPORTS.mkdir(parents=True, exist_ok=True)
    metric_cols = ["n", "rouge_l_f1", "bleu4_sentence_avg", "bleu4_corpus", "exact_match", "validation_loss",
                   "empty_rate", "mean_words", "mean_inference_sec"]
    with (REPORTS / "evaluation_results.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["model", "status"] + metric_cols)
        for name, m in results.items():
            w.writerow([name, m["status"]] + [m.get(c, "") for c in metric_cols])
    done = [k for k in models if k not in errors]
    with (REPORTS / "evaluation_predictions.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "repo", "func_name", "url", "reference"] + [f"{k}_prediction" for k in done]
                   + [f"{k}_rouge_l" for k in done] + [f"{k}_seconds" for k in done])
        for i, r in enumerate(test):
            w.writerow([r["id"], r["repo"], r["func_name"], r["url"], r["target"]]
                       + [preds[k][i] for k in done] + [round(rouge_l(preds[k][i], r["target"]), 4) for k in done]
                       + [times[k][i] for k in done])
    from training.scripts.common import read_json

    card = read_json(finetuned_dir(cfg) / "model_card.json") if has_ft else None
    summary = {"created_at": now(), "dataset": cfg["dataset"]["hf_id"], "split": "test", "num_samples": len(test),
               "seed": ev["seed"], "device": s.device, "base_model": cfg["model"]["base"], "finetuned_model_card": card,
               "results": results}
    write_json(REPORTS / "evaluation_summary.json", summary)
    (REPORTS / "evaluation_report.md").write_text(markdown_report(summary, metric_cols), encoding="utf-8")
    write_json(EVAL_STATUS, {"state": "completed", "done": len(test), "total": len(test), "updated_at": now()})
    return summary


def markdown_report(summary: dict, cols: list[str]) -> str:
    card = summary.get("finetuned_model_card") or {}
    lines = ["# Evaluation - original vs fine-tuned model", "",
             f"- Dataset: `{summary['dataset']}` (test partition, never used for training)",
             f"- Samples: {summary['num_samples']} (random, seed {summary['seed']}), identical for every model",
             f"- Base model: `{summary['base_model']}` - device: {summary['device']}",
             f"- Fine-tuned adapter: " + (f"run `{card.get('run_id')}`, {card.get('train_examples')} training examples, "
                                          f"{card.get('epochs')} epoch(s), full training: {card.get('full_training')}"
                                          if card else "not available"),
             f"- Generated: {summary['created_at']}", "",
             "| model | status | " + " | ".join(cols) + " |", "|---|---|" + "---|" * len(cols)]
    for name, m in summary["results"].items():
        lines.append(f"| {name} | {m['status']} | " + " | ".join(str(m.get(c, "")) for c in cols) + " |")
    lines += ["", "ROUGE-L / BLEU measure word overlap with the reference description (first docstring sentence); "
              "they do not prove factual correctness. Validation loss is computed on the validation partition.", ""]
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--num-samples", type=int)
    ap.add_argument("--ollama-model", help="also evaluate an Ollama model (e.g. qwen2.5-coder:7b)")
    ap.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    ap.add_argument("--skip-loss", action="store_true", help="do not compute validation loss")
    args = ap.parse_args()
    try:
        summary = run(load_config(), args.num_samples, args.ollama_model, args.ollama_url, args.skip_loss)
    except Exception as exc:
        write_json(EVAL_STATUS, {"state": "failed", "error": f"{type(exc).__name__}: {exc}", "updated_at": now()})
        raise
    print(json.dumps(summary["results"], indent=2))


if __name__ == "__main__":
    main()
