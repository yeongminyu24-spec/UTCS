"""One-shot forward movement test for the local Tank Challenge simulator."""

import json
import argparse
import math
import time

from flask import Flask, jsonify, request

from plan_wall_route import WAYPOINT_RADIUS, reached_waypoint
from path_follower import FollowerConfig, PurePursuit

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
ROUTE_CRUISE_WEIGHT = 0.65
ROUTE_CRAWL_WEIGHT = 0.075
STRAIGHT_TURN_DEGREES = 12.0
ROUTE_PIVOT_DEGREES = 75.0
ROUTE_LOOKAHEAD = 2.5
MAX_EXTRA_LOOKAHEAD = 1.0
TURN_PREVIEW_DISTANCE = 12.0
MOTION_MIN_INTERVAL = 0.08
MOTION_MAX_INTERVAL = 2.5
BRAKE_REACTION_SECONDS = 0.8
BRAKE_DECELERATION = 2.0
STOPPED_SPEED = 0.25
APPROACH_LOG_DISTANCE = 35.0

state = {
    "phase": "idle",
    "reason": None,
    "requests": 0,
    "position": None,
    "telemetry_position": None,
    "start": None,
    "started_at": None,
    "distance": 0.0,
    "goal": None,
    "active_goal": None,
    "route": [],
    "route_index": 0,
    "motion_sample": None,
    "velocity": (0.0, 0.0),
    "reported_speed": None,
    "final_stop": False,
    "approach": None,
    "heading": None,
    "heading_at": None,
    "steering_sign": 1,
    "turn_sample": None,
    "brake_next": True,
    "use_heading": False,
    "control_profile": "default",
    "progress_sample": None,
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
    forward_weight = min(1.0, 2.0 * weight) if command == "W" else weight
    turn_weight = min(1.0, 2.0 * steering_weight)
    return jsonify(
        moveWS={"command": command, "weight": forward_weight},
        moveAD={"command": steering, "weight": turn_weight},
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
        latest_position=state["position"] or state["telemetry_position"],
        displacement=state["distance"],
        destination=state["goal"],
        active_destination=state["active_goal"],
        route_index=state["route_index"],
        route_size=len(state["route"]),
        final_approach=state["approach"],
        body_heading_degrees=state["heading"],
        heading_fresh=heading_fresh(),
        steering_sign=state["steering_sign"],
        tracking=state.get("tracking"),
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


def bearing(origin, target):
    return math.degrees(math.atan2(target["x"] - origin["x"], target["z"] - origin["z"]))


def upcoming_turn_angle(origin, route, index):
    waypoint = route[index]
    if (origin["x"], origin["z"]) == (waypoint["x"], waypoint["z"]):
        return 0.0
    incoming = bearing(origin, waypoint)
    preview = TURN_PREVIEW_DISTANCE
    turn = 0.0
    for following in route[index + 1:]:
        length = math.hypot(following["x"] - waypoint["x"], following["z"] - waypoint["z"])
        if not length:
            continue
        turn = max(turn, abs(signed_angle(bearing(waypoint, following) - incoming)))
        preview -= length
        if preview <= 0:
            break
        waypoint = following
    return turn


def route_speed_limit(remaining, turn_angle):
    if turn_angle is None:
        return max(ROUTE_CRAWL_WEIGHT, min(ROUTE_CRUISE_WEIGHT, remaining / 48.0))
    if turn_angle <= STRAIGHT_TURN_DEGREES:
        return ROUTE_CRUISE_WEIGHT
    severity = min(1.0, turn_angle / 90.0)
    braking_distance = 18.0 + 24.0 * severity
    corner_speed = max(ROUTE_CRAWL_WEIGHT, 0.26 * (1.0 - severity))
    approach = min(1.0, max(0.0, (remaining - WAYPOINT_RADIUS) / (braking_distance - WAYPOINT_RADIUS)))
    return corner_speed + (ROUTE_CRUISE_WEIGHT - corner_speed) * approach ** (1.0 + severity)


def follow_clicked_goal(position, goal, *, route_limit=None, steer_to=None):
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

    desired = bearing(position, goal if steer_to is None else steer_to)
    error = signed_angle(desired - heading)
    if remaining < 7.0 and route_limit is None:
        # Stop between short pulses so the next position reflects the last pulse.
        if state["brake_next"]:
            state["brake_next"] = False
            state["turn_sample"] = None
            return action("STOP")
        state["brake_next"] = True
        if abs(error) > 14.0:
            steering = "D" if error > 0 else "A"
            steering_weight = min(0.55, max(0.30, abs(error) / 100))
            return action("STOP", steering=steering, steering_weight=steering_weight)
        return action("W", min(0.16, max(0.075, remaining / 40.0)))

    state["brake_next"] = True
    steering = ""
    weight = 0.0
    if abs(error) > 3.0:
        steering = "D" if error * state["steering_sign"] > 0 else "A"
        if route_limit is None:
            weight = min(0.55, max(0.15, abs(error) / 85.0))
        else:
            weight = min(0.55, max(0.05, abs(error) / 100.0))
        if state["turn_sample"] is None or state["turn_sample"][1] != steering:
            state["turn_sample"] = (heading, steering)
    else:
        state["turn_sample"] = None

    pivot_limit = 14.0 if route_limit is None else ROUTE_PIVOT_DEGREES
    if abs(error) > pivot_limit:
        return action("STOP", steering=steering, steering_weight=weight)

    speed = min(0.65, remaining / 48.0)
    if route_limit is not None:
        alignment = math.cos(math.radians(error))
        speed = min(route_limit, 0.5) * max(0.2, alignment * alignment)
    return action("W", speed, steering=steering, steering_weight=weight)


def route_velocity(position, now):
    previous = state["motion_sample"]
    if previous is not None:
        previous_time, previous_x, previous_z = previous
        elapsed = now - previous_time
        if elapsed < MOTION_MIN_INTERVAL:
            return state["velocity"]
        if elapsed <= MOTION_MAX_INTERVAL:
            state["velocity"] = (
                (position["x"] - previous_x) / elapsed,
                (position["z"] - previous_z) / elapsed,
            )
        else:
            state["velocity"] = (0.0, 0.0)
    state["motion_sample"] = (now, position["x"], position["z"])
    return state["velocity"]


def follow_final_goal(position, origin, goal, velocity, remaining):
    dx = goal["x"] - position["x"]
    dz = goal["z"] - position["z"]
    speed = math.hypot(*velocity)
    approach_speed = max(0.0, (dx * velocity[0] + dz * velocity[1]) / remaining) if remaining else 0.0
    braking_distance = BRAKE_REACTION_SECONDS * approach_speed + approach_speed ** 2 / (2 * BRAKE_DECELERATION)
    leg_x, leg_z = goal["x"] - origin["x"], goal["z"] - origin["z"]
    passed = (leg_x != 0 or leg_z != 0) and dx * leg_x + dz * leg_z < 0

    if state["final_stop"] or remaining <= ARRIVAL_RADIUS or passed:
        state["final_stop"] = True
        if speed <= STOPPED_SPEED:
            stop("destination reached" if remaining <= ARRIVAL_RADIUS else "passed destination")
        decision = "settle"
        response = action("STOP")
    elif approach_speed > STOPPED_SPEED and braking_distance >= remaining - ARRIVAL_RADIUS / 2:
        decision = "brake"
        response = action("STOP")
    else:
        decision = "approach"
        limit = route_speed_limit(remaining, None)
        if braking_distance > 0:
            usable_distance = max(ARRIVAL_RADIUS / 2, remaining - ARRIVAL_RADIUS / 2)
            margin = max(0.2, min(1.0, (1.0 - braking_distance / usable_distance) / 0.55))
            limit *= margin
        response = follow_clicked_goal(position, goal, route_limit=limit)

    if remaining <= APPROACH_LOG_DISTANCE or decision != "approach":
        movement = response.get_json()["moveWS"]
        sample = {
            "elapsed_s": round(time.monotonic() - state["started_at"], 3),
            "x": position["x"],
            "z": position["z"],
            "speed_mps": round(speed, 3),
            "reported_speed": state["reported_speed"],
            "remaining_m": round(remaining, 3),
            "estimated_stop_m": round(braking_distance, 3),
            "command": movement["command"],
            "weight": movement["weight"],
            "decision": decision,
            "reason": state["reason"],
        }
        state["approach"] = sample
        print("Final approach:", json.dumps(sample, separators=(",", ":")), flush=True)
    return response


def lookahead_point(position, origin, route, index, velocity):
    first = route[index]
    dx, dz = first["x"] - origin["x"], first["z"] - origin["z"]
    squared_length = dx * dx + dz * dz
    progress = 0.0
    if squared_length:
        progress = ((position["x"] - origin["x"]) * dx + (position["z"] - origin["z"]) * dz) / squared_length
        progress = min(1.0, max(0.0, progress))
    x, z = origin["x"] + progress * dx, origin["z"] + progress * dz
    remaining = ROUTE_LOOKAHEAD + min(MAX_EXTRA_LOOKAHEAD, math.hypot(*velocity) * 0.15)
    for target in route[index:]:
        dx, dz = target["x"] - x, target["z"] - z
        length = math.hypot(dx, dz)
        if length > remaining:
            ratio = remaining / length
            return {"x": x + dx * ratio, "z": z + dz * ratio}
        remaining -= length
        x, z = target["x"], target["z"]
    return route[-1]


def follow_route(position):
    route = state["route"]
    if not heading_fresh():
        stop("body heading updates stopped")
        return action("STOP")
    velocity = route_velocity(position, time.monotonic())
    if state.get("control_profile") == "pure_pursuit":
        return follow_pure_pursuit(position, velocity)
    while state["route_index"] < len(route) - 1:
        index = state["route_index"]
        goal = route[index]
        origin = state["start"] if index == 0 else route[index - 1]
        if not reached_waypoint(
            (position["x"], position["z"]),
            (origin["x"], origin["z"]),
            (goal["x"], goal["z"]),
        ):
            break
        state["route_index"] += 1
        state.update(started_at=time.monotonic(), turn_sample=None)

    index = state["route_index"]
    goal = route[index]
    origin = state["start"] if index == 0 else route[index - 1]
    remaining = math.hypot(position["x"] - goal["x"], position["z"] - goal["z"])
    state["active_goal"] = goal
    if index == len(route) - 1:
        if time.monotonic() - state["started_at"] >= 150.0:
            stop("destination time limit reached")
            return action("STOP")
        return follow_final_goal(position, origin, goal, velocity, remaining)
    turn_angle = upcoming_turn_angle(origin, route, index)
    aim = lookahead_point(position, origin, route, index, velocity)
    return follow_clicked_goal(
        position, goal, route_limit=route_speed_limit(remaining, turn_angle), steer_to=aim,
    )


def follow_pure_pursuit(position, velocity):
    now = time.monotonic()
    dt = now-state.get("tracking_time", now)
    state["tracking_time"] = now
    result = state["tracker"].update((position["x"], position["z"]),
                                     math.radians(state["heading"]), math.hypot(*velocity), dt)
    state["tracking"] = result
    state["route_index"] = min(len(state["route"])-1, result["path_index"])
    state["active_goal"] = {"x":result["lookahead_x"], "z":result["lookahead_z"], "y":position["y"]}
    sample=state.get("progress_sample")
    if sample is None or result["progress_m"] > sample[1]+.5:
        state["progress_sample"]=(now,result["progress_m"])
    elif now-sample[0]>20:
        stop("no path progress for 20 seconds")
    if result["done"]:
        stop("destination reached")
    elif abs(result["cte_m"])>3:
        stop("cross-track error exceeds 3 m")
    if state["phase"] == "stopped":
        return action("STOP")
    steering=result["steering"]
    # action() doubles weights. The tracker already returns final normalised effort.
    return action(result["command"], result["weight"]/2 if result["command"]=="W" else 1,
                  "D" if steering>0 else "A" if steering<0 else "", abs(steering)/2)


@app.post("/drive_route")
def drive_route():
    payload = request.get_json(silent=True)
    raw_points = payload.get("waypoints") if isinstance(payload, dict) else None
    if not isinstance(raw_points, list) or not raw_points:
        return jsonify(status="expected a nonempty waypoints array"), 400
    profile = payload.get("control_profile", "default")
    sign = payload.get("steering_sign", 1)
    if profile not in ("default", "pure_pursuit") or type(sign) is not int or sign not in (-1, 1):
        return jsonify(status="invalid control profile or steering sign"), 400
    if state["phase"] in ("armed", "moving"):
        return jsonify(status="already active"), 409
    position = state["position"]
    if position is None or not heading_fresh():
        return jsonify(status="waiting for simulator position and heading"), 409

    route = []
    for point in raw_points:
        coords = read_position({"position": point})
        if coords is None:
            return jsonify(status="invalid waypoint"), 400
        route.append(coords)
    tracker = None
    if profile == "pure_pursuit":
        try:
            settings = payload.get("follower_config", {})
            config = FollowerConfig(**dict(settings, steering_sign=sign))
            tracker = PurePursuit([(position["x"],position["z"])] + [(p["x"],p["z"]) for p in route], config)
            recovery_until=payload.get("recovery_until_m",0)
            if type(recovery_until) not in (int,float) or not math.isfinite(recovery_until) or not 0<=recovery_until<=tracker.path.s[-1]+1e-6:
                raise ValueError("Invalid recovery distance")
            tracker.recovery_until=recovery_until
        except (ValueError, TypeError) as error:
            return jsonify(status=str(error)), 400
    state.update(
        phase="armed", reason=None, start=None, started_at=None, distance=0.0,
        route=route, route_index=0, active_goal=route[0], goal=route[-1],
        motion_sample=None, velocity=(0.0, 0.0), final_stop=False, approach=None,
        use_heading=True, turn_sample=None, brake_next=True,
        control_profile=profile, steering_sign=sign, progress_sample=None,
        tracker=tracker, tracking=None, tracking_time=time.monotonic(),
    )
    return jsonify(status="armed", route_size=len(route), control_profile=profile)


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
        route=[], route_index=0,
    )
    print(f"Armed for one short forward run. Goal: {goal}", flush=True)
    return jsonify(status="armed")


@app.post("/stop")
def cancel():
    payload=request.get_json(silent=True)
    stop("recovery brake" if isinstance(payload,dict) and payload.get("recovery") is True else "manual stop")
    return status()


@app.get("/init")
def init():
    state.update(
        phase="idle", position=None, telemetry_position=None, reason=None, start=None, started_at=None,
        distance=0.0, goal=None, active_goal=None, route=[], route_index=0,
        heading=None, heading_at=None, steering_sign=1, turn_sample=None,
        motion_sample=None, velocity=(0.0, 0.0), reported_speed=None, final_stop=False, approach=None,
        use_heading=False,
        control_profile="default", progress_sample=None,
        tracker=None, tracking=None,
    )
    return jsonify(
        startMode="start",
        blStartX=app.config.get("SPAWN_XZ", (60, 27.23))[0],
        blStartY=10,
        blStartZ=app.config.get("SPAWN_XZ", (60, 27.23))[1],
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
    if not isinstance(payload, dict):
        return jsonify(status="success", control="")
    state["telemetry_position"] = read_position({"position": payload.get("playerPos")})
    speed = payload.get("playerSpeed")
    state["reported_speed"] = speed if type(speed) in (int, float) and math.isfinite(speed) else None
    heading = payload.get("playerBodyX")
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
        if state["route"]:
            return follow_route(position)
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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", nargs=2, type=float, metavar=("X", "Z"), default=(60, 27.23))
    args = parser.parse_args()
    if not all(math.isfinite(v) and 4 <= v <= 296 for v in args.start):
        parser.error("Start coordinates must be finite and between 4 and 296 m.")
    app.config["SPAWN_XZ"] = tuple(args.start)
    print(f"Reset spawn X={args.start[0]}, Z={args.start[1]}", flush=True)
    print("Waiting for simulator on http://127.0.0.1:5000/.", flush=True)
    app.run(host="127.0.0.1", port=5000, threaded=True)
