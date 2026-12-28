"""Contract v3 rules that JSON Schema cannot express. Normative with the schemas.

R1  A carrier's contribution is evidenced if scheduling was observed or traffic is
    evidenced; not_evidenced only if scheduling was not observed and traffic is
    not_evidenced; otherwise unknown. basis lists the evidence used. RF validity and
    activation are not inputs.
R2  useful_aggregation is true if any non-primary carrier's contribution is evidenced;
    false if there is no non-primary carrier or every one is not_evidenced; else null.
    aggregation.basis is the union of the bases of contributing non-primary carriers.
R3  contributing_count counts carriers with evidenced contribution.
R4  configured_count counts carriers whose configuration state is configured.
R5  rf_validated_count counts non-primary carriers with a valid rsrp, rsrq or sinr. It is
    reported beside, never folded into, useful_aggregation (Blueprint §7 reconciliation).
"""

PRIMARY = {"pcc"}


def expected_contribution(c):
    sched = c["scheduling"]["state"]
    traffic = c["traffic"]["state"]
    basis = []
    if sched == "observed":
        basis.append("scheduling")
    if traffic == "evidenced":
        basis.append("traffic")
    if basis:
        return "evidenced", basis
    if sched == "not_observed" and traffic == "not_evidenced":
        return "not_evidenced", []
    return "unknown", []


def check_status(s):
    errs = []
    carriers = s["carriers"]
    for i, c in enumerate(carriers):
        state, basis = expected_contribution(c)
        if c["contribution"]["state"] != state or sorted(c["contribution"]["basis"]) != sorted(basis):
            errs.append("R1 carriers[%d] contribution %s/%s, expected %s/%s" % (
                i, c["contribution"]["state"], c["contribution"]["basis"], state, basis))
    secondary = [c for c in carriers if c["role"] not in PRIMARY]
    states = [expected_contribution(c)[0] for c in secondary]
    if not secondary or all(x == "not_evidenced" for x in states):
        useful = False
    elif any(x == "evidenced" for x in states):
        useful = True
    else:
        useful = None
    agg = s["aggregation"]
    if agg["useful_aggregation"] is not useful:
        errs.append("R2 useful_aggregation %r, expected %r" % (agg["useful_aggregation"], useful))
    basis = sorted({b for c in secondary for b in expected_contribution(c)[1]})
    if sorted(agg["basis"]) != basis:
        errs.append("R2 aggregation.basis %s, expected %s" % (agg["basis"], basis))
    contributing = sum(1 for c in carriers if expected_contribution(c)[0] == "evidenced")
    if agg["contributing_count"] != contributing:
        errs.append("R3 contributing_count %d, expected %d" % (agg["contributing_count"], contributing))
    rf_valid = sum(1 for c in secondary
                   if any(c["rf"].get(k, {}).get("validity") == "valid" for k in ("rsrp", "rsrq", "sinr")))
    if agg["rf_validated_count"] != rf_valid:
        errs.append("R5 rf_validated_count %d, expected %d" % (agg["rf_validated_count"], rf_valid))
    configured = sum(1 for c in carriers if c["configuration"]["state"] == "configured")
    if agg["configured_count"] != configured:
        errs.append("R4 configured_count %d, expected %d" % (agg["configured_count"], configured))
    return errs


# ADR-0012 job lifecycle. J1: history starts with queued and follows ALLOWED.
# J2: state equals the last history entry. J3: outcome only when finished.
# J4: cancelled only if the job never ran. J5: a job that ran and ended by deadline or
#     cancel must pass through verifying (a sent command is never assumed undone).
ALLOWED = {
    "queued": {"running", "finished"},
    "running": {"verifying", "cancel_requested", "interrupted", "finished"},
    "cancel_requested": {"verifying", "interrupted"},
    "interrupted": {"verifying"},
    "verifying": {"finished"},
    "finished": set(),
}


def check_job(j):
    errs = []
    h = [e["state"] for e in j["history"]]
    if not h or h[0] != "queued":
        errs.append("J1 history must start with queued")
    for a, b in zip(h, h[1:]):
        if b not in ALLOWED[a]:
            errs.append("J1 illegal transition %s -> %s" % (a, b))
    if h and h[-1] != j["state"]:
        errs.append("J2 state %s != last history %s" % (j["state"], h[-1]))
    if "outcome" in j and j["state"] != "finished":
        errs.append("J3 outcome set before finished")
    ran = "running" in h
    if j.get("outcome") == "cancelled" and ran:
        errs.append("J4 cancelled outcome after execution started")
    if j["state"] == "finished" and ran and "cancel_requested" in h and "verifying" not in h:
        errs.append("J5 cancelled/timed-out job finished without verification")
    if ran and j.get("outcome") in ("verified",) and "verifying" not in h:
        errs.append("J5 verified outcome without verifying state")
    return errs
