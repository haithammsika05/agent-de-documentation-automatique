"""Module 8 — Service central d'analyse coordonnant scan, AST, endpoints, écarts, génération et RAG."""

import json
import time
from pathlib import Path
from typing import Any

from app.analyzer.code_extractor import extract_project_code
from app.analyzer.endpoint_detector import detect_project_endpoints
from app.analyzer.file_scanner import scan_project
from app.detector.diff_detector import detect_discrepancies
from app.generator.architecture_generator import generate_architecture_doc
from app.generator.llm_agent import LLMAgent
from app.generator.markdown_generator import generate_modules_markdown
from app.generator.openapi_generator import export_openapi_formats, generate_openapi_spec
from app.generator.readme_generator import compute_readme_diff, generate_readme
from app.rag.retriever import ProjectRAG


class AnalysisService:
    """Orchestre l'analyse complète d'un projet et conserve l'état en mémoire + sur disque."""

    def __init__(self, output_base_dir: Path | None = None) -> None:
        self.base_dir = Path(__file__).resolve().parents[2]
        self.output_dir = output_base_dir or (self.base_dir / "output")
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.projects: dict[str, dict[str, Any]] = {}
        self.rags: dict[str, ProjectRAG] = {}
        self._load_persisted_projects()

    def _save_metadata(self, project_id: str, record: dict[str, Any]) -> None:
        """Persiste les métadonnées du projet sur disque (hors contenu volumineux)."""
        proj_out = self.output_dir / project_id
        proj_out.mkdir(parents=True, exist_ok=True)
        meta = {k: v for k, v in record.items() if k not in {"documentation_content", "discrepancies"}}
        (proj_out / "metadata.json").write_text(
            json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    def _load_persisted_projects(self) -> None:
        """Recharge les projets déjà analysés/importés depuis `output/*/metadata.json`."""
        for entry in sorted(self.output_dir.iterdir()):
            if not entry.is_dir() or entry.name.startswith("_"):
                continue
            meta_file = entry / "metadata.json"
            if not meta_file.is_file():
                continue
            try:
                record = json.loads(meta_file.read_text(encoding="utf-8"))
            except Exception:
                continue
            pid = str(record.get("project_id") or entry.name)

            doc_files = {
                "readme": entry / "README.md",
                "modules": entry / "modules.md",
                "openapi_yaml": entry / "openapi.yaml",
                "openapi_json": entry / "openapi.json",
                "architecture": entry / "architecture.md",
            }
            if all(p.is_file() for p in doc_files.values()):
                doc_content = {
                    k: p.read_text(encoding="utf-8") for k, p in doc_files.items()
                }
                before_file = entry / "README.before.md"
                diff_file = entry / "README.diff"
                doc_content["readme_before"] = (
                    before_file.read_text(encoding="utf-8") if before_file.is_file() else ""
                )
                doc_content["readme_diff"] = (
                    diff_file.read_text(encoding="utf-8") if diff_file.is_file() else ""
                )
                record["documentation_content"] = doc_content
            disc_file = entry / "discrepancies.json"
            if disc_file.is_file():
                try:
                    record["discrepancies"] = json.loads(disc_file.read_text(encoding="utf-8"))
                except Exception:
                    record["discrepancies"] = []
            self.projects[pid] = record

    def register_project(
        self,
        project_id: str,
        project_path: Path,
        source_type: str,
        project_name: str | None = None,
    ) -> dict[str, Any]:
        """Enregistre un projet importé avant son analyse."""
        record = {
            "project_id": project_id,
            "project_name": project_name or project_path.name,
            "project_path": str(project_path),
            "source_type": source_type,
            "status": "imported",
        }
        self.projects[project_id] = record
        self._save_metadata(project_id, record)
        return record

    def analyze_project(self, project_id: str) -> dict[str, Any]:
        """Exécute le pipeline complet d'analyse et de génération documentaire."""
        if project_id not in self.projects:
            raise KeyError(f"Projet introuvable : {project_id}")

        start_time = time.perf_counter()
        project_record = self.projects[project_id]
        project_path = Path(project_record["project_path"])
        effective_name = project_record.get("project_name") or project_path.name

        # 1. Parcours de l'arborescence
        scan_result = scan_project(project_path)
        scan_result["project_name"] = effective_name
        js_ts_files = scan_result.get("js_ts_files", [])
        # 2. Extraction AST (Python + JS/TS via tree-sitter)
        extracted_code = extract_project_code(
            project_path,
            scan_result["python_files"],
            js_ts_files=js_ts_files,
        )
        extracted_code["project_name"] = effective_name
        # 3. Détection des endpoints
        endpoints_result = detect_project_endpoints(
            project_path,
            scan_result["python_files"],
            js_ts_files=js_ts_files,
        )
        endpoints_result["project_name"] = effective_name
        # 4. Détection des écarts et génération des documents
        agent = LLMAgent()
        discrepancies = detect_discrepancies(project_path, extracted_code, endpoints_result, agent=agent)
        readme_before_path = project_path / "README.md"
        readme_before = (
            readme_before_path.read_text(encoding="utf-8", errors="ignore")
            if readme_before_path.is_file()
            else ""
        )
        modules_md = generate_modules_markdown(extracted_code, agent=agent)
        readme_md = generate_readme(
            scan_result,
            extracted_code,
            endpoints_result,
            existing_readme=readme_before or None,
            agent=agent,
        )
        readme_diff = compute_readme_diff(readme_before, readme_md)
        openapi_spec = generate_openapi_spec(effective_name, endpoints_result, agent=agent)
        openapi_json, openapi_yaml = export_openapi_formats(openapi_spec)
        architecture_md = generate_architecture_doc(scan_result, extracted_code, endpoints_result)

        # 6. Sauvegarde des sorties sur disque
        proj_out = self.output_dir / project_id
        proj_out.mkdir(parents=True, exist_ok=True)
        (proj_out / "README.md").write_text(readme_md, encoding="utf-8")
        (proj_out / "README.before.md").write_text(readme_before, encoding="utf-8")
        (proj_out / "README.diff").write_text(readme_diff, encoding="utf-8")
        (proj_out / "modules.md").write_text(modules_md, encoding="utf-8")
        (proj_out / "openapi.json").write_text(openapi_json, encoding="utf-8")
        (proj_out / "openapi.yaml").write_text(openapi_yaml, encoding="utf-8")
        (proj_out / "architecture.md").write_text(architecture_md, encoding="utf-8")
        (proj_out / "discrepancies.json").write_text(
            json.dumps(discrepancies, indent=2, ensure_ascii=False), encoding="utf-8"
        )

        # 7. Indexation RAG
        rag = ProjectRAG()
        rag.index_project(project_path, scan_result["files"])
        self.rags[project_id] = rag

        duration_sec = round(time.perf_counter() - start_time, 4)

        result = {
            "project_id": project_id,
            "project_name": effective_name,
            "status": "completed",
            "processing_time_sec": duration_sec,
            "statistics": {
                "files_analyzed": scan_result["python_files_count"] + scan_result.get("js_ts_files_count", 0),
                "functions": extracted_code["total_functions"],
                "classes": extracted_code["total_classes"],
                "endpoints": endpoints_result["total_endpoints"],
            },
            "documentation": {
                "readme": "README.md",
                "modules": "modules.md",
                "openapi": "openapi.yaml",
                "architecture": "architecture.md",
            },
            "documentation_content": {
                "readme": readme_md,
                "readme_before": readme_before,
                "readme_diff": readme_diff,
                "modules": modules_md,
                "openapi_yaml": openapi_yaml,
                "openapi_json": openapi_json,
                "architecture": architecture_md,
            },
            "discrepancies": discrepancies,
        }
        self.projects[project_id].update(result)
        self._save_metadata(project_id, self.projects[project_id])
        return result

    def ask_project(self, project_id: str, question: str) -> dict[str, Any]:
        """Pose une question sur le projet via le système RAG (réindexe au besoin après redémarrage)."""
        if project_id not in self.rags:
            proj = self.projects.get(project_id)
            if not proj or proj.get("status") != "completed":
                raise KeyError(f"Le projet `{project_id}` n'a pas encore été analysé.")
            project_path = Path(proj["project_path"])
            if not project_path.is_dir():
                raise KeyError(f"Les sources du projet `{project_id}` ne sont plus accessibles.")
            scan_result = scan_project(project_path)
            rag = ProjectRAG()
            rag.index_project(project_path, scan_result["files"])
            self.rags[project_id] = rag
        return self.rags[project_id].ask(question, agent=LLMAgent())
