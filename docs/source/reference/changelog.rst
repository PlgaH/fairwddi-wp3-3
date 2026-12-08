Changelog & Project Roadmap
============================

Project Timeline Overview
-------------------------

* **Phase I: Audit and Modeling** (July 20 – September 30, 2026)
  * Deliverable: Technical audit report, formal DDI profile, validated SQL target schema.
* **Phase II: Python Library Development** (August 17 – October 31, 2026)
  * Deliverable: Python library (``fairwddi``), Pydantic v2 schemas, streaming ETL pipeline, REST API.
* **Phase III: Finalization and Support** (October 19 – December 18, 2026)
  * Deliverable: CDSP infrastructure integration, DDI-Lifecycle export script, closure dossier.

Release History
---------------

Version 0.1.1 (2026-12-07)
~~~~~~~~~~~~~~~~~~~~~~~~~~

* **``dartfx-ddi`` ``f1cd4bc4`` & Full StudyUnit Metadata Round-Trip**: Added ``StudyUnit.metadata`` JSONB (backed by ``StudyMetadata``), COGS DDI 4.0 ``@value``/``@language``/``GYear``/``GYearMonth`` parsing, linked ``Universe``/``DataCollection``/``Methodology``/``OtherMaterial`` resolution, ``<othrStdyMat><relStdy>`` DDI-C 2.6 export, in-place ``StudyUnit`` enrichment on re-import, and ``undo_import`` fix for ``--force-reload`` ``StudyInstrument`` rollback.
* **CLI Search & Default-File Export**: Added ``fairwddi search`` (with unbroken single-line URNs and ``--save-group``) and default file output for ``fairwddi export`` (with ``--stdout``).

Version 0.1.0 (2026-12-06)
~~~~~~~~~~~~~~~~~~~~~~~~~~

* **Multi-Standard Metadata Export Engine** (``fairwddi.exporter``): Added ``fairwddi export`` CLI, ``/api/export`` & ``/api/export/preview`` REST endpoints, and bulk-hydrated ``ExportBundle`` with transitive closure supporting **DDI-L 4.0** (XML/JSON/JSONL), **DDI-L 3.3** (``ResourcePackage``, ``DDIInstance``, ``FragmentInstance`` via ``codec_3_3``), **DDI-C 2.6** (StudyUnit flattening with root ``xml:lang`` inheritance and profile validation), and **DDI-CDI 1.1** (JSON-LD/Turtle/RDF-XML with SHACL validation).
* **Scheme Selection & Saved-Search Groups**: Extended ``fairwddi.groups.resolver`` with ``scheme:<urn>`` across all 6 DDI ``*Scheme`` models and added ``create_search_result_group()`` for saving discovery query results as reusable Groups.
* **``dartfx-ddi`` 0.4.0 Integration**: Upgraded ``dartfx-ddi`` to ``0.4.0``, adding dynamic built-in DDI-C profile discovery (``cessda``, ``ddi-lite``, ``cdif``, ``recommended``, ``schema``), bilingual DDI-C merging (``fairwddi preflight merge-i18n``), Markdown study briefs (``fairwddi preflight brief``), ``vocabURI`` concept extraction, typed DDI-L 3.3 streaming, and pivot-translation / lineage helpers.

Version 0.1.0-RC1 (2026-11-12)
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

* **Initial Sphinx Documentation**: Initialized comprehensive documentation for administrators, developers, and contributors deployed under ``/docs``.
* **Standard-Agnostic Schema**: Landed 30 PostgreSQL 17 models with `UrnRegistry` supertype master table.
* **Streaming XML Ingestion**: Implemented low-memory XML fragment streaming using `lxml.etree.iterparse` and `dartfx-ddi`.
* **Multi-Algorithm Hashing**: Implemented SHA-256 and BLAKE3 canonical JSON fingerprinting.
* **Multilingual JSONB**: Implemented ISO 639-1 multilingual text dictionaries with Unicode NFKC normalization.
* **Django Ninja REST API**: Launched async OpenAPI 3.0 endpoints and the interactive 28-model architecture explorer.
* **Automated Harmonization**: Added `fairwddi harmonize` CLI command suite for cross-survey variable clustering.
