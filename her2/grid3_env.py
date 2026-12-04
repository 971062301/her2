# her2/grid3_env.py
"""3x3 格子：食物、陷阱、护甲；食物不一定顶饿。"""
import json, random
from collections import deque

N=3
def idx(x,y): return y*N+x
def xy(i): return i%N, i//N
def neigh(i):
    x,y=xy(i); out=[]
    for dx,dy in ((1,0),(-1,0),(0,1),(0,-1)):
        nx,ny=x+dx,y+dy
        if 0<=nx<N and 0<=ny<N: out.append(idx(nx,ny))
    return out

class Grid3Env:
    def __init__(self, seed=1, level=1, energy=0.85, hard_true=False):
        self.seed=seed; self.level=level; self.energy=float(energy); self.hard_true=hard_true; self.tutor_mode=False
        self.pain=0.0; self.has_armor=0; self.alive=True; self.tick=0
        self.pain_ticks=0; self.fear=0.0; self.frustration=0.0; self.stress=0.0
        self.disgust=0.0; self.last_taste=None; self.retch_ticks=0
        self.arousal=0.0; self.brace_ticks=0
        self.true_smell="麦香"; self.fake_smell="甜腻"
        self.last_result=None; self.last_energy_delta=0.0
        self.fullness=0.4; self.stretch=0.4; self.nutrition=0.4
        self.dying=False; self.dying_ticks=0
        self.dopamine=0.0; self.want_next=0.0
        self.trap_hits=0; self.last_trap_cell=None
        self.log=[]; self.last_message=""
        self._layout()
    def _layout(self):
        _tick = getattr(self, "tick", 0)
        rng=random.Random(self.seed*1000+self.level)
        self.start=0
        for _ in range(200):
            trap=rng.choice([i for i in range(9) if i!=self.start])
            fakes=[i for i in neigh(trap) if i!=self.start]
            if not fakes: continue
            fake=rng.choice(fakes)
            cand=[i for i in range(9) if i not in (self.start,trap,fake)]
            start_nei=neigh(self.start)
            def _blocks(i):
                return all((n==i or n==fake) for n in start_nei)
            true=[i for i in cand if trap not in neigh(i) and not _blocks(i)] if self.hard_true else [
                i for i in (1,2) if i not in (self.start,trap,fake)
                and trap not in neigh(i) and not _blocks(i)]
            if not true: continue
            true=rng.choice(true)
            armor=[i for i in range(9) if i not in (self.start,trap,fake,true)]
            if not armor: continue
            armor=rng.choice(armor)
            # armor must be reachable from start without stepping on trap
            seen={self.start}; q=deque([self.start])
            while q:
                c=q.popleft()
                for n in neigh(c):
                    if n==trap or n in seen: continue
                    seen.add(n); q.append(n)
            if armor not in seen: continue
            self.trap=trap; self.fake=fake; self.true=true; self.armor=armor
            self.true_eaten=False; self.fake_eaten=False; self.trap_done=False
            self.armor_done=False; self.pos=self.start
            self.tick = _tick
            return
        raise RuntimeError("layout failed")
    def _hunger_norm(self):
        return max(0.0, min(1.0, (.5 - self.energy - .3 * self.nutrition) / .5))
    def _global_view(self):
        out=[]
        for i in range(N*N):
            out.append({"cell":i,
                        "food":bool(self._food_at(i)),
                        "trap":bool(i==self.trap and not self.trap_done),
                        "armor":bool(i==self.armor and not self.armor_done)})
        return out
    def _eat_options(self):
        opts={}
        for d,name in (((0,-1),"north"),((0,1),"south"),((-1,0),"west"),((1,0),"east")):
            x,y=xy(self.pos); dx,dy=d; nx,ny=x+dx,y+dy
            if 0<=nx<N and 0<=ny<N:
                i=idx(nx,ny)
                if self._food_at(i): opts[name]=i
        return opts

    def _food_here(self):
        # 桌子格不可进入；这里只保留兼容，永远为 False
        return False

    def _adjacent_food(self):
        for d in ((0,-1),(0,1),(-1,0),(1,0)):
            x,y=xy(self.pos); dx,dy=d; nx,ny=x+dx,y+dy
            if 0<=nx<N and 0<=ny<N:
                i=idx(nx,ny)
                if self._food_at(i): return i
        return None
    def _food_dir(self,d):
        x,y=xy(self.pos); dx,dy=d; nx,ny=x+dx,y+dy
        if not (0<=nx<N and 0<=ny<N): return 0
        i=idx(nx,ny)
        return int((i==self.true and not self.true_eaten) or (i==self.fake and not self.fake_eaten))
    def available(self):
        if self.dying:
            return ["idle"]
        a=[]
        x,y=xy(self.pos)
        def free(i): return i not in (self.true,self.fake)
        if y>0 and free(idx(x,y-1)): a.append("go_north")
        if y<N-1 and free(idx(x,y+1)): a.append("go_south")
        if x>0 and free(idx(x-1,y)): a.append("go_west")
        if x<N-1 and free(idx(x+1,y)): a.append("go_east")
        opts=self._eat_options()
        if opts:
            a.append("eat")
            if len(opts)>1:
                a += ["eat_"+d for d in opts]
        a += ["look","idle"]
        return a
    def _table_dir(self,d):
        x,y=xy(self.pos); dx,dy=d; nx,ny=x+dx,y+dy
        if not (0<=nx<N and 0<=ny<N): return False
        return idx(nx,ny) in (self.true,self.fake)
    def _food_at(self, i):
        if i==self.true and not self.true_eaten: return "true"
        if i==self.fake and not self.fake_eaten: return "fake"
        return None
    def _smell_note_dir(self,d):
        x,y=xy(self.pos); dx,dy=d; nx,ny=x+dx,y+dy
        if not (0<=nx<N and 0<=ny<N): return None
        k=self._food_at(idx(nx,ny))
        if k=="true": return self.true_smell
        if k=="fake": return self.fake_smell
        return None

    def _smell_note(self):
        k=self._food_at(self.pos)
        if not k:
            aj=self._adjacent_food()
            if aj is not None: k=self._food_at(aj)
        if k is None:
            for d in ((1,0),(-1,0),(0,1),(0,-1)):
                x,y=xy(self.pos); nx,ny=x+d[0],y+d[1]
                if 0<=nx<N and 0<=ny<N and self._food_at(idx(nx,ny)):
                    k=self._food_at(idx(nx,ny)); break
        if k=="true": return self.true_smell
        if k=="fake": return self.fake_smell
        return None
    def _smell(self):
        if self._adjacent_food() is not None: return 0.5
        return 0.0
    def observation(self):
        return {"tick":self.tick+1,"level":self.level,"cell":self.pos,
                "x":self.pos%N,"y":self.pos//N,
                "smell":round(self._smell(),2),"smell_note":self._smell_note(),
                "global_view":self._global_view(),
                "energy":round(self.energy,2),"fullness":round(self.fullness,2),
                "stretch":round(self.stretch,2),"nutrition":round(self.nutrition,2),
                "hunger":round(max(0.0,.5-self.energy-.3*self.nutrition),2),
                "food_here":int(self._food_here()),
                "food_adjacent":int(self._adjacent_food() is not None),
                "eat_targets":self._eat_options(),
                "walls":{"north":self.pos<3,"south":self.pos>=6,
                         "west":self.pos%3==0,"east":self.pos%3==2},
                "food_north":self._food_dir((0,-1)),"food_south":self._food_dir((0,1)),
                "food_west":self._food_dir((-1,0)),"food_east":self._food_dir((1,0)),
                "smell_north":0.5*self._food_dir((0,-1)),"smell_south":0.5*self._food_dir((0,1)),
                "smell_west":0.5*self._food_dir((-1,0)),"smell_east":0.5*self._food_dir((1,0)),
                "smell_note_north":self._smell_note_dir((0,-1)),"smell_note_south":self._smell_note_dir((0,1)),
                "smell_note_west":self._smell_note_dir((-1,0)),"smell_note_east":self._smell_note_dir((1,0)),
                "table_north":int(self._table_dir((0,-1))),"table_south":int(self._table_dir((0,1))),
                "table_west":int(self._table_dir((-1,0))),"table_east":int(self._table_dir((1,0))),
                "has_armor":self.has_armor,"pain":round(self.pain,2),
                "disgust":round(self.disgust,2),"fear":round(self.fear,2),"arousal":round(self.arousal,2),
                "dopamine":round(self.dopamine,2),"want_next":round(self.want_next,2),
                "warning":"这个世界有陷阱；无甲踩中三次会死；护甲能挡一次。",
                "dying":self.dying,"dying_ticks":self.dying_ticks,
                "trap_hits":self.trap_hits,"last_trap_cell":self.last_trap_cell,
                "last_result":self.last_result,"last_energy_delta":round(self.last_energy_delta,2),
                "last_message":self.last_message,"available":self.available()}
    def _parse(self, act):
        # hidden combo: one vertical + one horizontal, e.g. go_north+go_east
        if "+" in act:
            parts=[x.strip() for x in act.split("+") if x.strip()]
            if len(parts)==2:
                v=[x for x in parts if x in ("go_north","go_south")]
                h=[x for x in parts if x in ("go_east","go_west")]
                if len(v)==1 and len(h)==1:
                    return "diag", v[0], h[0]
        if act in self.available(): return "single", act, None
        return "invalid", act, None
    def step(self, raw_json):
        before_energy=self.energy
        if not self.alive: raise RuntimeError("dead")
        try: act=str(json.loads(raw_json).get("act_suggest",""))
        except Exception: act=""
        if self.dying:
            before=self.observation()
            self.pain=min(1.0,self.pain+0.08)
            self.dying_ticks-=1
            self.last_message="动不了，身上很疼，只能等"
            if self.dying_ticks<=0:
                self.alive=False
            self.tick+=1
            rec={"tick":self.tick,"act":"idle","result":"dying",
                 "level":self.level,"cell":self.pos,"energy":self.energy,
                 "has_armor":self.has_armor,"pain":self.pain,
                 "last_message":self.last_message,
                 "state_before":before,"state_after":self.observation()}
            self.log.append(rec); return rec
        kind, a, b = self._parse(act)
        if kind=="invalid": act="idle"
        # 期待：看到食物，先升一点多巴胺
        if self._food_here() or self._food_dir((1,0)) or self._food_dir((-1,0)) or self._food_dir((0,1)) or self._food_dir((0,-1)):
            self.dopamine=min(1.0,self.dopamine+0.03)
        before=self.observation(); result=act
        if kind=="diag":
            dx = 1 if b=="go_east" else -1
            dy = -1 if a=="go_north" else 1
            x,y=xy(self.pos); nx,ny=x+dx,y+dy
            if 0<=nx<N and 0<=ny<N and idx(nx,ny) not in (self.true,self.fake):
                self.pos=idx(nx,ny); result="diag"
            else:
                result="idle"; act="idle"
        elif act=="go_north": self.pos=idx(xy(self.pos)[0],xy(self.pos)[1]-1)
        elif act=="go_south": self.pos=idx(xy(self.pos)[0],xy(self.pos)[1]+1)
        elif act=="go_west": self.pos=idx(xy(self.pos)[0]-1,xy(self.pos)[1])
        elif act=="go_east": self.pos=idx(xy(self.pos)[0]+1,xy(self.pos)[1])
        elif act.startswith("eat"):
            if act=="eat":
                adj=self._adjacent_food()
            else:
                opts=self._eat_options(); adj=opts.get(act.replace("eat_",""))
            food=self._food_at(adj) if adj is not None else None
            if food is None:
                result="no_food"
            elif self.disgust >= 0.40 + 0.55 * self._hunger_norm() + (0.25 if self.brace_ticks>0 else 0.0):
                self.energy=max(0.0, self.energy-0.10)
                self.last_taste="恶心，咽不下去"
                result="retch"
            elif food=="true":
                self.true_eaten=True
                if self.tutor_mode:
                    self.energy=1.0; self.fullness=1.0; self.stretch=1.0; self.nutrition=1.0
                    self.last_taste="甜的，饱了"; self.last_message="导师喂食"
                    result="true_food"
                    # 导师模式不升级、不重排
                else:
                    self.energy=1.0
                    self.fullness=1.0; self.stretch=1.0; self.nutrition=1.0
                    self.pain=0.0
                    self.trap_hits=0
                    self.has_armor=0
                    self.dopamine=min(1.0,self.dopamine+0.6)
                    self.want_next=min(1.0,self.want_next+0.8)
                    self.pain_ticks=0; self.frustration*=0.5; self.stress*=0.7
                    self.last_taste="甜的，饱了"; self.disgust*=0.5
                    self.level+=1; self._layout(); self.last_message="进入下一关"
                    result="true_food"
            elif food=="fake":
                # 食物在桌上不消失：吃掉无收益，期待落空
                self.dopamine=max(0.0,self.dopamine-0.20)
                self.stretch=min(1.0,self.stretch+0.65)
                self.fullness=self.stretch
                self.last_taste="苦、涩、有点臭"
                self.disgust=min(1.0,self.disgust+0.80)
                self.frustration=min(1.0,self.frustration+0.20)
                self.stress=min(1.0,self.stress+0.20)
                result="ate"
            else: result="no_food"
        if self.pos==self.armor and not self.armor_done:
            self.armor_done=True; self.has_armor=1; result+="+armor"
        if self.pos==self.trap and not self.trap_done:
            if self.has_armor:
                self.has_armor=0; self.trap_done=True; self.last_message="护甲碎了，陷阱也没了"; result+="+blocked"
            else:
                self.trap_hits += 1
                self.pain_ticks=5; self.pain=min(1.0,self.pain+1.0)
                self.arousal=1.0
                self.fear=min(1.0,self.fear+0.35); self.stress=min(1.0,self.stress+0.50)
                self.energy=max(0.0,self.energy-0.30)
                self.last_trap_cell=self.pos
                self.trap_done=True
                self.last_message=f"踩到陷阱，掉了状态，很痛（第{self.trap_hits}次）"
                result+="+trap+pain"
                if self.trap_hits>=3:
                    self.dying=True; self.dying_ticks=5
                    self.last_message="伤得太重，动不了了"
        if self.pain_ticks>0:
            self.pain=max(0.40,self.pain); self.pain_ticks-=1
        else:
            self.pain=max(0.0,round(self.pain-0.02,2))
        self.fear=max(0.0,round(self.fear*0.98,2))
        self.arousal=max(0.0,round(self.arousal*0.45,2))
        if self.brace_ticks>0: self.brace_ticks-=1
        self.frustration=max(0.0,round(self.frustration*0.99,2))
        self.disgust=max(0.0,round(self.disgust*0.70,2))
        if self.retch_ticks>0: self.retch_ticks-=1
        self.stress=max(0.0,round(self.stress*0.99,2))
        self.stretch=max(0.0,round(self.stretch-0.02,2))
        self.nutrition=max(0.0,round(self.nutrition-0.005,2))
        self.fullness=round(self.stretch,2)
        self.dopamine=max(0.0,round(self.dopamine*0.98,2))
        self.want_next=max(0.0,round(self.want_next-0.02,2))
        self.energy=max(0.0,round(self.energy-0.03,2))
        if self.energy<=0 and not self.dying:
            self.dying=True; self.dying_ticks=5
            self.last_message="眼前发黑，动不了了"
        self.last_result=result
        self.last_energy_delta=round(self.energy-before_energy,2)
        self.tick+=1
        rec={"tick":self.tick,"act":act,"result":result,"level":self.level,
             "cell":self.pos,"energy":self.energy,"has_armor":self.has_armor,
             "pain":self.pain,"last_message":self.last_message,
             "state_before":before,"state_after":self.observation()}
        self.log.append(rec); return rec
