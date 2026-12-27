"""
Loop-line tracker (Yamanote): every train's position on the loop, plus
timetable-based minutes-to-station for one tracked train.

ODPT renumbers each Yamanote train when it passes Osaki (1700G -> 1800G);
the TrainTimetable's nextTrainTimetable link is used to follow it across laps.
"""
import time
from datetime import datetime, timedelta
from typing import Optional

from line_data import LINES, YAMANOTE_LOOP, YAMANOTE_TRANSFERS
from odpt_client import ODPT_CHALLENGE_BASE, JST

LOOP_LINES = {"JY": {"odpt": "JR-East.Yamanote", "stations": YAMANOTE_LOOP}}
N = len(YAMANOTE_LOOP)
STEP = {"inner": 1, "outer": -1}   # JY numbering runs in the InnerLoop direction
DEMO_MIN_PER_STATION = 2
ARRIVING_SEC = 70   # timetables list departures, so this is ~40 s before the doors open
MAJOR = ("Tokyo", "Ueno", "Ikebukuro", "Shinjuku", "Shibuya", "Shinagawa")

_IDX = {row[0]: i for i, row in enumerate(YAMANOTE_LOOP)}
_timetables: dict = {}   # train number -> (fetched_at, [timetable dicts])
_TT_TTL = 6 * 3600


def _idx(odpt_station: Optional[str]) -> Optional[int]:
    return _IDX.get((odpt_station or "").rsplit(".", 1)[-1])


def _stations_payload() -> list:
    out = []
    for key, code, abbr, sid, en, ja, kana in YAMANOTE_LOOP:
        out.append({"code": code, "abbr": abbr, "id": sid, "name_en": en, "name_ja": ja,
                    "name_kana": kana, "transfers": YAMANOTE_TRANSFERS.get(key, [])})
    return out


def _next_idx(t: dict) -> int:
    return t["to_idx"] if t["to_idx"] is not None else t["from_idx"]


def _steps(frm: int, to: int, direction: str) -> int:
    return ((to - frm) * STEP[direction]) % N


def _bound_for(next_idx: int, direction: str) -> list:
    """Next two major stations after the next stop, like the in-train displays."""
    out = []
    for k in range(1, N):
        i = (next_idx + k * STEP[direction]) % N
        if YAMANOTE_LOOP[i][0] in MAJOR:
            out.append(i)
            if len(out) == 2:
                break
    return out


# ── Live data ────────────────────────────────────────────────────────────────

async def _live_trains(client) -> list:
    raw = await client._get_trains_for_railway("odpt.Railway:JR-East.Yamanote")
    trains = []
    for t in raw:
        frm = _idx(t.get("odpt:fromStation"))
        if frm is None:
            continue
        trains.append({
            "train_number": t.get("odpt:trainNumber", ""),
            "direction": "inner" if (t.get("odpt:railDirection") or "").endswith("InnerLoop") else "outer",
            "from_idx": frm,
            "to_idx": _idx(t.get("odpt:toStation")),
            "delay_min": (t.get("odpt:delay") or 0) // 60,
            "cars": t.get("odpt:carComposition"),
            "_as_of": datetime.fromisoformat(t["dc:date"]) if t.get("dc:date") else None,
        })
    return trains


async def _timetables_for(client, number: str) -> list:
    hit = _timetables.get(number)
    if hit and time.time() - hit[0] < _TT_TTL:
        return hit[1]
    data = await client._get("odpt:TrainTimetable",
                             {"odpt:railway": "odpt.Railway:JR-East.Yamanote", "odpt:trainNumber": number},
                             base=ODPT_CHALLENGE_BASE, key=client.challenge_api_key)
    _timetables[number] = (time.time(), data)
    return data


def _stop_times(tt: dict, now: datetime) -> list:
    """[(station idx, datetime)] for a timetable, placing HH:MM on the date nearest now."""
    stops = []
    for obj in tt.get("odpt:trainTimetableObject", []):
        hhmm = obj.get("odpt:departureTime") or obj.get("odpt:arrivalTime")
        st = _idx(obj.get("odpt:departureStation") or obj.get("odpt:arrivalStation"))
        if not hhmm or st is None:
            continue
        h, m = map(int, hhmm.split(":"))
        base = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(hours=h, minutes=m)
        when = min((base + timedelta(days=d) for d in (-1, 0, 1)), key=lambda x: abs(x - now))
        stops.append((st, when))
    return stops


def _pick_calendar(tts: list, train: dict, now: datetime) -> Optional[dict]:
    """Weekday vs SaturdayHoliday: whichever schedule matches where the train is now."""
    target = now - timedelta(minutes=train["delay_min"])
    best, best_gap = None, None
    for tt in tts:
        times = [w for st, w in _stop_times(tt, now) if st == train["from_idx"]]
        if not times:
            continue
        gap = min(abs(w - target) for w in times)
        if best_gap is None or gap < best_gap:
            best, best_gap = tt, gap
    return best


def _next_number(tt: dict) -> Optional[str]:
    nxt = tt.get("odpt:nextTrainTimetable") or []
    # "odpt.TrainTimetable:JR-East.Yamanote.1800G.Weekday" -> "1800G"
    return nxt[0].split(".")[-2] if nxt else None


