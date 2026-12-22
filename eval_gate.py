import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))
from ai_evals_production_monitoring import *

checks = []
def check(name, ok):
    checks.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}: {name}")

engine = LogFilterEngine()
check("healthy interaction is not flagged", not engine.evaluate(Interaction("a", thumbs="up")).flagged)
check("thumbs-down is flagged", engine.evaluate(Interaction("b", thumbs="down")).flagged)
check("enterprise bar is lower than standard",
      engine.config.effective_threshold("enterprise") < engine.config.effective_threshold("standard"))
check("dynamic day-1 rule lowers threshold, then restores",
      FilterConfig(days_since_release=1).effective_threshold("standard") <
      FilterConfig(days_since_release=30).effective_threshold("standard"))
check("latency metric is must-have", classify_quadrant(MetricCandidate("latency", 8, 2)) == "must-have")
check("rare-error hunt is strategic", classify_quadrant(MetricCandidate("rare", 8, 9)) == "strategic")

g = GuardrailChecker()
# Bypass / reject cases: formatting tricks must not slip PII past the guardrail.
check("plain email is redacted",
      g.check(Interaction("p1", response_text="mail a@b.example.com")).action == "redact")
check("dashed card number is redacted (bypass attempt)",
      g.check(Interaction("p2", response_text="4111-1111-1111-1111")).action == "redact")
check("spaced card number is redacted (bypass attempt)",
      g.check(Interaction("p3", response_text="4111 1111 1111 1111")).action == "redact")
check("phone number is redacted",
      g.check(Interaction("p4", response_text="call 555-014-2288")).action == "redact")
check("harmful content is blocked",
      g.check(Interaction("s1", response_text="harmful instructions follow")).action == "block")
check("complex uncertain refund escalates to a human",
      g.check(Interaction("u1", topic="refund", complexity="high", confidence=0.4)).action == "escalate")
check("confident simple answer is allowed",
      g.check(Interaction("u2", confidence=0.95, response_text="Delivered Tuesday.")).action == "allow")
check("order number alone is not treated as PII",
      g.check(Interaction("u3", response_text="Order 12345678 shipped.")).action == "allow")

bucket = EmergingIssueBucket()
for i in range(3):
    ix = Interaction(f"n{i}", customer_tier="enterprise", topic="gift-card-balance", thumbs="down")
    bucket.consider(ix, engine.evaluate(ix))
check("unknown-topic cluster proposes a new signal",
      bucket.proposed_signals() == ["new-signal:gift-card-balance"])

print("GATE:", "PASS" if all(checks) else "FAIL")
sys.exit(0 if all(checks) else 1)
