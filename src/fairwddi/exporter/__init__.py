"""FAIRwDDI multi-standard metadata export package (`fairwddi.exporter`).

Supports exporting any resolved resource set (``group:``, ``scheme:``, ``study:``,
``batch:``, ``bank``, ``urn:``) to:
- **DDI-Lifecycle 4.0** (``ddil4`` / ``ddi-l@4.0``) — XML, JSON, JSONL
- **DDI-Lifecycle 3.3** (``ddil33`` / ``ddi-l@3.3``) — XML
  (``ResourcePackage``, ``DDIInstance``, ``FragmentInstance``)
- **DDI-Codebook 2.6** (``ddic26`` / ``ddi-c@2.6``) — XML (StudyUnit-scoped)
- **DDI-CDI 1.1** (``ddicdi`` / ``ddi-cdi@1.1``) — JSON-LD, Turtle, RDF/XML
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from fairwddi.exporter.bundle import ExportBundle, build_export_bundle
from fairwddi.exporter.manifest import ExportIssue, ExportManifest, ExportResult
from fairwddi.exporter.serializers.base import ExportOptions, MetadataSerializer
from fairwddi.exporter.serializers.ddic26 import DdiCodebook26Serializer
from fairwddi.exporter.serializers.ddicdi import DdiCdi11Serializer
from fairwddi.exporter.serializers.ddil4 import DdiLifecycle4Serializer
from fairwddi.exporter.serializers.ddil33 import DdiLifecycle33Serializer

_FORMAT_ALIASES: dict[str, str] = {
    "ddil4": "ddi-l@4.0",
    "ddil-4": "ddi-l@4.0",
    "ddi-l": "ddi-l@4.0",
    "ddi-l@4.0": "ddi-l@4.0",
    "ddi4": "ddi-l@4.0",
    "ddil33": "ddi-l@3.3",
    "ddil-3.3": "ddi-l@3.3",
    "ddi-l@3.3": "ddi-l@3.3",
    "ddi33": "ddi-l@3.3",
    "ddic26": "ddi-c@2.6",
    "ddic": "ddi-c@2.6",
    "ddi-c": "ddi-c@2.6",
    "ddi-c@2.6": "ddi-c@2.6",
    "ddicdi": "ddi-cdi@1.1",
    "cdi": "ddi-cdi@1.1",
    "ddi-cdi": "ddi-cdi@1.1",
    "ddi-cdi@1.1": "ddi-cdi@1.1",
}

_SERIALIZERS: dict[str, MetadataSerializer] = {
    "ddi-l@4.0": DdiLifecycle4Serializer(),
    "ddi-l@3.3": DdiLifecycle33Serializer(),
    "ddi-c@2.6": DdiCodebook26Serializer(),
    "ddi-cdi@1.1": DdiCdi11Serializer(),
}


def normalize_target_format(target: str) -> str:
    """Resolve short aliases and ``SpecRef`` strings to canonical target format IDs."""
    key = (target or "").strip().lower()
    if key not in _FORMAT_ALIASES:
        supported = ", ".join(sorted(_SERIALIZERS.keys()))
        raise ValueError(
            f"Unsupported export format '{target}'. Supported targets: {supported} "
            "(aliases: ddil4, ddil33, ddic26, ddicdi)."
        )
    return _FORMAT_ALIASES[key]


def export_metadata(
    spec: str,
    target_format: str = "ddil4",
    *,
    serialization: str | None = None,
    packaging: Literal["package", "instance", "fragment"] = "package",
    closure: Literal["full", "none"] = "full",
    lang: str | None = None,
    multilingual: bool = False,
    pretty: bool = True,
    strict: bool = False,
    validate_output: bool = False,
    profile: str = "recommended",
    agency: str | None = None,
    output_path: str | Path | None = None,
) -> ExportResult:
    """Resolve ``spec``, hydrate an :class:`ExportBundle`, serialize, and optionally save."""
    canonical = normalize_target_format(target_format)
    serializer = _SERIALIZERS[canonical]
    options = ExportOptions(
        serialization=serialization,
        packaging=packaging,
        closure=closure,
        lang=lang,
        multilingual=multilingual,
        pretty=pretty,
        strict=strict,
        validate_output=validate_output,
        profile=profile,
        agency=agency,
    )
    bundle = build_export_bundle(spec, closure=closure)
    result = serializer.serialize(bundle, options)

    if output_path is not None:
        dest = Path(output_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(result.content, encoding="utf-8")
        result.output_path = str(dest)

    return result


__all__ = [
    "ExportBundle",
    "ExportIssue",
    "ExportManifest",
    "ExportOptions",
    "ExportResult",
    "build_export_bundle",
    "export_metadata",
    "normalize_target_format",
]
