# -*- coding: utf-8 -*-
"""纯函数式 loop / look 防护工具（供 Her2 runner 以后集成）。

本模块不接线、不读环境、不写账本，只提供三个可独立测试的纯函数：

1. ``detect_cycle``  —— 最近窗口里是否刚闭合一个小位置环；
2. ``stale_look``    —— 连续 look 且观察签名不变时，该扣多少、是否禁止；
3. ``pick_replan``   —— 环触发后，挑一个不是刚才动作、也不在 blocked 里的
   ``will_final`` 最高候选。

共同约束：
- 只依赖标准库；不产生全局可变状态；
- 不就地修改入参；相同输入必得相同输出；
- 判定规则写在各自 docstring 里，调用方可以逐条复核。

约定：位置与观察签名都用 ``==`` 比较，因此 int / str / tuple / dict 等
可比较对象都能直接用；调用方负责保证两侧是同一类对象。
"""
from __future__ import annotations

import math
from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Any, Dict, List, Optional, Set, Union

__all__ = ["detect_cycle", "stale_look", "pick_replan"]

# look 连续无新信息时的扣分参数：轻、递增、有上限，避免“一错就重罚”。
_STALE_STEP = 0.05
_STALE_CAP = 0.15

_MISSING = object()

# 候选的“动作身份”字段，按优先级取第一个非空值。
_ACTION_FIELDS = ("action", "act", "kind", "name", "id")


def _no_cycle() -> Dict[str, Any]:
    """无环时的固定返回；每次新建，避免调用方改到共享 dict。"""
    return {"cycle": False, "cells": [], "period": 0}


def _same(a: Any, b: Any) -> bool:
    """用 == 比较两个位置；比较本身抛错时按“不相等”处理。"""
    try:
        return bool(a == b)
    except Exception:
        return False


def _distinct_count(items: Sequence[Any]) -> int:
    """不依赖 hash 的去重计数（位置可能是 dict / list）。"""
    unique: List[Any] = []
    for item in items:
        if not any(_same(item, seen) for seen in unique):
            unique.append(item)
    return len(unique)


def detect_cycle(cells: Iterable[Any], window: int = 6) -> Dict[str, Any]:
    """检测“刚刚闭合”的位置循环：A→B→A（周期 2）或 A→B→C→A（周期 3）。

    只看最近 ``window`` 个位置，而且回环终点必须是最后一个位置：
    最后一个位置等于 2 步前（A→B→A）或 3 步前（A→B→C→A）。
    这样已经走出去的旧环不会继续误触发 replan；``window`` 是最大回看长度，
    小于 3 时不可能成环，小于 4 时只能检测周期 2。

    参数:
        cells: 位置序列（list / tuple / 其他可迭代对象），元素只需支持 ==。
        window: 最多回看多少个位置，默认 6。

    返回:
        {"cycle": bool, "cells": [...], "period": int}
        - 有环：``cells`` 是构成该环的位置（含闭合终点），周期为 2 或 3；
        - 无环：``cells == []``、``period == 0``。

    规则细节:
        - A→B→A 要求 A != B，连续的 A→A→A 不算环；
        - A→B→C→A 要求 A/B/C 三个位置互不相同，避免把 A→B→A→A 之类
          的即时重复误判成周期 3；
        - 先检查周期 2，再检查周期 3（短周期更确定）。

    >>> detect_cycle(["A", "B", "A"])
    {'cycle': True, 'cells': ['A', 'B', 'A'], 'period': 2}
    >>> detect_cycle(["A", "B", "C", "A"])
    {'cycle': True, 'cells': ['A', 'B', 'C', 'A'], 'period': 3}
    >>> detect_cycle(["A", "B", "C", "D"])
    {'cycle': False, 'cells': [], 'period': 0}
    """
    try:
        seq = list(cells)
    except TypeError:
        return _no_cycle()

    try:
        lookback = int(window)
    except (TypeError, ValueError, OverflowError):
        lookback = 6
    if lookback < 1:
        return _no_cycle()

    # 取最近 window 个位置（窗口本身就是“最近”的边界）。
    tail = seq[-lookback:] if lookback < len(seq) else seq
    n = len(tail)
    if n < 3:
        return _no_cycle()

    # 周期 2：A → B → A，且 B 与 A 不同（排除原地连续重复）。
    if _same(tail[-1], tail[-3]) and not _same(tail[-1], tail[-2]):
        return {"cycle": True, "cells": [tail[-3], tail[-2], tail[-1]], "period": 2}

    # 周期 3：A → B → C → A，且 A/B/C 互不相同。
    if n >= 4 and _same(tail[-1], tail[-4]) and _distinct_count(tail[-4:-1]) == 3:
        return {"cycle": True, "cells": list(tail[-4:]), "period": 3}

    return _no_cycle()


