"""DDI-CDI 1.1 RDF serializer (`fairwddi.exporter.serializers.ddicdi`).

Always targets the latest DDI-CDI model (``dartfx.ddi.ddicdi.model_1_1_0``) and
serializes to JSON-LD (default), Turtle, or RDF/XML via ``rdflib.Graph``.

Non-CDI survey entities (``QuestionItem``, ``QuestionScheme``, ``Instrument``,
``StudyUnit``) are recorded as informational/warning diagnostics in the
``ExportManifest`` so callers have a transparent loss report.
"""

from __future__ import annotations

from typing import Any

from dartfx.ddi.ddicdi import model_1_1_0 as cdi
from rdflib import Graph, URIRef

from fairwddi.exporter.bundle import (
    ExportBundle,
    detect_primary_language,
    extract_lang_pairs,
    pick_primary_text,
)
from fairwddi.exporter.manifest import ExportIssue, ExportManifest, ExportResult
from fairwddi.exporter.serializers.base import ExportOptions

_FORMAT_MAP: dict[str, tuple[str, str, str]] = {
    "jsonld": ("json-ld", "application/ld+json", ".cdi.jsonld"),
    "json-ld": ("json-ld", "application/ld+json", ".cdi.jsonld"),
    "turtle": ("turtle", "text/turtle", ".cdi.ttl"),
    "ttl": ("turtle", "text/turtle", ".cdi.ttl"),
    "rdfxml": ("xml", "application/rdf+xml", ".cdi.rdf"),
    "xml": ("xml", "application/rdf+xml", ".cdi.rdf"),
}


def _to_intl_string(
    val: Any,
    *,
    default_lang: str = "fr",
    filter_lang: str | None = None,
) -> cdi.InternationalString | None:
    pairs = extract_lang_pairs(val, default_lang=default_lang)
    if filter_lang:
        filtered = [p for p in pairs if p[0].lower() == filter_lang.lower()]
        if filtered:
            pairs = filtered
    if not pairs:
        return None
    return cdi.InternationalString(
        languageSpecificString=[
            cdi.LanguageString(content=text, language=lang) for lang, text in pairs if text
        ]
    )


def _to_object_names(
    val: Any,
    *,
    default_lang: str = "fr",
    filter_lang: str | None = None,
) -> list[cdi.ObjectName]:
    picked = pick_primary_text(val, preferred_lang=filter_lang, default_lang=default_lang)
    if not picked:
        return []
    return [cdi.ObjectName(name=picked[1])]


def _to_cdi_identifier(obj: Any) -> cdi.Identifier:
    return cdi.Identifier(
        ddiIdentifier=cdi.InternationalRegistrationDataIdentifier(
            registrationAuthorityIdentifier=obj.agency,
            dataIdentifier=obj.identifier,
            versionIdentifier=obj.version,
        ),
        isDdiIdentifierPersistent=True,
        isDdiIdentifierUniversallyUnique=True,
    )


