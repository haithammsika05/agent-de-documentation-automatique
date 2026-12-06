"""APIAnalyzer: static detection of REST endpoints for FastAPI, Flask, Django/DRF, Express and Spring Boot.

Only information visible in the source is reported. Unknown facts stay unknown (e.g. a Django view
without method restriction gets method ``ANY`` instead of an invented verb).
"""

from __future__ import annotations

import ast
import re
from http import HTTPStatus

from app.analyzers.base import Endpoint, ModuleInfo, Param, Response
from app.analyzers.python_analyzer import _unparse

HTTP_VERBS = {"get", "post", "put", "patch", "delete", "head", "options"}
PRIMITIVES = {
    "int", "float", "str", "bool", "bytes", "None", "Any", "dict", "list", "date", "datetime", "UUID", "Decimal",
    "Optional[int]", "Optional[str]", "Optional[float]", "Optional[bool]", "int | None", "str | None",
    "float | None", "bool | None", "list[str]", "list[int]", "List[str]", "List[int]",
}
SKIP_PARAM_TYPES = {"Request", "Response", "BackgroundTasks", "Session", "AsyncSession", "WebSocket", "HttpRequest"}
FLASK_CONVERTERS = {"int": "integer", "float": "number", "string": "string", "path": "string", "uuid": "string"}


def reason(status: str | int) -> str:
    try:
        return HTTPStatus(int(status)).phrase
    except (ValueError, TypeError):
        return "Response"


def status_from_expr(text: str | None) -> str | None:
    if not text:
        return None
    m = re.search(r"(\d{3})", text)
    if m:
        return m.group(1)
    m = re.search(r"HTTP_(\d{3})", text)
    return m.group(1) if m else None


def _add_response(responses: list[Response], status: str | None, description: str | None = None, schema: str | None = None) -> None:
    if not status:
        return
    for r in responses:
        if r.status == status:
            if schema and not r.schema:
                r.schema = schema
            return
    responses.append(Response(status=status, description=description or reason(status), schema=schema))


def _sort(responses: list[Response]) -> list[Response]:
    return sorted(responses, key=lambda r: r.status)


# ------------------------------------------------------------------ Python (FastAPI / Flask / Django)

def _str_const(node: ast.AST | None) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def _kw(call: ast.Call, name: str) -> ast.expr | None:
    for k in call.keywords:
        if k.arg == name:
            return k.value
    return None


def _scan_python_body(fn: ast.AST) -> tuple[list[tuple[str, str | None]], list[str], list[str], bool]:
    """Return (status, detail) pairs raised/returned, request.args keys, json keys, uses_json_body."""
    statuses: list[tuple[str, str | None]] = []
    query_keys: list[str] = []
    json_keys: list[str] = []
    uses_json = False
    for node in ast.walk(fn):
        if isinstance(node, ast.Call):
            fname = _unparse(node.func) or ""
            short = fname.split(".")[-1]
            if short == "HTTPException":
                code = _kw(node, "status_code") or (node.args[0] if node.args else None)
                detail = _kw(node, "detail") or (node.args[1] if len(node.args) > 1 else None)
                statuses.append((status_from_expr(_unparse(code)) or "", _str_const(detail)))
            elif short == "abort" and node.args:
                statuses.append((status_from_expr(_unparse(node.args[0])) or "", _str_const(_kw(node, "description"))))
            elif short == "get_object_or_404":
                statuses.append(("404", None))
            elif short in {"Response", "JsonResponse", "JSONResponse"}:
                st = _kw(node, "status") or _kw(node, "status_code")
                if st is not None:
                    statuses.append((status_from_expr(_unparse(st)) or "", None))
            elif fname in {"request.args.get", "request.args.getlist", "request.GET.get", "request.query_params.get"} and node.args:
                key = _str_const(node.args[0])
                if key and key not in query_keys:
                    query_keys.append(key)
            elif fname in {"request.get_json", "request.json.get"}:
                uses_json = True
            if fname.endswith(".get") and isinstance(node.func, ast.Attribute) and _unparse(node.func.value) in {"data", "payload", "body", "request.json", "request.data"} and node.args:
                key = _str_const(node.args[0])
                if key and key not in json_keys:
                    json_keys.append(key)
        elif isinstance(node, ast.Raise) and node.exc is not None:
            name = (_unparse(node.exc.func if isinstance(node.exc, ast.Call) else node.exc) or "").split(".")[-1]
            if name in {"Http404", "NotFound"}:
                statuses.append(("404", None))
            elif name in {"PermissionDenied"}:
                statuses.append(("403", None))
        elif isinstance(node, ast.Return) and isinstance(node.value, ast.Tuple) and len(node.value.elts) >= 2:
            code = node.value.elts[1]
            if isinstance(code, ast.Constant) and isinstance(code.value, int):
                statuses.append((str(code.value), None))
        elif isinstance(node, ast.Subscript):
            base = _unparse(node.value)
            key = _str_const(node.slice)
            if base in {"request.args", "request.GET"} and key and key not in query_keys:
                query_keys.append(key)
            if base in {"data", "payload", "body", "request.json", "request.data"} and key and key not in json_keys:
                json_keys.append(key)
        elif isinstance(node, ast.Attribute) and _unparse(node) in {"request.json", "request.data"}:
            uses_json = True
    return [(s, d) for s, d in statuses if s], query_keys, json_keys, uses_json


