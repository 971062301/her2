# her2/episode.py
"""情节记忆：只存事件 + 她自己的身体快照，不写评价词。"""
import json, os
from dataclasses import dataclass, asdict


@dataclass
class Episode:
    tick: int
    cell: int
    event: str
    taste: str = ""
    smell: str = ""
    disgust: float = 0.0
    stretch: float = 0.0
    energy_delta: float = 0.0
    pain: float = 0.0
    retch: int = 0


class EpisodeLog:
    def __init__(self, path="her2/episodes.jsonl"):
        self.path = path
        self.items = []
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                for line in f:
                    line=line.strip()
                    if line:
                        self.items.append(Episode(**json.loads(line)))

    def append(self, ep: Episode):
        self.items.append(ep)
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(asdict(ep), ensure_ascii=False) + "\n")

    def recent(self, n=20):
        return self.items[-n:]