async def _timetable_etas(client, train: dict, now: datetime):
    """Minutes to each upcoming stop (current lap, then the next lap).
    Returns (etas, seconds until the next stop's departure)."""
    tt = _pick_calendar(await _timetables_for(client, train["train_number"]), train, now)
    if not tt:
        return None, None
    stops = _stop_times(tt, now)
    next_number = _next_number(tt)
    if next_number:
        cal = tt.get("odpt:calendar", "").rsplit(":", 1)[-1]
        nxt = [x for x in await _timetables_for(client, next_number)
               if x.get("odpt:calendar", "").endswith(cal)]
        if nxt:
            stops += _stop_times(nxt[0], now)[1:]   # skip the repeated Osaki
    target = _next_idx(train)
    # ODPT floors delays to whole minutes; add the average half minute it drops
    delay = timedelta(minutes=train["delay_min"], seconds=30)
    # Osaki opens and closes every lap, so take the occurrence nearest to now
    start = min((i for i, (st, _) in enumerate(stops) if st == target),
                key=lambda i: abs(stops[i][1] + delay - now), default=None)
    if start is None:
        return None, None
    # Anchor on the next stop and keep the timetable's spacing after it, so a
    # stale delay figure can't squash the following stops to 0.
    anchor = stops[start][1]
    remaining = (anchor + delay - now).total_seconds()
    # Still moving towards the next stop: show at least 1 min until it arrives
    first = max(0 if train["to_idx"] is None else 1, round(remaining / 60))
    etas, seen = [], set()
    for st, when in stops[start:]:
        if st in seen:
            break
        seen.add(st)
        etas.append({"idx": st, "min": first + round((when - anchor).total_seconds() / 60)})
    return etas, remaining


# ── Demo data ────────────────────────────────────────────────────────────────

def _demo_trains(now: datetime) -> list:
    lap = N * DEMO_MIN_PER_STATION
    t = now.timestamp() / 60
    trains = []
    for direction, offset in (("inner", 0.0), ("outer", 1.3)):
        for k in range(12):
            pos = ((t + offset) / DEMO_MIN_PER_STATION + k * N / 12) % N   # stations travelled
            done = int(pos)
            frm = (done * STEP[direction]) % N
            moving = pos - done > 0.35   # dwell at each station for ~1/3 of the hop
            trains.append({
                "train_number": f"{'I' if direction == 'inner' else 'O'}{k + 1:02d}",
                "direction": direction, "from_idx": frm,
                "to_idx": (frm + STEP[direction]) % N if moving else None,
                "delay_min": 0, "cars": 11, "_pos": pos,
            })
    return trains


def _demo_etas(train: dict) -> list:
    frac = train["_pos"] % 1
    etas = []
    for k in range(N):
        i = (_next_idx(train) + k * STEP[train["direction"]]) % N
        first = 0 if train["to_idx"] is None else max(1, (1 - frac) * DEMO_MIN_PER_STATION)
        etas.append({"idx": i, "min": round(first + k * DEMO_MIN_PER_STATION)})
    return etas


# ── Snapshot ─────────────────────────────────────────────────────────────────

def _auto_pick(trains: list, home: Optional[str]) -> Optional[dict]:
    """The next train to arrive at the home station (default Shibuya), either direction."""
    home_idx = next((i for i, row in enumerate(YAMANOTE_LOOP) if row[3] == home), _IDX["Shibuya"])
    return min(trains, key=lambda t: _steps(_next_idx(t), home_idx, t["direction"]), default=None)


async def loop_snapshot(client, line_code: str, demo: Optional[bool],
                        track: Optional[str], home: Optional[str]) -> Optional[dict]:
    if line_code not in LOOP_LINES:
        return None
    now = datetime.now(JST)
    use_demo = client._use_demo(demo) or not client.challenge_api_key
    trains = []
    if not use_demo:
        try:
            trains = await _live_trains(client)
        except Exception:
            trains = []
        if not trains and demo is None:
            use_demo = True
    if use_demo:
        trains = _demo_trains(now)

    by_number = {t["train_number"]: t for t in trains}
    tracked, handoff = by_number.get(track or ""), None
    if track and not tracked and not use_demo:
        # Renumbered at Osaki? Follow the timetable's next-train link.
        try:
            old_tts = await _timetables_for(client, track)
        except Exception:
            old_tts = []
        for tt in old_tts:
            nxt = _next_number(tt)
            if nxt in by_number:
                tracked, handoff = by_number[nxt], track
                break
    if not tracked:
        tracked = _auto_pick(trains, home)

    tracked_out = None
    if tracked:
        etas, source, arriving = None, "estimate", False
        if use_demo:
            etas, source = _demo_etas(tracked), "demo"
            arriving = tracked["_pos"] % 1 > 0.75
        else:
            try:
                # Positions lag by about a minute: measure from when they were true
                etas, remaining = await _timetable_etas(client, tracked, tracked["_as_of"] or now)
                source = "timetable" if etas else "estimate"
                arriving = bool(etas) and remaining <= ARRIVING_SEC
            except Exception:
                etas = None
            if not etas:
                fake = dict(tracked, _pos=0.5 if tracked["to_idx"] is not None else 0.0)
                etas = _demo_etas(fake)
        tracked_out = {k: v for k, v in tracked.items() if not k.startswith("_")}
        tracked_out.update({"next_idx": _next_idx(tracked), "etas": etas, "eta_source": source,
                            "bound_for": _bound_for(_next_idx(tracked), tracked["direction"]),
                            "handoff_from": handoff,
                            "phase": "stopped" if tracked["to_idx"] is None else "arriving" if arriving else "next"})

    line = LINES[line_code]
    return {
        "line": {"code": line_code, "name": line["name"], "color": line["color"]},
        "demo": use_demo,
        "stations": _stations_payload(),
        "trains": [{k: v for k, v in t.items() if not k.startswith("_")} for t in trains],
        "tracked": tracked_out,
    }
