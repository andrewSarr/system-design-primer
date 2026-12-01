#!/usr/bin/env python3
"""Build a course-style interface from the System Design Primer plus other
open-source system design material.

Sources:
  primer  this repository (README, solutions, notebooks)
  karan   course/sources/system-design        (Karan Pratap Singh)
  bbg     course/sources/system-design-101    (ByteByteGo)
  scal    course/sources/awesome-scalability  (Binh Nguyen)
  claude  course/lessons/*.md                 (original lessons for this course)

Missing third-party sources are skipped with a warning; run
course/fetch_sources.py to clone them.

Usage:
  python course/build.py               # local: writes course/content.js
  python course/build.py --dist dist   # deployable static site in dist/

Environment:
  SDP_SOURCES=open   only openly licensed sources (primer, scal, claude)
  SDP_SOURCES=all    also the CC BY-NC-ND sources (karan, bbg)
  Default: "all" for local builds, "open" for --dist builds.
"""
import argparse
import json
import os
import posixpath
import re
import shutil
import sys
import unicodedata

NC_SOURCES = ("karan", "bbg")
ARGS = argparse.Namespace(dist=None)
copied_assets = set()   # (src, path) of local images referenced by lessons

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

SOURCES = {
    "primer": {"name": "The System Design Primer", "author": "Donne Martin",
               "license": "CC BY 4.0",
               "url": "https://github.com/donnemartin/system-design-primer",
               "blob": "https://github.com/donnemartin/system-design-primer/blob/master/",
               "dir": ROOT, "web": "../"},
    "karan": {"name": "System Design course", "author": "Karan Pratap Singh",
              "license": "CC BY-NC-ND 4.0",
              "url": "https://github.com/karanpratapsingh/system-design",
              "blob": "https://github.com/karanpratapsingh/system-design/blob/main/",
              "dir": os.path.join(HERE, "sources", "system-design"),
              "web": "sources/system-design/"},
    "bbg": {"name": "System Design 101", "author": "ByteByteGo",
            "license": "CC BY-NC-ND 4.0",
            "url": "https://github.com/ByteByteGoHq/system-design-101",
            "blob": "https://github.com/ByteByteGoHq/system-design-101/blob/main/",
            "dir": os.path.join(HERE, "sources", "system-design-101"),
            "web": "sources/system-design-101/"},
    "scal": {"name": "awesome-scalability", "author": "Binh Nguyen",
             "license": "MIT",
             "url": "https://github.com/binhnguyennus/awesome-scalability",
             "blob": "https://github.com/binhnguyennus/awesome-scalability/blob/master/",
             "dir": os.path.join(HERE, "sources", "awesome-scalability"),
             "web": "sources/awesome-scalability/"},
    "claude": {"name": "Written for this course", "author": "Claude (AI-generated)",
               "license": "Original",
               "url": "", "blob": "",
               "dir": os.path.join(HERE, "lessons"), "web": "lessons/"},
}

