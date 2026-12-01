# System Design Course Interface

A course-style reader that combines several open-source system design resources
in one interface. It has modules, lessons, progress tracking, an "On this page"
outline, search, diagrams and dark mode.

| Tab | Content | Source |
|---|---|---|
| **Course** | 14 modules, ~116 lessons: fundamentals, building blocks, worked designs | System Design Primer (CC BY 4.0), Karan Pratap Singh's course (CC BY-NC-ND 4.0), original lessons in `lessons/` |
| **Visual Library** | ~400 one-page visual explainers in 15 categories | ByteByteGo System Design 101 (CC BY-NC-ND 4.0) |
| **Further Reading** | Curated real-world engineering articles | awesome-scalability (MIT) |

## Run it

```bash
python course/fetch_sources.py   # clone/update third-party sources into course/sources/
python course/build.py           # generate course/content.js
python -m http.server 8765       # run from the repo root
# open http://127.0.0.1:8765/course/
```

Run both scripts again from time to time to pick up upstream changes.

## Deploy to Vercel

`vercel.json` at the repo root is preconfigured. Vercel runs
`fetch_sources.py` and `build.py --dist dist` and serves `dist/` as a static site.
No `package.json` or framework is needed.

1. Push the repo to GitHub.
2. In Vercel: **Add New → Project → Import** the repo. Keep **Root Directory** as the repo root
   and **Framework Preset** as "Other". The build settings come from `vercel.json`.
3. Deploy.

**Content selection** is controlled by the `SDP_SOURCES` environment variable
(Project → Settings → Environment Variables):

| Value | Published content |
|---|---|
| *(unset)* / `open` | Primer (CC BY 4.0), awesome-scalability (MIT), original lessons — 58 course lessons + Further Reading |
| `all` | Also Karan Pratap Singh's course and ByteByteGo's guides (CC BY-NC-ND 4.0) — 116 course lessons + Visual Library |

Before setting `all` on a public site, read the CC BY-NC-ND terms. Verbatim, attributed,
non-commercial sharing is allowed, but reorganizing the material into a new course may
count as an adaptation. To keep the full version private, enable Vercel Deployment
Protection (Settings → Deployment Protection).

Test the production build locally: `python course/build.py --dist dist`, then
`python -m http.server -d dist`.

## Customize

* **Curriculum**: edit `CURRICULUM` in `build.py`. Lessons can reference primer sections,
  Karan's chapters (`("k", "<chapter title>")`) or files in `lessons/` (`("c", "<file>")`).
* **Your own lessons**: add `lessons/<name>.md` starting with a `# Title`. Markdown,
  ```` ```mermaid ```` diagrams and `<details>` self-check questions are supported.

## Licensing

Third-party content is shown with attribution. Karan Pratap Singh's course and
ByteByteGo's guides are licensed **CC BY-NC-ND 4.0**, so public builds leave them out
by default (see Deploy above). `sources/` and `content.js` are git-ignored, so that
content is never committed to your repository; it's fetched at build time.

The lessons in `lessons/` were written by Claude (AI-generated) for this course. Check
important facts against the other sources.
