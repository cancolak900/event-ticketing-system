"""Turns results/*.json into the tables and charts of docs/performance.md: python tests/performance/report.py"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHARTS = HERE.parent.parent / "docs" / "charts"
RUNS = {p.stem: json.loads(p.read_text()) for p in (HERE / "results").glob("*.json")}
BLUE, ORANGE = "#257de0", "#f47230"
INK, SOFT, GRID = "#191919", "#666666", "#e7e7e7"


def nice(top):
    """A round axis end and step that fit the largest value."""
    for step in (s * 10**e for e in range(-1, 6) for s in (1, 2, 5)):
        if top / step <= 5:
            return step * -(-top // step), step


def text(x, y, content, size=13, fill=INK, anchor="start", weight=400):
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" '
            f'font-weight="{weight}">{content}</text>')


def frame(title, subtitle, width, height, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
            f'font-family="-apple-system,Segoe UI,Helvetica,Arial,sans-serif" role="img" aria-label="{title}">'
            f'<rect width="{width}" height="{height}" fill="#fff"/>' + text(24, 32, title, 17, weight=600)
            + text(24, 52, subtitle, 13, SOFT) + body + "</svg>\n")


def lines(name, title, subtitle, series, unit=""):
    """One line per series over the number of virtual users, named at its end."""
    width, height, left, right, top, bottom = 560, 340, 64, 110, 76, 44
    top_value, step = nice(max(v for _, _, points in series for v in points.values()))
    x = lambda users: left + users / 100 * (width - left - right)
    y = lambda value: height - bottom - value / top_value * (height - top - bottom)
    body, tick = "", 0
    while tick <= top_value + 1e-9:
        body += f'<path d="M{left} {y(tick):.1f}H{width - right}" stroke="{GRID}"/>' + text(left - 10, y(tick) + 4, f"{tick:,.0f}{unit}", 12, SOFT, "end")
        tick += step
    for users in (10, 50, 100):
        body += text(x(users), height - bottom + 20, users, 12, SOFT, "middle")
    body += text(x(50), height - 8, "virtual users", 12, SOFT, "middle")
    for label, colour, points in series:
        body += f'<path d="M{"L".join(f"{x(u):.1f} {y(v):.1f}" for u, v in points.items())}" fill="none" stroke="{colour}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>'
        body += "".join(f'<circle cx="{x(u):.1f}" cy="{y(v):.1f}" r="5" fill="{colour}" stroke="#fff" stroke-width="2"/>' for u, v in points.items())
        users, value = list(points.items())[-1]
        body += text(x(users) + 12, y(value) - 2, label, 13, weight=600) + text(x(users) + 12, y(value) + 14, f"{value:,.0f}{unit}", 13, SOFT)
    (CHARTS / f"{name}.svg").write_text(frame(title, subtitle, width, height, body))


def bars(name, title, subtitle, rows, unit=""):
    width, left, right, top, band = 560, 190, 90, 76, 46
    height = top + band * len(rows) + 12
    biggest = max(v for _, v in rows) or 1
    body = f'<path d="M{left} {top - 6}V{height - 12}" stroke="{GRID}"/>'
    for i, (label, value) in enumerate(rows):
        y, w = top + i * band + 8, value / biggest * (width - left - right)
        if w >= 1:
            r = min(4, w)
            body += f'<path d="M{left} {y}h{w - r:.1f}q{r} 0 {r} {r}v{22 - 2 * r}q0 {r} -{r} {r}h-{w - r:.1f}z" fill="{BLUE}"/>'
        body += text(left - 12, y + 16, label, 13, anchor="end") + text(left + w + 8, y + 16, f"{value:,.0f}{unit}", 13, weight=600)
    (CHARTS / f"{name}.svg").write_text(frame(title, subtitle, width, height, body))


def table(names, cache=False):
    head = ["Run", "Users", "Requests", "Avg ms", "p95 ms", "p99 ms", "Requests/s", "Rejected (409)", "Errors", "Host CPU"]
    head += ["Hit / miss", "DynamoDB calls"] if cache else ["Longest queue"]
    out = ["| " + " | ".join(head) + " |", "|---|" + "---:|" * (len(head) - 1)]
    for name in names:
        r = RUNS[name]
        rate = r["infrastructureErrors"] / r["requests"]
        cells = [f"`{name}`", r["virtualUsers"], f"{r['requests']:,}", r["avgMs"], r["p95Ms"], r["p99Ms"], r["requestsPerSecond"],
                 f"{r['businessRejections']:,}", f"{r['infrastructureErrors']} ({rate:.2%})", f"{r['hostCpu']:.0%}"]
        cells += [f"{r['cacheHits']:,} / {r['cacheMisses']:,}", f"{r['dynamoDbCalls']:,}"] if cache else [f"{r['maxWaitingMessages']:,.0f}"]
        out.append("| " + " | ".join(map(str, cells)) + " |")
    return "\n".join(out)


def mean(prefix, key):
    values = [r[key] for n, r in RUNS.items() if n.startswith(prefix)]
    return sum(values) / len(values)


if __name__ == "__main__":
    CHARTS.mkdir(parents=True, exist_ok=True)
    levels = (10, 50, 100)
    pick = lambda kind, key: {u: RUNS[f"a-{kind}-{u}"][key] for u in levels}
    lines("load-latency", "Response time under load", "95th percentile, milliseconds",
          [("Search", BLUE, pick("search", "p95Ms")), ("Booking", ORANGE, pick("booking", "p95Ms"))], " ms")
    lines("load-throughput", "Throughput under load", "Answered requests per second",
          [("Search", BLUE, pick("search", "requestsPerSecond")), ("Booking", ORANGE, pick("booking", "requestsPerSecond"))])
    kinds = [("Cache disabled", "b-disabled"), ("Enabled, starts empty", "b-cold"), ("Enabled, warm", "b-warm")]
    bars("cache-latency", "Event details with and without the cache", "Average response time at 50 virtual users, mean of two runs",
         [(label, mean(p, "avgMs")) for label, p in kinds], " ms")
    bars("cache-database", "DynamoDB calls per 1,000 event detail requests", "At 50 virtual users, mean of two runs",
         [(label, 1000 * mean(p, "dynamoDbCalls") / mean(p, "requests")) for label, p in kinds])
    print(table([f"a-{k}-{u}" for k in ("search", "booking") for u in levels] + ["stock-one-category", "stock-500-tickets", "scale-search-50-copies-1", "scale-search-50-copies-2",
              "tuned-search-10", "tuned-search-50", "tuned-search-100"]), "\n")
    print(table([f"b-{k}-{n}" for n in (1, 2) for k in ("disabled", "cold", "warm")], cache=True))