def _non_negative_int(value: Any, default: int) -> int:
    """把计数参数收成非负 int；非法值退回 default，负数归零。"""
    if value is None:
        return default
    try:
        number = int(value)
    except (TypeError, ValueError, OverflowError):
        return default
    return number if number >= 0 else 0


def stale_look(
    last_look_signature: Any,
    current_signature: Any,
    repeat_count: int,
    max_repeat: int = 2,
) -> Dict[str, Any]:
    """连续 look 且观察签名没变时，返回应扣的分与是否禁止再 look。

    ``repeat_count`` 是“在这之前已经连续未变的次数”：
    第一次发现签名没变时传 0，第二次传 1，依此类推。函数内部按
    ``n = repeat_count + 1`` 计算这次是第几次连续未变。

    返回:
        {"penalty": float, "forbid": bool}
        - ``penalty`` 是应扣幅度（>= 0），调用方从候选分数里减；
          它不是已经带负号的 delta；
        - ``forbid`` 为 True 表示本 tick 不应再允许 look。

    判分:
        - 签名有变化（有新信息）→ penalty 0.0、forbid False；
        - 签名未知（任一侧为 None）→ 同样 0.0 / False，宁可放过不重罚；
        - 签名未变 → penalty = min(0.15, 0.05 * n)，所以是 0.05、0.10、
          0.15 的递增，不是固定值；``n > max_repeat`` 时 forbid=True。

    例：max_repeat=2 时，前两次未变只轻扣，第三次才禁止。

    >>> stale_look(("cell", 1), ("cell", 1), 0)
    {'penalty': 0.05, 'forbid': False}
    >>> stale_look(("cell", 1), ("cell", 2), 5)
    {'penalty': 0.0, 'forbid': False}
    """
    fresh = {"penalty": 0.0, "forbid": False}

    # 没有签名就没有“新信息”判断依据：fail-open，不扣也不禁。
    if last_look_signature is None or current_signature is None:
        return fresh

    try:
        unchanged = bool(last_look_signature == current_signature)
    except Exception:
        unchanged = False
    if not unchanged:
        return fresh

    count = _non_negative_int(repeat_count, 0)
    limit = _non_negative_int(max_repeat, 2)
    n = count + 1

    forbid = n > limit
    # n 封顶后再乘，避免 repeat_count 是天文数字时 int→float 溢出。
    penalty = round(min(_STALE_CAP, _STALE_STEP * min(n, 1000)), 3)
    return {"penalty": penalty, "forbid": forbid}


def _field_of(item: Any, names: Sequence[str]) -> Any:
    """按 names 顺序取 Mapping 的键或对象的属性；取不到返回 None。"""
    if isinstance(item, Mapping):
        for name in names:
            try:
                if name not in item:
                    continue
                value = item[name]
                if value is not None and not (isinstance(value, str) and value == ""):
                    return value
            except Exception:
                continue
        return None

    for name in names:
        try:
            value = getattr(item, name, None)
        except Exception:
            value = None
        if value is not None and not (isinstance(value, str) and value == ""):
            return value
    return None


def _action_of(candidate: Any) -> str:
    """候选的动作身份：优先 action/act/kind/name/id；纯字符串直接用它。"""
    if isinstance(candidate, str):
        return candidate
    if isinstance(candidate, bytes):
        return candidate.decode("utf-8", "replace")
    value = _field_of(candidate, _ACTION_FIELDS)
    return "" if value is None else str(value)


