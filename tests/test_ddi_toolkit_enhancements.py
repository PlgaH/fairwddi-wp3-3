"""Tests verifying dartfx-ddi 0.4.0 enhancements integrated into fairwddi."""

from __future__ import annotations

from pathlib import Path

from fairwddi.exporter import export_metadata
from fairwddi.importer.preflight import (
    _resolve_ddic_profile,
    generate_ddic_brief,
    merge_bilingual_ddic,
)
from fairwddi.importer.profiles import ImportProfile
from fairwddi.importer.streaming import stream_ddi_c_xml, stream_ddi_l_33_models
from tests.test_exporter import sample_bank  # noqa: F401


def test_dynamic_ddic_builtin_profiles():
    assert _resolve_ddic_profile("cessda") == "cessda"
    assert _resolve_ddic_profile("ddi-lite") == "ddi-lite"
    assert _resolve_ddic_profile("cdif") == "cdif"
    assert _resolve_ddic_profile("recommended") == "recommended"
    assert _resolve_ddic_profile("schema") == "schema"


def test_preflight_bilingual_ddic_merge_and_brief(sample_bank, tmp_path: Path):  # noqa: F811
    study_spec = f"study:{sample_bank['study'].urn}"
    fr_path = tmp_path / "study_fr.xml"
    en_path = tmp_path / "study_en.xml"
    merged_path = tmp_path / "study_bilingual.xml"
    brief_path = tmp_path / "study_brief.md"

    export_metadata(study_spec, "ddic26", lang="fr", output_path=fr_path)
    export_metadata(study_spec, "ddic26", lang="en", output_path=en_path)

    merge_res = merge_bilingual_ddic(
        fr_path,
        en_path,
        output_path=merged_path,
        auto_approve=True,
        validate=True,
        profile="recommended",
    )
    assert merged_path.exists()
    assert merge_res["validated"] is True
    merged_xml = merged_path.read_text(encoding="utf-8")
    assert "ELIPSS Survey 2026" in merged_xml
    assert "Enquête ELIPSS 2026" in merged_xml

    brief_res = generate_ddic_brief(fr_path, output_path=brief_path)
    assert brief_path.exists()
    assert brief_res["char_count"] > 50
    assert "q1_trust" in brief_res["markdown"]


def test_ddic_streaming_extracts_vocab_uri_concepts(sample_bank, tmp_path: Path):  # noqa: F811
    study_spec = f"study:{sample_bank['study'].urn}"
    ddic_path = tmp_path / "study.ddic26.xml"
    export_metadata(study_spec, "ddic26", lang="fr", output_path=ddic_path)

    nodes = list(stream_ddi_c_xml(ddic_path, ImportProfile(name="test")))
    concept_nodes = [n for n in nodes if n.resource_type == "Concept"]
    assert len(concept_nodes) == 1
    assert concept_nodes[0].raw_value["uri"] == "https://elsst.cessda.eu/id/4/trust"
    assert concept_nodes[0].raw_value["vocabulary"] == "ELSST"


def test_stream_ddi_l_33_models_roundtrip(sample_bank, tmp_path: Path):  # noqa: F811
    from dartfx.ddi.ddilifecycle import model_3_3

    ddi33_path = tmp_path / "group.ddi33.xml"
    export_metadata("group:trust-search", "ddil33", output_path=ddi33_path)

    streamed = list(stream_ddi_l_33_models(ddi33_path, resource_types=["QuestionItem"]))
    assert len(streamed) >= 1
    assert isinstance(streamed[0], model_3_3.QuestionItem)
    assert streamed[0].urn == "urn:ddi:fr.cdsp:QI-TRUST:1.0.0"


def test_ddicdi_shacl_validation_hook(sample_bank):  # noqa: F811
    res = export_metadata("group:trust-search", "ddicdi", validate_output=True)
    assert res.manifest.target_format == "ddi-cdi@1.1"
    assert isinstance(res.manifest.validated, bool)
