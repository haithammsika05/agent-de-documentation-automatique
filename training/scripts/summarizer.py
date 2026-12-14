"""Code-to-description model shared by training, validation, evaluation and the DocuMind backend.

The same prompt (system + instruction + code) is used for training and inference, so the fine-tuned adapter is
always queried the way it was trained.  The base model is stored once in ``models/base`` and never modified:
fine-tuning only produces a LoRA adapter, loaded on top of it (``models/finetuned``).
"""

from __future__ import annotations

import os
import re
import time
from pathlib import Path
from typing import Any

from training.scripts.common import resolve

BASE_FILES = ["*.json", "*.safetensors", "*.txt", "*.model", "*.tiktoken", "merges.txt", "vocab.json"]


# --------------------------------------------------------------------------- device / model files

def pick_device(cfg: dict) -> str:
    import torch

    want = (cfg.get("training", {}).get("device") or "auto").lower()
    if want == "cuda" or (want == "auto" and torch.cuda.is_available()):
        return "cuda" if torch.cuda.is_available() else "cpu"
    return "cpu"


def set_threads(cfg: dict) -> None:
    import torch

    n = cfg.get("training", {}).get("num_threads") or os.cpu_count() or 4
    torch.set_num_threads(int(n))


def base_model_dir(cfg: dict) -> Path:
    return resolve(cfg["model"]["base_dir"])


def finetuned_dir(cfg: dict) -> Path:
    return resolve(cfg["model"]["finetuned_dir"])


def base_available(cfg: dict) -> bool:
    d = base_model_dir(cfg)
    return (d / "config.json").exists() and any(d.glob("*.safetensors"))


def finetuned_available(cfg: dict) -> bool:
    d = finetuned_dir(cfg)
    return (d / "adapter_config.json").exists() and (d / "model_card.json").exists()


def ensure_base_model(cfg: dict) -> Path:
    """Download the base model once into models/base (resumable, skipped when already present)."""
    d = base_model_dir(cfg)
    if base_available(cfg):
        return d
    from huggingface_hub import snapshot_download

    d.mkdir(parents=True, exist_ok=True)
    last = None
    for attempt in range(1, 5):
        try:
            snapshot_download(repo_id=cfg["model"]["base"], local_dir=str(d), allow_patterns=BASE_FILES)
            return d
        except Exception as exc:  # network error -> retry, partial files resume
            last = exc
            time.sleep(min(60, 5 * 2 ** (attempt - 1)))
    raise RuntimeError(f"Could not download {cfg['model']['base']}: {last}")


# --------------------------------------------------------------------------- prompt

def truncate_code(tokenizer, code: str, max_tokens: int) -> str:
    ids = tokenizer(code, add_special_tokens=False)["input_ids"]
    if len(ids) <= max_tokens:
        return code
    return tokenizer.decode(ids[:max_tokens]) + "\n    ..."


def messages(code: str, cfg: dict, instruction: str | None = None) -> list[dict[str, str]]:
    p = cfg["prompt"]
    return [{"role": "system", "content": p["system"]},
            {"role": "user", "content": f"{instruction or p['instruction']}\n\n```python\n{code}\n```"}]


def build_prompt(tokenizer, code: str, cfg: dict, instruction: str | None = None) -> str:
    code = truncate_code(tokenizer, code, cfg["training"]["max_source_tokens"])
    return tokenizer.apply_chat_template(messages(code, cfg, instruction), tokenize=False, add_generation_prompt=True)


def encode_example(tokenizer, code: str, target: str, cfg: dict) -> dict[str, list[int]]:
    """Prompt tokens are masked (-100): the loss is computed on the description only."""
    if not isinstance(code, str) or not code.strip():
        raise ValueError("Cannot tokenize empty Python code.")
    if not isinstance(target, str) or not target.strip():
        raise ValueError("Cannot tokenize empty summary/target description.")
    if tokenizer.eos_token_id is None:
        raise ValueError("Tokenizer has no eos_token_id configured.")
    prompt_ids = tokenizer(build_prompt(tokenizer, code, cfg), add_special_tokens=False)["input_ids"]
    target_ids = tokenizer(target.strip(), add_special_tokens=False)["input_ids"][: cfg["training"]["max_target_tokens"]]
    if not target_ids:
        raise ValueError("Summary tokenized to 0 tokens.")
    target_ids = target_ids + [tokenizer.eos_token_id]
    return {"input_ids": prompt_ids + target_ids, "attention_mask": [1] * (len(prompt_ids) + len(target_ids)),
            "labels": [-100] * len(prompt_ids) + target_ids}


class LazyEncodedDataset:
    """Memory-efficient PyTorch-compatible Dataset that tokenizes (code, summary) pairs on demand."""

    def __init__(self, rows: list[dict], tokenizer, cfg: dict) -> None:
        self.rows = rows
        self.tokenizer = tokenizer
        self.cfg = cfg

    def __len__(self) -> int:
        return len(self.rows)

    def __getitem__(self, idx: int) -> dict[str, list[int]]:
        row = self.rows[idx]
        desc = row.get("summary") or row.get("target") or ""
        return encode_example(self.tokenizer, row["code"], desc, self.cfg)


