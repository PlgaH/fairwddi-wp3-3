# Changelog

All notable changes to `fairwddi-lifecycle` are documented in this file.

## [0.1.1] - 2026-12-07

### Fixed
- **DDI-L 4.0 Study Metadata & Context Resolution (`dartfx-ddi` `f1cd4bc4`)**:
  - Updated `extract_study_metadata_from_ddil()` to parse COGS DDI 4.0 `@value`/`@language`/`Name`/`MultilingualStringValue` fields, `GYear`/`GYearMonth`/`Date` COGS dates, `PublisherRole` (`Distributor` vs. `Producer`), `ContributorRole`, and `ControlledVocabularyName`/`ControlledVocabularyURN`.
  - Resolved linked `Universe`, `DataCollection`, `Methodology`, `OtherMaterial`, and `Organization` objects from the same streamed DDI-L document into `StudyUnit.metadata`, with automatic sibling `.ddic.xml` fallback for legacy artifacts.
  - Added `<othrStdyMat><relStdy>` export support in `DdiCodebook26Serializer`.
- **Re-Import Enrichment & Rollback (`fairwddi.importer.loader`)**:
  - Enriched existing `StudyUnit` rows (`metadata`, `external_ref`, `year`) on `reuse` during re-imports.
  - Fixed `undo_import()` (`--force-reload`) to remove batch-owned `StudyInstrument` links between reused `StudyUnit`s and newly created `Instrument`s before external-reference checks.

### Changed
- Upgraded `dartfx-ddi` dependency to `0.4.0` (`f1cd4bc4`).

## [0.1.0] - 2026-12-06

### Added
- **Minimal CLI Search (`fairwddi search`)**:
  - Added `fairwddi.search.search_resources()` and `fairwddi search [QUERY] [-t/--type ...] [--origin ...] [--json] [--save-group ...]` with unbroken single-line URNs in console output.
- **Rich Study-Level Metadata (`StudyUnit.metadata`)**:
  - Added structured `StudyUnit.metadata` JSONB column backed by Pydantic v2 `StudyMetadata` (`citation`, `coverage`, `subjects`, `methodology`, `funding`, `access`, `purpose`, `notes`).
  - Added DDI-C `<stdyDscr>` and DDI-L 3.3/4.0 `StudyUnit` metadata extractors wired into `fairwddi.importer.loader`, persisting `external_ref`, `year`, `description`, `metadata`, and `extended_attributes`.
  - Enriched DDI-L 4.0, DDI-L 3.3, and DDI-C 2.6 exporters, `fairwddi search`, and `/api/surveys` with `StudyUnit.metadata`.
- **Multi-Standard Metadata Export Engine (`fairwddi.exporter`)**:
  - Added unified `export_metadata()` entry point and bulk-hydrated `ExportBundle` with configurable transitive dependency closure (`--closure full|none`) and machine-readable `ExportManifest` audit reports.
  - **DDI-Lifecycle 4.0 (`ddil4` / `ddi-l@4.0`)**: Shared `ExportBundle -> model_4_0_rc1` assembler supporting `ResourcePackage` (default) and `DDIInstance` packaging in XML, JSON, and JSONL.
  - **DDI-Lifecycle 3.3 (`ddil33` / `ddi-l@3.3`)**: Multi-namespace XML export powered by `dartfx-ddi` 0.4.0's XSD-derived `codec_3_3` (`to_ddi33_element`, `validate_ddi33_compatibility`), supporting `package` (`<g:ResourcePackage>`, default), `instance` (`<ddi:DDIInstance>`), and `fragment` (`<ddi:FragmentInstance>`).
  - **DDI-Codebook 2.6 (`ddic26` / `ddi-c@2.6`)**: StudyUnit-scoped flattening (`CV -> RV -> IV`, `QuestionItem`, `CodeList`/`Category`, descriptive statistics, and response frequencies) with root `xml:lang` inheritance, optional `--multilingual` siblings, and `--validate --profile <recommended|cessda|ddi-lite|schema|cdif>`.
  - **DDI-CDI 1.1 (`ddicdi` / `ddi-cdi@1.1`)**: Always targets `model_1_1_0` RDF serialization (JSON-LD, Turtle, RDF/XML) with transparent loss warnings for survey-only entities (`QuestionItem`/`Instrument`) and optional SHACL validation (`shacl_validate_ddi_cdi`).
  - Added `fairwddi export` CLI command and `GET /api/export` + `GET /api/export/preview` REST API endpoints.
- **Scheme Selection & Saved-Search Groups**:
  - Extended `fairwddi.groups.resolver` with `scheme:<urn>` across all 6 DDI `*Scheme` models.
  - Added `create_search_result_group()` in `fairwddi.groups.manager` (`group_type="search_result"`, query metadata persisted in `extended_attributes`) for future discovery UI integration.
- **Preflight & Streaming Enhancements (`dartfx-ddi` 0.4.0)**:
  - Dynamic built-in DDI-C profile discovery (`cessda`, `ddi-lite`, `cdif`, `recommended`, `schema`) in `fairwddi preflight`.
  - Bilingual DDI-C assessment and merge (`merge_bilingual_ddic` / `fairwddi preflight merge-i18n`) via `dartfx.ddi.ddicodebook.i18n`.
  - Markdown study briefs (`generate_ddic_brief` / `fairwddi preflight brief`) via `dartfx.ddi.ddicodebook.markdown`.
  - `<concept vocabURI="...">` extraction into `Concept` nodes during DDI-C streaming and typed `stream_ddi_l_33_models()` streaming helper.
  - Optional pivot-translation matching (`CachedTranslationBridge`) in `fairwddi.compare.syntactic` and standardized `LINEAGE_PREDICATES` in `fairwddi.harmonize.manager`.

### Changed
- Upgraded `dartfx-ddi` dependency from `0.3.0` (`5329468a`) to `0.4.0` (`1b2a0e8b`).

## [0.1.0-RC1] - 2026-11-12

### Added
- Initial Sphinx documentation deployed under `/docs`.
- Standard-agnostic PostgreSQL 17 schema with `UrnRegistry` supertype master table.
- Streaming XML ingestion, multi-algorithm content fingerprinting, multilingual JSONB, Django Ninja REST API, and comparison-driven harmonization CLI.
