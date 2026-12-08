"""Shared DDI-Lifecycle assembler (`ExportBundle -> model_4_0_rc1`).

Produces a canonical ``model_4_0_rc1`` object graph (root container + ordered list of
all ``CogsItem`` resources) that is consumed by both:
- :mod:`fairwddi.exporter.serializers.ddil4` (DDI-L 4.0 XML / JSON / JSONL)
- :mod:`fairwddi.exporter.serializers.ddil33` (DDI-L 3.3 XML via ``codec_3_3``)
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any

from dartfx.ddi.ddilifecycle import model_4_0_rc1 as m4

from fairwddi.exporter.bundle import ExportBundle, detect_primary_language, extract_lang_pairs
from fairwddi.exporter.serializers.base import ExportOptions
from fairwddi.utils.urn import slugify


def _default_agency(bundle: ExportBundle, options: ExportOptions) -> str:
    if options.agency:
        return options.agency
    for su in bundle.study_units.values():
        return su.agency
    for grp in bundle.groups.values():
        return grp.agency
    for iv in bundle.instance_variables.values():
        return iv.agency
    for rv in bundle.represented_variables.values():
        return rv.agency
    for qi in bundle.question_items.values():
        return qi.agency
    for cs in bundle.concept_schemes.values():
        return cs.agency
    return os.getenv("DDI_AGENCY", "fr.cdsp")


def _to_lang_strings(
    val: Any,
    *,
    default_lang: str = "fr",
    filter_lang: str | None = None,
) -> list[m4.LangString]:
    pairs = extract_lang_pairs(val, default_lang=default_lang)
    if filter_lang:
        filtered = [p for p in pairs if p[0].lower() == filter_lang.lower()]
        if filtered:
            pairs = filtered
    return [m4.LangString(language=lang, value=text) for lang, text in pairs if text]


def _to_user_attribute_pairs(ext_attrs: Any) -> list[m4.StandardKeyValuePairType]:
    if not isinstance(ext_attrs, list):
        return []
    pairs: list[m4.StandardKeyValuePairType] = []
    for item in ext_attrs:
        if not isinstance(item, dict):
            continue
        key = item.get("type") or item.get("key")
        val = item.get("value")
        if key is None or val is None:
            continue
        pairs.append(
            m4.StandardKeyValuePairType(
                attribute_key=m4.CodeValueType(string_value=str(key)),
                attribute_value=m4.CodeValueType(string_value=str(val)),
            )
        )
    return pairs


def _to_cogs_date(raw: Any) -> m4.CogsDate | None:
    """Parse an ISO-8601 date, year-month, or year string into ``m4.CogsDate``."""
    if not raw:
        return None
    txt = str(raw).strip()
    if not txt:
        return None
    try:
        return m4.CogsDate(value=date.fromisoformat(txt[:10]))
    except ValueError:
        pass
    parts = txt.split("-")
    if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
        try:
            return m4.CogsDate(value=m4.GYearMonth(year=int(parts[0]), month=int(parts[1])))
        except Exception:
            pass
    if len(parts) == 1 and parts[0].isdigit() and len(parts[0]) == 4:
        try:
            return m4.CogsDate(value=m4.GYear(year=int(parts[0])))
        except Exception:
            pass
    return None


def _ident_kwargs(obj: Any) -> dict[str, Any]:
    return {
        "urn": obj.urn,
        "agency": obj.agency,
        "id": obj.identifier,
        "version": obj.version,
    }


def _synth_ident(agency: str, obj_id: str, version: str = "1.0.0") -> dict[str, str]:
    return {
        "urn": f"urn:ddi:{agency}:{obj_id}:{version}",
        "agency": agency,
        "id": obj_id,
        "version": version,
    }


@dataclass
class AssembledDdiLifecycle:
    """Result of assembling an :class:`ExportBundle` into ``model_4_0_rc1`` items."""

    root: m4.CogsItem
    items: list[m4.CogsItem] = field(default_factory=list)
    items_by_urn: dict[str, m4.CogsItem] = field(default_factory=dict)
    default_lang: str = "fr"


def assemble_ddi_lifecycle(
    bundle: ExportBundle,
    options: ExportOptions,
    *,
    ddi33_compatible: bool = False,
) -> AssembledDdiLifecycle:
    """Assemble ``bundle`` into a complete ``model_4_0_rc1`` graph.

    Parameters
    ----------
    bundle:
        Hydrated :class:`ExportBundle`.
    options:
        Export options (``packaging``, ``lang``, ``agency``).
    ddi33_compatible:
        When ``True``, avoids populating DDI 4.0-only fields (such as
        ``Concept.broader_reference``) so the resulting graph validates cleanly
        against DDI-Lifecycle 3.3.
    """
    agency = _default_agency(bundle, options)
    default_lang = options.lang or detect_primary_language(bundle)
    filter_lang = options.lang
    slug = slugify(bundle.label or "export", max_len=48)

    items: list[m4.CogsItem] = []
    items_by_urn: dict[str, m4.CogsItem] = {}

    def _register(item: m4.CogsItem) -> m4.CogsItem:
        if item.urn and item.urn not in items_by_urn:
            items_by_urn[item.urn] = item
            items.append(item)
        return item

    # 1. Organizations
    m4_orgs: dict[str, m4.Organization] = {}
    for urn, org in bundle.organizations.items():
        name_ls = _to_lang_strings(org.name, default_lang=default_lang, filter_lang=filter_lang)
        org_ident = (
            m4.OrganizationIdentificationType(
                organization_name=[m4.OrganizationNameType(multilingual_string_value=name_ls)]
            )
            if name_ls
            else None
        )
        m4_org = m4.Organization(
            **_ident_kwargs(org),
            organization_identification=org_ident,
            user_attribute_pair=_to_user_attribute_pairs(org.extended_attributes),
        )
        m4_orgs[urn] = m4_org
        _register(m4_org)

    m4_org_schemes: list[m4.OrganizationScheme] = []
    if m4_orgs:
        org_scheme = m4.OrganizationScheme(
            **_synth_ident(agency, f"OrganizationScheme-{slug}"),
            organization_scheme_name=[m4.LangString(language=default_lang, value="Organizations")],
            organization_reference=list(m4_orgs.values()),
        )
        m4_org_schemes.append(org_scheme)
        _register(org_scheme)

    # 2. Concepts & ConceptSchemes
    m4_concepts: dict[str, m4.Concept] = {}
    for urn, c in bundle.concepts.items():
        uaps = _to_user_attribute_pairs(c.extended_attributes)
        if c.uri:
            uaps.append(
                m4.StandardKeyValuePairType(
                    attribute_key=m4.CodeValueType(string_value="uri"),
                    attribute_value=m4.CodeValueType(string_value=c.uri),
                )
            )
        if c.vocabulary:
            uaps.append(
                m4.StandardKeyValuePairType(
                    attribute_key=m4.CodeValueType(string_value="vocabulary"),
                    attribute_value=m4.CodeValueType(string_value=c.vocabulary),
                )
            )
        if c.notation:
            uaps.append(
                m4.StandardKeyValuePairType(
                    attribute_key=m4.CodeValueType(string_value="notation"),
                    attribute_value=m4.CodeValueType(string_value=c.notation),
                )
            )
        desc = _to_lang_strings(
            c.definition or c.description, default_lang=default_lang, filter_lang=filter_lang
        )
        m4_c = m4.Concept(
            **_ident_kwargs(c),
            label=_to_lang_strings(c.label, default_lang=default_lang, filter_lang=filter_lang),
            description=desc,
            user_attribute_pair=uaps,
        )
        m4_concepts[urn] = m4_c
        _register(m4_c)

    # Wire Concept parent links (broader_reference is 4.0-only; subclass_of_reference works in 3.3)
    for urn, c in bundle.concepts.items():
        if c.parent_id and c.parent_id in m4_concepts:
            parent_m4 = m4_concepts[c.parent_id]
            if ddi33_compatible:
                m4_concepts[urn].subclass_of_reference = [parent_m4]
            else:
                m4_concepts[urn].broader_reference = [parent_m4]

    m4_concept_schemes: dict[str, m4.ConceptScheme] = {}
    grouped_concepts: dict[str | None, list[m4.Concept]] = {}
    for urn, c in bundle.concepts.items():
        grouped_concepts.setdefault(c.scheme_id, []).append(m4_concepts[urn])

    for s_urn, cs in bundle.concept_schemes.items():
        m4_cs = m4.ConceptScheme(
            **_ident_kwargs(cs),
            concept_scheme_name=_to_lang_strings(
                cs.name, default_lang=default_lang, filter_lang=filter_lang
            ),
            description=_to_lang_strings(
                cs.description, default_lang=default_lang, filter_lang=filter_lang
            ),
            concept_reference=grouped_concepts.pop(s_urn, []),
            user_attribute_pair=_to_user_attribute_pairs(cs.extended_attributes),
        )
        m4_concept_schemes[s_urn] = m4_cs
        _register(m4_cs)

    orphan_concepts = [c for bucket in grouped_concepts.values() for c in bucket]
    if orphan_concepts:
        synth_cs = m4.ConceptScheme(
            **_synth_ident(agency, f"ConceptScheme-{slug}"),
            concept_scheme_name=[m4.LangString(language=default_lang, value="Concepts")],
            concept_reference=orphan_concepts,
        )
        m4_concept_schemes[synth_cs.urn or ""] = synth_cs
        _register(synth_cs)

    # 3. Categories & CategorySchemes
    m4_categories: dict[str, m4.Category] = {}
    for urn, cat in bundle.categories.items():
        concept_ref = (
            m4_concepts[cat.concept_id]
            if cat.concept_id and cat.concept_id in m4_concepts
            else None
        )
        m4_cat = m4.Category(
            **_ident_kwargs(cat),
            category_name=_to_lang_strings(
                cat.name, default_lang=default_lang, filter_lang=filter_lang
            ),
            label=_to_lang_strings(cat.label, default_lang=default_lang, filter_lang=filter_lang),
            description=_to_lang_strings(
                cat.description, default_lang=default_lang, filter_lang=filter_lang
            ),
            concept_reference=concept_ref,
            is_missing=bool(cat.is_missing) if cat.is_missing is not None else None,
            user_attribute_pair=_to_user_attribute_pairs(cat.extended_attributes),
        )
        m4_categories[urn] = m4_cat
        _register(m4_cat)

    m4_cat_schemes: dict[str, m4.CategoryScheme] = {}
    grouped_cats: dict[str | None, list[m4.Category]] = {}
    for urn, cat in bundle.categories.items():
        grouped_cats.setdefault(cat.scheme_id, []).append(m4_categories[urn])

    for s_urn, cs in bundle.category_schemes.items():
        m4_cs = m4.CategoryScheme(
            **_ident_kwargs(cs),
            category_scheme_name=_to_lang_strings(
                cs.name, default_lang=default_lang, filter_lang=filter_lang
            ),
            description=_to_lang_strings(
                cs.description, default_lang=default_lang, filter_lang=filter_lang
            ),
            category_reference=grouped_cats.pop(s_urn, []),
            user_attribute_pair=_to_user_attribute_pairs(cs.extended_attributes),
        )
        m4_cat_schemes[s_urn] = m4_cs
        _register(m4_cs)

    orphan_cats = [c for bucket in grouped_cats.values() for c in bucket]
    if orphan_cats:
        synth_cats = m4.CategoryScheme(
            **_synth_ident(agency, f"CategoryScheme-{slug}"),
            category_scheme_name=[m4.LangString(language=default_lang, value="Categories")],
            category_reference=orphan_cats,
        )
        m4_cat_schemes[synth_cats.urn or ""] = synth_cats
        _register(synth_cats)

    # 4. CodeLists & CodeListScheme
    m4_code_lists: dict[str, m4.CodeList] = {}
    for urn, cl in bundle.code_lists.items():
        m4_codes: list[m4.CodeType] = []
        for code in bundle.codes_by_list.get(urn, []):
            cat_ref = m4_categories.get(code.category_id) if code.category_id else None
            m4_codes.append(
                m4.CodeType(
                    **_ident_kwargs(code),
                    category_reference=cat_ref,
                    value=m4.ValueType(string_value=str(code.code_value))
                    if code.code_value is not None
                    else None,
                    user_attribute_pair=_to_user_attribute_pairs(code.extended_attributes),
                )
            )
        cat_scheme_ref = (
            m4_cat_schemes[cl.scheme_id]
            if cl.scheme_id and cl.scheme_id in m4_cat_schemes
            else None
        )
        m4_cl = m4.CodeList(
            **_ident_kwargs(cl),
            code_list_name=_to_lang_strings(
                cl.name, default_lang=default_lang, filter_lang=filter_lang
            ),
            description=_to_lang_strings(
                cl.description, default_lang=default_lang, filter_lang=filter_lang
            ),
            category_scheme_reference=cat_scheme_ref,
            code=m4_codes,
            user_attribute_pair=_to_user_attribute_pairs(cl.extended_attributes),
        )
        m4_code_lists[urn] = m4_cl
        _register(m4_cl)

    m4_cl_schemes: list[m4.CodeListScheme] = []
    if m4_code_lists:
        cl_scheme = m4.CodeListScheme(
            **_synth_ident(agency, f"CodeListScheme-{slug}"),
            code_list_scheme_name=[m4.LangString(language=default_lang, value="CodeLists")],
            code_list_reference=list(m4_code_lists.values()),
        )
        m4_cl_schemes.append(cl_scheme)
        _register(cl_scheme)

    # 5. QuestionItems & QuestionSchemes
    m4_questions: dict[str, m4.QuestionItem] = {}
    for urn, qi in bundle.question_items.items():
        qtext_ls = _to_lang_strings(
            qi.question_text, default_lang=default_lang, filter_lang=filter_lang
        )
        dyn_texts: list[m4.DynamicTextType] = []
        for ls in qtext_ls:
            dyn_texts.append(
                m4.DynamicTextType(
                    audience_language=ls.language,
                    text_content=[m4.LiteralTextType(text=[ls])],
                )
            )
        resp_domain = None
        if qi.code_list_id and qi.code_list_id in m4_code_lists:
            resp_domain = m4.CodeDomainType(code_list_reference=m4_code_lists[qi.code_list_id])
        m4_qi = m4.QuestionItem(
            **_ident_kwargs(qi),
            question_item_name=_to_lang_strings(
                qi.name, default_lang=default_lang, filter_lang=filter_lang
            ),
            question_text=dyn_texts,
            response_domain=resp_domain,
            user_attribute_pair=_to_user_attribute_pairs(qi.extended_attributes),
        )
        m4_questions[urn] = m4_qi
        _register(m4_qi)

    m4_q_schemes: dict[str, m4.QuestionScheme] = {}
    grouped_qs: dict[str | None, list[m4.QuestionItem]] = {}
    for urn, qi in bundle.question_items.items():
        grouped_qs.setdefault(qi.scheme_id, []).append(m4_questions[urn])

    for s_urn, qs in bundle.question_schemes.items():
        m4_qs = m4.QuestionScheme(
            **_ident_kwargs(qs),
            question_scheme_name=_to_lang_strings(
                qs.name, default_lang=default_lang, filter_lang=filter_lang
            ),
            description=_to_lang_strings(
                qs.description, default_lang=default_lang, filter_lang=filter_lang
            ),
            question_item_reference=grouped_qs.pop(s_urn, []),
            user_attribute_pair=_to_user_attribute_pairs(qs.extended_attributes),
        )
        m4_q_schemes[s_urn] = m4_qs
        _register(m4_qs)

    orphan_qs = [q for bucket in grouped_qs.values() for q in bucket]
    if orphan_qs:
        synth_qs = m4.QuestionScheme(
            **_synth_ident(agency, f"QuestionScheme-{slug}"),
            question_scheme_name=[m4.LangString(language=default_lang, value="Questions")],
            question_item_reference=orphan_qs,
        )
        m4_q_schemes[synth_qs.urn or ""] = synth_qs
        _register(synth_qs)

    # 6. ConceptualVariables & ConceptualVariableSchemes
    m4_cvs: dict[str, m4.ConceptualVariable] = {}
    for urn, cv in bundle.conceptual_variables.items():
        concept_ref = (
            m4_concepts[cv.concept_id] if cv.concept_id and cv.concept_id in m4_concepts else None
        )
        m4_cv = m4.ConceptualVariable(
            **_ident_kwargs(cv),
            conceptual_variable_name=_to_lang_strings(
                cv.name, default_lang=default_lang, filter_lang=filter_lang
            ),
            label=_to_lang_strings(cv.label, default_lang=default_lang, filter_lang=filter_lang),
            description=_to_lang_strings(
                cv.description, default_lang=default_lang, filter_lang=filter_lang
            ),
            concept_reference=concept_ref,
            user_attribute_pair=_to_user_attribute_pairs(cv.extended_attributes),
        )
        m4_cvs[urn] = m4_cv
        _register(m4_cv)

    m4_cv_schemes: dict[str, m4.ConceptualVariableScheme] = {}
    grouped_cvs: dict[str | None, list[m4.ConceptualVariable]] = {}
    for urn, cv in bundle.conceptual_variables.items():
        grouped_cvs.setdefault(cv.scheme_id, []).append(m4_cvs[urn])

    for s_urn, cvs in bundle.conceptual_variable_schemes.items():
        m4_cvs_scheme = m4.ConceptualVariableScheme(
            **_ident_kwargs(cvs),
            conceptual_variable_scheme_name=_to_lang_strings(
                cvs.name, default_lang=default_lang, filter_lang=filter_lang
            ),
            description=_to_lang_strings(
                cvs.description, default_lang=default_lang, filter_lang=filter_lang
            ),
            conceptual_variable_reference=grouped_cvs.pop(s_urn, []),
            user_attribute_pair=_to_user_attribute_pairs(cvs.extended_attributes),
        )
        m4_cv_schemes[s_urn] = m4_cvs_scheme
        _register(m4_cvs_scheme)

    orphan_cvs = [cv for bucket in grouped_cvs.values() for cv in bucket]
    if orphan_cvs:
        synth_cvs = m4.ConceptualVariableScheme(
            **_synth_ident(agency, f"ConceptualVariableScheme-{slug}"),
            conceptual_variable_scheme_name=[
                m4.LangString(language=default_lang, value="ConceptualVariables")
            ],
            conceptual_variable_reference=orphan_cvs,
        )
        m4_cv_schemes[synth_cvs.urn or ""] = synth_cvs
        _register(synth_cvs)

    # 7. RepresentedVariables & RepresentedVariableSchemes
    rv_to_qis: dict[str, list[m4.QuestionItem]] = {}
    for qv in bundle.question_variables:
        if qv.question_item_id in m4_questions and qv.represented_variable_id:
            rv_to_qis.setdefault(qv.represented_variable_id, []).append(
                m4_questions[qv.question_item_id]
            )

    m4_rvs: dict[str, m4.RepresentedVariable] = {}
    for urn, rv in bundle.represented_variables.items():
        cv_ref = (
            m4_cvs[rv.conceptual_variable_id]
            if rv.conceptual_variable_id and rv.conceptual_variable_id in m4_cvs
            else None
        )
        val_rep = None
        if rv.code_list_id and rv.code_list_id in m4_code_lists:
            val_rep = m4.CodeRepresentationBaseType(
                code_list_reference=m4_code_lists[rv.code_list_id]
            )
        m4_rv = m4.RepresentedVariable(
            **_ident_kwargs(rv),
            represented_variable_name=_to_lang_strings(
                rv.name, default_lang=default_lang, filter_lang=filter_lang
            ),
            label=_to_lang_strings(rv.label, default_lang=default_lang, filter_lang=filter_lang),
            description=_to_lang_strings(
                rv.description, default_lang=default_lang, filter_lang=filter_lang
            ),
            conceptual_variable_reference=cv_ref,
            value_representation=val_rep,
            user_attribute_pair=_to_user_attribute_pairs(rv.extended_attributes),
        )
        m4_rvs[urn] = m4_rv
        _register(m4_rv)

    # Back-link QuestionItem -> RepresentedVariable where associated
    for rv_urn, qis in rv_to_qis.items():
        if rv_urn in m4_rvs:
            for q in qis:
                if m4_rvs[rv_urn] not in q.represented_variable_reference:
                    q.represented_variable_reference.append(m4_rvs[rv_urn])

    m4_rv_schemes: dict[str, m4.RepresentedVariableScheme] = {}
    grouped_rvs: dict[str | None, list[m4.RepresentedVariable]] = {}
    for urn, rv in bundle.represented_variables.items():
        grouped_rvs.setdefault(rv.scheme_id, []).append(m4_rvs[urn])

    for s_urn, rvs in bundle.represented_variable_schemes.items():
        m4_rvs_scheme = m4.RepresentedVariableScheme(
            **_ident_kwargs(rvs),
            represented_variable_scheme_name=_to_lang_strings(
                rvs.name, default_lang=default_lang, filter_lang=filter_lang
            ),
            description=_to_lang_strings(
                rvs.description, default_lang=default_lang, filter_lang=filter_lang
            ),
            represented_variable_reference=grouped_rvs.pop(s_urn, []),
            user_attribute_pair=_to_user_attribute_pairs(rvs.extended_attributes),
        )
        m4_rv_schemes[s_urn] = m4_rvs_scheme
        _register(m4_rvs_scheme)

    orphan_rvs = [rv for bucket in grouped_rvs.values() for rv in bucket]
    if orphan_rvs:
        synth_rvs = m4.RepresentedVariableScheme(
            **_synth_ident(agency, f"RepresentedVariableScheme-{slug}"),
            represented_variable_scheme_name=[
                m4.LangString(language=default_lang, value="RepresentedVariables")
            ],
            represented_variable_reference=orphan_rvs,
        )
        m4_rv_schemes[synth_rvs.urn or ""] = synth_rvs
        _register(synth_rvs)

    # 8. InstanceVariables (DDI-L Variable) & VariableSchemes
    m4_vars: dict[str, m4.Variable] = {}
    for urn, iv in bundle.instance_variables.items():
        rv_ref = (
            m4_rvs[iv.represented_variable_id]
            if iv.represented_variable_id and iv.represented_variable_id in m4_rvs
            else None
        )
        cv_ref = rv_ref.conceptual_variable_reference if rv_ref else None
        q_refs = list(rv_to_qis.get(iv.represented_variable_id or "", []))
        var_rep = None
        if rv_ref and rv_ref.value_representation is not None:
            var_rep = m4.VariableRepresentationType(
                value_representation=rv_ref.value_representation
            )
        m4_var = m4.Variable(
            **_ident_kwargs(iv),
            variable_name=_to_lang_strings(
                iv.name, default_lang=default_lang, filter_lang=filter_lang
            ),
            label=_to_lang_strings(iv.label, default_lang=default_lang, filter_lang=filter_lang),
            description=_to_lang_strings(
                iv.description, default_lang=default_lang, filter_lang=filter_lang
            ),
            represented_variable_reference=rv_ref,
            conceptual_variable_reference=cv_ref,
            question_reference=q_refs,
            variable_representation=var_rep,
            user_attribute_pair=_to_user_attribute_pairs(iv.extended_attributes),
        )
        m4_vars[urn] = m4_var
        _register(m4_var)

    m4_var_schemes: dict[str, m4.VariableScheme] = {}
    grouped_vars: dict[str | None, list[m4.Variable]] = {}
    for urn, iv in bundle.instance_variables.items():
        grouped_vars.setdefault(iv.scheme_id, []).append(m4_vars[urn])

    for s_urn, ivs in bundle.instance_variable_schemes.items():
        m4_vs = m4.VariableScheme(
            **_ident_kwargs(ivs),
            variable_scheme_name=_to_lang_strings(
                ivs.name, default_lang=default_lang, filter_lang=filter_lang
            ),
            description=_to_lang_strings(
                ivs.description, default_lang=default_lang, filter_lang=filter_lang
            ),
            variable_reference=grouped_vars.pop(s_urn, []),
            user_attribute_pair=_to_user_attribute_pairs(ivs.extended_attributes),
        )
        m4_var_schemes[s_urn] = m4_vs
        _register(m4_vs)

    orphan_vars = [v for bucket in grouped_vars.values() for v in bucket]
    if orphan_vars:
        synth_vs = m4.VariableScheme(
            **_synth_ident(agency, f"VariableScheme-{slug}"),
            variable_scheme_name=[m4.LangString(language=default_lang, value="Variables")],
            variable_reference=orphan_vars,
        )
        m4_var_schemes[synth_vs.urn or ""] = synth_vs
        _register(synth_vs)

    # 9. Instruments & InstrumentScheme
    m4_instruments: dict[str, m4.Instrument] = {}
    for urn, inst in bundle.instruments.items():
        m4_inst = m4.Instrument(
            **_ident_kwargs(inst),
            instrument_name=_to_lang_strings(
                inst.name, default_lang=default_lang, filter_lang=filter_lang
            ),
            label=_to_lang_strings(inst.label, default_lang=default_lang, filter_lang=filter_lang),
            description=_to_lang_strings(
                inst.description, default_lang=default_lang, filter_lang=filter_lang
            ),
            user_attribute_pair=_to_user_attribute_pairs(inst.extended_attributes),
        )
        m4_instruments[urn] = m4_inst
        _register(m4_inst)

    m4_inst_schemes: list[m4.InstrumentScheme] = []
    if m4_instruments:
        inst_scheme = m4.InstrumentScheme(
            **_synth_ident(agency, f"InstrumentScheme-{slug}"),
            instrument_scheme_name=[m4.LangString(language=default_lang, value="Instruments")],
            instrument_reference=list(m4_instruments.values()),
        )
        m4_inst_schemes.append(inst_scheme)
        _register(inst_scheme)

    # 10. PhysicalInstances (Datafiles + VariableStatistics)
    dfv_by_df: dict[str, list[Any]] = {}
    for dfv in bundle.datafile_variables:
        dfv_by_df.setdefault(dfv.datafile_id, []).append(dfv)

    freq_by_df_iv: dict[tuple[str, str], list[Any]] = {}
    for freq in bundle.frequencies:
        freq_by_df_iv.setdefault((freq.datafile_id, freq.instance_variable_id), []).append(freq)

    m4_phys_instances: dict[str, m4.PhysicalInstance] = {}
    phys_by_study: dict[str, list[m4.PhysicalInstance]] = {}
    for urn, df in bundle.datafiles.items():
        var_stats_list: list[m4.VariableStatistics] = []
        for idx, dfv in enumerate(dfv_by_df.get(urn, []), start=1):
            iv_m4 = m4_vars.get(dfv.instance_variable_id)
            if iv_m4 is None:
                continue
            sum_stats: list[m4.SummaryStatisticType] = []
            if isinstance(dfv.statistics, dict):
                for stat_key, stat_val in dfv.statistics.items():
                    if isinstance(stat_val, (int, float)) and not isinstance(stat_val, bool):
                        sum_stats.append(
                            m4.SummaryStatisticType(
                                type_of_summary_statistic=m4.CodeValueType(
                                    string_value=str(stat_key)
                                ),
                                statistic=m4.StatisticType(decimal_value=Decimal(str(stat_val))),
                            )
                        )
            cat_stats_unfiltered: list[m4.UnfilteredCategoryStatisticsType] = []
            freqs = freq_by_df_iv.get((urn, dfv.instance_variable_id), [])
            if freqs:
                var_cats: list[m4.VariableCategoryType] = []
                for fr in freqs:
                    var_cats.append(
                        m4.VariableCategoryType(
                            category_value=m4.CategoryValueType(
                                value=m4.ValueType(string_value=str(fr.code_value))
                            ),
                            category_statistic=[
                                m4.CategoryStatisticType(
                                    type_of_category_statistic=m4.CodeValueType(
                                        string_value="Frequency"
                                    ),
                                    statistic=m4.StatisticType(
                                        decimal_value=Decimal(str(fr.frequency))
                                    ),
                                )
                            ],
                        )
                    )
                cat_stats_unfiltered.append(
                    m4.UnfilteredCategoryStatisticsType(variable_category=var_cats)
                )
            if sum_stats or cat_stats_unfiltered:
                vs_item = m4.VariableStatistics(
                    **_synth_ident(df.agency, f"VarStats-{df.identifier}-{idx}"),
                    variable_reference=iv_m4,
                    summary_statistic=sum_stats,
                    unfiltered_category_statistics=cat_stats_unfiltered,
                )
                var_stats_list.append(vs_item)
                _register(vs_item)

        stat_summary = (
            m4.StatisticalSummaryType(variable_statistics_reference=var_stats_list)
            if var_stats_list
            else None
        )
        gross_struct = (
            m4.GrossFileStructureType(
                **_synth_ident(df.agency, f"GrossFileStructure-{df.identifier}"),
                case_quantity=df.case_count,
            )
            if df.case_count is not None
            else None
        )
        df_ident = (
            [
                m4.DataFileIdentificationType(
                    location=[m4.LangString(language=default_lang, value=df.file_name)]
                )
            ]
            if df.file_name
            else []
        )
        title_ls = _to_lang_strings(df.name, default_lang=default_lang, filter_lang=filter_lang)
        citation = m4.CitationType(title=title_ls) if title_ls else None

        pi = m4.PhysicalInstance(
            **_ident_kwargs(df),
            citation=citation,
            data_file_identification=df_ident,
            gross_file_structure=gross_struct,
            statistical_summary=stat_summary,
            user_attribute_pair=_to_user_attribute_pairs(df.extended_attributes),
        )
        m4_phys_instances[urn] = pi
        _register(pi)
        if df.study_unit_id:
            phys_by_study.setdefault(df.study_unit_id, []).append(pi)

    # 11. StudyUnits (with ConceptualComponent / DataCollection / LogicalProduct modules)
    m4_studies: dict[str, m4.StudyUnit] = {}
    for urn, su in bundle.study_units.items():
        meta = su.metadata if isinstance(su.metadata, dict) else {}
        cit_meta = meta.get("citation") if isinstance(meta.get("citation"), dict) else {}
        cov_meta = meta.get("coverage") if isinstance(meta.get("coverage"), dict) else {}
        subj_meta = meta.get("subjects") if isinstance(meta.get("subjects"), dict) else {}

        title_ls = _to_lang_strings(
            su.title or su.name, default_lang=default_lang, filter_lang=filter_lang
        )
        citation = m4.CitationType(title=title_ls) if title_ls else m4.CitationType()

        if cit_meta.get("sub_titles"):
            citation.sub_title = _to_lang_strings(
                cit_meta["sub_titles"], default_lang=default_lang, filter_lang=filter_lang
            )
        if cit_meta.get("alternate_titles"):
            citation.alternate_title = _to_lang_strings(
                cit_meta["alternate_titles"], default_lang=default_lang, filter_lang=filter_lang
            )
        for cr in cit_meta.get("creators") or []:
            if isinstance(cr, dict) and cr.get("name"):
                citation.creator.append(
                    m4.CreatorType(
                        creator_name=m4.BibliographicNameType(
                            name=[m4.LangString(language=default_lang, value=str(cr["name"]))],
                            affiliation=cr.get("affiliation"),
                        )
                    )
                )
        for contrib in cit_meta.get("contributors") or []:
            if isinstance(contrib, dict) and contrib.get("name"):
                citation.contributor.append(
                    m4.ContributorType(
                        contributor_name=m4.BibliographicNameType(
                            name=[m4.LangString(language=default_lang, value=str(contrib["name"]))],
                            affiliation=contrib.get("affiliation"),
                        )
                    )
                )
        for pub in cit_meta.get("publishers") or []:
            if isinstance(pub, dict) and pub.get("name"):
                citation.publisher.append(
                    m4.PublisherType(
                        publisher_name=m4.BibliographicNameType(
                            name=[m4.LangString(language=default_lang, value=str(pub["name"]))],
                            affiliation=pub.get("affiliation"),
                        )
                    )
                )
        if cit_meta.get("publication_date"):
            pub_date = _to_cogs_date(cit_meta["publication_date"])
            if pub_date is not None:
                citation.publication_date = m4.DateType(simple_date=pub_date)
        if cit_meta.get("copyright"):
            citation.copyright = [
                m4.LangString(language=default_lang, value=str(cit_meta["copyright"]))
            ]

        seen_ids: set[str] = set()
        if su.external_ref:
            seen_ids.add(su.external_ref)
            citation.international_identifier.append(
                m4.InternationalIdentifierType(identifier_content=su.external_ref)
            )
        for ident in cit_meta.get("identifiers") or []:
            if isinstance(ident, dict) and ident.get("value"):
                ival = str(ident["value"])
                if ival not in seen_ids:
                    seen_ids.add(ival)
                    citation.international_identifier.append(
                        m4.InternationalIdentifierType(
                            identifier_content=ival,
                            managing_agency=m4.CodeValueType(string_value=str(ident["agency"]))
                            if ident.get("agency")
                            else None,
                        )
                    )

        series_stmts: list[m4.SeriesStatementType] = []
        if cit_meta.get("series_name") or cit_meta.get("series_info"):
            series_stmts.append(
                m4.SeriesStatementType(
                    series_name=[
                        m4.LangString(language=default_lang, value=str(cit_meta["series_name"]))
                    ]
                    if cit_meta.get("series_name")
                    else [],
                    series_description=[
                        m4.LangString(language=default_lang, value=str(cit_meta["series_info"]))
                    ]
                    if cit_meta.get("series_info")
                    else [],
                )
            )

        # Coverage (Temporal + Topical)
        temp_covs: list[m4.TemporalCoverageType] = []
        ref_dates: list[m4.ReferenceDateType] = []
        for dr in (cov_meta.get("temporal") or []) + (cov_meta.get("collection_dates") or []):
            if not isinstance(dr, dict):
                continue
            if dr.get("start") or dr.get("end"):
                sd = _to_cogs_date(dr.get("start"))
                ed = _to_cogs_date(dr.get("end"))
                if sd or ed:
                    ref_dates.append(m4.ReferenceDateType(start_date=sd, end_date=ed))
            elif dr.get("date"):
                d_val = _to_cogs_date(dr.get("date"))
                if d_val is not None:
                    ref_dates.append(m4.ReferenceDateType(simple_date=d_val))
        if ref_dates:
            temp_covs.append(
                m4.TemporalCoverageType(
                    **_synth_ident(su.agency, f"TemporalCoverage-{su.identifier}"),
                    reference_date=ref_dates,
                )
            )

        top_covs: list[m4.TopicalCoverageType] = []
        kw_codes = [
            m4.InternationalCodeValueType(
                multilingual_string_value=m4.LangString(
                    language=str(kw.get("lang") or default_lang),
                    value=str(kw["term"]),
                ),
                controlled_vocabulary_name=kw.get("vocab"),
            )
            for kw in subj_meta.get("keywords") or []
            if isinstance(kw, dict) and kw.get("term")
        ]
        subj_codes = [
            m4.InternationalCodeValueType(
                multilingual_string_value=m4.LangString(
                    language=str(tc.get("lang") or default_lang),
                    value=str(tc["term"]),
                ),
                controlled_vocabulary_name=tc.get("vocab"),
            )
            for tc in subj_meta.get("topics") or []
            if isinstance(tc, dict) and tc.get("term")
        ]
        if kw_codes or subj_codes:
            top_covs.append(
                m4.TopicalCoverageType(
                    **_synth_ident(su.agency, f"TopicalCoverage-{su.identifier}"),
                    keyword=kw_codes,
                    subject=subj_codes,
                )
            )

        coverage_obj = (
            m4.CoverageType(
                temporal_coverage=temp_covs[0] if temp_covs else None,
                topical_coverage=top_covs[0] if top_covs else None,
            )
            if (temp_covs or top_covs)
            else None
        )

        funding_objs: list[m4.FundingInformationType] = []
        for gr in meta.get("funding") or []:
            if isinstance(gr, dict) and (gr.get("agency") or gr.get("grant_number")):
                funding_objs.append(
                    m4.FundingInformationType(
                        grant_number=[str(gr["grant_number"])] if gr.get("grant_number") else [],
                        description=[m4.LangString(language=default_lang, value=str(gr["agency"]))]
                        if gr.get("agency")
                        else [],
                    )
                )

        analysis_units = [
            m4.CodeValueType(string_value=str(au))
            for au in cov_meta.get("analysis_units") or []
            if au
        ]
        kind_of_data = [
            m4.KindOfDataType(string_value=str(kd))
            for kd in cov_meta.get("kind_of_data") or []
            if kd
        ]
        purpose_ls = _to_lang_strings(
            meta.get("purpose"), default_lang=default_lang, filter_lang=filter_lang
        )

        uaps = _to_user_attribute_pairs(su.extended_attributes)
        if su.year is not None:
            uaps.append(
                m4.StandardKeyValuePairType(
                    attribute_key=m4.CodeValueType(string_value="year"),
                    attribute_value=m4.CodeValueType(string_value=str(su.year)),
                )
            )
        m4_su = m4.StudyUnit(
            **_ident_kwargs(su),
            citation=citation,
            abstract=_to_lang_strings(
                su.description, default_lang=default_lang, filter_lang=filter_lang
            ),
            purpose=purpose_ls,
            series_statement=series_stmts,
            funding_information=funding_objs,
            coverage=coverage_obj,
            analysis_unit=analysis_units,
            kind_of_data=kind_of_data,
            physical_instance_reference=phys_by_study.get(urn, []),
            user_attribute_pair=uaps,
        )
        m4_studies[urn] = m4_su
        _register(m4_su)

    # 12. Groups
    m4_groups: dict[str, m4.Group] = {}
    for urn, grp in bundle.groups.items():
        title_ls = _to_lang_strings(grp.name, default_lang=default_lang, filter_lang=filter_lang)
        uaps = _to_user_attribute_pairs(grp.extended_attributes)
        if grp.slug:
            uaps.append(
                m4.StandardKeyValuePairType(
                    attribute_key=m4.CodeValueType(string_value="slug"),
                    attribute_value=m4.CodeValueType(string_value=grp.slug),
                )
            )
        member_studies = [
            m4_studies[r["urn"]]
            for r in (grp.references or [])
            if isinstance(r, dict) and r.get("urn") in m4_studies
        ]
        m4_grp = m4.Group(
            **_ident_kwargs(grp),
            type_of_group=m4.CodeValueType(string_value=grp.group_type) if grp.group_type else None,
            citation=m4.CitationType(title=title_ls) if title_ls else None,
            abstract=_to_lang_strings(
                grp.description, default_lang=default_lang, filter_lang=filter_lang
            ),
            study_unit_reference=member_studies,
            user_attribute_pair=uaps,
        )
        m4_groups[urn] = m4_grp
        _register(m4_grp)

    # 13. Build ResourcePackage (always created for schemes; default root container)
    rp_citation = m4.CitationType(
        title=[m4.LangString(language=default_lang, value=bundle.label or bundle.spec)]
    )
    resource_package = m4.ResourcePackage(
        **_synth_ident(agency, f"ResourcePackage-{slug}"),
        lang=default_lang,
        citation=rp_citation,
        organization_scheme_reference=m4_org_schemes,
        concept_scheme_reference=list(m4_concept_schemes.values()),
        conceptual_variable_scheme_reference=list(m4_cv_schemes.values()),
        represented_variable_scheme_reference=list(m4_rv_schemes.values()),
        question_scheme_reference=list(m4_q_schemes.values()),
        category_scheme_reference=list(m4_cat_schemes.values()),
        code_list_scheme_reference=m4_cl_schemes,
        variable_scheme_reference=list(m4_var_schemes.values()),
        instrument_scheme_reference=m4_inst_schemes,
        physical_instance_reference=list(m4_phys_instances.values()),
    )

    if options.packaging == "instance":
        # Attach StudyUnit modules if we have studies
        if m4_studies:
            cc = None
            if m4_concept_schemes or m4_cv_schemes:
                cc = m4.ConceptualComponent(
                    **_synth_ident(agency, f"ConceptualComponent-{slug}"),
                    concept_scheme_reference=list(m4_concept_schemes.values()),
                    conceptual_variable_scheme_reference=list(m4_cv_schemes.values()),
                )
                _register(cc)
            dc = None
            if m4_q_schemes or m4_inst_schemes:
                dc = m4.DataCollection(
                    **_synth_ident(agency, f"DataCollection-{slug}"),
                    question_scheme_reference=list(m4_q_schemes.values()),
                    instrument_scheme_reference=m4_inst_schemes,
                )
                _register(dc)
            lp = None
            if m4_cat_schemes or m4_cl_schemes or m4_rv_schemes or m4_var_schemes:
                lp = m4.LogicalProduct(
                    **_synth_ident(agency, f"LogicalProduct-{slug}"),
                    category_scheme_reference=list(m4_cat_schemes.values()),
                    code_list_scheme_reference=m4_cl_schemes,
                    represented_variable_scheme_reference=list(m4_rv_schemes.values()),
                    variable_scheme_reference=list(m4_var_schemes.values()),
                )
                _register(lp)
            for m4_su in m4_studies.values():
                if cc is not None:
                    m4_su.conceptual_component_reference = [cc]
                if dc is not None:
                    m4_su.data_collection_reference = [dc]
                if lp is not None:
                    m4_su.logical_product_reference = [lp]

        ddi_instance = m4.DDIInstance(
            **_synth_ident(agency, f"DDIInstance-{slug}"),
            lang=default_lang,
            citation=rp_citation,
            study_unit_reference=list(m4_studies.values()),
            group_reference=list(m4_groups.values()),
            resource_package_reference=[] if m4_studies else [resource_package],
        )
        if not m4_studies:
            _register(resource_package)
        _register(ddi_instance)
        root: m4.CogsItem = ddi_instance
    else:
        # Default: ResourcePackage (also used as TopLevelReference for fragment packaging)
        _register(resource_package)
        root = resource_package

    return AssembledDdiLifecycle(
        root=root,
        items=items,
        items_by_urn=items_by_urn,
        default_lang=default_lang,
    )
