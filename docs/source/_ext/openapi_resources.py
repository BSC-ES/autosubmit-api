"""Generate the endpoint reference from ``openapi.json`` and the resource registry."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

from docutils import nodes
from sphinx import addnodes
from sphinx.application import Sphinx
from sphinx.errors import ExtensionError
from sphinx.transforms import SphinxTransform
from sphinx.util import logging

logger = logging.getLogger(__name__)

HTTP_METHODS = {"get", "post", "put", "patch", "delete", "options", "head"}
SKIP_SCHEMAS = {
    "HTTPValidationError",
    "ValidationError",
}  # FastAPI defaults, see Errors page


# helpers
def _atomic_write(path: Path, text: str) -> None:
    """Write atomically, so parallel Sphinx builds never see a half-written page."""
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def _display_name(name: str) -> str:
    """``autosubmit_api__routers__v4__runners__Foo`` -> ``Foo``."""
    return name.split("__")[-1]


def _label(name: str) -> str:
    return "schema-" + re.sub(r"[^A-Za-z0-9]+", "-", name).strip("-").lower()


def _ref_name(ref: str) -> str:
    return ref.rsplit("/", 1)[-1]


def _walk_refs(node, found: list[str]) -> None:
    if isinstance(node, dict):
        if "$ref" in node:
            found.append(_ref_name(node["$ref"]))
        for v in node.values():
            _walk_refs(v, found)
    elif isinstance(node, list):
        for v in node:
            _walk_refs(v, found)


def _escape(text: str) -> str:
    text = " ".join((text or "").split())
    # Keep reST inline literals already written as ``...`` and turn lone backticks into them.
    text = text.replace("``", "\x00")
    text = text.replace("`", "``")
    text = text.replace("\x00", "``")
    return text.replace("*", r"\*").replace("|", r"\|")


def _type_of(schema: dict, schemas: dict, owners: dict) -> str:
    """Human-readable type, with links to other documented schemas."""
    if "$ref" in schema:
        name = _ref_name(schema["$ref"])
        return _schema_link(name, schemas, owners)
    for key in ("anyOf", "oneOf"):
        if key in schema:
            parts = [_type_of(s, schemas, owners) for s in schema[key]]
            parts = [p for p in parts if p != "null"]
            return " or ".join(dict.fromkeys(parts)) or "null"
    if "allOf" in schema:
        return " and ".join(_type_of(s, schemas, owners) for s in schema["allOf"])
    if "enum" in schema:
        return "enum"
    t = schema.get("type", "object")
    if isinstance(t, list):
        t = " or ".join(x for x in t if x != "null") or "null"
    if t == "array":
        return "array of " + _type_of(schema.get("items", {}), schemas, owners)
    if t == "object" and "additionalProperties" in schema:
        ap = schema["additionalProperties"]
        return "map of " + (
            _type_of(ap, schemas, owners) if isinstance(ap, dict) else "any"
        )
    fmt = schema.get("format")
    return f"{t} ({fmt})" if fmt else t


def _schema_link(name: str, schemas: dict, owners: dict) -> str:
    if name in owners:
        return f":ref:`{_display_name(name)} <{_label(name)}>`"
    return f"``{_display_name(name)}``"


def _enum_values(schema: dict) -> list:
    for key in ("anyOf", "oneOf", "allOf"):
        for sub in schema.get(key, []):
            if "enum" in sub:
                return sub["enum"]
    return schema.get("enum", [])


def _schema_rst(name: str, schemas: dict, owners: dict) -> str:
    schema = schemas[name]
    title = _display_name(name)
    out = [f".. _{_label(name)}:", "", title, "^" * len(title), ""]
    if schema.get("description"):
        out += [_escape(schema["description"]), ""]

    # plain enum schema (e.g. RunnerType)
    if "enum" in schema:
        out += [
            "Allowed values: " + ", ".join(f"``{v}``" for v in schema["enum"]) + ".",
            "",
        ]
        return "\n".join(out)

    props = schema.get("properties", {})
    if not props:
        out += ["*This object has no documented attributes.*", ""]
        return "\n".join(out)

    required = set(schema.get("required", []))
    out += [
        ".. list-table::",
        "   :header-rows: 1",
        "   :widths: 22 23 55",
        "",
        "   * - Attribute",
        "     - Type",
        "     - Description",
    ]
    for prop, sub in props.items():
        desc = _escape(sub.get("description", ""))
        enum = _enum_values(sub)
        if enum:
            desc = (
                (desc + " " if desc else "")
                + "One of "
                + ", ".join(f"``{v}``" for v in enum)
                + "."
            )
        if "default" in sub and sub["default"] is not None:
            desc = (desc + " " if desc else "") + f"Default: ``{sub['default']}``."
        flag = "" if prop in required else " *(optional)*"
        out += [
            f"   * - ``{prop}``{flag}",
            f"     - {_type_of(sub, schemas, owners)}",
            f"     - {desc or '—'}",
        ]
    out.append("")
    return "\n".join(out)


# 1. main hook
def _generate(app: Sphinx) -> None:
    cfg = app.config
    spec_path = Path(app.srcdir, cfg.openapi_spec).resolve()
    if not spec_path.exists():
        raise ExtensionError(
            f"{spec_path} is missing. Generate it first: "
            "python docs/scripts/export_openapi.py"
        )
    out_dir = Path(app.srcdir, cfg.openapi_output_dir)
    resources = cfg.openapi_resources
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    schemas = spec.get("components", {}).get("schemas", {})
    out_dir.mkdir(parents=True, exist_ok=True)
    _atomic_write(out_dir / ".gitignore", "*\n!.gitignore\n")
    generated: set[str] = set()

    # 1. assign every operation to exactly one resource
    patterns = {r["slug"]: [re.compile(p) for p in r["include"]] for r in resources}
    ops_by_resource: dict[str, list[tuple[str, str, dict]]] = {
        r["slug"]: [] for r in resources
    }
    for path, item in spec.get("paths", {}).items():
        for method, op in item.items():
            if method not in HTTP_METHODS:
                continue
            hits = [
                s for s, pats in patterns.items() if any(p.match(path) for p in pats)
            ]
            if not hits:
                logger.warning(
                    "OpenAPI route %s %s is not covered by any entry of openapi_resources "
                    "(conf.py). Add it to a resource or create a new one.",
                    method.upper(),
                    path,
                )
            elif len(hits) > 1:
                logger.warning(
                    "OpenAPI route %s %s matches several resources: %s. "
                    "Tighten the 'include' patterns.",
                    method.upper(),
                    path,
                    ", ".join(hits),
                )
            else:
                ops_by_resource[hits[0]].append((method, path, op))

    # 2. schemas used by each resource's operations (transitively). First resource owns it
    owners: dict[str, str] = {}
    per_page: dict[str, list[str]] = {}
    for r in resources:
        refs: list[str] = []
        for _m, _p, op in ops_by_resource[r["slug"]]:
            _walk_refs(
                # Parameters count too: an operation may reference a schema (such as an
                # enum) only from a query or path parameter.
                {
                    k: v
                    for k, v in op.items()
                    if k in ("parameters", "requestBody", "responses")
                },
                refs,
            )
        seen: list[str] = []
        stack = list(dict.fromkeys(refs))
        while stack:
            name = stack.pop(0)
            if name in seen or name in SKIP_SCHEMAS or name not in schemas:
                continue
            seen.append(name)
            nested: list[str] = []
            _walk_refs(schemas[name], nested)
            stack.extend(nested)
        mine = [n for n in seen if n not in owners]
        for n in mine:
            owners[n] = r["slug"]
        per_page[r["slug"]] = mine

    # 3. write one page per resource
    for r in resources:
        slug, title = r["slug"], r["title"]
        lines = [f".. _apiEndpoints-{slug}:", "", title, "=" * len(title), ""]
        if r.get("intro"):
            lines += [r["intro"].strip(), ""]
        n_ops = len(ops_by_resource[slug])
        if n_ops:
            rel = (
                Path("..") / ".." / Path(cfg.openapi_spec).name
            )  # generated/ -> api/openapi.json
            lines += [
                "Endpoints",
                "---------",
                "",
                f".. openapi:: {rel.as_posix()}",
                "   :examples:",
                "   :include:",
            ]
            lines += [f"      {p}" for p in r["include"]]
            lines.append("")
        if per_page[slug]:
            lines += ["Objects", "-------", ""]
            for name in sorted(per_page[slug], key=_display_name):
                lines += [_schema_rst(name, schemas, owners), ""]
        generated.add(f"{slug}.rst")
        _atomic_write(out_dir / f"{slug}.rst", "\n".join(lines))

    # 4. landing page
    idx = [
        ".. _apiEndpoints:",
        "",
        "Endpoints",
        "=========",
        "",
        (
            "Routes are grouped by resource. Each page starts with the resource's endpoints, each "
            "with parameters, request body, responses and an example, followed by its objects (the "
            "JSON shapes it returns or accepts). Whether a route requires a token depends on "
            "``PROTECTION_LEVEL``; see :ref:`apiAuthentication`."
        ),
        "",
        ".. list-table::",
        "   :header-rows: 1",
        "   :widths: 22 58 20",
        "",
        "   * - Resource",
        "     - Description",
        "     - Routes",
    ]
    for r in resources:
        short = " ".join((r.get("intro") or "").split()).split(". ")[0].rstrip(".")
        idx += [
            f"   * - :doc:`{r['slug']}`",
            f"     - {short}.",
            f"     - {len(ops_by_resource[r['slug']])}",
        ]
    idx += (
        ["", ".. toctree::", "   :hidden:", ""]
        + [f"   {r['slug']}" for r in resources]
        + [""]
    )
    generated.add("index.rst")
    _atomic_write(out_dir / "index.rst", "\n".join(idx))

    # Drop pages for resources that were removed from the registry. This runs after all new
    # pages are in place, so a concurrent build never reads a directory with pages missing.
    for old in out_dir.glob("*.rst"):
        if old.name not in generated:
            old.unlink(missing_ok=True)


class EndpointSections(SphinxTransform):
    """Turn each rendered endpoint into a section, so it appears in the page TOC.

    ``sphinxcontrib-openapi`` renders operations as definition lists, which never show
    up in the "On this page" navigation. The section title is the operation signature
    (``GET /v4/experiments``); it replaces the signature line to avoid repeating it.
    """

    default_priority = 480

    def apply(self, **kwargs) -> None:
        for desc in list(self.document.findall(addnodes.desc)):
            if desc.get("domain") != "http" or desc.get("objtype") not in HTTP_METHODS:
                continue

            signature = next(
                (
                    child
                    for child in desc.children
                    if isinstance(child, addnodes.desc_signature)
                ),
                None,
            )
            if signature is None:
                continue

            title = signature.astext()
            section = nodes.section(ids=list(signature.get("ids", [])))
            section += nodes.title("", title)
            content = next(
                (
                    child
                    for child in desc.children
                    if isinstance(child, addnodes.desc_content)
                ),
                None,
            )
            if content is not None:
                for child in list(content.children):
                    section += child

            # Keep the operation id (``#get--v4-experiments``) working.
            for node_id in section["ids"]:
                self.document.ids[node_id] = section
            desc.replace_self(section)


def setup(app: Sphinx):
    app.add_config_value("openapi_spec", "api/openapi.json", "env")
    app.add_config_value("openapi_output_dir", "api/endpoints/generated", "env")
    app.add_config_value("openapi_resources", [], "env")
    app.connect("builder-inited", _generate)
    app.add_transform(EndpointSections)
    return {"parallel_read_safe": True, "parallel_write_safe": True}