class DdiCdi11Serializer:
    """Serialize an :class:`ExportBundle` to DDI-CDI 1.1 RDF (JSON-LD, Turtle, or RDF/XML)."""

    canonical_spec = "ddi-cdi@1.1"
    default_serialization = "jsonld"

    def serialize(self, bundle: ExportBundle, options: ExportOptions) -> ExportResult:
        ser_key = (options.serialization or self.default_serialization).lower()
        if ser_key not in _FORMAT_MAP:
            raise ValueError(
                f"Unsupported DDI-CDI serialization '{ser_key}'. "
                "Expected 'jsonld', 'turtle', or 'rdfxml'."
            )
        rdf_fmt, media_type, ext = _FORMAT_MAP[ser_key]
        default_lang = options.lang or detect_primary_language(bundle)
        filter_lang = options.lang

        graph = Graph()
        graph.bind("cdi", "http://ddialliance.org/Specification/DDI-CDI/1.0/RDF/")
        issues: list[ExportIssue] = []

        def _add(resource: Any) -> None:
            g = resource.to_rdf_graph()
            for triple in g:
                graph.add(triple)

        # 1. Concepts & ConceptSystems
        cdi_concepts: dict[str, URIRef] = {}
        for urn, c in bundle.concepts.items():
            cdi_c = cdi.Concept(
                id=urn,
                identifier=_to_cdi_identifier(c),
                name=_to_object_names(
                    c.label or c.notation or urn, default_lang=default_lang, filter_lang=filter_lang
                ),
                definition=_to_intl_string(
                    c.definition or c.description,
                    default_lang=default_lang,
                    filter_lang=filter_lang,
                ),
            )
            cdi_concepts[urn] = URIRef(urn)
            _add(cdi_c)

        for s_urn, cs in bundle.concept_schemes.items():
            member_concepts = [
                cdi_concepts[u]
                for u, c in bundle.concepts.items()
                if c.scheme_id == s_urn and u in cdi_concepts
            ]
            cdi_cs = cdi.ConceptSystem(
                id=s_urn,
                identifier=_to_cdi_identifier(cs),
                name=_to_object_names(cs.name, default_lang=default_lang, filter_lang=filter_lang),
                purpose=_to_intl_string(
                    cs.description, default_lang=default_lang, filter_lang=filter_lang
                ),
                has_Concept=member_concepts or None,
            )
            _add(cdi_cs)

        # 2. Categories & CategorySets
        cdi_categories: dict[str, URIRef] = {}
        for urn, cat in bundle.categories.items():
            cdi_cat = cdi.Category(
                id=urn,
                identifier=_to_cdi_identifier(cat),
                name=_to_object_names(
                    cat.name or cat.label, default_lang=default_lang, filter_lang=filter_lang
                ),
                descriptiveText=_to_intl_string(
                    cat.label or cat.description,
                    default_lang=default_lang,
                    filter_lang=filter_lang,
                ),
                uses_Concept=[cdi_concepts[cat.concept_id]]
                if cat.concept_id and cat.concept_id in cdi_concepts
                else None,
            )
            cdi_categories[urn] = URIRef(urn)
            _add(cdi_cat)

        for s_urn, cs in bundle.category_schemes.items():
            member_cats = [
                cdi_categories[u]
                for u, cat in bundle.categories.items()
                if cat.scheme_id == s_urn and u in cdi_categories
            ]
            cdi_catset = cdi.CategorySet(
                id=s_urn,
                identifier=_to_cdi_identifier(cs),
                name=_to_object_names(cs.name, default_lang=default_lang, filter_lang=filter_lang),
                purpose=_to_intl_string(
                    cs.description, default_lang=default_lang, filter_lang=filter_lang
                ),
                has_Category=member_cats or None,
            )
            _add(cdi_catset)

        # 3. CodeLists, Codes, & SubstantiveValueDomains
        cdi_value_domains: dict[str, URIRef] = {}
        for urn, cl in bundle.code_lists.items():
            cdi_code_refs: list[URIRef] = []
            for code in bundle.codes_by_list.get(urn, []):
                notation_ref: URIRef | None = None
                if code.code_value is not None:
                    notation_urn = f"{code.urn}:notation"
                    notation = cdi.Notation(
                        id=notation_urn,
                        content=cdi.TypedString(content=str(code.code_value)),
                    )
                    _add(notation)
                    notation_ref = URIRef(notation_urn)
                cdi_code = cdi.Code(
                    id=code.urn,
                    identifier=_to_cdi_identifier(code),
                    denotes=cdi_categories.get(code.category_id) if code.category_id else None,
                    uses_Notation=notation_ref,
                )
                cdi_code_refs.append(URIRef(code.urn))
                _add(cdi_code)

            cdi_cl = cdi.CodeList(
                id=urn,
                identifier=_to_cdi_identifier(cl),
                name=_to_object_names(cl.name, default_lang=default_lang, filter_lang=filter_lang),
                purpose=_to_intl_string(
                    cl.description, default_lang=default_lang, filter_lang=filter_lang
                ),
                has_Code=cdi_code_refs or None,
            )
            _add(cdi_cl)

            svd_urn = f"{urn}:svd"
            svd = cdi.SubstantiveValueDomain(
                id=svd_urn,
                takesValuesFrom=URIRef(urn),
            )
            cdi_value_domains[urn] = URIRef(svd_urn)
            _add(svd)

        # 4. Variable Cascade: ConceptualVariable -> RepresentedVariable -> InstanceVariable
        cdi_cvs: dict[str, URIRef] = {}
        for urn, cv in bundle.conceptual_variables.items():
            cdi_cv = cdi.ConceptualVariable(
                id=urn,
                identifier=_to_cdi_identifier(cv),
                name=_to_object_names(cv.name, default_lang=default_lang, filter_lang=filter_lang),
                descriptiveText=_to_intl_string(
                    cv.description or cv.label, default_lang=default_lang, filter_lang=filter_lang
                ),
                uses_Concept=[cdi_concepts[cv.concept_id]]
                if cv.concept_id and cv.concept_id in cdi_concepts
                else None,
            )
            cdi_cvs[urn] = URIRef(urn)
            _add(cdi_cv)

        cdi_rvs: dict[str, URIRef] = {}
        for urn, rv in bundle.represented_variables.items():
            cdi_rv = cdi.RepresentedVariable(
                id=urn,
                identifier=_to_cdi_identifier(rv),
                name=_to_object_names(rv.name, default_lang=default_lang, filter_lang=filter_lang),
                descriptiveText=_to_intl_string(
                    rv.description or rv.label, default_lang=default_lang, filter_lang=filter_lang
                ),
                takesSubstantiveValuesFrom_SubstantiveValueDomain=(
                    cdi_value_domains.get(rv.code_list_id) if rv.code_list_id else None
                ),
            )
            cdi_rvs[urn] = URIRef(urn)
            _add(cdi_rv)

        cdi_ivs: dict[str, URIRef] = {}
        for urn, iv in bundle.instance_variables.items():
            rv = (
                bundle.represented_variables.get(iv.represented_variable_id)
                if iv.represented_variable_id
                else None
            )
            cl_id = rv.code_list_id if rv else None
            cdi_iv = cdi.InstanceVariable(
                id=urn,
                identifier=_to_cdi_identifier(iv),
                name=_to_object_names(iv.name, default_lang=default_lang, filter_lang=filter_lang),
                descriptiveText=_to_intl_string(
                    iv.description or iv.label, default_lang=default_lang, filter_lang=filter_lang
                ),
                takesSubstantiveValuesFrom_SubstantiveValueDomain=(
                    cdi_value_domains.get(cl_id) if cl_id else None
                ),
            )
            cdi_ivs[urn] = URIRef(urn)
            _add(cdi_iv)

        # 5. VariableCollections for Variable Schemes and Groups
        for s_urn, ivs in bundle.instance_variable_schemes.items():
            members = [
                cdi_ivs[u]
                for u, iv in bundle.instance_variables.items()
                if iv.scheme_id == s_urn and u in cdi_ivs
            ]
            if members:
                vc = cdi.VariableCollection(
                    id=s_urn,
                    identifier=_to_cdi_identifier(ivs),
                    name=_to_object_names(
                        ivs.name, default_lang=default_lang, filter_lang=filter_lang
                    ),
                    has_ConceptualVariable=members,
                )
                _add(vc)

        for g_urn, grp in bundle.groups.items():
            member_vars: list[URIRef] = []
            for ref in grp.references or []:
                if not isinstance(ref, dict):
                    continue
                r_urn = ref.get("urn")
                if r_urn in cdi_ivs:
                    member_vars.append(cdi_ivs[r_urn])
                elif r_urn in cdi_rvs:
                    member_vars.append(cdi_rvs[r_urn])
                elif r_urn in cdi_cvs:
                    member_vars.append(cdi_cvs[r_urn])
            vc = cdi.VariableCollection(
                id=g_urn,
                identifier=_to_cdi_identifier(grp),
                name=_to_object_names(grp.name, default_lang=default_lang, filter_lang=filter_lang),
                purpose=_to_intl_string(
                    grp.description, default_lang=default_lang, filter_lang=filter_lang
                ),
                has_ConceptualVariable=member_vars or None,
            )
            _add(vc)

        # 6. WideDataSet for Datafiles
        dfv_by_df: dict[str, list[Any]] = {}
        for dfv in bundle.datafile_variables:
            dfv_by_df.setdefault(dfv.datafile_id, []).append(dfv)

        for df_urn, df in bundle.datafiles.items():
            df_ivs = [
                cdi_ivs[dfv.instance_variable_id]
                for dfv in dfv_by_df.get(df_urn, [])
                if dfv.instance_variable_id in cdi_ivs
            ]
            wds = cdi.WideDataSet(
                id=df_urn,
                identifier=_to_cdi_identifier(df),
                name=_to_object_names(
                    df.name or df.file_name, default_lang=default_lang, filter_lang=filter_lang
                ),
                recordCount=df.case_count,
                has_InstanceVariable=df_ivs or None,
            )
            _add(wds)

        # 7. Organizations
        for org_urn, org in bundle.organizations.items():
            cdi_org = cdi.Organization(
                id=org_urn,
                identifier=_to_cdi_identifier(org),
            )
            _add(cdi_org)

        # 8. Transparent loss diagnostics for survey-instrument entities not native to DDI-CDI
        if bundle.question_items:
            issues.append(
                ExportIssue(
                    severity="warning",
                    code="cdi_unmapped_resource",
                    resource_type="QuestionItem",
                    message=(
                        f"{len(bundle.question_items)} QuestionItem(s) omitted: "
                        "DDI-CDI 1.1 does not natively model survey questionnaire items."
                    ),
                )
            )
        if bundle.instruments:
            issues.append(
                ExportIssue(
                    severity="warning",
                    code="cdi_unmapped_resource",
                    resource_type="Instrument",
                    message=(
                        f"{len(bundle.instruments)} Instrument(s) omitted: "
                        "DDI-CDI 1.1 does not natively model data collection instruments."
                    ),
                )
            )

        validated: bool | None = None
        if options.validate_output:
            from dartfx.ddi.ddicdi.utils import shacl_validate_ddi_cdi

            conforms, _results_graph, results_text = shacl_validate_ddi_cdi(graph)
            validated = bool(conforms)
            if not conforms and results_text:
                issues.append(
                    ExportIssue(
                        severity="warning",
                        code="cdi_shacl_violation",
                        message=results_text.strip()[:500],
                    )
                )

        content = graph.serialize(format=rdf_fmt)
        manifest = ExportManifest(
            spec=bundle.spec,
            target_format=self.canonical_spec,
            serialization=ser_key,
            packaging=None,
            closure=bundle.closure,
            counts=bundle.counts(),
            total_resources=bundle.total_resources,
            issues=issues,
            validated=validated,
        )
        return ExportResult(
            content=content,
            media_type=media_type,
            file_extension=ext,
            manifest=manifest,
        )
