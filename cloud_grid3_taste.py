import sys,json,urllib.request,os,time
from pathlib import Path
ROOT=Path(__file__).resolve().parent; sys.path.insert(0,str(ROOT))
from her2.grid3_env import Grid3Env
from her2.grid3_bridge import Grid3Bridge
from her2.salience import SalienceGate
from her2.taste_memory import TasteMemory
from her2.scoring import score_candidates
from her2.arbiter import think_act_mismatch
from her2.will import vote
from her2.tropism import apply_tropism
from her2.route_memory import RouteMemory, apply_route
from her2.curiosity import curiosity_bonus
from her2.loop_guard import detect_cycle, stale_look, pick_replan
from her2.cycle_policy import cycle_ban, ban_active
from her2.table_policy import apply_exit_veto
from her2.rules import RuleMemory, extract_rules
from her2.rumination import drive
from her2.episode import Episode, EpisodeLog
from her2.nightly import summarize
LLM_SEED=int(os.environ.get("LLM_SEED","42"))
def chat(msgs):
    body=json.dumps({"model":"qwen2.5:14b","messages":msgs,"temperature":0.2,
                     "max_tokens":180,"seed":LLM_SEED}).encode()
    req=urllib.request.Request("http://127.0.0.1:11434/v1/chat/completions",data=body,headers={"Content-Type":"application/json","Authorization":"Bearer x"})
    last=""
    for _ in range(2):
        try:
            with urllib.request.urlopen(req,timeout=30) as r:
                return json.loads(r.read().decode())["choices"][0]["message"]["content"]
        except Exception as ex:
            last=str(ex); time.sleep(1)
    return json.dumps({"think":"llm_timeout","act_suggest":""})
def parse(raw):
    try:
        s=raw[raw.find("{"):raw.rfind("}")+1]; d=json.loads(s)
        return d.get("act_suggest",""), d.get("think","")
    except Exception: return "", ""
