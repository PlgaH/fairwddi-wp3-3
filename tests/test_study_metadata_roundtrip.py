"""Round-trip tests for StudyUnit.metadata extraction, search, and multi-standard export."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

from fairwddi.exporter import export_metadata
from fairwddi.importer.loader import execute_import, plan_import
from fairwddi.importer.study_metadata import extract_study_metadata_from_ddil
from fairwddi.models import StudyUnit
from fairwddi.search import search_resources

RICH_DDIC_26_XML = """<?xml version="1.0" encoding="utf-8"?>
<codeBook xmlns="ddi:codebook:2_6" version="2.6" xml:lang="en" ID="CB-ELIPSS-2026">
  <docDscr>
    <citation>
      <titlStmt>
        <titl>ELIPSS 2026 Documentation</titl>
        <IDNo agency="fr.cdsp">ELIPSS-2026-DOC</IDNo>
      </titlStmt>
    </citation>
  </docDscr>
  <stdyDscr ID="STDY-ELIPSS-2026">
    <citation>
      <titlStmt>
        <titl>ELIPSS Political Attitudes 2026</titl>
        <subTitl>Annual Panel Wave</subTitl>
        <IDNo agency="DOI">doi:10.21410/dshs_elipss_2026</IDNo>
      </titlStmt>
      <rspStmt>
        <AuthEnty affiliation="Sciences Po / CNRS">CDSP Research Team</AuthEnty>
      </rspStmt>
      <prodStmt>
        <producer abbr="CDSP">Centre de Donnees Socio-Politiques</producer>
        <copyright>CC BY-SA 4.0</copyright>
        <prodDate date="2026-06-15">2026-06-15</prodDate>
        <fundAg abbr="ANR">Agence Nationale de la Recherche</fundAg>
        <grantNo agency="ANR">ANR-21-ESRE-0035</grantNo>
      </prodStmt>
      <distStmt>
        <distrbtr abbr="Quetelet">Quetelet-PROGEDO-Diffusion</distrbtr>
      </distStmt>
      <serStmt>
        <serName>ELIPSS Longitudinal Panel</serName>
      </serStmt>
    </citation>
    <stdyInfo>
      <subject>
        <keyword vocab="ELSST"
                 vocabURI="https://elsst.cessda.eu/id/4/trust">Political trust</keyword>
        <topcClas vocab="CESSDA Topic Classification">Politics</topcClas>
      </subject>
      <abstract>Longitudinal survey measuring trust in institutions in France.</abstract>
      <sumDscr>
        <timePrd date="2026-01-01" event="start">2026-01-01</timePrd>
        <timePrd date="2026-03-31" event="end">2026-03-31</timePrd>
        <collDate date="2026-02-01" event="start">2026-02-01</collDate>
        <nation abbr="FR">France</nation>
        <geogCover>Metropolitan France</geogCover>
        <anlyUnit>Individual</anlyUnit>
        <universe>French residents aged 18 and older</universe>
        <dataKind>Survey data</dataKind>
      </sumDscr>
    </stdyInfo>
    <method>
      <dataColl>
        <timeMeth>Longitudinal: Panel</timeMeth>
        <dataCollector>CDSP</dataCollector>
        <sampProc>Probability: Stratified</sampProc>
        <collMode>Self-administered questionnaire: Web-based (CAWI)</collMode>
      </dataColl>
    </method>
    <dataAccs>
      <useStmt>
        <conditions>Available for academic research and teaching.</conditions>
        <citReq>Please cite CDSP and DOI in all publications.</citReq>
      </useStmt>
    </dataAccs>
  </stdyDscr>
  <fileDscr ID="F1">
    <fileTxt>
      <fileName>elipss_2026.csv</fileName>
      <dimensns>
        <caseQnty>1500</caseQnty>
        <varQnty>1</varQnty>
      </dimensns>
    </fileTxt>
  </fileDscr>
  <dataDscr>
    <var ID="V1" name="q1_trust" files="F1">
      <labl>Trust in Parliament</labl>
      <qstn>
        <qstnLit>Do you trust the national parliament?</qstnLit>
      </qstn>
      <catgry>
        <catValu>1</catValu>
        <labl>Yes</labl>
      </catgry>
      <catgry>
        <catValu>2</catValu>
        <labl>No</labl>
      </catgry>
    </var>
  </dataDscr>
