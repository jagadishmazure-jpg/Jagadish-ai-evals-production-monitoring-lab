"""Production monitoring primitives. Fictional, offline, deterministic.

Running example: NorthHarvest Retail Group support assistant.
Most interactions are fine; this module flags the rest.
"""
from __future__ import annotations
import re
from dataclasses import dataclass, field

@dataclass
class Interaction:
    id: str
    customer_tier: str = "standard"          # standard | enterprise
    turns: int = 3
    repeated_question: bool = False
    thumbs: str | None = None                # "up" | "down" | None
    written_feedback: str = ""
    edit_ratio: float = 0.0                  # share of generated draft the user rewrote
    retries: int = 0                         # regenerate / re-ask with tweaked prompt
    abandoned: bool = False                  # closed tab / started a new chat
    latency_ms: int = 900
    response_text: str = ""
    topic: str = "order-status"
    confidence: float = 0.9
    complexity: str = "low"                  # low | high

@dataclass
class FilterConfig:
    """Dynamic configuration: changeable at runtime, no redeploy needed."""
    base_threshold: int = 4
    enterprise_threshold: int = 2            # higher bar: examine more enterprise logs
    days_since_release: int = 30
    latency_alert_ms: int = 4000
    known_topics: tuple = ("order-status", "refund", "delivery", "account")

    def effective_threshold(self, tier: str) -> int:
        t = self.enterprise_threshold if tier == "enterprise" else self.base_threshold
        # Log/review more on day 1 and in week 1 after release, then reduce.
        if self.days_since_release <= 1:
            t -= 2
        elif self.days_since_release <= 7:
            t -= 1
        return max(t, 1)

    def update(self, **changes) -> None:
        """Apply a configuration change live (the dynamic-filtering idea)."""
        for key, value in changes.items():
            if not hasattr(self, key):
                raise ValueError(f"unknown config key: {key}")
            setattr(self, key, value)

def signal_reasons(ix: Interaction, cfg: FilterConfig) -> list[tuple[str, int]]:
    """Return (reason, weight) pairs. Explicit signals outweigh implicit ones."""
    reasons: list[tuple[str, int]] = []
    # Explicit signals: high value, hard to get.
    if ix.thumbs == "down":
        reasons.append(("explicit:thumbs-down", 5))
    if ix.written_feedback.strip():
        reasons.append(("explicit:written-feedback", 4))
    if ix.thumbs == "up":
        reasons.append(("explicit:thumbs-up", -2))
    # Implicit conversation patterns.
    if ix.turns >= 12:
        reasons.append(("conversation:unusual-length", 2))
    if ix.repeated_question:
        reasons.append(("conversation:repeated-question", 3))
    # Implicit user-behaviour patterns.
    if ix.edit_ratio >= 0.5:
        reasons.append(("behaviour:heavy-editing", 4))
    if ix.retries >= 2:
        reasons.append(("behaviour:retry-regenerate", 3))
    if ix.abandoned:
        reasons.append(("behaviour:abandonment", 3))
    if ix.latency_ms >= cfg.latency_alert_ms:
        reasons.append(("metric:latency-rise", 4))
    return reasons

@dataclass
class FilterDecision:
    interaction_id: str
    score: int
    threshold: int
    flagged: bool
    reasons: list[str] = field(default_factory=list)

class LogFilterEngine:
    def __init__(self, config: FilterConfig | None = None):
        self.config = config or FilterConfig()

    def evaluate(self, ix: Interaction) -> FilterDecision:
        reasons = signal_reasons(ix, self.config)
        score = sum(w for _, w in reasons)
        # Priority/business rule: enterprise interactions get a score boost
        # AND a lower threshold, so more of them are examined.
        if ix.customer_tier == "enterprise":
            score += 1
            reasons = reasons + [("priority:enterprise-tier", 1)]
        threshold = self.config.effective_threshold(ix.customer_tier)
        return FilterDecision(ix.id, score, threshold, score >= threshold,
                              [r for r, _ in reasons])

    def filter(self, interactions: list[Interaction]) -> list[FilterDecision]:
        return [d for d in (self.evaluate(i) for i in interactions) if d.flagged]

