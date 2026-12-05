"""Interface en ligne de commande (CLI) AutoDoc AI avec support du mode incrémental git diff."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from app.services.analysis_service import AnalysisService


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="autodoc",
        description="AutoDoc AI — Analyse statique et documentation automatique (CLI & mode incrémental).",
    )
    source_grp = parser.add_mutually_exclusive_group(required=False)
    source_grp.add_argument("--path", type=Path, default=Path("."), help="Chemin du projet local à analyser.")
    source_grp.add_argument("--github", type=str, default=None, help="URL publique GitHub (https://github.com/owner/repo).")
    parser.add_argument("--output", type=Path, default=None, help="Dossier où copier la documentation générée.")
    parser.add_argument("--state-dir", type=Path, default=None, help="Dossier de cache/état pour le mode incrémental.")
    parser.add_argument("--incremental", action="store_true", help="Active le mode incrémental (ne retraite que les fichiers modifiés).")
    parser.add_argument("--base-ref", type=str, default="HEAD~1", help="Référence Git pour `git diff` (défaut: HEAD~1, ou WORKING).")
    parser.add_argument("--write-readme", action="store_true", help="Met à jour le fichier README.md du projet analysé.")
    parser.add_argument("--provider", type=str, default=None, help="Fournisseur LLM (ollama, openai, none).")
    parser.add_argument("--model", type=str, default=None, help="Nom du modèle LLM (ex. qwen2.5-coder:7b).")
    parser.add_argument(
        "--fail-on-discrepancy",
        action="store_true",
        help="Retourne le code de sortie 2 si des écarts missing/obsolete/incorrect sont détectés.",
    )
    return parser


def run_cli(args: argparse.Namespace) -> tuple[int, dict[str, Any]]:
    """Exécute le pipeline d'analyse CLI et retourne `(exit_code, summary)`."""
    if args.provider:
        os.environ["LLM_PROVIDER"] = args.provider
    if args.model:
        os.environ["LLM_MODEL"] = args.model

    temp_clone_dir: Path | None = None
    try:
        if args.github:
            temp_clone_dir = Path(tempfile.mkdtemp(prefix="autodoc_cli_"))
            subprocess.run(
                ["git", "clone", "--depth", "1", "--", args.github, str(temp_clone_dir)],
                check=True,
                capture_output=True,
                text=True,
                timeout=90,
            )
            project_path = temp_clone_dir
            project_name = args.github.rstrip("/").removesuffix(".git").split("/")[-1]
            source_type = "github"
        else:
            project_path = args.path.expanduser().resolve()
            if not project_path.is_dir():
                raise FileNotFoundError(f"Dossier introuvable : {project_path}")
            project_name = project_path.name
            source_type = "local"

        project_id = hashlib.sha256(str(project_path).encode("utf-8")).hexdigest()[:8]
        service = AnalysisService(output_base_dir=args.state_dir)
        service.register_project(project_id, project_path, source_type, project_name=project_name)
        result = service.analyze_project(
            project_id,
            incremental=args.incremental,
            git_base_ref=args.base_ref if args.incremental else None,
        )

        content = result["documentation_content"]
        if args.output:
            out_dir = args.output.expanduser().resolve()
            out_dir.mkdir(parents=True, exist_ok=True)
            (out_dir / "README.md").write_text(content["readme"], encoding="utf-8")
            (out_dir / "modules.md").write_text(content["modules"], encoding="utf-8")
            (out_dir / "openapi.yaml").write_text(content["openapi_yaml"], encoding="utf-8")
            (out_dir / "openapi.json").write_text(content["openapi_json"], encoding="utf-8")
            (out_dir / "architecture.md").write_text(content["architecture"], encoding="utf-8")
            (out_dir / "discrepancies.json").write_text(
                json.dumps(result["discrepancies"], indent=2, ensure_ascii=False),
                encoding="utf-8",
            )

        if args.write_readme and not args.github:
            (project_path / "README.md").write_text(content["readme"], encoding="utf-8")

        non_coherent = [
            d for d in result["discrepancies"] if d.get("type") in {"missing", "obsolete", "incorrect"}
        ]
        summary = {
            "project_id": project_id,
            "project_name": result["project_name"],
            "status": result["status"],
            "statistics": result["statistics"],
            "incremental": result.get("incremental"),
            "discrepancies_total": len(result["discrepancies"]),
            "discrepancies_actionable": len(non_coherent),
            "output_dir": str(args.output.resolve()) if args.output else str(service.output_dir / project_id),
        }
        exit_code = 2 if (args.fail_on_discrepancy and non_coherent) else 0
        return exit_code, summary
    finally:
        if temp_clone_dir and temp_clone_dir.exists():
            shutil.rmtree(temp_clone_dir, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    exit_code, summary = run_cli(args)
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