SEED=int(os.environ.get("SEED","7"))
FAIL_PREFIX=int(os.environ.get("FAIL_PREFIX","0"))
RESET_MEM=int(os.environ.get("RESET_MEM","0"))
AUTO_FEED=int(os.environ.get("AUTO_FEED","0"))
TUTOR_FEED=int(os.environ.get("TUTOR_FEED","0"))
TUTOR_DIST=int(os.environ.get("TUTOR_DIST","1"))
HARD_TRUE=int(os.environ.get("HARD_TRUE","0"))
FORCE_TRUE=int(os.environ.get("FORCE_TRUE","-1"))
out=ROOT/"transcripts"/("grid3_taste_seed%s.jsonl" % SEED); out.parent.mkdir(exist_ok=True)
if out.exists(): out.unlink()
mem=TasteMemory(); routes=RouteMemory(); rules=RuleMemory(); ok=0
last_mem_version=0; ticks_total=0; skip_count=0; skip_near_threat=0
anchored_ticks=0; anchored_idle=0; table_fires=0; buried_go=0; eats_anchored=0; tie_count=0
diverted_go=0; anchor_toggles=0; suspect_fires=0
cycle_fires=0; cycle_refire=0; cycle_suppressed=0
baseline_ticks=0; baseline_near=0
ep0_cell1=False
death_tick=None
last_source=None
last_delta=0.0
ep0_mem_final=0
ep0_ruminate=0
ep0_rum_run=0
ep0_rum_max=0
rum_streak=0
rum_cooldown=0
zombie_total=0
episodes_path=ROOT/"transcripts"/("grid3_episodes_seed%s.jsonl" % SEED)
if episodes_path.exists(): episodes_path.unlink()
episodes=EpisodeLog(str(episodes_path))
narrative=""
EPISODES=int(os.environ.get("EPISODES","10"))
MAX_STEPS=int(os.environ.get("MAX_STEPS","20"))
for ep in range(EPISODES):
    if RESET_MEM:
        mem=TasteMemory(); last_mem_version=0
    env=Grid3Env(seed=SEED,hard_true=bool(HARD_TRUE))
    if 0 <= FORCE_TRUE < 9 and FORCE_TRUE not in (env.trap, env.fake):
        env.true=FORCE_TRUE; env.true_eaten=False
    env.trap_hits=0; env.has_armor=0; env.pain=0.0; env.alive=True; env.tick=0
    br=Grid3Bridge(env,gate=SalienceGate()); success=False
    visits={}; last_visit={}; path_cells=[env.pos]; last_look_sig=None; look_repeat=0; anchor_on=False
    exposure_budget={}; cycle_bans={}; cycle_seen={}; seen_cells={env.pos}
    layout={"seed":SEED,"start":env.start,"fake":env.fake,"trap":env.trap,"armor":env.armor,"true":env.true}
    ep_path=[]
    safe_path=[]
    if ep==0 and os.environ.get("START_FED")=="1":
        original_true=env.true
        before_feed=env.energy
        feed_smell=env._smell_note()
        # 直接设置喂食状态，不走 env.step("eat")，避免 true_food 的 level-up/_layout 重排
        env.energy=1.0; env.fullness=1.0; env.stretch=1.0; env.nutrition=1.0
        env.last_taste="甜的，饱了"; env.last_energy_delta=1.0-before_feed
        mem.observe(env.pos,env.last_taste,float(env.last_energy_delta),float(env.stretch),feed_smell,
                    valence=1.0,pain=env.pain)
        env.true=original_true; env.true_eaten=False
    for i in range(MAX_STEPS):
        o=env.observation(); smell=o.get("smell_note"); cell=o["cell"]
        if TUTOR_FEED and i>0 and i%TUTOR_FEED==0:
            env.tutor_mode=True
            cx,cy=cell%3,cell//3
            cand=[c for c in range(9)
                  if abs(c%3-cx)+abs(c//3-cy)==TUTOR_DIST+1
                  and c not in (env.trap,env.fake,env.armor,env.start)]
            if cand:
                env.true=cand[i%len(cand)]; env.true_eaten=False
                o=env.observation(); smell=o.get("smell_note"); cell=o["cell"]
        eat_target=env._adjacent_food()
        eat_targets=env._eat_options()
        if AUTO_FEED and i>0 and i%AUTO_FEED==0 and float(o.get("energy",0.0))<0.6:
            env.energy=min(1.0,float(o.get("energy",0.0))+0.30)
            o=env.observation()
        drv=drive(episodes.items, env)
        o["rumination_ready"]=(drv>=0.30 and rum_cooldown==0 and bool(episodes.items))
        o["rumination_drive"]=drv
        o["rum_streak"]=rum_streak
        if o.get("rumination_ready"): o["available"]=list(o["available"])+["ruminate"]
        if o.get("regulate_ready"): o["available"]=list(o["available"])+["regulate"]
        if o.get("brace_ready"): o["available"]=list(o["available"])+["brace"]
        o["regulate_ready"]=bool(float(o.get("energy",0))>0.08 and
                                 (float(o.get("fear",0))>0.15 or float(o.get("arousal",0))>0.15))
        # brace：前方（邻格）有她账本里的痛/呕记录，且她还没在 brace
        x,y=int(o["cell"])%3,int(o["cell"])//3
        threat_ahead=False
        for dx,dy in ((0,-1),(0,1),(-1,0),(1,0)):
            nx,ny=x+dx,y+dy
            if 0<=nx<3 and 0<=ny<3:
                ncell=ny*3+nx
                if ncell in mem.pained or ncell in mem.retched:
                    threat_ahead=True; break
        o["brace_ready"]=bool(threat_ahead and env.brace_ticks<=0 and float(o.get("energy",0))>0.08)
        _removed=[]
        seen_cells.add(o["cell"])
        for (bc,ba),ent in list(cycle_bans.items()):
            _active = (i < int(ent.get("until",-1)) and
                       len(seen_cells) <= int(ent.get("seen_n",0)))
            if _active and bc==o["cell"] and ba in o["available"]:
                other_moves=[a for a in o["available"]
                             if a.startswith("go_") and a!=ba]
                if other_moves:
                    o["available"].remove(ba); _removed.append(ba)
                else:
                    cycle_suppressed+=1
        if _removed: cycle_fires+=1
        eat_target=env._adjacent_food()
        eat_targets=env._eat_options()
        ed=mem.expected_disgust(eat_target if eat_target is not None else o["cell"],smell=smell)
        all_scores=score_candidates(o,ed,mem.aversion_map())
        _eat_base=next((s for s in all_scores if s["candidate"]=="eat"),None)
        if _eat_base is not None:
            for _dn,_tc in eat_targets.items():
                _a="eat_"+_dn
                if _a not in o["available"]: continue
                _ed2=mem.expected_disgust(_tc,smell=smell)
                _clone={"candidate":_a,"final":round(float(_eat_base["final"])-0.5*(_ed2-ed),3),
                        "terms":dict(_eat_base.get("terms",{}))}
                _clone["terms"]["target_ed"]=round(_ed2,3)
                all_scores.append(_clone)
        skip_tropism = (mem.version != last_mem_version)
        near_threat=False
        x0,y0=int(o["cell"])%3,int(o["cell"])//3
        for dx,dy in ((0,-1),(0,1),(-1,0),(1,0)):
            nx,ny=x0+dx,y0+dy
            if 0<=nx<3 and 0<=ny<3:
                nc=ny*3+nx
                if nc in mem.pained or nc in mem.retched:
                    near_threat=True; break
        if not skip_tropism:
            baseline_ticks += 1
            if near_threat: baseline_near += 1
        if skip_tropism:
            skip_count += 1
            if near_threat: skip_near_threat += 1
        ticks_total += 1
        apply_tropism(all_scores,o,mem,enabled=not skip_tropism)
        last_mem_version = mem.version
        apply_route(all_scores,o["cell"],routes,aversion=mem.aversion_map())
        avmap_cur=mem.aversion_map()
        for sc in all_scores:
            ca=sc["candidate"]
            if not ca.startswith("go_"):
                continue
            ddx,ddy={"go_north":(0,-1),"go_south":(0,1),"go_west":(-1,0),"go_east":(1,0)}[ca]
            tx,ty=int(o["cell"])%3+ddx,int(o["cell"])//3+ddy
            if not (0<=tx<3 and 0<=ty<3):
                continue
            target=ty*3+tx
            sk={"go_north":"smell_north","go_south":"smell_south","go_west":"smell_west","go_east":"smell_east"}[ca]
            cb=curiosity_bonus(target,visited_at=last_visit,tick=i,
                               aversion=avmap_cur.get(target,0.0),
                               is_food_table=target in (env.true,env.fake),
                               smell=float(o.get(sk,0.0)),hunger=float(o.get("hunger",0.0)),
                               danger=min(1.0,float(o.get("pain",0.0))+float(o.get("fear",0.0))),
                               max_bonus=0.8)
            if cb["bonus"]:
                sc["final"]=round(float(sc["final"])+cb["bonus"],3)
                sc.setdefault("terms",{})["curiosity"]=round(cb["bonus"],3)
        look_sig=(int(o["cell"]),tuple(o.get("global_view",[])),o.get("smell_note"),round(float(o.get("energy",0.0)),1))
        sl=stale_look(last_look_sig,look_sig,look_repeat)
        for sc in all_scores:
            if sc["candidate"]=="look" and sl["penalty"]:
                sc["final"]=round(float(sc["final"])-sl["penalty"],3)
                sc.setdefault("terms",{})["look_stale"]=-round(sl["penalty"],3)
        if sl["forbid"] and "look" in o["available"]:
            o["available"]=[a for a in o["available"] if a!="look"]
        scores=sorted(all_scores,key=lambda x:-x["final"])[:3]
        go_terms={}
        gx,gy=int(o["cell"])%3,int(o["cell"])//3
        for sc in all_scores:
            ca=sc["candidate"]
            if not ca.startswith("go_"): continue
            ddx,ddy={"go_north":(0,-1),"go_south":(0,1),"go_west":(-1,0),"go_east":(1,0)}[ca]
            tx,ty=gx+ddx,gy+ddy
            target=ty*3+tx if 0<=tx<3 and 0<=ty<3 else None
            go_terms[ca]={"final":sc["final"],"terms":sc.get("terms",{}),
                          "target":target,
                          "target_mem":mem.value_debug(target) if target is not None else None,
                          "target_aversion":round(mem.place_aversion(target),3) if target is not None else None}
        route_hint=routes.activate(o["cell"])
        p=br.prompt(o) + "\n身体统计：" + mem.describe(o["cell"], o.get("smell_note"))
        if route_hint:
            p += "\n路线记忆：" + "；".join("往%s到%s走了%d次净推进%+.1f" %
                (r["act"].replace("go_",""),r["to"],r["n"],r["net"]) for r in route_hint)
        for _a,_key,_cn in (("go_north","north","北"),("go_south","south","南"),("go_west","west","西"),("go_east","east","东")):
            if _a not in o["available"] and o.get("walls",{}).get(_key):
                p += "\n%s边是墙，不能走。" % _cn
            elif _a not in o["available"] and o.get("table_"+_key):
                p += "\n%s边是桌子，不能走。" % _cn
            _sn=o.get("smell_note_"+_key)
            if _sn:
                p += "\n%s边气味：%s。" % (_cn,_sn)
        avmap=mem.aversion_map()
        dirs={"go_north":(0,-1,"北"),"go_south":(0,1,"南"),"go_west":(-1,0,"西"),"go_east":(1,0,"东")}
        for a,(dx,dy,cn) in dirs.items():
            if a not in o["available"]: continue
            tx,ty=int(o["cell"])%3+dx,int(o["cell"])//3+dy
            if not (0<=tx<3 and 0<=ty<3): continue
            tc=ty*3+tx
            if avmap.get(tc,0.0)>=0.5:
                p += "\n%s边 cell%s：吃过会病，身体之门会拒吃；去=零收益，纯烧拍。" % (cn,tc)
        if narrative:
            p += "\n你的记忆：" + narrative
        if o["rumination_ready"]:
            p += "\n你现在有余力反刍：可以选择 ruminate，整理刚才的经历。"
        if o["regulate_ready"]:
            p += "\n你可以 regulate：稳住呼吸，降低恐惧/警觉。"
        if o["brace_ready"]:
            p += "\n你可以 brace：前方有你痛过/呕过的格子，先稳住再通过。"
        active_rules=rules.retrieve(str(o.get("smell_note") or "") + " " + str(getattr(env,"last_taste","") or ""))
        for r in active_rules:
            p += "\n你的规则：" + r.text + "（置信 %.2f）" % r.confidence
        raw=chat([{"role":"system","content":"只输出 JSON：{\"think\":\"一句话理由\",\"act_suggest\":\"动作\"}"},{"role":"user","content":p}])
        act,think=parse(raw); think0=think; llm_act_raw=act
        # 食物在桌上：不再踩上自动吞；eat 是显式选择。
        if act=="ruminate" and o["rumination_ready"]:
            pass
        elif act=="regulate" and o["regulate_ready"]:
            pass
        elif act=="brace" and o["brace_ready"]:
            pass
        elif act not in o["available"]: act="look"
        triggered=False
        llm_act=act
        hunger=float(o.get("hunger",0.0))
        famine=max(0.0,(0.30-float(o.get("energy",0.0)))/0.30)
        lam=3.0 + 3.0*float(o.get("arousal",0.0)) + 0.4*float(o.get("fear",0.0))
        lam += 4.0*famine + 1.0*hunger
        lam=min(8.0,lam)
        act,will_log=vote(act,all_scores,lam=lam)
        fallback=False
        if act not in o["available"]:
            wf=will_log.get("final",{})
            avail=[(a,v) for a,v in wf.items() if a in o["available"]]
            if avail:
                act=max(avail,key=lambda kv:kv[1])[0]
                fallback=True
            else:
                act=llm_act
        llm_available = llm_act in o["available"]
        _gate_target=eat_target
        if str(act).startswith("eat_") and act[4:] in eat_targets:
            _gate_target=eat_targets[act[4:]]
        _gate_ed=mem.expected_disgust(_gate_target) if _gate_target is not None else ed
        if str(act).startswith("eat") and (_gate_ed >= 0.5 or (_gate_target in mem.retched if _gate_target is not None else False)):
            wf=will_log.get("final",{})
            ch=[(a,v) for a,v in wf.items() if a in o["available"] and a!="eat"]
            mv=[(a,v) for a,v in ch if a.startswith("go_")]
            act=max(mv,key=lambda kv:kv[1])[0] if mv else (max(ch,key=lambda kv:kv[1])[0] if ch else "idle")
            eat_blocked=True
        else:
            eat_blocked=False
        if llm_act not in o["available"]:
            blocked_layer="availability"
        elif eat_blocked:
            blocked_layer="hard_gate"
        elif act != llm_act:
            blocked_layer="vote"
        else:
            blocked_layer="none"
        fallback_reason = ("availability" if llm_act not in o["available"]
                           else "vote" if act != llm_act and not eat_blocked else None)
        prompt_ledger=mem.describe(o["cell"], o.get("smell_note"))
        vetoed_by_aversion=False
        if act in dirs:
            dx,dy,_=dirs[act]
            tx,ty=int(o["cell"])%3+dx,int(o["cell"])//3+dy
            if 0<=tx<3 and 0<=ty<3 and mem.aversion_map().get(ty*3+tx,0.0)>=0.5:
                wf=will_log.get("final",{})
                safe=[]
                for a2,(dx2,dy2,_) in dirs.items():
                    if a2 not in o["available"]: continue
                    tx2,ty2=int(o["cell"])%3+dx2,int(o["cell"])//3+dy2
                    if not (0<=tx2<3 and 0<=ty2<3): continue
                    if mem.aversion_map().get(ty2*3+tx2,0.0)<0.5:
                        safe.append((a2,wf.get(a2,-9.0)))
                if safe:
                    act=max(safe,key=lambda kv:kv[1])[0]
                    vetoed_by_aversion=True
        cycle_replan=False
        _energy=float(o.get("energy",0.0))
        _prev_anchor=anchor_on
        if _energy < 0.55: anchor_on=True
        elif _energy > 0.65: anchor_on=False
        if _prev_anchor != anchor_on: anchor_toggles += 1
        table_info={"applied":False}
        if anchor_on and eat_target is not None and ("eat" in o["available"]):
            _e=mem.expected(eat_target)
            if ed >= 0.5 or eat_target in mem.retched:
                _state="fake"
            elif _e.get("n",0)==0:
                _state="suspect" if exposure_budget.get(eat_target,1)>0 else "unknown"
            elif float(_e.get("energy",0.0)) > 0.0:
                _state="real"
            else:
                _state="unknown"  # 吃过但没有正向营养证据，不算饭桌
            wf_list=[{"candidate":k,"final":v,"terms":{}} for k,v in will_log.get("final",{}).items()]
            _pre_go=max([s["final"] for s in wf_list if str(s["candidate"]).startswith("go_")] or [-99])
            _pre_other=max([s["final"] for s in wf_list if not str(s["candidate"]).startswith("go_")] or [-99])
            table_info=apply_exit_veto(wf_list,adjacent_food=True,food_safe=(_state in ("real","suspect")),
                                       food_state=_state,energy=float(o.get("energy",0.0)))
            if table_info["applied"]:
                anchored_ticks += 1; table_fires += 1
                if _state=="suspect":
                    suspect_fires += 1
                    exposure_budget[eat_target]=0
                if _pre_go > _pre_other:
                    diverted_go += 1
                if table_info.get("top_go_before") is not None and table_info["top_go_before"] > 0:
                    buried_go += 1
                for _s in wf_list:
                    will_log["final"][_s["candidate"]]=_s["final"]
                act=max(will_log["final"],key=lambda a:will_log["final"][a])
                if act=="idle": anchored_idle += 1
                if act=="eat": eats_anchored += 1
        _wf=will_log.get("final",{})
        if "eat" in _wf and "idle" in _wf and abs(float(_wf["eat"])-float(_wf["idle"]))<0.001:
            tie_count += 1
        if act=="eat" and eat_target is not None:
            exposure_budget[eat_target]=0
        energy_before=float(getattr(env,"energy",0.0))
        if getattr(env,"dying",False):
            act="idle"
        if act=="brace":
            rec=br.act("idle")
            if not (rec.get("dead") or rec.get("result")=="dead"):
                rec["result"]="brace"; env.brace_ticks=3
                env.energy=max(0.0,env.energy-0.03)
        elif act=="regulate":
            rec=br.act("idle")
            if not (rec.get("dead") or rec.get("result")=="dead"):
                rec["result"]="regulate"
                env.energy=max(0.0,env.energy-0.03)
                env.fear=max(0.0,env.fear*0.70)
                env.arousal=max(0.0,env.arousal*0.50)
        elif act=="ruminate":
            narrative=summarize(episodes.recent(20), chat)
            texts=["tick=%s cell=%s 事件=%s 味道=%s 能量=%+.2f" % (e.tick,e.cell,e.event,e.taste,e.energy_delta) for e in episodes.recent(20)]
            for d in extract_rules(texts, chat):
                if d.get("rule"): rules.add(d["rule"],d.get("cue",""),d.get("prediction",""),d.get("confidence",0.5))
            rec=br.act("idle")
            if not (rec.get("dead") or rec.get("result")=="dead"):
                rec["result"]="ruminate"
                env.energy=max(0.0,env.energy-0.04)
        else:
            _eaten_target=eat_target
            if str(act).startswith("eat_") and act[4:] in eat_targets:
                _eaten_target=eat_targets[act[4:]]
            rec=br.act(act)
        visits[cell]=visits.get(cell,0)+1; last_visit[cell]=i
        if ep==0 and cell==1: ep0_cell1=True
        from_cell=cell
        if act=="ruminate":
            rum_streak += 1; rum_cooldown=3
        else:
            rum_streak = 0; rum_cooldown=max(0,rum_cooldown-1)
        if ep==0 and act=="ruminate":
            ep0_ruminate += 1; ep0_rum_run += 1
            ep0_rum_max=max(ep0_rum_max,ep0_rum_run)
        else:
            ep0_rum_run=0
        if rec.get("dead") or rec.get("result")=="dead" or not getattr(env,"alive",True):
            death_tick=i
            if FAIL_PREFIX: routes.finalize_failure(safe_path)
            zombie_total += max(0, i - death_tick)
            with out.open("a",encoding="utf-8") as f:
                f.write(json.dumps({"ep":ep,"i":i,"cell":cell,"act":"dead","res":"dead",
                                    "death_tick":i,"energy":getattr(env,"energy",None),
                                    "death_last_source":last_source,"death_last_delta":last_delta,
                                    "dying":bool(getattr(env,"dying",False)),
                                    "alive":bool(getattr(env,"alive",False))},ensure_ascii=False)+"\n")
            break
        energy_after=float(getattr(env,"energy",0.0))
        if "trap" in str(rec.get("result","")): energy_source="trap"
        elif act in ("ruminate","regulate","brace"): energy_source=act
        elif rec.get("result") in ("ate","true_food"): energy_source="eat"
        else: energy_source="step"
        if not (rec.get("dead") or rec.get("result")=="dead"):
            last_source=energy_source
            last_delta=round(energy_after-energy_before,3)
        to=rec.get("cell", cell)
        if str(act).startswith("go_"):
            ep_path.append((cell,act))
            if "trap" not in str(rec.get("result")) and rec.get("result")!="retch":
                safe_path.append((cell,act))
            gv=[c["cell"] for c in (o.get("global_view") or []) if c.get("food")]
            if gv:
                x,y=cell%3,cell//3
                def _val(z):
                    e=mem.expected(z)
                    return (2*e["energy"]+0.3*e["stretch"]) if e.get("n") else mem.global_value()
                tgt=max(gv,key=_val)
                old=abs(tgt%3-x)+abs(tgt//3-y)
                new=abs(tgt%3-to%3)+abs(tgt//3-to//3)
                routes.observe(cell,act,to,old-new,abs(float(getattr(env,"last_energy_delta",0.0))))
        if "trap" in str(rec.get("result","")):
            mem.on_pain(int(getattr(env,"last_trap_cell",cell) or cell))
        if rec.get("result") in ("ate","true_food","retch"):
            food_cell=_eaten_target if '_eaten_target' in locals() and _eaten_target is not None else (eat_target if eat_target is not None else cell)
            mem.observe(food_cell,getattr(env,"last_taste",None),float(getattr(env,"last_energy_delta",0.0)),
                        float(env.stretch),o.get("smell_note"),
                        valence=(1.0 if rec.get("result")=="true_food" else -env.disgust),pain=env.pain)
        rt=1 if rec.get("result")=="retch" else 0
        if rt:
            mem.on_retch(eat_target if eat_target is not None else cell)
        if "trap" in str(rec.get("result","")):
            mem.on_pain(int(getattr(env,"last_trap_cell",cell) or cell))
        if rec.get("result") in ("ate","true_food","retch"):
            episodes.append(Episode(tick=env.tick,cell=cell,event=rec.get("result"),
                taste=getattr(env,"last_taste","") or "", smell=o.get("smell_note") or "",
                disgust=float(env.disgust), stretch=float(env.stretch),
                energy_delta=float(getattr(env,"last_energy_delta",0.0)),
                pain=float(env.pain), retch=rt))
        last_visit[cell]=i; path_cells.append(cell); last_act=act
        _cy=cycle_ban(path_cells,last_act)
        if _cy["cycle"] and last_act and float(getattr(env,"energy",0.0))>=0.15:
            _prev=path_cells[-2] if len(path_cells)>=2 else from_cell
            _opp={"go_north":"go_south","go_south":"go_north",
                  "go_west":"go_east","go_east":"go_west"}.get(last_act)
            if from_cell in mem.pained or from_cell in mem.retched:
                # 当前格是危险死胡同：禁“进入危险格”的入口，不禁出口
                _key=(_prev,_opp) if _opp else (from_cell,last_act)
            else:
                _key=(from_cell,last_act)
            if _key not in cycle_seen:
                cycle_seen[_key]=i
            else:
                cycle_refire+=1; cycle_fires+=1
                cycle_bans[_key]={"until":i+12,"seen_n":len(seen_cells)}
                cycle_replan=True
        with out.open("a",encoding="utf-8") as f:
            f.write(json.dumps({"ep":ep,"i":i,"cell":cell,"act":act,"think":think,"res":rec.get("result"),
                                "route_hint":route_hint,
                                "mem_version":mem.version,"tropism_skipped":skip_tropism,
                                "seed":SEED,"layout":layout,
                                "alive":bool(getattr(env,"alive",True)),
                                "dying":bool(getattr(env,"dying",False)),
                                "dying_ticks":int(getattr(env,"dying_ticks",0)),
                                "energy":round(float(getattr(env,"energy",0.0)),2),
                                "energy_before":round(energy_before,2),
                                "energy_after":round(energy_after,2),
                                "energy_delta":round(energy_after-energy_before,3),
                                "energy_source":energy_source,
                                "death_tick":None,
                                "skip_near_threat":near_threat,
                                "rules_used":[r.text for r in active_rules],
                                "target_values":{c["cell"]:mem.value_debug(c["cell"])
                                                 for c in (o.get("global_view") or []) if c.get("food")},
                                "taste":getattr(env,"last_taste",None),"smell":o.get("smell"),
                                "smell_note":o.get("smell_note"),"disgust":o.get("disgust"),
                                "expected_disgust":round(ed,2),
                                "top3":[(x["candidate"],x["final"]) for x in scores],
                                "go_terms":go_terms,
                                "llm_act":llm_act,"llm_act_raw":llm_act_raw,"will_final":will_log.get("final",{}),
                                "fallback":fallback,"eat_blocked":eat_blocked,
                                "llm_available":llm_available,
                                "blocked_layer":blocked_layer,
                                "fallback_reason":fallback_reason,
                                "llm_reasoning":think0,"vetoed_by_aversion":vetoed_by_aversion,
                                "cycle_replan":cycle_replan,"table_priority":table_info,
                                "cycle_bans":["%s:%s"%(k[0],k[1]) for k in cycle_bans],
                                "prompt_ledger":prompt_ledger,
                                "arbiter":False,"arbiter_top":"","arbiter_gap":0.0,
                                "think0":think0,"think_final":think,
                                "changed_story":False,
                                "think_mismatch":think_act_mismatch(think,act),
                                "think_mismatch0":think_act_mismatch(think0,act)},ensure_ascii=False)+"\n")
        if rec.get("result")=="true_food":
            routes.finalize_success(ep_path); success=True; break
    if ep==0: ep0_mem_final=mem.version
    narrative=summarize(episodes.recent(30), chat)
    texts=["tick=%s cell=%s 事件=%s 味道=%s 能量=%+.2f" % (e.tick,e.cell,e.event,e.taste,e.energy_delta) for e in episodes.recent(30)]
    made=[]
    for d in extract_rules(texts, chat):
        if d.get("rule"):
            r=rules.add(d["rule"],d.get("cue",""),d.get("prediction",""),d.get("confidence",0.5))
            made.append({"rule":r.text,"cue":r.cue,"prediction":r.prediction,
                         "confidence":r.confidence,"author":"her_llm"})
    with out.open("a",encoding="utf-8") as f:
        f.write(json.dumps({"ep":ep,"rules":made},ensure_ascii=False)+"\n")
    with out.open("a",encoding="utf-8") as f:
        f.write(json.dumps({"ep":ep,"narrative":narrative},ensure_ascii=False)+"\n")
    ok+=success; print("ep",ep,"success",success,"narr",narrative[:40])
print("SUCCESS",ok,"/",EPISODES)
print("ANCHORED_TICKS",anchored_ticks,"ANCHORED_IDLE",anchored_idle,
      "TABLE_FIRES",table_fires,"BURIED_GO",buried_go,
      "EATS_ANCHORED",eats_anchored,"TIE_COUNT",tie_count,
      "DIVERTED_GO",diverted_go,"ANCHOR_TOGGLES",anchor_toggles,
      "SUSPECT_FIRES",suspect_fires)
print("CYCLE_BANS",len(cycle_bans),"CYCLE_KEYS",sorted(cycle_bans)[:5],
      "CYCLE_FIRES",cycle_fires,"CYCLE_REFIRE",cycle_refire,
      "CYCLE_SUPPRESSED",cycle_suppressed)
print("EP0_CELL1",ep0_cell1,"EP0_MEM_VERSION_FINAL",ep0_mem_final,
      "EP0_RUMINATE_COUNT",ep0_ruminate,
      "EP0_RUMINATE_MAX_RUN",ep0_rum_max)
print("DEATH_TICK",death_tick,"TICKS",ticks_total,
      "ZOMBIE_TICKS",zombie_total)
print("TROPISM_SKIP_RATE", round(skip_count/max(1,ticks_total),3), "SKIP_N", skip_count)
print("NEAR_THREAT_SHARE", round(skip_near_threat/skip_count,3) if skip_count else "N/A",
      "NEAR_N", skip_near_threat, "SKIP_N", skip_count)
base_share = baseline_near / baseline_ticks if baseline_ticks else 0.0
print("BASELINE_THREAT_SHARE", round(base_share,3),
      "BASELINE_NEAR", baseline_near, "BASELINE_TICKS", baseline_ticks)
print("EXPECTED_NEAR", round(skip_count*base_share,2),
      "NEAR_DEVIATION", round(skip_near_threat - skip_count*base_share,2))
print("NEAR_CONCLUSION", "sufficient_sample" if skip_count >= 10 else "insufficient_sample",
      "SKIP_N", skip_count)
