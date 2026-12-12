"""Rebuild Hybrid A* reference CSVs and route 1-4 example images."""
import csv
import hashlib
import json
import math
from pathlib import Path
from types import SimpleNamespace

import drive_country_road as road
from route_mission import stages


def main():
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams['font.family']='Malgun Gothic'
    root=Path(__file__).resolve().parents[1]
    output=road.MAP.with_suffix('')/'hybrid_routes'
    output.mkdir(exist_ok=True)
    args=SimpleNamespace(planner='hybrid_astar',min_turn_radius=8)
    raw=[road.centerline(i,road.ROAD_START) for i in (1,2,3)]
    mission=stages(raw)
    obstacles=json.loads(road.MAP.read_text(encoding='utf-8-sig'))['obstacles']
    stats=[]
    colors=['#1375bd','#d26a13','#8048b0']
    for number,references in [(1,[raw[0]]),(2,[raw[1]]),(3,[raw[2]]),(4,mission)]:
        fig,axes=plt.subplots(1,len(references),figsize=(7 if number<4 else 15,8 if number<4 else 6),squeeze=False)
        rows=[];distance=0
        for stage,points in enumerate(references,1):
            if stage==1:points,free=road.detour_corridor(points)
            else:free=road.corridor(points)
            path,_=road.selected_plan(points,free,args)
            trajectory=[points[0]]+path
            for index,(z,x) in enumerate(trajectory):
                if index:distance+=math.dist(trajectory[index-1],(z,x))
                rows.append([stage,index,x,z,round(distance,4),int(index==len(trajectory)-1)])
            ax=axes[0][stage-1]
            color=colors[(number-1)%3] if number<4 else colors[stage-1]
            ax.scatter([o['position']['x'] for o in obstacles],[o['position']['z'] for o in obstacles],s=13,c='#82968a')
            ax.plot(*zip(*[(x,z) for z,x in trajectory]),c=color,lw=2)
            ax.scatter(trajectory[0][1],trajectory[0][0],c='#f4bf23',s=70,zorder=5)
            ax.scatter(trajectory[-1][1],trajectory[-1][0],c=color,marker='D',s=65,zorder=5)
            for index in [len(trajectory)//3,2*len(trajectory)//3]:
                a,b=trajectory[index],trajectory[min(index+20,len(trajectory)-1)]
                ax.annotate('',(b[1],b[0]),(a[1],a[0]),arrowprops={'arrowstyle':'-|>','color':color,'lw':2,'mutation_scale':16})
            ax.set(xlim=(0,300),ylim=(0,300),aspect='equal',xlabel='X (m)',ylabel='Z (m)',title=f'단계 {stage}' if number==4 else f'출발 (35, 80) / 경로 길이 {distance:.1f} m')
            ax.grid(alpha=.2)
        with (output/f'route_{number:02}.csv').open('w',newline='',encoding='utf8') as stream:
            writer=csv.writer(stream);writer.writerow(['stage','index','x_m','z_m','cumulative_distance_m','stop_at_goal']);writer.writerows(rows)
        stats.append({'route':number,'distance_m':round(distance,3),'stages':len(references),'samples':len(rows)})
        fig.suptitle(f'Hybrid A* / 경로 {number} / 최소 원호 반경 8 m',fontsize=18,weight='bold')
        fig.text(.065,.035,'계획 예시 · 전진 원호 탐색 · 목표 위치 허용 오차 0.65 m · 게임 내 통과 여부 미검증',fontsize=10)
        if number==4:fig.text(.065,.008,'단계별 도착·정지 후 제자리 방향 전환을 가정합니다. 방향 전환 공간은 미검증입니다.',fontsize=9)
        fig.subplots_adjust(top=.86,bottom=.12,wspace=.24)
        fig.savefig(root/'images'/f'country_road_hybrid_route_{number:02}.png',dpi=150)
        plt.close(fig)
    manifest={'planner':'hybrid_astar','minimum_primitive_radius_m':8,'collision_sample_m':.25,
              'goal_tolerance_m':.65,'preview_initial_heading':'reference first segment tangent',
              'mission_stage_transition':'stop then pivot; not part of forward Hybrid A*',
              'map_sha256':hashlib.sha256(road.MAP.read_bytes()).hexdigest(),'routes':stats}
    (output/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf8')
    print(json.dumps(stats,indent=2))


if __name__=='__main__':
    main()
