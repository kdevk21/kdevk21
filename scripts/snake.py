"""Draw a snake that visits active days on a GitHub contribution calendar."""
from datetime import date
from math import asinh, sqrt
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
TOP = 88
WIDTH, HEIGHT = 960, 266
RETURN_ROW = 8
BASE_LENGTH = 11
GAP = 0.94 * PITCH
LEVELS = ("#212b40", "#31c48d", "#5fe6a7", "#91f6ba", "#c0ffcf")
XLINK = "http://www.w3.org/1999/xlink"
ET.register_namespace("xlink", XLINK)


def path_for(columns):
    """Sweep right, then follow a clear lane back to the start of the calendar."""
    route = [(-2, 4), (-2, 3), (-1, 3)]

    def vertical(x, end):
        start = route[-1][1]
        step = 1 if end > start else -1
        route.extend((x, y) for y in range(start + step, end + step, step))

    for x, days in enumerate(columns):
        row = route[-1][1]
        rows = [y for y, _, count in days if count]
        if not rows and x % 8 == 4:
            rows = [1 if row >= 3 else 5]
        if rows:
            lo, hi = min(rows), max(rows)
            if lo < row < hi:
                # Extend the previous sweep so we enter at one end of this group.
                direction = row - route[-2][1]
                go_up = direction < 0 or (direction == 0 and row - lo <= hi - row)
                vertical(x - 1, lo if go_up else hi)
                row = route[-1][1]
        route.append((x, row))
        if rows:
            vertical(x, hi if row <= lo else lo)
    row = route[-1][1]
    route.extend([(len(columns), row), (len(columns) + 1, row)])
    # Join on a straight, upward segment. Position, direction and speed agree
    # on both sides of the seam, including when the last active day changes.
    vertical(len(columns) + 1, RETURN_ROW)
    route.extend((x, RETURN_ROW) for x in range(len(columns), -3, -1))
    vertical(-2, route[0][1])
    return route


def track(route, left):
    """Round right angles and measure where each calendar cell meets the head."""
    points = [(left + (x + .5) * PITCH, TOP + y * PITCH) for x, y in route]
    radius = 6
    # Arc length of a quadratic Bezier between the two tangent points.
    arc = radius * (1 + asinh(1) / sqrt(2))
    steps = ["M%g %g" % points[0]]
    marker = {route[0]: 0}
    length = 0
    previous_cut = 0
    for i in range(1, len(points) - 1):
        x, y = points[i]
        dx, dy = (x - points[i-1][0]) / PITCH, (y - points[i-1][1]) / PITCH
        nx, ny = (points[i+1][0] - x) / PITCH, (points[i+1][1] - y) / PITCH
        length += PITCH - previous_cut
        previous_cut = 0
        if (dx, dy) == (nx, ny):
            marker[route[i]] = length
            continue
        steps.append("L%g %gQ%g %g %g %g" % (
            x - radius * dx, y - radius * dy, x, y, x + radius * nx, y + radius * ny))
        marker[route[i]] = length - radius + arc / 2
        length += arc - radius
        previous_cut = radius
    steps.append("L%g %g" % points[-1])
    length += PITCH - previous_cut
    # The repeated endpoint already has distance zero.
    marker.setdefault(route[-1], length)
    return "".join(steps), marker, length


def node(parent, name, **attrs):
    return ET.SubElement(parent, name, {k.replace("_", "-"): str(v) for k, v in attrs.items()})


def box(parent, x, y, w, h, color, radius=0, **attrs):
    return node(parent, "rect", x=x, y=y, width=w, height=h, fill=color, rx=radius, **attrs)


def label(parent, x, y, text, color="#b5bfd5", size=15, weight=500, anchor="start"):
    node(parent, "text", x=x, y=y, fill=color, font_size=size, font_weight=weight,
         text_anchor=anchor).text = text


