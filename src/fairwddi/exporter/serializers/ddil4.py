"""DDI-Lifecycle 4.0 serializer (`fairwddi.exporter.serializers.ddil4`).

Outputs canonical DDI 4.0 RC1 ``ItemContainer`` documents in XML, JSON, or JSONL
via ``dartfx.ddi.ddilifecycle.model_4_0_rc1``.
"""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET

from dartfx.ddi.ddilifecycle import model_4_0_rc1 as m4

from fairwddi.exporter.bundle import ExportBundle
from fairwddi.exporter.manifest import ExportManifest, ExportResult
from fairwddi.exporter.serializers.base import ExportOptions
from fairwddi.exporter.serializers.ddil_builder import assemble_ddi_lifecycle


class DdiLifecycle4Serializer:
    """Serialize an :class:`ExportBundle` to DDI-Lifecycle 4.0 (XML, JSON, or JSONL)."""

    canonical_spec = "ddi-l@4.0"
    default_serialization = "xml"

    def serialize(self, bundle: ExportBundle, options: ExportOptions) -> ExportResult:
        ser = (options.serialization or self.default_serialization).lower()
        if ser not in ("xml", "json", "jsonl"):
            raise ValueError(
                f"Unsupported DDI-L 4.0 serialization '{ser}'. Expected 'xml', 'json', or 'jsonl'."
            )

        assembled = assemble_ddi_lifecycle(bundle, options, ddi33_compatible=False)
        container = m4.ItemContainer()
        container.top_level_references.append(assembled.root)
        container.items = list(assembled.items)

        if ser == "xml":
            raw_xml = container.to_xml(xml_declaration=True)
            if options.pretty:
                root_el = ET.fromstring(raw_xml)
                ET.indent(root_el, space="  ")
                content = ET.tostring(root_el, encoding="unicode", xml_declaration=True)
            else:
                content = raw_xml
            media_type = "application/xml"
            ext = ".ddi4.xml"
        elif ser == "json":
            content = container.to_json(indent=2 if options.pretty else None)
            media_type = "application/json"
            ext = ".ddi4.json"
        else:
            lines = [json.dumps(item.to_dict(), ensure_ascii=False) for item in assembled.items]
            content = "\n".join(lines) + ("\n" if lines else "")
            media_type = "application/x-ndjson"
            ext = ".ddi4.jsonl"

        manifest = ExportManifest(
            spec=bundle.spec,
            target_format=self.canonical_spec,
            serialization=ser,
            packaging=options.packaging,
            closure=bundle.closure,
            counts=bundle.counts(),
            total_resources=bundle.total_resources,
            validated=True,
        )
        return ExportResult(
            content=content,
            media_type=media_type,
            file_extension=ext,
            manifest=manifest,
        )
