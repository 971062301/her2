# her2/will.py
"""意志加法：LLM 票 + 身体/账本票，同一张桌子。"""
def normalize(scores):
    # signed scaling: 保留 0 和负号，不做 per-room min-max
    vals=[float(x["final"]) for x in scores]
    if not vals:
        return {}
    scale=max(1.0,max(abs(v) for v in vals))
    return {x["candidate"]:float(x["final"])/scale for x in scores}


def vote(llm_act, scores, lam=3.0):
    if not scores:
        return llm_act, {"llm":llm_act,"final":{},"body":{}}
    body=normalize(scores)
    final={}
    for x in scores:
        a=x["candidate"]
        final[a]= (1.0 if a==llm_act else 0.0) + lam*body[a]
    chosen=max(final, key=lambda a: (final[a], body[a]))
    return chosen, {"llm":llm_act,"body":body,"final":final}