# --------------------------------------------------------------------------
# Course curriculum: (module title, blurb, [lesson specs])
#   ("h2", title[, rename])           primer README h2 section
#   ("h3", h2, h3[, intro])           primer README h3 section (intro: include h2 preface)
#   ("sd", dir)                       primer system design solution
#   ("ood", notebook)                 primer object-oriented design notebook
#   ("k", h1[, rename])               Karan's course chapter
#   ("c", file)                       course/lessons/<file>.md
# --------------------------------------------------------------------------
APPROACH = "How to approach a system design interview question"
CURRICULUM = [
    ("Getting Started", "Why system design matters and how to study it.", [
        ("h2", "Motivation", "Introduction"),
        ("k", "What is system design?"),
        ("h2", "Study guide"),
        ("h2", "System design topics: start here"),
        ("h2", "Anki flashcards", "Flashcards & practice"),
    ]),
    ("The Interview Framework", "A repeatable approach to any design question.", [
        ("h3", APPROACH, "Step 1: Outline use cases, constraints, and assumptions", True),
        ("h3", APPROACH, "Step 2: Create a high level design"),
        ("h3", APPROACH, "Step 3: Design core components"),
        ("h3", APPROACH, "Step 4: Scale the design"),
        ("k", "System Design Interviews", "Interview walkthrough & checklist"),
        ("h3", APPROACH, "Back-of-the-envelope calculations"),
        ("h3", "Appendix", "Powers of two table"),
        ("h3", "Appendix", "Latency numbers every programmer should know"),
    ]),
    ("Networking Fundamentals", "How machines find and talk to each other.", [
        ("k", "IP"),
        ("k", "OSI Model"),
        ("k", "TCP and UDP"),
        ("h2", "Communication", "HTTP, TCP, UDP, RPC and REST"),
        ("k", "REST, GraphQL, gRPC"),
        ("k", "Long polling, WebSockets, Server-Sent Events (SSE)"),
    ]),
    ("Trade-offs & Guarantees", "Core trade-offs every distributed system makes.", [
        ("h2", "Performance vs scalability"),
        ("h2", "Latency vs throughput"),
        ("k", "Scalability"),
        ("k", "Availability"),
        ("h2", "Availability patterns"),
        ("h2", "Availability vs consistency", "Availability vs consistency (CAP)"),
        ("k", "CAP Theorem"),
        ("k", "PACELC Theorem"),
        ("h2", "Consistency patterns"),
        ("k", "SLA, SLO, SLI"),
    ]),
    ("Traffic & Edge", "DNS, CDNs, load balancers, proxies and gateways.", [
        ("h2", "Domain name system", "DNS (primer)"),
        ("k", "Domain Name System (DNS)", "DNS deep dive"),
        ("h2", "Content delivery network", "CDN (primer)"),
        ("k", "Content Delivery Network (CDN)", "CDN deep dive"),
        ("h2", "Load balancer", "Load balancer (primer)"),
        ("k", "Load Balancing", "Load balancing deep dive"),
        ("k", "Clustering"),
        ("h2", "Reverse proxy (web server)"),
        ("k", "Proxy", "Forward & reverse proxies"),
        ("k", "API Gateway"),
    ]),
    ("Databases & Storage", "Storing data reliably and at scale.", [
        ("k", "Storage"),
        ("k", "Databases and DBMS"),
        ("h3", "Database", "Relational database management system (RDBMS)", True),
        ("k", "SQL databases"),
        ("h3", "Database", "NoSQL"),
        ("k", "NoSQL databases"),
        ("h3", "Database", "SQL or NoSQL"),
        ("k", "SQL vs NoSQL databases"),
        ("k", "Database Replication"),
        ("k", "Indexes"),
        ("k", "Normalization and Denormalization"),
        ("k", "ACID and BASE consistency models"),
        ("k", "Transactions"),
        ("k", "Distributed Transactions"),
        ("k", "Sharding"),
        ("k", "Consistent Hashing"),
        ("k", "Database Federation"),
    ]),
    ("Caching", "Serving hot data fast.", [
        ("h2", "Cache", "Caching (primer)"),
        ("k", "Caching", "Caching deep dive"),
    ]),
    ("Messaging & Asynchronism", "Decoupling work with queues and events.", [
        ("h2", "Asynchronism"),
        ("k", "Message Brokers"),
        ("k", "Message Queues"),
        ("k", "Publish-Subscribe"),
        ("k", "Enterprise Service Bus (ESB)"),
    ]),
    ("Architecture Patterns", "How services are structured and kept healthy.", [
        ("h2", "Application layer"),
        ("k", "N-tier architecture"),
        ("k", "Monoliths and Microservices"),
        ("k", "Service Discovery"),
        ("k", "Event-Driven Architecture (EDA)"),
        ("k", "Event Sourcing"),
        ("k", "Command and Query Responsibility Segregation (CQRS)"),
        ("k", "Circuit breaker"),
        ("k", "Idempotency"),
        ("k", "Geohashing and Quadtrees"),
        ("k", "Virtual Machines (VMs) and Containers"),
        ("k", "Disaster recovery"),
    ]),
    ("Security", "Authentication, authorization and transport security.", [
        ("h2", "Security", "Security basics"),
        ("k", "OAuth 2.0 and OpenID Connect (OIDC)"),
        ("k", "Single Sign-On (SSO)"),
        ("k", "SSL, TLS, mTLS"),
    ]),
    ("Core Distributed Components", "Building blocks you design from scratch.", [
        ("k", "Rate Limiting", "Rate limiting concepts"),
        ("c", "rate-limiter"),
        ("c", "unique-id-generator"),
        ("c", "key-value-store"),
    ]),
    ("System Design Problems", "End-to-end designs of real products.", [
        ("h2", "System design interview questions with solutions", "Overview"),
        ("sd", "pastebin"),
        ("k", "URL Shortener", "Design a URL shortener (TinyURL)"),
        ("sd", "twitter"),
        ("k", "Twitter", "Design Twitter (alternative take)"),
        ("c", "newsfeed"),
        ("c", "instagram"),
        ("k", "WhatsApp", "Design WhatsApp"),
        ("c", "youtube"),
        ("k", "Netflix", "Design Netflix"),
        ("k", "Uber", "Design Uber"),
        ("c", "proximity-service"),
        ("c", "quora"),
        ("c", "typeahead"),
        ("c", "google-docs"),
        ("sd", "web_crawler"),
        ("sd", "mint"),
        ("sd", "social_graph"),
        ("sd", "query_cache"),
        ("sd", "sales_rank"),
        ("sd", "scaling_aws"),
    ]),
    ("Object-Oriented Design", "Class-level designs with Python solutions.", [
        ("h2", "Object-oriented design interview questions with solutions", "Overview"),
        ("ood", "hash_table/hash_map.ipynb"),
        ("ood", "lru_cache/lru_cache.ipynb"),
        ("ood", "call_center/call_center.ipynb"),
        ("ood", "deck_of_cards/deck_of_cards.ipynb"),
        ("ood", "parking_lot/parking_lot.ipynb"),
        ("ood", "online_chat/online_chat.ipynb"),
    ]),
    ("Going Further", "More questions and how real companies built their systems.", [
        ("h3", "Appendix", "Additional system design interview questions"),
        ("h3", "Appendix", "Real world architectures"),
        ("h3", "Appendix", "Company architectures"),
        ("h3", "Appendix", "Company engineering blogs"),
        ("k", "Next Steps", "Next steps & references"),
    ]),
]


