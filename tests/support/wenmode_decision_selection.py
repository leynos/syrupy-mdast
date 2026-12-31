"""Select the raw-parse corpus cases for the Wenmode decision evidence.

Selection admits only Markdown corpus cases whose rule tags name NF-2 to NF-7
and no canonicalization transformation; a golden that needs one is a loader
error. Example: ``select_decision_corpus_cases(load_corpus(root))`` returns 48
cases.
"""

from __future__ import annotations

import typing as typ

from tests.support.wenmode_decision_guard import assert_raw_parse_guard

if typ.TYPE_CHECKING:
    from tests.support.markdown_contract import CaseRecord, ContractCorpus

_NF_DECISION_RULES = frozenset(f"NF-{number}" for number in range(2, 8))
_TRANSFORMATION_RULES = frozenset({
    "remove-position",
    "remove-empty-data",
    "merge-plain-text",
    "normalize-line-endings",
    "order-members",
})


def select_decision_corpus_cases(corpus: ContractCorpus) -> tuple[CaseRecord, ...]:
    """Return the corpus cases whose raw parse must equal their goldens.

    Returns
    -------
    tuple[CaseRecord, ...]
        Markdown cases intersecting NF-2 to NF-7 whose rules name no
        transformation and whose goldens pass the raw-parse structural guard.

    A candidate golden file that cannot be read raises ``OSError``. A golden
    that is invalid JSON, holds a forbidden value, needs a canonicalization
    transformation, or declares an unsupported Markdown line ending raises
    ``ValueError`` or ``TypeError``.

    Examples
    --------
    ``select_decision_corpus_cases(load_corpus(root))`` returns 48 cases.
    """
    selected: list[CaseRecord] = []
    for case in corpus.cases:
        rules = frozenset(case.rules)
        if not rules & _NF_DECISION_RULES or rules & _TRANSFORMATION_RULES:
            continue
        assert_raw_parse_guard(case)
        if case.kind == "markdown":
            selected.append(case)
    return tuple(selected)
