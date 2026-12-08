"""Minimal database search across DDI resources (`fairwddi.search`).

Queries ``UrnRegistry`` with optional resource-type and origin filters, bulk-loads
matching ORM records per type, and applies case-insensitive text matching across
multilingual metadata fields (``name``, ``label``, ``title``, ``question_text``,
``description``, ``definition``, ``notation``, ``uri``, ``slug``, and ``urn``).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from django.apps import apps
from pydantic import BaseModel

from fairwddi.exporter.bundle import extract_lang_pairs, pick_primary_text


class SearchHit(BaseModel):
    """Single resource returned by :func:`search_resources`."""

    urn: str
    resource_type: str
    origin: str
    display_name: str
    snippet: str = ""


_TEXT_FIELDS = (
    "name",
    "title",
    "label",
    "question_text",
    "description",
    "definition",
    "notation",
    "uri",
    "slug",
)


def _flatten_json_strings(val: Any, out: list[str]) -> None:
    if isinstance(val, str) and val.strip():
        out.append(val.strip())
    elif isinstance(val, dict):
        for v in val.values():
            _flatten_json_strings(v, out)
    elif isinstance(val, list):
        for item in val:
            _flatten_json_strings(item, out)


def _flatten_searchable_text(obj: Any, urn: str) -> str:
    parts: list[str] = [urn]
    if obj is None:
        return urn
    for field_name in _TEXT_FIELDS:
        val = getattr(obj, field_name, None)
        if not val:
            continue
        pairs = extract_lang_pairs(val)
        if pairs:
            parts.extend(text for _, text in pairs)
        elif isinstance(val, str):
            parts.append(val)
    meta = getattr(obj, "metadata", None)
    if isinstance(meta, dict) and meta:
        _flatten_json_strings(meta, parts)
    return " ".join(parts)


def _primary_display_and_snippet(obj: Any, urn: str) -> tuple[str, str]:
    if obj is None:
        return urn, ""
    name_pick = None
    for field_name in ("title", "name", "label", "slug", "notation"):
        val = getattr(obj, field_name, None)
        if val:
            name_pick = pick_primary_text(val)
            if name_pick:
                break
    display = name_pick[1] if name_pick else urn

    snippet = ""
    for field_name in ("question_text", "label", "description", "definition"):
        val = getattr(obj, field_name, None)
        if val:
            picked = pick_primary_text(val)
            if picked and picked[1] != display:
                snippet = picked[1]
                break
    if len(snippet) > 120:
        snippet = snippet[:117] + "..."
    return display, snippet


def search_resources(
    query: str | None = None,
    *,
    resource_types: Sequence[str] | None = None,
    origin: str | None = None,
    limit: int = 50,
) -> list[SearchHit]:
    """Search registered DDI resources by resource type(s), origin, and text substring."""
    from fairwddi.models import UrnRegistry

    qs = UrnRegistry.objects.all().order_by("resource_type", "urn")

    if resource_types:
        # Match resource types case-insensitively against registered types
        wanted_lower = {rt.strip().lower() for rt in resource_types if rt and rt.strip()}
        if wanted_lower:
            existing_types = list(
                UrnRegistry.objects.values_list("resource_type", flat=True).distinct()
            )
            matched_types = [t for t in existing_types if t.lower() in wanted_lower]
            if not matched_types:
                return []
            qs = qs.filter(resource_type__in=matched_types)

    if origin:
        qs = qs.filter(origin=origin.strip().lower())

    reg_rows = list(qs.values("urn", "resource_type", "origin"))
    if not reg_rows:
        return []

    urns_by_type: dict[str, list[str]] = {}
    for row in reg_rows:
        urns_by_type.setdefault(row["resource_type"], []).append(row["urn"])

    obj_map: dict[str, Any] = {}
    for r_type, urns in urns_by_type.items():
        try:
            model_cls = apps.get_model("fairwddi", r_type)
        except LookupError:
            continue
        obj_map.update(model_cls.objects.in_bulk(urns))

    needle = (query or "").strip().lower()
    hits: list[SearchHit] = []
    for row in reg_rows:
        urn = row["urn"]
        obj = obj_map.get(urn)
        if needle:
            haystack = _flatten_searchable_text(obj, urn).lower()
            if needle not in haystack:
                continue
        display_name, snippet = _primary_display_and_snippet(obj, urn)
        hits.append(
            SearchHit(
                urn=urn,
                resource_type=row["resource_type"],
                origin=row["origin"],
                display_name=display_name,
                snippet=snippet,
            )
        )
        if limit > 0 and len(hits) >= limit:
            break

    return hits
