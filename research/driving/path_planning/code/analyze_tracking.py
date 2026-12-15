"""Summarise logged Pure Pursuit experiments and render trajectory comparisons."""
import argparse
import csv
import json
import math
import statistics
from pathlib import Path


def load(path):
    with path.open(encoding='utf-8-sig',newline='') as stream:
        return list(csv.DictReader(stream))


def percentile(values, fraction):
    ordered=sorted(values)
    return ordered[min(len(ordered)-1,math.ceil(fraction*len(ordered))-1)]


def count_slowdowns(speeds, moving=1.0, slow=.3):
    """Count drops from moving (>= 1 m/s) to nearly stopped (< 0.3 m/s); the final stop is included."""
    count=0;was_moving=False
    for speed in speeds:
        if speed>=moving:
            was_moving=True
        elif speed<slow and was_moving:
            count+=1;was_moving=False
    return count


def summarize(rows):
    valid=[row for row in rows if row.get('cte_m') not in ('',None)]
    if not valid:
        raise ValueError('No tracking telemetry in CSV')
    errors=[abs(float(row['cte_m'])) for row in valid]
    speeds=[float(row['speed_mps']) for row in valid]
    # The legacy waypoint follower has no m/s target, so its rows leave target_speed_mps blank.
    speed_errors=[float(row['speed_mps'])-float(row['target_speed_mps']) for row in valid
                  if row.get('target_speed_mps') not in ('',None)]
    return {'samples':len(valid),'duration_s':float(rows[-1]['elapsed_s']),
            'cte_rmse_m':math.sqrt(statistics.mean(e*e for e in errors)),
            'cte_p95_m':percentile(errors,.95),'cte_max_m':max(errors),
            'speed_mean_mps':statistics.mean(speeds),'speed_max_mps':max(speeds),
            'speed_rmse_mps':math.sqrt(statistics.mean(e*e for e in speed_errors)) if speed_errors else None,
            'slowdowns':count_slowdowns(speeds),
            'completed':rows[-1]['reason']=='destination reached',
            'collision_reported':any('collision' in (r.get('reason') or '') for r in rows),
            'last_reason':rows[-1]['reason']}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('logs',type=Path,nargs='+')
    parser.add_argument('--output',type=Path,default=Path('tracking_report'))
    args=parser.parse_args()
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig,axes=plt.subplots(1,3,figsize=(16,5))
    summaries={}
    for path in args.logs:
        rows=load(path)
        summary=summarize(rows);summaries[str(path)]=summary
        print(path.name,json.dumps(summary,ensure_ascii=False))
        valid=[r for r in rows if r.get('cte_m') not in ('',None)]
        label=path.stem
        axes[0].plot([float(r['x_m']) for r in valid],[float(r['z_m']) for r in valid],label=label)
        reference=path.with_name(path.stem+'_reference.csv')
        if reference.exists():
            ref=load(reference)
            axes[0].plot([float(r['x_m']) for r in ref],[float(r['z_m']) for r in ref],'k--',lw=.8)
        t=[float(r['elapsed_s']) for r in valid]
        axes[1].plot(t,[float(r['cte_m']) for r in valid],label=label)
        line,=axes[2].plot(t,[float(r['speed_mps']) for r in valid],label=label)
        targets=[(x,float(r['target_speed_mps'])) for x,r in zip(t,valid) if r.get('target_speed_mps') not in ('',None)]
        if targets:
            axes[2].plot(*zip(*targets),'--',c=line.get_color(),lw=.8)
    axes[0].set(xlabel='X (m)',ylabel='Z (m)',title='Reference (dashed) / observed trajectory',aspect='equal')
    axes[1].set(xlabel='Time (s)',ylabel='Signed cross-track error (m)')
    axes[2].set(xlabel='Time (s)',ylabel='Speed (m/s)',title='Target (dashed) / measured speed')
    for ax in axes:ax.grid(alpha=.2)
    axes[0].legend(fontsize=6)
    fig.tight_layout()
    args.output.parent.mkdir(parents=True,exist_ok=True)
    fig.savefig(str(args.output)+'.png',dpi=160)
    Path(str(args.output)+'.json').write_text(json.dumps(summaries,indent=2),encoding='utf8')


if __name__=='__main__':
    main()
