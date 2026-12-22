# AI Evals — Production Monitoring Lab

By Aventure Cloud

A working, offline model of production monitoring for an AI support assistant:
a log filter engine (priority, explicit, implicit, and dynamic rules),
signal detectors, a metric cost–impact quadrant classifier, online guardrails
(safety, personal-data leakage, uncertainty escalation), and an
emerging-issue bucket for flagged logs no known metric explains.

**For recruiters:** this lab shows production AI evaluation engineering —
finding the few interactions that matter in a large log stream, balancing
metric cost against impact at scale, stopping harm in real time, and turning
unexplained failures into new signals. Fictional company (NorthHarvest Retail
Group), fictional data, standard library only, no network, no live model.

## Architecture

```mermaid
flowchart LR
  A[All interaction logs] --> B[Log filter engine]
  B -->|flagged| C[Review queue]
  B -->|unexplained| D[Emerging-issue bucket]
  E[Every response] --> F[Guardrails: safety / PII / uncertainty]
  F -->|block / redact / escalate| G[User protected]
  C --> H[Patterns, new datasets, new metrics]
  D --> H
```

## How it works

- `Interaction` records tier, turns, repeats, thumbs, feedback, edit ratio,
  retries, abandonment, latency, topic, confidence, and complexity.
- `LogFilterEngine` scores explicit signals highest, adds implicit behaviour
  signals, boosts enterprise-tier interactions, and applies a lower threshold
  to them. `FilterConfig.update()` changes rules at runtime — day 1 and
  week 1 after a release review more, then the bar rises again.
- `classify_quadrant()` sorts metrics into must-have, strategic,
  nice-to-have, and avoid-or-sample by impact and cost.
- `GuardrailChecker` blocks harmful content, redacts email / phone /
  card-like numbers (including dashed and spaced formatting tricks), and
  escalates complex uncertain cases to a human.
- `EmergingIssueBucket` collects flagged unknown-topic logs and proposes a
  new signal once a cluster forms.

## Real run output

```text
interactions=9 flagged=7
  bad-1: score=9 threshold=4 reasons=explicit:thumbs-down,explicit:written-feedback
  bad-2: score=9 threshold=4 reasons=conversation:repeated-question,behaviour:retry-regenerate,behaviour:abandonment
  ent-1: score=5 threshold=2 reasons=behaviour:heavy-editing,priority:enterprise-tier
  slow-1: score=4 threshold=4 reasons=metric:latency-rise
  new-1: score=6 threshold=2 reasons=explicit:thumbs-down,priority:enterprise-tier
  new-2: score=4 threshold=2 reasons=conversation:repeated-question,priority:enterprise-tier
  new-3: score=4 threshold=2 reasons=behaviour:abandonment,priority:enterprise-tier
dynamic filtering: day 1 after release lowers the bar without a redeploy
  standard threshold now 2
metric latency-rise-alert: must-have
metric safety-filter-trigger: must-have
metric rare-error-hunt: strategic
metric human-review-everything: avoid-or-sample
guardrail g1: allow (none) 
guardrail g2: redact (compliance-pii) email address in response
guardrail g3: redact (compliance-pii) card-like number in response
guardrail g4: escalate (uncertainty) complex case, low confidence: hand to a human
emerging clusters={'gift-card-balance': 3} proposed=['new-signal:gift-card-balance']
```

## How to run

```bash
python3 demo.py
python3 eval_gate.py
python3 -m pytest -q   # with pytest available; PYTHONPATH is set in pyproject
```

## Honest limits

Rule-based and deterministic by design: real systems add sampled model judges,
human review queues, and privacy-controlled log storage. Pattern checks catch
common personal-data shapes, not every possible encoding. Nothing here calls
a live model or touches real customer data.