def _as_action_set(value: Any) -> Set[str]:
    """把 last_action / blocked 的多种写法统一成动作名集合。

    支持 None、单个动作名、动作名集合、动作→计数映射、含 action 的日志记录
    列表，以及“最近动作”序列。``blocked`` 是 bool 时无法知道具体动作，按
    None 处理（不额外排除）；真正的动作排除仍由 last_action 完成。
    """
    if value is None or isinstance(value, bool):
        return set()
    if isinstance(value, str):
        return {value} if value else set()
    if isinstance(value, bytes):
        text = value.decode("utf-8", "replace")
        return {text} if text else set()

    if isinstance(value, Mapping):
        action = _field_of(value, _ACTION_FIELDS)
        if action is not None:
            return {str(action)}
        out: Set[str] = set()
        for key, count in value.items():
            try:
                include = bool(count)
            except Exception:
                include = True
            if include:
                out.add(str(key))
        return out

    if isinstance(value, Iterable):
        out = set()
        for item in value:
            if item is None:
                continue
            if isinstance(item, Mapping):
                action = _field_of(item, _ACTION_FIELDS)
                if action is not None:
                    out.add(str(action))
                    continue
                for key, count in item.items():
                    try:
                        include = bool(count)
                    except Exception:
                        include = True
                    if include:
                        out.add(str(key))
                continue
            action = _action_of(item)
            if action:
                out.add(action)
        return out

    return {str(value)}


def _lookup(mapping: Mapping, key: Any) -> Any:
    """安全地按 key 查 Mapping；key 不可 hash 或查不到时返回 _MISSING。"""
    try:
        if key in mapping:
            return mapping[key]
    except Exception:
        pass
    return _MISSING


def _score_candidate(candidate: Any, will_final: Any, index: int) -> Optional[float]:
    """取出一个候选的 will_final 分值；拿不到可比较分数时返回 None。

    分值来源优先级：
    1. ``will_final`` 可调用 → ``will_final(candidate)``；
    2. ``will_final`` 是 Mapping → 依次按候选对象、动作名、输入下标查；
    3. ``will_final`` 是与 candidates 对齐的序列 → 用输入下标取；
    4. ``will_final`` 是数值 → 所有候选同分（并列时靠输入顺序决胜）；
    5. 以上都没有 → 读候选自带的 will_final / final 字段。

    拿不到、非数值或 NaN 都返回 None（该候选不参与，不用 0 顶替），
    避免“没打分的候选反而最高”。
    """
    raw: Any = _MISSING

    if callable(will_final):
        try:
            raw = will_final(candidate)
        except Exception:
            raw = _MISSING
    elif will_final is None:
        raw = _MISSING
    elif isinstance(will_final, Mapping):
        raw = _lookup(will_final, candidate)
        if raw is _MISSING:
            action = _action_of(candidate)
            if action:
                raw = _lookup(will_final, action)
        if raw is _MISSING:
            raw = _lookup(will_final, index)
    elif isinstance(will_final, Sequence) and not isinstance(
        will_final, (str, bytes, bytearray)
    ):
        try:
            raw = will_final[index]
        except (IndexError, TypeError):
            raw = _MISSING
    elif isinstance(will_final, (int, float)) and not isinstance(will_final, bool):
        raw = will_final

    if raw is None:
        raw = _MISSING
    if raw is _MISSING:
        raw = _field_of(candidate, ("will_final", "final"))

    try:
        score = float(raw)
    except (TypeError, ValueError, OverflowError):
        return None
    if math.isnan(score):
        return None
    return score


