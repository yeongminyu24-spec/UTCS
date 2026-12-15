"""Create local HTML and Excel-compatible CSV comparisons of simulation logs."""
import argparse
import csv
from datetime import datetime
from html import escape
from pathlib import Path

from experiment_metrics import METRICS, collect_runs, group_runs

LOGS = Path(__file__).resolve().parents[1] / "driving_logs"
NAMES = {"astar": "A*", "hybrid_astar": "Hybrid A*", "dijkstra": "Dijkstra", "unknown": "미기록"}
LABELS = {
    "route": "경로", "stage": "구간", "target": "설정 속도 (m/s)", "planner": "알고리즘",
    "runs": "도착 건수", "measured": "속도 기록 건수", "plan": "계획 (초)", "drive": "주행 (초)",
    "mean_target": "평균 목표 (m/s)", "mean_speed": "평균 실측 (m/s)", "max_speed": "최고 실측 (m/s)",
    "stops": "STOP 구간 (회)", "cte_rmse": "경로 RMSE (m)", "error": "도착 오차 (m)",
    "total": "명령부터 도착까지 누적 (초)", "arrived": "도착 시각 (KST)", "run_id": "실험 ID",
    "log": "주행 로그", "repeats": "반복 수", "status": "상태", "expanded": "탐색 상태 수",
    "search_ms": "탐색 중앙값 (ms)", "length_m": "탐색 경로 길이 (m)",
}
CONDITIONS = ("route", "stage", "target", "planner")
SUMMARY = CONDITIONS + ("runs", "measured") + METRICS
DETAIL = CONDITIONS + METRICS + ("arrived", "run_id", "log")
SEARCH = ("route", "planner", "search_ms", "length_m", "expanded", "repeats", "status")


def display(key, value):
    if value is None or value == "":
        return ""
    if key == "planner":
        return NAMES.get(value, value)
    if isinstance(value, float):
        return f"{value:.4f}".rstrip("0").rstrip(".")
    return str(value)


