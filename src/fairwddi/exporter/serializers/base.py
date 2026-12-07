"""Base exporter options and serializer protocol (`fairwddi.exporter.serializers.base`)."""

from __future__ import annotations

from typing import Literal, Protocol

from pydantic import BaseModel

from fairwddi.exporter.bundle import ExportBundle
from fairwddi.exporter.manifest import ExportResult


class ExportOptions(BaseModel):
    """Shared configuration options across all metadata exporters."""

    serialization: str | None = None
    packaging: Literal["package", "instance", "fragment"] = "package"
    closure: Literal["full", "none"] = "full"
    lang: str | None = None
    multilingual: bool = False
    pretty: bool = True
    strict: bool = False
    validate_output: bool = False
    profile: str = "recommended"
    agency: str | None = None
    base_uri: str | None = None


class MetadataSerializer(Protocol):
    """Protocol implemented by every target-standard serializer."""

    canonical_spec: str
    default_serialization: str

    def serialize(self, bundle: ExportBundle, options: ExportOptions) -> ExportResult:
        """Serialize ``bundle`` according to ``options`` and return an :class:`ExportResult`."""
        ...
