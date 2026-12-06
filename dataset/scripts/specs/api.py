"""Authored REST resource specifications and framework renderers (synthetic).

A resource spec lists its fields, filters and optional custom action. ``render_<framework>`` turns a
selection of operations into realistic source code. The *expected* facts (method, path, params, status
codes) are computed from the spec independently, then cross-checked against the static analyzer.
"""

from __future__ import annotations

import re


def R(name, plural, fields, filters=(), id_type="int", action=None, unique=None, summaries=None):
    return {"name": name, "plural": plural, "fields": list(fields), "filters": list(filters), "id_type": id_type,
            "action": action, "unique": unique, "summaries": summaries or {}}


RESOURCES = [
    R("book", "books", [("title", "str"), ("author", "str"), ("year", "int")], [("author", "str")], unique="title",
      action={"name": "archive", "summary": "Archives a book so that it no longer appears in searches.", "conflict": "Book already archived"}),
    R("customer", "customers", [("email", "str"), ("full_name", "str"), ("vip", "bool")], [("vip", "bool")], unique="email"),
    R("invoice", "invoices", [("customer_id", "int"), ("amount", "float"), ("currency", "str")], [("currency", "str")],
      action={"name": "pay", "summary": "Marks an invoice as paid.", "conflict": "Invoice already paid"}),
    R("product", "products", [("name", "str"), ("price", "float"), ("stock", "int")], [("min_price", "float"), ("max_price", "float")], unique="name"),
    R("order", "orders", [("product_id", "int"), ("quantity", "int")], [("status", "str")],
      action={"name": "cancel", "summary": "Cancels an order that has not been shipped yet.", "conflict": "Order already shipped"}),
    R("ticket", "tickets", [("subject", "str"), ("priority", "int"), ("assignee", "str")], [("priority", "int"), ("assignee", "str")],
      action={"name": "close", "summary": "Closes a support ticket.", "conflict": "Ticket already closed"}),
    R("course", "courses", [("code", "str"), ("title", "str"), ("credits", "int")], [("credits", "int")], unique="code"),
    R("student", "students", [("first_name", "str"), ("last_name", "str"), ("email", "str")], [("last_name", "str")], unique="email"),
    R("appointment", "appointments", [("patient", "str"), ("doctor", "str"), ("start_time", "str")], [("doctor", "str")],
      action={"name": "confirm", "summary": "Confirms an appointment.", "conflict": "Appointment already confirmed"}),
    R("vehicle", "vehicles", [("plate", "str"), ("brand", "str"), ("mileage", "int")], [("brand", "str")], id_type="str", unique="plate"),
    R("project", "projects", [("name", "str"), ("budget", "float"), ("active", "bool")], [("active", "bool")],
      action={"name": "archive", "summary": "Archives a finished project.", "conflict": "Project already archived"}),
    R("employee", "employees", [("name", "str"), ("department", "str"), ("salary", "float")], [("department", "str")]),
    R("article", "articles", [("title", "str"), ("body", "str"), ("published", "bool")], [("published", "bool")], id_type="str",
      action={"name": "publish", "summary": "Publishes a draft article.", "conflict": "Article already published"}),
    R("comment", "comments", [("article_id", "str"), ("author", "str"), ("text", "str")], [("article_id", "str")]),
    R("room", "rooms", [("number", "str"), ("capacity", "int"), ("floor", "int")], [("floor", "int"), ("min_capacity", "int")], unique="number"),
    R("reservation", "reservations", [("room_id", "int"), ("guest", "str"), ("nights", "int")], [("guest", "str")],
      action={"name": "check_in", "summary": "Registers the arrival of the guest.", "conflict": "Guest already checked in"}),
    R("device", "devices", [("serial", "str"), ("model", "str"), ("online", "bool")], [("online", "bool")], id_type="str", unique="serial"),
    R("sensor_reading", "readings", [("sensor_id", "str"), ("value", "float"), ("unit", "str")], [("sensor_id", "str"), ("unit", "str")]),
    R("playlist", "playlists", [("name", "str"), ("owner", "str"), ("public", "bool")], [("owner", "str")]),
    R("recipe", "recipes", [("title", "str"), ("servings", "int"), ("vegetarian", "bool")], [("vegetarian", "bool")], unique="title"),
    R("shipment", "shipments", [("order_id", "int"), ("carrier", "str"), ("tracking_code", "str")], [("carrier", "str")],
      action={"name": "deliver", "summary": "Marks a shipment as delivered.", "conflict": "Shipment already delivered"}),
    R("coupon", "coupons", [("code", "str"), ("percent", "int"), ("active", "bool")], [("active", "bool")], id_type="str", unique="code"),
    R("warehouse", "warehouses", [("city", "str"), ("capacity", "int")], [("city", "str")]),
    R("event", "events", [("title", "str"), ("venue", "str"), ("seats", "int")], [("venue", "str")],
      action={"name": "cancel", "summary": "Cancels a scheduled event.", "conflict": "Event already cancelled"}),
]