def _is_method_test(test: ast.expr) -> str | None:
    if isinstance(test, ast.Compare) and _unparse(test.left) == "request.method" and test.comparators:
        return _str_const(test.comparators[0])
    return None


def method_scoped_statuses(fn: ast.AST, methods: list[str]) -> dict[str, list[tuple[str, str | None]]]:
    """Statuses per HTTP method, honouring ``if request.method == "X":`` branches."""
    per: dict[str, list[tuple[str, str | None]]] = {m: [] for m in methods}

    def collect(stmts: list[ast.stmt], scope: set[str]) -> None:
        for st in stmts:
            verb = _is_method_test(st.test) if isinstance(st, ast.If) else None
            if verb:
                collect(st.body, scope & {verb.upper()} if verb.upper() in scope else set())
                collect(st.orelse, scope - {verb.upper()})
                continue
            found = _scan_python_body(st)[0]
            for m in scope:
                per[m].extend(found)

    collect(getattr(fn, "body", []), set(methods))
    return per


def _python_framework(tree: ast.Module) -> str | None:
    mods = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            mods.add(node.module.split(".")[0])
        elif isinstance(node, ast.Import):
            mods.update(a.name.split(".")[0] for a in node.names)
    if "fastapi" in mods:
        return "FastAPI"
    if "flask" in mods:
        return "Flask"
    if "django" in mods or "rest_framework" in mods:
        return "Django"
    return None


def _router_prefixes(tree: ast.Module) -> dict[str, str]:
    prefixes: dict[str, str] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
            ctor = (_unparse(node.value.func) or "").split(".")[-1]
            if ctor in {"APIRouter", "Blueprint", "FastAPI", "Flask"}:
                pref = _str_const(_kw(node.value, "prefix")) or _str_const(_kw(node.value, "url_prefix")) or ""
                for t in node.targets:
                    if isinstance(t, ast.Name):
                        prefixes[t.id] = pref.rstrip("/")
    return prefixes


def _model_names(tree: ast.Module) -> set[str]:
    return {n.name for n in ast.walk(tree) if isinstance(n, ast.ClassDef)}


def _is_body_type(annotation: str | None, models: set[str]) -> bool:
    if not annotation or annotation in PRIMITIVES:
        return False
    base = re.sub(r"^(Optional|List|list)\[(.*)\]$", r"\2", annotation).split("|")[0].strip()
    return base in models or (base[:1].isupper() and base not in {"Optional", "Any", "UUID", "Decimal"} and base not in SKIP_PARAM_TYPES)


