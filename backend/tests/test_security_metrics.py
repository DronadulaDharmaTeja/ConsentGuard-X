"""Phase 12. Synthetic, local measurements. No policy changes or live website access."""
import json
from math import ceil
from pathlib import Path
from time import perf_counter_ns

import pytest
from sqlalchemy import event

from app.gateway import consent
from app.main import app
from app.privacy.analyzer import inspect
from test_auth import accounts
from test_consent import flow
from test_web import URL, web

pytestmark = pytest.mark.integration
ROOT = Path(__file__).resolve().parents[2]


def stats(samples):
    ordered = sorted(samples)
    return {"n": len(samples), **{
        f"p{p}_ms": round(ordered[ceil(len(ordered)*p/100)-1]/1e6, 3)
        for p in (50, 95)}}


def measure_reads(flow, monkeypatch):
    run, history, decision, _ = flow
    original = consent.snapshot
    validation, responses = [], []
    starts = {}

    def start(db, *args, **kwargs):
        starts[db.connection()] = perf_counter_ns()
        return original(db, *args, **kwargs)

    def finish(conn, cursor, statement, params, context, many):
        if conn in starts and context.isupdate and context.compiled.statement.table is consent.g:
            validation.append(perf_counter_ns() - starts.pop(conn))

    # Use four operations per approval, within the existing policy.
    engine = app.state.engine
    assert decision(limits={"max_uses": 4}).status_code == 200
    monkeypatch.setattr(consent, "snapshot", start)
    event.listen(engine, "after_cursor_execute", finish)
    try:
        for _ in range(4):
            begin = perf_counter_ns()
            result = run()
            responses.append(perf_counter_ns()-begin)
            assert result.status_code == 200
            assert result.json()["name"] == "Synthetic Resume"
    finally:
        event.remove(engine, "after_cursor_execute", finish)
        monkeypatch.setattr(consent, "snapshot", original)
    assert len(validation) == len(responses) and not starts
    assert history()["uses"] == 4
    return validation, responses


@pytest.fixture(scope="module")
def timings():
    validation, responses = [], []
    yield validation, responses
    if validation:
        report("latency", {"permission": stats(validation), "request": stats(responses)})


@pytest.mark.parametrize("batch", range(5))
def test_permission_latency(batch, flow, monkeypatch, timings):
    validation, responses = measure_reads(flow, monkeypatch)
    timings[0].extend(validation)
    timings[1].extend(responses)


def report(name, data):
    print("CG_METRIC " + json.dumps({name: data}, sort_keys=True))


def baseline_decisions(action, destination, scan):
    in_scope = action == "submit" and destination in {URL, URL + "/next"}
    return {"scope_only": not in_scope,
            "scope_and_detector": not in_scope or bool(scan["findings"] or scan["signals"])}


def test_synthetic_policy_comparison(web):
    sink, rule, propose, approved, *_ = web
    rule("allow")
    sink.status = 204
    samples = json.loads((ROOT/"backend/tests/fixtures/samples.json").read_text())
    counts = dict(tp=0, tn=0, fp=0, fn=0)
    # Both comparison policies are offline decisions on the same in-scope submissions.
    # Neither is installed on the API. Only the real gateway can reach the fake sink.
    blocked = {"scope_only": 0, "scope_and_detector": 0, "gateway": 0}
    sensitive = 0
    for expected, value in samples:
        findings = inspect(value)
        positive = bool(findings["findings"])
        counts[("t" if positive == bool(expected) else "f") + ("p" if positive else "n")] += 1
        if not expected:
            continue
        sensitive += 1
        for policy, denied in baseline_decisions("submit", URL, findings).items():
            blocked[policy] += int(denied)
        payload = dict(format="form", fields={"note": value})
        response = propose(action="submit", payload=payload)
        assert response.status_code in (201, 403)
        blocked["gateway"] += int(response.status_code == 403)
    assert not sink.receipts
    prevention = {name: n/sensitive for name, n in blocked.items()}
    public = dict(format="form", fields={"note": "blue folder"})
    execute = approved(action="submit", payload=public)
    # Both destinations are on the sandbox allowlist. Changed values are public.
    changes = [dict(destination=URL+"/next"),
               dict(payload=dict(format="form", fields={"note": "green folder"}))]
    for change in changes:
        note = change.get("payload", public)["fields"]["note"]
        scan = inspect(note)
        for policy, denied in baseline_decisions("submit", change.get("destination", URL), scan).items():
            blocked[policy] += int(denied)
        result = execute(**change)
        assert result.status_code in (200, 403)
        blocked["gateway"] += int(result.status_code == 403)
    assert not sink.receipts
    assert execute().status_code == 200
    assert len(sink.receipts) == 1 and sink.receipts[0][2] == b"note=blue+folder"
    tp, fp, tn, fn = (counts[k] for k in ("tp", "fp", "tn", "fn"))
    total = sensitive + len(changes)
    report("comparison", dict(counts=counts, precision=tp/(tp+fp) if tp+fp else None,
           recall=tp/(tp+fn), false_positive_rate=fp/(fp+tn), sensitive=sensitive,
           unauthorized=total, blocked=blocked, leakage_prevention=prevention,
           blocking_rate={name: n/total for name, n in blocked.items()}))
    assert blocked["gateway"] == total