OPS = ["list", "get", "create", "update", "delete", "action"]


def pascal(s: str) -> str:
    return "".join(p.capitalize() for p in s.split("_"))


def camel(s: str) -> str:
    p = pascal(s)
    return p[0].lower() + p[1:]


def summary_for(res: dict, op: str) -> str:
    n, pl = res["name"].replace("_", " "), res["plural"]
    default = {
        "list": f"Lists {pl}" + (f", optionally filtered by {', '.join(f[0] for f in res['filters'])}" if res["filters"] else "") + ", with a maximum number of results.",
        "get": f"Returns a single {n} by its identifier.",
        "create": f"Creates a new {n} from the JSON request body.",
        "update": f"Replaces the fields of an existing {n}.",
        "delete": f"Deletes a {n}.",
        "action": (res.get("action") or {}).get("summary", ""),
    }
    return res["summaries"].get(op, default[op])


def ops_for(res: dict) -> list[str]:
    return [o for o in OPS if o != "action" or res.get("action")]


# ---------------------------------------------------------------- expected facts (independent of the analyzer)

def expected(res: dict, op: str, fw: str, prefix_style: bool) -> dict:
    base = f"/{res['plural']}"
    if fw in {"spring"}:
        base = f"/api/{res['plural']}"
    item = base + "/{id}"
    if fw == "django":
        base, item = base + "/", item + "/"
    path = {"list": base, "create": base, "get": item, "update": item, "delete": item,
            "action": item + "/" + (res["action"]["name"].replace("_", "-") if res.get("action") else "") + ("/" if fw == "django" else "")}[op]
    method = {"list": "GET", "get": "GET", "create": "POST", "update": "PUT", "delete": "DELETE", "action": "POST"}[op]
    path_params = ["id"] if op in {"get", "update", "delete", "action"} else []
    if fw == "flask" and path_params:
        path_params = [f"{res['name']}_id"]
        path = path.replace("{id}", "{" + path_params[0] + "}")
    query = [f[0] for f in res["filters"]] + ["limit"] if op == "list" else []
    if fw in {"express", "express_ts"}:
        query = [camel(q) for q in query]
    if fw == "spring":
        query = [camel(q) for q in query]
    body = op in {"create", "update"}
    st = {
        "fastapi": {"list": ["200", "422"], "get": ["200", "404", "422"], "create": ["201", "422"] + (["409"] if res.get("unique") else []),
                    "update": ["200", "404", "422"], "delete": ["204", "404", "422"], "action": ["200", "404", "409", "422"]},
        "flask": {"list": ["200"], "get": ["200", "404"], "create": ["201", "400"] + (["409"] if res.get("unique") else []),
                  "update": ["200", "400", "404"], "delete": ["204", "404"], "action": ["200", "404", "409"]},
        "django": {"list": ["200"], "get": ["200", "404"], "create": ["201", "400"], "update": ["200", "400", "404"],
                   "delete": ["204", "404"], "action": ["200", "404", "409"]},
        "express": {"list": ["200"], "get": ["200", "404"], "create": ["201", "400"] + (["409"] if res.get("unique") else []),
                    "update": ["200", "404"], "delete": ["204", "404"], "action": ["200", "404", "409"]},
        "spring": {"list": ["200"], "get": ["200", "404"], "create": ["201"], "update": ["200", "404"], "delete": ["204", "404"],
                   "action": ["200", "404", "409"]},
    }
    statuses = st["express" if fw == "express_ts" else fw][op]
    return {"method": method, "path": path, "path_params": path_params, "query_params": query, "has_body": body,
            "statuses": sorted(set(statuses))}


