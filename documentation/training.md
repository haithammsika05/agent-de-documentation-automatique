# Fine-tuning

> **Two training pipelines.** This page covers LoRA fine-tuning of the pretrained Qwen2.5-Coder-0.5B. The project
> also trains its own model **from scratch** (DocGen: encoder-decoder Transformer + BPE tokenizer, no pretrained
> weights, AST-enhanced input, per-epoch validation, best checkpoint, early stopping): see
> [docgen-pipeline.md](docgen-pipeline.md).

## Model and why
- A 7B model cannot be fine-tuned on this machine (no CUDA GPU, 16 GB RAM).
- The fine-tuned model is therefore **`Qwen/Qwen2.5-Coder-0.5B-Instruct`**, a code model in a size that trains on a
  CPU. On a GPU, `model.base` can point to the 1.5B or 3B variant.
- **LoRA** (PEFT): rank 16, alpha 32, dropout 0.05 on `q,k,v,o,gate,up,down_proj` — 8.8 M trainable parameters
  out of 503 M (1.75 %). The base weights in `models/base/` are never modified.

## Task
Input = Python code of a function (docstring removed), output = one-sentence description (CodeSearchNet `summary`).
The prompt (`training/config.yaml > prompt`) uses the Qwen chat template:
system *"You are DocuMind, an assistant that writes concise, accurate documentation for Python code."*,
user *"Describe in one sentence what the following Python code does."* + the code. The loss is computed on the
description tokens only (prompt tokens are masked with -100). The same prompt is used at inference.

## Commands
```powershell
.\.venv\Scripts\pip install -r training\requirements-training.txt
```
```powershell
.\.venv\Scripts\python -m training.scripts.train --dry-run
```
```powershell
.\.venv\Scripts\python -m training.scripts.train
```
```powershell
.\.venv\Scripts\python -m training.scripts.train --max-samples 2000 --epochs 2
```
```powershell
.\.venv\Scripts\python -m training.scripts.train --full
```
`--dry-run` checks the configuration, data and resources without loading the model. The default run uses
`training.max_train_samples` (experimental subset); `--full` uses the 394,428 training examples (GPU required in
practice: on the laptop CPU one example takes about 13 s, so a full epoch would take about two months).

## What a run does (`training/scripts/train.py`)
1. Resource check (`check_resources.py`): packages, RAM, disk, processed data; CUDA is used when present,
   otherwise CPU float32.
2. Loads a reproducible random subset of train / validation (seed 42).
3. Measures the validation loss of the **original** model (a fresh LoRA adapter is an exact no-op).
4. Trains with the Hugging Face `Trainer`: cosine schedule with warmup, evaluation and checkpoint every
   `eval_steps`, `save_total_limit` checkpoints kept, **best checkpoint (lowest validation loss) reloaded at the end**.
5. Writes `training/checkpoints/<run_id>/` (checkpoints, `adapter/`, `loss_history.csv`, `run_summary.json`),
   `reports/training_loss.csv`, `reports/training_summary.json`, and the live status in `training/logs/status.json`
   (state, step, epoch, progress, train / validation loss) read by the UI.
6. Runs `validate.py`.

## Validation and promotion (`training/scripts/validate.py`)
The adapter is copied to `models/finetuned/` (with `model_card.json`) only if:
- the adapter files load on top of the base model,
- its validation loss is lower than the base model's on the same validation subset,
- it generates non-empty descriptions on validation samples.

A previously promoted adapter is moved to `models/finetuned_previous/<timestamp>/` first. It can be re-run alone:
`python -m training.scripts.validate [--run <run_id>] [--no-promote]`.

## Configuration
Everything is in `training/config.yaml` (dataset, preprocessing, model paths, prompt, LoRA, training, evaluation).
The `training`, `lora`, `evaluation` and `prompt` sections can also be edited through `PUT /api/training/config`
(validated: learning rate, epochs, LoRA rank, device…). Current CPU profile: 256 examples, 1 epoch, batch 4 ×
gradient accumulation 4 (16 optimizer steps), learning rate 3e-4, 192 code tokens, 48 description tokens.

## Use in the app
The backend loads the promoted adapter directly from `models/finetuned/` (transformers + PEFT, in-process): no
Ollama and no export step are involved.
