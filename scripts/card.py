"""Draws the profile images from GitHub activity. Needs only Python.

    GITHUB_TOKEN=... python scripts/card.py <user>      real numbers
    python scripts/card.py --from data.json             numbers from a file
"""
import datetime, json, os, sys, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "assets")
GLYPHS = json.load(open(os.path.join(HERE, "glyphs.json"), encoding="utf-8"))

# ---- change these by hand ----
NOT_CODE = {"HTML", "CSS", "SCSS", "CMake", "Makefile", "Batchfile", "Dockerfile"}
NOT_MINE = {("DashMaps", "C++"): 469233}  # httplib.h, a library written by someone else

QUERY = """query($u:String!){user(login:$u){
  contributionsCollection{contributionCalendar{totalContributions
    weeks{contributionDays{date contributionCount}}}}
  pullRequests{totalCount} issues{totalCount}
  repositoriesContributedTo(contributionTypes:[COMMIT,PULL_REQUEST,ISSUE]){totalCount}
  repositories(first:100,ownerAffiliations:OWNER,isFork:false){nodes{
    name stargazerCount languages(first:30){edges{size node{name}}}}}}}"""


def fetch(user):
    body = json.dumps({"query": QUERY, "variables": {"u": user}}).encode()
    req = urllib.request.Request("https://api.github.com/graphql", body, {
        "Authorization": "Bearer " + os.environ["GITHUB_TOKEN"], "User-Agent": user})
    reply = json.load(urllib.request.urlopen(req, timeout=30))
    if reply.get("errors") or not reply["data"]["user"]:
        sys.exit("GitHub did not send the numbers: %s" % reply.get("errors"))
    u = reply["data"]["user"]
    cal = u["contributionsCollection"]["contributionCalendar"]
    repos, size = u["repositories"]["nodes"], {}
    for r in repos:
        for e in r["languages"]["edges"]:
            n = e["node"]["name"]
            size[n] = size.get(n, 0) + max(0, e["size"] - NOT_MINE.get((r["name"], n), 0))
    return {"total": cal["totalContributions"],
            "days": [[d["date"], d["contributionCount"]] for w in cal["weeks"] for d in w["contributionDays"]],
            "prs": u["pullRequests"]["totalCount"], "issues": u["issues"]["totalCount"],
            "helped": u["repositoriesContributedTo"]["totalCount"],
            "stars": sum(r["stargazerCount"] for r in repos), "langs": size}


WHITE, GREY, FAINT, RED = "#F3F1F2", "#A09CA3", "#26262B", "#E8304E"
SHADES = ["#E8304E", "#A81C36", "#6B1426", "#F3A3B0", "#8B868E", "#55525A", "#35343A"]


def text(s, x, y, size, fill, font="text", anchor="start", track=0):
    g, k = GLYPHS[font], size / 1000
    s = [c for c in s if c in g]
    width = (sum(g[c][0] + track for c in s) - track) * k
    x -= {"start": 0, "middle": width / 2, "end": width}[anchor]
    parts, at = [], 0
    for c in s:
        if g[c][1]:
            parts.append('<path transform="translate(%d)" d="%s"/>' % (at, g[c][1]))
        at += g[c][0] + track
    return '<g fill="%s" transform="translate(%.1f %.1f) scale(%.4f)">%s</g>' % (fill, x, y, k, "".join(parts)), width


def streaks(days):
    run = best = 0
    for _, n in days:
        run = run + 1 if n else 0
        best = max(best, run)
    now = 0
    for _, n in reversed(days if days[-1][1] else days[:-1]):  # today is not over yet
        if not n:
            break
        now += 1
    return now, best


def smooth(p):
    """A curve through every point that never swings past one."""
    n = len(p)
    d = [(p[i + 1][1] - p[i][1]) / (p[i + 1][0] - p[i][0]) for i in range(n - 1)]
    m = [d[0]] + [0 if a * b <= 0 else 2 * a * b / (a + b) for a, b in zip(d, d[1:])] + [d[-1]]
    path, spots = "M%.1f %.1f" % p[0], [p[0]]
    for i in range(n - 1):
        (x0, y0), (x1, y1) = p[i], p[i + 1]
        h = (x1 - x0) / 3
        c0, c1 = y0 + m[i] * h, y1 - m[i + 1] * h
        path += "C%.1f %.1f %.1f %.1f %.1f %.1f" % (x0 + h, c0, x1 - h, c1, x1, y1)
        for t in (.25, .5, .75, 1):
            s = 1 - t
            spots.append((x0 + (x1 - x0) * t, s**3 * y0 + 3 * s * s * t * c0 + 3 * s * t * t * c1 + t**3 * y1))
    return path, spots