def collate(tokenizer):
    import torch

    pad = tokenizer.pad_token_id if tokenizer.pad_token_id is not None else tokenizer.eos_token_id

    def fn(batch: list[dict]) -> dict[str, Any]:
        n = max(len(b["input_ids"]) for b in batch)
        ids = [b["input_ids"] + [pad] * (n - len(b["input_ids"])) for b in batch]
        att = [b["attention_mask"] + [0] * (n - len(b["attention_mask"])) for b in batch]
        lab = [b["labels"] + [-100] * (n - len(b["labels"])) for b in batch]
        return {"input_ids": torch.tensor(ids), "attention_mask": torch.tensor(att), "labels": torch.tensor(lab)}

    return fn


def clean_generation(text: str) -> str:
    """Keep the first sentence of the first non-empty line (same post-processing for every model)."""
    text = text.replace("<|im_end|>", "").strip()
    line = next((ln.strip() for ln in text.split("\n") if ln.strip() and not ln.strip().startswith("```")), "")
    line = line.strip(" \"'`*")
    m = re.match(r"(.+?[.!?])(\s|$)", line)
    return (m.group(1) if m else line).strip()


# --------------------------------------------------------------------------- model wrapper

class Summarizer:
    """Base model + optional LoRA adapter. ``use_adapter=False`` gives the original model (adapter disabled)."""

    def __init__(self, cfg: dict, adapter_dir: Path | str | None = None, device: str | None = None) -> None:
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        self.cfg = cfg
        self.device = device or pick_device(cfg)
        set_threads(cfg)
        base = ensure_base_model(cfg)
        self.tokenizer = AutoTokenizer.from_pretrained(str(base))
        dtype = torch.bfloat16 if self.device == "cuda" else torch.float32
        model = AutoModelForCausalLM.from_pretrained(str(base), dtype=dtype)
        self.adapter_dir = Path(adapter_dir) if adapter_dir else None
        if self.adapter_dir is not None:
            from peft import PeftModel

            model = PeftModel.from_pretrained(model, str(self.adapter_dir))
        self.model = model.to(self.device).eval()

    @classmethod
    def from_loaded(cls, cfg: dict, model, tokenizer, adapter_dir: Path | str | None) -> "Summarizer":
        """Wrap a model already in memory (e.g. the PEFT model right after training)."""
        obj = cls.__new__(cls)
        obj.cfg, obj.tokenizer = cfg, tokenizer
        obj.device = str(next(model.parameters()).device).split(":")[0]
        obj.adapter_dir = Path(adapter_dir) if adapter_dir else None
        obj.model = model.eval()
        return obj

    @property
    def has_adapter(self) -> bool:
        return self.adapter_dir is not None

    def _ctx(self, use_adapter: bool):
        import contextlib

        if self.has_adapter and not use_adapter:
            return self.model.disable_adapter()
        return contextlib.nullcontext()

    def generate(self, code: str, use_adapter: bool = True, instruction: str | None = None,
                 max_new_tokens: int | None = None) -> tuple[str, float]:
        import torch

        prompt = build_prompt(self.tokenizer, code, self.cfg, instruction)
        enc = self.tokenizer(prompt, return_tensors="pt", add_special_tokens=False).to(self.device)
        started = time.perf_counter()
        with torch.no_grad(), self._ctx(use_adapter):
            out = self.model.generate(**enc, max_new_tokens=max_new_tokens or self.cfg["evaluation"]["max_new_tokens"],
                                      do_sample=False, repetition_penalty=1.1,
                                      pad_token_id=self.tokenizer.pad_token_id or self.tokenizer.eos_token_id)
        text = self.tokenizer.decode(out[0][enc["input_ids"].shape[1]:], skip_special_tokens=True)
        return clean_generation(text), round(time.perf_counter() - started, 3)

    def loss(self, rows: list[dict], use_adapter: bool = True, batch_size: int = 4) -> float:
        """Mean token-level cross-entropy on the description tokens (validation loss)."""
        import torch

        fn = collate(self.tokenizer)
        enc = [encode_example(self.tokenizer, r["code"], r["target"], self.cfg) for r in rows]
        total, tokens = 0.0, 0
        with torch.no_grad(), self._ctx(use_adapter):
            for i in range(0, len(enc), batch_size):
                batch = {k: v.to(self.device) for k, v in fn(enc[i:i + batch_size]).items()}
                logits = self.model(input_ids=batch["input_ids"], attention_mask=batch["attention_mask"]).logits
                shift_logits, shift_labels = logits[:, :-1].float(), batch["labels"][:, 1:]
                n = int((shift_labels != -100).sum())
                total += float(torch.nn.functional.cross_entropy(shift_logits.reshape(-1, shift_logits.size(-1)),
                                                                 shift_labels.reshape(-1), ignore_index=-100,
                                                                 reduction="sum"))
                tokens += n
        return round(total / max(tokens, 1), 5)
