"""DDI-Codebook 2.6 XML serializer (`fairwddi.exporter.serializers.ddic26`).

Flattens a single ``StudyUnit`` (and its Datafiles, InstanceVariables, RepresentedVariables,
QuestionItems, CodeLists, Categories, Concepts, descriptive statistics, and response
frequencies) into a canonical DDI-Codebook 2.6 ``<codeBook>`` via
``dartfx.ddi.ddicodebook.model.codeBookType``.

Language strategy:
- Sets ``xml:lang`` once at the ``<codeBook>`` root (relying on XML inheritance).
- Only emits per-element ``xml:lang`` on secondary-language siblings when
  ``options.multilingual=True``.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from typing import Any

from dartfx.ddi.ddicodebook import model as ddic
from dartfx.ddi.ddicodebook.utils import validate_codebook_xml

from fairwddi.exporter.bundle import (
    ExportBundle,
    detect_primary_language,
    extract_lang_pairs,
    pick_primary_text,
)
from fairwddi.exporter.manifest import ExportIssue, ExportManifest, ExportResult
from fairwddi.exporter.serializers.base import ExportOptions

# Map FAIRwDDI statistic keys to DDI-Codebook <sumStat type="..."> canonical tokens
_SUMSTAT_TYPE_MAP: dict[str, str] = {
    "mean": "mean",
    "medn": "medn",
    "median": "medn",
    "mode": "mode",
    "min": "min",
    "max": "max",
    "stdev": "stdev",
    "stddev": "stdev",
    "std": "stdev",
    "vald": "vald",
    "valid": "vald",
    "valid_cases": "vald",
    "invd": "invd",
    "invalid": "invd",
    "invalid_cases": "invd",
}


def _xml_id(prefix: str, raw: str, idx: int) -> str:
    """Produce a valid XML NCName identifier for DDI-C ``@ID`` attributes."""
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "_", raw).strip("_")
    if not cleaned:
        cleaned = str(idx)
    if not cleaned[0].isalpha() and cleaned[0] != "_":
        cleaned = f"{prefix}_{cleaned}"
    return cleaned[:96]


def _pick_texts(
    val: Any,
    primary_lang: str,
    *,
    multilingual: bool,
) -> list[tuple[str | None, str]]:
    """Return ``[(xml_lang_or_None, text), ...]`` respecting root ``xml:lang`` inheritance."""
    if not multilingual:
        picked = pick_primary_text(val, preferred_lang=primary_lang, default_lang=primary_lang)
        if not picked:
            return []
        lang, text = picked
        return [(None if lang.lower() == primary_lang.lower() else lang, text)]

    pairs = extract_lang_pairs(val, default_lang=primary_lang)
    result: list[tuple[str | None, str]] = []
    for lang, text in pairs:
        result.append((None if lang.lower() == primary_lang.lower() else lang, text))
    return result


class DdiCodebook26Serializer:
    """Serialize a StudyUnit :class:`ExportBundle` to DDI-Codebook 2.6 XML."""

    canonical_spec = "ddi-c@2.6"
    default_serialization = "xml"

    def serialize(self, bundle: ExportBundle, options: ExportOptions) -> ExportResult:
        ser = (options.serialization or self.default_serialization).lower()
        if ser != "xml":
            raise ValueError(f"Unsupported DDI-C 2.6 serialization '{ser}'. Expected 'xml'.")

        if len(bundle.study_units) == 0:
            raise ValueError(
                "DDI-Codebook 2.6 export requires a StudyUnit in the selection "
                "(e.g. 'study:<urn>')."
            )
        if len(bundle.study_units) > 1:
            study_list = ", ".join(sorted(bundle.study_units.keys())[:3])
            raise ValueError(
                f"DDI-Codebook 2.6 export supports a single StudyUnit at a time, "
                f"but '{bundle.spec}' resolved {len(bundle.study_units)} studies ({study_list})."
            )

        su = next(iter(bundle.study_units.values()))
        primary_lang = options.lang or detect_primary_language(bundle)
        multilingual = options.multilingual

        # 1. docDscr
        title_entries = _pick_texts(
            su.title or su.name or su.urn, primary_lang, multilingual=multilingual
        )
        primary_title = title_entries[0][1] if title_entries else su.urn
        par_titles = [
            ddic.simpleTextType(content=txt, xml_lang=lang) for lang, txt in title_entries[1:]
        ]

        doc_dscr = ddic.docDscrType(
            citation=ddic.citationType(
                titlStmt=ddic.titlStmtType(
                    titl=ddic.simpleTextType(content=f"DDI-Codebook 2.6 export: {primary_title}"),
                    IDNo=[ddic.IDNoType(content=su.urn, agency=su.agency)],
                )
            )
        )

        # 2. stdyDscr
        id_nos = [ddic.IDNoType(content=su.urn, agency=su.agency, isPersistentIdentifier="true")]
        if su.external_ref:
            id_nos.append(ddic.IDNoType(content=su.external_ref, isPersistentIdentifier="true"))

        abstracts = [
            ddic.abstractType(content=txt, xml_lang=lang)
            for lang, txt in _pick_texts(su.description, primary_lang, multilingual=multilingual)
        ]
        stdy_info = ddic.stdyInfoType(abstract=abstracts) if abstracts else None

        stdy_dscr = ddic.stdyDscrType(
            id=_xml_id("STDY", su.identifier, 1),
            ddiLifecycleUrn=su.urn,
            citation=[
                ddic.citationType(
                    titlStmt=ddic.titlStmtType(
                        titl=ddic.simpleTextType(content=primary_title),
                        parTitl=par_titles,
                        IDNo=id_nos,
                    )
                )
            ],
            stdyInfo=[stdy_info] if stdy_info is not None else [],
        )

        # 3. fileDscr
        df_xml_ids: dict[str, str] = {}
        dfv_by_df: dict[str, list[Any]] = {}
        for dfv in bundle.datafile_variables:
            dfv_by_df.setdefault(dfv.datafile_id, []).append(dfv)

        file_dscrs: list[ddic.fileDscrType] = []
        for idx, (df_urn, df) in enumerate(bundle.datafiles.items(), start=1):
            fid = _xml_id("F", df.identifier, idx)
            df_xml_ids[df_urn] = fid
            fname_picked = pick_primary_text(
                df.file_name or df.name or df.urn,
                preferred_lang=primary_lang,
                default_lang=primary_lang,
            )
            fname_str = fname_picked[1] if fname_picked else df.urn
            var_qnty = df.variable_count or len(dfv_by_df.get(df_urn, []))
            dimensns = None
            if df.case_count is not None or var_qnty:
                dimensns = ddic.dimensnsType(
                    caseQnty=[ddic.simpleTextType(content=str(df.case_count))]
                    if df.case_count is not None
                    else [],
                    varQnty=[ddic.simpleTextType(content=str(var_qnty))] if var_qnty else [],
                )
            file_dscrs.append(
                ddic.fileDscrType(
                    id=fid,
                    ddiLifecycleUrn=df.urn,
                    fileTxt=[
                        ddic.fileTxtType(
                            fileName=[ddic.simpleTextType(content=fname_str)],
                            dimensns=dimensns,
                        )
                    ],
                )
            )

        # 4. dataDscr (<var> flattened from IV -> RV -> QI / CodeList / CV / Concept + Stats/Freqs)
        rv_to_qis: dict[str, list[Any]] = {}
        for qv in bundle.question_variables:
            if qv.question_item_id in bundle.question_items and qv.represented_variable_id:
                rv_to_qis.setdefault(qv.represented_variable_id, []).append(
                    bundle.question_items[qv.question_item_id]
                )

        freq_by_df_iv: dict[tuple[str, str], list[Any]] = {}
        for freq in bundle.frequencies:
            freq_by_df_iv.setdefault((freq.datafile_id, freq.instance_variable_id), []).append(freq)

        # Order variables by DatafileVariable(order), then any remaining InstanceVariables
        ordered_pairs: list[tuple[str | None, Any, Any | None]] = []
        seen_ivs: set[str] = set()
        for dfv in bundle.datafile_variables:
            iv = bundle.instance_variables.get(dfv.instance_variable_id)
            if iv is not None and iv.urn not in seen_ivs:
                seen_ivs.add(iv.urn)
                ordered_pairs.append((dfv.datafile_id, iv, dfv))
        for iv_urn, iv in bundle.instance_variables.items():
            if iv_urn not in seen_ivs:
                seen_ivs.add(iv_urn)
                ordered_pairs.append((None, iv, None))

        var_elements: list[ddic.varType] = []
        for idx, (df_urn, iv, dfv) in enumerate(ordered_pairs, start=1):
            rv = (
                bundle.represented_variables.get(iv.represented_variable_id)
                if iv.represented_variable_id
                else None
            )
            cv = (
                bundle.conceptual_variables.get(rv.conceptual_variable_id)
                if rv and rv.conceptual_variable_id
                else None
            )
            concept = bundle.concepts.get(cv.concept_id) if cv and cv.concept_id else None

            vname_picked = pick_primary_text(
                iv.name, preferred_lang=primary_lang, default_lang=primary_lang
            )
            var_name = vname_picked[1] if vname_picked else iv.identifier

            labl_source = iv.label or (rv.label if rv else None)
            labls = [
                ddic.lablType(content=txt, xml_lang=lang)
                for lang, txt in _pick_texts(labl_source, primary_lang, multilingual=multilingual)
            ]

            desc_source = iv.description or (rv.description if rv else None)
            txts = [
                ddic.txtType(content=txt, xml_lang=lang)
                for lang, txt in _pick_texts(desc_source, primary_lang, multilingual=multilingual)
            ]

            # QuestionItem -> <qstn><qstnLit>
            qstns: list[ddic.qstnType] = []
            for qi in rv_to_qis.get(rv.urn, []) if rv else []:
                q_lits = [
                    ddic.qstnLitType(content=txt, xml_lang=lang)
                    for lang, txt in _pick_texts(
                        qi.question_text, primary_lang, multilingual=multilingual
                    )
                ]
                if q_lits:
                    qstns.append(ddic.qstnType(ddiLifecycleUrn=qi.urn, qstnLit=q_lits))

            # Concept -> <concept>
            concepts_el: list[ddic.conceptType] = []
            if concept is not None:
                c_picked = pick_primary_text(
                    concept.label or concept.notation or concept.urn,
                    preferred_lang=primary_lang,
                    default_lang=primary_lang,
                )
                concepts_el.append(
                    ddic.conceptType(
                        ddiLifecycleUrn=concept.urn,
                        content=c_picked[1] if c_picked else concept.urn,
                        vocab=concept.vocabulary,
                        vocabUri=concept.uri,
                    )
                )

            # Summary statistics -> <sumStat>
            sum_stats: list[ddic.sumStatType] = []
            if dfv is not None and isinstance(dfv.statistics, dict):
                for stat_k, stat_v in dfv.statistics.items():
                    if isinstance(stat_v, (int, float)) and not isinstance(stat_v, bool):
                        norm_type = _SUMSTAT_TYPE_MAP.get(str(stat_k).lower(), "other")
                        sum_stats.append(
                            ddic.sumStatType(
                                type=norm_type,
                                otherType=str(stat_k) if norm_type == "other" else None,
                                content=str(stat_v),
                            )
                        )

            # CodeList + Frequencies -> <catgry>
            freq_map: dict[str, list[Any]] = {}
            if df_urn:
                for fr in freq_by_df_iv.get((df_urn, iv.urn), []):
                    freq_map.setdefault(str(fr.code_value), []).append(fr)

            catgrys: list[ddic.catgryType] = []
            cl_urn = rv.code_list_id if rv else None
            seen_code_vals: set[str] = set()
            if cl_urn and cl_urn in bundle.codes_by_list:
                for code in bundle.codes_by_list[cl_urn]:
                    cval = str(code.code_value) if code.code_value is not None else ""
                    seen_code_vals.add(cval)
                    cat = bundle.categories.get(code.category_id) if code.category_id else None
                    cat_labls = (
                        [
                            ddic.lablType(content=txt, xml_lang=lang)
                            for lang, txt in _pick_texts(
                                cat.label or cat.name, primary_lang, multilingual=multilingual
                            )
                        ]
                        if cat is not None
                        else []
                    )
                    cat_stats = [
                        ddic.catStatType(
                            type="freq",
                            wgtd="wgtd" if fr.weight else "not-wgtd",
                            content=str(fr.frequency),
                        )
                        for fr in freq_map.get(cval, [])
                    ]
                    is_miss = bool(code.is_missing or (cat and cat.is_missing))
                    catgrys.append(
                        ddic.catgryType(
                            ddiLifecycleUrn=cat.urn if cat else code.urn,
                            missing="Y" if is_miss else None,
                            catValu=ddic.simpleTextType(content=cval) if cval else None,
                            labl=cat_labls,
                            catStat=cat_stats,
                        )
                    )

            # Include any orphan frequencies whose code value wasn't in the CodeList
            for cval, fr_list in freq_map.items():
                if cval in seen_code_vals:
                    continue
                catgrys.append(
                    ddic.catgryType(
                        catValu=ddic.simpleTextType(content=cval),
                        catStat=[
                            ddic.catStatType(
                                type="freq",
                                wgtd="wgtd" if fr.weight else "not-wgtd",
                                content=str(fr.frequency),
                            )
                            for fr in fr_list
                        ],
                    )
                )

            var_el = ddic.varType(
                id=_xml_id("V", iv.identifier, idx),
                name=var_name,
                files=df_xml_ids.get(df_urn) if df_urn else None,
                ddiLifecycleUrn=iv.urn,
                labl=labls,
                txt=txts,
                concept=concepts_el,
                sumStat=sum_stats,
                catgry=catgrys,
            )
            if qstns:
                var_el.qstn = qstns
            var_elements.append(var_el)

        data_dscr = [ddic.dataDscrType(var=var_elements)] if var_elements else []

        cb = ddic.codeBookType(
            id=_xml_id("CB", su.identifier, 1),
            xml_lang=primary_lang,
            version="2.6",
            ddiLifecycleUrn=su.urn,
            docDscr=[doc_dscr],
            stdyDscr=[stdy_dscr],
            fileDscr=file_dscrs,
            dataDscr=data_dscr,
        )

        raw_xml = cb.to_xml_string()
        if options.pretty:
            root_el = ET.fromstring(raw_xml)
            ET.indent(root_el, space="  ")
            content = ET.tostring(root_el, encoding="unicode", xml_declaration=True)
        else:
            content = raw_xml

        issues: list[ExportIssue] = []
        validated: bool | None = None
        if options.validate_output:
            is_valid, report = validate_codebook_xml(content, profile=options.profile)
            validated = bool(is_valid)
            for err in report.get("errors", []):
                issues.append(
                    ExportIssue(
                        severity="error",
                        code="ddic26_validation_error",
                        message=str(err),
                    )
                )
            for warn in report.get("warnings", []):
                issues.append(
                    ExportIssue(
                        severity="warning",
                        code="ddic26_validation_warning",
                        message=str(warn),
                    )
                )

        manifest = ExportManifest(
            spec=bundle.spec,
            target_format=self.canonical_spec,
            serialization=ser,
            packaging=None,
            closure=bundle.closure,
            counts=bundle.counts(),
            total_resources=bundle.total_resources,
            issues=issues,
            validated=validated,
        )
        return ExportResult(
            content=content,
            media_type="application/xml",
            file_extension=".ddic26.xml",
            manifest=manifest,
        )