def pick_replan(
    candidates: Iterable[Any],
    will_final: Union[Callable[[Any], float], Mapping, Sequence[float], float, None],
    last_action: Any,
    blocked: Any = None,
) -> Optional[Any]:
    """循环触发后，从候选池里挑一个“换招”目标。

    选择规则（严格按顺序）：
        1. 动作身份等于 ``last_action`` 的候选淘汰；
        2. 动作身份在 ``blocked`` 里的候选淘汰；
        3. 剩下的候选里取 ``will_final`` 最高者；
        4. 分数并列时保留输入顺序靠前者（稳定、可复现）；
        5. 没有合格候选（或候选都没有分数）返回 ``None``。

    动作身份取候选的 ``action`` / ``act`` / ``kind`` / ``name`` / ``id``
    第一个非空值；候选本身是字符串时就用该字符串。因此
    ``{"kind": "look"}``、``{"action": "forward"}`` 和带 ``.kind`` 的
    对象都能正常比较。

    ``will_final`` 的可用写法：
        - callable：``will_final(candidate) -> float``；
        - Mapping：先按候选对象、再按动作名、最后按输入下标取分；
        - 与 candidates 对齐的 list/tuple；
        - None：读候选自带的 ``will_final`` / ``final`` 字段。
    缺少可比较分数的候选不参与（不会用 0 顶替）。

    ``last_action`` 可以是单个动作名，也可以是“最近动作”序列；命中其中
    任一动作都淘汰。``blocked`` 可以是 None、单个动作名、动作名集合、
    动作→计数映射或含 ``action`` 的日志记录列表。``blocked`` 为 bool 时
    无法知道具体动作，按 None 处理。

    纯函数：只返回候选项本身（原对象，不复制、不改写），runner 可以直接
    把返回值当下一动作候选；返回 None 时调用方应保留原决策或走 idle。

    >>> cands = [{"action": "look", "will_final": 0.2},
    ...          {"action": "forward", "will_final": 0.9}]
    >>> pick_replan(cands, None, last_action="look")
    {'action': 'forward', 'will_final': 0.9}
    """
    if candidates is None:
        return None
    try:
        items = list(candidates)
    except TypeError:
        return None

    last = _as_action_set(last_action)
    blocked_set = _as_action_set(blocked)

    best: Optional[Any] = None
    best_score: Optional[float] = None

    for index, candidate in enumerate(items):
        if candidate is None:
            continue
        action = _action_of(candidate)
        # 动作身份未知（空字符串）时不做排除，避免误杀无 kind 的候选。
        if action and (action in last or action in blocked_set):
            continue
        score = _score_candidate(candidate, will_final, index)
        if score is None:
            continue
        # 严格大于：并列时先出现的候选保持，结果稳定。
        if best is None or best_score is None or score > best_score:
            best = candidate
            best_score = score

    return best


# ---------------------------------------------------------------------------
# 内联自测：3 组，覆盖成功路径、边界和“没有合格候选”的返回。
# 只在本文件直接运行时执行，import 不产生输出。
# ---------------------------------------------------------------------------
def _test_detect_cycle() -> None:
    """自测 1：周期 2 / 周期 3 / 无环 / window 边界 / 原地重复。"""
    assert detect_cycle([]) == {"cycle": False, "cells": [], "period": 0}
    assert detect_cycle(["A", "B", "C", "D"]) == {
        "cycle": False,
        "cells": [],
        "period": 0,
    }

    p2 = detect_cycle(["A", "B", "A"])
    assert p2 == {"cycle": True, "cells": ["A", "B", "A"], "period": 2}

    p3 = detect_cycle(["A", "B", "C", "A"])
    assert p3 == {"cycle": True, "cells": ["A", "B", "C", "A"], "period": 3}

    # 已经走出的旧环不触发：末尾是 D，A→B→A 不算“刚刚闭合”。
    assert detect_cycle(["A", "B", "A", "D"])["cycle"] is False
    # 原地连续重复不是 A→B→A。
    assert detect_cycle(["A", "A", "A", "A"])["cycle"] is False
    # window 小于 4 时看不到周期 3；放到 4 就能看到。
    assert detect_cycle([0, 1, 2, 0], window=3)["cycle"] is False
    assert detect_cycle([0, 1, 2, 0], window=4)["period"] == 3
    # 位置是 tuple 也能比较。
    assert detect_cycle([(0, 0), (1, 0), (0, 0)])["period"] == 2
    # 输入不被就地修改。
    source = [0, 1, 0]
    detect_cycle(source)
    assert source == [0, 1, 0]
    print("[1/3] detect_cycle: period2/period3/no-cycle/window/immutability OK")


