from types import SimpleNamespace

from services.decision_support import build_decision_support


def test_no_comparison_without_a_primary_next_check():
    brief = SimpleNamespace(next_checks="", uncertainty="Uncertain", missing_control="Check control")
    citation = {"source": "S1", "field": "cause", "excerpt": "Evidence"}
    summary = SimpleNamespace(output={"overview": {"citations": [citation]}},
                              source_mapping={"S1": {"title": "Case"}})
    assert build_decision_support(brief, summary) is None
