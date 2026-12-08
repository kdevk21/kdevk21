"""Generate the README's technology badges and public GitHub language breakdown."""
from collections import Counter
import json
import os
from pathlib import Path
import subprocess
from xml.etree import ElementTree as ET


# These badges describe my stack. The chart uses GitHub's byte counts instead.
STACK = [
    # Name, left, top, width. Gaps between related tools carry the moving links.
    ("C++", 23, 71, 86), ("Python", 121, 71, 107),
    ("Git", 240, 71, 76), ("GitHub", 346, 71, 101),
    ("Java", 23, 138, 94), ("Spring Boot", 160, 138, 150), ("SQL", 353, 138, 94),
]
COLORS = {
    "C++": "#f06491", "Java": "#f6a04c", "Python": "#559bdb", "SQL": "#60d2ce",
    "Spring Boot": "#9bda65", "Git": "#fa755c", "GitHub": "#c5cedb",
    "JavaScript": "#f1e05a", "TypeScript": "#438aca", "C": "#a3a3af",
    "HTML": "#ea634a", "CSS": "#b58af3", "Shell": "#a2d86b", "Other": "#979da6",
}
EXTRA = ["#c09cf3", "#5bcfb3", "#f1b76e", "#d697c9", "#97b8ff"]


def public_code(owner):
    """Count only code in public repositories owned by this account, excluding forks."""
    raw = subprocess.check_output([
        "gh", "api", "--paginate", "--slurp", f"users/{owner}/repos?type=owner&per_page=100"
    ])
    totals = Counter()
    repos = 0
    for page in json.loads(raw):
        for repo in page:
            if repo["fork"] or repo["private"] or repo["owner"]["login"].lower() != owner.lower():
                continue
            counts = json.loads(subprocess.check_output([
                "gh", "api", f"repos/{repo['full_name']}/languages"
            ]))
            if any(type(n) is not int or n < 0 for n in counts.values()):
                raise ValueError("Invalid language data from GitHub")
            totals.update(counts)
            repos += 1
    if not repos:
        raise ValueError("No public repositories returned, retaining the previous graphic")
    return +totals, repos


