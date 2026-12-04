# her2/cycle_policy.py
"""循环权限：检出刚闭合的 A→B→A / A→B→C→A 后，禁止闭合方向。

纯函数，不修改输入。
"""

from __future__ import annotations


def cycle_ban(cells, last_action, *, window=6, cooldown=3):
    """返回 {cycle, ban, cooldown, cells, period}。

    只认“以最后一个位置为终点、刚刚闭合”的 2/3 周期环。
    ban = 闭合这个环的最后动作，交给 runner 在接下来 cooldown 拍过滤。
    """
    seq = list(cells or [])
    if len(seq) < 3:
        return {"cycle": False, "ban": None, "cooldown": 0,
                "cells": [], "period": 0}
    tail = seq[-window:] if window and window > 0 else seq

    # 周期 2: A B A
    if len(tail) >= 3 and tail[-1] == tail[-3] and tail[-1] != tail[-2]:
        return {"cycle": True, "ban": last_action, "cooldown": int(cooldown),
                "cells": tail[-3:], "period": 2}

    # 周期 3: A B C A
    if len(tail) >= 4 and tail[-1] == tail[-4]:
        a, b, c = tail[-4], tail[-3], tail[-2]
        if len({a, b, c}) == 3:
            return {"cycle": True, "ban": last_action, "cooldown": int(cooldown),
                    "cells": tail[-4:], "period": 3}

    return {"cycle": False, "ban": None, "cooldown": 0,
            "cells": [], "period": 0}


def ban_active(cycle_bans, action, tick):
    """cycle_bans: {action: expiry_tick}; 返回该动作是否仍被禁。"""
    try:
        return int(cycle_bans.get(action, -1)) > int(tick)
    except Exception:
        return False


def _self_test():
    assert cycle_ban([0, 1, 0], "go_west")["cycle"] is True
    assert cycle_ban([0, 1, 0], "go_west")["period"] == 2
    assert cycle_ban([0, 1, 2, 0], "go_east")["period"] == 3
    assert cycle_ban([0, 1, 2], "go_east")["cycle"] is False
    r = cycle_ban([0, 1, 0], "go_west", cooldown=4)
    assert r["ban"] == "go_west" and r["cooldown"] == 4
    assert ban_active({"go_west": 5}, "go_west", 4) is True
    assert ban_active({"go_west": 5}, "go_west", 5) is False
    print("cycle_policy self-test OK")


if __name__ == "__main__":
    _self_test()
