# her2/taste_memory.py
"""按 (cell, taste) 记预期：味道不等于营养，记忆键不含 fake。"""
class TasteMemory:
    def __init__(self):
        self.version = 0
        self.table = {}
        self.retched = {}
        self.pained = {}
        self.safe = {}
        self.scale = {}

    def key(self, cell, taste, smell=None):
        return (int(cell), str(taste or "unknown"), str(smell or ""))

    def observe(self, cell, taste, energy_delta, stretch, smell=None, valence=None, pain=None):
        k = self.key(cell, taste, smell)
        r = self.table.setdefault(k, {"n": 0, "energy": 0.0, "stretch": 0.0,
                                      "valence": 0.0, "pain": 0.0})
        self.version += 1
        r["n"] += 1
        r["energy"] += float(energy_delta)
        r["stretch"] += float(stretch)
        r["valence"] += float(valence or 0.0)
        r["pain"] += float(pain or 0.0)

    def describe(self, cell, smell=None):
        key = None
        if smell is not None:
            for k in self.table:
                if k[0] == int(cell) and k[2] == str(smell):
                    key = k; break
        if key is None:
            cand = [k for k in self.table if k[0] == int(cell)]
            key = cand[0] if cand else None
        if key is None:
            text = "没有关于这格的记忆"
        else:
            r = self.table[key]
            n = r["n"]
            text = ("在这格吃过 %d 次，味道=%s；平均胃胀=%.2f；平均能量变化=%+.2f"
                    % (n, key[1], r["stretch"]/n, r["energy"]/n))
            if r["valence"]/n < -0.1:
                text += "；厌恶=%.2f" % (-r["valence"]/n)
        if int(cell) in self.retched:
            text += "；在这里干呕过 %d 次" % self.retched[int(cell)]
        if int(cell) in self.pained:
            text += "；在这里痛过 %d 次" % self.pained[int(cell)]
        return text

    def on_retch(self, cell):
        c=int(cell); self.retched[c]=self.retched.get(c,0)+1
        self.version += 1

    def on_pain(self, cell):
        c=int(cell); self.pained[c]=self.pained.get(c,0)+1
        self.version += 1

    def on_safe(self, cell):
        c=int(cell); self.safe[c]=self.safe.get(c,0)+1
        if self.safe[c] % 3 == 0:
            self.scale[c]=self.scale.get(c,1.0)*0.75
            if c in self.retched: self.retched[c]*=0.75
            if c in self.pained: self.pained[c]*=0.75

    def place_aversion(self, cell):
        c=int(cell)
        raw = 0.25*self.retched.get(c,0) + 0.35*self.pained.get(c,0)
        return min(1.0, raw * self.scale.get(c,1.0))

    def aversion_map(self):
        # 票面厌恶源 = place_aversion 与 expected_disgust 取强
        # 覆盖 retch / pain / 负 valence 的 ate 型假食物
        cells=set(self.retched)|set(self.pained)|{k[0] for k in self.table}
        return {c:max(self.place_aversion(c),self.expected_disgust(c)) for c in cells}

    def global_value(self):
        vals=list(self.table.values())
        if not vals:
            return 0.0
        e=sum(v["energy"]/v["n"] for v in vals if v["n"])/max(1,len(vals))
        s=sum(v["stretch"]/v["n"] for v in vals if v["n"])/max(1,len(vals))
        return max(-1.0,min(1.0,2.0*e+0.3*s))

    def expected(self, cell, taste=None, smell=None):
        if taste is not None:
            r = self.table.get(self.key(cell, taste, smell))
            if r and r["n"]:
                return {"energy": r["energy"]/r["n"], "stretch": r["stretch"]/r["n"],
                        "valence": r["valence"]/r["n"], "pain": r["pain"]/r["n"], "n": r["n"]}
        vals = [r for k, r in self.table.items() if k[0] == int(cell) and r["n"]]
        if not vals:
            return {"energy": 0.0, "stretch": 0.0, "n": 0}
        return {"energy": sum(v["energy"]/v["n"] for v in vals)/len(vals),
                "stretch": sum(v["stretch"]/v["n"] for v in vals)/len(vals),
                "valence": sum(v["valence"]/v["n"] for v in vals)/len(vals),
                "pain": sum(v["pain"]/v["n"] for v in vals)/len(vals),
                "n": sum(v["n"] for v in vals)}

    def value_debug(self, cell):
        e = self.expected(cell)
        n = e.get("n", 0)
        if n == 0:
            return {"n": 0, "value": None}
        energy = e["energy"] / n; stretch = e["stretch"] / n
        valence = e.get("valence", 0.0); pain = e.get("pain", 0.0)
        value = 2.0*energy - 0.3*stretch + 0.5*valence - 0.4*pain
        return {"n": n, "energy": round(energy, 3), "stretch": round(stretch, 3),
                "valence": round(valence, 3), "pain": round(pain, 3),
                "value": round(max(-1.0, min(1.0, value)), 3)}

    def expected_disgust(self, cell, taste=None, smell=None):
        e = self.expected(cell, taste, smell)
        if e["n"] == 0:
            return 0.0
        raw = max(0.0, min(1.0, 1.0 - max(0.0, e["energy"]) / 0.15))
        return raw * self.scale.get(int(cell),1.0)