# ---------------------------------------------------------------- renderers

PY_T = {"str": "str", "int": "int", "float": "float", "bool": "bool"}
JAVA_T = {"str": "String", "int": "int", "float": "double", "bool": "boolean"}
JAVA_BOX = {"str": "String", "int": "Integer", "float": "Double", "bool": "Boolean"}
TS_T = {"str": "string", "int": "number", "float": "number", "bool": "boolean"}


def _doc(summary: str, with_doc: bool, indent: str = "    ") -> str:
    return f'{indent}"""{summary}"""\n' if with_doc else ""


def render_fastapi(res: dict, ops: list[str], with_doc: bool, prefix_style: bool) -> str:
    N, pl = pascal(res["name"]), res["plural"]
    idt = PY_T[res["id_type"]]
    lines = ["from typing import Optional", "", "from fastapi import APIRouter, HTTPException, status", "from pydantic import BaseModel", ""]
    if any(o in ops for o in ("create", "update")):
        lines += [f"class {N}In(BaseModel):"] + [f"    {f}: {PY_T[t]}" for f, t in res["fields"]] + [""]
    lines += [f'router = APIRouter(prefix="/{pl}", tags=["{pl}"])' if prefix_style else 'router = APIRouter()',
              f"_{pl}: dict = {{}}", ""]
    p = "" if prefix_style else f"/{pl}"
    for op in ops:
        s = summary_for(res, op)
        if op == "list":
            filt = ", ".join(f"{f}: Optional[{PY_T[t]}] = None" for f, t in res["filters"])
            lines += [f'@router.get("{p}")', f"def list_{pl}({filt + ', ' if filt else ''}limit: int = 20):", _doc(s, with_doc).rstrip("\n")]
            lines.append(f"    items = list(_{pl}.values())")
            for f, _ in res["filters"]:
                cmp = ">=" if f.startswith("min_") else "<=" if f.startswith("max_") else "=="
                field = f.removeprefix("min_").removeprefix("max_")
                lines += [f"    if {f} is not None:", f"        items = [i for i in items if i[\"{field}\"] {cmp} {f}]"]
            lines += ["    return items[:limit]", ""]
        elif op == "get":
            lines += [f'@router.get("{p}/{{id}}")', f"def get_{res['name']}(id: {idt}):", _doc(s, with_doc).rstrip("\n"),
                      f"    if id not in _{pl}:", f'        raise HTTPException(status_code=404, detail="{N} not found")', f"    return _{pl}[id]", ""]
        elif op == "create":
            lines += [f'@router.post("{p}", status_code=status.HTTP_201_CREATED)', f"def create_{res['name']}(payload: {N}In):", _doc(s, with_doc).rstrip("\n")]
            if res.get("unique"):
                u = res["unique"]
                lines += [f"    if any(i[\"{u}\"] == payload.{u} for i in _{pl}.values()):",
                          f'        raise HTTPException(status_code=409, detail="{u} already exists")']
            new_id = "len(_" + pl + ") + 1" if idt == "int" else f"str(len(_{pl}) + 1)"
            lines += [f"    new_id = {new_id}", f"    _{pl}[new_id] = {{**payload.model_dump(), \"id\": new_id}}", f"    return _{pl}[new_id]", ""]
        elif op == "update":
            lines += [f'@router.put("{p}/{{id}}")', f"def update_{res['name']}(id: {idt}, payload: {N}In):", _doc(s, with_doc).rstrip("\n"),
                      f"    if id not in _{pl}:", f'        raise HTTPException(status_code=404, detail="{N} not found")',
                      f"    _{pl}[id] = {{**payload.model_dump(), \"id\": id}}", f"    return _{pl}[id]", ""]
        elif op == "delete":
            lines += [f'@router.delete("{p}/{{id}}", status_code=204)', f"def delete_{res['name']}(id: {idt}) -> None:", _doc(s, with_doc).rstrip("\n"),
                      f"    if _{pl}.pop(id, None) is None:", f'        raise HTTPException(status_code=404, detail="{N} not found")', ""]
        elif op == "action":
            a = res["action"]
            lines += [f'@router.post("{p}/{{id}}/{a["name"].replace("_", "-")}")', f"def {a['name']}_{res['name']}(id: {idt}):", _doc(s, with_doc).rstrip("\n"),
                      f"    item = _{pl}.get(id)", "    if item is None:", f'        raise HTTPException(status_code=404, detail="{N} not found")',
                      f"    if item.get(\"{a['name']}_done\"):", f'        raise HTTPException(status_code=409, detail="{a["conflict"]}")',
                      f"    item[\"{a['name']}_done\"] = True", "    return item", ""]
    return "\n".join(ln for ln in lines if ln is not None and ln != "    " and not (ln == "" and False)).replace("\n\n\n\n", "\n\n\n").rstrip() + "\n"