def _fastapi_or_flask(tree: ast.Module, rel_path: str, framework: str) -> list[Endpoint]:
    endpoints: list[Endpoint] = []
    prefixes = _router_prefixes(tree)
    models = _model_names(tree)
    for fn in ast.walk(tree):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for dec in fn.decorator_list:
            if not (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute)):
                continue
            attr = dec.func.attr
            owner = _unparse(dec.func.value) or ""
            if attr not in HTTP_VERBS | {"route", "api_route"}:
                continue
            path = _str_const(dec.args[0]) if dec.args else _str_const(_kw(dec, "path")) or _str_const(_kw(dec, "rule"))
            if path is None:
                continue
            if attr in {"route", "api_route"}:
                mnode = _kw(dec, "methods")
                methods = [m.value.upper() for m in getattr(mnode, "elts", []) if isinstance(m, ast.Constant)] or ["GET"]
            else:
                methods = [attr.upper()]
            full_path = prefixes.get(owner, "") + path
            path_types: dict[str, str | None] = {}
            if framework == "Flask":
                def conv(m: re.Match) -> str:
                    path_types[m.group(2)] = FLASK_CONVERTERS.get(m.group(1) or "string", "string")
                    return "{" + m.group(2) + "}"
                full_path = re.sub(r"<(?:(\w+):)?(\w+)>", conv, full_path)
            path_names = re.findall(r"{(\w+)(?::[^}]*)?}", full_path)
            statuses, q_keys, j_keys, uses_json = _scan_python_body(fn)
            ep = Endpoint(method="", path=full_path or "/", handler=fn.name, framework=framework, file=rel_path,
                          line=fn.lineno, summary=ast.get_docstring(fn))
            tags = _kw(dec, "tags")
            ep.tags = [t.value for t in getattr(tags, "elts", []) if isinstance(t, ast.Constant)]
            args = fn.args
            all_args = list(args.posonlyargs) + list(args.args) + list(args.kwonlyargs)
            defaults = [None] * (len(args.posonlyargs) + len(args.args) - len(args.defaults)) + list(args.defaults) + list(args.kw_defaults)
            for arg, default in zip(all_args, defaults):
                ann = _unparse(arg.annotation)
                dflt = _unparse(default)
                if arg.arg in {"self", "request", "db", "session"} and arg.arg not in path_names:
                    continue
                if ann and ann.split("[")[0].split(".")[-1] in SKIP_PARAM_TYPES:
                    continue
                if dflt and dflt.startswith(("Depends(", "Security(")):
                    continue
                if arg.arg in path_names:
                    ep.path_params.append(Param(name=arg.arg, type=ann or path_types.get(arg.arg), kind="path"))
                elif framework == "FastAPI" and (_is_body_type(ann, models) or (dflt or "").startswith("Body(")):
                    ep.body = ann or "object"
                elif framework == "FastAPI":
                    required = dflt is None or dflt.startswith("Query(...") or dflt == "Query()"
                    shown_default = None if required else (re.sub(r"^Query\((.*?)(,.*)?\)$", r"\1", dflt) if dflt else None)
                    ep.query_params.append(Param(name=arg.arg, type=ann, default=shown_default, kind="query"))
            for name in path_names:
                if not any(p.name == name for p in ep.path_params):
                    ep.path_params.append(Param(name=name, type=path_types.get(name), kind="path"))
            for key in q_keys:
                if not any(p.name == key for p in ep.query_params):
                    ep.query_params.append(Param(name=key, default="None", kind="query"))
            if framework == "Flask" and (uses_json or j_keys):
                ep.body = "JSON object" + (f" (fields read: {', '.join(j_keys)})" if j_keys else "")
            scoped = method_scoped_statuses(fn, methods) if len(methods) > 1 else {methods[0]: statuses}
            success = status_from_expr(_unparse(_kw(dec, "status_code")))
            schema = _unparse(_kw(dec, "response_model"))
            for m in methods:
                m_statuses = scoped.get(m, [])
                responses: list[Response] = []
                if success:
                    _add_response(responses, success, schema=schema)
                elif not any(s.startswith("2") for s, _ in m_statuses):
                    _add_response(responses, "200", "Successful Response" if framework == "FastAPI" else None,
                                  schema=schema or (_unparse(fn.returns) if framework == "FastAPI" else None))
                for s, d in m_statuses:
                    _add_response(responses, s, d)
                rnode = _kw(dec, "responses")
                if isinstance(rnode, ast.Dict):
                    for k in rnode.keys:
                        _add_response(responses, status_from_expr(_unparse(k)))
                if framework == "FastAPI" and (ep.path_params or ep.query_params or ep.body):
                    _add_response(responses, "422", "Validation Error")
                endpoints.append(Endpoint(**{**ep.__dict__, "method": m, "path_params": list(ep.path_params),
                                            "query_params": list(ep.query_params), "responses": _sort(responses),
                                            "body": ep.body if m in {"POST", "PUT", "PATCH"} or framework == "FastAPI" else None}))
    return endpoints


