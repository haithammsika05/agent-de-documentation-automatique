"""Module 7 — Système RAG léger pour répondre aux questions sur un projet analysé."""

import re
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from app.generator.llm_agent import LLMAgent


class ProjectRAG:
    """Indexe les fichiers pertinents d'un projet par passages avec numéros de lignes."""

    def __init__(self) -> None:
        self.chunks: list[dict[str, Any]] = []

    def index_project(self, project_path: str | Path, files: list[dict[str, Any]], chunk_size: int = 25) -> int:
        """Découpe les fichiers pertinents en passages indexables (en excluant secrets et binaires)."""
        root = Path(project_path).expanduser().resolve()
        self.chunks = []

        for file_meta in files:
            if not file_meta.get("is_relevant", False):
                continue
            rel_path = file_meta["path"]
            if ".env" in rel_path or rel_path.endswith((".key", ".pem")):
                continue

            full_path = root / rel_path
            try:
                lines = full_path.read_text(encoding="utf-8", errors="ignore").splitlines()
            except OSError:
                continue

            for start in range(0, len(lines), chunk_size):
                end = min(start + chunk_size, len(lines))
                content = "\n".join(lines[start:end]).strip()
                if not content:
                    continue
                self.chunks.append(
                    {
                        "file_path": rel_path,
                        "start_line": start + 1,
                        "end_line": end,
                        "content": content,
                        "tokens": set(re.findall(r"[a-zA-Z0-9_]{2,}", content.lower())),
                    }
                )
        return len(self.chunks)

    def ask(
        self,
        question: str,
        top_k: int = 3,
        agent: "LLMAgent | None" = None,
    ) -> dict[str, Any]:
        """Recherche les passages pertinents et retourne une réponse sourcée sans rien inventer."""
        if not self.chunks:
            return {
                "answer": "Aucun passage indexé pour ce projet.",
                "sources": [],
            }

        q_tokens = set(re.findall(r"[a-zA-Z0-9_]{2,}", question.lower()))
        if not q_tokens:
            return {
                "answer": "Question trop courte ou sans mots-clés exploitables.",
                "sources": [],
            }

        scored: list[tuple[int, dict[str, Any]]] = []
        for chunk in self.chunks:
            overlap = len(q_tokens & chunk["tokens"])
            if overlap > 0:
                scored.append((overlap, chunk))

        scored.sort(key=lambda item: item[0], reverse=True)
        top_chunks = [item[1] for item in scored[:top_k]]

        if not top_chunks:
            return {
                "answer": "Aucune information pertinente trouvée dans les fichiers analysés du projet.",
                "sources": [],
            }

        sources = [
            {
                "file_path": c["file_path"],
                "start_line": c["start_line"],
                "end_line": c["end_line"],
                "excerpt": c["content"][:300],
            }
            for c in top_chunks
        ]

        summary_lines = [
            f"- `{s['file_path']}` (lignes {s['start_line']}–{s['end_line']})"
            for s in sources
        ]
        fallback_answer = "Éléments trouvés dans le code source du projet :\n" + "\n".join(summary_lines)

        if agent is not None and agent.is_llm_enabled():
            context_blocks = "\n\n".join(
                f"Source [{c['file_path']}:{c['start_line']}-{c['end_line']}]:\n{c['content'][:800]}"
                for c in top_chunks
            )
            prompt = (
                f"Question : {question}\n\n"
                "Réponds de façon concise en français UNIQUEMENT à partir des extraits suivants, "
                "et cite obligatoirement les fichiers et lignes au format [fichier:debut-fin] :\n\n"
                f"{context_blocks}"
            )
            llm_reply = agent.generate_text(prompt)
            if llm_reply and any(c["file_path"] in llm_reply for c in top_chunks):
                return {"answer": llm_reply, "sources": sources}

        return {"answer": fallback_answer, "sources": sources}