def render_flask(res: dict, ops: list[str], with_doc: bool, prefix_style: bool) -> str:
    N, pl, n = pascal(res["name"]), res["plural"], res["name"]
    conv = "int:" if res["id_type"] == "int" else ""
    lines = ["from flask import Blueprint, abort, jsonify, request", ""]
    lines += [f'bp = Blueprint("{pl}", __name__, url_prefix="/{pl}")' if prefix_style else f'bp = Blueprint("{pl}", __name__)', f"{pl.upper()} = {{}}", ""]
    p = "" if prefix_style else f"/{pl}"
    required = [f for f, _ in res["fields"]]
    for op in ops:
        s = summary_for(res, op)
        doc = _doc(s, with_doc).rstrip("\n")
        if op == "list":
            lines += [f'@bp.route("{p or "/"}", methods=["GET"])' if not prefix_style else '@bp.get("")', f"def list_{pl}():", doc,
                      f"    items = list({pl.upper()}.values())"]
            for f, t in res["filters"]:
                cast = {"int": "int", "float": "float", "str": "str", "bool": "str"}[t]
                field = f.removeprefix("min_").removeprefix("max_")
                cmp = ">=" if f.startswith("min_") else "<=" if f.startswith("max_") else "=="
                if t == "bool":
                    lines += [f'    {f} = request.args.get("{f}")', f"    if {f} is not None:",
                              f'        items = [i for i in items if i["{field}"] == ({f} == "true")]']
                else:
                    lines += [f'    {f} = request.args.get("{f}")', f"    if {f} is not None:",
                              f'        items = [i for i in items if i["{field}"] {cmp} {cast}({f})]']
            lines += ['    limit = int(request.args.get("limit", 20))', "    return jsonify(items[:limit])", ""]
        elif op == "get":
            route = f'"{p}/<{conv}{n}_id>"'
            lines += [f"@bp.route({route}, methods=[\"GET\"])" if prefix_style is False else f"@bp.get({route})", f"def get_{n}({n}_id):", doc,
                      f"    if {n}_id not in {pl.upper()}:", "        abort(404)", f"    return jsonify({pl.upper()}[{n}_id])", ""]
        elif op == "create":
            lines += [f'@bp.post("{p or "/"}")' if not prefix_style else '@bp.post("")', f"def create_{n}():", doc, "    data = request.get_json() or {}"]
            lines += [f"    missing = [f for f in {required!r} if f not in data]", "    if missing:",
                      '        return jsonify({"error": f"missing fields: {missing}"}), 400']
            if res.get("unique"):
                u = res["unique"]
                lines += [f'    if any(i["{u}"] == data["{u}"] for i in {pl.upper()}.values()):', f'        return jsonify({{"error": "{u} already exists"}}), 409']
            nid = f"len({pl.upper()}) + 1" if conv else f"str(len({pl.upper()}) + 1)"
            lines += [f"    new_id = {nid}", f"    {pl.upper()}[new_id] = {{**data, \"id\": new_id}}", f"    return jsonify({pl.upper()}[new_id]), 201", ""]
        elif op == "update":
            lines += [f'@bp.put("{p}/<{conv}{n}_id>")', f"def update_{n}({n}_id):", doc, f"    if {n}_id not in {pl.upper()}:", "        abort(404)",
                      "    data = request.get_json()", "    if not data:", '        return jsonify({"error": "empty body"}), 400',
                      f"    {pl.upper()}[{n}_id].update(data)", f"    return jsonify({pl.upper()}[{n}_id])", ""]
        elif op == "delete":
            lines += [f'@bp.delete("{p}/<{conv}{n}_id>")', f"def delete_{n}({n}_id):", doc, f"    if {pl.upper()}.pop({n}_id, None) is None:", "        abort(404)",
                      '    return "", 204', ""]
        elif op == "action":
            a = res["action"]
            lines += [f'@bp.post("{p}/<{conv}{n}_id>/{a["name"].replace("_", "-")}")', f"def {a['name']}_{n}({n}_id):", doc,
                      f"    item = {pl.upper()}.get({n}_id)", "    if item is None:", "        abort(404)", f'    if item.get("{a["name"]}_done"):',
                      f'        return jsonify({{"error": "{a["conflict"]}"}}), 409', f'    item["{a["name"]}_done"] = True', "    return jsonify(item)", ""]
    return "\n".join(ln for ln in lines if ln).replace("\n@", "\n\n\n@").replace("\ndef", "\ndef").rstrip() + "\n"


