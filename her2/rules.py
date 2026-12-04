# her2/rules.py
"""她自己的规则：从情节里提出，带置信度，可被结果修正。"""
import json, re
from dataclasses import dataclass, field, asdict


@dataclass
class Rule:
    text: str
    cue: str = ""
    prediction: str = ""
    confidence: float = 0.5
    evidence: int = 0
    contradictions: int = 0


class RuleMemory:
    def __init__(self):
        self.rules = []

    def add(self, text, cue="", prediction="", confidence=0.5):
        r = Rule(str(text), str(cue), str(prediction), min(0.70, float(confidence)))
        self.rules.append(r)
        return r

    def retrieve(self, cue_text):
        c = str(cue_text).lower()
        out = []
        for r in self.rules:
            key = (r.cue + " " + r.text).lower()
            parts = set()
            for run in re.findall(r"[\u4e00-\u9fff]+", key):
                for n in (1, 2, 3):
                    for i in range(0, len(run)-n+1):
                        parts.add(run[i:i+n])
            if any(k in c for k in parts):
                out.append(r)
        return sorted(out, key=lambda r: -r.confidence)[:3]

    def verify(self, rule, actual):
        a = str(actual)
        ok = (rule.prediction and rule.prediction in a)
        if ok:
            rule.evidence += 1; rule.confidence = min(0.99, rule.confidence + 0.1)
        else:
            rule.contradictions += 1; rule.confidence = max(0.05, rule.confidence - 0.1)
        return ok


def extract_rules(episode_texts, chat):
    prompt = ("以下是你自己的经历。请从中提出 1-3 条你自己的规则，允许错。\n"
              "只输出 JSON 数组：[{\"rule\":\"...\",\"cue\":\"...\",\"prediction\":\"...\",\"confidence\":0.5}]\n"
              + "\n".join(episode_texts))
    raw = chat([{"role":"system","content":"你在从自己的经历里总结规律。"},
                {"role":"user","content":prompt}])
    try:
        s = raw[raw.find("["):raw.rfind("]")+1]
        data = json.loads(s)
        return [{"rule":str(x.get("rule","")),"cue":str(x.get("cue","")),
                 "prediction":str(x.get("prediction","")),
                 "confidence":float(x.get("confidence",0.5))} for x in data]
    except Exception:
        return []