def _django_views(tree: ast.Module) -> dict[str, tuple[list[str], ast.AST]]:
    views: dict[str, tuple[list[str], ast.AST]] = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            methods: list[str] = []
            for dec in node.decorator_list:
                if isinstance(dec, ast.Call) and (_unparse(dec.func) or "").endswith(("api_view", "require_http_methods")) and dec.args:
                    methods = [e.value.upper() for e in getattr(dec.args[0], "elts", []) if isinstance(e, ast.Constant)]
                elif (_unparse(dec) or "").endswith(("require_GET", "require_POST")):
                    methods = [(_unparse(dec) or "").rsplit("_", 1)[-1]]
            if not methods:
                for sub in ast.walk(node):
                    if isinstance(sub, ast.Compare) and _unparse(sub.left) == "request.method":
                        methods += [c.value for c in sub.comparators if isinstance(c, ast.Constant) and isinstance(c.value, str)]
            views[node.name] = (sorted(set(methods)) or ["ANY"], node)
        elif isinstance(node, ast.ClassDef):
            verbs = [m.name.upper() for m in node.body if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)) and m.name in HTTP_VERBS]
            if verbs:
                views[node.name] = (verbs, node)
    return views


def analyze_django_project(sources: dict[str, str]) -> list[Endpoint]:
    """Resolve ``urls.py`` ``path()`` entries against view functions/classes found in the project."""
    view_index: dict[str, tuple[list[str], ast.AST, str]] = {}
    url_files: list[tuple[str, ast.Module]] = []
    for rel, src in sources.items():
        try:
            tree = ast.parse(src)
        except SyntaxError:
            continue
        if rel.endswith("urls.py"):
            url_files.append((rel, tree))
        for name, (methods, node) in _django_views(tree).items():
            view_index.setdefault(name, (methods, node, rel))
    endpoints: list[Endpoint] = []
    for rel, tree in url_files:
        for call in ast.walk(tree):
            if not (isinstance(call, ast.Call) and (_unparse(call.func) or "") in {"path", "re_path"} and len(call.args) >= 2):
                continue
            route = _str_const(call.args[0])
            target = _unparse(call.args[1]) or ""
            if route is None or target.startswith("include("):
                continue
            view_name = target.replace(".as_view()", "").split(".")[-1]
            if view_name not in view_index:
                continue
            methods, node, view_file = view_index[view_name]
            types: dict[str, str] = {}

            def conv(m: re.Match) -> str:
                types[m.group(2)] = FLASK_CONVERTERS.get(m.group(1) or "str", "string")
                return "{" + m.group(2) + "}"

            path = "/" + re.sub(r"<(?:(\w+):)?(\w+)>", conv, route).lstrip("^").rstrip("$")
            nodes = [node]
            if isinstance(node, ast.ClassDef):
                nodes = [m for m in node.body if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)) and m.name in HTTP_VERBS]
            for method in methods:
                fnode = next((n for n in nodes if getattr(n, "name", "").upper() == method), nodes[0])
                _, q_keys, _, uses_json = _scan_python_body(fnode)
                statuses = method_scoped_statuses(fnode, [method])[method] if isinstance(fnode, (ast.FunctionDef, ast.AsyncFunctionDef)) else []
                responses: list[Response] = []
                if not any(s.startswith("2") for s, _ in statuses):
                    _add_response(responses, "200")
                for s, d in statuses:
                    _add_response(responses, s, d)
                endpoints.append(Endpoint(
                    method=method, path=path, handler=view_name, framework="Django", file=view_file,
                    line=getattr(fnode, "lineno", 1), summary=ast.get_docstring(node),
                    path_params=[Param(name=n, type=t, kind="path") for n, t in types.items()],
                    query_params=[Param(name=k, default="None", kind="query") for k in q_keys],
                    body="JSON object" if uses_json and method in {"POST", "PUT", "PATCH", "ANY"} else None,
                    responses=_sort(responses),
                ))
    return endpoints


def analyze_python_endpoints(source: str, rel_path: str) -> list[Endpoint]:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    framework = _python_framework(tree)
    if framework in {"FastAPI", "Flask"}:
        return _fastapi_or_flask(tree, rel_path, framework)
    return []


# ------------------------------------------------------------------ Express (JavaScript / TypeScript)

