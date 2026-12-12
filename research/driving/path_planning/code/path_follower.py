"""Metre-based reference path and Pure Pursuit for a virtual skid-steered vehicle.

X points right, Z forward, heading is clockwise from +Z. Steering output is
normalised yaw effort, not a bicycle steering angle. Yaw gain needs calibration.
"""
from dataclasses import dataclass
from bisect import bisect_right
import math


def clamp(value, low, high):
    return min(high, max(low, value))


class ReferencePath:
    def __init__(self, points, spacing=1.0):
        if not math.isfinite(spacing) or spacing <= 0:
            raise ValueError("Spacing must be positive and finite")
        self.points = []
        for point in points:
            p = tuple(map(float, point))
            if len(p) != 2 or not all(map(math.isfinite, p)):
                raise ValueError("Expected finite (X, Z) coordinates in metres")
            if not self.points or math.dist(self.points[-1], p) > 1e-6:
                self.points.append(p)
        if len(self.points) < 2:
            raise ValueError("Path needs two distinct points")
        self.s = [0.0]
        for a, b in zip(self.points, self.points[1:]):
            self.s.append(self.s[-1] + math.dist(a, b))
        count = math.ceil(self.s[-1]/spacing)
        self.samples = [self.at(i*self.s[-1]/count) for i in range(count+1)]

    def at(self, distance):
        distance = clamp(distance, 0, self.s[-1])
        i = min(len(self.points)-2, max(0, bisect_right(self.s, distance)-1))
        t = (distance-self.s[i])/(self.s[i+1]-self.s[i])
        return tuple(a+(b-a)*t for a,b in zip(self.points[i], self.points[i+1]))

    def project(self, position, progress):
        candidates = []
        # Local arc window prevents jumping across nearby branches or crossings.
        for i, (a,b) in enumerate(zip(self.points, self.points[1:])):
            if self.s[i+1] < progress-2 or self.s[i] > progress+30:
                continue
            dx,dz=b[0]-a[0],b[1]-a[1]
            t=clamp(((position[0]-a[0])*dx+(position[1]-a[1])*dz)/(dx*dx+dz*dz),0,1)
            p=(a[0]+t*dx,a[1]+t*dz)
            cross=(position[0]-p[0])*dz-(position[1]-p[1])*dx
            candidates.append((math.dist(position,p), self.s[i]+t*(self.s[i+1]-self.s[i]), math.copysign(math.dist(position,p),cross)))
        _, distance, error = min(candidates)
        return max(progress,distance), error

    def curvature(self, distance, step=2.0):
        a,b,c=self.at(distance-step),self.at(distance),self.at(distance+step)
        ab,bc,ac=math.dist(a,b),math.dist(b,c),math.dist(a,c)
        if min(ab,bc,ac)<1e-6:
            return 0.0
        return 2*((b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]))/(ab*bc*ac)

    def minimum_radius(self):
        k=max(abs(self.curvature(i)) for i in range(math.ceil(self.s[-1])+1))
        return 1/k if k>1e-8 else math.inf


@dataclass(frozen=True)
class FollowerConfig:
    target_speed: float = 5.0
    lookahead_base: float = 3.5
    lookahead_time: float = .8
    yaw_rate_gain: float = .8  # rad/s per unit moveAD weight, provisional
    min_radius: float = 8.0    # provisional vehicle constraint, not measured
    lateral_accel: float = 1.2
    deceleration: float = .8
    steering_rate: float = .9  # maximum normalised effort change per second
    recovery_speed: float = 2.0
    steering_sign: int = 1

    def __post_init__(self):
        for name,value in vars(self).items():
            if name != "steering_sign" and (not math.isfinite(value) or value<=0):
                raise ValueError(f"{name} must be positive and finite")
        if self.target_speed>10 or self.steering_sign not in (-1,1):
            raise ValueError("Target speed must be <=10 m/s and steering sign +/-1")


class PurePursuit:
    def __init__(self, points, config):
        self.path=ReferencePath(points)
        self.config=config
        self.progress=0.0
        self.integral=0.0
        self.last_steering=0.0
        self.recovery_until=0.0

    def update(self, position, heading, speed, dt):
        cfg=self.config
        self.progress,cte=self.path.project(position,self.progress)
        remaining=self.path.s[-1]-self.progress
        lookahead=clamp(cfg.lookahead_base+cfg.lookahead_time*speed,2,10)
        aim=self.path.at(self.progress+lookahead)
        dx,dz=aim[0]-position[0],aim[1]-position[1]
        alpha=(math.atan2(dx,dz)-heading+math.pi)%(2*math.pi)-math.pi
        curvature=2*math.sin(alpha)/max(math.hypot(dx,dz),.1)
        curvature=clamp(curvature,-1/cfg.min_radius,1/cfg.min_radius)
        preview=max(abs(self.path.curvature(self.progress+d)) for d in range(0,math.ceil(max(lookahead,speed*2))+1))
        speed_target=min(cfg.target_speed,math.sqrt(cfg.lateral_accel/max(preview,abs(curvature),1e-5)),
                         math.sqrt(2*cfg.deceleration*max(0,remaining-.8-speed*.5)))
        speed_target*=max(.2,math.cos(alpha))
        if self.progress<self.recovery_until:
            speed_target=min(speed_target,cfg.recovery_speed)
        yaw_rate=max(speed,.8)*curvature
        steering=clamp(yaw_rate/cfg.yaw_rate_gain,-.65,.65)*cfg.steering_sign
        if abs(alpha)<math.radians(2) and abs(cte)<.25:
            steering=0.0
        done=remaining<=1.2 and math.dist(position,self.path.points[-1])<=.8
        mode="W"
        weight=0.0
        overspeed_margin=.35 if max(preview,abs(curvature))>.05 else .8
        if done or abs(cte)>3 or speed>speed_target+overspeed_margin:
            mode="STOP"
            self.integral=0
        elif abs(alpha)>math.radians(65):
            mode="STOP"
            steering=math.copysign(.3,alpha)*cfg.steering_sign if speed<.35 else 0
            self.integral=0
        else:
            error=speed_target-speed
            candidate=clamp(self.integral+error*clamp(dt,0,.5),-1,1)
            raw=.10+.055*speed_target+.12*error+.025*candidate
            weight=clamp(raw,0,.8)
            if 0<raw<.8:
                self.integral=candidate
            if speed>speed_target+.15:
                weight=0.0  # Ease the throttle before applying a full brake.
        if abs(alpha)<=math.radians(65) and not done and abs(cte)<=3:
            delta=cfg.steering_rate*clamp(dt,0,.5)
            steering=clamp(steering,self.last_steering-delta,self.last_steering+delta)
        if done or abs(cte)>3:
            steering=0
        self.last_steering=steering
        return {"command":mode,"weight":weight,"steering":steering,"cte_m":cte,
                "speed_mps":speed,"target_speed_mps":speed_target,"progress_m":self.progress,
                "remaining_m":remaining,"curvature":curvature,"done":done,
                "lookahead_x":aim[0],"lookahead_z":aim[1],
                "path_index":min(len(self.path.points)-2,bisect_right(self.path.s,self.progress)-1)}
