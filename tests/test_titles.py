"""Display titles: an unobserved-gap loiter is a re-check, never a loiter."""
from test_rules import assigned, base, loiter, make_event, night_intrusion

from drone_agent.alerts import alert_title


def test_unobserved_gap_case_is_titled_recheck_not_loiter() -> None:
    gapped = loiter(assigned(make_event("f1", base(0)), make_event("f2", base(180))))
    assert gapped and gapped[0].rule == "loiter"  # the rule itself is unchanged
    assert alert_title(gapped[0]) == "re-check required"
    sustained = loiter(assigned(*(make_event(f"f{i}", base(i * 30)) for i in range(5))))
    assert alert_title(sustained[0]) == "loiter"
    night = night_intrusion(assigned(make_event("n1", "2026-12-30T00:01:00")),
                            {"garage": "22:00-05:00"})
    assert alert_title(night[0]) == "night intrusion"