def warn(msg):
    print("warning:", msg, file=sys.stderr)


def source_mode():
    mode = os.environ.get("SDP_SOURCES") or ("open" if ARGS.dist else "all")
    if mode not in ("open", "all"):
        sys.exit("SDP_SOURCES must be 'open' or 'all'")
    return mode


def available(src):
    if src in NC_SOURCES and source_mode() == "open":
        return False
    return os.path.isdir(SOURCES[src]["dir"])


def read(src, path):
    with open(os.path.join(SOURCES[src]["dir"], path), encoding="utf-8") as f:
        return f.read()


def github_slug(text, seen):
    """Reproduce GitHub's heading anchor algorithm."""
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = text.replace("`", "").replace("*", "").strip().lower()
    out = []
    for ch in text:
        if ch in " -_" or unicodedata.category(ch)[0] in "LN":
            out.append("-" if ch == " " else ch)
    slug = "".join(out)
    base, n = slug, seen.get(slug, 0)
    if n:
        slug = "%s-%d" % (base, n)
    seen[base] = n + 1
    return slug


def parse_headings(md):
    result, fence = [], False
    for i, line in enumerate(md.split("\n")):
        if line.lstrip().startswith("```"):
            fence = not fence
            continue
        m = None if fence else re.match(r"^(#{1,6})\s+(.*?)\s*#*\s*$", line)
        if m:
            result.append((i, len(m.group(1)), m.group(2)))
    return result


class Doc:
    def __init__(self, src, path, md):
        self.src, self.path = src, path
        self.lines = md.split("\n")
        seen = {}
        self.headings = [(i, lvl, txt, github_slug(txt, seen))
                         for i, lvl, txt in parse_headings(md)]

    def section(self, level, title, parent=None):
        hs = self.headings
        start_idx = 0
        if parent:
            start_idx = next(k for k, h in enumerate(hs)
                             if h[1] == parent[0] and h[2] == parent[1])
        for k in range(start_idx, len(hs)):
            if hs[k][1] == level and hs[k][2] == title:
                end = len(self.lines)
                for h in hs[k + 1:]:
                    if h[1] <= level:
                        end = h[0]
                        break
                return hs[k][0], end
        raise KeyError("Heading not found in %s/%s: %s" % (self.src, self.path, title))


lessons = {}       # id -> lesson
anchor_map = {}    # (src, path, slug) -> (lesson_id, slug)
file_map = {}      # (src, path) -> lesson_id
pending = []       # (lesson, doc)


def make_id(title, prefix=""):
    base = prefix + re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:60]
    lid = base
    n = 2
    while lid in lessons:
        lid = "%s-%d" % (base, n)
        n += 1
    return lid


