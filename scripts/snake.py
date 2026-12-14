"""Follow the green contribution squares with short, smooth changes of row."""
from datetime import date
from math import pi, sin
import json
import os
from pathlib import Path
import subprocess
from xml.etree import ElementTree as ET

QUERY = """query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}"""


def calendar(owner):
    data = subprocess.check_output(
        ["gh", "api", "graphql", "-f", "query=" + QUERY, "-f", "login=" + owner]
    )
    return json.loads(data)["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]


PITCH = 16
TOP = 84
WIDTH, HEIGHT = 960, 236
BASE_LENGTH = 8
MAX_GROWTH = 3
SPEED = 100  # SVG units per second
GAP = 15   # Distance between consecutive segments along the path
XLINK = "http://www.w3.org/1999/xlink"
ET.register_namespace("xlink", XLINK)
LEVELS = ("#212b40", "#31c48d", "#5fe6a7", "#91f6ba", "#c0ffcf")


def grid_route(columns):
    """Connect green boxes from left to right, with short vertical moves between rows."""
    targets = {x: [y for y, _, n in col if n] for x, col in enumerate(columns)}
    targets = {x: rows for x, rows in targets.items() if rows}
    if not targets:
        return []

    # For each possible exit row, keep the best route so far. One vertical
    # interval must cover every green box in that week. Prefer fewer vertical
    # steps, then fewer bends, then turns at a pickup instead of an empty week.
    first, last = min(targets), max(targets)
    best = {y: (0, 0, 0, 0, (y,)) for y in range(7)}
    for x in range(first, last + 1):
        rows = targets.get(x, [])
        choices = {}
        for enter, (steps, bends, empty, offset, path) in best.items():
            for leave in range(7):
                lo, hi = sorted((enter, leave))
                if any(not lo <= y <= hi for y in rows):
                    continue
                dy = hi - lo
                score = (steps + dy, bends + (dy > 0), empty + (dy > 0 and not rows),
                         offset + (min(abs(y-enter) for y in rows) if rows else 0),
                         path + (leave,))
                if leave not in choices or score < choices[leave]:
                    choices[leave] = score
        best = choices

    # Include the approach from the left edge. Only empty, straight runs
    # may change lanes, so the route at every contribution stays intact.
    path = list(min(best.values())[-1])
    path = [path[0]] * first + path
    start = 0
    for end in range(last + 1):
        if end not in targets and path[end] == path[end + 1]:
            continue
        span = end - start
        if span >= 16:
            row = path[start]
            toward_middle = 1 if row < 3 else -1
            # Move one row at a time, leaving space before the next pickup.
            turns = [(0.33, 1), (0.70, 0)]
            if span >= 32:
                turns = [(0.17, 1), (0.41, 2), (0.59, 1), (0.83, 0)]
            for (frac, shift), (until, _) in zip(turns, turns[1:]):
                a = start + round(frac * span)
                b = start + round(until * span)
                path[a:b] = [row + shift * toward_middle] * (b - a)
        start = end + 1

    route = []
    for x, (a, b) in enumerate(zip(path, path[1:])):
        step = 1 if a <= b else -1
        route.extend((x, y) for y in range(a, b + step, step))
    return route


def motion_path(columns, left):
    """Round corners within their boxes and measure pickup distances along the path."""
    points = grid_route(columns)
    if not points:
        return "", {}, 0

    def center(x, y):
        return left + (x + .5) * PITCH, TOP + y * PITCH

    # A right-angle bend replaces two radii with a quarter-circle.
    # Adjacent bends meet with matching tangents.
    radius = PITCH / 2
    cut = radius * (2 - pi / 2)
    # Enter just outside the grid's left edge, even after a long inactive stretch.
    distance = (points[0][0] + 2) * PITCH
    first_x, first_y = center(*points[0])
    last = first_x - distance, first_y
    commands = [f"M{last[0]:g} {last[1]:g}"]
    markers = {}
    incoming = (1, 0)
    for i, cell in enumerate(points):
        x, y = cell
        nx, ny = points[i+1] if i+1 < len(points) else (x+1, y)
        outgoing = nx-x, ny-y
        if outgoing not in ((0, 1), (0, -1), (1, 0)):
            raise ValueError("Calendar route must follow neighboring squares")

        markers[cell] = distance
        if incoming != outgoing:
            dx, dy = incoming
            ex, ey = outgoing
            cx, cy = center(x, y)
            sweep = int(dx*ey - dy*ex > 0)
            # The previous arc may already end at this arc's start.
            start = cx - dx*radius, cy - dy*radius
            if start != last:
                commands.append(f"L{start[0]:g} {start[1]:g}")
            last = cx + ex*radius, cy + ey*radius
            commands.append(f"A{radius:g} {radius:g} 0 0 {sweep} "
                            f"{last[0]:g} {last[1]:g}")
            markers[cell] -= cut / 2
            distance -= cut
        incoming = outgoing
        if i+1 < len(points):
            distance += PITCH

    # Fade out just after the last pickup, with room for the tail to follow.
    end_x, end_y = center(*points[-1])
    extra = min(5, len(columns) + 1 - points[-1][0]) * PITCH
    extra += (BASE_LENGTH + MAX_GROWTH - 1) * GAP + 12
    commands.append(f"L{end_x+extra:g} {end_y:g}")
    return "".join(commands), markers, distance + extra


def node(parent, name, **attrs):
    return ET.SubElement(parent, name, {k.replace("_", "-"): str(v) for k, v in attrs.items()})


def box(parent, x, y, w, h, color, radius=0, **attrs):
    return node(parent, "rect", x=x, y=y, width=w, height=h, fill=color, rx=radius, **attrs)


def label(parent, x, y, text, color="#b5bfd5", size=15, weight=500, anchor="start"):
    node(parent, "text", x=x, y=y, fill=color, font_size=size, font_weight=weight,
         text_anchor=anchor).text = text


def render(weeks, owner):
    columns = []
    for week in weeks:
        days = []
        for item in week["contributionDays"]:
            d = date.fromisoformat(item["date"])
            count = item["contributionCount"]
            if type(count) is not int or count < 0:
                raise ValueError("Unexpected contribution count")
            days.append(((d.weekday() + 1) % 7, d, count))
        if days:
            columns.append(days)
    days = [day for column in columns for day in column]
    if not 50 <= len(columns) <= 54 or len(days) < 350:
        raise ValueError("Incomplete GitHub calendar, keeping the previous SVG")
    active = [(d, n) for _, d, n in days if n]
    total = sum(n for _, n in active)
    left = (WIDTH - len(columns) * PITCH) / 2
    path, marker, length = motion_path(columns, left)
    svg = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", width=str(WIDTH),
                     height=str(HEIGHT), viewBox=f"0 0 {WIDTH} {HEIGHT}", role="img")
    svg.set("font-family", "Segoe UI, Helvetica, Arial, sans-serif")
    noun = "contribution" if total == 1 else "contributions"
    node(svg, "title").text = f"{owner} on GitHub, {total} {noun}"
    node(svg, "desc").text = ("A violet snake glides from the left, gently changing rows and speed as it collects green contribution squares."
                              if active else "The calendar has no contributions yet.")
    node(svg, "style").text = "@media (prefers-reduced-motion: reduce){.motion{display:none}}"
    defs = node(svg, "defs")
    if path:
        node(defs, "path", id="route", d=path)
    glow = node(defs, "radialGradient", id="glow")
    node(glow, "stop", offset="0%", stop_color="#d5b1ff", stop_opacity=".46")
    node(glow, "stop", offset="100%", stop_color="#b886ff", stop_opacity="0")
    bg = node(defs, "linearGradient", id="dusk", x2="0%", y2="100%")
    node(bg, "stop", offset="0%", stop_color="#181529")
    node(bg, "stop", offset="65%", stop_color="#0d1220")
    box(svg, 1, 1, WIDTH-2, HEIGHT-2, "url(#dusk)", 15, stroke="#303348", stroke_width=2)
    label(svg, left, 34, "@" + owner, "#ebdfff", 19, 650)
    label(svg, WIDTH - left, 34, f"{days[0][1]:%b %Y} \u2013 {days[-1][1]:%b %Y}", anchor="end")
    last = -4
    for x, col in enumerate(columns):
        if (not x or any(d.day == 1 for _, d, _ in col)) and x-last >= 3 and x < len(columns)-1:
            label(svg, left+PITCH*x, 64, f"{col[-1][1]:%b}", "#9da9c2", 14)
            last = x
    tiles = node(svg, "g")
    events = []
    for x, col in enumerate(columns):
        for y, d, n in col:
            cx, cy = left + (x + .5)*PITCH, TOP + y*PITCH
            color = LEVELS[min(n, 4)]
            box(tiles, cx-7, cy-7, 14, 14, color, 3)
            if n:
                events.append((marker[x, y], cx, cy))

    if events:
        draw_motion(svg, defs, left, events, length)

    label(svg, left, 218, f"{total:,} {noun}", "#cdb2ff", 16, 600)
    for i, (d, n) in enumerate(reversed(active[-2:])):
        x = WIDTH-left-218*(i+1)
        box(svg, x, 207, 11, 11, LEVELS[min(n, 4)], 3)
        text = f"{d:%b} {d.day} \u00b7 {n:,} contribution" + ("s" if n != 1 else "")
        label(svg, x+19, 218, text, "#cad4e6")
    return ET.tostring(svg, encoding="unicode") + "\n"


