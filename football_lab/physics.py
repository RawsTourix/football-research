"""SI units; grounded point players, spherical ball. Synthetic P0."""
from dataclasses import dataclass
from math import atan2, cos, exp, hypot, isfinite, pi, sin, sqrt

G = 9.81
EPS = 1e-9

def clamp(x, lo, hi):
    return max(lo, min(hi, x))

def reserve_step(value, recovery, consumption, dt):
    if not (0 <= value <= 1 and recovery >= 0 and consumption >= 0 and dt >= 0):
        raise ValueError("invalid reserve")
    rate = recovery + consumption
    if rate == 0:
        return value
    eq = recovery / rate
    return eq + (value-eq)*exp(-rate*dt)

@dataclass(frozen=True)
class Profile:
    mass: float = 75.0
    height: float = 1.8
    max_speed: float = 8.0
    acceleration: float = 5.0
    braking: float = 6.0
    lateral: float = 5.0
    grip: float = 0.8
    turn_rate: float = 4.0
    kick_speed: float = 15.0
    effective_mass: float = 3.0
    reach: float = 0.9
    fatigue_fast: float = 0.0
    fatigue_slow: float = 0.0

    def __post_init__(self):
        for name, v in vars(self).items():
            if not isfinite(v) or (not name.startswith("fatigue_") and v <= 0):
                raise ValueError("invalid profile: "+name)
        if min(self.fatigue_fast,self.fatigue_slow)<0 or self.fatigue_fast+self.fatigue_slow>1:
            raise ValueError("invalid fatigue weights")

@dataclass
class Player:
    id: str
    profile: Profile
    x: float = 0
    y: float = 0
    vx: float = 0
    vy: float = 0
    heading: float = 0
    fast: float = 1
    slow: float = 1
    distance: float = 0
    max_observed_speed: float = 0

    @property
    def speed(self):
        return hypot(self.vx,self.vy)

    @property
    def capacity(self):
        p=self.profile
        return 1-p.fatigue_fast*(1-self.fast)-p.fatigue_slow*(1-self.slow)

    def step(self,direction,intensity,dt):
        if not (0<dt<=0.1 and 0<=intensity<=1 and len(direction)==2 and all(isfinite(v) for v in direction)):
            raise ValueError("invalid command")
        p=self.profile
        oldx,oldy=self.vx,self.vy
        speed=self.speed
        dx,dy=direction
        norm=hypot(dx,dy)
        dx,dy=(dx/norm,dy/norm) if norm>EPS else (0,0)
        if norm>EPS and intensity>0:
            target=atan2(dy,dx)
            delta=(target-self.heading+pi)%(2*pi)-pi
            self.heading=(self.heading+clamp(delta,-p.turn_rate*dt,p.turn_rate*dt)+pi)%(2*pi)-pi
        cap=p.max_speed*self.capacity
        rx,ry=(dx*intensity*cap-oldx)/0.15,(dy*intensity*cap-oldy)/0.15
        if speed>EPS:
            ex,ey=oldx/speed,oldy/speed
        elif hypot(rx,ry)>EPS:
            n=hypot(rx,ry)
            ex,ey=rx/n,ry/n
        else:
            ex,ey=cos(self.heading),sin(self.heading)
        forward=p.acceleration*self.capacity*max(0,1-speed/cap) if cap>EPS else 0
        brake=p.braking*self.capacity
        side=p.lateral*self.capacity
        a=clamp(rx*ex+ry*ey,-brake,forward)
        b=clamp(-rx*ey+ry*ex,-side,side)
        limit=forward if a>=0 else brake
        scale=max(1,hypot(a/limit if limit>EPS else 0,b/side if side>EPS else 0),hypot(a,b)/(p.grip*G))
        a,b=a/scale,b/scale
        # Separate speed and direction to avoid Euler energy gain in pure turning.
        new_speed=max(0,speed+a*dt)
        angle=atan2(ey,ex)+(b*dt/speed if speed>EPS else 0)
        self.vx,self.vy=new_speed*cos(angle),new_speed*sin(angle)
        mx,my=(oldx+self.vx)*dt/2,(oldy+self.vy)*dt/2
        self.x+=mx
        self.y+=my
        self.distance+=hypot(mx,my)
        self.max_observed_speed=max(self.max_observed_speed,speed,self.speed)
        load=clamp(self.speed/p.max_speed+0.3*hypot(a,b)/p.acceleration,0,1)
        self.fast=reserve_step(self.fast,.10*(1-load),.09*load**2,dt)
        self.slow=reserve_step(self.slow,.004*(1-load),.006*load**2,dt)

    def snapshot(self):
        return dict(id=self.id,p=[self.x,self.y,0],v=[self.vx,self.vy,0],heading=self.heading,
                    height=self.profile.height,speed=self.speed,fast=self.fast,slow=self.slow,
                    capacity=self.capacity,distance=self.distance)

