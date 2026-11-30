
import ast
from pathlib import Path

IGNORED_DIRS = {
    ".git", ".venv", "venv", "__pycache__",
    "node_modules", "dist", "build", ".idea"
}

MAX_FILES = 500
MAX_FILE_SIZE = 1_000_000


class ProjectAnalyzer(ast.NodeVisitor):
    def __init__(self):
        self.functions = []
        self.classes = []
        self.imports = []
        self.class_stack = []
        self.function_depth = 0

    def visit_FunctionDef(self, node):
        self._analyze_function(node, is_async=False)

    def visit_AsyncFunctionDef(self, node):
        self._analyze_function(node, is_async=True)

    def _analyze_function(self, node, is_async):
        parameters = [
            arg.arg for arg in node.args.args
        ]

        details = {
            "name": node.name,
            "line": node.lineno,
            "parameters": parameters,
            "docstring": ast.get_docstring(node),
            "is_async": is_async
        }

        if self.class_stack and self.function_depth == 0:
            self.classes[-1]["methods"].append(details)
        elif not self.class_stack and self.function_depth == 0:
            self.functions.append(details)

        self.function_depth += 1
        self.generic_visit(node)
        self.function_depth -= 1

    def visit_ClassDef(self, node):
        details = {
            "name": node.name,
            "line": node.lineno,
            "docstring": ast.get_docstring(node),
            "methods": []
        }

        self.classes.append(details)
        self.class_stack.append(node.name)

        self.generic_visit(node)

        self.class_stack.pop()

    def visit_Import(self, node):
        for alias in node.names:
            self.imports.append(alias.name)

    def visit_ImportFrom(self, node):
        self.imports.append(node.module or "")


def analyze_python_file(file_path: Path) -> dict:
    try:
        source = file_path.read_text(encoding="utf-8-sig")
        tree = ast.parse(source)

        analyzer = ProjectAnalyzer()
        analyzer.visit(tree)

        return {
            "file": str(file_path),
            "status": "success",
            "lines": len(source.splitlines()),
            "module_docstring": ast.get_docstring(tree),
            "functions": analyzer.functions,
            "classes": analyzer.classes,
            "imports": sorted(set(analyzer.imports))
        }

    except (SyntaxError, UnicodeDecodeError, OSError) as error:
        return {
            "file": str(file_path),
            "status": "error",
            "error": str(error)
        }


def analyze_project(project_path: str) -> dict:
    root = Path(project_path).expanduser().resolve()

    if not root.exists() or not root.is_dir():
        raise ValueError("Le dossier du projet est introuvable.")

    files = []

    for file_path in root.rglob("*.py"):
        relative = file_path.relative_to(root)

        if any(part in IGNORED_DIRS for part in relative.parts):
            continue

        if len(files) >= MAX_FILES:
            break

        try:
            if file_path.stat().st_size > MAX_FILE_SIZE:
                continue
        except OSError:
            continue

        files.append(analyze_python_file(file_path))

    successful = sum(
        item["status"] == "success" for item in files
    )

    all_functions = sum(
        len(item.get("functions", []))
        for item in files
    )

    all_classes = sum(
        len(item.get("classes", []))
        for item in files
    )

    return {
        "project_name": root.name,
        "project_path": str(root),
        "total_files": len(files),
        "successful_files": successful,
        "error_files": len(files) - successful,
        "total_functions": all_functions,
        "total_classes": all_classes,
        "files": files
    }