def _test_stale_look() -> None:
    """自测 2：新信息 0 分 / 递增轻扣 / 超过 max_repeat 才 forbid。"""
    signature = {"cell": 1, "food": 0}
    fresh = stale_look(signature, {"cell": 2, "food": 0}, repeat_count=5)
    assert fresh == {"penalty": 0.0, "forbid": False}

    unknown = stale_look(None, None, repeat_count=9)
    assert unknown == {"penalty": 0.0, "forbid": False}

    first = stale_look(dict(signature), dict(signature), repeat_count=0)
    second = stale_look(signature, signature, repeat_count=1)
    third = stale_look(signature, signature, repeat_count=2)
    assert first == {"penalty": 0.05, "forbid": False}
    assert second == {"penalty": 0.1, "forbid": False}
    assert third == {"penalty": 0.15, "forbid": True}
    # 继续重复：扣分封顶，不会无限加重；仍然禁止。
    capped = stale_look(signature, signature, repeat_count=99)
    assert capped == {"penalty": 0.15, "forbid": True}
    # max_repeat=0：第一次未变就禁止。
    assert stale_look(signature, signature, 0, max_repeat=0) == {
        "penalty": 0.05,
        "forbid": True,
    }
    # 负数 repeat_count 归零，不出现负扣分。
    assert stale_look(signature, signature, repeat_count=-3)["penalty"] == 0.05
    print("[2/3] stale_look: fresh=0 / 0.05->0.10->forbid / cap / max_repeat=0 OK")


def _test_pick_replan() -> None:
    """自测 3：排除 last_action/blocked，取最高 will_final，并列稳定，空则 None。"""
    from types import SimpleNamespace

    cands = [
        {"action": "look", "will_final": 0.2},
        {"action": "forward", "will_final": 0.9},
        {"action": "back", "will_final": 0.7},
    ]
    scores = {"look": 0.2, "forward": 0.9, "back": 0.7}

    # 去掉 last_action=look、blocked=back，剩下 forward 最高。
    assert pick_replan(cands, scores, "look", {"back"}) is cands[1]
    # blocked 用“日志记录列表”写法也识别得出来。
    assert pick_replan(cands, scores, None, [{"action": "forward"}]) is cands[2]
    # 没有分数映射时读候选自带 will_final；last_action 排除 forward 后选 back。
    assert pick_replan(cands, None, "forward") is cands[2]
    # 全部被排除 → None。
    assert pick_replan(cands, scores, None, {"look", "forward", "back"}) is None
    # 只剩 look 但 look 分数低于其它（已排除）→ 仍应选 look；这里全排除只剩它。
    assert pick_replan(cands, scores, "forward", {"back"}) is cands[0]
    # 并列时取输入顺序靠前者。
    a, b = {"action": "a"}, {"action": "b"}
    assert pick_replan([a, b], {"a": 1.0, "b": 1.0}, None) is a
    # 与 candidates 对齐的序列分值写法。
    assert pick_replan([a, b], [0.4, 0.8], None) is b
    # 缺分数、或只剩被排除项 → None。
    assert pick_replan([{"kind": "x"}], None, None) is None
    assert pick_replan([a], {"a": 1.0}, "a") is None
    # 对象候选：按 .kind 排除、按 .will_final 打分。
    look = SimpleNamespace(kind="look", will_final=0.3)
    forward = SimpleNamespace(kind="forward", will_final=0.6)
    assert pick_replan([look, forward], None, "look") is forward
    # last_action 可以是“最近动作”序列。
    assert pick_replan(cands, scores, ("look", "forward"), {"back"}) is None
    print("[3/3] pick_replan: exclude/last-action/blocked/highest/tie/none OK")


def _self_test() -> None:
    """依次跑 3 组内联自测；全部通过时打印一行总结。"""
    print("loop_guard self-test")
    _test_detect_cycle()
    _test_stale_look()
    _test_pick_replan()
    print("all 3 self-tests passed")


if __name__ == "__main__":
    _self_test()
