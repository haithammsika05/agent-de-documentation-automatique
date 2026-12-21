"""Tokenizer + encoder-decoder Transformer, both trained from scratch on the DocGen corpus.

Nothing here loads pretrained weights: the BPE vocabulary is learned on the training split only and the
Transformer starts from random initialisation.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Callable, Iterable

import torch
from torch import nn

PAD, BOS, EOS, UNK = "<pad>", "<s>", "</s>", "<unk>"
MARKERS = ["<kind>", "<sig>", "<params>", "<returns>", "<raises>", "<ast>", "<code>"]
SPECIAL = [PAD, BOS, EOS, UNK, *MARKERS]


# --------------------------------------------------------------------------- tokenizer

def train_tokenizer(texts: Iterable[str], vocab_size: int, min_frequency: int, path: Path):
    """Byte-level BPE (lossless for code: indentation and newlines survive the round trip)."""
    from tokenizers import Tokenizer, decoders, models, pre_tokenizers, trainers

    tok = Tokenizer(models.BPE(unk_token=UNK))
    tok.pre_tokenizer = pre_tokenizers.ByteLevel(add_prefix_space=False)
    tok.decoder = decoders.ByteLevel()
    trainer = trainers.BpeTrainer(vocab_size=vocab_size, min_frequency=min_frequency, special_tokens=SPECIAL,
                                  initial_alphabet=pre_tokenizers.ByteLevel.alphabet(), show_progress=False)
    tok.train_from_iterator(texts, trainer=trainer)
    path.parent.mkdir(parents=True, exist_ok=True)
    tok.save(str(path))
    return tok


def load_tokenizer(path: Path):
    from tokenizers import Tokenizer

    return Tokenizer.from_file(str(path))


class Codec:
    """Encodes (input, target) pairs to id lists with the length limits of the model."""

    def __init__(self, tokenizer, max_source_tokens: int, max_target_tokens: int) -> None:
        self.tok = tokenizer
        self.max_src = max_source_tokens
        self.max_tgt = max_target_tokens
        self.pad = tokenizer.token_to_id(PAD)
        self.bos = tokenizer.token_to_id(BOS)
        self.eos = tokenizer.token_to_id(EOS)

    def source(self, texts: list[str]) -> list[list[int]]:
        return [e.ids[: self.max_src - 1] + [self.eos] for e in self.tok.encode_batch(texts)]

    def target(self, texts: list[str]) -> list[list[int]]:
        return [[self.bos] + e.ids[: self.max_tgt - 2] + [self.eos] for e in self.tok.encode_batch(texts)]

    def decode(self, ids: list[int]) -> str:
        out = []
        for i in ids:
            if i == self.eos:
                break
            if i not in (self.bos, self.pad):
                out.append(i)
        return self.tok.decode(out, skip_special_tokens=True).strip()


def repetition_guard(tokenizer, ngram: int = 3) -> Callable[[list[int]], set[int]]:
    """Decoding constraint against degenerate loops ("an an an an"): returns the tokens that must not come next.

    Within the current line, a token may not directly follow itself and no ``ngram`` may occur twice.  The scope is
    the line, not the whole text, because every item of an Args section legitimately starts with the same tokens."""
    breaks = {i for t, i in tokenizer.get_vocab().items() if "\u010a" in t}  # byte-level symbol of "\n"

    def banned(seq: list[int]) -> set[int]:
        start = next((k + 1 for k in range(len(seq) - 1, -1, -1) if seq[k] in breaks), 0)
        line = seq[start:]
        out = {line[-1]} if line else set()
        if ngram > 1 and len(line) >= ngram:
            prefix = line[-(ngram - 1):]
            out |= {line[i + ngram - 1] for i in range(len(line) - ngram + 1) if line[i:i + ngram - 1] == prefix}
        return out

    return banned


def pad_batch(seqs: list[list[int]], pad: int) -> torch.Tensor:
    n = max(len(s) for s in seqs)
    return torch.tensor([s + [pad] * (n - len(s)) for s in seqs], dtype=torch.long)


# --------------------------------------------------------------------------- model

class DocTransformer(nn.Module):
    """Pre-LayerNorm encoder-decoder Transformer with learned positions and tied input/output embeddings."""

    def __init__(self, vocab_size: int, pad_id: int, d_model: int = 256, nhead: int = 4, encoder_layers: int = 4,
                 decoder_layers: int = 4, dim_feedforward: int = 1024, dropout: float = 0.1,
                 max_source_tokens: int = 384, max_target_tokens: int = 160) -> None:
        super().__init__()
        self.config = {k: v for k, v in locals().items() if k not in ("self", "__class__")}
        self.pad_id = pad_id
        self.scale = math.sqrt(d_model)
        self.embed = nn.Embedding(vocab_size, d_model, padding_idx=pad_id)
        self.src_pos = nn.Embedding(max_source_tokens, d_model)
        self.tgt_pos = nn.Embedding(max_target_tokens, d_model)
        self.drop = nn.Dropout(dropout)
        self.transformer = nn.Transformer(d_model, nhead, encoder_layers, decoder_layers, dim_feedforward, dropout,
                                          batch_first=True, norm_first=True)
        self.out = nn.Linear(d_model, vocab_size, bias=False)
        self.out.weight = self.embed.weight
        nn.init.normal_(self.embed.weight, std=d_model ** -0.5)
        with torch.no_grad():
            self.embed.weight[pad_id].zero_()

    def encode(self, src: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        mask = src.eq(self.pad_id)
        pos = torch.arange(src.size(1), device=src.device)
        x = self.drop(self.embed(src) * self.scale + self.src_pos(pos))
        return self.transformer.encoder(x, src_key_padding_mask=mask), mask

    def decode(self, tgt: torch.Tensor, memory: torch.Tensor, src_mask: torch.Tensor,
               last_only: bool = False) -> torch.Tensor:
        """Logits for every target position, or only for the last one (``last_only``, used while decoding)."""
        n = tgt.size(1)
        pos = torch.arange(n, device=tgt.device)
        y = self.drop(self.embed(tgt) * self.scale + self.tgt_pos(pos))
        causal = torch.ones(n, n, dtype=torch.bool, device=tgt.device).triu(1)
        h = self.transformer.decoder(y, memory, tgt_mask=causal, tgt_is_causal=True,
                                     tgt_key_padding_mask=tgt.eq(self.pad_id), memory_key_padding_mask=src_mask)
        return self.out(h[:, -1] if last_only else h)

    def forward(self, src: torch.Tensor, tgt_in: torch.Tensor) -> torch.Tensor:
        memory, mask = self.encode(src)
        return self.decode(tgt_in, memory, mask)

    @torch.no_grad()
    def greedy(self, src: torch.Tensor, bos: int, eos: int, max_len: int,
               guard: Callable[[list[int]], set[int]] | None = None) -> list[list[int]]:
        memory, mask = self.encode(src)
        ys = torch.full((src.size(0), 1), bos, dtype=torch.long, device=src.device)
        done = torch.zeros(src.size(0), dtype=torch.bool, device=src.device)
        for _ in range(min(max_len, self.tgt_pos.num_embeddings) - 1):
            logits = self.decode(ys, memory, mask, last_only=True)
            if guard is not None:
                for row, seq in enumerate(ys.tolist()):
                    if not done[row]:
                        logits[row, list(guard(seq[1:]))] = float("-inf")
            nxt = logits.argmax(-1).masked_fill(done, self.pad_id)
            ys = torch.cat([ys, nxt[:, None]], 1)
            done |= nxt.eq(eos)
            if bool(done.all()):
                break
        return [row[1:].tolist() for row in ys]

    @torch.no_grad()
    def beam(self, src: torch.Tensor, bos: int, eos: int, max_len: int, beam_size: int = 4,
             length_penalty: float = 1.0, no_repeat_ngram: int = 3,
             guard: Callable[[list[int]], set[int]] | None = None) -> list[int]:
        """Beam search for ONE source sequence (src shape [1, n]).  ``guard`` replaces ``no_repeat_ngram``."""
        memory, mask = self.encode(src)
        beams: list[tuple[float, list[int]]] = [(0.0, [bos])]
        finished: list[tuple[float, list[int]]] = []
        for _ in range(min(max_len, self.tgt_pos.num_embeddings) - 1):
            ys = torch.tensor([b[1] for b in beams], device=src.device)
            logp = self.decode(ys, memory.expand(len(beams), -1, -1), mask.expand(len(beams), -1),
                               last_only=True).log_softmax(-1)
            cands = []
            for (score, seq), lp in zip(beams, logp):
                if guard is not None:
                    lp = lp.clone()
                    lp[list(guard(seq[1:]))] = -1e9
                elif no_repeat_ngram and len(seq) >= no_repeat_ngram:
                    prefix = tuple(seq[-(no_repeat_ngram - 1):])
                    banned = {seq[i + no_repeat_ngram - 1] for i in range(len(seq) - no_repeat_ngram + 1)
                              if tuple(seq[i:i + no_repeat_ngram - 1]) == prefix}
                    if banned:
                        lp = lp.clone()
                        lp[list(banned)] = -1e9
                top = lp.topk(beam_size)
                cands.extend((score + float(v), seq + [int(i)]) for v, i in zip(top.values, top.indices))
            cands.sort(key=lambda c: -c[0])
            beams = []
            for rank, (score, seq) in enumerate(cands):
                if seq[-1] == eos:
                    if rank < beam_size:  # a finished hypothesis must rank among the top-k candidates
                        finished.append((score, seq))
                else:
                    beams.append((score, seq))
                if len(beams) == beam_size:
                    break
            if not beams:
                break
            if len(finished) >= beam_size:
                norm = sorted((s / len(q) ** length_penalty for s, q in finished), reverse=True)[:beam_size]
                if max(s for s, _ in beams) / len(beams[0][1]) ** length_penalty < norm[-1]:
                    break
        pool = finished or beams
        best = max(pool, key=lambda c: c[0] / (len(c[1]) ** length_penalty))
        return best[1][1:]


def count_parameters(model: nn.Module) -> int:
    return sum(p.numel() for p in model.parameters() if p.requires_grad)