def write_csv(path, keys, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow([LABELS[key] for key in keys])
        for row in rows:
            values = [display(key, row.get(key)) for key in keys]
            writer.writerow(["'" + v if v.startswith(("=", "+", "-", "@")) else v for v in values])


def table(keys, rows):
    if not rows:
        return "<p>아직 기록이 없습니다.</p>"
    head = "".join(f"<th>{LABELS[key]}</th>" for key in keys)
    body = []
    for row in rows:
        cells = []
        for key in keys:
            value = escape(display(key, row.get(key))) or "—"
            if key == "mean_speed" and row.get(key) is not None and row["target"] > 0:
                pct = max(0, min(100, row[key] * 100 / row["target"]))
                value += f'<div class="meter"><i style="width:{pct:.1f}%"></i></div>'
            cells.append(f"<td>{value}</td>")
        body.append(f'<tr data-route="{int(row["route"])}">{"".join(cells)}</tr>')
    return (f'<div class="scroll"><table><thead><tr>{head}</tr></thead>'
            f'<tbody>{"".join(body)}</tbody></table></div>'
            '<p hidden>선택한 경로의 기록이 없습니다.</p>')


STYLE = """
*{box-sizing:border-box}body{margin:0;background:#f3f6fa;color:#16304b;
font:15px/1.6 "Malgun Gothic",sans-serif;font-variant-numeric:tabular-nums}
main{max-width:1520px;margin:auto;padding:3vw}h1{margin:5px 0 14px;font-size:30px}
h2{margin:0;font-size:19px}small{color:#14746c;font-weight:bold;letter-spacing:1px}
section{margin:18px 0;padding:22px;background:white;border:1px solid #dfE6ee;border-radius:14px}
a{color:#1560a6;margin-left:15px}p{margin:8px 0 14px;color:#486177;font-size:14px}
select{font:inherit;border:1px solid #becfdc;background:white;padding:5px 14px;border-radius:6px}
.scroll{overflow:auto}table{border-collapse:collapse;width:100%;font-size:14px}
th,td{text-align:right;padding:11px 10px;border-bottom:1px solid #e8eef3}
th{background:#edf3f8;color:#405975;min-width:70px;font-size:13px;word-break:keep-all}
td{white-space:nowrap}tr:hover{background:#f1fbfa}td:first-child,td:nth-child(4){font-weight:bold}
.meter{height:4px;margin-top:4px;background:#e0eeed;border-radius:3px}
i{display:block;background:#038578;height:100%}summary{cursor:pointer;font-weight:bold}
"""


def report_html(summary, runs, notes, searches, timestamp):
    choices = sorted({int(r["route"]) for r in runs + searches})
    options = "".join(f'<option value="{r}">{r}번</option>' for r in choices)
    warnings = "".join(f"<li>{escape(note)}</li>" for note in notes)
    search_section = ""
    if searches:
        search_section = f"""
        <section><h2>오프라인 탐색 시간</h2>
        <p>{timestamp} 측정 · Country Road의 동일한 격자에서 탐색만 측정했습니다.
        지도 준비와 후처리는 제외합니다. 다익스트라와 A*는 격자 칸을, Hybrid A*는 방향을 포함한 상태를 셉니다.
        도착 판정과 회전 조건이 달라 경로 길이는 참고값입니다.</p>
        {table(SEARCH, searches)}</section>"""
    return f"""<!doctype html><html lang="ko"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <title>경로 계획 실험 비교</title><style>{STYLE}</style>
    <main><small>COUNTRY ROAD · {datetime.now():%Y-%m-%d %H:%M}</small>
    <h1>경로 계획 실험 비교</h1>
    <label>경로 선택 <select id="route"><option value="">전체</option>{options}</select></label>
    <a href="summary.csv">평균 CSV</a><a href="runs.csv">개별 기록 CSV</a>
    {'<a href="search.csv">탐색 CSV</a>' if searches else ''}
    <section><h2>도착한 구간별 주행 평균</h2>
    <p>경로와 구간, 설정 속도가 같은 행을 비교하세요. 막대는 설정 속도 대비 평균 실측 속도입니다.
    기록이 없는 값은 — 로 표시합니다.</p>
    {table(SUMMARY, summary)}
    <p>계획 시간에는 경로 준비와 후처리가 포함됩니다. 주행 시간은 구간 시작부터 도착까지입니다.
    4번 경로의 누적 시간은 최초 명령부터 해당 구간 도착까지입니다.</p>
    <p>평균 목표는 주행 중 바뀐 목표 속도의 평균입니다. 최고 실측은 각 실험의 최고 속도를 평균한 값입니다.
    STOP은 마지막 도착 정지를 제외한 연속 제동 명령 구간입니다. 경로 RMSE는 경로에서 벗어난 거리의 제곱평균제곱근입니다.</p>
    <ul>{warnings}</ul></section>
    {search_section}
    <section><details><summary>개별 주행 기록 · {len(runs)}건</summary>{table(DETAIL, runs)}</details></section>
    </main><script>
    document.querySelector('select').onchange = function() {{
      document.querySelectorAll('.scroll').forEach(panel => {{
        panel.querySelectorAll('tbody tr').forEach(row => {{
          row.hidden = this.value !== '' && row.dataset.route !== this.value;
        }});
        panel.hidden = !panel.querySelector('tbody tr:not([hidden])');
        panel.nextElementSibling.hidden = !panel.hidden;
      }});
    }};
    </script></html>"""


def generate(folder, repeats=0):
    runs, notes = collect_runs(folder)
    summary = group_runs(runs)
    output = folder / "comparison"
    output.mkdir(parents=True, exist_ok=True)
    cache = output / "search.csv"
    searches, timestamp = [], ""
    if repeats:
        from benchmark_search import benchmark
        searches = benchmark(repeats)
        write_csv(cache, SEARCH, searches)
    elif cache.is_file():
        with cache.open(encoding="utf-8-sig", newline="") as stream:
            searches = [dict(zip(SEARCH, row)) for row in list(csv.reader(stream))[1:]]
    if searches:
        timestamp = datetime.fromtimestamp(cache.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
    write_csv(output / "summary.csv", SUMMARY, summary)
    write_csv(output / "runs.csv", DETAIL, runs)
    report = output / "index.html"
    report.write_text(report_html(summary, runs, notes, searches, timestamp), encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--logs", type=Path, default=LOGS)
    parser.add_argument("--benchmark", type=int, metavar="N",
                        help="Re-measure offline searches N times per route and planner")
    args = parser.parse_args()
    if args.benchmark is not None and args.benchmark < 1:
        parser.error("--benchmark must be positive")
    print(generate(args.logs, args.benchmark))


if __name__ == "__main__":
    main()
