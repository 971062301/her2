"""Minimal public smoke test for the grid3 experiment.

Full private suite is 722 tests; it also imports legacy companion modules and is
not included in this review-only public package.
"""
from her2.grid3_env import Grid3Env
from her2.scoring import score_candidates
from her2.will import vote, normalize


def test_env_observation():
    env = Grid3Env(seed=7)
    o = env.observation()
    assert o["cell"] == env.start
    assert "available" in o
    assert len(o["global_view"]) == 9


def test_signed_scaling_keeps_zero_and_negative():
    scores = [
        {"candidate": "go_east", "final": -0.2},
        {"candidate": "idle", "final": 0.0},
    ]
    body = normalize(scores)
    assert body["idle"] == 0.0
    assert body["go_east"] < 0.0


def test_vote_returns_available_action():
    scores = [
        {"candidate": "go_east", "final": -0.2},
        {"candidate": "idle", "final": 0.0},
    ]
    act, log = vote("go_east", scores, lam=3.0)
    assert act in {s["candidate"] for s in scores}
    assert "final" in log


if __name__ == "__main__":
    test_env_observation()
    test_signed_scaling_keeps_zero_and_negative()
    test_vote_returns_available_action()
    print("GRID3_SMOKE PASS")
