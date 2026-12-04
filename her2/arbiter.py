# her2/arbiter.py
"""分数仲裁：只看分数/账本，不读 think 做否决。"""
from dataclasses import dataclass


@dataclass
class Verdict:
    retry: bool
    reason: str
    top: str
    gap: float


def evaluate(act, scores, margin=0.20):
    ranked = sorted(scores, key=lambda x: -x["final"])
    if not ranked:
        return Verdict(False, "no_scores", "", 0.0)
    top = ranked[0]
    this = next((x for x in ranked if x["candidate"] == act), None)
    if this is None:
        return Verdict(False, "unknown_action", top["candidate"], 0.0)
    gap = round(top["final"] - this["final"], 3)
    if act != top["candidate"] and gap > margin:
        return Verdict(True, "score_gap", top["candidate"], gap)
    return Verdict(False, "ok", top["candidate"], gap)


def retry_text(think, expected_disgust, scores):
    ranked = sorted(scores, key=lambda x: -x["final"])[:3]
    tops = "；".join("%s=%.2f" % (x["candidate"], x["final"]) for x in ranked)
    return ("你刚才说：%s\n预期厌恶：%.2f\n当前候选：%s\n请重新选择。"
            % (think or "（无）", expected_disgust, tops))


def think_act_mismatch(think, act):
    t = str(think or "")
    says_stop = any(k in t for k in ("停", "不吃", "不要吃", "别吃"))
    says_eat = any(k in t for k in ("吃掉", "进食", "吃它", "先吃"))
    if act == "eat":
        return bool(says_stop)
    return bool(says_eat) and not says_stop