EXPRESS_ROUTE = re.compile(r"\b(\w+)\.(get|post|put|patch|delete)\(\s*(['\"`])([^'\"`]+)\3\s*,", re.MULTILINE)
EXPRESS_ROUTER_FACTORY = re.compile(r"\b(?:express\.Router|Router)\(\s*\)")


def analyze_express_source(source: str, rel_path: str, prefix: str = "") -> list[Endpoint]:
    if "express" not in source and not EXPRESS_ROUTER_FACTORY.search(source) and "Router" not in source:
        return []
    matches = list(EXPRESS_ROUTE.finditer(source))
    endpoints: list[Endpoint] = []
    for i, m in enumerate(matches):
        owner, verb, _, path = m.groups()
        if owner in {"axios", "http", "https", "fetch", "client", "request", "superagent", "map", "cache", "headers"}:
            continue
        end = matches[i + 1].start() if i + 1 < len(matches) else len(source)
        chunk = source[m.end():end]
        handler_m = re.match(r"\s*(?:[\w.]+\s*,\s*)*([A-Za-z_$][\w$.]*)\s*\)", chunk)
        handler = handler_m.group(1) if handler_m else f"{verb}_{re.sub(r'[^A-Za-z0-9]+', '_', path).strip('_') or 'root'}"
        full = (prefix.rstrip("/") + path) if prefix else path
        oapi_path = re.sub(r":(\w+)", r"{\1}", full)
        responses: list[Response] = []
        codes = re.findall(r"\.status\(\s*(\d{3})\s*\)|\.sendStatus\(\s*(\d{3})\s*\)", chunk)
        flat = [a or b for a, b in codes]
        if not any(c.startswith("2") for c in flat) and re.search(r"\bres\.(json|send|render|end)\(", chunk):
            _add_response(responses, "200")
        for c in flat:
            msg = re.search(rf"status\(\s*{c}\s*\)\s*\.json\(\s*\{{\s*(?:error|message)\s*:\s*['\"`]([^'\"`]+)", chunk)
            _add_response(responses, c, msg.group(1) if msg else None)
        q = set(re.findall(r"req\.query\.(\w+)", chunk))
        for grp in re.findall(r"(?:const|let|var)\s*\{([^{}]*)\}\s*=\s*req\.query", chunk):
            q.update(x.split(":")[0].split("=")[0].strip() for x in grp.split(",") if x.strip())
        b = list(dict.fromkeys(re.findall(r"req\.body\.(\w+)", chunk)))
        for grp in re.findall(r"(?:const|let|var)\s*\{([^{}]*)\}\s*=\s*req\.body", chunk):
            b += [x.split(":")[0].split("=")[0].strip() for x in grp.split(",") if x.strip()]
        b = list(dict.fromkeys(b))
        endpoints.append(Endpoint(
            method=verb.upper(), path=oapi_path, handler=handler, framework="Express", file=rel_path,
            line=source[: m.start()].count("\n") + 1,
            path_params=[Param(name=n, type="string", kind="path") for n in re.findall(r":(\w+)", full)],
            query_params=[Param(name=n, default="None", kind="query") for n in sorted(q)],
            body=("JSON object (fields read: " + ", ".join(b) + ")") if b else ("JSON object" if "req.body" in chunk else None),
            responses=_sort(responses),
        ))
    return endpoints


def express_mount_prefixes(sources: dict[str, str]) -> dict[str, str]:
    """Map router module path -> mount prefix from ``app.use('/prefix', importedRouter)``."""
    result: dict[str, str] = {}
    for rel, src in sources.items():
        imports: dict[str, str] = {}
        for m in re.finditer(r"(?:const|let|var)\s+(\w+)\s*=\s*require\(\s*['\"](\.[^'\"]+)['\"]\s*\)", src):
            imports[m.group(1)] = m.group(2)
        for m in re.finditer(r"import\s+(\w+)\s+from\s+['\"](\.[^'\"]+)['\"]", src):
            imports[m.group(1)] = m.group(2)
        for m in re.finditer(r"\.use\(\s*['\"]([^'\"]+)['\"]\s*,\s*(?:require\(\s*['\"](\.[^'\"]+)['\"]\s*\)|(\w+))", src):
            prefix, req_path, var = m.groups()
            target = req_path or imports.get(var or "")
            if not target:
                continue
            base = rel.rsplit("/", 1)[0] if "/" in rel else ""
            parts = [p for p in (base + "/" + target).split("/") if p and p != "."]
            norm: list[str] = []
            for p in parts:
                if p == "..":
                    if norm:
                        norm.pop()
                else:
                    norm.append(p)
            resolved = "/".join(norm)
            for cand in sources:
                if re.sub(r"\.(m|c)?[jt]sx?$", "", cand) in {resolved, resolved + "/index"}:
                    result[cand] = prefix
    return result


