"""In-memory hydrated ExportBundle with transitive dependency closure (`fairwddi.exporter.bundle`).

Decouples database selection/hydration from target DDI serialization so every exporter
(DDI-L 4.0, DDI-L 3.3, DDI-C 2.6, DDI-CDI 1.1) consumes one deterministic, bulk-loaded
snapshot with zero N+1 queries.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from fairwddi.groups.resolver import (
    _SCHEME_TYPES,
    _expand_scheme_members,
    _expand_study_cascade,
    resolve_resource_set,
)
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
    Group,
    InstanceVariable,
    InstanceVariableScheme,
    Instrument,
    InstrumentQuestion,
    Organization,
    QuestionItem,
    QuestionScheme,
    QuestionVariable,
    RepresentedVariable,
    RepresentedVariableScheme,
    SemanticRelationship,
    StudyInstrument,
    StudyUnit,
)


def extract_lang_pairs(val: Any, default_lang: str = "fr") -> list[tuple[str, str]]:
    """Normalize multilingual JSONB fields into ordered ``(lang, value)`` pairs.

    Supports all formats stored across FAIRwDDI models:
    - ``[{"lang": "fr", "value": "..."}, ...]``
    - ``[{"language": "fr", "value": "..."}, ...]``
    - ``{"fr": "...", "en": "..."}``
    - plain ``str``
    """
    if not val:
        return []
    pairs: list[tuple[str, str]] = []
    if isinstance(val, str):
        cleaned = val.strip()
        if cleaned:
            pairs.append((default_lang, cleaned))
        return pairs
    if isinstance(val, dict):
        if "value" in val and ("lang" in val or "language" in val):
            text = str(val["value"]).strip()
            if text:
                lang = str(val.get("lang") or val.get("language") or default_lang).strip()
                pairs.append((lang or default_lang, text))
            return pairs
        for k, v in val.items():
            text = str(v).strip() if v is not None else ""
            if text:
                pairs.append((str(k).strip() or default_lang, text))
        return pairs
    if isinstance(val, list):
        for item in val:
            if isinstance(item, dict):
                if "value" in item:
                    text = str(item["value"]).strip()
                    if text:
                        lang = str(item.get("lang") or item.get("language") or default_lang).strip()
                        pairs.append((lang or default_lang, text))
                else:
                    for k, v in item.items():
                        text = str(v).strip() if v is not None else ""
                        if text:
                            pairs.append((str(k).strip() or default_lang, text))
            elif isinstance(item, str) and item.strip():
                pairs.append((default_lang, item.strip()))
    return pairs


def pick_primary_text(
    val: Any,
    preferred_lang: str | None = None,
    default_lang: str = "fr",
) -> tuple[str, str] | None:
    """Select the best ``(lang, text)`` entry from a multilingual field."""
    pairs = extract_lang_pairs(val, default_lang=default_lang)
    if not pairs:
        return None
    if preferred_lang:
        pref_low = preferred_lang.lower()
        for lang, text in pairs:
            if lang.lower() == pref_low:
                return (lang, text)
    for fallback in (default_lang, "en", "fr"):
        for lang, text in pairs:
            if lang.lower() == fallback.lower():
                return (lang, text)
    return pairs[0]


def detect_primary_language(bundle: ExportBundle, default_lang: str = "fr") -> str:
    """Detect the dominant language present across StudyUnit/Question/Variable metadata."""
    counts: dict[str, int] = {}
    for su in bundle.study_units.values():
        for lang, _ in extract_lang_pairs(su.title or su.name, default_lang=default_lang):
            counts[lang] = counts.get(lang, 0) + 5
    for iv in bundle.instance_variables.values():
        for lang, _ in extract_lang_pairs(iv.label or iv.name, default_lang=default_lang):
            counts[lang] = counts.get(lang, 0) + 1
    for qi in bundle.question_items.values():
        for lang, _ in extract_lang_pairs(qi.question_text, default_lang=default_lang):
            counts[lang] = counts.get(lang, 0) + 1
    if not counts:
        return default_lang
    return max(counts.items(), key=lambda item: item[1])[0]


@dataclass
class ExportBundle:
    """Self-contained, bulk-hydrated snapshot of DDI resources ready for serialization."""

    spec: str
    label: str
    closure: Literal["full", "none"] = "full"

    organizations: dict[str, Organization] = field(default_factory=dict)
    concept_schemes: dict[str, ConceptScheme] = field(default_factory=dict)
    concepts: dict[str, Concept] = field(default_factory=dict)
    category_schemes: dict[str, CategoryScheme] = field(default_factory=dict)
    categories: dict[str, Category] = field(default_factory=dict)
    code_lists: dict[str, CodeList] = field(default_factory=dict)
    codes_by_list: dict[str, list[Code]] = field(default_factory=dict)
    question_schemes: dict[str, QuestionScheme] = field(default_factory=dict)
    question_items: dict[str, QuestionItem] = field(default_factory=dict)
    conceptual_variable_schemes: dict[str, ConceptualVariableScheme] = field(default_factory=dict)
    conceptual_variables: dict[str, ConceptualVariable] = field(default_factory=dict)
    represented_variable_schemes: dict[str, RepresentedVariableScheme] = field(default_factory=dict)
    represented_variables: dict[str, RepresentedVariable] = field(default_factory=dict)
    question_variables: list[QuestionVariable] = field(default_factory=list)
    instance_variable_schemes: dict[str, InstanceVariableScheme] = field(default_factory=dict)
    instance_variables: dict[str, InstanceVariable] = field(default_factory=dict)
    instruments: dict[str, Instrument] = field(default_factory=dict)
    instrument_questions: list[InstrumentQuestion] = field(default_factory=list)
    study_units: dict[str, StudyUnit] = field(default_factory=dict)
    study_instruments: list[StudyInstrument] = field(default_factory=list)
    datafiles: dict[str, Datafile] = field(default_factory=dict)
    datafile_variables: list[DatafileVariable] = field(default_factory=list)
    frequencies: list[DatafileVariableFrequency] = field(default_factory=list)
    groups: dict[str, Group] = field(default_factory=dict)
    semantic_relationships: list[SemanticRelationship] = field(default_factory=list)

    def counts(self) -> dict[str, int]:
        """Return non-zero counts per canonical DDI resource type."""
        raw = {
            "Organization": len(self.organizations),
            "ConceptScheme": len(self.concept_schemes),
            "Concept": len(self.concepts),
            "CategoryScheme": len(self.category_schemes),
            "Category": len(self.categories),
            "CodeList": len(self.code_lists),
            "Code": sum(len(items) for items in self.codes_by_list.values()),
            "QuestionScheme": len(self.question_schemes),
            "QuestionItem": len(self.question_items),
            "ConceptualVariableScheme": len(self.conceptual_variable_schemes),
            "ConceptualVariable": len(self.conceptual_variables),
            "RepresentedVariableScheme": len(self.represented_variable_schemes),
            "RepresentedVariable": len(self.represented_variables),
            "InstanceVariableScheme": len(self.instance_variable_schemes),
            "InstanceVariable": len(self.instance_variables),
            "Instrument": len(self.instruments),
            "StudyUnit": len(self.study_units),
            "Datafile": len(self.datafiles),
            "Group": len(self.groups),
        }
        return {k: v for k, v in raw.items() if v > 0}

    @property
    def total_resources(self) -> int:
        return sum(self.counts().values())

    @property
    def all_urns(self) -> set[str]:
        urns: set[str] = set()
        for mapping in (
            self.organizations,
            self.concept_schemes,
            self.concepts,
            self.category_schemes,
            self.categories,
            self.code_lists,
            self.question_schemes,
            self.question_items,
            self.conceptual_variable_schemes,
            self.conceptual_variables,
            self.represented_variable_schemes,
            self.represented_variables,
            self.instance_variable_schemes,
            self.instance_variables,
            self.instruments,
            self.study_units,
            self.datafiles,
            self.groups,
        ):
            urns.update(mapping.keys())
        for code_list in self.codes_by_list.values():
            for code in code_list:
                urns.add(code.urn)
        return urns


def _compute_closure(urns_by_type: dict[str, set[str]]) -> dict[str, set[str]]:
    """Iteratively expand transitive dependencies until fixpoint."""
    sets: dict[str, set[str]] = {k: set(v) for k, v in urns_by_type.items()}

    def _add(rt: str, values: set[str]) -> bool:
        clean = {v for v in values if v}
        if not clean:
            return False
        bucket = sets.setdefault(rt, set())
        before = len(bucket)
        bucket.update(clean)
        return len(bucket) > before

    for _ in range(12):  # bounded fixpoint loop
        changed = False

        # Expand any included *Scheme to its direct members
        for scheme_type in _SCHEME_TYPES:
            for s_urn in list(sets.get(scheme_type, set())):
                for rt, member_urns in _expand_scheme_members(s_urn, scheme_type).items():
                    if _add(rt, member_urns):
                        changed = True

        # StudyUnit -> full downward cascade
        if sets.get("StudyUnit"):
            for rt, cascade_urns in _expand_study_cascade(set(sets["StudyUnit"])).items():
                if _add(rt, cascade_urns):
                    changed = True

        # Datafile -> StudyUnit & InstanceVariables
        if sets.get("Datafile"):
            df_urns = sets["Datafile"]
            su_urns = set(
                Datafile.objects.filter(urn__in=df_urns).values_list("study_unit_id", flat=True)
            )
            if _add("StudyUnit", su_urns):
                changed = True
            iv_urns = set(
                DatafileVariable.objects.filter(datafile_id__in=df_urns).values_list(
                    "instance_variable_id", flat=True
                )
            )
            if _add("InstanceVariable", iv_urns):
                changed = True

        # InstanceVariable -> scheme, RepresentedVariable
        if sets.get("InstanceVariable"):
            rows = InstanceVariable.objects.filter(urn__in=sets["InstanceVariable"]).values_list(
                "scheme_id", "represented_variable_id"
            )
            iv_schemes = {r[0] for r in rows if r[0]}
            rv_urns = {r[1] for r in rows if r[1]}
            if _add("InstanceVariableScheme", iv_schemes):
                changed = True
            if _add("RepresentedVariable", rv_urns):
                changed = True

        # RepresentedVariable -> scheme, ConceptualVariable, CodeList, QuestionItem
        if sets.get("RepresentedVariable"):
            rv_set = sets["RepresentedVariable"]
            rows = RepresentedVariable.objects.filter(urn__in=rv_set).values_list(
                "scheme_id", "conceptual_variable_id", "code_list_id"
            )
            if _add("RepresentedVariableScheme", {r[0] for r in rows if r[0]}):
                changed = True
            if _add("ConceptualVariable", {r[1] for r in rows if r[1]}):
                changed = True
            if _add("CodeList", {r[2] for r in rows if r[2]}):
                changed = True
            qi_urns = set(
                QuestionVariable.objects.filter(represented_variable_id__in=rv_set).values_list(
                    "question_item_id", flat=True
                )
            )
            if _add("QuestionItem", qi_urns):
                changed = True

        # Instrument -> QuestionItem
        if sets.get("Instrument"):
            qi_urns = set(
                InstrumentQuestion.objects.filter(instrument_id__in=sets["Instrument"]).values_list(
                    "question_item_id", flat=True
                )
            )
            if _add("QuestionItem", qi_urns):
                changed = True

        # QuestionItem -> scheme, CodeList
        if sets.get("QuestionItem"):
            rows = QuestionItem.objects.filter(urn__in=sets["QuestionItem"]).values_list(
                "scheme_id", "code_list_id"
            )
            if _add("QuestionScheme", {r[0] for r in rows if r[0]}):
                changed = True
            if _add("CodeList", {r[1] for r in rows if r[1]}):
                changed = True

        # CodeList -> scheme (CategoryScheme), Categories via Code
        if sets.get("CodeList"):
            cl_set = sets["CodeList"]
            cl_schemes = set(
                CodeList.objects.filter(urn__in=cl_set, scheme__isnull=False).values_list(
                    "scheme_id", flat=True
                )
            )
            if _add("CategoryScheme", cl_schemes):
                changed = True
            cat_urns = set(
                Code.objects.filter(code_list_id__in=cl_set, category__isnull=False).values_list(
                    "category_id", flat=True
                )
            )
            if _add("Category", cat_urns):
                changed = True

        # Category -> scheme, parent, Concept
        if sets.get("Category"):
            rows = Category.objects.filter(urn__in=sets["Category"]).values_list(
                "scheme_id", "parent_id", "concept_id"
            )
            if _add("CategoryScheme", {r[0] for r in rows if r[0]}):
                changed = True
            if _add("Category", {r[1] for r in rows if r[1]}):
                changed = True
            if _add("Concept", {r[2] for r in rows if r[2]}):
                changed = True

        # ConceptualVariable -> scheme, Concept
        if sets.get("ConceptualVariable"):
            rows = ConceptualVariable.objects.filter(
                urn__in=sets["ConceptualVariable"]
            ).values_list("scheme_id", "concept_id")
            if _add("ConceptualVariableScheme", {r[0] for r in rows if r[0]}):
                changed = True
            if _add("Concept", {r[1] for r in rows if r[1]}):
                changed = True

        # Concept -> scheme, parent
        if sets.get("Concept"):
            rows = Concept.objects.filter(urn__in=sets["Concept"]).values_list(
                "scheme_id", "parent_id"
            )
            if _add("ConceptScheme", {r[0] for r in rows if r[0]}):
                changed = True
            if _add("Concept", {r[1] for r in rows if r[1]}):
                changed = True

        if not changed:
            break

    return sets


def _sorted_bulk(model_cls: Any, urns: set[str]) -> dict[str, Any]:
    if not urns:
        return {}
    bulk = model_cls.objects.in_bulk(list(urns))
    return {urn: bulk[urn] for urn in sorted(bulk.keys())}


def build_export_bundle(
    spec: str,
    *,
    closure: Literal["full", "none"] = "full",
) -> ExportBundle:
    """Resolve ``spec`` and bulk-hydrate an :class:`ExportBundle` from the database."""
    resolved = resolve_resource_set(spec)
    urns_by_type: dict[str, set[str]] = {k: set(v) for k, v in resolved.urns_by_type.items()}

    # Preserve resolved Group containers so exporters can emit Group / VariableCollection
    if resolved.group_urns:
        urns_by_type.setdefault("Group", set()).update(resolved.group_urns)

    if closure == "full":
        urns_by_type = _compute_closure(urns_by_type)

    bundle = ExportBundle(
        spec=resolved.spec,
        label=resolved.label,
        closure=closure,
        organizations=_sorted_bulk(Organization, urns_by_type.get("Organization", set())),
        concept_schemes=_sorted_bulk(ConceptScheme, urns_by_type.get("ConceptScheme", set())),
        concepts=_sorted_bulk(Concept, urns_by_type.get("Concept", set())),
        category_schemes=_sorted_bulk(CategoryScheme, urns_by_type.get("CategoryScheme", set())),
        categories=_sorted_bulk(Category, urns_by_type.get("Category", set())),
        code_lists=_sorted_bulk(CodeList, urns_by_type.get("CodeList", set())),
        question_schemes=_sorted_bulk(QuestionScheme, urns_by_type.get("QuestionScheme", set())),
        question_items=_sorted_bulk(QuestionItem, urns_by_type.get("QuestionItem", set())),
        conceptual_variable_schemes=_sorted_bulk(
            ConceptualVariableScheme, urns_by_type.get("ConceptualVariableScheme", set())
        ),
        conceptual_variables=_sorted_bulk(
            ConceptualVariable, urns_by_type.get("ConceptualVariable", set())
        ),
        represented_variable_schemes=_sorted_bulk(
            RepresentedVariableScheme, urns_by_type.get("RepresentedVariableScheme", set())
        ),
        represented_variables=_sorted_bulk(
            RepresentedVariable, urns_by_type.get("RepresentedVariable", set())
        ),
        instance_variable_schemes=_sorted_bulk(
            InstanceVariableScheme, urns_by_type.get("InstanceVariableScheme", set())
        ),
        instance_variables=_sorted_bulk(
            InstanceVariable, urns_by_type.get("InstanceVariable", set())
        ),
        instruments=_sorted_bulk(Instrument, urns_by_type.get("Instrument", set())),
        study_units=_sorted_bulk(StudyUnit, urns_by_type.get("StudyUnit", set())),
        datafiles=_sorted_bulk(Datafile, urns_by_type.get("Datafile", set())),
        groups=_sorted_bulk(Group, urns_by_type.get("Group", set())),
    )

    if bundle.code_lists:
        codes = list(
            Code.objects.filter(code_list_id__in=list(bundle.code_lists.keys())).order_by(
                "code_list_id", "order", "urn"
            )
        )
        for code in codes:
            if code.code_list_id:
                bundle.codes_by_list.setdefault(code.code_list_id, []).append(code)

    if bundle.question_items and bundle.represented_variables:
        bundle.question_variables = list(
            QuestionVariable.objects.filter(
                question_item_id__in=list(bundle.question_items.keys()),
                represented_variable_id__in=list(bundle.represented_variables.keys()),
            ).order_by("order", "id")
        )

    if bundle.instruments and bundle.question_items:
        bundle.instrument_questions = list(
            InstrumentQuestion.objects.filter(
                instrument_id__in=list(bundle.instruments.keys()),
                question_item_id__in=list(bundle.question_items.keys()),
            ).order_by("order", "id")
        )

    if bundle.study_units and bundle.instruments:
        bundle.study_instruments = list(
            StudyInstrument.objects.filter(
                study_unit_id__in=list(bundle.study_units.keys()),
                instrument_id__in=list(bundle.instruments.keys()),
            ).order_by("order", "id")
        )

    if bundle.datafiles and bundle.instance_variables:
        df_ids = list(bundle.datafiles.keys())
        iv_ids = list(bundle.instance_variables.keys())
        bundle.datafile_variables = list(
            DatafileVariable.objects.filter(
                datafile_id__in=df_ids,
                instance_variable_id__in=iv_ids,
            ).order_by("datafile_id", "order", "id")
        )
        bundle.frequencies = list(
            DatafileVariableFrequency.objects.filter(
                datafile_id__in=df_ids,
                instance_variable_id__in=iv_ids,
            ).order_by("datafile_id", "instance_variable_id", "id")
        )

    all_u = bundle.all_urns
    if all_u:
        bundle.semantic_relationships = list(
            SemanticRelationship.objects.filter(subject_urn__in=list(all_u)).order_by(
                "subject_urn", "predicate", "object_urn"
            )
        )

    return bundle
