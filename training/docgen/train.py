"""Train the DocGen encoder-decoder Transformer from scratch on the prepared corpus.

    python -m training.docgen.train                       # settings from training/docgen/config.yaml
    python -m training.docgen.train --epochs 3 --max-codesearchnet 10000
    python -m training.docgen.train --no-ast              # ablation: code only, no AST/structure fields
    python -m training.docgen.train --smoke               # tiny model + few rows, checks the whole loop quickly

After every epoch: validation loss / perplexity / token accuracy (no label smoothing) and greedy-decoding
ROUGE-L / BLEU-4 on a fixed validation subset.  The checkpoint with the lowest validation loss is kept
(``<run>/best.pt``) and copied to ``training.best_dir``; training stops early after ``early_stopping_patience``
epochs without improvement.  Losses are written to ``<run>/loss_history.csv`` and reports/docgen_training_loss.csv.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import random
import shutil
import sys
import time
from pathlib import Path
from typing import Any

import torch
from torch import nn

from training.docgen import metrics as M
from training.docgen.data import bucketed_batches, load_split
from training.docgen.model import Codec, DocTransformer, count_parameters, load_tokenizer, pad_batch, train_tokenizer
from training.docgen.prepare import load_config
from training.scripts.common import REPORTS, now, resolve, stamp, write_json

STATUS = resolve("training/logs/docgen_status.json")


def pick_device(want: str | None) -> str:
    want = (want or "auto").lower()
    return "cuda" if want in ("auto", "cuda") and torch.cuda.is_available() else "cpu"


def status(**fields: Any) -> None:
    write_json(STATUS, {**fields, "updated_at": now()})


def make_model(cfg: dict, vocab: int, pad: int) -> DocTransformer:
    m = cfg["model"]
    return DocTransformer(vocab, pad, m["d_model"], m["nhead"], m["encoder_layers"], m["decoder_layers"],
                          m["dim_feedforward"], m["dropout"], m["max_source_tokens"], m["max_target_tokens"])


class Encoded:
    def __init__(self, rows: list[dict], codec: Codec) -> None:
        self.rows = rows
        self.src = codec.source([r["input"] for r in rows])
        self.tgt = codec.target([r["target"] for r in rows])
        self.lengths = [len(s) + len(t) for s, t in zip(self.src, self.tgt)]


def batch_tensors(enc: Encoded, idx: list[int], pad: int, device: str):
    src = pad_batch([enc.src[i] for i in idx], pad).to(device)
    tgt = pad_batch([enc.tgt[i] for i in idx], pad).to(device)
    return src, tgt[:, :-1], tgt[:, 1:]


@torch.no_grad()
def evaluate_loss(model: DocTransformer, enc: Encoded, pad: int, device: str, batch_size: int) -> dict[str, float]:
    model.eval()
    total = correct = tokens = 0.0
    order = sorted(range(len(enc.rows)), key=lambda i: enc.lengths[i])
    for k in range(0, len(order), batch_size):
        src, tin, tout = batch_tensors(enc, order[k:k + batch_size], pad, device)
        logits = model(src, tin)
        mask = tout.ne(pad)
        total += float(nn.functional.cross_entropy(logits.reshape(-1, logits.size(-1)), tout.reshape(-1),
                                                   ignore_index=pad, reduction="sum"))
        correct += float((logits.argmax(-1).eq(tout) & mask).sum())
        tokens += float(mask.sum())
    loss = total / max(tokens, 1)
    return {"loss": round(loss, 5), "perplexity": round(math.exp(min(loss, 20)), 3),
            "token_accuracy": round(100 * correct / max(tokens, 1), 2)}


@torch.no_grad()
def generate(model: DocTransformer, codec: Codec, inputs: list[str], device: str, max_new_tokens: int,
             batch_size: int = 32, beam_size: int = 1) -> list[str]:
    model.eval()
    src_ids = codec.source(inputs)
    out: list[str] = [""] * len(inputs)
    order = sorted(range(len(inputs)), key=lambda i: len(src_ids[i]))
    if beam_size > 1:
        for i in order:
            ids = model.beam(torch.tensor([src_ids[i]], device=device), codec.bos, codec.eos, max_new_tokens, beam_size)
            out[i] = codec.decode(ids)
        return out
    for k in range(0, len(order), batch_size):
        idx = order[k:k + batch_size]
        src = pad_batch([src_ids[i] for i in idx], codec.pad).to(device)
        for i, ids in zip(idx, model.greedy(src, codec.bos, codec.eos, max_new_tokens)):
            out[i] = codec.decode(ids)
    return out


def save_checkpoint(path: Path, model: DocTransformer, cfg: dict, extra: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    torch.save({"model_state": model.state_dict(), "model_config": model.config, "use_ast": cfg["training"]["use_ast"],
                "max_ast_words": cfg["training"].get("max_ast_words"), "max_new_tokens": cfg["evaluation"]["max_new_tokens"], **extra}, path)


def train(cfg: dict, run_name: str | None = None) -> dict[str, Any]:
    t = cfg["training"]
    random.seed(t["seed"])
    torch.manual_seed(t["seed"])
    device = pick_device(t.get("device"))
    torch.set_num_threads(int(t.get("num_threads") or os.cpu_count() or 4))
    run_id = run_name or f"docgen_{stamp()}"
    run_dir = resolve(t["runs_dir"]) / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    status(state="loading", run_id=run_id, started_at=now())

    train_rows = load_split(cfg, "train", t["max_train_per_source"], t["seed"])
    val_rows = load_split(cfg, "validation", t["max_eval_per_source"], t["seed"])
    if not train_rows or not val_rows:
        raise ValueError("empty train or validation split")
    src_counts = {s: sum(r["source"] == s for r in train_rows) for s in sorted({r["source"] for r in train_rows})}
    val_counts = {s: sum(r["source"] == s for r in val_rows) for s in sorted({r["source"] for r in val_rows})}
    leak = {r["repo_group"] for r in train_rows} & {r["repo_group"] for r in val_rows}
    if leak:
        raise ValueError(f"repository leakage between train and validation: {sorted(leak)[:10]}")
    print(f"train={len(train_rows)} {src_counts} validation={len(val_rows)} {val_counts} device={device}",
          file=sys.stderr, flush=True)

    tok_path = run_dir / "tokenizer.json"
    tc = cfg["tokenizer"]
    texts = [r["input"] for r in train_rows[: tc["max_train_texts"]]] + [r["target"] for r in train_rows]
    tokenizer = train_tokenizer(texts, tc["vocab_size"], tc["min_frequency"], tok_path)
    m = cfg["model"]
    codec = Codec(tokenizer, m["max_source_tokens"], m["max_target_tokens"])
    train_enc, val_enc = Encoded(train_rows, codec), Encoded(val_rows, codec)
    trunc = sum(len(s) >= m["max_source_tokens"] for s in train_enc.src) / len(train_enc.src)

    model = make_model(cfg, tokenizer.get_vocab_size(), codec.pad).to(device)
    n_params = count_parameters(model)
    opt = torch.optim.AdamW(model.parameters(), lr=t["learning_rate"], betas=(0.9, 0.98), eps=1e-9,
                            weight_decay=t["weight_decay"])
    steps_per_epoch = math.ceil(len(train_rows) / t["batch_size"])
    total_steps = steps_per_epoch * t["epochs"]

    def lr_at(step: int) -> float:
        if step < t["warmup_steps"]:
            return t["learning_rate"] * (step + 1) / t["warmup_steps"]
        progress = (step - t["warmup_steps"]) / max(1, total_steps - t["warmup_steps"])
        return t["learning_rate"] * (0.05 + 0.95 * 0.5 * (1 + math.cos(math.pi * min(1.0, progress))))

    loss_fn = nn.CrossEntropyLoss(ignore_index=codec.pad, label_smoothing=t["label_smoothing"])
    gen_rows = val_rows[: t["generation_eval_samples"]]
    history_path = run_dir / "loss_history.csv"
    fields = ["epoch", "step", "train_loss", "val_loss", "val_perplexity", "val_token_accuracy", "val_rougeL",
              "val_bleu4", "learning_rate", "epoch_time_sec", "is_best"]
    with history_path.open("w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerow(fields)
    info = {"run_id": run_id, "device": device, "parameters": n_params, "vocab_size": tokenizer.get_vocab_size(),
            "train_examples": len(train_rows), "train_examples_per_source": src_counts,
            "validation_examples": len(val_rows), "validation_examples_per_source": val_counts,
            "source_truncated_pct": round(100 * trunc, 2), "steps_per_epoch": steps_per_epoch,
            "use_ast": t["use_ast"], "model": m, "training": t}
    print(json.dumps({k: v for k, v in info.items() if k not in ("training",)}), file=sys.stderr, flush=True)

    best, best_epoch, bad_epochs, step = float("inf"), 0, 0, 0
    history: list[dict] = []
    rng = random.Random(t["seed"])
    started = time.perf_counter()
    for epoch in range(1, t["epochs"] + 1):
        model.train()
        t0, run_loss, run_n = time.perf_counter(), 0.0, 0
        for b, idx in enumerate(bucketed_batches(train_enc.lengths, t["batch_size"], rng)):
            src, tin, tout = batch_tensors(train_enc, idx, codec.pad, device)
            for g in opt.param_groups:
                g["lr"] = lr_at(step)
            logits = model(src, tin)
            loss = loss_fn(logits.reshape(-1, logits.size(-1)), tout.reshape(-1))
            opt.zero_grad(set_to_none=True)
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), t["grad_clip"])
            opt.step()
            step += 1
            run_loss += float(loss) * len(idx)
            run_n += len(idx)
            if b % 50 == 0:
                status(state="training", run_id=run_id, epoch=epoch, epochs=t["epochs"], batch=b,
                       batches=steps_per_epoch, train_loss=round(run_loss / run_n, 4), best_val_loss=best)
                print(f"epoch {epoch} batch {b}/{steps_per_epoch} loss {run_loss / run_n:.4f} lr {lr_at(step):.2e} "
                      f"{time.perf_counter() - t0:.0f}s", file=sys.stderr, flush=True)
        val = evaluate_loss(model, val_enc, codec.pad, device, t["batch_size"] * 2)
        hyps = generate(model, codec, [r["input"] for r in gen_rows], device, cfg["evaluation"]["max_new_tokens"])
        refs = [r["target"] for r in gen_rows]
        rl, bl = M.rouge_l(refs, hyps), M.bleu4(refs, hyps)
        improved = val["loss"] < best - t["early_stopping_min_delta"]
        row = {"epoch": epoch, "step": step, "train_loss": round(run_loss / run_n, 5), "val_loss": val["loss"],
               "val_perplexity": val["perplexity"], "val_token_accuracy": val["token_accuracy"], "val_rougeL": rl,
               "val_bleu4": bl, "learning_rate": round(lr_at(step), 8),
               "epoch_time_sec": round(time.perf_counter() - t0, 1), "is_best": improved}
        history.append(row)
        with history_path.open("a", newline="", encoding="utf-8") as fh:
            csv.writer(fh).writerow([row[f] for f in fields])
        print(json.dumps(row), file=sys.stderr, flush=True)
        if improved:
            best, best_epoch, bad_epochs = val["loss"], epoch, 0
            save_checkpoint(run_dir / "best.pt", model, cfg, {"epoch": epoch, "val": val, "val_rougeL": rl,
                                                               "val_bleu4": bl, "run_id": run_id})
            (run_dir / "samples_best.json").write_text(json.dumps(
                [{"input": r["input"][:800], "reference": r["target"], "generated": h}
                 for r, h in zip(gen_rows[:25], hyps[:25])], indent=2, ensure_ascii=False), encoding="utf-8")
        else:
            bad_epochs += 1
            if bad_epochs >= t["early_stopping_patience"]:
                print(f"early stopping after epoch {epoch} (best epoch {best_epoch})", file=sys.stderr, flush=True)
                break
    save_checkpoint(run_dir / "last.pt", model, cfg, {"epoch": history[-1]["epoch"], "run_id": run_id})

    best_dir = resolve(t["best_dir"])
    best_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(run_dir / "best.pt", best_dir / "model.pt")
    shutil.copy2(tok_path, best_dir / "tokenizer.json")
    summary = {**info, "created_at": now(), "epochs_run": len(history), "best_epoch": best_epoch,
               "best_val_loss": best, "early_stopped": len(history) < t["epochs"],
               "train_runtime_sec": round(time.perf_counter() - started, 1), "history": history,
               "best_checkpoint": str(run_dir / "best.pt"), "promoted_to": str(best_dir)}
    write_json(run_dir / "run_summary.json", summary)
    write_json(best_dir / "model_card.json", {k: v for k, v in summary.items() if k != "history"})
    if t.get("write_reports", True):
        REPORTS.mkdir(parents=True, exist_ok=True)
        shutil.copy2(history_path, REPORTS / "docgen_training_loss.csv")
        write_json(REPORTS / "docgen_training_summary.json", summary)
    status(state="completed", run_id=run_id, best_epoch=best_epoch, best_val_loss=best, finished_at=now())
    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description="Train the DocGen Transformer from scratch")
    ap.add_argument("--epochs", type=int)
    ap.add_argument("--batch-size", type=int)
    ap.add_argument("--max-codesearchnet", type=int, help="cap on CodeSearchNet training rows")
    ap.add_argument("--no-ast", action="store_true", help="ablation: feed only the code")
    ap.add_argument("--run-name")
    ap.add_argument("--smoke", action="store_true", help="tiny model and data, to check the pipeline")
    args = ap.parse_args()
    cfg = load_config()
    t = cfg["training"]
    if args.epochs:
        t["epochs"] = args.epochs
    if args.batch_size:
        t["batch_size"] = args.batch_size
    if args.max_codesearchnet is not None:
        t["max_train_per_source"]["codesearchnet"] = args.max_codesearchnet
    if args.no_ast:
        t["use_ast"] = False
    if args.smoke:
        t.update(epochs=2, warmup_steps=10, generation_eval_samples=8, runs_dir="training/docgen_runs/smoke",
                 best_dir="training/docgen_runs/smoke/best", write_reports=False)
        t["max_train_per_source"] = {k: 120 for k in t["max_train_per_source"]}
        t["max_eval_per_source"] = {k: 20 for k in t["max_eval_per_source"]}
        cfg["model"].update(d_model=64, nhead=2, encoder_layers=1, decoder_layers=1, dim_feedforward=128,
                            max_source_tokens=128, max_target_tokens=48)
        cfg["tokenizer"].update(vocab_size=600)
        cfg["evaluation"]["max_new_tokens"] = 24
    print(json.dumps({k: v for k, v in train(cfg, args.run_name).items() if k not in ("history", "training")},
                     indent=2, default=str))


if __name__ == "__main__":
    main()
