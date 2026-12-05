"""Module 8 — Service central d'analyse coordonnant scan, AST, endpoints, écarts, génération et RAG."""

import json
import time
from pathlib import Path
from typing import Any

from app.analyzer.ast_analyzer import analyze_python_file
from app.analyzer.code_extractor import extract_project_code
from app.analyzer.endpoint_detector import (
    _extract_pydantic_models,
    detect_endpoints_in_source,
    detect_project_endpoints,
)
from app.analyzer.file_scanner import scan_project
from app.analyzer.ts_analyzer import analyze_js_ts_file, extract_js_ts_endpoints
from app.detector.diff_detector import detect_discrepancies
from app.generator.architecture_generator import generate_architecture_doc
from app.generator.llm_agent import LLMAgent
from app.generator.markdown_generator import generate_modules_markdown
from app.generator.openapi_generator import export_openapi_formats, generate_openapi_spec
from app.generator.readme_generator import compute_readme_diff, generate_readme
from app.incremental.change_detector import detect_file_changes, detect_git_diff_changes
from app.incremental.file_hasher import compute_project_hashes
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

    def _extract_incremental(
        self,
        project_path: Path,
        proj_out: Path,
        scan_result: dict[str, Any],
        incremental: bool,
        git_base_ref: str | None,
    ) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
        """Exécute l'extraction complète ou incrémentale (git diff / SHA-256) des fichiers modifiés."""
        import ast as _ast

        python_files = scan_result["python_files"]
        js_ts_files = scan_result.get("js_ts_files", [])
        all_source_files = python_files + js_ts_files
        current_hashes = compute_project_hashes(project_path, all_source_files)
        cache_path = proj_out / "incremental_cache.json"

        cache_data: dict[str, Any] = {}
        if incremental and cache_path.is_file():
            try:
                cache_data = json.loads(cache_path.read_text(encoding="utf-8"))
            except Exception:
                cache_data = {}

        if incremental and cache_data.get("modules_by_file"):
            strategy = "sha256"
            changes: dict[str, list[str]] | None = None
            if git_base_ref:
                git_res = detect_git_diff_changes(project_path, base_ref=git_base_ref)
                if git_res is not None:
                    strategy = f"git_diff:{git_base_ref}"
                    changes = {
                        "added": [f for f in git_res["added"] if f in all_source_files],
                        "modified": [f for f in git_res["modified"] if f in all_source_files],
                        "deleted": git_res["deleted"],
                    }
            if changes is None:
                changes = detect_file_changes(cache_data.get("hashes", {}), current_hashes)

            changed_set = set(changes["added"]) | set(changes["modified"])
            deleted_set = set(changes["deleted"])

            modules_by_file: dict[str, dict[str, Any]] = {
                k: v for k, v in cache_data.get("modules_by_file", {}).items() if k not in deleted_set and k in all_source_files
            }
            endpoints_by_file: dict[str, list[dict[str, Any]]] = {
                k: v for k, v in cache_data.get("endpoints_by_file", {}).items() if k not in deleted_set and k in all_source_files
            }
            schemas_by_file: dict[str, dict[str, Any]] = {
                k: v for k, v in cache_data.get("schemas_by_file", {}).items() if k not in deleted_set and k in all_source_files
            }

            # Re-extraire uniquement les fichiers ajoutés ou modifiés
            py_set = set(python_files)
            for rel_file in sorted(changed_set):
                full_file = project_path / rel_file
                if rel_file in py_set:
                    modules_by_file[rel_file] = analyze_python_file(full_file, root_path=project_path)
                    try:
                        src = full_file.read_text(encoding="utf-8-sig")
                        schemas_by_file[rel_file] = _extract_pydantic_models(_ast.parse(src))
                    except Exception:
                        schemas_by_file[rel_file] = {}
                else:
                    modules_by_file[rel_file] = analyze_js_ts_file(full_file, root_path=project_path)
                    schemas_by_file[rel_file] = {}

            all_schemas: dict[str, dict[str, Any]] = {}
            for sdict in schemas_by_file.values():
                all_schemas.update(sdict)
            known_model_names = set(all_schemas.keys())

            for rel_file in sorted(changed_set):
                full_file = project_path / rel_file
                try:
                    src = full_file.read_text(encoding="utf-8-sig")
                except (OSError, UnicodeDecodeError):
                    endpoints_by_file[rel_file] = []
                    continue
                if rel_file in py_set:
                    endpoints_by_file[rel_file] = detect_endpoints_in_source(
                        src, rel_file, pydantic_models=known_model_names
                    )
                else:
                    endpoints_by_file[rel_file] = extract_js_ts_endpoints(src, rel_file)

            ordered_modules = [modules_by_file[f] for f in all_source_files if f in modules_by_file]
            ordered_endpoints = [
                ep for f in all_source_files for ep in endpoints_by_file.get(f, [])
            ]
            all_deps = sorted({d for m in ordered_modules for d in m.get("dependencies", [])})
            extracted_code = {
                "project_name": scan_result["project_name"],
                "modules_analyzed": len(ordered_modules),
                "total_functions": sum(len(m.get("functions", [])) for m in ordered_modules),
                "total_classes": sum(len(m.get("classes", [])) for m in ordered_modules),
                "total_methods": sum(
                    sum(len(c.get("methods", [])) for c in m.get("classes", []))
                    for m in ordered_modules
                ),
                "total_comments": sum(len(m.get("comments", [])) for m in ordered_modules),
                "dependencies": all_deps,
                "modules": ordered_modules,
            }
            endpoints_result = {
                "project_name": scan_result["project_name"],
                "total_endpoints": len(ordered_endpoints),
                "endpoints": ordered_endpoints,
                "schemas": all_schemas,
            }
            inc_meta = {
                "enabled": True,
                "strategy": strategy,
                "added": changes["added"],
                "modified": changes["modified"],
                "deleted": changes["deleted"],
                "reprocessed_files": len(changed_set),
                "reused_files": len(ordered_modules) - len(changed_set),
            }
        else:
            # Analyse complète et sauvegarde initiale du cache incrémental
            git_res = detect_git_diff_changes(project_path, base_ref=git_base_ref) if (incremental and git_base_ref) else None
            extracted_code = extract_project_code(project_path, python_files, js_ts_files=js_ts_files)
            extracted_code["project_name"] = scan_result["project_name"]
            endpoints_result = detect_project_endpoints(project_path, python_files, js_ts_files=js_ts_files)
            endpoints_result["project_name"] = scan_result["project_name"]

            modules_by_file = {m["file_path"]: m for m in extracted_code["modules"]}
            endpoints_by_file = {f: [] for f in all_source_files}
            for ep in endpoints_result["endpoints"]:
                endpoints_by_file.setdefault(ep["file_path"], []).append(ep)
            schemas_by_file = {}
            for rel_file in python_files:
                try:
                    src = (project_path / rel_file).read_text(encoding="utf-8-sig")
                    schemas_by_file[rel_file] = _extract_pydantic_models(_ast.parse(src))
                except Exception:
                    schemas_by_file[rel_file] = {}

            inc_meta = {
                "enabled": incremental,
                "strategy": (f"git_diff:{git_base_ref}" if git_res is not None else "full_initial"),
                "added": git_res["added"] if git_res else all_source_files,
                "modified": git_res["modified"] if git_res else [],
                "deleted": git_res["deleted"] if git_res else [],
                "reprocessed_files": len(all_source_files),
                "reused_files": 0,
            }

        proj_out.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(
            json.dumps(
                {
                    "hashes": current_hashes,
                    "modules_by_file": modules_by_file,
                    "endpoints_by_file": endpoints_by_file,
                    "schemas_by_file": schemas_by_file,
                },
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        return extracted_code, endpoints_result, inc_meta

    def analyze_project(
        self,
        project_id: str,
        incremental: bool = False,
        git_base_ref: str | None = None,
    ) -> dict[str, Any]:
        """Exécute le pipeline complet (ou incrémental) d'analyse et de génération documentaire."""
        if project_id not in self.projects:
            raise KeyError(f"Projet introuvable : {project_id}")

        start_time = time.perf_counter()
        project_record = self.projects[project_id]
        project_path = Path(project_record["project_path"])
        effective_name = project_record.get("project_name") or project_path.name
        proj_out = self.output_dir / project_id

        # 1. Parcours de l'arborescence
        scan_result = scan_project(project_path)
        scan_result["project_name"] = effective_name
        # 2 & 3. Extraction AST / tree-sitter + détection des endpoints (mode complet ou incrémental)
        extracted_code, endpoints_result, inc_meta = self._extract_incremental(
            project_path, proj_out, scan_result, incremental=incremental, git_base_ref=git_base_ref
        )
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
            "incremental": inc_meta,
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
