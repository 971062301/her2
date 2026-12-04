# her2/scoring.py
"""候选分数诊断：每项可解释，不直接决定动作。"""
def score_candidates(o, expected_disgust=0.0, aversion=None):
    aversion = aversion or {}
    hunger=float(o.get("hunger",0.0)); pain=float(o.get("pain",0.0))
    fear=float(o.get("fear",0.0)); disgust=float(o.get("disgust",0.0))
    stretch=float(o.get("stretch",0.0)); nutrition=float(o.get("nutrition",0.0))
    energy=float(o.get("energy",0.0)); trap_hits=float(o.get("trap_hits",0.0))
    out=[]
    def add(name, base, terms):
        final=base+sum(terms.values())
        out.append({"candidate":name,"base":round(base,3),
                    "terms":{k:round(v,3) for k,v in terms.items()},
                    "final":round(final,3)})
    here_av=float(aversion.get(int(o.get("cell",0)),0.0))
    if "eat" in o.get("available",[]):
        add("eat",0.50,{"hunger":0.35*hunger,"disgust":-0.45*disgust,
                        "expected_disgust":-0.50*expected_disgust,
                        "stretch":-0.10*stretch,"nutrition_gap":0.20*(1.0-nutrition),
                        "cpa":-0.35*here_av})
    dirs={"go_north":"smell_north","go_south":"smell_south","go_west":"smell_west","go_east":"smell_east"}
    for act,key in dirs.items():
        if act in o.get("available",[]):
            dx,dy={"go_north":(0,-1),"go_south":(0,1),"go_west":(-1,0),"go_east":(1,0)}[act]
            tx,ty=int(o.get("x",0))+dx,int(o.get("y",0))+dy
            target=ty*3+tx
            av=float(aversion.get(target,0.0))
            smell_ticket=0.25*float(o.get(key,0.0))*max(0.0,1.0-av)
            famine=max(0.0,(0.30-energy)/0.30)
            add(act,0.30,{"hunger":0.10*hunger,"pain":-0.20*pain,
                          "fear":-0.20*fear,"trap":-0.15*trap_hits,
                          "smell":smell_ticket,
                          "desperation":0.60*famine,
                          "place_aversion":-0.35*av})
    if "look" in o.get("available",[]):
        # look 当前不提供新信息（observation 已有 food 标志），信息增益定价为 0
        add("look",0.0,{"fear":-0.05*fear,"pain":-0.05*pain,
                        "hunger":-0.35*hunger,"cpa":-0.35*here_av})
    if o.get("brace_ready"):
        add("brace",0.14,{"threat":0.30*float(o.get("pain",0.0))})
    if o.get("regulate_ready"):
        add("regulate",0.12,{"fear":0.35*fear,"arousal":0.30*float(o.get("arousal",0.0))})
    if o.get("rumination_ready"):
        decay = 0.4 ** int(o.get("rum_streak", 0))
        add("ruminate",0.10,{"drive":0.90*float(o.get("rumination_drive",0.0))*decay})
    if "idle" in o.get("available",[]):
        # idle 不恢复能量，不是 rest；无操作不设正收益
        add("idle",0.0,{"cpa":-0.35*here_av,
                        "hunger":-0.35*hunger})
    return out