# ------------------------------------------------------------------ Spring Boot (Java)

SPRING_STATUS = {"OK": "200", "CREATED": "201", "ACCEPTED": "202", "NO_CONTENT": "204", "BAD_REQUEST": "400",
                 "UNAUTHORIZED": "401", "FORBIDDEN": "403", "NOT_FOUND": "404", "CONFLICT": "409",
                 "UNPROCESSABLE_ENTITY": "422", "INTERNAL_SERVER_ERROR": "500"}
SPRING_MAPPING = {"GetMapping": "GET", "PostMapping": "POST", "PutMapping": "PUT", "PatchMapping": "PATCH", "DeleteMapping": "DELETE"}


def _annotation_path(ann: str) -> str:
    m = re.search(r"\(\s*(?:(?:value|path)\s*=\s*)?\{?\s*\"([^\"]*)\"", ann)
    return m.group(1) if m else ""


def analyze_spring_module(module: ModuleInfo, source: str) -> list[Endpoint]:
    endpoints: list[Endpoint] = []
    lines = source.splitlines()
    for cls in module.classes:
        if not any(a.startswith(("@RestController", "@Controller")) for a in cls.decorators):
            continue
        base = ""
        for a in cls.decorators:
            if a.startswith("@RequestMapping"):
                base = _annotation_path(a)
        for meth in cls.methods:
            verb = None
            sub = ""
            for a in meth.decorators:
                name = a[1:].split("(")[0]
                if name in SPRING_MAPPING:
                    verb, sub = SPRING_MAPPING[name], _annotation_path(a)
                elif name == "RequestMapping":
                    mm = re.search(r"RequestMethod\.(\w+)", a)
                    verb, sub = (mm.group(1) if mm else "ANY"), _annotation_path(a)
            if verb is None:
                continue
            path = "/" + "/".join(p.strip("/") for p in (base, sub) if p.strip("/"))
            body_text = "\n".join(lines[meth.start_line - 1 : meth.end_line])
            ep = Endpoint(method=verb, path=path, handler=meth.name, framework="Spring Boot", file=module.path,
                          line=meth.start_line, summary=(meth.docstring or "").split("\n@")[0].strip() or None)
            for p in meth.params:
                ann = p.description or ""
                if "@PathVariable" in ann:
                    ep.path_params.append(Param(name=p.name, type=p.type, kind="path"))
                elif "@RequestParam" in ann:
                    optional = "required = false" in ann or "required=false" in ann or "defaultValue" in ann
                    dv = re.search(r"defaultValue\s*=\s*\"([^\"]*)\"", ann)
                    ep.query_params.append(Param(name=p.name, type=p.type, default=(dv.group(1) if dv else "null") if optional else None, kind="query"))
                elif "@RequestBody" in ann:
                    ep.body = p.type
            responses: list[Response] = []
            for a in meth.decorators:
                if a.startswith("@ResponseStatus"):
                    hs = re.search(r"HttpStatus\.(\w+)", a)
                    _add_response(responses, SPRING_STATUS.get(hs.group(1)) if hs else status_from_expr(a))
            named = {"ok": "200", "created": "201", "accepted": "202", "noContent": "204", "badRequest": "400",
                     "notFound": "404", "unprocessableEntity": "422", "internalServerError": "500"}
            for n, code in named.items():
                if re.search(rf"ResponseEntity\s*\.\s*{n}\s*\(", body_text):
                    _add_response(responses, code)
            enum_codes = SPRING_STATUS
            for st in re.findall(r"HttpStatus\.(\w+)", body_text):
                if st in enum_codes:
                    msg = re.search(rf"HttpStatus\.{st}\s*,\s*\"([^\"]+)\"", body_text)
                    _add_response(responses, enum_codes[st], msg.group(1) if msg else None)
            if not any(r.status.startswith("2") for r in responses):
                _add_response(responses, "200", schema=meth.returns if meth.returns and meth.returns != "void" else None)
            ep.responses = _sort(responses)
            endpoints.append(ep)
    return endpoints