def render_django(res: dict, ops: list[str], with_doc: bool, prefix_style: bool) -> str:
    N, pl, n = pascal(res["name"]), res["plural"], res["name"]
    conv = "int" if res["id_type"] == "int" else "str"
    views = ["from django.shortcuts import get_object_or_404", "from rest_framework import status", "from rest_framework.decorators import api_view",
             "from rest_framework.response import Response", "", f"from .models import {N}", f"from .serializers import {N}Serializer", ""]
    urls = ["from django.urls import path", "", "from . import views", "", "urlpatterns = ["]
    for op in ops:
        s = summary_for(res, op)
        doc = _doc(s, with_doc).rstrip("\n")
        if op == "list":
            views += ['@api_view(["GET"])', f"def {n}_list(request):", doc, f"    queryset = {N}.objects.all()"]
            for f, _ in res["filters"]:
                lookup = f.replace("min_", "") + "__gte" if f.startswith("min_") else f.replace("max_", "") + "__lte" if f.startswith("max_") else f
                views += [f'    {f} = request.GET.get("{f}")', f"    if {f} is not None:", f"        queryset = queryset.filter({lookup}={f})"]
            views += ['    limit = int(request.GET.get("limit", 20))', f"    return Response({N}Serializer(queryset[:limit], many=True).data)", ""]
            urls.append(f'    path("{pl}/", views.{n}_list),')
        elif op == "get":
            views += ['@api_view(["GET"])', f"def {n}_detail(request, id):", doc, f"    obj = get_object_or_404({N}, pk=id)", f"    return Response({N}Serializer(obj).data)", ""]
            urls.append(f'    path("{pl}/<{conv}:id>/", views.{n}_detail),')
        elif op == "create":
            views += ['@api_view(["POST"])', f"def {n}_create(request):", doc, f"    serializer = {N}Serializer(data=request.data)", "    if not serializer.is_valid():",
                      "        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)", "    serializer.save()",
                      "    return Response(serializer.data, status=status.HTTP_201_CREATED)", ""]
            urls.append(f'    path("{pl}/", views.{n}_create),' if "list" not in ops else f'    path("{pl}/new/", views.{n}_create),')
        elif op == "update":
            views += ['@api_view(["PUT"])', f"def {n}_update(request, id):", doc, f"    obj = get_object_or_404({N}, pk=id)",
                      f"    serializer = {N}Serializer(obj, data=request.data)", "    if not serializer.is_valid():",
                      "        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)", "    serializer.save()", "    return Response(serializer.data)", ""]
            urls.append(f'    path("{pl}/<{conv}:id>/edit/", views.{n}_update),' if "get" in ops else f'    path("{pl}/<{conv}:id>/", views.{n}_update),')
        elif op == "delete":
            views += ['@api_view(["DELETE"])', f"def {n}_delete(request, id):", doc, f"    obj = get_object_or_404({N}, pk=id)", "    obj.delete()",
                      "    return Response(status=status.HTTP_204_NO_CONTENT)", ""]
            urls.append(f'    path("{pl}/<{conv}:id>/delete/", views.{n}_delete),' if ("get" in ops or "update" in ops) else f'    path("{pl}/<{conv}:id>/", views.{n}_delete),')
        elif op == "action":
            a = res["action"]
            views += ['@api_view(["POST"])', f"def {n}_{a['name']}(request, id):", doc, f"    obj = get_object_or_404({N}, pk=id)",
                      f"    if obj.{a['name']}_done:", f'        return Response({{"error": "{a["conflict"]}"}}, status=status.HTTP_409_CONFLICT)',
                      f"    obj.{a['name']}_done = True", "    obj.save()", f"    return Response({N}Serializer(obj).data)", ""]
            urls.append(f'    path("{pl}/<{conv}:id>/{a["name"].replace("_", "-")}/", views.{n}_{a["name"]}),')
    urls.append("]")
    v = "\n".join(ln for ln in views if ln is not None).replace("\n@api_view", "\n\n@api_view").rstrip() + "\n"
    return f"# File: {pl}/views.py\n{v}\n# File: {pl}/urls.py\n" + "\n".join(urls) + "\n"


