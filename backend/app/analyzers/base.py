"""Language-agnostic data model produced by every analyzer (the single source of truth)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class Param:
    name: str
    type: str | None = None
    default: str | None = None
    kind: str = "positional"  # positional | keyword | varargs | kwargs | path | query | body | header
    description: str | None = None

    @property
    def required(self) -> bool:
        return self.default is None and self.kind not in {"varargs", "kwargs"}


@dataclass
class FunctionInfo:
    name: str
    qualname: str
    signature: str
    params: list[Param] = field(default_factory=list)
    returns: str | None = None
    docstring: str | None = None
    decorators: list[str] = field(default_factory=list)
    raises: list[str] = field(default_factory=list)
    is_async: bool = False
    is_method: bool = False
    returns_value: bool = False
    start_line: int = 1
    end_line: int = 1
    visibility: str = "public"


@dataclass
class ClassInfo:
    name: str
    bases: list[str] = field(default_factory=list)
    docstring: str | None = None
    methods: list[FunctionInfo] = field(default_factory=list)
    attributes: list[Param] = field(default_factory=list)
    decorators: list[str] = field(default_factory=list)
    kind: str = "class"  # class | interface | enum | record
    start_line: int = 1
    end_line: int = 1


@dataclass
class ImportInfo:
    module: str
    names: list[str] = field(default_factory=list)
    is_relative: bool = False
    line: int = 1


@dataclass
class Response:
    status: str
    description: str
    schema: str | None = None


@dataclass
class Endpoint:
    method: str
    path: str
    handler: str
    framework: str
    file: str
    line: int = 1
    summary: str | None = None
    path_params: list[Param] = field(default_factory=list)
    query_params: list[Param] = field(default_factory=list)
    body: str | None = None
    responses: list[Response] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)


@dataclass
class ModuleInfo:
    path: str
    module_name: str
    language: str
    lines: int = 0
    docstring: str | None = None
    functions: list[FunctionInfo] = field(default_factory=list)
    classes: list[ClassInfo] = field(default_factory=list)
    imports: list[ImportInfo] = field(default_factory=list)
    comments: list[str] = field(default_factory=list)
    endpoints: list[Endpoint] = field(default_factory=list)
    parse_error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def to_dict(obj: Any) -> Any:
    return asdict(obj)
