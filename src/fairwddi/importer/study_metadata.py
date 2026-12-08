"""Study-level metadata extractors for DDI-C and DDI-L (`fairwddi.importer.study_metadata`).

Normalizes rich study metadata from incoming DDI-C ``stdyDscr`` dicts and DDI-L 3.3/4.0
``StudyUnit`` dicts into :class:`fairwddi.schemas.entities.StudyMetadata`, along with
derived ``external_ref`` (DOI / persistent identifier) and ``year``.
"""

from __future__ import annotations

import re
from typing import Any

from fairwddi.schemas.entities import (
    StudyAgentEntry,
    StudyDateRange,
    StudyGrantEntry,
    StudyIdentifierEntry,
    StudyKeywordEntry,
    StudyMetadata,
    StudyNationEntry,
)

_YEAR_RE = re.compile(r"\b(19\d{2}|20\d{2}|21\d{2})\b")


def _as_list(val: Any) -> list[Any]:
    if val is None:
        return []
    return val if isinstance(val, list) else [val]


def _text_of(val: Any) -> str:
    """Extract a clean scalar string from DDI-C/DDI-L dict, list, or primitive."""
    if val is None:
        return ""
    if isinstance(val, str):
        return val.strip()
    if isinstance(val, (int, float)):
        return str(val)
    if isinstance(val, list):
        for item in val:
            txt = _text_of(item)
            if txt:
                return txt
        return ""
    if isinstance(val, dict):
        for key in (
            "content",
            "#text",
            "value",
            "Value",
            "StringValue",
            "string_value",
            "SimpleDate",
            "StartDate",
            "IdentifierContent",
            "CreatorName",
            "PublisherName",
            "ContributorName",
            "AgencyName",
            "OrganizationName",
        ):
            if key in val and val[key] is not None:
                txt = _text_of(val[key])
                if txt:
                    return txt
        # Fallback: first non-attribute string value
        for k, v in val.items():
            if not str(k).startswith("@") and isinstance(v, str) and v.strip():
                return v.strip()
    return ""


def _lang_of(val: Any) -> str | None:
    if isinstance(val, dict):
        for k in ("xml_lang", "xml:lang", "@xml:lang", "lang", "language", "Language"):
            if val.get(k):
                return str(val[k]).strip()
    return None


def _extract_ml_entries(val: Any) -> list[dict[str, str]]:
    """Extract ``[{"lang": ..., "value": ...}]`` entries from DDI-C or DDI-L multilingual fields."""
    entries: list[dict[str, str]] = []
    if val is None:
        return entries
    if isinstance(val, str) and val.strip():
        return [{"lang": "en", "value": val.strip()}]
    if isinstance(val, dict):
        # DDI 4 LangString dict: {"fr": "...", "en": "..."} or {"language": "fr", "value": "..."}
        if "value" in val or "content" in val or "#text" in val:
            txt = _text_of(val)
            if txt:
                entries.append({"lang": _lang_of(val) or "en", "value": txt})
            return entries
        for k, v in val.items():
            if not str(k).startswith("@") and isinstance(v, str) and v.strip():
                entries.append({"lang": str(k), "value": v.strip()})
        return entries
    if isinstance(val, list):
        for item in val:
            entries.extend(_extract_ml_entries(item))
    return entries


def _first_year(*candidates: str | None) -> int | None:
    for cand in candidates:
        if not cand:
            continue
        m = _YEAR_RE.search(str(cand))
        if m:
            return int(m.group(1))
    return None


def _pick_external_ref(identifiers: list[StudyIdentifierEntry]) -> str | None:
    for ident in identifiers:
        val_low = ident.value.lower()
        if "doi" in val_low or val_low.startswith("10.") or "ark:" in val_low or "hdl:" in val_low:
            return ident.value
    for ident in identifiers:
        if ident.value and not ident.value.startswith("urn:ddi:"):
            return ident.value
    return None


