"""Export manifest, diagnostic issues, and result models (`fairwddi.exporter.manifest`)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field


class ExportIssue(BaseModel):
    """Diagnostic notice, warning, or error produced during metadata export."""

    severity: Literal["info", "warning", "error"] = "warning"
    code: str
    resource_type: str | None = None
    urn: str | None = None
    message: str


class ExportManifest(BaseModel):
    """Machine-readable audit manifest describing an export operation."""

    spec: str
    target_format: str
    serialization: str
    packaging: str | None = None
    closure: Literal["full", "none"] = "full"
    counts: dict[str, int] = Field(default_factory=dict)
    total_resources: int = 0
    issues: list[ExportIssue] = Field(default_factory=list)
    validated: bool | None = None
    exported_at: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())

    @property
    def warning_count(self) -> int:
        return sum(1 for item in self.issues if item.severity == "warning")

    @property
    def error_count(self) -> int:
        return sum(1 for item in self.issues if item.severity == "error")


class ExportResult(BaseModel):
    """Complete result returned by `export_metadata`."""

    content: str
    media_type: str
    file_extension: str
    manifest: ExportManifest
    output_path: str | None = None
