from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import re
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


def relative_label(path: Path, root: Path) -> str:
    try:
        return str(path.relative_to(root))
    except ValueError:
        return str(path)


def _reject_non_json_constant(value: str) -> None:
    raise ValueError(f"non-JSON numeric constant {value!r}")


def _unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def _finite_float(raw):
    value = float(raw)
    if not math.isfinite(value):
        raise ValueError("non-finite JSON number")
    return value


def _finite_int(raw):
    value = int(raw)
    try:
        math.isfinite(value)
    except OverflowError:
        raise ValueError("integer exceeds supported numeric range") from None
    return value


def strict_json(text: str) -> Any:
    return json.loads(text, parse_constant=_reject_non_json_constant, parse_int=_finite_int,
                      parse_float=_finite_float, object_pairs_hook=_unique_keys)


def load_json_yaml(path: Path, root: Path) -> Any:
    """Load the strict JSON subset of YAML used by normative repository files."""

    try:
        return strict_json(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ValueError(f"{relative_label(path, root)}: cannot read file") from exc
    except (ValueError, RecursionError) as exc:
        raise ValueError(
            f"{relative_label(path, root)}: invalid strict JSON-compatible YAML: {exc}"
        ) from exc


def dotted_get(value: dict[str, Any], dotted: str) -> Any:
    current: Any = value
    for part in dotted.split("."):
        if not isinstance(current, dict) or part not in current:
            raise KeyError(dotted)
        current = current[part]
    return current


def resolve_ref(schema_root: dict[str, Any], ref: str) -> dict[str, Any]:
    if not ref.startswith("#/"):
        raise ValueError(f"unsupported schema reference: {ref}")
    current: Any = schema_root
    for part in ref[2:].split("/"):
        current = current[part.replace("~1", "/").replace("~0", "~")]
    if not isinstance(current, dict):
        raise ValueError(f"schema reference does not resolve to an object: {ref}")
    return current


def _json_key(value):
    """Hashable JSON equality, including numeric equivalence inside arrays and objects."""
    if isinstance(value, dict):
        return ("object", frozenset((key, _json_key(child)) for key, child in value.items()))
    if isinstance(value, list):
        return ("array", tuple(map(_json_key, value)))
    return ("boolean" if isinstance(value, bool) else "scalar", value)


def validate_schema(
    value: Any,
    schema: dict[str, Any],
    schema_root: dict[str, Any],
    path: str = "$",
    *, reviewed_text: bool = False,
) -> list[str]:
    """Validate the deliberately small JSON Schema subset used by this repository."""

    from .privacy import diagnostic_value

    errors: list[str] = []
    if "$ref" in schema:
        errors.extend(validate_schema(value, resolve_ref(schema_root, schema["$ref"]), schema_root, path,
                                      reviewed_text=reviewed_text))
        if len(schema) == 1:
            return errors
    if "const" in schema and _json_key(value) != _json_key(schema["const"]):
        errors.append(f"{path}: expected constant {diagnostic_value(path, schema['const'])}")
    if "enum" in schema and _json_key(value) not in map(_json_key, schema["enum"]):
        errors.append(f"{path}: {diagnostic_value(path, value)} is not one of the allowed values")

    expected_type = schema.get("type")
    type_ok = True
    if expected_type == "object":
        type_ok = isinstance(value, dict)
    elif expected_type == "array":
        type_ok = isinstance(value, list)
    elif expected_type == "string":
        type_ok = isinstance(value, str)
    elif expected_type == "boolean":
        type_ok = isinstance(value, bool)
    elif expected_type == "number":
        type_ok = (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(value)
        )
    elif expected_type == "integer":
        type_ok = type(value) is int or isinstance(value, float) and value.is_integer()

    if expected_type and not type_ok:
        return [f"{path}: expected {expected_type}, got {type(value).__name__}"]

    if isinstance(value, dict):
        for key in schema.get("required", []):
            if key not in value:
                errors.append(f"{path}: missing required field {key!r}")
        properties = schema.get("properties", {})
        additional = schema.get("additionalProperties", True)
        for key, item in value.items():
            child_path = f"{path}.{key}"
            if key in properties:
                errors.extend(
                    validate_schema(item, properties[key], schema_root, child_path, reviewed_text=reviewed_text)
                )
            elif additional is False:
                errors.append(f"{child_path}: additional property is not allowed")
            elif isinstance(additional, dict):
                errors.extend(
                    validate_schema(item, additional, schema_root, child_path, reviewed_text=reviewed_text)
                )
        minimum_properties = schema.get("minProperties")
        if minimum_properties is not None and len(value) < minimum_properties:
            errors.append(
                f"{path}: requires at least {minimum_properties} properties"
            )

    if isinstance(value, list):
        minimum_items = schema.get("minItems")
        if minimum_items is not None and len(value) < minimum_items:
            errors.append(f"{path}: requires at least {minimum_items} items")
        if schema.get("uniqueItems"):
            encoded = list(map(_json_key, value))
            if len(encoded) != len(set(encoded)):
                errors.append(f"{path}: items must be unique")
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for index, item in enumerate(value):
                errors.extend(
                    validate_schema(
                        item,
                        item_schema,
                        schema_root,
                        f"{path}[{index}]",
                        reviewed_text=reviewed_text,
                    )
                )

    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            errors.append(f"{path}: string is too short")
        elif reviewed_text and len(value.strip()) < schema.get("minLength", 0):
            errors.append(f"{path}: provide meaningful text without padding")
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            errors.append(f"{path}: string is too long")
        pattern = schema.get("pattern")
        if pattern and not re.search(pattern, value):
            errors.append(f"{path}: does not match {pattern!r}")
        if schema.get("format") == "uri":
            parsed = urlparse(value)
            if parsed.scheme not in {"http", "https"} or not parsed.netloc:
                errors.append(f"{path}: expected an HTTP(S) URI")
        if schema.get("format") == "date":
            try:
                if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
                    raise ValueError
                dt.date.fromisoformat(value)
            except ValueError:
                errors.append(f"{path}: expected an ISO date")

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if not math.isfinite(value):
            errors.append(f"{path}: numeric value must be finite")
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{path}: must be >= {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{path}: must be <= {schema['maximum']}")

    return errors


def repository_file(root: Path, relative: str) -> tuple[Path | None, str | None]:
    if not isinstance(relative, str):
        return None, "path must be a string"
    candidate = (root / relative).resolve()
    try:
        candidate.relative_to(root.resolve())
    except ValueError:
        return None, "path escapes the repository"
    if not candidate.exists():
        return None, "path does not exist"
    if not candidate.is_file():
        return None, "path is not a regular file"
    return candidate, None


_HASHES = ContextVar("trust_hash_phase", default=None)


@contextmanager
def hash_phase():
    token = _HASHES.set({})
    try:
        yield
    finally:
        _HASHES.reset(token)


def reset_hashes():
    if _HASHES.get() is not None:
        _HASHES.set({})


def sha256_file(path: Path) -> str:
    cache = _HASHES.get()
    if cache is None:
        return _hash_bytes(path)
    stat = path.stat()
    key = (path, stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)
    if key not in cache:
        cache[key] = _hash_bytes(path)
    return cache[key]


def _hash_bytes(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def check_schema_keywords(node):
    """Reject unsupported constraints in customized component and exception schemas."""
    known = {"$schema", "$id", "$defs", "title", "description", "$comment", "examples", "default",
             "$ref", "enum", "type", "const", "properties", "additionalProperties", "required",
             "minProperties", "minItems", "uniqueItems", "items", "minimum", "maximum", "minLength",
             "maxLength", "pattern", "format"}
    if not isinstance(node, dict):
        raise ValueError("expected a schema object")
    unknown = node.keys() - known
    if unknown:
        raise ValueError(f"unsupported schema keyword: {sorted(unknown)[0]}")
    if ("type" in node and node["type"] not in ("string", "object", "boolean", "number", "integer", "array")
            or "format" in node and node["format"] not in ("date", "uri")):
        raise ValueError("unsupported schema type or format")
    for key in ("properties", "$defs"):
        for child in node.get(key, {}).values():
            check_schema_keywords(child)
    if "items" in node:
        check_schema_keywords(node["items"])
    if type(node.get("additionalProperties", True)) is not bool:
        check_schema_keywords(node["additionalProperties"])
