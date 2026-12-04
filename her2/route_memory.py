# her2/route_memory.py
"""路线账本：腿记录 (from, action) -> to；当前格触发被动回忆。"""
class RouteMemory:
    def __init__(self):
        self.edges = {}
        self.preferred = {}
        self.weak = {}

    def observe(self, frm, act, to, net_progress=0.0, energy_cost=0.0):
        k = (int(frm), str(act))
        r = self.edges.setdefault(k, {"to": int(to), "n": 0, "sum_net": 0.0, "sum_cost": 0.0})
        r["to"] = int(to)
        r["n"] += 1
        r["sum_net"] += float(net_progress)
        r["sum_cost"] += abs(float(energy_cost))

    def finalize_success(self, steps):
        # steps: [(cell, action), ...] along a successful episode
        for cell, act in steps:
            key=(int(cell),str(act))
            self.preferred[key]=self.preferred.get(key,0)+1

    def finalize_failure(self, safe_steps):
        # 失败局：只回写死前最后一段无事故路径，弱票
        for cell, act in safe_steps:
            key=(int(cell),str(act))
            self.weak[key]=self.weak.get(key,0)+1

    def preferred_bonus(self, cell, act):
        k=(int(cell),str(act))
        return min(1.0, 0.35*self.preferred.get(k,0) + 0.12*self.weak.get(k,0))

    def activate(self, cell, k=3):
        rows = [((f, a), r) for (f, a), r in self.edges.items() if f == int(cell)]
        rows.sort(key=lambda x: -x[1]["n"])
        out = []
        for (f, a), r in rows[:k]:
            n = max(1, r["n"])
            net = r["sum_net"] / n
            cost = r["sum_cost"] / n
            outlook = max(-1.0, min(1.0, net - 0.5*cost))
            out.append({"from": f, "act": a, "to": r["to"], "n": r["n"],
                        "net": round(net, 2), "outlook": round(outlook, 2)})
        return out


def apply_route(scores, cell, routes, w=0.45, aversion=None):
    hints = {h["act"]: h for h in routes.activate(cell)}
    for s in scores:
        a = s["candidate"]
        bonus = routes.preferred_bonus(cell, a)
        if a in hints:
            target = hints[a]["to"]
            av = float((aversion or {}).get(target, 0.0))
            discount = max(0.0, 1.0 - av)
            add = w*hints[a]["outlook"]*discount + bonus*discount
        else:
            add = bonus
        if add:
            s["final"] = round(float(s["final"]) + add, 3)
            s.setdefault("terms", {})["route"] = round(add, 3)
    return scores