@dataclass
class Ball:
    x: float = 0
    y: float = 0
    z: float = .11
    vx: float = 0
    vy: float = 0
    vz: float = 0
    mass: float = .43
    radius: float = .11
    restitution: float = .55
    rolling_decel: float = .6
    bounces: int = 0

    def __post_init__(self):
        if not all(isfinite(v) for v in vars(self).values()) or self.mass<=0 or self.radius<=0 or self.z<self.radius or not 0<=self.restitution<1 or self.rolling_decel<0:
            raise ValueError("invalid ball")

    @property
    def speed(self):
        return sqrt(self.vx**2+self.vy**2+self.vz**2)

    def step(self,dt):
        if not 0<dt<=.1:
            raise ValueError("invalid dt")
        remaining=dt
        for _ in range(32):
            if remaining<=EPS:
                return
            height=max(0,self.z-self.radius)
            if height<=EPS and abs(self.vz)<=EPS:
                s=hypot(self.vx,self.vy)
                if s>EPS:
                    next_s=max(0,s-self.rolling_decel*remaining)
                    duration=min(remaining,s/self.rolling_decel) if self.rolling_decel else remaining
                    length=(s+next_s)*duration/2
                    self.x+=self.vx/s*length
                    self.y+=self.vy/s*length
                    self.vx*=next_s/s
                    self.vy*=next_s/s
                self.z,self.vz=self.radius,0
                return
            impact=(self.vz+sqrt(max(0,self.vz**2+2*G*height)))/G
            step=min(remaining,max(0,impact))
            self.x+=self.vx*step
            self.y+=self.vy*step
            self.z+=self.vz*step-G*step**2/2
            self.vz-=G*step
            remaining-=step
            if impact<=step+EPS:
                self.z=self.radius
                self.vz=-self.vz*self.restitution
                self.bounces+=1
                if self.vz<.2:
                    self.vz=0
            else:
                self.z=max(self.radius,self.z)
                return
        raise RuntimeError("too many impacts")

    def kick(self,player,azimuth,elevation,intensity):
        """Approximate scripted central contact; ground supports striker."""
        if not all(isfinite(v) for v in (azimuth,elevation,intensity)) or not 0<=intensity<=1 or not 0<=elevation<=pi/3:
            raise ValueError("invalid kick")
        n=(cos(elevation)*cos(azimuth),cos(elevation)*sin(azimuth),sin(elevation))
        foot=(self.x-self.radius*n[0],self.y-self.radius*n[1],self.z-self.radius*n[2])
        reach=sqrt((foot[0]-player.x)**2+(foot[1]-player.y)**2+foot[2]**2)
        if reach>player.profile.reach or foot[2]<-EPS:
            return dict(accepted=False,reason="out_of_reach",impulse=0)
        speed=player.profile.kick_speed*player.capacity*intensity
        closing=speed-sum(v*d for v,d in zip((self.vx,self.vy,self.vz),n))
        if intensity==0 or closing<=0:
            return dict(accepted=False,reason="no_closing_speed",impulse=0)
        impulse=1.45*closing/(1/self.mass+1/player.profile.effective_mass)
        self.vx+=impulse*n[0]/self.mass
        self.vy+=impulse*n[1]/self.mass
        self.vz+=impulse*n[2]/self.mass
        return dict(accepted=True,reason="central_contact",impulse=impulse,ball_speed=self.speed)

    def snapshot(self):
        return dict(p=[self.x,self.y,self.z],v=[self.vx,self.vy,self.vz],radius=self.radius,speed=self.speed,bounces=self.bounces)
