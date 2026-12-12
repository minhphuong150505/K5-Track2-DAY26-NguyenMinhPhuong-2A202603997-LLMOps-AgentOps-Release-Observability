"""Unit tests cho các phần CP2 (bundle digest), CP3 (eval gate), CP4 (release pipeline)."""

import copy
import json
import re

import pytest

from lab.bundle import compute_digest
from lab.gate import QUALITY_CHECKS, REQUIRED_METRICS, decide
from lab.release import AUDIT_FIELDS, decide_and_record


BASE_BUNDLE = {
    "name": "logix-ops-triage",
    "description": "Mô tả ban đầu",
    "commit_message": "init",
    "model": "logix-mini",
    "params": {"temperature": 0.2, "max_tokens": 256},
    "prompt": "Bạn là trợ lý LogiX-VN. Trả về JSON.",
    "tools": [
        {
            "name": "lookup_order",
            "description": "Tra đơn hàng",
            "parameters": {"order_id": "string", "include_history": "boolean"},
        }
    ],
}


# ===========================================================================
# CP2: compute_digest
# ===========================================================================
class TestComputeDigest:
    def test_format_and_determinism(self):
        d1 = compute_digest(BASE_BUNDLE)
        d2 = compute_digest(copy.deepcopy(BASE_BUNDLE))
        assert re.fullmatch(r"sha256:[0-9a-f]{16}", d1)
        assert d1 == d2

    def test_ignores_unpinned_metadata_fields(self):
        other = {
            **BASE_BUNDLE,
            "name": "different-name",
            "description": "Khác hoàn toàn",
            "commit_message": "different commit",
            "author": "someone",
            "extra_meta": {"a": 1},
        }
        assert compute_digest(other) == compute_digest(BASE_BUNDLE)

    def test_key_order_independent_top_and_nested(self):
        reordered = {
            "tools": [
                {
                    "parameters": {"include_history": "boolean", "order_id": "string"},
                    "description": "Tra đơn hàng",
                    "name": "lookup_order",
                }
            ],
            "prompt": BASE_BUNDLE["prompt"],
            "params": {"max_tokens": 256, "temperature": 0.2},
            "model": "logix-mini",
        }
        assert compute_digest(reordered) == compute_digest(BASE_BUNDLE)

    @pytest.mark.parametrize(
        "mutator",
        [
            lambda d: d.__setitem__("model", "logix-pro"),
            lambda d: d.__setitem__("prompt", d["prompt"] + " "),
            lambda d: d["params"].__setitem__("temperature", 0.21),
            lambda d: d["params"].__setitem__("max_tokens", 128),
            lambda d: d["tools"][0].__setitem__("parameters", {"orderId": "string", "include_history": "boolean"}),
            lambda d: d["tools"].append({"name": "extra_tool", "parameters": {}}),
        ],
    )
    def test_changes_when_any_pinned_field_changes(self, mutator):
        other = copy.deepcopy(BASE_BUNDLE)
        mutator(other)
        assert compute_digest(other) != compute_digest(BASE_BUNDLE)

    def test_optional_pinned_fields_absent_vs_present(self):
        minimal = {"model": "logix-mini", "prompt": "hi"}
        with_empty_params = {"model": "logix-mini", "prompt": "hi", "params": {}}
        assert re.fullmatch(r"sha256:[0-9a-f]{16}", compute_digest(minimal))
        assert compute_digest(minimal) != compute_digest(with_empty_params)


