# her2/curiosity.py
"""纯函数式好奇票：未知程度 x 安全 x (1-饥饿) x (1-熟悉度)。

不读 env 真值、不读 LLM think、不持有全局状态；所有信号由调用方传入。
本模块只产出可解释的 bonus 与 terms，是否采用、权重多少由 runner 决定。

公式（所有因子均裁剪到 [0, 1]）：
    age         = max(0, tick - visited_at[target])
    unknown     = 1.0                                 若从未访问
                = 1 - exp(-age / unknown_tau)         若访问过（越久越"未知"）
    familiarity = 0.0                                 若从未访问
                = exp(-age / familiarity_tau)         若访问过（越新越"熟悉"）
    safety      = (1 - aversion) * (1 - danger)
    bonus       = max_bonus * unknown * safety * (1 - hunger) * (1 - familiarity)

否决（bonus = 0.0，terms["veto"] 记录原因）：
    * aversion >= 0.5       已知危险（TasteMemory 厌恶）
    * is_food_table         目标格是食物桌（true/fake，不可进入）
    * smell > 0.0           目标格有食物气味（避免抢食物梯度）

>>> round(curiosity_bonus(4, visited_at={}, tick=0, aversion=0.0,
...                       is_food_table=False)["bonus"], 3)
0.8
>>> curiosity_bonus(4, visited_at={4: 0}, tick=1, aversion=0.0,
...                 is_food_table=False)["bonus"] < 0.01
True
>>> curiosity_bonus(4, visited_at={4: 0}, tick=40, aversion=0.0,
...                 is_food_table=False)["bonus"] > 0.5
True
>>> curiosity_bonus(4, visited_at={}, tick=0, aversion=0.5,
...                 is_food_table=False)["bonus"]
0.0
>>> curiosity_bonus(1, visited_at={}, tick=0, aversion=0.0,
...                 is_food_table=True)["bonus"]
0.0
>>> curiosity_bonus(1, visited_at={}, tick=0, aversion=0.0,
...                 is_food_table=False, smell=0.5)["bonus"]
0.0
"""

from math import exp

UNKNOWN_TAU = 12.0      # 访问后"重新变未知"的 tick 尺度
FAMILIARITY_TAU = 6.0   # 访问后记忆"变陌生"的 tick 尺度
AVERSION_VETO = 0.5     # 已知危险阈值


def _unit(x):
    """把数值裁剪到 [0, 1]；None 视为 0。"""
    try:
        v = float(x)
    except (TypeError, ValueError):
        v = 0.0
    if v != v:  # NaN
        return 0.0
    return 0.0 if v < 0.0 else (1.0 if v > 1.0 else v)


def _tau(x, name):
    v = float(x)
    if v != v or v <= 0.0:
        raise ValueError("%s must be a positive number" % name)
    return v


def curiosity_bonus(target, *, visited_at, tick, aversion, is_food_table,
                    smell=0.0, hunger=0.0, danger=0.0, max_bonus=0.8,
                    unknown_tau=UNKNOWN_TAU, familiarity_tau=FAMILIARITY_TAU):
    """计算目标格的探索 bonus，返回 {"bonus": float, "terms": {...}}。

    target        : 目标格编号（3x3 环境为 0..8），只作为 visited_at 的键。
    visited_at    : {cell: 最近一次访问的 tick}，不会被修改；None 视为空。
    tick          : 当前 tick。
    aversion      : TasteMemory 的厌恶值，>= 0.5 视为已知危险并否决。
    is_food_table : 目标格是否为食物桌（true/fake，不可进入）。
    smell         : 目标格的食物气味强度，> 0 即否决。
    hunger        : 当前饥饿度（0..1），越饿越不想探索。
    danger        : 外部给出的额外危险（0..1），只乘进 safety。
    max_bonus     : bonus 上限，默认 0.8。
    unknown_tau / familiarity_tau : 两个时间尺度，调用方可覆盖。

    terms 至少含 unknown / safety / hunger / familiarity，另给 recency
    (= 1 - familiarity)、appetite (= 1 - hunger)、aversion、danger、smell、
    age、veto，便于日志归因。纯函数：不修改入参、无副作用。
    """
    tick = float(tick)
    limit = float(max_bonus)
    if limit != limit or limit < 0.0:
        raise ValueError("max_bonus must be a non-negative number")
    unknown_tau = _tau(unknown_tau, "unknown_tau")
    familiarity_tau = _tau(familiarity_tau, "familiarity_tau")

    av = _unit(aversion)
    smell = _unit(smell)
    hunger = _unit(hunger)
    danger = _unit(danger)

    if visited_at is None:
        visited_at = {}
    age = None
    if target in visited_at:
        try:
            last = float(visited_at[target])
        except (TypeError, ValueError):
            last = None
        if last is not None and last == last:
            age = tick - last
            if age < 0.0:
                age = 0.0

    if age is None:
        unknown = 1.0
        familiarity = 0.0
    else:
        unknown = 1.0 - exp(-age / unknown_tau)
        familiarity = exp(-age / familiarity_tau)

    recency = 1.0 - familiarity
    appetite = 1.0 - hunger
    safety = (1.0 - av) * (1.0 - danger)

    if av >= AVERSION_VETO:
        veto = "known_danger"
    elif is_food_table:
        veto = "food_table"
    elif smell > 0.0:
        veto = "food_smell"
    else:
        veto = None

    if veto is not None:
        bonus = 0.0
    else:
        bonus = limit * unknown * safety * appetite * recency
        if bonus < 0.0:
            bonus = 0.0
        elif bonus > limit:
            bonus = limit

    terms = {
        "unknown": round(unknown, 6),
        "safety": round(safety, 6),
        "hunger": round(hunger, 6),
        "familiarity": round(familiarity, 6),
        "recency": round(recency, 6),
        "appetite": round(appetite, 6),
        "aversion": round(av, 6),
        "danger": round(danger, 6),
        "smell": round(smell, 6),
        "age": None if age is None else round(age, 6),
        "veto": veto,
    }
    return {"bonus": round(bonus, 6), "terms": terms}


if __name__ == "__main__":
    import doctest
    doctest.testmod()
    print("curiosity_bonus ok")
