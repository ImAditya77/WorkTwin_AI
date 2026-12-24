from scripts.study import report, verified


def test_only_complete_verified_pairs_determine_target():
    def entry(invoice, mode, seconds, ok=True):
        return {"invoice": invoice, "mode": mode, "seconds": seconds, "verified": ok}

    rows = [
        entry("A", "manual", 100),
        entry("A", "assisted", 40),
        entry("B", "assisted", 12),
        entry("B", "manual", 20),
    ]
    assert report(rows[:3], 2)["target_met"] is None
    result = report(rows, 2)
    assert result["verified_pairs"] == 2
    assert result["median_percent_saved"] == 50 and result["target_met"]
    rows[2]["seconds"] = 25
    assert not report(rows, 2)["target_met"]
    rows[2]["verified"] = False
    result = report(rows, 2)
    assert result["failed_attempts"] == 1 and result["target_met"] is None


def test_study_requires_one_new_matching_record_and_verified_approval():
    expected = {"invoice_number": "WT-1001"}
    before = {"old": {"invoice_number": "WT-1000"}}
    after = {**before, "new": expected}
    assert verified(before, after, expected)
    assert not verified(before, before, expected)
    assert not verified(before, after | {"other": expected}, expected)
    assert not verified(before, after, {"invoice_number": "WT-1002"})
    run = {
        "decision": "approve",
        "state": "completed",
        "actual": expected,
        "record_id": "new",
    }
    assert verified(before, after, expected, run)
    for change in [
        {"state": "paused"},
        {"decision": "reject"},
        {"actual": {}},
        {"record_id": "old"},
    ]:
        assert not verified(before, after, expected, run | change)
