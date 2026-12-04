# her2/grid3_bridge.py
"""Grid3Env 世界桥：observation -> event/body；act -> env.step。"""
import json
from typing import Any, Dict


class Grid3Bridge:
    def __init__(self, env, workspace=None, notebook=None, predictor=None, recall=None, values=None, voice=None, agenda=None, ideas=None, gate=None):
        self.env = env
        self.agenda = agenda
        self.ideas = ideas
        self.workspace = workspace
        self.notebook = notebook
        self.predictor = predictor
        self.values = values
        self.voice = voice
        self.recall = recall
        self.chain = recall.chain if recall is not None else None
        self.gate = gate
        self.last_state = None
        self.prev_energy = None
        self.last_feedback = None
        self.last_prediction_error = 0.0

    def observe(self):
        o = self.env.observation()
        body = {"Energy": float(o.get("energy", 0.7)),
                "Safety": 0.7, "Connection": 0.5,
                "hunger": float(o.get("hunger", 0.0)),
                "fullness": float(o.get("fullness", 0.0)),
                "pain": float(o.get("pain", 0.0)),
                "dopamine": float(o.get("dopamine", 0.0)),
                "want_next": float(o.get("want_next", 0.0)),
                "prediction_error": self.last_prediction_error,
                "dying": bool(o.get("dying", False)),
                "dying_ticks": int(o.get("dying_ticks", 0))}
        if self.workspace is not None:
            self.workspace._last = None
            hist = None if self.prev_energy is None else {"prev_energy": self.prev_energy}
            self.last_state = self.workspace.fuse(o, body, prediction_error=self.last_prediction_error, history=hist)
            self.workspace._last = self.last_state
            self.prev_energy = float(o.get("energy", 0.0))
            event = {"tick": o.get("tick"), "kind": "world", "content": o,
                     "felt": self.workspace.to_llm(self.last_state),
                     "state": self.workspace.to_memory(self.last_state),
                     "body_state": self.last_state}
        else:
            event = {"tick": o.get("tick"), "kind": "world", "content": o,
                     "valence": 0.0,
                     "embedding": [float(o.get("energy", 0.0)),
                                   float(o.get("food_here", 0)),
                                   float(o.get("has_armor", 0)),
                                   float(o.get("dopamine", 0.0))]}
        return o, event, body

    def _gate_line(self, o):
        if self.gate is None:
            return ""
        from .salience import Body
        b = Body(energy=float(o.get("energy",0.7)), fullness=float(o.get("fullness",0.0)),
                 pain=float(o.get("pain",0.0)), arousal=float(o.get("dopamine",0.0)),
                 threat=min(1.0, float(o.get("trap_hits",0))*0.3 + float(o.get("pain",0.0))),
                 hunger=float(o.get("hunger",0.0)),
                 fear=float(o.get("fear",0.0)), frustration=float(o.get("frustration",0.0)),
                 stress=float(o.get("stress",0.0)), disgust=float(o.get("disgust",0.0)))
        vals = {"smell":o.get("smell",0.0), "pain":o.get("pain",0.0),
                "vision":int(bool(o.get("food_here")) or any(o.get("food_"+d) for d in ("north","south","west","east"))),
                "energy":o.get("energy",0.0), "threat":b.threat,
                "taste":o.get("last_taste") or 0.0}
        return "感知音量：" + self.gate.render(b, vals)

    def prompt(self, o: Dict[str, Any]) -> str:
        gl = self._gate_line(o)
        if self.workspace is None or self.last_state is None:
            return ("世界：" + json.dumps(o, ensure_ascii=False)
                    + (("\n"+gl) if gl else "")
                    + "\n选择一个动作；优先使用 available。不要解释。")
        rules = ("规则：有食物、陷阱、护甲；食物不一定顶饿；"
                 "护甲能挡一次陷阱；陷阱会伤你；位置不告诉你。"
                 "能量会耗尽；必须尽快找到顶饿的食物，否则会死。不要一直 look。")
        perception = ("感知：你在 cell %s；气味=%s 气味型=%s；食物 here=%s north=%s south=%s west=%s east=%s；护甲=%s"
                      % (o.get("cell"), o.get("smell"), o.get("smell_note"), o.get("food_here"), o.get("food_north"), o.get("food_south"),
                         o.get("food_west"), o.get("food_east"), o.get("has_armor")))
        grid = ("0 1 2\n3 4 5\n6 7 8\n你现在在 cell %s" % o.get("cell"))
        perception += "\n地图：\n" + grid
        if gl: perception += "\n" + gl
        gv = o.get("global_view")
        if gv:
            perception += "\n全局视野：" + " ".join(
                "%s%s%s%s" % (c["cell"], "食" if c["food"] else "-",
                              "陷" if c["trap"] else "-", "甲" if c["armor"] else "-") for c in gv)
        notes = ""
        if self.notebook is not None and self.notebook.recent():
            notes = "\n我的笔记：" + " | ".join(self.notebook.recent(5))
        if self.notebook is not None and self.notebook.full():
            notes += "\n笔记本已写满 10 行，写不下新东西了；走一格可擦一条（erase 1-10）。"
        elif self.notebook is not None:
            notes += "\nnote 不耗时间；走一格获得一次 erase（1-10）。"
        feedback = ""
        if self.last_feedback is not None:
            feedback = ("\n上一拍：动作=%s，结果=%s，能量变化=%+.2f"
                        % (self.last_feedback["action"], self.last_feedback["result"],
                           self.last_feedback["energy_delta"]))
        recall = ""
        if self.recall is not None and int(o.get("food_here", 0)):
            rf = self.recall.recall("cell:%s fake_food" % o.get("cell"), state=self.last_state)
            rt = self.recall.recall("cell:%s true_food" % o.get("cell"), state=self.last_state)
            if rt.status == "remembered" and rt.hits:
                self.workspace.replay_memory(rt.hits[0])
                recall = "\n回忆：这里吃过真食物，胃里好像暖了一点（不是真吃）。"
            elif rf.status == "remembered" and rf.hits:
                recall = "\n回忆：这里以前吃过，结果是：" + rf.hits[0].summary
            elif rf.status == "forgotten" and rt.status == "forgotten":
                recall = "\n回忆：想不起来这个格子吃过什么。"
        felt = self.workspace.to_llm(self.last_state)
        if self.voice is not None:
            frags = []
            if self.last_feedback is not None:
                frags.append("上一拍 %s，结果 %s" % (self.last_feedback["action"], self.last_feedback["result"]))
            felt = self.voice.describe(self.last_state, frags)
        dying = ""
        if o.get("dying"):
            dying = "\n你现在动不了，身体在疼，只能等。不要选移动。"
        goals = ""
        if self.agenda is not None and self.agenda.hot():
            goals = "\n未完成目标：" + " | ".join(g.title for g in self.agenda.hot(3))
        death = ""
        if self.recall is not None:
            r = self.recall.recall("death", state=self.last_state)
            if r.status == "remembered" and r.hits:
                death = "\n记忆：你上次死过：" + r.hits[0].summary
        ideas = ""
        if self.ideas is not None:
            promoted = [i.text for i in self.ideas.ideas if i.status == "promoted"]
            if promoted:
                ideas = "\n灵感：" + " | ".join(promoted[-3:])
        return (rules + "\n身体感觉：" + felt
                + "\n" + perception + notes + feedback + recall + goals + death + ideas + dying
                + "\n可用动作：" + ", ".join(o.get("available", []))
                + "\n可用 note 字段写一句笔记；只输出一个动作。")

    def risk_of(self, candidate) -> float:
        cell = int(getattr(self.env, "pos", 0))
        action = str(getattr(candidate, "content", candidate)).lower()
        delta = {"go_north": (0,-1), "go_south": (0,1), "go_west": (-1,0), "go_east": (1,0)}
        if action in delta:
            x,y = cell % 3, cell // 3
            dx,dy = delta[action]
            nx,ny = x+dx,y+dy
            if 0 <= nx < 3 and 0 <= ny < 3:
                target = ny*3+nx
                if self.chain is not None and target in self.chain.danger_cells():
                    return 1.0
        if action == "eat" and self.chain is not None:
            if cell in self.chain.danger_cells():
                return 0.5
            if cell in self.chain.fake_cells():
                return 1.0
        return 0.0

    def act(self, name: str):
        if not getattr(self.env, "alive", True):
            return {"dead": True, "success": False, "result": "dead",
                    "requested": str(name)}
        before = self.env.observation()
        expected = None
        if self.predictor is not None:
            expected = self.predictor.predict(before, str(name))
        before_energy = float(getattr(self.env, "energy", 0.0))
        rec = self.env.step(json.dumps({"say": "", "act_suggest": str(name)}, ensure_ascii=False))
        result = str(rec.get("result", ""))
        self.last_feedback = {"action": str(name), "result": result,
                              "energy_delta": float(rec.get("energy", 0.0)) - before_energy}
        if self.predictor is not None and expected is not None:
            actual = self.env.observation()
            self.last_prediction_error = self.predictor.error(expected, actual)["prediction_error"]
            self.last_feedback["prediction_error"] = self.last_prediction_error
            self.last_feedback["expected_reward"] = expected.get("expected_reward", 0.0)
        if self.values is not None:
            cell = before.get("cell")
            reward = float(rec.get("energy", 0.0)) - before_energy
            if result == "true_food": reward += 0.20
            elif result == "ate" and float(rec.get("energy", 0.0)) <= before_energy: reward -= 0.10
            elif "trap" in result: reward -= 0.20
            # 痛直接进价值，不经过语言
            reward -= 0.5 * float(rec.get("pain", 0.0))
            self.values.update(cell, str(name), reward)
        if self.notebook is not None and str(result).startswith("go_"):
            self.notebook.grant_erase(1)
        if self.chain is not None and result == "dying" and not getattr(self.env, "alive", True):
            self.chain.append(title="death cell %s" % before.get("cell"),
                              summary="死在 cell %s，陷阱 %s" % (before.get("cell"), before.get("last_trap_cell")),
                              keywords=["death", "cell:%s" % before.get("cell"), "trap"],
                              raw_refs=["tick:%s" % rec.get("tick")],
                              body_state=self.workspace.to_memory(self.last_state) if self.last_state else {},
                              valence=-1.0, weight=1.0, retrieval_priority=2.0)
        if self.chain is not None and result in ("ate", "true_food"):
            cell = before.get("cell")
            positive = (result == "true_food")
            self.chain.append(title="cell %s ate" % cell,
                              summary="cell %s 吃了，结果 %s；level %s" % (cell, result, rec.get("level")),
                              keywords=["cell:%s" % cell, result, "eat", "level:%s" % rec.get("level")],
                              raw_refs=["tick:%s" % rec.get("tick")],
                              body_state=self.workspace.to_memory(self.last_state) if self.last_state else {},
                              valence=1.0 if positive else -1.0,
                              weight=1.2 if positive else 0.5,
                              retrieval_priority=2.0 if positive else 1.0)
        rejected = result == "idle" and str(name) != "idle"
        return {"tick": rec.get("tick"), "requested": str(name),
                "executed": rec.get("act"), "rejected": rejected,
                "success": not rejected,
                "result": result, "energy": rec.get("energy"),
                "cell": rec.get("cell"), "level": rec.get("level"),
                "has_armor": rec.get("has_armor"), "pain": rec.get("pain")}