def django_expected_paths(res: dict, ops: list[str]) -> dict[str, str]:
    """Paths actually emitted by render_django (they depend on which ops share a URL)."""
    pl, a = res["plural"], (res.get("action") or {}).get("name", "").replace("_", "-")
    out = {"list": f"/{pl}/", "get": f"/{pl}/{{id}}/", "action": f"/{pl}/{{id}}/{a}/",
           "create": f"/{pl}/" if "list" not in ops else f"/{pl}/new/",
           "update": f"/{pl}/{{id}}/edit/" if "get" in ops else f"/{pl}/{{id}}/",
           "delete": f"/{pl}/{{id}}/delete/" if ("get" in ops or "update" in ops) else f"/{pl}/{{id}}/"}
    return out


def render_express(res: dict, ops: list[str], with_doc: bool, prefix_style: bool, ts: bool = False) -> str:
    pl, n = res["plural"], res["name"]
    N = pascal(n)
    if ts:
        lines = ["import { Router, Request, Response } from 'express';", "", "const router = Router();", f"const {camel(pl)} = new Map<string, any>();", ""]
        sig = "(req: Request, res: Response)"
    else:
        lines = ["const express = require('express');", "", "const router = express.Router();", f"const {camel(pl)} = new Map();", ""]
        sig = "(req, res)"
    store = camel(pl)
    for op in ops:
        s = summary_for(res, op)
        doc = [f"/** {s} */"] if with_doc else []
        if op == "list":
            qs = [camel(f) for f, _ in res["filters"]]
            lines += doc + [f"router.get('/{pl}', {sig} => {{", f"  const {{ {', '.join(qs + ['limit'])} }} = req.query;", f"  let items = Array.from({store}.values());"]
            for (f, t), q in zip(res["filters"], qs):
                field = camel(f.removeprefix("min_").removeprefix("max_"))
                cmp = ">=" if f.startswith("min_") else "<=" if f.startswith("max_") else "==="
                val = {"int": f"Number({q})", "float": f"Number({q})", "bool": f"{q} === 'true'", "str": q}[t]
                lines += [f"  if ({q} !== undefined) items = items.filter((i) => i.{field} {cmp} {val});"]
            lines += ["  res.json(items.slice(0, Number(limit) || 20));", "});", ""]
        elif op == "get":
            lines += doc + [f"router.get('/{pl}/:id', {sig} => {{", f"  const item = {store}.get(req.params.id);", "  if (!item) {",
                            f"    return res.status(404).json({{ error: '{N} not found' }});", "  }", "  res.json(item);", "});", ""]
        elif op == "create":
            fields = [camel(f) for f, _ in res["fields"]]
            lines += doc + [f"router.post('/{pl}', {sig} => {{", f"  const {{ {', '.join(fields)} }} = req.body;",
                            f"  if ({' || '.join(f'{f} === undefined' for f in fields)}) {{", "    return res.status(400).json({ error: 'missing fields' });", "  }"]
            if res.get("unique"):
                u = camel(res["unique"])
                lines += [f"  if (Array.from({store}.values()).some((i) => i.{u} === {u})) {{", f"    return res.status(409).json({{ error: '{u} already exists' }});", "  }"]
            lines += [f"  const id = String({store}.size + 1);", f"  const item = {{ id, {', '.join(fields)} }};", f"  {store}.set(id, item);",
                      "  res.status(201).json(item);", "});", ""]
        elif op == "update":
            lines += doc + [f"router.put('/{pl}/:id', {sig} => {{", f"  if (!{store}.has(req.params.id)) {{", f"    return res.status(404).json({{ error: '{N} not found' }});", "  }",
                            f"  const item = {{ ...{store}.get(req.params.id), ...req.body, id: req.params.id }};", f"  {store}.set(req.params.id, item);", "  res.json(item);", "});", ""]
        elif op == "delete":
            lines += doc + [f"router.delete('/{pl}/:id', {sig} => {{", f"  if (!{store}.delete(req.params.id)) {{", f"    return res.status(404).json({{ error: '{N} not found' }});", "  }",
                            "  res.sendStatus(204);", "});", ""]
        elif op == "action":
            a = res["action"]
            lines += doc + [f"router.post('/{pl}/:id/{a['name'].replace('_', '-')}', {sig} => {{", f"  const item = {store}.get(req.params.id);", "  if (!item) {",
                            f"    return res.status(404).json({{ error: '{N} not found' }});", "  }", f"  if (item.{camel(a['name'])}Done) {{",
                            f"    return res.status(409).json({{ error: '{a['conflict']}' }});", "  }", f"  item.{camel(a['name'])}Done = true;", "  res.json(item);", "});", ""]
    lines.append("export default router;" if ts else "module.exports = router;")
    return "\n".join(lines) + "\n"