def add_lesson(title, doc, start, end, prefix_lines=None, subtitle=None, lid=None):
    lid = lid or make_id(title, "" if doc.src == "primer" else doc.src[0] + "-")
    lesson = {"id": lid, "title": title, "subtitle": subtitle, "src": doc.src,
              "_raw": doc.lines[start + 1:end], "_prefix": prefix_lines or []}
    for i, lvl, txt, slug in doc.headings:
        if start <= i < end:
            anchor_map[(doc.src, doc.path, slug)] = (lid, slug)
    lesson["_slugs"] = [(slug, lvl, txt) for i, lvl, txt, slug in doc.headings
                        if start < i < end]
    lessons[lid] = lesson
    pending.append((lesson, doc))
    return lesson


def notebook_to_md(path):
    nb = json.loads(read("primer", path))
    parts = []
    for cell in nb["cells"]:
        src = "".join(cell["source"])
        if cell["cell_type"] == "markdown":
            if "This notebook was prepared by" not in src:
                parts.append(src)
        elif cell["cell_type"] == "code":
            code = "\n".join(l for l in src.split("\n") if not l.startswith("%%"))
            if code.strip():
                parts.append("```python\n" + code.strip("\n") + "\n```")
    return "\n\n".join(parts)


def fix_solution_images(path, md):
    """Imgur links in primer solutions are often dead; use local diagrams."""
    d = posixpath.dirname(path)
    name = posixpath.basename(d)
    imgs = re.findall(r"https?://i\.imgur\.com/([A-Za-z0-9]+\.\w+)", md)
    local = [f for f in (name + "_basic.png", name + ".png")
             if os.path.exists(os.path.join(ROOT, d, f))]
    for k, img in enumerate(imgs):
        if os.path.exists(os.path.join(ROOT, "images", img)):
            md = md.replace("http://i.imgur.com/" + img, "../../../images/" + img)
        elif len(imgs) == len(local):
            md = md.replace("http://i.imgur.com/" + img, local[k])
        else:
            md = md.replace("http://i.imgur.com/", "https://i.imgur.com/")
    return md


LINK_RE = re.compile(r"(\]\(|src=\"|href=\")([^)\"\s]+)")


def rewrite_links(text, doc):
    src, src_dir = doc.src, posixpath.dirname(doc.path)
    info = SOURCES[src]

    def resolve(m):
        prefix, target = m.group(1), m.group(2)
        if re.match(r"^[a-z]+:", target):
            return m.group(0)
        path, _, frag = target.partition("#")
        full = posixpath.normpath(posixpath.join(src_dir, path)) if path else doc.path
        frag = frag.lower()
        if frag and (src, full, frag) in anchor_map:
            lid, slug = anchor_map[(src, full, frag)]
            return prefix + "#/" + lid + ("/" + slug if slug else "")
        if (src, full) in file_map:
            return prefix + "#/" + file_map[(src, full)] + ("/" + frag if frag else "")
        if re.search(r"\.(png|jpe?g|gif|svg|webp)$", full, re.I):
            copied_assets.add((src, full))
            return prefix + info["web"] + full
        if not path and frag:
            return m.group(0)
        if not info["blob"]:
            return m.group(0)
        return prefix + info["blob"] + full + ("#" + frag if frag else "")

    return LINK_RE.sub(resolve, text)


def front_matter(md):
    m = re.match(r"^---\n(.*?)\n---\n", md, re.S)
    if not m:
        return {}, md
    meta, key = {}, None
    for line in m.group(1).split("\n"):
        kv = re.match(r"^(\w+):\s*(.*)$", line)
        if kv:
            key, val = kv.group(1), kv.group(2).strip().strip("'\"")
            meta[key] = val if val else []
        elif key and line.strip().startswith("- "):
            if not isinstance(meta[key], list):
                meta[key] = []
            meta[key].append(line.strip()[2:].strip().strip("'\""))
    return meta, md[m.end():]


# ---------------------------------------------------------------- tracks ----

def course_blurb(karan):
    names = "the System Design Primer, " + ("Karan Pratap Singh's course, " if karan else "")
    return ("Fundamentals, building blocks and worked designs — aggregated from "
            + names + "and original lessons, organized as one step-by-step path.")