def size_label(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1000 or unit == "GB":
            return f"{n:,} B" if unit == "B" else f"{n:,.1f} {unit}"
        n /= 1000


# Small, self-contained vector marks. The SVG needs no remote fonts, images or scripts.
def node(parent, tag, **attrs):
    return ET.SubElement(parent, tag, {k.rstrip("_").replace("_", "-"): str(v)
                                       for k, v in attrs.items()})


def icon(parent, name, color, index):
    mark = node(parent, "g", transform="translate(11 10) scale(.92)", fill=color)
    node(mark, "circle", cx=12, cy=12, r=16, fill=f"url(#light-{index})",
         class_="glow", style=f"animation-delay:-{index * 1050}ms")

    def line(d, ink=color, width=1.7):
        node(mark, "path", d=d, fill="none", stroke=ink, stroke_width=width,
             stroke_linecap="round", stroke_linejoin="round")

    if name == "C++":
        node(mark, "path", d="M12 1 22 6.5V17.5L12 23 2 17.5V6.5Z")
        line("M12 8.5a4.5 4.5 0 1 0 0 7", "#311724", 2.3)
        line("M12 12h3m-1.5-1.5v3M17 12h3m-1.5-1.5v3", "#311724", 1.35)
    elif name == "Python":
        half = "M12 1Q6 1 6 4V7H12V8H4Q1 8 1 13Q1 18 4 18H6V15Q6 11 10 11H15Q18 11 18 8V4Q18 1 12 1Z"
        node(mark, "path", d=half)
        node(mark, "path", d=half, transform="rotate(180 12 12)", fill="#ffdb77")
        for x, y in ((9, 4), (15, 20)):
            node(mark, "circle", cx=x, cy=y, r=1.1, fill="#10172c")
    elif name == "Git":
        node(mark, "rect", x=3.5, y=3.5, width=17, height=17, rx=2,
             transform="rotate(45 12 12)")
        line("M8 5 16 13M11 8V17", "#361921", 1.65)
        for x, y in ((11, 8), (16, 13), (11, 17)):
            node(mark, "circle", cx=x, cy=y, r=1.8, fill="#361921")
    elif name == "GitHub":
        node(mark, "circle", cx=12, cy=12, r=11.4)
        node(mark, "path", fill="#151b29",
             d="M9 24V20C4 21 6 18 3 17Q5 16 6 18Q7 19 9 18L10 16.5"
               "C5 16 3 12 5.5 8Q5 6 5.5 4.5Q7 4.5 9.5 6Q12 5.3 14.5 6"
               "Q17 4.5 18.5 4.5Q19 6 18.5 8C21 12 19 16 14 16.5Q15 17 15 19V24Z")
    elif name == "Java":
        line("M11 10C4 6 17 5 13 1M15 10Q12 8 17 5", width=1.5)
        line("M4 12Q11 14 18 12L16 18Q11 20 6 18ZM18 13Q24 12 19 17M3 21Q11 23 20 21")
    elif name == "Spring Boot":
        node(mark, "path", d="M21 2C17 7 6 1 3 12C0 24 23 28 21 2Z")
        line("M3 21C8 15 14 17 19 8", "#183021")
        node(mark, "circle", cx=3, cy=21, r=1.4)
    else:  # SQL
        node(mark, "ellipse", cx=12, cy=5, rx=8.5, ry=3, fill_opacity=".22",
             stroke=color, stroke_width=1.7)
        line("M3.5 5V19C3.5 23 20.5 23 20.5 19V5M3.5 12C3.5 16 20.5 16 20.5 12")


def percent_label(n):
    if 0 < n < .1:
        return "<0.1%"
    if 99.95 <= n < 100:
        return ">99.9%"
    return f"{n:.1f}".removesuffix(".0") + "%"


def render(counts, repos):
    counts = {key: value for key, value in counts.items() if value > 0}
    total = sum(counts.values())
    rows = sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))
    if len(rows) > 5:
        rows = rows[:4] + [("Other", sum(n for _, n in rows[4:]))]
    svg = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", width="960", height="232",
                     viewBox="0 0 960 232", role="img", **{"aria-labelledby": "title description"})
    node(svg, "title", id="title").text = "Core technologies and public code by language"
    summary = ", ".join(f"{name} {percent_label(n * 100 / total)}" for name, n in rows)
    node(svg, "desc", id="description").text = (
        "C++, Python, Git, GitHub, Java, Spring Boot and SQL. " +
        (summary or "Waiting for public language data.")
    )
    # The ring and numbers share a 1.6-second reveal, then hold for easy reading.
    node(svg, "style").text = """
    text{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Arial,sans-serif}
    .badge{animation:arrive 16s ease-in-out infinite backwards}
    @keyframes arrive{0%,100%{opacity:0;transform:translateY(5px)}2.5%,98.75%{opacity:1;transform:translateY(0)}}
    .glow{animation:pulse 4.6s ease-in-out infinite alternate}
    @keyframes pulse{0%{opacity:.23}100%{opacity:1}}
    .link{animation:connect 16s ease-in-out infinite backwards}
    @keyframes connect{0%,97%,100%{opacity:0}2%,95%{opacity:1}}
    .signal{animation:flow 3.4s linear infinite backwards}
    @keyframes flow{0%{stroke-dashoffset:14}100%{stroke-dashoffset:-186}}
    .wipe{animation:draw 16s cubic-bezier(.333333,.666667,.666667,1) infinite}
    @keyframes draw{0%,1%{stroke-dashoffset:100}11%,100%{stroke-dashoffset:0}}
    .tally{animation:count 16s steps(40,end) infinite}
    @keyframes count{0%,1%{transform:translateY(-1200px)}11%,100%{transform:translateY(0)}}
    .loop{animation:reset 16s linear infinite}
    @keyframes reset{0%,100%{opacity:0}1%,98.5%{opacity:1}}
    @media(prefers-reduced-motion:reduce){
      .badge,.link,.glow,.signal,.wipe,.tally,.loop{animation:none}
      .glow{opacity:.5}.signal{display:none}
    }"""
    defs = node(svg, "defs")

    def label(x, y, value, size=16, color="#e7eaf4", parent=svg, **kwargs):
        node(parent, "text", x=x, y=y, font_size=size, fill=color, **kwargs).text = value

    for x, heading in ((1, "CORE TECHNOLOGIES"), (490, "PUBLIC CODE BY LANGUAGE")):
        node(svg, "rect", x=x, y=1, width=469, height=230, rx=14, fill="#0e1321", stroke="#2b3348")
        label(x+22, 36, heading, 13, "#afb9ce", font_weight=600, letter_spacing=1.3)

    # A single pulse travels between Git and GitHub, and through the backend stack.
    for idx, (start, end, y, first, last) in enumerate([
            (316, 346, 92, "Git", "GitHub"), (117, 160, 159, "Java", "Spring Boot"),
            (310, 353, 159, "Spring Boot", "SQL")]):
        grad = node(defs, "linearGradient", id=f"bridge{idx}", x1="0%", x2="100%", y1="0%", y2="0%")
        for k, name in enumerate((first, last)):
            node(grad, "stop", offset=k, stop_color=COLORS[name])
        link = node(svg, "g", class_="link", style=f"animation-delay:{(650, 1030, 1220)[idx]}ms")
        # Give the gradient a nonzero bounding box even on horizontal lines.
        node(link, "rect", x=start, y=y-1, width=end-start, height=2,
             fill=f"url(#bridge{idx})", opacity=".47")
        node(link, "path", d=f"M{start} {y}H{end}", stroke="#e1e4ff", stroke_width=3,
             pathLength=100, stroke_dasharray="14 186", class_="signal",
             style=f"animation-delay:{(.88, 1.35, 3.05)[idx]}s", opacity=".88")

    for i, (name, x, y, width) in enumerate(STACK):
        color = COLORS[name]
        light = node(defs, "radialGradient", id=f"light-{i}")
        node(light, "stop", offset=0, stop_color=color, stop_opacity=".67")
        node(light, "stop", offset=1, stop_color=color, stop_opacity=0)
        wrapper = node(svg, "g", transform=f"translate({x} {y})")
        badge = node(wrapper, "g", class_="badge", style=f"animation-delay:{i*190}ms")
        node(badge, "rect", width=width, height=42, rx=21, fill=color, fill_opacity=".09",
             stroke=color, stroke_opacity=".42")
        icon(badge, name, color, i)
        label(40, 26.5, name, 15, "#edf0fa", parent=badge, font_weight=600)

    ring = dict(cx=577, cy=121, r=51, fill="none", stroke_width=18)
    node(svg, "circle", **ring, stroke="#242d42")
    mask = node(defs, "mask", id="sweep", maskUnits="userSpaceOnUse", x=507, y=51, width=140, height=140)
    node(mask, "circle", cx=577, cy=121, r=51, fill="none", stroke="white", stroke_width=22,
         pathLength=100, stroke_dasharray="100 100", transform="rotate(-90 577 121)", class_="wipe")
    arcs = node(svg, "g", mask="url(#sweep)", class_="loop")
    slot = node(defs, "clipPath", id="number")
    node(slot, "rect", x=-80, y=-17, width=82, height=24)
    offset = 0
    for i, (name, n) in enumerate(rows):
        percent = n * 100 / total
        color = COLORS.get(name, EXTRA[i])
        node(arcs, "circle", **ring, stroke=color, pathLength=100,
             stroke_dasharray=f"{percent:.7f} {100-percent:.7f}",
             stroke_dashoffset=f"{-offset:.7f}", transform="rotate(-90 577 121)")
        y = 121 + (i - (len(rows)-1)/2)*28
        node(svg, "circle", cx=671, cy=y, r=5, fill=color)
        label(685, y+5, name if len(name) <= 18 else name[:17] + "…", 15)
        # Step through fixed-width text rows in sync with the clockwise sweep.
        # With motion disabled the final value sits at the clip's baseline.
        place = node(svg, "g", transform=f"translate(936 {y+5})", class_="loop", aria_hidden="true")
        clip = node(place, "g", clip_path="url(#number)")
        digits = node(clip, "text", class_="tally", font_size=16, font_weight=600,
                      fill="#e5e9f5", text_anchor="end", style="font-variant-numeric:tabular-nums")
        for step in range(41):
            swept = 100 * (1 - (1 - step / 40)**2)
            visible = percent if step == 40 else max(0, min(percent, swept - offset))
            node(digits, "tspan", x=0, y=(40-step)*30).text = percent_label(visible)
        offset += percent

    if not rows:
        label(664, 126, "Waiting for language data", 15, "#bbc6da")
    label(577, 124, str(len(counts)), 26, text_anchor="middle", font_weight=650)
    label(577, 143, "language" if len(counts) == 1 else "languages",
          12, "#b3bfd8", text_anchor="middle")
    scope = "repository" if repos == 1 else "repositories"
    label(512, 211, f"Based on {size_label(total)} of code across {repos} public {scope}",
          14, "#a4b0c9")
    return ET.tostring(svg, encoding="unicode") + "\n"


if __name__ == "__main__":
    result = render(*public_code(os.environ["GITHUB_REPOSITORY_OWNER"]))
    destination = Path(__file__).resolve().parents[1] / "assets" / "tech-stack.svg"
    destination.parent.mkdir(exist_ok=True)
    destination.write_text(result, encoding="utf-8")
