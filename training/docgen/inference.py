"""Inference with the trained DocGen model (used by evaluation and by the documentation agent backend).

    from training.docgen.inference import DocGenerator
    gen = DocGenerator.load()                  # models/docgen/model.pt + tokenizer.json
    gen.document(source_code)                  # -> {"text", "summary", "args", "returns", "raises", "docstring", ...}
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import torch

from training.docgen import ast_features as A
from training.docgen import metrics as M
from training.docgen.model import Codec, DocTransformer, load_tokenizer
from training.scripts.common import resolve

DEFAULT_DIR = "models/docgen"


class DocGenerator:
    def __init__(self, model: DocTransformer, codec: Codec, use_ast: bool, max_new_tokens: int, device: str,
                 max_ast_words: int | None = None) -> None:
        self.model, self.codec, self.use_ast, self.max_ast_words = model.eval(), codec, use_ast, max_ast_words
        self.max_new_tokens, self.device = max_new_tokens, device

    @classmethod
    def available(cls, model_dir: str | Path = DEFAULT_DIR) -> bool:
        d = resolve(model_dir)
        return (d / "model.pt").exists() and (d / "tokenizer.json").exists()

    @classmethod
    def load(cls, model_dir: str | Path = DEFAULT_DIR, device: str | None = None) -> "DocGenerator":
        d = resolve(model_dir)
        ckpt = torch.load(d / "model.pt", map_location="cpu", weights_only=False)
        device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        model = DocTransformer(**ckpt["model_config"])
        model.load_state_dict(ckpt["model_state"])
        tok = load_tokenizer(d / "tokenizer.json")
        mc = ckpt["model_config"]
        codec = Codec(tok, mc["max_source_tokens"], mc["max_target_tokens"])
        return cls(model.to(device), codec, ckpt.get("use_ast", True), ckpt.get("max_new_tokens", 160), device,
                   ckpt.get("max_ast_words"))

    def prepare_input(self, code: str, kind_hint: str | None = None) -> tuple[str, dict[str, Any]]:
        """Same normalisation as the training data: dedent, strip docstrings, analyse the AST, build the input."""
        code = A.normalize_code(code)
        code = A.strip_docstrings(code)
        meta = A.analyze(code, kind_hint)
        return A.build_input(meta, code, self.use_ast, self.max_ast_words), meta

    def document(self, code: str, kind_hint: str | None = None, beam_size: int = 1) -> dict[str, Any]:
        text_in, meta = self.prepare_input(code, kind_hint)
        src = torch.tensor(self.codec.source([text_in]), device=self.device)
        started = time.perf_counter()
        with torch.no_grad():
            if beam_size > 1:
                ids = self.model.beam(src, self.codec.bos, self.codec.eos, self.max_new_tokens, beam_size)
            else:
                ids = self.model.greedy(src, self.codec.bos, self.codec.eos, self.max_new_tokens)[0]
        text = self.codec.decode(ids)
        sec = M.sections(text)
        return {"text": text, "summary": sec["summary"], "args": sec["Args"], "returns": sec["Returns"],
                "raises": sec["Raises"], "docstring": text, "name": meta["name"], "kind": meta["kind"],
                "signature": meta["signature"], "latency_sec": round(time.perf_counter() - started, 3)}

    def summarize(self, code: str) -> str:
        """One-line description (first sentence of the generated summary)."""
        summary = self.document(code)["summary"]
        return summary.split(". ")[0].rstrip(".") + "." if summary else ""