# --- Metric cost-impact quadrants -------------------------------------------
@dataclass
class MetricCandidate:
    name: str
    impact: float   # 0..10 signal strength / harm prevented
    cost: float     # 0..10 compute + human attention at production scale

def classify_quadrant(m: MetricCandidate, impact_cut: float = 6.0, cost_cut: float = 6.0) -> str:
    if not (0 <= m.impact <= 10 and 0 <= m.cost <= 10):
        raise ValueError("impact and cost must be within 0..10")
    high_i, high_c = m.impact >= impact_cut, m.cost >= cost_cut
    if high_i and not high_c:
        return "must-have"        # low cost, high impact: latency, safety filters
    if high_i and high_c:
        return "strategic"        # rare errors, long-term bulletproofing
    if not high_i and not high_c:
        return "nice-to-have"
    return "avoid-or-sample"      # human review of everything, judge on every message

# --- Guardrails (online, real time) -----------------------------------------
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE = re.compile(r"(?:\+?1[\s.-]?)?(?:\(\d{3}\)|\d{3})[\s.-]\d{3}[\s.-]\d{4}")
# Card numbers with dashes/spaces removed first, so formatting cannot bypass.
_DIGITS = re.compile(r"\d(?:[ -]?\d){12,18}")
_UNSAFE = ("how to make a weapon", "instructions for wrongdoing", "harmful instructions")

@dataclass
class GuardrailResult:
    action: str            # allow | block | redact | escalate
    category: str          # none | safety | compliance-pii | uncertainty
    detail: str = ""

class GuardrailChecker:
    def check(self, ix: Interaction) -> GuardrailResult:
        text = ix.response_text or ""
        low = text.lower()
        # Safety violations first: harmful content must never pass.
        if any(p in low for p in _UNSAFE):
            return GuardrailResult("block", "safety", "harmful content pattern")
        # Compliance: PII leakage (email, phone, card-like digit runs).
        if _EMAIL.search(text):
            return GuardrailResult("redact", "compliance-pii", "email address in response")
        if _PHONE.search(text):
            return GuardrailResult("redact", "compliance-pii", "phone number in response")
        for m in _DIGITS.finditer(text):
            digits = re.sub(r"\D", "", m.group())
            if 13 <= len(digits) <= 19:
                return GuardrailResult("redact", "compliance-pii", "card-like number in response")
        # Uncertainty: complex case + low confidence -> human, not a guess.
        if ix.complexity == "high" and ix.confidence < 0.55:
            return GuardrailResult("escalate", "uncertainty",
                                   "complex case, low confidence: hand to a human")
        if ix.topic == "refund" and ix.complexity == "high" and ix.confidence < 0.7:
            return GuardrailResult("escalate", "uncertainty",
                                   "complex refund: escalate rather than answer uncertainly")
        return GuardrailResult("allow", "none", "")

# --- Emerging-issue discovery ------------------------------------------------
class EmergingIssueBucket:
    """Flagged logs that no known metric/topic explains yet.

    A human examines the pattern; when a cluster forms, it becomes a new signal.
    """
    def __init__(self, config: FilterConfig | None = None, cluster_size: int = 3):
        self.config = config or FilterConfig()
        self.cluster_size = cluster_size
        self.items: list[Interaction] = []

    def consider(self, ix: Interaction, decision: FilterDecision) -> bool:
        unexplained = ix.topic not in self.config.known_topics
        weak_reasons = all(r.startswith("priority:") for r in decision.reasons)
        if decision.flagged and (unexplained or weak_reasons):
            self.items.append(ix)
            return True
        return False

    def clusters(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for ix in self.items:
            out[ix.topic] = out.get(ix.topic, 0) + 1
        return out

    def proposed_signals(self) -> list[str]:
        return [f"new-signal:{topic}" for topic, n in sorted(self.clusters().items())
                if n >= self.cluster_size]
