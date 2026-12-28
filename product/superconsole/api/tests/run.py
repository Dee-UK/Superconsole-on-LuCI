#!/usr/bin/env python3
"""Contract v3 tests: every fixture against the schemas and the semantic rules.

    python3 -I product/superconsole/api/tests/run.py

valid/*   must produce no error.
invalid/* must fail for the reason named in EXPECT (a substring of an error), so a
          fixture cannot pass by failing for an unrelated reason.
Provider contract tests (simulator and replay fixtures) reuse check() from B-API-01 on.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from semantics import check_job, check_status  # noqa: E402
from validate import Validator  # noqa: E402

V3 = HERE.parent / "v3"
CS1 = HERE.parent / "cellular-session" / "v1"
EXPECT = {
    "connection-credentials.connection.json": "unexpected property",
    "numeric-uint64.exploration.json": "expected string",
    "lifecycle-false-ready.life.json": "$.runtime",
    "request-dual-stack-handoff.sreq.json": "$.ip_family",
    "session-missing-handoff.session.json": "missing 'handoff'",
    "zero-for-missing-rsrp.json": "rsrp.value: expected null",
    "sdl-carrier-with-uplink.json": "bandwidth.ul.validity",
    "useful-aggregation-requires-rf.json": "R2 useful_aggregation False, expected True",
    "contribution-from-activation.json": "R1 carriers[1] contribution evidenced",
    "valid-measurement-without-provenance.json": "missing 'source'",
    "capabilities-unknown-feature.cap.json": "modelSpecificMode",
    "capabilities-unavailable-without-reason.cap.json": "missing 'reason'",
    "job-timeout-assumed-failed.job.json": "J1 illegal transition cancel_requested -> finished",
    "job-cancelled-after-running.job.json": "J4",
    "job-replayed-after-interrupt.job.json": "J1 illegal transition interrupted -> running",
    "job-finished-without-outcome.job.json": "missing 'outcome'",
    "device-malformed-provider.profile.json": "does not match",
    "device-logic-field.profile.json": "unexpected property 'script'",
    "session-connected-without-interface.session.json": "missing 'interface'",
    "request-vendor-auth.sreq.json": "auth.method",
    "error-vendor-code.serr.json": "code",
    "device-malformed-connection.profile.json": "does not match",
    "mode-policy-verified-without-policy.mode-policy.json": "missing 'nr_policy'",
    "mode-policy-vendor-value.mode-policy.json": "not in",
    "mode-control-numeric-id.mode-control.json": "expected string",
}


def check(doc, name):
    for suffix, schema in ((".life.json", "lifecycle.schema.json"), (".session.json", "session.schema.json"), (".sreq.json", "request.schema.json"),
                           (".scap.json", "capabilities.schema.json"), (".serr.json", "error.schema.json")):
        if name.endswith(suffix):
            return Validator(CS1).validate(doc, schema)
    v = Validator(V3)
    if name.endswith('.connection.json'):
        return v.validate(doc, 'cellular-connection.schema.json')
    if name.endswith('.exploration.json'):
        return v.validate(doc, 'radio-exploration.schema.json')
    if name.endswith('.mode-control.json'):
        mode_doc = doc
        doc = v.load('radio-mode-policy.schema.json')
        return v.errors(mode_doc, doc['$defs']['control'], doc)
    if name.endswith('.mode-policy.json'):
        return v.validate(doc, 'radio-mode-policy.schema.json')
    if name.endswith(".cap.json"):
        return v.validate(doc, "capabilities.schema.json")
    if name.endswith(".profile.json"):
        return v.validate(doc, "device-profile.schema.json")
    if name.endswith(".job.json"):
        errs = v.validate(doc, "job.schema.json")
        return errs or check_job(doc)
    errs = v.validate(doc, "radio-status.schema.json")
    if not errs:
        errs += check_status(doc)
    return errs


def provider_dir(d):
    """Every provider document in d must be valid: *.cap.json capabilities, others status."""
    failures = 0
    files = sorted(Path(d).glob("*.json"))
    for f in files:
        errs = check(json.loads(f.read_text()), f.name)
        print("%s provider/%s%s" % ("PASS" if not errs else "FAIL", f.name, "" if not errs else "  " + "; ".join(errs[:3])))
        failures += bool(errs)
    if not files:
        print("FAIL no provider documents in %s" % d)
        failures += 1
    print("%s: %d failure(s)" % ("PASS" if not failures else "FAIL", failures))
    return 1 if failures else 0


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--provider-dir":
        return provider_dir(sys.argv[2])
    failures = 0
    for f in sorted((HERE / "fixtures").glob("*/*.json")):
        kind = f.parent.name
        errs = check(json.loads(f.read_text()), f.name)
        if kind == "valid":
            ok = not errs
            detail = "; ".join(errs[:3])
        else:
            want = EXPECT.get(f.name)
            ok = bool(want) and any(want in e for e in errs)
            detail = "expected %r; got %s" % (want, errs[:3])
        print("%s %s/%s%s" % ("PASS" if ok else "FAIL", kind, f.name, "" if ok else "  " + detail))
        failures += not ok
    missing = set(EXPECT) - {f.name for f in (HERE / "fixtures" / "invalid").glob("*.json")}
    for m in sorted(missing):
        print("FAIL missing invalid fixture", m)
        failures += 1
    print("%s: %d failure(s)" % ("PASS" if not failures else "FAIL", failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
