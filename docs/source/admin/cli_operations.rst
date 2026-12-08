CLI Operational Reference
=========================

The ``fairwddi`` command-line interface (built with `Typer <https://typer.tiangolo.com/>`_ and `Rich <https://rich.readthedocs.io/>`_) provides database administration, preflight inspection, pure deterministic import, context group curation, three-layer read-only comparison, policy-driven harmonization, and the ASGI REST API server.

Global Options
--------------

.. code-block:: bash

   fairwddi [OPTIONS] COMMAND [ARGS]...

   Options:
     --version, -v   Show package version and exit.
     --help          Show help message and exit.

   Commands:
     db              Database initialization, vocabulary loading, wipe, and DDL export.
     preflight       Preflight readiness checks, profile QA, and DDI-C -> DDI-L upgrades.
     import          Deterministic metadata import (``fairwddi import <file>`` + subcommands).
     group           Curate and inspect reusable DDI resource Groups (canonical URN + slug).
     compare         Read-only two-set, three-layer comparison (syntactic, semantic, conceptual).
     harmonize       Plan, approve, execute, and undo comparison-driven harmonization.
     search          Search DDI resources by resource type(s) and text (with --save-group).
     export          Export metadata to DDI-L 4.0, DDI-L 3.3, DDI-C 2.6, or DDI-CDI 1.1.
     serve / ui      Launch the ASGI REST API server and Question Bank Explorer.

Database Management (``fairwddi db``)
-------------------------------------

.. code-block:: bash

   fairwddi db status
   fairwddi db init
   fairwddi db export-ddl --output postgres_17_schema.sql
   fairwddi db load-vocab /path/to/elsst.ttl --vocabulary ELSST --levels 2
   fairwddi db check-vocab

Preflight Analysis (``fairwddi preflight``)
-------------------------------------------

.. code-block:: bash

   fairwddi preflight check survey_wave_1.xml --profile cessda
   fairwddi preflight upgrade legacy_codebook.xml --format ddi4-json --category-scheme-mode per_codelist
   fairwddi preflight merge-i18n study_fr.xml study_en.xml -o study_bilingual.xml --validate
   fairwddi preflight brief study_fr.xml -o study_brief.md
   fairwddi preflight profiles

Deterministic Import (``fairwddi import``)
------------------------------------------

Import DDI-Codebook or DDI-Lifecycle files into ReQuest core tables with **zero cross-study harmonization**:

.. code-block:: bash

   # Direct one-command import (DDI-C upgraded to DDI 4.0 automatically)
   fairwddi import survey_wave_1.xml --category-scheme-mode per_codelist

   # Plan-first dry-run workflow
   fairwddi import plan survey_ddi33.xml --output-dir ./import_out
   fairwddi import execute ./import_out/survey_ddi33.import.plan.yaml

   # Inspect and roll back batches
   fairwddi import list --limit 10
   fairwddi import status 42
   fairwddi import undo 42

Context Groups (``fairwddi group``)
-----------------------------------

.. code-block:: bash

   fairwddi group create "ESS France Series" --slug ess-fr --type longitudinal_series \
     --member urn:ddi:fr.cdsp:su_ess_w1:1.0.0 --member urn:ddi:fr.cdsp:su_ess_w2:1.0.0
   fairwddi group list
   fairwddi group show ess-fr
   fairwddi group add ess-fr --member urn:ddi:fr.cdsp:su_ess_w3:1.0.0

Three-Layer Comparison (``fairwddi compare``)
---------------------------------------------

.. code-block:: bash

   fairwddi compare configs
   fairwddi compare init-config my_compare.yaml --preset default

   fairwddi compare run \
     --source batch:42 \
     --target group:ess-fr \
     --level syntactic --level semantic \
     --type QuestionItem --type RepresentedVariable \
     --output-dir ./compare_out

Harmonization (``fairwddi harmonize``)
--------------------------------------

.. code-block:: bash

   # Plan harmonization (all items pending manual review by default)
   fairwddi harmonize plan ./compare_out/compare-abc12345.comparison.yaml --output-dir ./harm_out

   # Plan and auto-approve qualifying high-tier matches in one step
   fairwddi harmonize plan ./compare_out/compare-abc12345.comparison.yaml --approve-high --output-dir ./harm_out

   # Execute approved actions atomically
   fairwddi harmonize execute ./harm_out/harmonize-abc12345.harmonize.plan.yaml

   # Manual creation, linking, and EventLog rollback
   fairwddi harmonize create -s <src1_urn> -s <src2_urn> --name "Trust in Institutions"
   fairwddi harmonize link -s <wave3_urn> --into <harmonized_target_urn>
   fairwddi harmonize undo <job_id>

Resource Search (``fairwddi search``)
-------------------------------------

Search registered DDI resources by resource type(s), origin, and case-insensitive text (including ``StudyUnit.metadata``):

.. code-block:: bash

   fairwddi search "confiance" -t QuestionItem -t RepresentedVariable
   fairwddi search -t StudyUnit
   fairwddi search "parlement" -t QuestionItem --save-group "Parlement Questions" --slug parlement-q

Metadata Export (``fairwddi export``)
-------------------------------------

Export any resolved resource set (``group:``, ``scheme:``, ``study:``, ``batch:``, ``bank``, ``urn:``) to DDI-L 4.0, DDI-L 3.3, DDI-C 2.6, or DDI-CDI 1.1:

.. code-block:: bash

   # Export a Group or Scheme (defaults to ResourcePackage packaging)
   fairwddi export group:ess-fr --format ddil4 -o ess_fr.ddi4.xml
   fairwddi export scheme:urn:ddi:fr.cdsp:QS-POL:1.0.0 --format ddil33 --packaging fragment -o qs.ddi33.xml
   fairwddi export group:ess-fr --format ddicdi --serialization turtle --validate -o ess_fr.cdi.ttl

   # Export a StudyUnit to DDI-L 3.3 (DDIInstance) or DDI-C 2.6 (with profile validation)
   fairwddi export study:urn:ddi:fr.cdsp:SU-2026:1.0.0 --format ddil33 --packaging instance -o study.ddi33.xml
   fairwddi export study:urn:ddi:fr.cdsp:SU-2026:1.0.0 --format ddic26 --validate --profile recommended -o study.ddic26.xml

API Server (``fairwddi serve``)
-------------------------------

.. code-block:: bash

   fairwddi serve --host 127.0.0.1 --port 8000 --open
