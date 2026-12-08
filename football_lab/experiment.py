"""Fixed-step scenarios and telemetry."""
import json
import re
from math import isfinite,radians
from pathlib import Path
from .physics import Ball,Player,Profile

SCENARIO_DIR=Path(__file__).resolve().parents[1]/"scenarios"

def load_scenarios(directory=SCENARIO_DIR):
    configs={}
    for path in sorted(Path(directory).glob("*.json")):
        row=json.loads(path.read_text(encoding="utf-8"))
        key=row["id"]
        if not re.fullmatch(r"[a-z0-9_-]+",key) or key in configs:
            raise ValueError("invalid scenario ID")
        configs[key]=row
    if not configs:
        raise ValueError("no scenarios")
    return configs

def exact_tick(t,dt):
    if not isfinite(t):
        raise ValueError("invalid time")
    n=round(t/dt)
    if t<0 or abs(n*dt-t)>1e-8:
        raise ValueError("time not aligned with dt")
    return n

def run(config):
    dt=config.get("dt",.01)
    if not 0<dt<=.1:
        raise ValueError("invalid dt")
    count=exact_tick(config["duration"],dt)
    stride=exact_tick(config.get("sample_interval",.05),dt)
    if not 1<=count<=100000 or stride<1:
        raise ValueError("invalid duration/stride")
    players,schedules={},{}
    for row in config["players"]:
        p=Player(row["id"],Profile(**row.get("profile",{})),**row.get("initial",{}))
        if p.id in players or not all(isfinite(v) for v in (p.x,p.y,p.vx,p.vy,p.heading,p.fast,p.slow)) or not 0<=p.fast<=1 or not 0<=p.slow<=1:
            raise ValueError("invalid player")
        players[p.id]=p
        segments=[]
        for cmd in row.get("commands",[]):
            a,b=exact_tick(cmd["start"],dt),exact_tick(cmd["end"],dt)
            if not 0<=a<b<=count or (segments and a<segments[-1][1]):
                raise ValueError("overlapping/invalid commands")
            segments.append((a,b,cmd["direction"],cmd["intensity"]))
        schedules[p.id]=segments
    ball=Ball(**config.get("ball",{}))
    kicks={}
    for k in config.get("kicks",[]):
        tick=exact_tick(k["time"],dt)
        if tick>=count or tick in kicks or k["player"] not in players:
            raise ValueError("invalid kick")
        kicks[tick]=k
    frames,events=[],[]
    max_speed,max_z=ball.speed,ball.z
    for tick in range(count+1):
        if tick in kicks:
            k=kicks[tick]
            outcome=ball.kick(players[k["player"]],radians(k["azimuth"]),radians(k["elevation"]),k["intensity"])
            events.append(dict(t=tick*dt,type="kick",player=k["player"],**outcome))
        max_speed,max_z=max(max_speed,ball.speed),max(max_z,ball.z)
        if tick%stride==0 or tick==count:
            frames.append(dict(t=tick*dt,players=[p.snapshot() for p in players.values()],ball=ball.snapshot()))
        if tick==count:
            break
        for p in players.values():
            d,u=(0,0),0
            for a,b,dd,uu in schedules[p.id]:
                if a<=tick<b:
                    d,u=dd,uu
                    break
            p.step(d,u,dt)
        ball.step(dt)
        if not all(isfinite(v) for p in players.values() for v in (p.x,p.y,p.vx,p.vy,p.fast,p.slow)) or not all(isfinite(v) for v in (ball.x,ball.y,ball.z,ball.vx,ball.vy,ball.vz)):
            raise RuntimeError("nonfinite state")
    return dict(schema_version=1,model="P0-0.1",id=config["id"],title=config["title"],description=config["description"],
                provenance=config["provenance"],dt=dt,duration=config["duration"],config=config,frames=frames,events=events,
                metrics=dict(players=[dict(id=p.id,distance_m=p.distance,max_speed_mps=p.max_observed_speed,
                                           end_speed_mps=p.speed,fast=p.fast,slow=p.slow) for p in players.values()],
                             ball=dict(max_speed_mps=max_speed,max_height_m=max_z,bounces=ball.bounces,end_position_m=[ball.x,ball.y,ball.z])))
