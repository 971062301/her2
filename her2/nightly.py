# her2/nightly.py
"""夜间沉降：把白天的情节原文交给她的 LLM，让她自己总结。"""
def summarize(episodes, chat):
    lines = []
    for e in episodes:
        lines.append("tick=%s cell=%s 事件=%s 味道=%s 气味=%s 厌恶=%.2f 胃胀=%.2f 能量变化=%+.2f 干呕=%s"
                     % (e.tick, e.cell, e.event, e.taste or "无", e.smell or "无",
                        e.disgust, e.stretch, e.energy_delta, e.retch))
    prompt = ("以下是今天发生的事。请用你自己的话总结你记得什么。不要评价对错。\n"
              "最后单独写一行：我还没想明白的：\n" + "\n".join(lines))
    return chat([{"role":"system","content":"你是在回忆自己今天经历的人。只写你记得的，简短。"},
                 {"role":"user","content":prompt}]).strip()