def extract_study_metadata_from_ddic(
    stdy_dscr: dict[str, Any],
) -> tuple[str | None, int | None, dict[str, Any], dict[str, str]]:
    """Extract ``(external_ref, year, metadata_dict, abstract_ml)`` from DDI-C ``stdyDscr``."""
    meta = StudyMetadata()
    abstract_ml: dict[str, str] = {}

    # 1. Citation
    for cit in _as_list(stdy_dscr.get("citation")):
        if not isinstance(cit, dict):
            continue
        titl_stmt = cit.get("titlStmt")
        if isinstance(titl_stmt, list):
            titl_stmt = titl_stmt[0] if titl_stmt else {}
        if isinstance(titl_stmt, dict):
            meta.citation.sub_titles.extend(_extract_ml_entries(titl_stmt.get("subTitl")))
            meta.citation.alternate_titles.extend(_extract_ml_entries(titl_stmt.get("altTitl")))
            meta.citation.alternate_titles.extend(_extract_ml_entries(titl_stmt.get("parTitl")))
            for idno in _as_list(titl_stmt.get("IDNo")):
                val = _text_of(idno)
                if val:
                    meta.citation.identifiers.append(
                        StudyIdentifierEntry(
                            value=val,
                            agency=(
                                idno.get("agency") or idno.get("@agency")
                                if isinstance(idno, dict)
                                else None
                            ),
                        )
                    )

        rsp_stmt = cit.get("rspStmt")
        if isinstance(rsp_stmt, list):
            rsp_stmt = rsp_stmt[0] if rsp_stmt else {}
        if isinstance(rsp_stmt, dict):
            for auth in _as_list(rsp_stmt.get("AuthEnty")):
                name = _text_of(auth)
                if name:
                    meta.citation.creators.append(
                        StudyAgentEntry(
                            name=name,
                            affiliation=(
                                auth.get("affiliation") or auth.get("@affiliation")
                                if isinstance(auth, dict)
                                else None
                            ),
                        )
                    )
            for oth in _as_list(rsp_stmt.get("othId")):
                name = _text_of(oth)
                if name:
                    meta.citation.contributors.append(
                        StudyAgentEntry(
                            name=name,
                            role=(
                                oth.get("role") or oth.get("@role")
                                if isinstance(oth, dict)
                                else None
                            ),
                            affiliation=(
                                oth.get("affiliation") or oth.get("@affiliation")
                                if isinstance(oth, dict)
                                else None
                            ),
                        )
                    )

        prod_stmt = cit.get("prodStmt")
        if isinstance(prod_stmt, list):
            prod_stmt = prod_stmt[0] if prod_stmt else {}
        if isinstance(prod_stmt, dict):
            for prod in _as_list(prod_stmt.get("producer")):
                name = _text_of(prod)
                if name:
                    meta.citation.publishers.append(
                        StudyAgentEntry(
                            name=name,
                            abbr=(
                                prod.get("abbr") or prod.get("@abbr")
                                if isinstance(prod, dict)
                                else None
                            ),
                            affiliation=(
                                prod.get("affiliation") or prod.get("@affiliation")
                                if isinstance(prod, dict)
                                else None
                            ),
                        )
                    )
            pdate = _text_of(prod_stmt.get("prodDate"))
            if pdate and not meta.citation.publication_date:
                if isinstance(prod_stmt.get("prodDate"), list) and prod_stmt["prodDate"]:
                    first_pd = prod_stmt["prodDate"][0]
                    pdate = (
                        first_pd.get("date") or first_pd.get("@date") or pdate
                        if isinstance(first_pd, dict)
                        else pdate
                    )
                meta.citation.publication_date = pdate
            cpr = _text_of(prod_stmt.get("copyright"))
            if cpr:
                meta.citation.copyright = cpr
            grants_raw = [_text_of(g) for g in _as_list(prod_stmt.get("grantNo")) if _text_of(g)]
            for idx, fg in enumerate(_as_list(prod_stmt.get("fundAg"))):
                ag_name = _text_of(fg)
                if ag_name:
                    meta.funding.append(
                        StudyGrantEntry(
                            agency=ag_name,
                            abbr=(
                                fg.get("abbr") or fg.get("@abbr") if isinstance(fg, dict) else None
                            ),
                            grant_number=grants_raw[idx] if idx < len(grants_raw) else None,
                        )
                    )

        dist_stmt = cit.get("distStmt")
        if isinstance(dist_stmt, list):
            dist_stmt = dist_stmt[0] if dist_stmt else {}
        if isinstance(dist_stmt, dict):
            for dist in _as_list(dist_stmt.get("distrbtr")):
                name = _text_of(dist)
                if name:
                    meta.citation.distributors.append(
                        StudyAgentEntry(
                            name=name,
                            abbr=(
                                dist.get("abbr") or dist.get("@abbr")
                                if isinstance(dist, dict)
                                else None
                            ),
                        )
                    )

        ser_stmt = cit.get("serStmt")
        if isinstance(ser_stmt, list):
            ser_stmt = ser_stmt[0] if ser_stmt else {}
        if isinstance(ser_stmt, dict):
            sname = _text_of(ser_stmt.get("serName"))
            if sname:
                meta.citation.series_name = sname
            sinfo = _text_of(ser_stmt.get("serInfo"))
            if sinfo:
                meta.citation.series_info = sinfo

        bcit = _text_of(cit.get("biblCit"))
        if bcit:
            meta.citation.bibliographic_citation = bcit

    # 2. Study Info (abstract, subjects, sumDscr)
    for info in _as_list(stdy_dscr.get("stdyInfo")):
        if not isinstance(info, dict):
            continue
        for ab in _as_list(info.get("abstract")):
            txt = _text_of(ab)
            if txt:
                abstract_ml[_lang_of(ab) or "en"] = txt

        for subj in _as_list(info.get("subject")):
            if not isinstance(subj, dict):
                continue
            for kw in _as_list(subj.get("keyword")):
                term = _text_of(kw)
                if term:
                    meta.subjects.keywords.append(
                        StudyKeywordEntry(
                            term=term,
                            lang=_lang_of(kw),
                            vocab=(
                                kw.get("vocab") or kw.get("@vocab")
                                if isinstance(kw, dict)
                                else None
                            ),
                            vocab_uri=(
                                kw.get("vocabUri") or kw.get("vocabURI") or kw.get("@vocabURI")
                                if isinstance(kw, dict)
                                else None
                            ),
                        )
                    )
            for tc in _as_list(subj.get("topcClas")):
                term = _text_of(tc)
                if term:
                    meta.subjects.topics.append(
                        StudyKeywordEntry(
                            term=term,
                            lang=_lang_of(tc),
                            vocab=(
                                tc.get("vocab") or tc.get("@vocab")
                                if isinstance(tc, dict)
                                else None
                            ),
                            vocab_uri=(
                                tc.get("vocabUri") or tc.get("vocabURI") or tc.get("@vocabURI")
                                if isinstance(tc, dict)
                                else None
                            ),
                        )
                    )

        for sd in _as_list(info.get("sumDscr")):
            if not isinstance(sd, dict):
                continue
            for tp in _as_list(sd.get("timePrd")):
                dval = (
                    tp.get("date") or tp.get("@date") or _text_of(tp)
                    if isinstance(tp, dict)
                    else _text_of(tp)
                )
                ev = tp.get("event") or tp.get("@event") if isinstance(tp, dict) else None
                if dval:
                    meta.coverage.temporal.append(StudyDateRange(date=str(dval), event=ev))
            for cd in _as_list(sd.get("collDate")):
                dval = (
                    cd.get("date") or cd.get("@date") or _text_of(cd)
                    if isinstance(cd, dict)
                    else _text_of(cd)
                )
                ev = cd.get("event") or cd.get("@event") if isinstance(cd, dict) else None
                if dval:
                    meta.coverage.collection_dates.append(StudyDateRange(date=str(dval), event=ev))
            for nat in _as_list(sd.get("nation")):
                nname = _text_of(nat)
                if nname:
                    meta.coverage.nations.append(
                        StudyNationEntry(
                            name=nname,
                            abbr=(
                                nat.get("abbr") or nat.get("@abbr")
                                if isinstance(nat, dict)
                                else None
                            ),
                        )
                    )
            for gc in _as_list(sd.get("geogCover")):
                txt = _text_of(gc)
                if txt:
                    meta.coverage.geographic_coverage.append(txt)
            for gu in _as_list(sd.get("geogUnit")):
                txt = _text_of(gu)
                if txt:
                    meta.coverage.geographic_unit.append(txt)
            for au in _as_list(sd.get("anlyUnit")):
                txt = _text_of(au)
                if txt:
                    meta.coverage.analysis_units.append(txt)
            meta.coverage.universe.extend(_extract_ml_entries(sd.get("universe")))
            for dk in _as_list(sd.get("dataKind")):
                txt = _text_of(dk)
                if txt:
                    meta.coverage.kind_of_data.append(txt)

    # 3. Methodology
    for meth in _as_list(stdy_dscr.get("method")):
        if not isinstance(meth, dict):
            continue
        for dc in _as_list(meth.get("dataColl")):
            if not isinstance(dc, dict):
                continue
            for tm in _as_list(dc.get("timeMeth")):
                if _text_of(tm):
                    meta.methodology.time_method.append(_text_of(tm))
            for col in _as_list(dc.get("dataCollector")):
                if _text_of(col):
                    meta.methodology.data_collector.append(StudyAgentEntry(name=_text_of(col)))
            for sp in _as_list(dc.get("sampProc")):
                if _text_of(sp):
                    meta.methodology.sampling_procedure.append(_text_of(sp))
            for cm in _as_list(dc.get("collMode")):
                if _text_of(cm):
                    meta.methodology.collection_mode.append(_text_of(cm))
            for wt in _as_list(dc.get("weight")):
                if _text_of(wt):
                    meta.methodology.weighting.append(_text_of(wt))

    # 4. Access & Use
    for accs in _as_list(stdy_dscr.get("dataAccs")):
        if not isinstance(accs, dict):
            continue
        for use in _as_list(accs.get("useStmt")):
            if not isinstance(use, dict):
                continue
            for field in ("conditions", "restrctn", "specPerm", "confDec"):
                for item in _as_list(use.get(field)):
                    if _text_of(item):
                        meta.access.access_conditions.append(_text_of(item))
            creq = _text_of(use.get("citReq"))
            if creq:
                meta.access.citation_requirement = creq

    # 5. Notes & Related Materials
    for note in _as_list(stdy_dscr.get("notes")):
        if _text_of(note):
            meta.notes.append(_text_of(note))
    for osm in _as_list(stdy_dscr.get("othrStdyMat")):
        if isinstance(osm, dict):
            for field in ("relPubl", "relMat", "relStdy"):
                for item in _as_list(osm.get(field)):
                    if _text_of(item):
                        meta.related_materials.append(_text_of(item))

    external_ref = _pick_external_ref(meta.citation.identifiers)
    year = _first_year(
        meta.citation.publication_date,
        *(d.date or d.start for d in meta.coverage.collection_dates),
        *(d.date or d.start for d in meta.coverage.temporal),
    )
    return external_ref, year, meta.to_compact_dict(), abstract_ml