# ===========================================================================
# CP3: decide
# ===========================================================================
class TestGateDecide:
    def test_pass_returns_all_five_checks_in_order(self, policy, metrics):
        res = decide(metrics(score=0.80), metrics(score=0.82), policy)
        assert res["decision"] == "PASS"
        assert res["policy_version"] == policy["policy_version"]
        assert [c["name"] for c in res["checks"]] == list(QUALITY_CHECKS)
        assert all(c["ok"] for c in res["checks"])
        assert res["reasons"] == []

    def test_exact_boundary_values_pass(self, policy, metrics):
        base = metrics(score=0.80, p95_latency_ms=1000.0, cost_per_item_usd=0.0001)
        cand = metrics(
            n=policy["min_samples"],
            judge_coverage=policy["min_judge_coverage"],
            json_valid_rate=policy["absolute"]["json_valid_rate_min"],
            tool_error_rate=policy["absolute"]["tool_error_rate_max"],
            score=0.80 - policy["relative"]["score_drop_max"],  # 0.78 -> float diff 0.020000000000000018
            p95_latency_ms=1000.0 * policy["relative"]["p95_latency_ratio_max"],
            cost_per_item_usd=0.0001 * policy["relative"]["cost_ratio_max"],
        )
        res = decide(base, cand, policy)
        assert res["decision"] == "PASS"
        assert all(c["ok"] for c in res["checks"])

    def test_score_drop_relative_to_baseline_fails_even_if_high(self, policy, metrics):
        # Baseline 0.95 -> Candidate 0.90 (still high absolute score, but drops 0.05 > 0.02)
        res = decide(metrics(score=0.95), metrics(score=0.90), policy)
        assert res["decision"] == "FAIL"
        drop = next(c for c in res["checks"] if c["name"] == "score_drop")
        assert not drop["ok"]
        assert pytest.approx(drop["value"], abs=1e-9) == 0.05
        assert len(res["reasons"]) == 1

    def test_multiple_failing_checks_are_all_evaluated_and_reported(self, policy, metrics):
        base = metrics(score=0.90, p95_latency_ms=500.0, cost_per_item_usd=0.0001)
        cand = metrics(
            json_valid_rate=0.80,
            tool_error_rate=0.20,
            score=0.70,
            p95_latency_ms=900.0,
            cost_per_item_usd=0.0005,
        )
        res = decide(base, cand, policy)
        assert res["decision"] == "FAIL"
        assert [c["name"] for c in res["checks"]] == list(QUALITY_CHECKS)
        assert all(not c["ok"] for c in res["checks"])
        assert len(res["reasons"]) == 5

    @pytest.mark.parametrize("missing_key", REQUIRED_METRICS)
    def test_inconclusive_when_candidate_missing_or_none_metric(self, policy, metrics, missing_key):
        cand_missing = metrics()
        del cand_missing[missing_key]
        res1 = decide(metrics(), cand_missing, policy)
        assert res1["decision"] == "INCONCLUSIVE"
        assert res1["reasons"]

        cand_none = metrics(**{missing_key: None})
        res2 = decide(metrics(), cand_none, policy)
        assert res2["decision"] == "INCONCLUSIVE"
        assert res2["reasons"]

    @pytest.mark.parametrize("missing_key", REQUIRED_METRICS)
    def test_inconclusive_when_baseline_missing_or_none_metric(self, policy, metrics, missing_key):
        base_missing = metrics()
        del base_missing[missing_key]
        res = decide(base_missing, metrics(), policy)
        assert res["decision"] == "INCONCLUSIVE"
        assert res["reasons"]

    def test_inconclusive_when_baseline_too_few_samples_or_low_coverage(self, policy, metrics):
        res_n = decide(metrics(n=10), metrics(), policy)
        assert res_n["decision"] == "INCONCLUSIVE"
        assert res_n["reasons"]

        res_cov = decide(metrics(judge_coverage=0.5), metrics(), policy)
        assert res_cov["decision"] == "INCONCLUSIVE"
        assert res_cov["reasons"]

    def test_inconclusive_when_candidate_low_judge_coverage(self, policy, metrics):
        res = decide(metrics(), metrics(judge_coverage=0.89), policy)
        assert res["decision"] == "INCONCLUSIVE"
        assert res["reasons"]

    def test_inconclusive_takes_priority_over_fail(self, policy, metrics):
        # Candidate has terrible tool_error_rate AND low samples -> MUST be INCONCLUSIVE, not FAIL
        res = decide(metrics(), metrics(n=5, tool_error_rate=1.0, json_valid_rate=0.0, score=0.0), policy)
        assert res["decision"] == "INCONCLUSIVE"
        assert res["reasons"]

    def test_inconclusive_when_baseline_latency_or_cost_nonpositive(self, policy, metrics):
        res_lat = decide(metrics(p95_latency_ms=0.0), metrics(), policy)
        assert res_lat["decision"] == "INCONCLUSIVE"
        assert res_lat["reasons"]

        res_cost = decide(metrics(cost_per_item_usd=0.0), metrics(), policy)
        assert res_cost["decision"] == "INCONCLUSIVE"
        assert res_cost["reasons"]

        res_neg = decide(metrics(p95_latency_ms=-5.0), metrics(), policy)
        assert res_neg["decision"] == "INCONCLUSIVE"


# ===========================================================================
# CP4: decide_and_record
# ===========================================================================
class FakeRegistry:
    def __init__(self):
        self.labels = {"production": 1}
        self.versions = {1: {"version": 1, "digest": "sha256:aaaa000000000001"}}
        self.label_calls = []

    def register(self, bundle):
        for e in self.versions.values():
            if e["digest"] == bundle.digest:
                return e
        v = max(self.versions) + 1
        self.versions[v] = {"version": v, "digest": bundle.digest}
        return self.versions[v]

    def set_label(self, version, label="production", reason=""):
        self.labels[label] = version
        self.label_calls.append((version, label, reason))
        return self.versions[version]

    def by_label(self, label="production"):
        return self.versions[self.labels[label]]


class FakeBundle:
    def __init__(self, digest="sha256:bbbb000000000002"):
        self.digest = digest
        self.data = {}
        self.path = None


