"""One-shot forward movement test for the local Tank Challenge simulator."""

import math
import time

from flask import Flask, jsonify, request

app = Flask(__name__)

MOVE_WEIGHT = 0.35
DISTANCE_LIMIT = 2.0
TIME_LIMIT = 4.0
GOAL_TIME_LIMIT = 12.0
GOAL_TOLERANCE = 0.30
MAX_GOAL_DISTANCE = 10.0
MAX_SIDE_ERROR = 0.65
HEADING_MAX_AGE = 2.5
ARRIVAL_RADIUS = 0.85

state = {
    "phase": "idle",
    "reason": None,
    "requests": 0,
    "position": None,
    "start": None,
    "started_at": None,
    "distance": 0.0,
    "goal": None,
    "active_goal": None,
    "heading": None,
    "heading_at": None,
    "steering_sign": 1,
    "turn_sample": None,
    "brake_next": True,
    "use_heading": False,
}


def read_position(payload):
    if not isinstance(payload, dict) or not isinstance(payload.get("position"), dict):
        return None
    position = payload["position"]
    values = [position.get(axis) for axis in ("x", "y", "z")]
    if not all(type(value) in (int, float) and math.isfinite(value) for value in values):
        return None
    return dict(zip(("x", "y", "z"), values))


def action(command, weight=1.0, steering="", steering_weight=0.0):
    return jsonify(
        moveWS={"command": command, "weight": weight},
        moveAD={"command": steering, "weight": steering_weight},
        turretQE={"command": "", "weight": 0.0},
        turretRF={"command": "", "weight": 0.0},
        fire=False,
    )


def stop(reason):
    state.update(phase="stopped", reason=reason)
    print(f"STOP: {reason}; displacement={state['distance']:.3f}", flush=True)


@app.get("/")
def status():
    return jsonify(
        phase=state["phase"],
        reason=state["reason"],
        action_requests=state["requests"],
        start_position=state["start"],
        latest_position=state["position"],
        displacement=state["distance"],
        destination=state["goal"],
        active_destination=state["active_goal"],
        body_heading_degrees=state["heading"],
        heading_fresh=heading_fresh(),
        steering_sign=state["steering_sign"],
    )


@app.post("/set_destination")
def set_destination():
    payload = request.get_json(silent=True)
    raw = payload.get("destination") if isinstance(payload, dict) else None
    try:
        x, y, z = map(float, raw.split(","))
        if not all(math.isfinite(value) for value in (x, y, z)):
            raise ValueError
    except (AttributeError, ValueError):
        return jsonify(status="ERROR", message="Expected destination as x,y,z"), 400

    if state["phase"] in ("armed", "moving"):
        stop("destination changed")
    state["goal"] = {"x": x, "y": y, "z": z}
    print(f"Destination received: {state['goal']}", flush=True)
    return jsonify(status="OK", destination=state["goal"])


@app.post("/update_position")
def update_position():
    return jsonify(status="OK")


@app.post("/update_obstacle")
def update_obstacle():
    return jsonify(status="success")


def heading_fresh():
    return state["heading_at"] is not None and time.monotonic() - state["heading_at"] < HEADING_MAX_AGE


def signed_angle(angle):
    return (angle + 180.0) % 360.0 - 180.0


def follow_clicked_goal(position, goal):
    if not heading_fresh():
        stop("body heading updates stopped")
        return action("STOP")

    dx = goal["x"] - position["x"]
    dz = goal["z"] - position["z"]
    remaining = math.hypot(dx, dz)
    if remaining <= ARRIVAL_RADIUS:
        stop("destination reached")
        return action("STOP")
    if time.monotonic() - state["started_at"] >= 150.0:
        stop("destination time limit reached")
        return action("STOP")

    heading = state["heading"]
    turn_sample = state["turn_sample"]
    if turn_sample is not None:
        previous_heading, previous_steering = turn_sample
        rotation = signed_angle(heading - previous_heading)
        if abs(rotation) >= 1.0:
            expected_sign = 1 if previous_steering == "D" else -1
            state["steering_sign"] = expected_sign if rotation > 0 else -expected_sign
            state["turn_sample"] = None

    desired = math.degrees(math.atan2(dx, dz))
    error = signed_angle(desired - heading)
    if remaining < 7.0:
        # Stop between short pulses so the next position reflects the last pulse.
        if state["brake_next"]:
            state["brake_next"] = False
            state["turn_sample"] = None
            return action("STOP")
        state["brake_next"] = True
        if abs(error) > 14.0:
            steering = "D" if error > 0 else "A"
            return action("STOP", steering=steering, steering_weight=min(0.42, max(0.26, abs(error) / 115)))
        return action("W", min(0.25, max(0.12, remaining / 12.0)))

    state["brake_next"] = True
    steering = ""
    weight = 0.0
    if abs(error) > 3.0:
        steering = "D" if error * state["steering_sign"] > 0 else "A"
        weight = min(0.55, max(0.15, abs(error) / 85.0))
        if state["turn_sample"] is None or state["turn_sample"][1] != steering:
            state["turn_sample"] = (heading, steering)
    else:
        state["turn_sample"] = None

    if abs(error) > 14.0:
        return action("STOP", steering=steering, steering_weight=weight)

    speed = min(0.65, max(0.22, remaining / 24.0))
    return action("W", speed, steering=steering, steering_weight=weight)