def dot(spots):
    """A small lit dot that travels along the line and back."""
    T = 48
    n = len(spots) - 1
    times = [0] + [2 + 26 * i / n for i in range(n + 1)] + [34 + 12 * i / n for i in range(n + 1)] + [T]
    way = [spots[0]] + spots + spots[::-1] + [spots[0]]
    walk = '<animateTransform attributeName="transform" type="translate" dur="%ds" repeatCount="indefinite" keyTimes="%s" values="%s"/>' % (
        T, ";".join("%.4f" % (t / T) for t in times), ";".join("%.1f %.1f" % q for q in way))
    end = "%.1f %.1f" % spots[-1]
    glow = '<g transform="translate(%s)">%s<circle r="130" fill="url(#g)"/></g>' % (end, walk)
    body = ('<g transform="translate(%s)">%s<circle r="13" fill="#E8304E" opacity=".28">'
            '<animate attributeName="r" values="11;16;11" dur="2.6s" repeatCount="indefinite"/></circle>'
            '<circle r="6.5" fill="#FFE8EB"/></g>' % (end, walk))
    return glow, body


def draw(data, small=False):
    W, PAD = (480, 28) if small else (880, 36)
    IN, FS = W - 2 * PAD, 19 if small else 18
    days = [(datetime.date.fromisoformat(d), n) for d, n in data["days"]]
    now, best = streaks(days)
    top_n = max(n for _, n in days)
    o = []
    def put(*a, **k):
        t, w = text(*a, **k)
        o.append(t)
        return w

    # numbers
    put("{:,}".format(data["total"]), PAD - 4, 102, 92, WHITE, "big", track=-45)
    put("contributions this year", PAD, 148, FS + 2, GREY)
    tiles = [(data["prs"], "pull requests"), (data["issues"], "issues"), (data["helped"], "project helped" if data["helped"] == 1 else "repos helped"),
             (now, "current streak"), (best, "longest streak"),
             (data["stars"], "stars") if data["stars"] else (top_n, "best day")]
    left, step, y0 = (PAD, IN / 3 + 4, 220) if small else (PAD + 368, 154, 72)
    for i, (n, name) in enumerate(tiles):
        x, y = left + (i % 3) * step, y0 + (i // 3) * 88
        put("{:,}".format(n), x - 1, y, 38, WHITE, "big", track=-30)
        put(name, x, y + 26, FS, GREY)

    # activity, one point a week
    top = 392 if small else 262
    put("Activity", PAD, top, FS + 4, WHITE)
    high, base = top + 52, top + 212
    weeks = [sum(n for _, n in days[i:i + 7]) for i in range(0, len(days), 7)]
    peak = max(max(weeks), 1)
    put("best week, %d" % peak, W - PAD, top, FS, GREY, anchor="end")
    gx = lambda i: PAD + IN * i / (len(weeks) - 1)
    gy = lambda v: base - (base - high) * v / peak
    line, spots = smooth([(gx(i), gy(v)) for i, v in enumerate(weeks)])
    glow, body = dot(spots)
    rule = "".join('<path d="M%d %.1fH%d" stroke="%s"/>' % (PAD, y, W - PAD, FAINT) for y in (base, (base + high) / 2, high))
    seen = None
    for i in range(0, len(weeks)):
        d = days[i * 7][0]
        if d.day <= 7 and d.month != seen:
            seen = d.month
            if not small or d.month % 2:
                put(d.strftime("%b"), min(gx(i), W - PAD - 28), base + 28, FS - 1, GREY)
    graph = ('%s%s<g clip-path="url(#w)"><path d="%sV%.1fH%dZ" fill="url(#a)"/><path d="%s" fill="none" stroke="%s" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/></g>%s'
             % (rule, glow, line, base, PAD, line, RED, body))

    # languages
    y = base + 84
    put("Languages", PAD, y, FS + 4, WHITE)
    langs = sorted(((n, s) for n, s in data["langs"].items() if n not in NOT_CODE and s), key=lambda q: -q[1])
    whole = sum(s for _, s in langs) or 1
    show = langs[:5] + ([("Other", sum(s for _, s in langs[5:]))] if len(langs) > 5 else [])
    x, bar = PAD, ""
    for (n, s), c in zip(show, SHADES):
        w = (IN + 3) * s / whole
        bar += '<rect x="%.1f" y="%d" width="%.1f" height="14" fill="%s"/>' % (x, y + 20, max(w - 3, 1), c)
        x += w
    o.append('<clipPath id="b"><rect x="%d" y="%d" width="%.1f" height="14" rx="7"/></clipPath><g clip-path="url(#b)">%s</g>' % (PAD, y + 20, IN, bar))
    cols = 2 if small else 3
    for i, ((n, s), c) in enumerate(zip(show, SHADES)):
        x, ly = PAD + (i % cols) * IN / cols, y + 66 + (i // cols) * 32
        o.append('<circle cx="%.1f" cy="%.1f" r="6" fill="%s"/>' % (x + 6, ly - 6, c))
        w = put(n, x + 22, ly, FS, WHITE)
        put("%.0f%%" % (100 * s / whole), x + 32 + w, ly, FS, GREY)
    y += 66 + ((len(show) - 1) // cols) * 32

    H = int(y + PAD + 4)

    alt = "%s contributions this year, %d pull requests, %d issues. Current streak %d days, longest %d. Mostly %s." % (
        "{:,}".format(data["total"]), data["prs"], data["issues"], now, best, ", ".join(n for n, _ in show[:3]) or "nothing yet")
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" height="%d" role="img" aria-label="%s"><defs>'
        '<radialGradient id="g"><stop offset="0" stop-color="#C4122F" stop-opacity=".45"/><stop offset=".5" stop-color="#7A0F22" stop-opacity=".16"/><stop offset="1" stop-color="#7A0F22" stop-opacity="0"/></radialGradient>'
        '<linearGradient id="a" gradientUnits="userSpaceOnUse" x1="0" x2="0" y1="%d" y2="%d"><stop stop-color="#A81C36" stop-opacity=".65"/><stop offset="1" stop-color="#6B1426" stop-opacity=".06"/></linearGradient>'
        '<clipPath id="c"><rect width="%d" height="%d" rx="18"/></clipPath>'
        '<clipPath id="w"><rect width="%d" height="%d"><animate attributeName="width" from="0" to="%d" dur="1.8s" calcMode="spline" keyTimes="0;1" keySplines=".2 .7 .2 1"/></rect></clipPath>'
        '</defs><g clip-path="url(#c)"><rect width="%d" height="%d" fill="#0A0A0B"/>%s%s</g></svg>'
        % (W, H, W, H, alt, high, base, W, H, W, H, W, W, H, graph, "".join(o)))


def frame(small):
    W, PAD, size = (480, 28, 62) if small else (880, 36, 92)
    GAP, H = 12, 158 if small else 196
    floor = GAP + (104 if small else 136)
    word, ww = text("Portfolio", PAD - 4, floor, size, WHITE, "big", track=-35)
    head = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" height="%d" role="img" aria-label="Portfolio"><defs>'
            '<clipPath id="c"><rect y="%d" width="%d" height="%d" rx="18"/></clipPath>'
            '<radialGradient id="g"><stop stop-color="#E8304E" stop-opacity=".62"/><stop offset=".4" stop-color="#A81C36" stop-opacity=".26"/><stop offset="1" stop-color="#6B1426" stop-opacity="0"/></radialGradient>'
            % (W, GAP + H, W, GAP + H, GAP, W, H))
    return W, PAD, GAP, H, floor, word, ww, head


def door(small=False):
    """The way to the portfolio: a door with the light on."""
    W, PAD, GAP, H, floor, word, ww, head = frame(small)
    dw, dh = (58, 82) if small else (76, 108)
    dx = W - PAD - dw / 2 - (6 if small else 24)
    L, R, t, foot = dx - dw / 2, dx + dw / 2, floor - dh, GAP + H
    breathe = lambda a, b: '<animate attributeName="opacity" values="%s;%s;%s" keyTimes="0;.5;1" dur="6s" repeatCount="indefinite" calcMode="spline" keySplines=".45 0 .55 1;.45 0 .55 1"/>' % (a, b, a)
    arch = "M%.1f %.1fV%.1fA%.1f %.1f 0 0 1 %.1f %.1fV%.1fZ" % (L, floor, t + dw / 2, dw / 2, dw / 2, R, t + dw / 2, floor)
    return head + (
        '<linearGradient id="d" x1="0" x2="0" y1="0" y2="1"><stop stop-color="#A81C36"/><stop offset=".6" stop-color="#E8304E"/><stop offset="1" stop-color="#FF8093"/></linearGradient>'
        '<linearGradient id="s" gradientUnits="userSpaceOnUse" x1="0" x2="0" y1="%d" y2="%d"><stop stop-color="#E8304E" stop-opacity=".75"/><stop offset="1" stop-color="#A81C36" stop-opacity=".05"/></linearGradient>'
        '</defs><g clip-path="url(#c)"><rect y="%d" width="%d" height="%d" fill="#0A0A0B"/>'
        '<circle cx="%.1f" cy="%.1f" r="%d" fill="url(#g)">%s</circle><rect y="%d" width="%d" height="%d" fill="#0A0A0B" opacity=".55"/>'
        '<path d="M%.1f %dH%.1fL%.1f %dH%.1fZ" fill="url(#s)">%s</path><path d="%s" fill="url(#d)"/><path d="%s" fill="#FFD3DA" opacity=".25">%s</path>%s</g></svg>'
        % (floor, foot, GAP, W, H, dx, floor - dh * .45, dw * 4.6, breathe(.45, 1), floor, W, foot - floor,
           L, floor, R, R + dw * .55, foot, L - dw * 1.5, breathe(.55, 1), arch, arch, breathe(0, .22), word))


def bag(small=False):
    """The way to the portfolio: the bag from the site, with the X-ray light passing over it."""
    import base64
    W, PAD, GAP, H, floor, word, ww, head = frame(small)
    pic = lambda n: "data:image/webp;base64," + base64.b64encode(open(os.path.join(HERE, n + ".webp"), "rb").read()).decode()
    bw = 146 if small else 236
    bh = bw * 600 / 472
    x, y = W - bw - (8 if small else 46), GAP + (16 if small else 14)
    r = 30 if small else 44
    cx, cy = x + bw / 2, y + (H * .5)
    path = [(.02, .30), (.40, -.16), (.36, .22), (-.05, .02), (-.38, .26), (-.30, -.18), (.02, .30)]
    go = '<animateTransform attributeName="transform" type="translate" dur="18s" repeatCount="indefinite" calcMode="spline" keySplines="%s" values="%s"/>' % (
        ";".join([".45 0 .55 1"] * 6), ";".join("%.1f %.1f" % (cx + a * bw * .9, cy + b * H * .8) for a, b in path))
    start = "%.1f %.1f" % (cx + path[0][0] * bw * .9, cy + path[0][1] * H * .8)
    image = lambda n: '<image href="%s" x="%.1f" y="%.1f" width="%d" height="%.1f"/>' % (pic(n), x, y, bw, bh)
    return head + (
        '<clipPath id="l"><circle r="%d" transform="translate(%s)">%s</circle></clipPath>'
        '<pattern id="q" width="12" height="12" patternUnits="userSpaceOnUse"><path d="M12 0H0V12" fill="none" stroke="#FFE8E0" stroke-opacity=".12"/></pattern>'
        '</defs><g clip-path="url(#c)"><rect y="%d" width="%d" height="%d" fill="#0A0A0B"/><circle cx="%.1f" cy="%.1f" r="%d" fill="url(#g)" opacity=".7"/>%s%s'
        '<g clip-path="url(#l)"><rect y="%d" width="%d" height="%d" fill="#B51F3A"/><rect y="%d" width="%d" height="%d" fill="url(#q)"/>%s</g>'
        '<circle r="%d" fill="none" stroke="#FFE8E0" stroke-width="1.5" transform="translate(%s)">%s</circle></g></svg>'
        % (r, start, go, GAP, W, H, cx, GAP + H * .6, bw * 1.25, word, image("bag"), GAP, W, H, GAP, W, H, image("bag-inside"), r, start, go))


if __name__ == "__main__":
    data = json.load(open(sys.argv[2], encoding="utf-8")) if sys.argv[1] == "--from" else fetch(sys.argv[1])
    os.makedirs(OUT, exist_ok=True)
    for name, svg in (("stats", draw(data)), ("stats-phone", draw(data, True)),
                      ("portfolio", bag()), ("portfolio-phone", bag(True))):
        with open(os.path.join(OUT, name + ".svg"), "w", encoding="utf-8", newline="\n") as f:
            f.write(svg)
