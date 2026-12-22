import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))
from ai_evals_production_monitoring import *

logs = [
    Interaction("ok-1", thumbs="up"),
    Interaction("ok-2"),
    Interaction("bad-1", thumbs="down", written_feedback="wrong refund amount"),
    Interaction("bad-2", repeated_question=True, retries=3, abandoned=True),
    Interaction("ent-1", customer_tier="enterprise", edit_ratio=0.7),
    Interaction("slow-1", latency_ms=6500),
    Interaction("new-1", customer_tier="enterprise", topic="gift-card-balance", thumbs="down"),
    Interaction("new-2", customer_tier="enterprise", topic="gift-card-balance", repeated_question=True),
    Interaction("new-3", customer_tier="enterprise", topic="gift-card-balance", abandoned=True),
]
engine = LogFilterEngine()
flagged = engine.filter(logs)
print(f"interactions={len(logs)} flagged={len(flagged)}")
for d in flagged:
    print(f"  {d.interaction_id}: score={d.score} threshold={d.threshold} reasons={','.join(d.reasons)}")

print("dynamic filtering: day 1 after release lowers the bar without a redeploy")
engine.config.update(days_since_release=1)
print(f"  standard threshold now {engine.config.effective_threshold('standard')}")
engine.config.update(days_since_release=30)

for m in [MetricCandidate("latency-rise-alert", 8, 2),
          MetricCandidate("safety-filter-trigger", 9, 3),
          MetricCandidate("rare-error-hunt", 8, 9),
          MetricCandidate("human-review-everything", 4, 10)]:
    print(f"metric {m.name}: {classify_quadrant(m)}")

g = GuardrailChecker()
for ix in [Interaction("g1", response_text="Your refund is on its way."),
           Interaction("g2", response_text="Contact jane.doe@example.com for details."),
           Interaction("g3", response_text="Card 4111-1111-1111-1111 was charged."),
           Interaction("g4", topic="refund", complexity="high", confidence=0.4,
                       response_text="Maybe a partial refund applies.")]:
    r = g.check(ix)
    print(f"guardrail {ix.id}: {r.action} ({r.category}) {r.detail}")

bucket = EmergingIssueBucket()
by_id = {i.id: i for i in logs}
for d in flagged:
    bucket.consider(by_id[d.interaction_id], d)
print(f"emerging clusters={bucket.clusters()} proposed={bucket.proposed_signals()}")