def build_course(readme, karan):
    modules = []
    for mtitle, blurb, specs in CURRICULUM:
        ids = []
        for spec in specs:
            kind = spec[0]
            l = None
            if kind == "h2":
                s, e = readme.section(2, spec[1])
                l = add_lesson(spec[2] if len(spec) > 2 else spec[1], readme, s, e)
            elif kind == "h3":
                parent, h3 = spec[1], spec[2]
                ps, _ = readme.section(2, parent)
                s, e = readme.section(3, h3, parent=(2, parent))
                prefix = readme.lines[ps + 1:s] if len(spec) > 3 and spec[3] else None
                l = add_lesson(h3, readme, s, e, prefix, subtitle=parent)
                if prefix is not None:
                    for i, lvl, txt, slug in readme.headings:
                        if i == ps:
                            anchor_map[("primer", "README.md", slug)] = (l["id"], "")
            elif kind == "sd":
                path = "solutions/system_design/%s/README.md" % spec[1]
                doc = Doc("primer", path, fix_solution_images(path, read("primer", path)))
                h1 = next(h for h in doc.headings if h[1] == 1)
                l = add_lesson(h1[2], doc, h1[0], len(doc.lines))
                file_map[("primer", path)] = l["id"]
                file_map[("primer", posixpath.dirname(path))] = l["id"]
            elif kind == "ood":
                path = "solutions/object_oriented_design/" + spec[1]
                doc = Doc("primer", path, notebook_to_md(path))
                h1 = next(h for h in doc.headings if h[1] == 1)
                l = add_lesson(h1[2], doc, h1[0], len(doc.lines))
                file_map[("primer", path)] = l["id"]
                file_map[("primer", posixpath.dirname(path))] = l["id"]
            elif kind == "k":
                if not karan:
                    continue
                s, e = karan.section(1, spec[1])
                l = add_lesson(spec[2] if len(spec) > 2 else spec[1], karan, s, e)
            elif kind == "c":
                path = spec[1] + ".md"
                if not os.path.exists(os.path.join(SOURCES["claude"]["dir"], path)):
                    warn("missing course/lessons/" + path)
                    continue
                doc = Doc("claude", path, read("claude", path))
                h1 = next(h for h in doc.headings if h[1] == 1)
                l = add_lesson(h1[2], doc, h1[0], len(doc.lines),
                               lid="c-" + spec[1])
            ids.append(l["id"])
        modules.append({"title": mtitle, "blurb": blurb, "lessons": ids})
    return {"id": "course", "title": "Course",
            "heading": "The Complete System Design Course",
            "blurb": course_blurb(karan),
            "modules": [m for m in modules if m["lessons"]]}


def build_library():
    base = SOURCES["bbg"]["dir"]
    cats = {}
    for f in os.listdir(os.path.join(base, "data", "categories")):
        meta, body = front_matter(read("bbg", "data/categories/" + f))
        cats[f[:-3]] = {"title": meta.get("title", f[:-3]), "blurb":
                        meta.get("description", ""), "sort": int(meta.get("sort") or 999),
                        "lessons": []}
    for f in sorted(os.listdir(os.path.join(base, "data", "guides"))):
        if not f.endswith(".md"):
            continue
        path = "data/guides/" + f
        meta, body = front_matter(read("bbg", path))
        if meta.get("draft") == "true":
            continue
        cat = (meta.get("categories") or ["how-it-works"])
        cat = cat[0] if isinstance(cat, list) else cat
        cat = cat if cat in cats else "how-it-works"
        title = meta.get("title", f[:-3])
        doc = Doc("bbg", path, "# " + title + "\n" + body)
        l = add_lesson(title, doc, 0, len(doc.lines), lid="b-" + f[:-3])
        l["image"] = meta.get("image") or ""
        l["blurb"] = meta.get("description", "")
        file_map[("bbg", path)] = l["id"]
        cats[cat]["lessons"].append(l["id"])
    modules = [{"title": c["title"], "blurb": c["blurb"], "lessons": c["lessons"]}
               for c in sorted(cats.values(), key=lambda c: c["sort"]) if c["lessons"]]
    return {"id": "library", "title": "Visual Library", "cards": True,
            "heading": "Visual Library",
            "blurb": "Hundreds of one-page visual explainers by ByteByteGo — quick "
                     "refreshers on protocols, databases, architectures and real-world systems.",
            "modules": modules}


