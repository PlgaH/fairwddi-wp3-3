"""DDI-Lifecycle 3.3 XML serializer (`fairwddi.exporter.serializers.ddil33`).

Reuses the shared :func:`assemble_ddi_lifecycle` builder together with
``dartfx.ddi.ddilifecycle``'s XSD-derived ``codec_3_3`` (``to_ddi33_element``,
``validate_ddi33_compatibility``, and ``load_ddi33_manifest``).

Supports three packaging modes:
- ``package`` *(default)*: ``<g:ResourcePackage>`` with nested scheme/resource elements.
- ``instance``: ``<ddi:DDIInstance>`` wrapping nested ``<s:StudyUnit>`` / ``<g:ResourcePackage>``.
- ``fragment``: ``<ddi:FragmentInstance>`` with ``<ddi:TopLevelReference>`` + ``<ddi:Fragment>``.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET

from dartfx.ddi.ddilifecycle import (
    load_ddi33_manifest,
    to_ddi33_element,
    validate_ddi33_compatibility,
)
from dartfx.ddi.ddilifecycle import model_4_0_rc1 as m4

from fairwddi.exporter.bundle import ExportBundle
from fairwddi.exporter.manifest import ExportIssue, ExportManifest, ExportResult
from fairwddi.exporter.serializers.base import ExportOptions
from fairwddi.exporter.serializers.ddil_builder import assemble_ddi_lifecycle

# Map container local tag -> reference child local tags whose target CogsItem should be inlined
_INLINE_REFERENCE_TAGS: dict[str, set[str]] = {
    "DDIInstance": {"StudyUnitReference", "GroupReference", "ResourcePackageReference"},
    "ResourcePackage": {
        "OrganizationSchemeReference",
        "ConceptSchemeReference",
        "ConceptualVariableSchemeReference",
        "RepresentedVariableSchemeReference",
        "QuestionSchemeReference",
        "CategorySchemeReference",
        "CodeListSchemeReference",
        "VariableSchemeReference",
        "InstrumentSchemeReference",
        "PhysicalInstanceReference",
    },
    "StudyUnit": {
        "ConceptualComponentReference",
        "DataCollectionReference",
        "LogicalProductReference",
        "PhysicalInstanceReference",
    },
    "ConceptualComponent": {"ConceptSchemeReference", "ConceptualVariableSchemeReference"},
    "DataCollection": {"QuestionSchemeReference", "InstrumentSchemeReference"},
    "LogicalProduct": {
        "CategorySchemeReference",
        "CodeListSchemeReference",
        "RepresentedVariableSchemeReference",
        "VariableSchemeReference",
    },
    "OrganizationScheme": {"OrganizationReference"},
    "ConceptScheme": {"ConceptReference"},
    "ConceptualVariableScheme": {"ConceptualVariableReference"},
    "RepresentedVariableScheme": {"RepresentedVariableReference"},
    "QuestionScheme": {"QuestionItemReference"},
    "CategoryScheme": {"CategoryReference"},
    "CodeListScheme": {"CodeListReference"},
    "VariableScheme": {"VariableReference"},
    "InstrumentScheme": {"InstrumentReference"},
    "StatisticalSummary": {"VariableStatisticsReference"},
}


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _inline_tree(
    element: ET.Element,
    items_by_urn: dict[str, m4.CogsItem],
    *,
    strict: bool,
    inlined_urns: set[str],
    r_ns: str,
) -> None:
    """Replace structural ``*Reference`` children with full DDI 3.3 elements in place."""
    container_local = _local_name(element.tag)
    inlineable = _INLINE_REFERENCE_TAGS.get(container_local, set())

    for idx, child in enumerate(list(element)):
        child_local = _local_name(child.tag)
        if child_local in inlineable:
            urn_el = child.find(f"{{{r_ns}}}URN")
            target_urn = urn_el.text.strip() if urn_el is not None and urn_el.text else None
            if target_urn and target_urn in items_by_urn and target_urn not in inlined_urns:
                inlined_urns.add(target_urn)
                inlined_el = to_ddi33_element(items_by_urn[target_urn], strict=strict)
                _inline_tree(
                    inlined_el,
                    items_by_urn,
                    strict=strict,
                    inlined_urns=inlined_urns,
                    r_ns=r_ns,
                )
                element[idx] = inlined_el
                continue
        # Recurse into non-reference wrapper children (e.g. StatisticalSummary)
        _inline_tree(
            child,
            items_by_urn,
            strict=strict,
            inlined_urns=inlined_urns,
            r_ns=r_ns,
        )


class DdiLifecycle33Serializer:
    """Serialize an :class:`ExportBundle` to multi-namespace DDI-Lifecycle 3.3 XML."""

    canonical_spec = "ddi-l@3.3"
    default_serialization = "xml"

    def serialize(self, bundle: ExportBundle, options: ExportOptions) -> ExportResult:
        ser = (options.serialization or self.default_serialization).lower()
        if ser != "xml":
            raise ValueError(f"Unsupported DDI-L 3.3 serialization '{ser}'. Expected 'xml'.")

        manifest_data = load_ddi33_manifest()
        ddi_ns = manifest_data["namespaces"]["ddi"]
        r_ns = manifest_data["namespaces"]["r"]

        assembled = assemble_ddi_lifecycle(bundle, options, ddi33_compatible=True)

        issues: list[ExportIssue] = []
        for item in assembled.items:
            compat_issues = validate_ddi33_compatibility(item)
            for ci in compat_issues:
                issues.append(
                    ExportIssue(
                        severity="error" if options.strict else "warning",
                        code=f"ddi33_{ci.issue_type}",
                        resource_type=ci.ddi_type,
                        urn=item.urn,
                        message=ci.message,
                    )
                )

        if options.strict and any(i.severity == "error" for i in issues):
            raise ValueError(
                f"DDI-L 3.3 compatibility check failed with {len(issues)} issue(s): "
                + "; ".join(i.message for i in issues[:3])
            )

        if options.packaging == "fragment":
            root_el = ET.Element(f"{{{ddi_ns}}}FragmentInstance")
            top_ref = ET.SubElement(root_el, f"{{{ddi_ns}}}TopLevelReference")
            if assembled.root.urn:
                ET.SubElement(top_ref, f"{{{r_ns}}}URN").text = assembled.root.urn
            if assembled.root.agency:
                ET.SubElement(top_ref, f"{{{r_ns}}}Agency").text = assembled.root.agency
            if assembled.root.id:
                ET.SubElement(top_ref, f"{{{r_ns}}}ID").text = assembled.root.id
            if assembled.root.version:
                ET.SubElement(top_ref, f"{{{r_ns}}}Version").text = assembled.root.version
            ET.SubElement(top_ref, f"{{{r_ns}}}TypeOfObject").text = getattr(
                assembled.root, "_cogs_type", type(assembled.root).__name__
            )
            for item in assembled.items:
                frag = ET.SubElement(root_el, f"{{{ddi_ns}}}Fragment")
                frag.append(to_ddi33_element(item, strict=options.strict))
        else:
            root_el = to_ddi33_element(assembled.root, strict=options.strict)
            inlined: set[str] = {assembled.root.urn} if assembled.root.urn else set()
            _inline_tree(
                root_el,
                assembled.items_by_urn,
                strict=options.strict,
                inlined_urns=inlined,
                r_ns=r_ns,
            )

        if options.pretty:
            ET.indent(root_el, space="  ")

        content = ET.tostring(root_el, encoding="unicode", xml_declaration=True)
        manifest = ExportManifest(
            spec=bundle.spec,
            target_format=self.canonical_spec,
            serialization=ser,
            packaging=options.packaging,
            closure=bundle.closure,
            counts=bundle.counts(),
            total_resources=bundle.total_resources,
            issues=issues,
            validated=len(issues) == 0,
        )
        return ExportResult(
            content=content,
            media_type="application/xml",
            file_extension=".ddi33.xml",
            manifest=manifest,
        )
