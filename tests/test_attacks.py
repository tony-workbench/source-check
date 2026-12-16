from tests.attacks import run_all


def test_every_attack_blocked_except_the_fooled_judge():
    rows = {n: ok for n, ok, _ in run_all()}
    assert [n for n, ok in rows.items() if not ok] == ["A real quote that says less, judge fooled"]