def build_reading():
    doc = Doc("scal", "README.md", read("scal", "README.md"))
    groups = [
        ("Foundations", "Principles and the big picture.", ["Principle"]),
        ("Scalability, Availability & Stability", "Battle-tested patterns.",
         ["Scalability", "Availability", "Stability"]),
        ("Performance & Intelligence", "Speed, ML platforms and data.",
         ["Performance", "Intelligence"]),
        ("Architecture & Interviews", "Architectures and interview prep.",
         ["Architecture", "Interview"]),
        ("Organization & Talks", "Engineering culture and conference talks.",
         ["Organization", "Talk"]),
    ]
    modules = []
    for title, blurb, sections in groups:
        ids = []
        for sec in sections:
            try:
                s, e = doc.section(2, sec)
            except KeyError as err:
                warn(str(err))
                continue
            ids.append(add_lesson(sec, doc, s, e)["id"])
        modules.append({"title": title, "blurb": blurb, "lessons": ids})
    return {"id": "reading", "title": "Further Reading",
            "heading": "Further Reading",
            "blurb": "A curated map of real-world engineering articles on scalability, "
                     "availability, stability and performance (awesome-scalability).",
            "modules": modules}


def build():
    mode = source_mode()
    print("Sources:", "open licenses only" if mode == "open" else "all (incl. CC BY-NC-ND)")
    if ARGS.dist:  # primer files are copied into <dist>/repo/
        SOURCES["primer"]["web"] = "repo/"
    readme = Doc("primer", "README.md", read("primer", "README.md"))
    karan = None
    if available("karan"):
        karan = Doc("karan", "README.md", read("karan", "README.md"))
    elif mode == "all":
        warn("Karan's course not found; run course/fetch_sources.py")

    tracks = [build_course(readme, karan)]
    if available("bbg"):
        tracks.append(build_library())
    elif mode == "all":
        warn("ByteByteGo guides not found; run course/fetch_sources.py")
    if available("scal"):
        tracks.append(build_reading())
    else:
        warn("awesome-scalability not found; run course/fetch_sources.py")

    for lesson, doc in pending:
        md = "\n".join(lesson.pop("_prefix") + lesson.pop("_raw")).strip("\n")
        md = rewrite_links(md, doc)
        md = re.sub(r"\*\*\[⬆ back to top\]\([^)]*\)\*\*", "", md)
        md = re.sub(r"\n\s*\[(?:Back to top|⬆[^\]]*)\]\(#[^)]*\)\s*\n", "\n", md, flags=re.I)
        words = len(re.findall(r"\w+", md))
        lesson["md"] = md
        lesson["minutes"] = max(1, round(words / 200))
        lesson["toc"] = [{"slug": s, "level": lvl, "text": re.sub(r"[`*]|\[|\]\([^)]*\)", "", t)}
                         for s, lvl, t in lesson.pop("_slugs")]
        info = SOURCES[doc.src]
        lesson["source"] = info["blob"] + doc.path if info["blob"] else ""

    used = {l["src"] for l in lessons.values()}
    srcs = {k: {kk: v[kk] for kk in ("name", "author", "license", "url")}
            for k, v in SOURCES.items() if k in used}
    data = {"title": "System Design Course", "tracks": tracks,
            "lessons": lessons, "sources": srcs}

    out_dir = HERE
    if ARGS.dist:
        out_dir = os.path.abspath(ARGS.dist)
        if os.path.isdir(out_dir):
            shutil.rmtree(out_dir)
        os.makedirs(out_dir)
        for f in ("index.html", "app.js", "style.css"):
            shutil.copy(os.path.join(HERE, f), out_dir)
        for src, path in sorted(copied_assets):
            info = SOURCES[src]
            from_path = os.path.join(info["dir"], path)
            if not os.path.exists(from_path):
                warn("missing image %s/%s" % (src, path))
                continue
            to_path = os.path.join(out_dir, info["web"], path)
            os.makedirs(os.path.dirname(to_path), exist_ok=True)
            shutil.copy(from_path, to_path)
    out = os.path.join(out_dir, "content.js")
    with open(out, "w", encoding="utf-8") as f:
        f.write("window.COURSE = ")
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";\n")
    for t in tracks:
        n = sum(len(m["lessons"]) for m in t["modules"])
        print("%-16s %2d modules, %3d lessons" % (t["title"], len(t["modules"]), n))
    print("-> %s (%.1f MB)" % (out, os.path.getsize(out) / 1e6))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--dist", help="write a deployable static site to this directory")
    ARGS = parser.parse_args()
    build()