def skyline(svg):
    """Small pixel skyline echoing the profile banner."""
    city = node(svg, "g", transform="translate(480 43)")
    for y, w, color in [(-27, 10, "#ffe8af"), (-24, 18, "#ffdfa2"), (-21, 24, "#ffc18f"),
                        (-18, 28, "#ffac8e"), (-14, 30, "#fa9394"), (-10, 28, "#cb75a3")]:
        box(city, -w//2, y, w, 3, color)
    for side in (-1, 1):
        for i, h in enumerate([4, 6, 9, 7, 13, 18, 9, 6, 11, 8, 14, 6, 4, 7, 3, 2]):
            x = side * (4 + 8 * i) - 3
            h += ((i * 3) % 5 - 2) if side == 1 and i else 0
            box(city, x, -h, 7, h, "#504074" if i % 3 else "#765591")
            if i in (5, 10):
                box(city, x + 3, -h - 5, 1, 5, "#a588d7")
            if 1 < i < 12:
                box(city, x + 2, -h + 2, 2, 2, "#ffca96" if i % 2 else "#a18ed1")
    for x, y in [(-93, -22), (-61, -17), (-30, -26), (26, -21), (64, -25), (94, -16)]:
        box(city, x, y, 2, 2, "#dcbeff")
    box(city, -144, 0, 288, 1, "#493564")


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
    route = path_for(columns)
    path, marker, length = track(route, left)
    hits = sorted(marker[x, y] for x, col in enumerate(columns) for y, _, n in col if n)
    # Start in motion, just before the first pickup on sparse calendars.
    phase = max(13 * PITCH, hits[0] - 9 * PITCH) if hits else length * .35
    duration = min(32, length / (7.4 * PITCH))
    timing = dict(dur=f"{duration:.4f}s", repeatCount="indefinite")

    def begin(distance):
        return f"{-((phase - distance) % length) / length * duration:.5f}s"

    def fade(target, start, values, times):
        node(target, "animate", attributeName="opacity", begin=begin(start),
             values=values, keyTimes=";".join(f"{t:.6f}" for t in times), **timing)

    svg = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", width=str(WIDTH),
                     height=str(HEIGHT), viewBox=f"0 0 {WIDTH} {HEIGHT}", role="img")
    svg.set("font-family", "Segoe UI, Helvetica, Arial, sans-serif")
    noun = "contribution" if total == 1 else "contributions"
    node(svg, "title").text = f"{owner} on GitHub, {total} {noun}"
    node(svg, "desc").text = "A violet snake follows the calendar. Green squares mark active days."
    node(svg, "style").text = "@media (prefers-reduced-motion: reduce){.motion{display:none}}"
    defs = node(svg, "defs")
    node(defs, "path", id="route", d=path)
    glow = node(defs, "radialGradient", id="glow")
    node(glow, "stop", offset="0%", stop_color="#d5b1ff", stop_opacity=".46")
    node(glow, "stop", offset="100%", stop_color="#b886ff", stop_opacity="0")
    bg = node(defs, "linearGradient", id="dusk", x2="0%", y2="100%")
    node(bg, "stop", offset="0%", stop_color="#181529")
    node(bg, "stop", offset="65%", stop_color="#0d1220")
    box(svg, 1, 1, WIDTH-2, HEIGHT-2, "url(#dusk)", 15, stroke="#303348", stroke_width=2)
    skyline(svg)
    label(svg, left, 34, "@" + owner, "#ebdfff", 19, 650)
    label(svg, WIDTH - left, 34, f"{days[0][1]:%b %Y} \u2013 {days[-1][1]:%b %Y}", anchor="end")
    last = -4
    for x, col in enumerate(columns):
        if (not x or any(d.day == 1 for _, d, _ in col)) and x-last >= 3 and x < len(columns)-1:
            label(svg, left+PITCH*x, 68, f"{col[-1][1]:%b}", "#9da9c2", 14)
            last = x
    field = node(svg, "g")
    rail = TOP + RETURN_ROW * PITCH
    node(field, "path", d=f"M{left} {rail} H{WIDTH-left}", stroke="#383052",
         stroke_width=2, stroke_linecap="round", stroke_dasharray="2 8")
    tiles = node(field, "g")
    events = []
    for x, col in enumerate(columns):
        for y, d, n in col:
            cx, cy = left + (x + .5)*PITCH, TOP + y*PITCH
            color = LEVELS[min(n, 4)]
            box(tiles, cx-7, cy-7, 14, 14, color, 3)
            if n:
                events.append((marker[x, y], cx, cy))

    fx = node(field, "g", **{"class": "motion"})
    # The tail clears a picked-up square before the original color fades back in.
    extra = min(4, len(hits))
    recovery = (BASE_LENGTH + extra) * GAP / length
    for distance, cx, cy in events:
        cover = box(fx, cx-7, cy-7, 14, 14, LEVELS[0], 3, opacity=0)
        fade(cover, distance, "1;1;0;0", [0, recovery, recovery+.032, 1])

    for i in reversed(range(BASE_LENGTH + extra)):
        segment = node(fx, "g")
        motion = node(segment, "animateMotion", begin=begin(i*GAP), rotate="auto",
                      calcMode="paced", **timing)
        node(motion, "mpath", **{"{" + XLINK + "}href": "#route"})
        if i >= BASE_LENGTH:
            # Grow on pickup, then taper back to the starting length on the way home.
            when = max(.1, hits[i-BASE_LENGTH] - i*GAP)
            shrink = marker[len(columns)//2 + 2*(i-BASE_LENGTH), RETURN_ROW]
            fade(segment, i*GAP, "0;0;1;1;0;0",
                 [0, when/length, (when+PITCH)/length, shrink/length,
                  (shrink+3*PITCH)/length, 1])
        if i:
            size = round(max(7.5, 14.9 - .026*i*i - .13*i), 2)
            color = ("#d8c3ff", "#c6a6ff", "#b58aff", "#a775ff", "#965cf6",
                     "#874ae9", "#7941d3", "#6d3abf", "#6136ab")[min(i-1, 8)]
            box(segment, -size/2, -size/2, size, size, color, round(size*.31, 2))
            box(segment, round(-size*.26, 2), round(-size*.34, 2), round(size*.52, 2), 1.3, "#ffffff", .65, opacity=.25)
        else:
            node(segment, "circle", r=20, fill="url(#glow)")
            tongue = node(segment, "path", d="M6 0H12M12 0L15 -2M12 0L15 2", fill="none",
                          stroke="#ff91b1", stroke_width=1.7, stroke_linecap="round")
            node(tongue, "animate", attributeName="opacity", values="0;0;1;1;0;0",
                 keyTimes="0;.56;.61;.72;.78;1", dur="1.7s", repeatCount="indefinite")
            box(segment, -8, -8, 16, 16, "#f6efff", 5.2)
            for y in (-3.6, 3.6):
                node(segment, "circle", cx=3, cy=y, r=1.85, fill="#29174c")

    # A small, timed spark at each pickup, above the head and below the labels.
    for distance, cx, cy in events:
        origin = node(fx, "g", transform=f"translate({cx} {cy})")
        burst = node(origin, "g", opacity=0)
        flash = .48 / duration
        fade(burst, distance, "0;1;.85;0;0", [0, flash*.12, flash*.44, flash, 1])
        node(burst, "animateTransform", attributeName="transform", type="scale",
             begin=begin(distance), values=".55;1.6;1.6", keyTimes=f"0;{flash:.6f};1", **timing)
        node(burst, "circle", r=12, stroke="#81ffcf", stroke_width=1.6, fill="none")
        for x, y in ((-15, -11), (12, -14), (15, 11), (-12, 14)):
            box(burst, x-1.7, y-1.7, 3.4, 3.4, "#d6ffcb", .6)

    label(svg, left, 247, f"{total:,} {noun}", "#cdb2ff", 16, 600)
    for i, (d, n) in enumerate(reversed(active[-2:])):
        x = WIDTH-left-218*(i+1)
        box(svg, x, 236, 11, 11, LEVELS[min(n, 4)], 3)
        text = f"{d:%b} {d.day} \u00b7 {n:,} contribution" + ("s" if n != 1 else "")
        label(svg, x+19, 247, text, "#cad4e6")
    return ET.tostring(svg, encoding="unicode") + "\n"


if __name__ == "__main__":
    owner = os.environ["GITHUB_REPOSITORY_OWNER"]
    image = render(calendar(owner), owner)
    output = Path(__file__).resolve().parents[1] / "assets" / "contribution-snake.svg"
    output.parent.mkdir(exist_ok=True)
    output.write_text(image, encoding="utf-8")
