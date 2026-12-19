"""DocGen: a documentation generator trained from scratch (no pretrained LLM, no Ollama, no external API).

Pipeline (see documentation/docgen-pipeline.md):

    python -m training.docgen.prepare     # download + normalise + clean + dedup + repo-level split -> JSONL + report
    python -m training.docgen.train       # BPE tokenizer + encoder-decoder Transformer trained from random init
    python -m training.docgen.evaluate    # test-split metrics (loss, BLEU-4, ROUGE-L, structure metrics)

Sources: Python Code Docstring AST Corpus (mandatory), CodeSearchNet-Python, Code2Doc, DistilKaggle (optional).
"""
