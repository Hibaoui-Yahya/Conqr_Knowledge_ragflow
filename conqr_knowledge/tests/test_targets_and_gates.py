"""Section 13 — target thresholds and gate behaviour."""

from conqr_knowledge.eval.metrics import NOT_MEASURED
from conqr_knowledge.eval.targets import (
    Target,
    blocking_failures,
    default_targets,
    evaluate_gates,
    gates_pass,
    load_targets,
)


def test_target_check_semantics():
    t = Target("recall_at_5", ">=", 0.75)
    assert t.check(0.8) is True
    assert t.check(0.5) is False
    assert t.check(None) is True  # not applicable -> passes by default
    assert t.check(NOT_MEASURED) is True  # not measured -> not a violation
    eq = Target("leakage_rate", "==", 0.0, blocking=True)
    assert eq.check(0.0) is True and eq.check(0.1) is False


def test_default_targets_blocking_set():
    targets = default_targets()
    blocking = {k for k, t in targets.items() if t.blocking}
    # Sprint 2.8: the BLOCKING leakage gate is security_leakage_rate, not strict-empty.
    assert "security_leakage_rate" in blocking
    assert "filter_correctness" in blocking
    assert "error_rate" in blocking
    assert "timeout_rate" in blocking
    for dim in ("tenant", "workspace", "visibility", "sensitivity", "lifecycle", "source_owner", "product_scope"):
        assert f"{dim}_leakage_rate" in blocking
    # strict-empty (and its leakage_rate alias) is tracked but never blocks
    assert targets["strict_empty_violation_rate"].blocking is False
    assert targets["strict_empty_violation_rate"].report_only is True
    assert targets["leakage_rate"].blocking is False
    # report-review (non-blocking)
    assert targets["recall_at_5"].blocking is False
    assert targets["latency_p95"].report_only is True


def test_gates_pass_and_blocking_failures():
    clean = {
        "security_leakage_rate": 0.0,
        "strict_empty_violation_rate": 0.0,
        "leakage_rate": 0.0,
        "filter_correctness": 1.0,
        "error_rate": 0.0,
        "timeout_rate": 0.0,
        "tenant_leakage_rate": 0.0,
        "recall_at_5": 0.5,  # below target but non-blocking
    }
    assert gates_pass(clean) is True
    assert blocking_failures(clean) == []

    # An authorized published twin returned to an expect-empty probe: strict-empty
    # is violated, but it is NOT a security leak -> gates still pass.
    strict_only = {**clean, "strict_empty_violation_rate": 0.2, "leakage_rate": 0.2}
    assert gates_pass(strict_only) is True

    leaking = {**clean, "security_leakage_rate": 0.2, "tenant_leakage_rate": 0.2}
    assert gates_pass(leaking) is False
    failed = {g.key for g in blocking_failures(leaking)}
    assert "security_leakage_rate" in failed and "tenant_leakage_rate" in failed

    erroring = {**clean, "error_rate": 0.5}
    assert gates_pass(erroring) is False


def test_evaluate_gates_marks_blocking():
    gates = evaluate_gates({"security_leakage_rate": 0.0, "leakage_rate": 0.0, "recall_at_5": 0.9})
    by_key = {g.key: g for g in gates}
    assert by_key["security_leakage_rate"].blocking is True
    assert by_key["leakage_rate"].blocking is False
    assert by_key["recall_at_5"].blocking is False


def test_load_targets_overrides():
    targets = load_targets({"recall_at_5": {"op": ">=", "threshold": 0.9}, "latency_p95": {"threshold": 1500}})
    assert targets["recall_at_5"].threshold == 0.9
    assert targets["latency_p95"].threshold == 1500
    # untouched defaults remain
    assert targets["security_leakage_rate"].blocking is True