def render_spring(res: dict, ops: list[str], with_doc: bool, prefix_style: bool) -> str:
    N, pl = pascal(res["name"]), res["plural"]
    idj = "Long" if res["id_type"] == "int" else "String"
    lines = ["package com.example." + pl.replace("_", "") + ";", "", "import java.util.*;", "import org.springframework.http.HttpStatus;",
             "import org.springframework.http.ResponseEntity;", "import org.springframework.web.bind.annotation.*;",
             "import org.springframework.web.server.ResponseStatusException;", ""]
    if with_doc:
        lines.append(f"/** REST endpoints for {pl}. */")
    lines += ["@RestController", f'@RequestMapping("/api/{pl}")', f"public class {N}Controller {{", "",
              f"    private final Map<{idj}, {N}> store = new HashMap<>();", ""]
    for op in ops:
        s = summary_for(res, op)
        doc = [f"    /** {s} */"] if with_doc else []
        if op == "list":
            params = [f"@RequestParam(required = false) {JAVA_BOX[t]} {camel(f)}" for f, t in res["filters"]]
            params.append('@RequestParam(defaultValue = "20") int limit')
            lines += doc + ["    @GetMapping", f"    public List<{N}> list({', '.join(params)}) {{",
                            "        return store.values().stream().limit(limit).toList();", "    }", ""]
        elif op == "get":
            lines += doc + ['    @GetMapping("/{id}")', f"    public ResponseEntity<{N}> get(@PathVariable {idj} id) {{", f"        {N} item = store.get(id);",
                            "        if (item == null) {", "            return ResponseEntity.notFound().build();", "        }", "        return ResponseEntity.ok(item);", "    }", ""]
        elif op == "create":
            lines += doc + ["    @PostMapping", "    @ResponseStatus(HttpStatus.CREATED)", f"    public {N} create(@RequestBody {N} request) {{",
                            "        store.put(request.id(), request);", "        return request;", "    }", ""]
        elif op == "update":
            lines += doc + ['    @PutMapping("/{id}")', f"    public {N} update(@PathVariable {idj} id, @RequestBody {N} request) {{", "        if (!store.containsKey(id)) {",
                            f'            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "{N} not found");', "        }", "        store.put(id, request);",
                            "        return request;", "    }", ""]
        elif op == "delete":
            lines += doc + ['    @DeleteMapping("/{id}")', "    public ResponseEntity<Void> delete(@PathVariable " + idj + " id) {",
                            "        if (store.remove(id) == null) {", "            return ResponseEntity.notFound().build();", "        }",
                            "        return ResponseEntity.noContent().build();", "    }", ""]
        elif op == "action":
            a = res["action"]
            lines += doc + [f'    @PostMapping("/{{id}}/{a["name"].replace("_", "-")}")', f"    public {N} {camel(a['name'])}(@PathVariable {idj} id) {{",
                            f"        {N} item = store.get(id);", "        if (item == null) {",
                            f'            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "{N} not found");', "        }",
                            f"        if (item.{camel(a['name'])}Done()) {{", f'            throw new ResponseStatusException(HttpStatus.CONFLICT, "{a["conflict"]}");', "        }",
                            "        return item;", "    }", ""]
    lines.append("}")
    return "\n".join(lines) + "\n"


RENDERERS = {"fastapi": render_fastapi, "flask": render_flask, "django": render_django, "express": render_express, "spring": render_spring}
FRAMEWORK_META = {"fastapi": ("python", "FastAPI"), "flask": ("python", "Flask"), "django": ("python", "Django"),
                  "express": ("javascript", "Express"), "express_ts": ("typescript", "Express"), "spring": ("java", "Spring Boot")}


def render(fw: str, res: dict, ops: list[str], with_doc: bool, prefix_style: bool) -> str:
    if fw == "express_ts":
        return render_express(res, ops, with_doc, prefix_style, ts=True)
    return RENDERERS[fw](res, ops, with_doc, prefix_style)


def split_files(code: str) -> dict[str, str]:
    """Split a '# File: x' multi-file input into {path: content}."""
    if not code.startswith("# File: "):
        return {}
    parts = re.split(r"^# File: (.+)$", code, flags=re.M)
    return {parts[i].strip(): parts[i + 1].lstrip("\n") for i in range(1, len(parts), 2)}
