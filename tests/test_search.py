"""Tests for minimal database search (`fairwddi.search` and `fairwddi search` CLI)."""

from __future__ import annotations

import json

from typer.testing import CliRunner

from fairwddi.cli import app
from fairwddi.exporter import export_metadata
from fairwddi.search import search_resources
from tests.test_exporter import sample_bank  # noqa: F401


def test_search_resources_by_text_and_types(sample_bank):  # noqa: F811
    # Multilingual text match (English question text)
    hits_en = search_resources("Parliament", resource_types=["QuestionItem"])
    assert len(hits_en) == 1
    assert hits_en[0].urn == "urn:ddi:fr.cdsp:QI-TRUST:1.0.0"

    # Multiple resource types (case-insensitive)
    hits_multi = search_resources(
        "confiance",
        resource_types=["questionitem", "representedvariable"],
    )
    types_found = {h.resource_type for h in hits_multi}
    assert types_found == {"QuestionItem", "RepresentedVariable"}

    # Type-only listing without text filter
    studies = search_resources(resource_types=["StudyUnit"])
    assert len(studies) == 1
    assert studies[0].urn == "urn:ddi:fr.cdsp:SU-2026:1.0.0"

    # Unknown type returns empty list cleanly
    assert search_resources(resource_types=["NonExistentType"]) == []


def test_cli_search_json_and_save_group_to_export(sample_bank, monkeypatch):  # noqa: F811
    monkeypatch.setattr("fairwddi.cli.configure_django_for_cli", lambda: None)
    runner = CliRunner()

    # JSON output with multiple -t filters
    res = runner.invoke(
        app,
        ["search", "parlement", "-t", "QuestionItem", "-t", "InstanceVariable", "--json"],
    )
    assert res.exit_code == 0, res.output
    data = json.loads(res.output)
    assert len(data) == 2
    assert {item["resource_type"] for item in data} == {"QuestionItem", "InstanceVariable"}

    # Save search results into a Group, then export that Group directly!
    res_save = runner.invoke(
        app,
        [
            "search",
            "parlement",
            "-t",
            "QuestionItem",
            "--save-group",
            "Parlement Questions",
            "--slug",
            "parlement-q",
        ],
    )
    assert res_save.exit_code == 0, res_save.output
    assert "group:parlement-q" in res_save.output

    exported = export_metadata("group:parlement-q", "ddil33", strict=True)
    assert "urn:ddi:fr.cdsp:QI-TRUST:1.0.0" in exported.content


def test_cli_search_table_keeps_urn_unbroken(sample_bank, monkeypatch):  # noqa: F811
    monkeypatch.setattr("fairwddi.cli.configure_django_for_cli", lambda: None)
    runner = CliRunner()

    res = runner.invoke(app, ["search", "-t", "StudyUnit"])
    assert res.exit_code == 0, res.output
    assert "urn:ddi:fr.cdsp:SU-2026:1.0.0" in res.output