@app.post("/arm")
def arm():
    if state["phase"] in ("armed", "moving"):
        return jsonify(status="already active"), 409
    if state["position"] is None:
        return jsonify(status="waiting for a simulator position"), 409
    goal = state["goal"]
    use_heading = goal is not None and heading_fresh()
    if goal is not None and not use_heading:
        current = state["position"]
        forward = goal["z"] - current["z"]
        sideways = abs(goal["x"] - current["x"])
        if not (GOAL_TOLERANCE < forward <= MAX_GOAL_DISTANCE and sideways <= GOAL_TOLERANCE):
            return jsonify(status="enable Log Mode to use the clicked destination"), 409

    state.update(
        phase="armed", reason=None, start=None, started_at=None,
        distance=0.0, active_goal=goal, use_heading=use_heading, turn_sample=None, brake_next=True,
    )
    print(f"Armed for one short forward run. Goal: {goal}", flush=True)
    return jsonify(status="armed")


@app.post("/stop")
def cancel():
    stop("manual stop")
    return status()


@app.get("/init")
def init():
    state.update(
        phase="idle", position=None, reason=None, start=None, started_at=None,
        distance=0.0, goal=None, active_goal=None,
        heading=None, heading_at=None, steering_sign=1, turn_sample=None,
        use_heading=False,
    )
    return jsonify(
        startMode="start",
        blStartX=60,
        blStartY=10,
        blStartZ=27.23,
        rdStartX=59,
        rdStartY=10,
        rdStartZ=280,
        trackingMode=False,
        detectMode=False,
        logMode=False,
        stereoCameraMode=False,
        enemyTracking=False,
        saveSnapshot=False,
        saveLog=False,
        saveLidarData=False,
        lux=30000,
        destoryObstaclesOnHit=False,
    )


@app.get("/start")
def start():
    return jsonify(control="")


@app.post("/info")
def info():
    payload = request.get_json(silent=True)
    heading = payload.get("playerBodyX") if isinstance(payload, dict) else None
    if type(heading) in (int, float) and math.isfinite(heading):
        if state["heading"] is None:
            print(f"Simulator body heading received: {heading}", flush=True)
        state.update(heading=heading % 360.0, heading_at=time.monotonic())
    return jsonify(status="success", control="")


@app.post("/collision")
def collision():
    if state["phase"] in ("armed", "moving"):
        stop("collision reported by simulator")
    return jsonify(status="success")


@app.post("/get_action")
def get_action():
    state["requests"] += 1
    position = read_position(request.get_json(silent=True))
    if position is None:
        state["position"] = None
        if state["phase"] in ("armed", "moving"):
            stop("missing or invalid simulator position")
        return action("STOP")

    if state["position"] is None:
        print(f"Simulator position received: {position}", flush=True)
    state["position"] = position
    if state["phase"] == "armed":
        state.update(phase="moving", start=position, started_at=time.monotonic())
        print(f"Forward trial started at {position}", flush=True)

    if state["phase"] == "moving":
        # Measure displacement from the starting position on the empty test map.
        start_position = state["start"]
        state["distance"] = math.dist(position.values(), start_position.values())
        goal = state["active_goal"]
        if state["use_heading"]:
            return follow_clicked_goal(position, goal)
        if goal is not None:
            remaining = goal["z"] - position["z"]
            sideways = abs(goal["x"] - position["x"])
            if sideways > MAX_SIDE_ERROR or position["z"] < start_position["z"] - GOAL_TOLERANCE:
                stop("left the straight test line")
            elif remaining <= GOAL_TOLERANCE:
                error = math.hypot(sideways, remaining)
                stop("destination reached" if error <= MAX_SIDE_ERROR else "passed destination")
            elif time.monotonic() - state["started_at"] >= GOAL_TIME_LIMIT:
                stop("destination time limit reached")
            else:
                return action("W", MOVE_WEIGHT if remaining > 1.4 else 0.15)
        elif state["distance"] >= DISTANCE_LIMIT:
            stop("displacement limit reached")
        elif time.monotonic() - state["started_at"] >= TIME_LIMIT:
            stop("time limit reached")
        else:
            return action("W", MOVE_WEIGHT)

    return action("STOP")


if __name__ == "__main__":
    print("Waiting for simulator on http://127.0.0.1:5000/.", flush=True)
    app.run(host="127.0.0.1", port=5000, threaded=False)
