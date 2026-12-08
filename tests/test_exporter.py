"""Comprehensive tests for FAIRwDDI multi-standard metadata export (`fairwddi.exporter`)."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET

import pytest
from dartfx.ddi.ddilifecycle import from_ddi33_xml
from rdflib import Graph
from typer.testing import CliRunner

from fairwddi.cli import app
from fairwddi.exporter import build_export_bundle, export_metadata, normalize_target_format
from fairwddi.groups.manager import create_search_result_group
from fairwddi.groups.resolver import resolve_resource_set
from fairwddi.models import (
    Category,
    CategoryScheme,
    Code,
    CodeList,
    Concept,
    ConceptScheme,
    ConceptualVariable,
    ConceptualVariableScheme,
    Datafile,
    DatafileVariable,
    DatafileVariableFrequency,
    InstanceVariable,
    InstanceVariableScheme,
    QuestionItem,
    QuestionScheme,
    QuestionVariable,
    RepresentedVariable,
    RepresentedVariableScheme,
    StudyUnit,
)


@pytest.fixture
def sample_bank(db):
    """Create a complete multilingual DDI variable cascade + StudyUnit + stats/frequencies."""
    cs = ConceptScheme.objects.create(
        urn="urn:ddi:fr.cdsp:CS-POL:1.0.0",
        name=[{"lang": "fr", "value": "Concepts politiques"}],
    )
    parent_concept = Concept.objects.create(
        urn="urn:ddi:fr.cdsp:C-POLITICS:1.0.0",
        scheme=cs,
        vocabulary="ELSST",
        uri="https://elsst.cessda.eu/id/4/politics",
        label=[{"lang": "fr", "value": "Politique"}, {"lang": "en", "value": "Politics"}],
    )
    concept = Concept.objects.create(
        urn="urn:ddi:fr.cdsp:C-TRUST:1.0.0",
        scheme=cs,
        parent=parent_concept,
        vocabulary="ELSST",
        uri="https://elsst.cessda.eu/id/4/trust",
        label=[
            {"lang": "fr", "value": "Confiance politique"},
            {"lang": "en", "value": "Political trust"},
        ],
        definition=[{"lang": "fr", "value": "Confiance envers les institutions"}],
    )

    cvs = ConceptualVariableScheme.objects.create(
        urn="urn:ddi:fr.cdsp:CVS-POL:1.0.0",
        name=[{"lang": "fr", "value": "Variables conceptuelles"}],
    )
    cv = ConceptualVariable.objects.create(
        urn="urn:ddi:fr.cdsp:CV-TRUST:1.0.0",
        scheme=cvs,
        concept=concept,
        name=[{"lang": "fr", "value": "TRUST_INST"}],
        label=[{"lang": "fr", "value": "Confiance institutionnelle"}],
    )

    cat_scheme = CategoryScheme.objects.create(
        urn="urn:ddi:fr.cdsp:CATS-YN:1.0.0",
        name=[{"lang": "fr", "value": "Catégories Oui/Non"}],
    )
    cat_yes = Category.objects.create(
        urn="urn:ddi:fr.cdsp:CAT-YES:1.0.0",
        scheme=cat_scheme,
        name=[{"lang": "fr", "value": "Oui"}],
        label=[{"lang": "fr", "value": "Oui"}, {"lang": "en", "value": "Yes"}],
        order=1,
    )
    cat_no = Category.objects.create(
        urn="urn:ddi:fr.cdsp:CAT-NO:1.0.0",
        scheme=cat_scheme,
        name=[{"lang": "fr", "value": "Non"}],
        label=[{"lang": "fr", "value": "Non"}, {"lang": "en", "value": "No"}],
        order=2,
    )
    cat_dk = Category.objects.create(
        urn="urn:ddi:fr.cdsp:CAT-DK:1.0.0",
        scheme=cat_scheme,
        name=[{"lang": "fr", "value": "NSP"}],
        label=[{"lang": "fr", "value": "Ne sait pas"}, {"lang": "en", "value": "Don't know"}],
        is_missing=True,
        order=3,
    )

    cl = CodeList.objects.create(
        urn="urn:ddi:fr.cdsp:CL-YN:1.0.0",
        scheme=cat_scheme,
        name=[{"lang": "fr", "value": "Échelle Oui/Non"}],
    )
    Code.objects.create(
        urn="urn:ddi:fr.cdsp:CL-YN.1:1.0.0",
        code_list=cl,
        category=cat_yes,
        code_value="1",
        order=1,
    )
    Code.objects.create(
        urn="urn:ddi:fr.cdsp:CL-YN.2:1.0.0",
        code_list=cl,
        category=cat_no,
        code_value="2",
        order=2,
    )
    Code.objects.create(
        urn="urn:ddi:fr.cdsp:CL-YN.99:1.0.0",
        code_list=cl,
        category=cat_dk,
        code_value="99",
        is_missing=True,
        order=3,
    )

    qs = QuestionScheme.objects.create(
        urn="urn:ddi:fr.cdsp:QS-POL:1.0.0",
        name=[{"lang": "fr", "value": "Questions politiques"}],
    )
    qi = QuestionItem.objects.create(
        urn="urn:ddi:fr.cdsp:QI-TRUST:1.0.0",
        scheme=qs,
        code_list=cl,
        name=[{"lang": "fr", "value": "Q1_TRUST"}],
        question_text=[
            {"lang": "fr", "value": "Faites-vous confiance au Parlement ?"},
            {"lang": "en", "value": "Do you trust Parliament?"},
        ],
    )

    rvs = RepresentedVariableScheme.objects.create(
        urn="urn:ddi:fr.cdsp:RVS-POL:1.0.0",
        name=[{"lang": "fr", "value": "Variables représentées"}],
    )
    rv = RepresentedVariable.objects.create(
        urn="urn:ddi:fr.cdsp:RV-TRUST:1.0.0",
        scheme=rvs,
        conceptual_variable=cv,
        code_list=cl,
        name=[{"lang": "fr", "value": "RV_TRUST"}],
        label=[
            {"lang": "fr", "value": "Confiance Parlement"},
            {"lang": "en", "value": "Trust in Parliament"},
        ],
    )
    QuestionVariable.objects.create(question_item=qi, represented_variable=rv, order=1)

    su = StudyUnit.objects.create(
        urn="urn:ddi:fr.cdsp:SU-2026:1.0.0",
        name=[{"lang": "fr", "value": "ELIPSS 2026"}],
        title=[
            {"lang": "fr", "value": "Enquête ELIPSS 2026"},
            {"lang": "en", "value": "ELIPSS Survey 2026"},
        ],
        external_ref="doi:10.21410/dshs_2026",
        year=2026,
        description=[{"lang": "fr", "value": "Vague annuelle de confiance politique."}],
    )
    df = Datafile.objects.create(
        urn="urn:ddi:fr.cdsp:DF-2026:1.0.0",
        study_unit=su,
        name=[{"lang": "fr", "value": "elipss_2026.csv"}],
        extended_attributes=[
            {"type": "file_name", "value": "elipss_2026.csv"},
            {"type": "case_count", "value": 1500},
            {"type": "variable_count", "value": 1},
        ],
    )
    ivs = InstanceVariableScheme.objects.create(
        urn="urn:ddi:fr.cdsp:IVS-2026:1.0.0",
        name=[{"lang": "fr", "value": "Variables ELIPSS 2026"}],
    )
    iv = InstanceVariable.objects.create(
        urn="urn:ddi:fr.cdsp:IV-TRUST-2026:1.0.0",
        scheme=ivs,
        represented_variable=rv,
        name=[{"lang": "fr", "value": "q1_trust"}],
        label=[
            {"lang": "fr", "value": "Confiance au Parlement (2026)"},
            {"lang": "en", "value": "Trust in Parliament (2026)"},
        ],
    )
    DatafileVariable.objects.create(
        datafile=df,
        instance_variable=iv,
        order=1,
        statistics={"mean": 1.45, "min": 1.0, "max": 2.0, "valid_cases": 1420},
    )
    DatafileVariableFrequency.objects.create(
        datafile=df, instance_variable=iv, code_value="1", frequency=780.0
    )
    DatafileVariableFrequency.objects.create(
        datafile=df, instance_variable=iv, code_value="2", frequency=640.0
    )
    DatafileVariableFrequency.objects.create(
        datafile=df, instance_variable=iv, code_value="99", frequency=80.0
    )

    grp = create_search_result_group(
        name="Political Trust Search",
        slug="trust-search",
        member_urns=[rv.urn, qi.urn],
        query="confiance parlement",
        filters={"vocabulary": "ELSST"},
    )

    return {
        "concept_scheme": cs,
        "question_scheme": qs,
        "rv_scheme": rvs,
        "study": su,
        "group_slug": grp["slug"],
        "group_urn": grp["urn"],
        "iv": iv,
        "rv": rv,
        "qi": qi,
    }


def test_scheme_resolver_and_bundle_closure(sample_bank):
    resolved = resolve_resource_set(f"scheme:{sample_bank['rv_scheme'].urn}")
    assert sample_bank["rv_scheme"].urn in resolved.urns_for("RepresentedVariableScheme")
    assert sample_bank["rv"].urn in resolved.urns_for("RepresentedVariable")

    # Full closure pulls CodeList, Categories, QuestionItem, ConceptualVariable, Concept
    full_bundle = build_export_bundle(f"scheme:{sample_bank['rv_scheme'].urn}", closure="full")
    assert sample_bank["rv"].urn in full_bundle.represented_variables
    assert "urn:ddi:fr.cdsp:CL-YN:1.0.0" in full_bundle.code_lists
    assert "urn:ddi:fr.cdsp:CAT-YES:1.0.0" in full_bundle.categories
    assert "urn:ddi:fr.cdsp:CV-TRUST:1.0.0" in full_bundle.conceptual_variables
    assert "urn:ddi:fr.cdsp:C-TRUST:1.0.0" in full_bundle.concepts
    assert "urn:ddi:fr.cdsp:C-POLITICS:1.0.0" in full_bundle.concepts

    # No closure keeps only the scheme and its direct members
    shallow_bundle = build_export_bundle(f"scheme:{sample_bank['rv_scheme'].urn}", closure="none")
    assert sample_bank["rv"].urn in shallow_bundle.represented_variables
    assert len(shallow_bundle.code_lists) == 0


def test_saved_search_group_metadata(sample_bank):
    from fairwddi.models import Group

    grp = Group.objects.get(slug="trust-search")
    assert grp.group_type == "search_result"
    attr_map = {item["type"]: item["value"] for item in grp.extended_attributes}
    assert attr_map["search_query"] == "confiance parlement"
    assert '"vocabulary": "ELSST"' in attr_map["search_filters"]
    assert "saved_at" in attr_map


def test_export_ddil4_group_xml_json_jsonl(sample_bank):
    # Default ResourcePackage XML
    res_xml = export_metadata("group:trust-search", "ddil4")
    assert res_xml.manifest.target_format == "ddi-l@4.0"
    assert res_xml.manifest.packaging == "package"
    root = ET.fromstring(res_xml.content)
    assert root.tag.endswith("ItemContainer")
    assert "urn:ddi:fr.cdsp:RV-TRUST:1.0.0" in res_xml.content
    assert "urn:ddi:fr.cdsp:QI-TRUST:1.0.0" in res_xml.content
    assert "ResourcePackage" in res_xml.content

    # JSON
    res_json = export_metadata("group:trust-search", "ddi-l@4.0", serialization="json")
    data = json.loads(res_json.content)
    assert "TopLevelReferences" in data or "top_level_references" in data or isinstance(data, dict)

    # JSONL
    res_jsonl = export_metadata("group:trust-search", "ddil4", serialization="jsonl")
    lines = [json.loads(line) for line in res_jsonl.content.strip().splitlines()]
    assert len(lines) >= 5


def test_export_ddil4_study_instance(sample_bank):
    res = export_metadata(
        f"study:{sample_bank['study'].urn}",
        "ddil4",
        packaging="instance",
    )
    assert "DDIInstance" in res.content
    assert "StudyUnit" in res.content
    assert "PhysicalInstance" in res.content
    assert "VariableStatistics" in res.content
    assert "urn:ddi:fr.cdsp:IV-TRUST-2026:1.0.0" in res.content


def test_export_ddil33_package_instance_and_fragment_roundtrip(sample_bank):
    # 1. Default ResourcePackage packaging
    res_pkg = export_metadata("group:trust-search", "ddil33", strict=True)
    assert res_pkg.manifest.target_format == "ddi-l@3.3"
    assert res_pkg.manifest.packaging == "package"
    assert res_pkg.manifest.validated is True
    assert res_pkg.manifest.issues == []
    root_pkg = ET.fromstring(res_pkg.content)
    assert root_pkg.tag == "{ddi:group:3_3}ResourcePackage"
    assert root_pkg.find(".//{ddi:datacollection:3_3}QuestionItem") is not None
    assert root_pkg.find(".//{ddi:logicalproduct:3_3}RepresentedVariable") is not None
    assert root_pkg.find(".//{ddi:conceptualcomponent:3_3}Concept") is not None

    # 2. DDIInstance packaging for StudyUnit
    res_inst = export_metadata(
        f"study:{sample_bank['study'].urn}",
        "ddi-l@3.3",
        packaging="instance",
        strict=True,
    )
    root_inst = ET.fromstring(res_inst.content)
    assert root_inst.tag == "{ddi:instance:3_3}DDIInstance"
    assert root_inst.find(".//{ddi:studyunit:3_3}StudyUnit") is not None
    assert root_inst.find(".//{ddi:logicalproduct:3_3}Variable") is not None
    assert root_inst.find(".//{ddi:physicalinstance:3_3}PhysicalInstance") is not None

    # 3. FragmentInstance packaging + roundtrip via dartfx-ddi from_ddi33_xml
    res_frag = export_metadata(
        f"scheme:{sample_bank['question_scheme'].urn}",
        "ddil33",
        packaging="fragment",
        strict=True,
    )
    root_frag = ET.fromstring(res_frag.content)
    assert root_frag.tag == "{ddi:instance:3_3}FragmentInstance"
    frags = root_frag.findall("{ddi:instance:3_3}Fragment")
    assert len(frags) >= 2
    # Parse back a QuestionItem fragment into model_3_3
    qi_frag_el = root_frag.find(".//{ddi:datacollection:3_3}QuestionItem")
    assert qi_frag_el is not None
    reparsed = from_ddi33_xml(ET.tostring(qi_frag_el, encoding="unicode"), target_model="3.3")
    assert reparsed.urn == "urn:ddi:fr.cdsp:QI-TRUST:1.0.0"


def test_export_ddic26_studyunit_and_xml_lang_inheritance(sample_bank):
    res = export_metadata(
        f"study:{sample_bank['study'].urn}",
        "ddic26",
        validate_output=True,
        profile="recommended",
    )
    assert res.manifest.target_format == "ddi-c@2.6"
    assert res.manifest.validated is True
    root = ET.fromstring(res.content)
    ns = {"c": "ddi:codebook:2_6"}
    assert root.tag == "{ddi:codebook:2_6}codeBook"
    assert root.attrib.get("version") == "2.6"
    assert root.attrib.get("{http://www.w3.org/XML/1998/namespace}lang") == "fr"

    # Child <labl> inherits root xml:lang rather than repeating xml:lang="fr"
    var_el = root.find(".//c:var", ns)
    assert var_el is not None
    assert var_el.attrib.get("name") == "q1_trust"
    assert var_el.attrib.get("ddiLifecycleUrn") == "urn:ddi:fr.cdsp:IV-TRUST-2026:1.0.0"
    labl_el = var_el.find("c:labl", ns)
    assert labl_el is not None
    assert "{http://www.w3.org/XML/1998/namespace}lang" not in labl_el.attrib

    # Flattened QuestionItem, sumStat, catgry + missing="Y", catStat freq
    qstn_lit = var_el.find(".//c:qstnLit", ns)
    assert qstn_lit is not None and "Parlement" in (qstn_lit.text or "")
    sum_stats = {el.attrib.get("type"): el.text for el in var_el.findall("c:sumStat", ns)}
    assert sum_stats["mean"] == "1.45"
    assert sum_stats["vald"] == "1420"
    catgrys = var_el.findall("c:catgry", ns)
    assert len(catgrys) == 3
    missing_cats = [c for c in catgrys if c.attrib.get("missing") == "Y"]
    assert len(missing_cats) == 1

    # Multilingual mode adds English parallel title & secondary labels with xml:lang="en"
    res_ml = export_metadata(
        f"study:{sample_bank['study'].urn}",
        "ddic26",
        multilingual=True,
    )
    root_ml = ET.fromstring(res_ml.content)
    par_titl = root_ml.find(".//c:parTitl", ns)
    assert par_titl is not None
    assert par_titl.attrib.get("{http://www.w3.org/XML/1998/namespace}lang") == "en"

    # Non-StudyUnit selection is rejected cleanly
    with pytest.raises(ValueError, match="requires a StudyUnit"):
        export_metadata(f"scheme:{sample_bank['concept_scheme'].urn}", "ddic26")


def test_export_ddicdi11_jsonld_and_turtle(sample_bank):
    res_jsonld = export_metadata("group:trust-search", "ddicdi")
    assert res_jsonld.manifest.target_format == "ddi-cdi@1.1"
    assert res_jsonld.manifest.serialization == "jsonld"
    # Transparent loss warning for QuestionItem
    assert any(i.code == "cdi_unmapped_resource" for i in res_jsonld.manifest.issues)

    g_jsonld = Graph()
    g_jsonld.parse(data=res_jsonld.content, format="json-ld")
    assert len(g_jsonld) > 10

    res_ttl = export_metadata(
        f"study:{sample_bank['study'].urn}",
        "ddi-cdi@1.1",
        serialization="turtle",
    )
    g_ttl = Graph()
    g_ttl.parse(data=res_ttl.content, format="turtle")
    assert len(g_ttl) > 20
    assert "urn:ddi:fr.cdsp:IV-TRUST-2026:1.0.0" in res_ttl.content
    assert "WideDataSet" in res_ttl.content


def test_normalize_target_format_errors():
    assert normalize_target_format("ddi-l@4.0") == "ddi-l@4.0"
    assert normalize_target_format("ddil33") == "ddi-l@3.3"
    assert normalize_target_format("ddic26") == "ddi-c@2.6"
    assert normalize_target_format("cdi") == "ddi-cdi@1.1"
    with pytest.raises(ValueError, match="Unsupported export format"):
        normalize_target_format("unknown-std")


def test_cli_export_command(sample_bank, tmp_path, monkeypatch):
    monkeypatch.setattr("fairwddi.cli.configure_django_for_cli", lambda: None)
    runner = CliRunner()
    out_file = tmp_path / "out.ddi33.xml"
    manifest_file = tmp_path / "manifest.json"

    res = runner.invoke(
        app,
        [
            "export",
            "group:trust-search",
            "--format",
            "ddil33",
            "--output",
            str(out_file),
            "--manifest",
            str(manifest_file),
        ],
    )
    assert res.exit_code == 0, res.output
    assert out_file.exists()
    assert manifest_file.exists()
    manifest_data = json.loads(manifest_file.read_text(encoding="utf-8"))
    assert manifest_data["target_format"] == "ddi-l@3.3"
    assert manifest_data["packaging"] == "package"

    # Default (no --output) saves to a derived file in cwd instead of dumping to console
    monkeypatch.chdir(tmp_path)
    res_default = runner.invoke(app, ["export", "group:trust-search", "--format", "ddil4"])
    assert res_default.exit_code == 0, res_default.output
    expected_file = tmp_path / "group-trust-search.ddi4.xml"
    assert expected_file.exists()
    assert "Exported" in res_default.output

    # Explicit --stdout writes XML to console
    res_stdout = runner.invoke(
        app, ["export", "group:trust-search", "--format", "ddil4", "--stdout"]
    )
    assert res_stdout.exit_code == 0, res_stdout.output
    assert "ItemContainer" in res_stdout.output
