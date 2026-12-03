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
from app.generator.readme_generator import generate_readme
from app.rag.retriever import ProjectRAG


class AnalysisService:
    """Orchestre l'analyse complète d'un projet et conserve l'état en mémoire + sur disque."""

    def __init__(self, output_base_dir: Path | None = None) -> None:
        self.base_dir = Path(__file__).resolve().parents[2]
        self.output_dir = output_base_dir or (self.base_dir / "output")
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.projects: dict[str, dict[str, Any]] = {}
        self.rags: dict[str, ProjectRAG] = {}

    def register_project(self, project_id: str, project_path: Path, source_type: str) -> dict[str, Any]:
        """Enregistre un projet importé avant son analyse."""
        record = {
            "project_id": project_id,
            "project_name": project_path.name,
            "project_path": str(project_path),
            "source_type": source_type,
            "status": "imported",
        }
        self.projects[project_id] = record
        return record

    def analyze_project(self, project_id: str) -> dict[str, Any]:
        """Exécute le pipeline complet d'analyse et de génération documentaire."""
        if project_id not in self.projects:
            raise KeyError(f"Projet introuvable : {project_id}")

        start_time = time.perf_counter()
        project_record = self.projects[project_id]
        project_path = Path(project_record["project_path"])

        # 1. Parcours de l'arborescence
        scan_result = scan_project(project_path)
        # 2. Extraction AST
        extracted_code = extract_project_code(project_path, scan_result["python_files"])
        # 3. Détection des endpoints
        endpoints_result = detect_project_endpoints(project_path, scan_result["python_files"])
        # 4. Détection des écarts
        discrepancies = detect_discrepancies(project_path, extracted_code, endpoints_result)
        # 5. Génération des documents
        agent = LLMAgent()
        modules_md = generate_modules_markdown(extracted_code, agent=agent)
        readme_md = generate_readme(scan_result, extracted_code, endpoints_result)
        openapi_spec = generate_openapi_spec(scan_result["project_name"], endpoints_result)
        openapi_json, openapi_yaml = export_openapi_formats(openapi_spec)
        architecture_md = generate_architecture_doc(scan_result, extracted_code, endpoints_result)

        # 6. Sauvegarde des sorties sur disque
        proj_out = self.output_dir / project_id
        proj_out.mkdir(parents=True, exist_ok=True)
        (proj_out / "README.md").write_text(readme_md, encoding="utf-8")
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
            "project_name": scan_result["project_name"],
            "status": "completed",
            "processing_time_sec": duration_sec,
            "statistics": {
                "files_analyzed": scan_result["python_files_count"],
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
                "modules": modules_md,
                "openapi_yaml": openapi_yaml,
                "openapi_json": openapi_json,
                "architecture": architecture_md,
            },
            "discrepancies": discrepancies,
        }
        self.projects[project_id].update(result)
        return result

    def ask_project(self, project_id: str, question: str) -> dict[str, Any]:
        """Pose une question sur le projet via le système RAG."""
        if project_id not in self.rags:
            raise KeyError(f"Le projet `{project_id}` n'a pas encore été analysé.")
        return self.rags[project_id].ask(question)