def draw_motion(svg, defs, left, events, length):
    duration = length / SPEED
    timing = dict(dur=f"{duration:.4f}s", repeatCount="indefinite")

    # Map distance to a fraction of the loop time. Gentle waves keep the
    # speed positive, with a smooth transition between consecutive loops.
    cycles = max(2, round(length / (18 * PITCH)))
    wave = 2 * pi * cycles
    slow_wave = 2 * pi * (cycles - 1)

    def clock(distance):
        u = distance / length
        return (u - .105 * sin(wave * u) / wave
                + .035 * sin(slow_wave * u) / slow_wave)

    def begin(distance):
        return f"{clock(distance) * duration:.5f}s"

    # Each segment follows the same distance clock, offset by its physical
    # gap. This keeps the body together even while the head accelerates.
    steps = 32 * cycles
    samples = [i / steps for i in range(steps + 1)]
    positions = ";".join(f"{u:.7f}" for u in samples)

    def fade(target, start, values, times):
        node(target, "animate", attributeName="opacity", begin=begin(start),
             values=values, keyTimes=";".join(f"{t:.6f}" for t in times), **timing)

    clip = node(defs, "clipPath", id="lane")
    node(clip, "rect", x=left, y=TOP-18, width=WIDTH-2*left, height=6*PITCH+36)
    fx = node(svg, "g", clip_path="url(#lane)", **{"class": "motion"})
    hits = sorted(distance for distance, _, _ in events)
    segments = BASE_LENGTH + min(MAX_GROWTH, len(hits))
    for distance, cx, cy in events:
        cover = box(fx, cx-7, cy-7, 14, 14, LEVELS[0], 3, opacity=0)
        passed = distance + segments * GAP
        fade(cover, distance, "1;1;0;0", [0, clock(passed) - clock(distance),
                                         clock(passed + 2*GAP) - clock(distance), 1])

    fade_span = 1.25 * PITCH
    exit_at = length - ((BASE_LENGTH + MAX_GROWTH - 1) * GAP + 12)
    for i in reversed(range(segments)):
        offset = i * GAP
        start = clock(offset)

        def phase(distance):
            return clock(offset + distance) - start

        segment = node(fx, "g", opacity=0)
        fade(segment, offset, "0;1;1;0;0",
             [0, phase(fade_span), phase(exit_at - fade_span), phase(exit_at), 1])
        times = ";".join(f"{phase(u * length):.7f}" for u in samples)
        motion = node(segment, "animateMotion", calcMode="linear", rotate="auto",
                      keyPoints=positions, keyTimes=times, begin=begin(offset), **timing)
        node(motion, "mpath", **{"{" + XLINK + "}href": "#route"})
        if i >= BASE_LENGTH:
            # Grow at the first pickups and reset only while the tail is offscreen.
            hit = hits[i-BASE_LENGTH]
            segment = node(segment, "g", opacity=0)
            fade(segment, 0, "0;0;1;1", [0, clock(hit), clock(hit + GAP), 1])
        if i:
            size = round(max(7.5, 14.0 - .022*i*i - .1*i), 2)
            color = ("#d8c3ff", "#c6a6ff", "#b58aff", "#a775ff", "#965cf6",
                     "#874ae9", "#7941d3", "#6d3abf", "#6136ab")[min(i-1, 8)]
            box(segment, -size/2, -size/2, size, size, color, round(size*.31, 2))
            box(segment, round(-size*.26, 2), round(-size*.34, 2), round(size*.52, 2), 1.3, "#ffffff", .65, opacity=.25)
        else:
            head = node(segment, "g")
            node(head, "circle", r=20, fill="url(#glow)")
            tongue = node(head, "path", d="M6 0H12M12 0L15 -2M12 0L15 2", fill="none",
                          stroke="#ff91b1", stroke_width=1.7, stroke_linecap="round")
            node(tongue, "animate", attributeName="opacity", values="0;0;1;1;0;0",
                 keyTimes="0;.56;.61;.72;.78;1", dur="1.7s", repeatCount="indefinite")
            box(head, -7, -7, 14, 14, "#f6efff", 4.5)
            for y in (-3.6, 3.6):
                node(head, "circle", cx=3, cy=y, r=1.85, fill="#29174c")

    # Briefly highlight a green square as the head arrives.
    for distance, cx, cy in events:
        ring = node(fx, "circle", cx=cx, cy=cy, r=9, opacity=0,
                    stroke="#81ffcf", stroke_width=1.2, fill="none")
        fade(ring, distance, "0;.72;0;0", [0, .05/duration, .32/duration, 1])


if __name__ == "__main__":
    owner = os.environ["GITHUB_REPOSITORY_OWNER"]
    image = render(calendar(owner), owner)
    output = Path(__file__).resolve().parents[1] / "assets" / "contribution-snake.svg"
    output.parent.mkdir(exist_ok=True)
    output.write_text(image, encoding="utf-8")
