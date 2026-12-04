# her2/tropism.py
"""趋性：可见食物对邻近 go 的正/负拉力。"""
def value_of(mem, cell):
    # 用她的账本；没吃过就返回 None
    e = mem.expected(cell)
    if e.get("n", 0) == 0:
        v = mem.global_value()
        return None if v == 0.0 else v
    return max(-1.0, min(1.0, 2.0 * e["energy"] - 0.3 * e["stretch"]
                         + 0.5 * e.get("valence", 0.0) - 0.4 * e.get("pain", 0.0)))


def apply_tropism(scores, o, mem, enabled=True):
    if not enabled:
        return scores
    gv = o.get("global_view") or []
    targets = [c["cell"] for c in gv if c.get("food")]
    if not targets:
        return scores
    x, y = int(o.get("x", 0)), int(o.get("y", 0))
    for s in scores:
        act = s["candidate"]
        if not act.startswith("go_"):
            continue
        dx, dy = {"go_north":(0,-1),"go_south":(0,1),"go_west":(-1,0),"go_east":(1,0)}[act]
        nx, ny = x+dx, y+dy
        if not (0 <= nx < 3 and 0 <= ny < 3):
            continue
        nt = ny*3+nx
        gain = 0.0
        for t in targets:
            if t == nt:
                continue
            tx, ty = t % 3, t // 3
            old = abs(x-tx)+abs(y-ty)
            new = abs(nx-tx)+abs(ny-ty)
            v = value_of(mem, t)
            if v is None:
                continue
            gain += v * (old - new) / max(1.0, old)
        s["final"] = round(float(s["final"]) + 0.45*gain, 3)
        s.setdefault("terms", {})["tropism"] = round(0.45*gain, 3)
    return scores
