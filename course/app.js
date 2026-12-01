(function () {
  'use strict';

  var C = window.COURSE;
  if (!C) {
    document.getElementById('main').innerHTML =
      '<p>content.js is missing. Run <code>python course/build.py</code> first.</p>';
    return;
  }

  var $ = function (s, el) { return (el || document).querySelector(s); };
  var esc = function (s) {
    return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c];
    });
  };

  // ---------- State ----------
  var KEY = 'sdp-progress-v1';
  var state = JSON.parse(localStorage.getItem(KEY) || '{}');
  state.done = state.done || {};
  state.open = state.open || {};
  state.lastByTrack = state.lastByTrack || {};
  var save = function () { localStorage.setItem(KEY, JSON.stringify(state)); };

  // ---------- Indexes ----------
  var trackById = {}, moduleOf = {}, trackOf = {};
  C.tracks.forEach(function (t) {
    trackById[t.id] = t;
    t.order = [];
    t.modules.forEach(function (m, i) {
      m.index = i;
      m.key = t.id + ':' + i;
      m.lessons.forEach(function (id) { moduleOf[id] = m; trackOf[id] = t; t.order.push(id); });
    });
    t.minutes = t.order.reduce(function (s, id) { return s + C.lessons[id].minutes; }, 0);
  });
  var doneCount = function (ids) { return ids.filter(function (id) { return state.done[id]; }).length; };
  var currentTrack = C.tracks[0];

  // ---------- Tabs ----------
  $('#tabs').innerHTML = C.tracks.map(function (t) {
    return '<a href="#/t/' + t.id + '" data-track="' + t.id + '">' + esc(t.title) + '</a>';
  }).join('');
  function setTrack(t) {
    currentTrack = t;
    document.querySelectorAll('#tabs a').forEach(function (a) {
      a.classList.toggle('active', a.dataset.track === t.id);
    });
  }

  // ---------- Markdown ----------
  marked.setOptions({ gfm: true, breaks: false });
  function render(md) {
    var tmp = document.createElement('div');
    tmp.innerHTML = marked.parse(md);
    tmp.querySelectorAll('pre code').forEach(function (el) {
      var lang = (el.className.match(/language-(\w+)/) || [])[1];
      if (lang === 'mermaid') {
        var div = document.createElement('div');
        div.className = 'mermaid';
        div.textContent = el.textContent;
        el.parentNode.replaceWith(div);
      } else if (window.hljs && lang && hljs.getLanguage(lang)) {
        hljs.highlightElement(el);
      }
    });
    tmp.querySelectorAll('a[href^="http"]').forEach(function (a) { a.target = '_blank'; a.rel = 'noopener'; });
    tmp.querySelectorAll('img').forEach(function (img) { img.loading = 'lazy'; });
    return tmp;
  }
  function runMermaid() {
    if (!window.mermaid || !document.querySelector('.mermaid')) return;
    var dark = document.documentElement.dataset.theme === 'dark';
    mermaid.initialize({ startOnLoad: false, theme: dark ? 'dark' : 'neutral', securityLevel: 'strict' });
    mermaid.run({ querySelector: '.mermaid' }).catch(function () {});
  }

  // ---------- Sidebar ----------
  function renderOutline(activeId) {
    var t = currentTrack;
    $('#outline').innerHTML = t.modules.map(function (m) {
      var d = doneCount(m.lessons), all = d === m.lessons.length;
      var open = state.open[m.key] || (activeId && moduleOf[activeId] === m);
      var items = m.lessons.map(function (id) {
        var l = C.lessons[id];
        return '<li><a class="lesson-link' + (state.done[id] ? ' done' : '') +
          (id === activeId ? ' active' : '') + '" href="#/' + id + '">' +
          '<span class="check"></span><span>' + esc(l.title) +
          (l.src === 'claude' ? ' <em class="tag">new</em>' : '') + '</span></a></li>';
      }).join('');
      return '<div class="module' + (open ? ' open' : '') + (all ? ' complete' : '') + '" data-key="' + m.key + '">' +
        '<button class="module-head"><span class="module-num">' + (all ? '✓' : m.index + 1) +
        '</span><span class="module-title">' + esc(m.title) +
        '<br><span class="module-count">' + d + ' / ' + m.lessons.length + ' lessons</span></span>' +
        '<svg class="chev" width="14" height="14" viewBox="0 0 24 24"><path d="M9 6l6 6-6 6" fill="none" stroke="currentColor" stroke-width="2"/></svg>' +
        '</button><ul class="lesson-list">' + items + '</ul></div>';
    }).join('');

    var d = doneCount(t.order), pct = Math.round(100 * d / t.order.length);
    $('#progress-label').textContent = t.title + ' progress';
    $('#progress-pct').textContent = pct + '%';
    $('#progress-bar').style.width = pct + '%';
    $('#progress-sub').textContent = d + ' of ' + t.order.length + ' lessons completed';
    var active = $('.lesson-link.active');
    if (active) active.scrollIntoView({ block: 'nearest' });
  }
  $('#outline').addEventListener('click', function (e) {
    var head = e.target.closest('.module-head');
    if (head) {
      var mod = head.parentNode;
      mod.classList.toggle('open');
      state.open[mod.dataset.key] = mod.classList.contains('open');
      save();
    }
    if (e.target.closest('.lesson-link')) document.body.classList.remove('nav-open');
  });

  // ---------- Track home ----------
  function renderHome(t, filter) {
    setTrack(t);
    var d = doneCount(t.order);
    var next = state.lastByTrack[t.id] || t.order.find(function (id) { return !state.done[id]; }) || t.order[0];
    var label = d === 0 && !state.lastByTrack[t.id] ? 'Start learning' : 'Continue: ' + C.lessons[next].title;
    var hero = '<section class="hero hero-' + t.id + '"><h1>' + esc(t.heading) + '</h1><p>' + esc(t.blurb) + '</p>' +
      '<div class="hero-stats"><div><b>' + t.modules.length + '</b>' + (t.cards ? 'categories' : 'modules') +
      '</div><div><b>' + t.order.length + '</b>lessons</div><div><b>~' + Math.max(1, Math.round(t.minutes / 60)) +
      ' h</b>reading</div><div><b>' + Math.round(100 * d / t.order.length) + '%</b>complete</div></div>' +
      '<a class="btn" href="#/' + next + '">' + esc(label) + ' →</a></section>';

    var body;
    if (t.cards) {
      var chips = '<div class="chips"><a href="#/t/' + t.id + '" class="chip' + (filter == null ? ' active' : '') + '">All</a>' +
        t.modules.map(function (m) {
          return '<a href="#/t/' + t.id + '/' + m.index + '" class="chip' + (String(filter) === String(m.index) ? ' active' : '') + '">' +
            esc(m.title) + ' <span>' + m.lessons.length + '</span></a>';
        }).join('') + '</div>';
      var mods = filter == null ? t.modules : [t.modules[filter]].filter(Boolean);
      body = chips + mods.map(function (m) {
        return '<h2 class="section-title">' + esc(m.title) + '</h2>' + (m.blurb ? '<p class="section-blurb">' + esc(m.blurb) + '</p>' : '') +
          '<div class="guide-grid">' + m.lessons.map(function (id) {
            var l = C.lessons[id];
            return '<a class="guide-card' + (state.done[id] ? ' done' : '') + '" href="#/' + id + '">' +
              (l.image ? '<div class="thumb"><img loading="lazy" src="' + esc(l.image) + '" alt=""></div>' : '') +
              '<div class="guide-body"><h3>' + esc(l.title) + '</h3>' +
              (l.blurb ? '<p>' + esc(l.blurb) + '</p>' : '') + '</div></a>';
          }).join('') + '</div>';
      }).join('');
    } else {
      body = '<h2 class="section-title">Course outline</h2><div class="module-grid">' + t.modules.map(function (m) {
        var md = doneCount(m.lessons);
        var mins = m.lessons.reduce(function (s, id) { return s + C.lessons[id].minutes; }, 0);
        var first = m.lessons.find(function (id) { return !state.done[id]; }) || m.lessons[0];
        var srcs = {};
        m.lessons.forEach(function (id) { srcs[C.lessons[id].src] = 1; });
        return '<a class="module-card" href="#/' + first + '">' +
          '<span class="kicker">Module ' + (m.index + 1) + '</span>' +
          '<h3>' + esc(m.title) + '</h3><p>' + esc(m.blurb) + '</p>' +
          '<span class="meta">' + m.lessons.length + ' lessons · ~' + mins + ' min · ' + md + ' done</span>' +
          '<div class="bar"><div class="bar-fill" style="width:' + (100 * md / m.lessons.length) + '%"></div></div>' +
          '<div class="src-dots">' + Object.keys(srcs).map(function (s) {
            return '<span class="src-dot src-' + s + '" title="' + esc(C.sources[s].author) + '"></span>';
          }).join('') + '</div></a>';
      }).join('') + '</div>' + sourcesFooter();
    }
    $('#main').innerHTML = hero + body;
    $('#toc').innerHTML = '';
    document.title = t.heading + ' — System Design';
    renderOutline(null);
    window.scrollTo(0, 0);
  }

  function sourcesFooter() {
    return '<h2 class="section-title" style="margin-top:40px">Sources & licenses</h2><div class="sources">' +
      Object.keys(C.sources).map(function (k) {
        var s = C.sources[k];
        return '<div class="source-row"><span class="src-dot src-' + k + '"></span><div><b>' +
          (s.url ? '<a href="' + esc(s.url) + '" target="_blank" rel="noopener">' + esc(s.name) + '</a>' : esc(s.name)) +
          '</b> — ' + esc(s.author) + ' <span class="lic">' + esc(s.license) + '</span></div></div>';
      }).join('') +
      '<p class="note">Third-party content is shown with attribution under its original license; follow each link for the full terms. ' +
      'Lessons marked “new” were written for this course by Claude (AI-generated).</p></div>';
  }

  // ---------- Lesson ----------
  var spy = null;
  function renderLesson(id, anchor) {
    var l = C.lessons[id], t = trackOf[id], m = moduleOf[id];
    setTrack(t);
    var idx = t.order.indexOf(id);
    var prev = C.lessons[t.order[idx - 1]], next = C.lessons[t.order[idx + 1]];
    state.lastByTrack[t.id] = id; save();

    var body = render(l.md);
    var hs = body.querySelectorAll('h1,h2,h3,h4,h5,h6');
    hs.forEach(function (h, i) { if (l.toc[i]) h.id = l.toc[i].slug; });

    var s = C.sources[l.src];
    var badge = l.src === 'claude'
      ? '<div class="src-badge src-claude-b"><span class="src-dot src-claude"></span>Original lesson written for this course by Claude (AI-generated). Cross-check key facts with the linked sources.</div>'
      : '<div class="src-badge"><span class="src-dot src-' + l.src + '"></span>From <a href="' + esc(s.url) + '" target="_blank" rel="noopener">' +
        esc(s.name) + '</a> by ' + esc(s.author) + ' · <span class="lic">' + esc(s.license) + '</span></div>';

    var done = !!state.done[id];
    $('#main').innerHTML =
      '<div class="crumbs"><a href="#/t/' + t.id + '">' + esc(t.title) + '</a> · ' +
      (t.cards ? '' : 'Module ' + (m.index + 1) + ' · ') + esc(m.title) +
      (l.subtitle ? ' · ' + esc(l.subtitle) : '') + '</div>' +
      '<h1 class="lesson-title">' + esc(l.title) + '</h1>' +
      '<div class="lesson-meta"><span>Lesson ' + (m.lessons.indexOf(id) + 1) + ' of ' + m.lessons.length +
      '</span><span>' + l.minutes + ' min read</span>' +
      '<span class="pill' + (done ? ' done' : '') + '">' + (done ? 'Completed' : 'Not completed') + '</span></div>' +
      badge + '<article class="prose" id="prose"></article>' +
      '<div class="lesson-actions"><button class="btn' + (done ? ' done' : '') + '" id="done-btn">' +
      (done ? '✓ Completed' : 'Mark as completed') + '</button></div>' +
      '<nav class="pager">' +
      (prev ? '<a class="prev" href="#/' + prev.id + '"><small>← Previous</small>' + esc(prev.title) + '</a>' : '') +
      (next ? '<a class="next" href="#/' + next.id + '"><small>Next →</small>' + esc(next.title) + '</a>' : '') +
      '</nav>' + (l.source ? '<a class="source-link" href="' + esc(l.source) + '" target="_blank" rel="noopener">View original source</a>' : '');
    var prose = $('#prose');
    while (body.firstChild) prose.appendChild(body.firstChild);
    runMermaid();

    $('#done-btn').onclick = function () {
      if (state.done[id]) delete state.done[id];
      else state.done[id] = Date.now();
      save();
      if (state.done[id] && next) location.hash = '#/' + next.id;
      else renderLesson(id);
    };

    var tocItems = l.toc.filter(function (x) { return x.level <= 4 && !/^source\(s\)/i.test(x.text); });
    $('#toc').innerHTML = tocItems.length > 1
      ? '<h4>On this page</h4>' + tocItems.map(function (x) {
          return '<a class="l' + x.level + '" href="#/' + id + '/' + x.slug + '">' + esc(x.text) + '</a>';
        }).join('')
      : '';
    setupSpy();

    document.title = l.title + ' — System Design';
    renderOutline(id);
    var target = anchor && document.getElementById(anchor);
    if (target) target.scrollIntoView();
    else window.scrollTo(0, 0);
  }

  function setupSpy() {
    if (spy) spy.disconnect();
    var links = Array.prototype.slice.call(document.querySelectorAll('#toc a'));
    if (!links.length) return;
    var map = {};
    links.forEach(function (a) { map[a.getAttribute('href').split('/').pop()] = a; });
    spy = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (e.isIntersecting && map[e.target.id]) {
          links.forEach(function (a) { a.classList.remove('active'); });
          map[e.target.id].classList.add('active');
        }
      });
    }, { rootMargin: '-60px 0px -70% 0px' });
    Object.keys(map).forEach(function (slug) {
      var el = document.getElementById(slug);
      if (el) spy.observe(el);
    });
  }

  // ---------- Router ----------
  var current = null;
  function route() {
    var parts = location.hash.replace(/^#\/?/, '').split('/');
    if (parts[0] === 't') {
      current = null;
      var f = parts[2];
      return renderHome(trackById[parts[1]] || C.tracks[0], f === undefined || f === '' ? null : +f);
    }
    var id = parts[0], anchor = decodeURIComponent(parts[1] || '');
    if (id && id === current && anchor) {
      var el = document.getElementById(anchor);
      if (el) { el.scrollIntoView(); return; }
    }
    current = C.lessons[id] ? id : null;
    if (current) renderLesson(id, anchor);
    else renderHome(C.tracks[0], null);
  }
  window.addEventListener('hashchange', route);

  // ---------- Search ----------
  var index = Object.keys(C.lessons).map(function (id) {
    var l = C.lessons[id];
    return { id: id, title: l.title, tl: l.title.toLowerCase(), where: trackOf[id].title + ' · ' + moduleOf[id].title,
             text: l.md.replace(/\]\([^)]*\)/g, ']').replace(/<[^>]+>/g, ' ').replace(/[#*>`|\[\]()_-]+/g, ' ').replace(/\s+/g, ' ').toLowerCase() };
  });
  var input = $('#search'), results = $('#search-results'), sel = 0;
  function search(q) {
    q = q.trim().toLowerCase();
    if (!q) { results.hidden = true; return; }
    var terms = q.split(/\s+/);
    var hits = [];
    for (var j = 0; j < index.length; j++) {
      var d = index[j], score = 0, ok = true;
      for (var i = 0; i < terms.length; i++) {
        var inT = d.tl.indexOf(terms[i]) >= 0, inX = inT || d.text.indexOf(terms[i]) >= 0;
        if (!inX) { ok = false; break; }
        score += (inT ? 10 : 0) + 1;
      }
      if (ok) hits.push({ d: d, score: score + (trackOf[d.id].id === 'course' ? 2 : 0) });
    }
    hits.sort(function (a, b) { return b.score - a.score; });
    hits = hits.slice(0, 15);
    sel = 0;
    var re = new RegExp('(' + terms.map(function (s) { return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); }).join('|') + ')', 'gi');
    results.innerHTML = hits.length ? hits.map(function (h, i) {
      var pos = h.d.text.indexOf(terms[0]);
      var snip = pos >= 0 ? h.d.text.substr(Math.max(0, pos - 40), 110) : '';
      return '<a href="#/' + h.d.id + '"' + (i === 0 ? ' class="active"' : '') + '>' +
        esc(h.d.title).replace(re, '<mark>$1</mark>') + '<small>' + esc(h.d.where) +
        (snip ? ' — …' + esc(snip).replace(re, '<mark>$1</mark>') + '…' : '') + '</small></a>';
    }).join('') : '<div class="search-empty">No lessons match “' + esc(q) + '”</div>';
    results.hidden = false;
  }
  var timer;
  input.addEventListener('input', function () { clearTimeout(timer); timer = setTimeout(function () { search(input.value); }, 80); });
  input.addEventListener('keydown', function (e) {
    var items = results.querySelectorAll('a');
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      if (!items.length) return;
      items[sel].classList.remove('active');
      sel = (sel + (e.key === 'ArrowDown' ? 1 : items.length - 1)) % items.length;
      items[sel].classList.add('active');
      items[sel].scrollIntoView({ block: 'nearest' });
    } else if (e.key === 'Enter' && items[sel]) {
      location.hash = items[sel].getAttribute('href');
      closeSearch();
    } else if (e.key === 'Escape') {
      closeSearch();
    }
  });
  results.addEventListener('click', function (e) { if (e.target.closest('a')) closeSearch(); });
  document.addEventListener('click', function (e) { if (!e.target.closest('.search')) results.hidden = true; });
  function closeSearch() { input.value = ''; results.hidden = true; input.blur(); }

  // ---------- Keyboard, theme, mobile ----------
  document.addEventListener('keydown', function (e) {
    if (e.target.matches('input, textarea')) return;
    if (e.key === '/') { e.preventDefault(); input.focus(); }
    var id = location.hash.replace(/^#\/?/, '').split('/')[0];
    var t = trackOf[id];
    if (!t) return;
    var i = t.order.indexOf(id);
    if (e.key === 'ArrowRight' && t.order[i + 1]) location.hash = '#/' + t.order[i + 1];
    if (e.key === 'ArrowLeft' && i > 0) location.hash = '#/' + t.order[i - 1];
  });

  function applyTheme(th) {
    document.documentElement.dataset.theme = th;
    $('#hl-light').disabled = th === 'dark';
    $('#hl-dark').disabled = th !== 'dark';
  }
  applyTheme(document.documentElement.dataset.theme);
  $('#theme-btn').onclick = function () {
    var th = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
    localStorage.setItem('sdp-theme', th);
    applyTheme(th);
    if (current && document.querySelector('.mermaid')) renderLesson(current);
  };
  $('#menu-btn').onclick = function () { document.body.classList.toggle('nav-open'); };
  $('#scrim').onclick = function () { document.body.classList.remove('nav-open'); };

  route();
})();
