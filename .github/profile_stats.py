"""Build the README graphics from public GitHub activity and language byte counts."""

import argparse
import json
import os
import re
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET

USER = "muhammadali382"
OUTPUT = Path("assets")
FONT = "-apple-system, BlinkMacSystemFont, Segoe UI, Noto Sans, Helvetica, Arial, sans-serif"
TITLE_SIZE = 19
VALUE_SIZE = 23
LABEL_SIZE = 16
CAPTION_SIZE = 14
COLORS = {
    "TypeScript": "#3178c6", "Python": "#f0ae25", "JavaScript": "#f7df1e",
    "CSS": "#663399", "HTML": "#e34c26", "Jupyter Notebook": "#da5b0b",
    "C++": "#f34b7d", "Shell": "#65a30d", "Dart": "#008b89",
}


def fetch(url):
    request = Request(url, headers={"User-Agent": "profile-stats"})
    if url.startswith("https://api.github.com/") and os.getenv("GITHUB_TOKEN"):
        request.add_header("Authorization", "Bearer " + os.environ["GITHUB_TOKEN"])
    with urlopen(request, timeout=30) as response:
        return response.read().decode()


def languages():
    totals = Counter()
    page = 1
    while True:
        repos = json.loads(fetch(f"https://api.github.com/users/{USER}/repos?per_page=100&page={page}"))
        for repo in repos:
            if not repo["fork"]:
                totals.update(json.loads(fetch(repo["languages_url"])))
        if len(repos) < 100:
            break
        page += 1
    if not totals.total():
        raise ValueError("No language data returned")
    return totals


def contributions():
    html = fetch(f"https://github.com/users/{USER}/contributions")
    # Calendar cells are grouped by weekday. Join their accessible labels by ID.
    labels = dict(re.findall(r'<tool-tip [^>]*for="([^"]+)"[^>]*>(No|[\d,]+) contributions? on', html))
    days = {}
    for day, cell in re.findall(r'<td [^>]*data-date="([\d-]+)"[^>]*id="([^"]+)"', html):
        count = labels[cell]
        days[date.fromisoformat(day)] = 0 if count == "No" else int(count.replace(",", ""))
    if not days or abs((date.today() - max(days)).days) > 1:
        raise ValueError("Missing or stale contribution calendar")
    end = max(days)
    return [(end - timedelta(days=i), days[end - timedelta(days=i)]) for i in reversed(range(365))]


def element(parent, tag, **attrs):
    return ET.SubElement(parent, tag, {k.replace("_", "-"): str(v) for k, v in attrs.items()})


def text(svg, x, y, value, size=LABEL_SIZE, color="#172337", weight=400, anchor="start"):
    element(svg, "text", x=x, y=y, fill=color, font_size=size,
            font_weight=weight, text_anchor=anchor).text = str(value)


def panel(title, height, caption):
    svg = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", viewBox=f"0 0 720 {height}")
    svg.set("font-family", FONT)
    svg.set("style", "font-variant-numeric: tabular-nums")
    element(svg, "title").text = title
    # Compensate for the viewBox scaling down inside a narrow README.
    element(svg, "style").text = f"""
      @media (max-width: 520px) {{
        text[font-size="{TITLE_SIZE}"] {{ font-size: 23px }}
        text[font-size="{VALUE_SIZE}"] {{ font-size: 26px }}
        text[font-size="{LABEL_SIZE}"] {{ font-size: 19px }}
        text[font-size="{CAPTION_SIZE}"] {{ font-size: 17px }}
      }}
    """
    element(svg, "rect", x=1, y=1, width=718, height=height-2, rx=14, fill="white", stroke="#d9e2ec")
    text(svg, 22, 36, title, TITLE_SIZE, weight=600)
    text(svg, 698, 36, caption, CAPTION_SIZE, "#526379", anchor="end")
    return svg