class TestReleaseDecideAndRecord:
    def _call(self, tmp_path, policy, decision, override=None, reg=None, bundle=None, release_id="rel-abc123"):
        reg = reg or FakeRegistry()
        bundle = bundle or FakeBundle()
        audit_path = tmp_path / "audit.jsonl"
        rec = decide_and_record(
            release_id=release_id,
            gate_result={"decision": decision},
            candidate=bundle,
            baseline_entry=reg.by_label("production"),
            registry=reg,
            audit_path=audit_path,
            policy=policy,
            dataset_version="ds-1234567890",
            evidence={"gate": "submission/reports/rel-abc123-gate.json"},
            actor="student-2A202603997",
            override=override,
        )
        return reg, rec, audit_path

    def test_pass_promotes_and_records_all_audit_fields(self, tmp_path, policy):
        reg, rec, audit_path = self._call(tmp_path, policy, "PASS")
        assert rec["action"] == "promoted"
        assert rec["decision"] == "PASS"
        assert rec["stage"] == "production"
        assert rec["release_id"] == "rel-abc123"
        assert rec["candidate_version"] == 2
        assert rec["baseline_version"] == 1
        assert rec["production_version_after"] == 2
        assert rec["override"] is None
        assert set(AUDIT_FIELDS).issubset(rec.keys())
        assert reg.labels["production"] == 2
        lines = audit_path.read_text(encoding="utf-8").splitlines()
        assert len(lines) == 1
        assert json.loads(lines[0]) == rec

    def test_inconclusive_pauses_without_promoting_but_registers_candidate(self, tmp_path, policy):
        reg, rec, audit_path = self._call(tmp_path, policy, "INCONCLUSIVE")
        assert rec["action"] == "paused"
        assert rec["candidate_version"] == 2
        assert 2 in reg.versions
        assert rec["production_version_after"] == 1
        assert reg.labels["production"] == 1
        assert not reg.label_calls
        assert len(audit_path.read_text(encoding="utf-8").splitlines()) == 1

    def test_fail_blocks_without_promoting_but_registers_candidate(self, tmp_path, policy):
        reg, rec, audit_path = self._call(tmp_path, policy, "FAIL")
        assert rec["action"] == "blocked"
        assert rec["candidate_version"] == 2
        assert 2 in reg.versions
        assert rec["production_version_after"] == 1
        assert reg.labels["production"] == 1
        assert not reg.label_calls

    def test_valid_override_on_fail_and_inconclusive_promotes(self, tmp_path, policy):
        ov = {"name": "emergency-promotion-v1", "reason": "Khẩn cấp từ Sales", "ticket": "INC-101"}
        reg, rec, _ = self._call(tmp_path, policy, "FAIL", override=ov)
        assert rec["action"] == "override-promoted"
        assert rec["override"] == ov
        assert rec["production_version_after"] == 2
        assert reg.labels["production"] == 2

        reg2, rec2, _ = self._call(tmp_path, policy, "INCONCLUSIVE", override=ov)
        assert rec2["action"] == "override-promoted"
        assert rec2["production_version_after"] == 2
        assert reg2.labels["production"] == 2

    @pytest.mark.parametrize(
        "bad_override",
        [
            {"name": "unknown-override", "reason": "gấp", "ticket": "INC-1"},
            {"name": "emergency-promotion-v1", "reason": "", "ticket": "INC-1"},
            {"name": "emergency-promotion-v1", "reason": "   ", "ticket": "INC-1"},
            {"name": "emergency-promotion-v1", "reason": "gấp", "ticket": ""},
            {"name": "emergency-promotion-v1", "reason": "gấp", "ticket": "   "},
            {"name": "emergency-promotion-v1", "reason": None, "ticket": "INC-1"},
            {},
        ],
    )
    def test_invalid_override_raises_without_audit_or_promotion(self, tmp_path, policy, bad_override):
        reg = FakeRegistry()
        audit_path = tmp_path / "audit.jsonl"
        with pytest.raises(ValueError):
            self._call(tmp_path, policy, "FAIL", override=bad_override, reg=reg)
        assert reg.labels["production"] == 1
        assert not reg.label_calls
        assert not audit_path.exists()

    def test_same_digest_reuses_version_on_subsequent_release(self, tmp_path, policy):
        reg = FakeRegistry()
        b = FakeBundle("sha256:cccc000000000003")
        _, rec1, _ = self._call(tmp_path, policy, "INCONCLUSIVE", reg=reg, bundle=b, release_id="rel-1")
        _, rec2, audit_path = self._call(tmp_path, policy, "PASS", reg=reg, bundle=b, release_id="rel-2")
        assert rec1["candidate_version"] == 2
        assert rec2["candidate_version"] == 2
        assert rec2["action"] == "promoted"
        assert reg.labels["production"] == 2
        assert len(audit_path.read_text(encoding="utf-8").splitlines()) == 2