</codeBook>
"""


def test_ddic_import_preserves_study_metadata_and_roundtrips(db, tmp_path: Path):
    src_xml = tmp_path / "elipss_2026.ddic.xml"
    src_xml.write_text(RICH_DDIC_26_XML, encoding="utf-8")

    # Import via plan_import + execute_import (DDI-C stream -> StudyUnit)
    plan = plan_import(src_xml, auto_approve=True)
    execute_import(plan)

    su = StudyUnit.objects.first()
    assert su is not None
    assert su.external_ref == "doi:10.21410/dshs_elipss_2026"
    assert su.year == 2026
    assert isinstance(su.metadata, dict)
    assert su.metadata["citation"]["creators"][0]["name"] == "CDSP Research Team"
    assert su.metadata["funding"][0]["grant_number"] == "ANR-21-ESRE-0035"
    assert su.metadata["coverage"]["nations"][0]["abbr"] == "FR"
    assert su.metadata["subjects"]["keywords"][0]["term"] == "Political trust"
    assert su.metadata["methodology"]["sampling_procedure"] == ["Probability: Stratified"]

    # Search matches creator/nation/keyword inside StudyUnit.metadata
    hits_creator = search_resources("CDSP Research Team", resource_types=["StudyUnit"])
    assert len(hits_creator) == 1 and hits_creator[0].urn == su.urn
    hits_kw = search_resources("Political trust", resource_types=["StudyUnit"])
    assert len(hits_kw) == 1 and hits_kw[0].urn == su.urn

    # Export to DDI-C 2.6 and verify rich stdyDscr round-trip
    ddic_res = export_metadata(
        f"study:{su.urn}",
        "ddic26",
        validate_output=True,
        profile="recommended",
    )
    assert ddic_res.manifest.validated is True
    assert "CDSP Research Team" in ddic_res.content
    assert "ANR-21-ESRE-0035" in ddic_res.content
    assert "Political trust" in ddic_res.content
    assert "Probability: Stratified" in ddic_res.content
    assert "Available for academic research" in ddic_res.content
    root_c = ET.fromstring(ddic_res.content)
    ns_c = {"c": "ddi:codebook:2_6"}
    nation_el = root_c.find(".//c:nation", ns_c)
    assert nation_el is not None and nation_el.attrib.get("abbr") == "FR"

    # Export to DDI-L 4.0 (DDIInstance)
    ddil4_res = export_metadata(f"study:{su.urn}", "ddil4", packaging="instance")
    assert "CDSP Research Team" in ddil4_res.content
    assert "ANR-21-ESRE-0035" in ddil4_res.content
    assert "ELIPSS Longitudinal Panel" in ddil4_res.content
    assert "Political trust" in ddil4_res.content

    # Export to DDI-L 3.3 (DDIInstance, strict=True)
    ddil33_res = export_metadata(f"study:{su.urn}", "ddil33", packaging="instance", strict=True)
    assert ddil33_res.manifest.validated is True
    assert ddil33_res.manifest.issues == []
    assert "CDSP Research Team" in ddil33_res.content
    assert "ANR-21-ESRE-0035" in ddil33_res.content
    assert "Political trust" in ddil33_res.content


def test_ddil_study_metadata_extractor():
    raw_ddil = {
        "Citation": {
            "Creator": [
                {
                    "CreatorName": {
                        "Name": [{"@language": "en", "@value": "Sciences Po CDSP"}]
                    }
                }
            ],
            "Publisher": [
                {"PublisherName": {"Name": [{"@language": "en", "@value": "CDSP"}]}}
            ],
            "PublicationDate": {"SimpleDate": "2025-11-01"},
            "InternationalIdentifier": [
                {"IdentifierContent": "doi:10.21410/dshs_2025", "ManagingAgency": "DOI"}
            ],
        },
        "SeriesStatement": [{"SeriesName": "ELIPSS Panel"}],
        "Coverage": {
            "TemporalCoverage": [
                {"ReferenceDate": [{"StartDate": "2025-01", "EndDate": "2025-12"}]}
            ],
            "TopicalCoverage": [{"Keyword": [{"@value": "Elections", "@language": "en"}]}],
        },
        "AnalysisUnit": ["Individual"],
        "KindOfData": ["Survey data"],
    }
    ext_ref, year, compact = extract_study_metadata_from_ddil(raw_ddil)
    assert ext_ref == "doi:10.21410/dshs_2025"
    assert year == 2025
    assert compact["citation"]["creators"][0]["name"] == "Sciences Po CDSP"
    assert compact["citation"]["publishers"][0]["name"] == "CDSP"
    assert compact["citation"]["series_name"] == "ELIPSS Panel"
    assert compact["coverage"]["temporal"][0]["start"] == "2025-01"
    assert compact["subjects"]["keywords"][0]["term"] == "Elections"


def test_ddic_upgrade_to_ddi40_import_export_without_sibling(db, tmp_path: Path):
    """True end-to-end: DDI-C -> upgrade to DDI 4.0 JSON -> import (no sibling XML) -> export."""
    from fairwddi.importer.preflight import upgrade_ddic_to_ddil

    src_dir = tmp_path / "src"
    iso_dir = tmp_path / "isolated"
    src_dir.mkdir()
    iso_dir.mkdir()

    src_xml = src_dir / "elipss_2026.ddic.xml"
    src_xml.write_text(RICH_DDIC_26_XML, encoding="utf-8")

    ddi4_path = iso_dir / "elipss_2026_upgraded.ddi40.json"
    upgrade_ddic_to_ddil(src_xml, output_path=ddi4_path, output_format="ddi4-json")
    assert ddi4_path.exists()

    # Import ONLY the upgraded .ddi40.json from an isolated directory (zero sibling XML!)
    plan = plan_import(ddi4_path, auto_approve=True)
    execute_import(plan)

    su = StudyUnit.objects.first()
    assert su is not None
    assert su.external_ref == "doi:10.21410/dshs_elipss_2026"
    assert su.year == 2026
    assert su.metadata["citation"]["creators"][0]["name"] == "CDSP Research Team"
    assert su.metadata["citation"]["series_name"] == "ELIPSS Longitudinal Panel"
    assert any(
        d["name"] == "Quetelet-PROGEDO-Diffusion"
        for d in su.metadata["citation"].get("distributors", [])
    )
    assert any(
        kw["term"] == "Political trust" and kw.get("vocab") == "ELSST"
        for kw in su.metadata["subjects"]["keywords"]
    )
    assert any(
        "Probability: Stratified" in s for s in su.metadata["methodology"]["sampling_procedure"]
    )
    assert any(
        "CAWI" in m for m in su.metadata["methodology"]["collection_mode"]
    )
    assert su.metadata["coverage"]["universe"]

    # Export back to DDI-C 2.6 and DDI-L 3.3 (strict)
    ddic_out = export_metadata(f"study:{su.urn}", "ddic26", validate_output=True)
    assert ddic_out.manifest.validated is True
    assert "CDSP Research Team" in ddic_out.content
    assert "ELIPSS Longitudinal Panel" in ddic_out.content
    assert "Political trust" in ddic_out.content
    assert "Probability: Stratified" in ddic_out.content
    assert "Quetelet-PROGEDO-Diffusion" in ddic_out.content

    ddil33_out = export_metadata(f"study:{su.urn}", "ddil33", packaging="instance", strict=True)
    assert ddil33_out.manifest.validated is True
    assert "CDSP Research Team" in ddil33_out.content
    assert "Political trust" in ddil33_out.content