def activity_chart(days):
    svg = panel("GitHub activity", 284, "Last 365 days")
    counts = [count for _, count in days]
    metrics = [
        ("Contributions", sum(counts)),
        ("Active days", sum(count > 0 for count in counts)),
        ("Best day", max(counts)),
    ]
    for i, (label, value) in enumerate(metrics):
        x = 120 + i * 240
        text(svg, x, 76, f"{value:,}", VALUE_SIZE, weight=700, anchor="middle")
        text(svg, x, 100, label, LABEL_SIZE, "#45566d", anchor="middle")
    for x in (240, 480):
        element(svg, "path", d=f"M{x} 54v49", stroke="#d9e2ec")

    recent = days[-30:]
    recent_counts = counts[-30:]
    text(svg, 22, 136, "Daily contributions", TITLE_SIZE, weight=600)
    text(svg, 698, 136, f"{sum(recent_counts):,} in 30 days", CAPTION_SIZE, "#526379", anchor="end")
    peak = max(recent_counts)
    baseline = 239
    plot_height = 88
    for y in (baseline - plot_height, baseline - plot_height // 2):
        element(svg, "path", d=f"M22 {y}H698", stroke="#e4ebf2", stroke_dasharray="4 4")
    for i, (day, count) in enumerate(recent):
        x = 22 + i * 22.8
        height = max(5, plot_height * count / peak) if count else 3
        bar = element(svg, "rect", x=round(x, 1), y=round(baseline - height, 1),
                      width=15, height=round(height, 1), rx=3,
                      fill="#07966d" if count else "#dbe4eb")
        element(bar, "title").text = f"{day}: {count}"
        if i in (0, 7, 14, 21, 29):
            label_x = min(672, max(48, x + 7))
            text(svg, label_x, 264, day.strftime("%b %d"), CAPTION_SIZE, "#526379", anchor="middle")
    return svg


def language_chart(totals):
    top = totals.most_common(8)
    rows = (len(top) + 1) // 2
    row_height = 33
    svg = panel("Most used languages", 104 + rows * row_height, "By code size")
    if rows > 1:
        element(svg, "path", d=f"M360 90v{rows * row_height - 8}", stroke="#e4ebf2")
    x = 22
    for i, (name, size) in enumerate(totals.most_common()):
        share = size / totals.total()
        color = COLORS.get(name, "#64748b")
        width = 676 * share
        element(svg, "rect", x=round(x, 2), y=56, width=round(width, 2), height=14, fill=color)
        x += width
        if i < len(top):
            left = 28 + (i // rows) * 360
            y = 110 + (i % rows) * row_height
            element(svg, "circle", cx=left, cy=y-5, r=6, fill=color)
            text(svg, left + 16, y, name)
            text(svg, left + 310, y, f"{share:.2%}", LABEL_SIZE, "#45566d", anchor="end")
    return svg


def streak_period(streak):
    start = date.fromisoformat(streak["start"])
    end = date.fromisoformat(streak["end"])
    if start == end:
        return start.strftime("%b %d, %Y")
    if start.year != end.year:
        return f"{start:%b %d, %y} – {end:%b %d, %y}"
    return f"{start:%b %d} – {end:%b %d, %Y}"


def streak_chart(data):
    svg = panel("Contribution streaks", 170, "All time")
    first = date.fromisoformat(data["firstContribution"])
    current = data["currentStreak"]
    longest = data["longestStreak"]
    metrics = [
        ("Total contributions", data["totalContributions"], f"{first:%b %d, %Y} – Present"),
        ("Current streak", current["length"], streak_period(current)),
        ("Longest streak", longest["length"], streak_period(longest)),
    ]
    for i, (label, value, period) in enumerate(metrics):
        x = 120 + i * 240
        text(svg, x, 84, f"{value:,}", VALUE_SIZE, "#087957", 700, "middle")
        text(svg, x, 114, label, LABEL_SIZE, "#45566d", 600, "middle")
        text(svg, x, 142, period, CAPTION_SIZE, "#526379", anchor="middle")
    for x in (240, 480):
        element(svg, "path", d=f"M{x} 61v84", stroke="#d9e2ec")
    return svg


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("charts", nargs="?", choices=("all", "analytics", "streak"), default="all")
    selection = parser.parse_args().charts
    charts = {}
    if selection in ("all", "analytics"):
        charts["github-activity"] = activity_chart(contributions())
        charts["languages"] = language_chart(languages())
    if selection in ("all", "streak"):
        streak_url = f"https://streak-stats.demolab.com/?user={USER}&type=json"
        charts["streak"] = streak_chart(json.loads(fetch(streak_url)))
    for name, chart in charts.items():
        ET.indent(chart)
        ET.ElementTree(chart).write(OUTPUT / f"{name}.svg", encoding="utf-8")
