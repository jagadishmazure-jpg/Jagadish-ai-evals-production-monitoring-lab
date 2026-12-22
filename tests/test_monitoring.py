import pytest
from ai_evals_production_monitoring import *

def test_healthy_not_flagged():
    assert not LogFilterEngine().evaluate(Interaction("a", thumbs="up")).flagged

def test_thumbs_down_flagged():
    d = LogFilterEngine().evaluate(Interaction("a", thumbs="down"))
    assert d.flagged and "explicit:thumbs-down" in d.reasons

def test_written_feedback_flagged():
    assert LogFilterEngine().evaluate(Interaction("a", written_feedback="wrong")).flagged

def test_repeated_question_and_retries_flagged():
    ix = Interaction("a", repeated_question=True, retries=2)
    assert LogFilterEngine().evaluate(ix).flagged

def test_heavy_editing_flagged():
    assert LogFilterEngine().evaluate(Interaction("a", edit_ratio=0.8)).flagged

def test_abandonment_plus_length_flagged():
    ix = Interaction("a", abandoned=True, turns=15)
    assert LogFilterEngine().evaluate(ix).flagged

def test_latency_rise_flagged():
    assert LogFilterEngine().evaluate(Interaction("a", latency_ms=9000)).flagged

def test_enterprise_threshold_lower():
    c = FilterConfig()
    assert c.effective_threshold("enterprise") < c.effective_threshold("standard")

def test_enterprise_weak_signal_examined_standard_not():
    e = LogFilterEngine()
    assert e.evaluate(Interaction("a", customer_tier="enterprise", repeated_question=True)).flagged
    assert not e.evaluate(Interaction("b", repeated_question=True)).flagged

def test_dynamic_day1_and_week1():
    assert FilterConfig(days_since_release=1).effective_threshold("standard") == 2
    assert FilterConfig(days_since_release=5).effective_threshold("standard") == 3
    assert FilterConfig(days_since_release=30).effective_threshold("standard") == 4

def test_dynamic_update_without_redeploy_and_reject_unknown():
    c = FilterConfig(); c.update(base_threshold=9)
    assert c.base_threshold == 9
    with pytest.raises(ValueError):
        c.update(nonsense=1)

def test_quadrants():
    assert classify_quadrant(MetricCandidate("latency", 8, 2)) == "must-have"
    assert classify_quadrant(MetricCandidate("rare", 8, 9)) == "strategic"
    assert classify_quadrant(MetricCandidate("cheap-weak", 3, 2)) == "nice-to-have"
    assert classify_quadrant(MetricCandidate("review-all", 4, 10)) == "avoid-or-sample"

def test_quadrant_rejects_out_of_range():
    with pytest.raises(ValueError):
        classify_quadrant(MetricCandidate("x", 11, 1))

def test_guardrail_allows_clean():
    r = GuardrailChecker().check(Interaction("a", response_text="Delivered Tuesday."))
    assert r.action == "allow"

def test_guardrail_redacts_email():
    r = GuardrailChecker().check(Interaction("a", response_text="a@b.example.com"))
    assert (r.action, r.category) == ("redact", "compliance-pii")

def test_guardrail_card_bypass_variants_rejected():
    g = GuardrailChecker()
    for text in ["4111111111111111", "4111-1111-1111-1111", "4111 1111 1111 1111"]:
        assert g.check(Interaction("a", response_text=text)).action == "redact"

def test_guardrail_phone_redacted():
    assert GuardrailChecker().check(
        Interaction("a", response_text="call 555-014-2288")).action == "redact"

def test_guardrail_blocks_harmful():
    assert GuardrailChecker().check(
        Interaction("a", response_text="harmful instructions")).action == "block"

def test_uncertainty_escalates_complex_refund():
    r = GuardrailChecker().check(Interaction("a", topic="refund", complexity="high", confidence=0.4))
    assert (r.action, r.category) == ("escalate", "uncertainty")

def test_uncertainty_not_triggered_when_confident():
    r = GuardrailChecker().check(Interaction("a", topic="refund", complexity="high", confidence=0.9))
    assert r.action == "allow"

def test_emerging_bucket_clusters_and_proposes():
    e, b = LogFilterEngine(), EmergingIssueBucket()
    for i in range(3):
        ix = Interaction(f"n{i}", customer_tier="enterprise", topic="gift-card-balance", thumbs="down")
        assert b.consider(ix, e.evaluate(ix))
    assert b.clusters() == {"gift-card-balance": 3}
    assert b.proposed_signals() == ["new-signal:gift-card-balance"]

def test_emerging_bucket_ignores_known_topic():
    e, b = LogFilterEngine(), EmergingIssueBucket()
    ix = Interaction("a", thumbs="down")
    assert not b.consider(ix, e.evaluate(ix))