def extract_study_metadata_from_ddil(
    raw_value: dict[str, Any],
) -> tuple[str | None, int | None, dict[str, Any]]:
    """Extract ``(external_ref, year, compact_metadata_dict)`` from a DDI-L 3.3/4.0 StudyUnit."""
    meta = StudyMetadata()

    cit = raw_value.get("Citation") or raw_value.get("citation") or {}
    if isinstance(cit, dict):
        meta.citation.sub_titles.extend(_extract_ml_entries(cit.get("SubTitle")))
        meta.citation.alternate_titles.extend(_extract_ml_entries(cit.get("AlternateTitle")))
        for creator in _as_list(cit.get("Creator") or cit.get("creator")):
            name = _text_of(creator)
            if name:
                meta.citation.creators.append(StudyAgentEntry(name=name))
        for contrib in _as_list(cit.get("Contributor") or cit.get("contributor")):
            name = _text_of(contrib)
            if name:
                meta.citation.contributors.append(StudyAgentEntry(name=name))
        for pub in _as_list(cit.get("Publisher") or cit.get("publisher")):
            name = _text_of(pub)
            if name:
                meta.citation.publishers.append(StudyAgentEntry(name=name))
        pdate = _text_of(cit.get("PublicationDate") or cit.get("publication_date"))
        if pdate:
            meta.citation.publication_date = pdate
        cpr = _text_of(cit.get("Copyright") or cit.get("copyright"))
        if cpr:
            meta.citation.copyright = cpr
        bcit = _text_of(cit.get("DublinCoreBibliographicCitation"))
        if bcit:
            meta.citation.bibliographic_citation = bcit
        for ident in _as_list(
            cit.get("InternationalIdentifier") or cit.get("international_identifier")
        ):
            val = _text_of(ident)
            if val:
                meta.citation.identifiers.append(
                    StudyIdentifierEntry(
                        value=val,
                        agency=(
                            ident.get("ManagingAgency") or ident.get("managing_agency")
                            if isinstance(ident, dict)
                            else None
                        ),
                    )
                )

    for ser in _as_list(raw_value.get("SeriesStatement") or raw_value.get("series_statement")):
        if isinstance(ser, dict):
            sname = _text_of(ser.get("SeriesName") or ser.get("series_name"))
            if sname:
                meta.citation.series_name = sname
            sdesc = _text_of(ser.get("SeriesDescription") or ser.get("series_description"))
            if sdesc:
                meta.citation.series_info = sdesc

    meta.purpose.extend(_extract_ml_entries(raw_value.get("Purpose") or raw_value.get("purpose")))

    cov = raw_value.get("Coverage") or raw_value.get("coverage") or {}
    if isinstance(cov, dict):
        for tc in _as_list(cov.get("TemporalCoverage") or cov.get("temporal_coverage")):
            if isinstance(tc, dict):
                for rd in _as_list(tc.get("ReferenceDate") or tc.get("reference_date")):
                    if isinstance(rd, dict):
                        start = _text_of(rd.get("StartDate") or rd.get("start_date")) or None
                        end = _text_of(rd.get("EndDate") or rd.get("end_date")) or None
                        simple = _text_of(rd.get("SimpleDate") or rd.get("simple_date")) or None
                        if start or end or simple:
                            meta.coverage.temporal.append(
                                StudyDateRange(start=start, end=end, date=simple)
                            )
        for sc in _as_list(cov.get("SpatialCoverage") or cov.get("spatial_coverage")):
            if isinstance(sc, dict):
                desc = _text_of(sc.get("Description") or sc.get("description"))
                if desc:
                    meta.coverage.geographic_coverage.append(desc)
        for top in _as_list(cov.get("TopicalCoverage") or cov.get("topical_coverage")):
            if isinstance(top, dict):
                for kw in _as_list(top.get("Keyword") or top.get("keyword")):
                    term = _text_of(kw)
                    if term:
                        meta.subjects.keywords.append(
                            StudyKeywordEntry(term=term, lang=_lang_of(kw))
                        )
                for subj in _as_list(top.get("Subject") or top.get("subject")):
                    term = _text_of(subj)
                    if term:
                        meta.subjects.topics.append(
                            StudyKeywordEntry(term=term, lang=_lang_of(subj))
                        )

    for fi in _as_list(raw_value.get("FundingInformation") or raw_value.get("funding_information")):
        if isinstance(fi, dict):
            ag = _text_of(fi.get("AgencyOrganizationReference") or fi.get("Description"))
            gn = _text_of(fi.get("GrantNumber") or fi.get("grant_number")) or None
            if ag or gn:
                meta.funding.append(StudyGrantEntry(agency=ag or "Unknown", grant_number=gn))

    for au in _as_list(raw_value.get("AnalysisUnit") or raw_value.get("analysis_unit")):
        if _text_of(au):
            meta.coverage.analysis_units.append(_text_of(au))
    for kd in _as_list(raw_value.get("KindOfData") or raw_value.get("kind_of_data")):
        if _text_of(kd):
            meta.coverage.kind_of_data.append(_text_of(kd))

    embargo = _text_of(raw_value.get("Embargo") or raw_value.get("embargo"))
    if embargo:
        meta.access.embargo = embargo

    for note in _as_list(raw_value.get("Note") or raw_value.get("note")):
        if _text_of(note):
            meta.notes.append(_text_of(note))

    year_from_uap: str | None = None
    for uap in _as_list(raw_value.get("UserAttributePair") or raw_value.get("user_attribute_pair")):
        if isinstance(uap, dict):
            key = _text_of(uap.get("AttributeKey") or uap.get("attribute_key"))
            val = _text_of(uap.get("AttributeValue") or uap.get("attribute_value"))
            if key.lower() == "year" and val:
                year_from_uap = val

    external_ref = _pick_external_ref(meta.citation.identifiers)
    year = _first_year(
        year_from_uap,
        meta.citation.publication_date,
        *(d.date or d.start for d in meta.coverage.temporal),
    )
    return external_ref, year, meta.to_compact_dict()


def extract_study_metadata(
    raw_value: dict[str, Any],
) -> tuple[str | None, int | None, dict[str, Any], dict[str, str]]:
    """Dispatch extraction based on whether ``raw_value`` is DDI-C ``stdyDscr`` or DDI-L."""
    stdy_dscr = raw_value.get("stdyDscr")
    if isinstance(stdy_dscr, dict):
        return extract_study_metadata_from_ddic(stdy_dscr)
    ext_ref, year, compact = extract_study_metadata_from_ddil(raw_value)
    return ext_ref, year, compact, {}
