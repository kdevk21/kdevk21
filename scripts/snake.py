"""Cross the contribution calendar one week at a time, from left to right."""
from datetime import date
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
STEP_SECONDS = 0.16
LEVELS = ("#212b40", "#31c48d", "#5fe6a7", "#91f6ba", "#c0ffcf")


def grid_route(columns):
    """Sweep down week 0, up week 1, and so on, always stepping right."""
    for x, col in enumerate(columns):
        rows = sorted(y for y, _, _ in col)
        for y in reversed(rows) if x % 2 else rows:
            yield x, y


def animation_frames(columns, left):
    route, markers = [], {}
    for x, y in grid_route(columns):
        # A partial final week might start its upward pass above the
        # previous column's bottom. Bridge the gap without a diagonal
        # move or adding any unreported dates to the calendar.
        if route and x != route[-1][0]:
            previous = route[-1][1]
            step = 1 if y > previous else -1
            route.extend((x, row) for row in range(previous, y, step))
        route.append((x, y))
        markers[x, y] = len(route)

    if len(markers) != sum(map(len, columns)):
        raise ValueError("Each calendar day must be visited exactly once")

    # Enter and leave beyond the clip so the reset never crosses the grid.
    route.insert(0, (-1, route[0][1]))
    last_row = route[-1][1]
    route.extend([(len(columns), last_row), (len(columns) + 1, last_row)])
    angles = {(1, 0): 0, (0, 1): 90, (0, -1): 270}
    directions = [str(angles[nx-x, ny-y])
                  for (x, y), (nx, ny) in zip(route, route[1:])]
    positions = [f"{left + (x + .5)*PITCH:g} {TOP + y*PITCH:g}" for x, y in route]

    # Linear movement needs one more position than time intervals.
    # Hold offscreen long enough for the whole tail to clear the grid.
    rest = BASE_LENGTH + MAX_GROWTH + 2
    positions.extend([positions[-1]] * rest)
    directions.extend(["0"] * rest)
    return ";".join(positions), ";".join(directions), markers, len(directions)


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
    positions, directions, marker, frames = animation_frames(columns, left)
    duration = frames * STEP_SECONDS
    timing = dict(dur=f"{duration:.4f}s", repeatCount="indefinite")

    def begin(step):
        return f"{step * STEP_SECONDS:.5f}s"

    def fade(target, start, values, times):
        node(target, "animate", attributeName="opacity", begin=begin(start),
             values=values, keyTimes=";".join(f"{t:.6f}" for t in times), **timing)

    svg = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", width=str(WIDTH),
                     height=str(HEIGHT), viewBox=f"0 0 {WIDTH} {HEIGHT}", role="img")
    svg.set("font-family", "Segoe UI, Helvetica, Arial, sans-serif")
    noun = "contribution" if total == 1 else "contributions"
    node(svg, "title").text = f"{owner} on GitHub, {total} {noun}"
    node(svg, "desc").text = "A violet snake glides down the first week, up the next, and continues one column at a time."
    node(svg, "style").text = "@media (prefers-reduced-motion: reduce){.motion{display:none}}"
    defs = node(svg, "defs")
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

    # Clip the moving parts inside the card, including segments awaiting their start.
    clip = node(defs, "clipPath", id="lane")
    node(clip, "rect", x=left, y=TOP-18, width=WIDTH-2*left, height=6*PITCH+36)
    fx = node(svg, "g", clip_path="url(#lane)", **{"class": "motion"})
    hits = sorted(step for step, _, _ in events)
    segments = BASE_LENGTH + min(MAX_GROWTH, len(hits))
    recovery = segments / frames
    for step, cx, cy in events:
        cover = box(fx, cx-7, cy-7, 14, 14, LEVELS[0], 3, opacity=0)
        fade(cover, step, "1;1;0;0", [0, recovery, recovery + 2/frames, 1])

    for i in reversed(range(segments)):
        segment = node(fx, "g")
        node(segment, "animateTransform", attributeName="transform", type="translate",
             calcMode="linear", begin=begin(i), values=positions, **timing)
        if i >= BASE_LENGTH:
            # Grow at the first pickups and reset only while the tail is offscreen.
            hit = hits[i-BASE_LENGTH]
            fade(segment, 0, "0;0;1;1", [0, hit/frames, (hit+1)/frames, 1])
        if i:
            size = round(max(7.5, 14.0 - .022*i*i - .1*i), 2)
            color = ("#d8c3ff", "#c6a6ff", "#b58aff", "#a775ff", "#965cf6",
                     "#874ae9", "#7941d3", "#6d3abf", "#6136ab")[min(i-1, 8)]
            box(segment, -size/2, -size/2, size, size, color, round(size*.31, 2))
            box(segment, round(-size*.26, 2), round(-size*.34, 2), round(size*.52, 2), 1.3, "#ffffff", .65, opacity=.25)
        else:
            head = node(segment, "g")
            node(head, "animateTransform", attributeName="transform", type="rotate",
                 calcMode="discrete", values=directions, **timing)
            node(head, "circle", r=20, fill="url(#glow)")
            tongue = node(head, "path", d="M6 0H12M12 0L15 -2M12 0L15 2", fill="none",
                          stroke="#ff91b1", stroke_width=1.7, stroke_linecap="round")
            node(tongue, "animate", attributeName="opacity", values="0;0;1;1;0;0",
                 keyTimes="0;.56;.61;.72;.78;1", dur="1.7s", repeatCount="indefinite")
            box(head, -7, -7, 14, 14, "#f6efff", 4.5)
            for y in (-3.6, 3.6):
                node(head, "circle", cx=3, cy=y, r=1.85, fill="#29174c")

    # Briefly highlight a green square as the head arrives.
    for step, cx, cy in events:
        ring = node(fx, "circle", cx=cx, cy=cy, r=9, opacity=0,
                    stroke="#81ffcf", stroke_width=1.2, fill="none")
        fade(ring, step, "0;.72;0;0", [0, .05/duration, .32/duration, 1])

    label(svg, left, 218, f"{total:,} {noun}", "#cdb2ff", 16, 600)
    for i, (d, n) in enumerate(reversed(active[-2:])):
        x = WIDTH-left-218*(i+1)
        box(svg, x, 207, 11, 11, LEVELS[min(n, 4)], 3)
        text = f"{d:%b} {d.day} \u00b7 {n:,} contribution" + ("s" if n != 1 else "")
        label(svg, x+19, 218, text, "#cad4e6")
    return ET.tostring(svg, encoding="unicode") + "\n"


if __name__ == "__main__":
    owner = os.environ["GITHUB_REPOSITORY_OWNER"]
    image = render(calendar(owner), owner)
    output = Path(__file__).resolve().parents[1] / "assets" / "contribution-snake.svg"
    output.parent.mkdir(exist_ok=True)
    output.write_text(image, encoding="utf-8")
