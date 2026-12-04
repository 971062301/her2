# her2/salience.py
"""增益门控：身体状态调各通道音量，不做真假判断。"""
from dataclasses import dataclass
from typing import Dict, Any


@dataclass
class Body:
    energy: float = 0.7
    fullness: float = 0.4
    pain: float = 0.0
    arousal: float = 0.0
    threat: float = 0.0
    hunger: float = 0.0
    fear: float = 0.0
    frustration: float = 0.0
    stress: float = 0.0
    disgust: float = 0.0


class SalienceGate:
    def __init__(self):
        self.base = {"smell": 1.0, "pain": 1.0, "vision": 1.0,
                     "memory": 1.0, "energy": 1.0, "threat": 1.0, "taste": 1.0}

    def gain(self, channel: str, b: Body) -> float:
        g = self.base.get(channel, 1.0)
        if channel == "pain":
            g *= max(0.15, 1.0 - 0.65 * b.arousal - 0.25 * b.fear - 0.15 * b.stress)
        elif channel == "smell":
            g *= 1.0 + 1.2 * max(0.0, 1.0 - b.fullness) + 0.8 * b.hunger
        elif channel in ("threat", "vision"):
            g *= 1.0 + 0.8 * b.threat + 0.3 * b.arousal + 1.2 * b.fear + 0.5 * b.stress
        elif channel == "memory":
            g *= 1.0 + 0.4 * b.threat + 0.2 * b.pain + 0.6 * b.fear + 0.5 * b.frustration
        elif channel == "energy":
            g *= 1.0 + 0.5 * b.hunger
        elif channel == "taste":
            g *= max(0.2, 1.0 + 1.5 * b.disgust - 0.8 * b.hunger)
        return round(g, 2)

    def gains(self, b: Body) -> Dict[str, float]:
        return {c: self.gain(c, b) for c in self.base}

    def render(self, b: Body, values: Dict[str, Any]) -> str:
        lines = []
        for c, v in values.items():
            g = self.gain(c, b)
            lines.append("%s=%s(音量%.2f)" % (c, v, g))
        return "；".join(lines)

    def query(self, channel: str, b: Body, values: Dict[str, Any]):
        if channel not in values:
            return None
        return {"value": values[channel], "gain": self.gain(channel, b)}
