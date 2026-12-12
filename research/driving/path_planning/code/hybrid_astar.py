"""Forward Hybrid A* with continuous arc integration and discretised pose keys.

Internal points use (Z, X), heading is clockwise from +Z. The occupancy grid
already includes the caller's approximate obstacle buffer, not exact colliders.
"""
import heapq
import itertools
import math
from dataclasses import dataclass

from drive_astar_route import line_clear


@dataclass(frozen=True)
class HybridResult:
    points: list
    headings: list
    curvatures: list
    expanded: int


def angle_error(a, b):
    return (a-b+math.pi)%(2*math.pi)-math.pi


def integrate(point, heading, curvature, distance):
    z,x=point
    end=heading+curvature*distance
    if abs(curvature)<1e-10:
        return (z+distance*math.cos(heading),x+distance*math.sin(heading)),end
    return (z+(math.sin(end)-math.sin(heading))/curvature,
            x+(math.cos(heading)-math.cos(end))/curvature),end


def search(start, goal, free, radius=8.0, *, heading=None, goal_heading=None, max_expansions=180000):
    if not math.isfinite(radius) or radius<=0:
        raise ValueError('Minimum turn radius must be positive and finite')
    if tuple(map(round,start)) not in free or tuple(map(round,goal)) not in free:
        raise ValueError('Hybrid A* start or goal is blocked')
    if heading is None:
        heading=math.atan2(goal[1]-start[1],goal[0]-start[0])
    def key(p,h):
        return (round(p[0]),round(p[1]),round((h%(2*math.pi))*72/(2*math.pi))%72)
    sequence=itertools.count()
    frontier=[];costs={};closed=set()
    # Each node carries immutable history, independent of later pose-key updates.
    def push(p,h,c,parent,arc,k):
        state=key(p,h)
        if state in closed or c>=costs.get(state,math.inf):return
        costs[state]=c
        node=(parent,arc,k)
        heapq.heappush(frontier,(c+math.dist(p,goal),next(sequence),c,p,h,state,node))
    push(start,heading,0,None,[(start,heading)],0)
    while frontier:
        _,_,cost,p,h,state,node=heapq.heappop(frontier)
        if state in closed:continue
        closed.add(state)
        if math.dist(p,goal)<=.65 and (goal_heading is None or abs(angle_error(h,goal_heading))<=math.radians(15)):
            chunks=[]
            while node:
                parent,arc,k=node
                chunks.append([(point,yaw,k) for point,yaw in arc]);node=parent
            samples=sum(reversed(chunks),[])
            return HybridResult([a for a,_,_ in samples],[b for _,b,_ in samples],[c for _,_,c in samples],len(closed))
        if len(closed)>=max_expansions:
            raise ValueError(f'Hybrid A* search limit reached ({max_expansions} poses)')
        for k in (0,1/radius,-1/radius,.5/radius,-.5/radius):
            arc=[];previous=p
            for step in range(1,9):
                point,yaw=integrate(p,h,k,step*.25)
                if not line_clear(previous,point,free):break
                arc.append((point,yaw));previous=point
            else:
                push(point,yaw,cost+2+.1*abs(k*radius),node,arc,k)
    raise ValueError('Hybrid A* found no path satisfying the radius and corridor')
