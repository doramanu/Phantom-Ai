import random

from evals.drift.power import imagine, proves


def test_a_lead_in_every_release_is_proven_and_no_lead_is_not():
    dice = random.Random(1)
    assert proves([(2, 2, 0)] * 10, dice)
    assert not proves([(2, 1, 1)] * 10, dice)
    assert not proves([(2, 2, 0), (2, 0, 2)] * 5, dice)


def test_without_a_lead_both_methods_win_equally_often():
    rows = imagine([(1, 1, 0)], 2000, 0.0, random.Random(1))
    assert 900 < sum(ours for _, ours, _ in rows) < 1100
    assert imagine([(1, 1, 0)], 5, 1.0, random.Random(1)) == [(1, 1, 0)] * 5
