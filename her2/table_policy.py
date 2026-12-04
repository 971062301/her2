# her2/table_policy.py
"""桌边进食定价：站在真食物桌旁时，eat 是终端动作，不能被 go 的叠票压掉。

契约
----
输入：
  scores         : score_candidates() 返回的 list[dict]，每项含 candidate/final/terms
  adjacent_food  : 当前是否邻接食物桌
  food_safe      : 该食物是否可吃（expected_disgust < 0.5）
  hunger         : 0..1
  margin         : eat 至少高出最高 go 的幅度

输出：
  {"applied": bool, "eat_before": float|None, "eat_after": float|None,
   "top_go_before": float|None, "reason": str}
  原地修改 scores 中 eat 的 final，并写 terms["table_priority"]。

规则：
  1. 不邻接食物 / 食物不安全 → 不动
  2. 没有 eat 候选 → 不动
  3. eat 必须 >= max(go final) + margin
  4. 只抬 eat，不压 go；保持“可以不吃”的形式
"""

from __future__ import annotations


def apply_table_priority(scores, *, adjacent_food, food_safe, hunger=0.0,
                         margin=0.05):
    """让桌边 eat 的票至少高于任何 go；返回可审计信息。"""
    if not adjacent_food or not food_safe:
        return {"applied": False, "eat_before": None, "eat_after": None,
                "top_go_before": None, "reason": "not_adjacent_or_unsafe"}

    eat = None
    for s in scores:
        if s.get("candidate") == "eat":
            eat = s
            break
    if eat is None:
        return {"applied": False, "eat_before": None, "eat_after": None,
                "top_go_before": None, "reason": "no_eat_candidate"}

    go_scores = [float(s.get("final", 0.0)) for s in scores
                 if str(s.get("candidate", "")).startswith("go_")]
    top_go = max(go_scores) if go_scores else None
    before = float(eat.get("final", 0.0))
    if top_go is None:
        return {"applied": False, "eat_before": before, "eat_after": before,
                "top_go_before": None, "reason": "no_go_candidate"}

    floor = top_go + float(margin)
    if before >= floor:
        return {"applied": False, "eat_before": before, "eat_after": before,
                "top_go_before": top_go, "reason": "eat_already_wins"}

    eat["final"] = round(floor, 3)
    eat.setdefault("terms", {})["table_priority"] = round(floor - before, 3)
    return {"applied": True, "eat_before": before, "eat_after": eat["final"],
            "top_go_before": top_go, "reason": "raised_eat_to_top"}


def apply_exit_veto(scores, *, adjacent_food, food_safe, food_state="real",
                    energy=0.0, hunger_threshold=0.55, go_floor=-0.5):
    """DOR 版：邻接 verified_real 食物且饿时，只压“离开桌边”的 go。

    food_state: real / unknown / fake。
    unknown 不拦走：未知先自由拍卖，咬一口才知道。
    energy >= hunger_threshold 时也不拦：饭已散席。
    """
    if not adjacent_food or not food_safe:
        return {"applied": False, "reason": "not_adjacent_or_unsafe",
                "vetoed": []}
    if food_state not in ("real", "suspect"):
        return {"applied": False, "reason": "not_verified_real",
                "vetoed": []}
    if energy >= hunger_threshold:
        return {"applied": False, "reason": "not_hungry",
                "vetoed": []}
    if not any(str(s.get("candidate", "")).startswith("eat") for s in scores):
        return {"applied": False, "reason": "no_eat_candidate", "vetoed": []}
    top_go_before = max([float(s.get("final", 0.0)) for s in scores
                         if str(s.get("candidate", "")).startswith("go_")] or [0.0])
    vetoed = []
    for s in scores:
        if str(s.get("candidate", "")).startswith("go_"):
            old = float(s.get("final", 0.0))
            if old > go_floor:
                s["final"] = round(go_floor, 3)
                s.setdefault("terms", {})["exit_veto"] = round(
                    float(s["final"]) - old, 3)
                vetoed.append(s["candidate"])
    return {"applied": bool(vetoed), "reason": "exit_veto" if vetoed else "no_go_above_floor",
            "top_go_before": round(top_go_before, 3), "vetoed": vetoed}


def _self_test():
    def sc(name, value):
        return {"candidate": name, "final": value, "terms": {}}

    # 1. 桌边真食物：eat 被抬到 top go 之上
    scores = [sc("eat", 1.0), sc("go_north", 3.7), sc("idle", 0.0)]
    r = apply_table_priority(scores, adjacent_food=True, food_safe=True,
                             hunger=0.8)
    assert r["applied"] is True
    assert scores[0]["final"] > 3.7
    assert scores[0]["terms"]["table_priority"] > 0

    # 2. 不邻接：不动
    scores = [sc("eat", 1.0), sc("go_north", 3.7)]
    r = apply_table_priority(scores, adjacent_food=False, food_safe=True)
    assert r["applied"] is False and scores[0]["final"] == 1.0

    # 3. 食物不安全：不动
    scores = [sc("eat", 1.0), sc("go_north", 3.7)]
    r = apply_table_priority(scores, adjacent_food=True, food_safe=False)
    assert r["applied"] is False and scores[0]["final"] == 1.0

    # 4. eat 本来就赢：不动
    scores = [sc("eat", 5.0), sc("go_north", 3.7)]
    r = apply_table_priority(scores, adjacent_food=True, food_safe=True)
    assert r["applied"] is False and scores[0]["final"] == 5.0

    # 5. 无 go：不动
    scores = [sc("eat", 1.0), sc("idle", 0.0)]
    r = apply_table_priority(scores, adjacent_food=True, food_safe=True)
    assert r["applied"] is False and scores[0]["final"] == 1.0

    # 6. DOR：只压离开方向，eat/idle 不动
    scores = [sc("eat", 1.0), sc("go_north", 3.7), sc("idle", 0.0)]
    r = apply_exit_veto(scores, adjacent_food=True, food_safe=True)
    assert r["applied"] is True and "go_north" in r["vetoed"]
    assert scores[0]["final"] == 1.0 and scores[2]["final"] == 0.0
    assert scores[1]["final"] <= -0.5

    # 7. 不安全：不动
    scores = [sc("eat", 1.0), sc("go_north", 3.7)]
    r = apply_exit_veto(scores, adjacent_food=True, food_safe=False)
    assert r["applied"] is False and scores[1]["final"] == 3.7

    # 8. 未知食物：不拦走
    scores = [sc("eat", 1.0), sc("go_north", 3.7)]
    r = apply_exit_veto(scores, adjacent_food=True, food_safe=True,
                        food_state="unknown", energy=0.2)
    assert r["applied"] is False and scores[1]["final"] == 3.7

    # 9. 饱了：散席
    scores = [sc("eat", 1.0), sc("go_north", 3.7)]
    r = apply_exit_veto(scores, adjacent_food=True, food_safe=True,
                        food_state="real", energy=0.9)
    assert r["applied"] is False and scores[1]["final"] == 3.7

    # 10. suspect：允许一次试吃锚
    scores = [sc("eat", 1.0), sc("go_north", 3.7)]
    r = apply_exit_veto(scores, adjacent_food=True, food_safe=True,
                        food_state="suspect", energy=0.2)
    assert r["applied"] is True and scores[1]["final"] <= -0.5

    print("table_policy self-test OK")


if __name__ == "__main__":
    _self_test()
