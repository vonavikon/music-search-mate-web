/* Player and soft navigation for the info pages (/about, /contact, /privacy,
   /author). Reads the track the main app left in localStorage (msm_now),
   plays it from the same stream and writes the state back. On an info page
   opened directly, a move to a sibling info page swaps the content in place;
   a return to the main page boots the app in the same document and hands
   over the live audio (window.__msmHandoff), so the track keeps playing.
   Separate file: the info pages do not need app.js. */
(function () {
  'use strict';

  var infodock = {
    FRESH_MS: 30000,
    TTL_MS: 12 * 60 * 60 * 1000,
    parse: function (raw, now) {
      var n = null;
      try { n = JSON.parse(raw || 'null'); } catch (e) { n = null; }
      if (!n || typeof n.v !== 'string' || !n.v || !n.ts) return null;
      if (now - n.ts > this.TTL_MS || n.ts - now > 60000) return null;
      return {
        v: n.v,
        t: typeof n.t === 'string' ? n.t : '',
        a: typeof n.a === 'string' ? n.a : '',
        art: typeof n.art === 'string' && /^(\/|https?:\/\/)/.test(n.art) ? n.art : '',
        d: Number(n.d) || 0,
        pos: Math.max(0, Number(n.pos) || 0),
        playing: !!n.playing,
        q: !!n.q,
        resume: !!n.playing && now - n.ts <= this.FRESH_MS,
        owner: typeof n.owner === 'string' ? n.owner : '',
        ts: n.ts,
      };
    },
    payload: function (tr, pos, playing, inQueue, owner, ts) {
      return { v: tr.v, t: tr.t || '', a: tr.a || '', art: tr.art || '', d: tr.d || 0, pos: pos, playing: playing, q: inQueue, owner: owner, ts: ts };
    },
    queueOf: function (raw, vid) {
      var items = [];
      var idx = -1;
      try {
        var q = JSON.parse(raw || 'null');
        if (q && Object.prototype.toString.call(q.items) === '[object Array]') {
          q.items.forEach(function (x) { if (x && x.v) items.push(x); });
          items.forEach(function (x, i) { if (x.v === vid) idx = i; });
        }
      } catch (e) { }
      return { items: items, idx: idx };
    },
    withIdx: function (raw, idx) {
      try {
        var q = JSON.parse(raw || 'null');
        if (q && Object.prototype.toString.call(q.items) === '[object Array]') {
          q.idx = idx;
          return JSON.stringify(q);
        }
      } catch (e) { }
      return null;
    },
    fmt: function (s) {
      s = Math.max(0, Math.floor(Number(s) || 0));
      var m = Math.floor(s / 60);
      var r = s % 60;
      return m + ':' + (r < 10 ? '0' : '') + r;
    },
    safeArt: function (u) { return /^(\/|https?:\/\/)/.test(u || '') ? u : '/assets/art-placeholder.svg'; },
  };

  var NOW_KEY = 'msm_now';
  var QUEUE_KEY = 'msm_queue';
  var VOL_KEY = 'msm_volume';
  var TAB_KEY = 'msm_tab';
  var SK_KEY = 'msm_sk';
  var ST_KEY = 'msm_st';
  var GO_HOME = '/';

  var store = {
    get: function (k) { try { return window.localStorage.getItem(k); } catch (e) { return null; } },
    set: function (k, v) { try { window.localStorage.setItem(k, v); } catch (e) { } },
  };
  var ses = {
    get: function (k) { try { return window.sessionStorage.getItem(k); } catch (e) { return null; } },
    set: function (k, v) { try { window.sessionStorage.setItem(k, v); } catch (e) { } },
  };
  var uuid = function () {
    try { return window.crypto.randomUUID(); } catch (e) { return 'x' + Date.now().toString(36) + Math.random().toString(36).slice(2, 10); }
  };
  var tabId = function () {
    var id = ses.get(TAB_KEY);
    if (!id) { id = uuid(); ses.set(TAB_KEY, id); }
    return id;
  };

  var TEMPLATE = ''
    + '<div class="msm-dock" id="dock" role="region" aria-label="Player">'
    + '<div class="msm-dock__row">'
    + '<div class="msm-dock__info">'
    + '<button class="msm-dock__cover" type="button" id="dockCover" aria-label="Back to the search"></button>'
    + '<div class="msm-dock__meta" id="dockMeta" role="link" tabindex="0" aria-label="Back to the search"><span class="msm-dock__t" id="dockT"></span><span class="msm-dock__a" id="dockA"></span></div>'
    + '</div>'
    + '<div class="msm-dock__lyrics is-empty" aria-hidden="true"><span class="msm-dock__lyr"></span><span class="msm-dock__lyr"></span></div>'
    + '<div class="msm-dock__transport">'
    + '<button class="msm-dock__btn" type="button" id="btnPrev" aria-label="Previous track"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 5h2.2v14H6zM19.5 5.8v12.4L9.4 12z" fill="currentColor"/></svg></button>'
    + '<button class="msm-dock__btn msm-dock__btn_play" type="button" id="btnPlay" aria-label="Listen">'
    + '<span class="msm-dock__ico msm-dock__ico_play"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5.5v13l10.5-6.5z" fill="currentColor"/></svg></span>'
    + '<span class="msm-dock__ico msm-dock__ico_pause"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7.5 5h3.4v14H7.5zM13.1 5h3.4v14h-3.4z" fill="currentColor"/></svg></span>'
    + '</button>'
    + '<button class="msm-dock__btn" type="button" id="btnNext" aria-label="Next track"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15.8 5H18v14h-2.2zM4.5 5.8v12.4L14.6 12z" fill="currentColor"/></svg></button>'
    + '</div>'
    + '<div class="msm-dock__aux">'
    + '<div class="msm-dock__volgroup">'
    + '<button class="msm-dock__btn msm-dock__btn_aux msm-dock__btn_vol" type="button" id="btnVol" aria-label="Volume" aria-expanded="false"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9.5v5h3.2l4.3 3.5v-12L7.2 9.5H4Z" fill="currentColor"/><path class="msm-vol-wave" d="M14.8 9a4.2 4.2 0 0 1 0 6M17.4 6.6a7.8 7.8 0 0 1 0 10.8" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/><path class="msm-vol-x" d="M15.2 9.8l4.6 4.4M19.8 9.8l-4.6 4.4" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg></button>'
    + '<div class="msm-dock__volwrap" id="dockVolWrap"><input class="msm-dock__volrange" id="dockVol" type="range" min="0" max="100" step="1" value="100" aria-label="Volume"></div>'
    + '</div>'
    + '<a class="msm-dock__btn msm-dock__btn_aux" id="btnDl" download aria-label="Download"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4v10m0 0 4.2-4.2M12 14 7.8 9.8" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/><path d="M5 18.5h14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg></a>'
    + '</div>'
    + '</div>'
    + '<div class="msm-dock__progress">'
    + '<span class="msm-dock__time" id="tCur">0:00</span>'
    + '<div class="msm-dock__seek" id="dockTrack" role="slider" aria-label="Track position" aria-valuemin="0" aria-valuemax="100" aria-valuenow="0" tabindex="0"><span class="msm-dock__rail"><i class="msm-dock__fill" id="dockFill"></i></span><span class="msm-dock__thumb" id="dockThumb"></span></div>'
    + '<span class="msm-dock__time" id="tDur">0:00</span>'
    + '</div>'
    + '</div>';

  var els = {};
  var audio = null;
  var cur = null;
  var queue = { items: [], idx: -1 };
  var pending = null;
  var wroteAt = 0;
  var tracked = false;
  var seeking = false;
  var vol = 1;
  var booted = false;
  var navBusy = false;
  var bound = [];
  var rawVol = store.get(VOL_KEY);
  if (rawVol !== null && String(rawVol).trim() !== '') {
    var v = Number(rawVol);
    if (isFinite(v) && v >= 0 && v <= 1) vol = v;
  }

  var track = function (event, props) {
    try {
      if (navigator.globalPrivacyControl === true || navigator.doNotTrack === '1' || window.doNotTrack === '1') return;
      var key = ses.get(SK_KEY);
      if (!key) return;
      var m = /(?:^|;\s*)msm_puid=([^;]+)/.exec(document.cookie || '');
      fetch('/api/events', {
        method: 'POST', keepalive: true, headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify([{
          event: event, ts: Date.now(), puid: m ? decodeURIComponent(m[1]) : '', session_key: key,
          session_start_ts: parseInt(ses.get(ST_KEY) || '0', 10) || Math.floor(Date.now() / 1000), event_uid: uuid(), props: props || {},
        }]),
      }).catch(function () { });
    } catch (e) { }
  };

  var write = function (force) {
    if (booted || !cur || !audio || pending) return;
    var now = Date.now();
    if (!force && now - wroteAt < 1000) return;
    wroteAt = now;
    store.set(NOW_KEY, JSON.stringify(infodock.payload(cur, audio.currentTime || 0, !audio.paused && !audio.ended, queue.idx >= 0, tabId(), now)));
  };

  var setProgress = function (k, d) {
    var c = (audio && audio.currentTime) || 0;
    var total = d || (audio && isFinite(audio.duration) && audio.duration > 0 ? audio.duration : (cur ? cur.d : 0)) || 0;
    if (k === undefined) k = total > 0 ? Math.max(0, Math.min(1, c / total)) : 0;
    els.dockFill.style.setProperty('--p', k);
    els.dockThumb.style.setProperty('--p', k);
    els.tCur.textContent = infodock.fmt(c);
    els.tDur.textContent = total > 0 ? infodock.fmt(total) : '--:--';
    els.dockTrack.setAttribute('aria-valuenow', String(Math.round(k * 100)));
    els.dockTrack.setAttribute('aria-valuetext', infodock.fmt(c) + ' / ' + (total > 0 ? infodock.fmt(total) : '--:--'));
  };

  var renderPlay = function () {
    var playing = !!(audio && !audio.paused && !audio.ended);
    if (playing) els.btnPlay.setAttribute('data-playing', '');
    else els.btnPlay.removeAttribute('data-playing');
    els.btnPlay.setAttribute('aria-label', playing ? 'Pause' : 'Listen');
    if (playing) els.btnPlay.classList.remove('is-inviting');
  };

  var renderStep = function () {
    els.btnPrev.disabled = !(queue.idx > 0);
    els.btnNext.disabled = !(queue.idx >= 0 && queue.idx < queue.items.length - 1);
  };

  var renderTrack = function () {
    var art = infodock.safeArt(cur.art);
    els.dockCover.innerHTML = '';
    var img = document.createElement('img');
    img.src = art;
    img.alt = '';
    img.loading = 'lazy';
    els.dockCover.appendChild(img);
    els.dockT.textContent = cur.t || cur.v;
    els.dockA.textContent = cur.a || '';
    els.btnDl.href = '/api/download/' + encodeURIComponent(cur.v);
    renderStep();
    try {
      if ('mediaSession' in navigator) {
        navigator.mediaSession.metadata = new MediaMetadata({
          title: cur.t || cur.v, artist: cur.a || '', album: '',
          artwork: art.indexOf('/assets/') === 0 ? [] : [{ src: art, sizes: '512x512', type: 'image/jpeg' }],
        });
      }
    } catch (e) { }
  };

  var play = function (byUser) {
    if (!audio) return;
    var p = audio.play();
    if (p && typeof p.then === 'function') {
      p.then(function () {
        if (!tracked) {
          tracked = true;
          track('infodock_play', { autoplay: !byUser, page: window.location.pathname });
        }
        window.setTimeout(function () {
          try {
            var src = audio.currentSrc || audio.src;
            if (!src || src.indexOf('/api/stream/') < 0) return;
            var vid = src.split('/api/stream/')[1].split(/[?#]/)[0];
            var cached = performance.getEntriesByName(src, 'resource').some(function (e) { return e.transferSize === 0 && e.decodedBodySize > 0; });
            if (cached) fetch('/api/stream/' + encodeURIComponent(vid) + '/hit', { method: 'POST', keepalive: true }).catch(function () { });
          } catch (e) { }
        }, 1200);
      }).catch(function (err) {
        if (err && err.name === 'NotAllowedError') els.btnPlay.classList.add('is-inviting');
      });
    }
  };

  var bind = function (a) {
    a.preload = 'auto';
    bound = [
      ['play', function () { renderPlay(); write(true); }],
      ['pause', function () { renderPlay(); write(true); }],
      ['timeupdate', function () { if (!seeking) setProgress(); write(false); }],
      ['durationchange', function () { if (isFinite(a.duration) && a.duration > 0) { if (cur) cur.d = Math.round(a.duration); setProgress(); } }],
      ['loadedmetadata', function () {
        if (!pending) return;
        var p = pending;
        pending = null;
        if (p.pos > 1 && isFinite(a.duration) && a.duration > 0) {
          try { a.currentTime = Math.min(p.pos, Math.max(0, a.duration - 1)); } catch (e) { }
        }
        setProgress();
        write(true);
        if (p.resume) play(false);
      }],
      ['error', function () {
        pending = null;
        els.btnPlay.disabled = true;
        els.btnPlay.classList.remove('is-inviting');
        els.btnDl.removeAttribute('href');
      }],
      ['ended', function () {
        if (queue.idx >= 0 && queue.idx < queue.items.length - 1) step(1);
        else { renderPlay(); write(true); }
      }],
    ];
    bound.forEach(function (pair) { a.addEventListener(pair[0], pair[1]); });
  };

  var unbind = function (a) {
    bound.forEach(function (pair) { a.removeEventListener(pair[0], pair[1]); });
    bound = [];
  };

  var load = function (tr, pos, resume) {
    cur = tr;
    queue = infodock.queueOf(store.get(QUEUE_KEY), tr.v);
    if (!audio) {
      audio = new Audio();
      audio.volume = vol;
      bind(audio);
    }
    try { audio.pause(); } catch (e) { }
    pending = { pos: pos || 0, resume: !!resume };
    els.btnPlay.disabled = false;
    audio.src = '/api/stream/' + encodeURIComponent(tr.v);
    renderTrack();
    renderPlay();
    setProgress(0);
  };

  var step = function (dir) {
    var i = queue.idx + dir;
    var nxt = queue.items[i];
    if (!nxt) return;
    queue.idx = i;
    var raw = infodock.withIdx(store.get(QUEUE_KEY), i);
    if (raw) store.set(QUEUE_KEY, raw);
    load(nxt, 0, true);
    write(true);
  };

  var goHome = function () { bootMain(true); };

  var build = function () {
    var host = document.createElement('div');
    host.innerHTML = TEMPLATE;
    var dock = host.firstElementChild;
    document.body.appendChild(dock);
    ['dockCover', 'dockMeta', 'dockT', 'dockA', 'btnPrev', 'btnPlay', 'btnNext', 'btnVol', 'dockVolWrap', 'dockVol',
      'btnDl', 'dockTrack', 'dockFill', 'dockThumb', 'tCur', 'tDur'].forEach(function (id) { els[id] = document.getElementById(id); });

    els.dockCover.addEventListener('click', goHome);
    els.dockMeta.addEventListener('click', goHome);
    els.dockMeta.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); goHome(); } });
    els.btnPlay.addEventListener('click', function () {
      if (!audio) return;
      if (audio.paused || audio.ended) {
        if (isFinite(audio.duration) && audio.duration > 0 && audio.currentTime >= audio.duration - 1) { try { audio.currentTime = 0; } catch (e) { } }
        play(true);
      } else {
        audio.pause();
      }
    });
    els.btnPrev.addEventListener('click', function () { step(-1); });
    els.btnNext.addEventListener('click', function () { step(1); });

    var seekTo = function (clientX) {
      if (!audio || !isFinite(audio.duration) || audio.duration <= 0) return;
      var r = els.dockTrack.getBoundingClientRect();
      var k = Math.max(0, Math.min(1, (clientX - r.left) / (r.width || 1)));
      try { audio.currentTime = k * audio.duration; } catch (e) { }
      setProgress(k);
    };
    els.dockTrack.addEventListener('pointerdown', function (e) {
      seeking = true;
      els.dockTrack.classList.add('is-drag');
      try { els.dockTrack.setPointerCapture(e.pointerId); } catch (err) { }
      seekTo(e.clientX);
    });
    els.dockTrack.addEventListener('pointermove', function (e) { if (seeking) seekTo(e.clientX); });
    var endSeek = function () { if (!seeking) return; seeking = false; els.dockTrack.classList.remove('is-drag'); setProgress(); write(true); };
    els.dockTrack.addEventListener('pointerup', endSeek);
    els.dockTrack.addEventListener('pointercancel', endSeek);
    els.dockTrack.addEventListener('keydown', function (e) {
      if (!audio || !isFinite(audio.duration) || audio.duration <= 0) return;
      var to = null;
      if (e.key === 'ArrowRight') to = audio.currentTime + 5;
      else if (e.key === 'ArrowLeft') to = audio.currentTime - 5;
      else if (e.key === 'Home') to = 0;
      else if (e.key === 'End') to = audio.duration;
      if (to === null) return;
      e.preventDefault();
      try { audio.currentTime = Math.max(0, Math.min(to, audio.duration)); } catch (err) { }
      setProgress();
      write(true);
    });

    var pct = Math.round(vol * 100);
    els.dockVol.value = String(pct);
    els.dockVol.style.setProperty('--val', pct + '%');
    els.btnVol.classList.toggle('is-muted', pct === 0);
    var closeVol = function () { els.dockVolWrap.classList.remove('is-open'); els.btnVol.setAttribute('aria-expanded', 'false'); };
    els.btnVol.addEventListener('click', function () {
      var open = !els.dockVolWrap.classList.contains('is-open');
      els.dockVolWrap.classList.toggle('is-open', open);
      els.btnVol.setAttribute('aria-expanded', open ? 'true' : 'false');
    });
    document.addEventListener('pointerdown', function (e) {
      if (els.dockVolWrap.classList.contains('is-open') && !e.target.closest('.msm-dock__volgroup')) closeVol();
    });
    els.dockVol.addEventListener('input', function () {
      vol = Number(els.dockVol.value) / 100;
      if (audio) audio.volume = vol;
      store.set(VOL_KEY, String(vol));
      els.dockVol.style.setProperty('--val', els.dockVol.value + '%');
      els.btnVol.classList.toggle('is-muted', vol === 0);
    });

    if ('mediaSession' in navigator) {
      try {
        navigator.mediaSession.setActionHandler('play', function () { play(true); });
        navigator.mediaSession.setActionHandler('pause', function () { if (audio) audio.pause(); });
        navigator.mediaSession.setActionHandler('previoustrack', function () { step(-1); });
        navigator.mediaSession.setActionHandler('nexttrack', function () { step(1); });
        navigator.mediaSession.setActionHandler('seekto', function (d) {
          if (audio && d && typeof d.seekTime === 'number') { try { audio.currentTime = Math.max(0, d.seekTime); } catch (e) { } setProgress(); }
        });
      } catch (e) { }
    }
  };

  var boot = function (n) {
    if (els.btnPlay) return;
    build();
    document.body.classList.add('msm-hasq');
    load(n, n.pos, n.resume);
    write(true);
    track('infodock_resume', { autoplay: n.resume, page: window.location.pathname });
  };

  window.addEventListener('pagehide', function () { write(true); });
  document.addEventListener('visibilitychange', function () { if (document.hidden) write(true); });
  window.addEventListener('storage', function (e) {
    if (booted || e.key !== NOW_KEY) return;
    var n = infodock.parse(e.newValue, Date.now());
    if (!n) return;
    if (!els.btnPlay) { boot(n); return; }
    if (n.owner && n.owner !== tabId() && n.playing && audio && !audio.paused) audio.pause();
  });

  var first = infodock.parse(store.get(NOW_KEY), Date.now());
  if (first) boot(first);

  var INFO_PAGES = ['/about', '/author', '/contact', '/privacy'];

  var pathOf = function (href) {
    if (!href) return '';
    try {
      var u = new URL(href, window.location.href);
      if (u.origin !== window.location.origin) return '';
      var p = u.pathname.replace(/\/+$/, '') || '/';
      if (INFO_PAGES.indexOf(p) >= 0) return p;
      return (p === '/' || p === '/ru') ? '/' : '';
    } catch (e) { return ''; }
  };

  var sound = function (name) {
    try {
      if (window.msm && window.msm.sounds && typeof window.msm.sounds.play === 'function') window.msm.sounds.play(name);
    } catch (e) { }
  };

  var fetchDoc = async function (path) {
    var r = await fetch(path, { headers: { Accept: 'text/html' }, credentials: 'same-origin' });
    if (!r.ok) throw new Error(path + ' ' + r.status);
    return new DOMParser().parseFromString(await r.text(), 'text/html');
  };

  var takeHead = function (doc) {
    Array.prototype.slice.call(document.querySelectorAll('style')).forEach(function (n) { n.remove(); });
    Array.prototype.slice.call(doc.querySelectorAll('style')).forEach(function (n) { document.head.appendChild(document.adoptNode(n)); });
    var title = doc.querySelector('title');
    if (title) document.title = title.textContent;
    var desc = doc.querySelector('meta[name="description"]');
    var mine = document.querySelector('meta[name="description"]');
    if (desc && mine) mine.setAttribute('content', desc.getAttribute('content') || '');
    var canon = doc.querySelector('link[rel="canonical"]');
    var mineC = document.querySelector('link[rel="canonical"]');
    if (canon && mineC) mineC.setAttribute('href', canon.getAttribute('href') || '');
  };

  var navQueued = null;
  var swapInfo = async function (path, push) {
    if (navBusy) { navQueued = { path: path, push: push }; return; }
    navBusy = true;
    try {
      var doc = await fetchDoc(path);
      var head = doc.querySelector('header.msm-top');
      var main = doc.querySelector('main.msm-page');
      var oldHead = document.querySelector('header.msm-top');
      var oldMain = document.querySelector('main.msm-page');
      if (!main || !oldMain) throw new Error('no main');
      if (head && oldHead) document.body.replaceChild(document.adoptNode(head), oldHead);
      document.body.replaceChild(document.adoptNode(main), oldMain);
      takeHead(doc);
      if (push) window.history.pushState({ msmInfo: path }, '', path);
      if (window.msmInfoWire) window.msmInfoWire();
      var heading = document.querySelector('main.msm-page h1');
      if (heading && window.matchMedia('(hover: hover)').matches) {
        heading.setAttribute('tabindex', '-1');
        try { heading.focus({ preventScroll: true }); } catch (e) { }
      }
      sound('whoosh_up');
      document.querySelector('main.msm-page').scrollTop = 0;
      track('info_open', { page: path.slice(1) });
    } catch (e) {
      window.location.href = path;
      return;
    }
    navBusy = false;
    var queued = navQueued;
    navQueued = null;
    if (queued) swapInfo(queued.path, queued.push);
  };

  var loadScript = function (src) {
    return new Promise(function (resolve, reject) {
      var s = document.createElement('script');
      s.src = src;
      s.async = false;
      s.onload = function () { resolve(); };
      s.onerror = function () { reject(new Error('script ' + src)); };
      document.head.appendChild(s);
    });
  };

  var bootMain = async function (push) {
    if (booted || navBusy) return;
    navBusy = true;
    sound('whoosh_down');
    try {
      var doc = await fetchDoc('/');
      if (audio && cur) {
        window.__msmHandoff = { audio: audio };
        write(true);
      }
      booted = true;
      if (audio) unbind(audio);
      takeHead(doc);
      var srcs = Array.prototype.slice.call(doc.querySelectorAll('script[src]'))
        .map(function (n) { return n.getAttribute('src'); })
        .filter(function (src) { return !document.querySelector('script[src$="' + src.replace(/^\//, '') + '"]'); });
      var liveTheme = document.body.getAttribute('data-theme');
      Array.prototype.slice.call(document.body.attributes).forEach(function (a) { document.body.removeAttribute(a.name); });
      Array.prototype.slice.call(doc.body.attributes).forEach(function (a) { document.body.setAttribute(a.name, a.value); });
      if (liveTheme === 'dark' || liveTheme === 'light') document.body.setAttribute('data-theme', liveTheme);
      document.documentElement.lang = doc.documentElement.getAttribute('lang') || 'ru';
      document.documentElement.removeAttribute('data-msm-lang');
      document.body.replaceChildren.apply(document.body,
        Array.prototype.slice.call(doc.body.children).map(function (n) { return document.adoptNode(n); }));
      for (var i = 0; i < srcs.length; i++) await loadScript(srcs[i]);
      if (push) window.history.pushState({ msmMain: true }, '', GO_HOME);
    } catch (e) {
      window.location.href = GO_HOME;
      return;
    }
    navBusy = false;
  };

  document.addEventListener('click', function (e) {
    if (booted || e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    var a = e.target.closest ? e.target.closest('a[href]') : null;
    if (!a) return;
    var target = pathOf(a.getAttribute('href'));
    if (!target) return;
    e.preventDefault();
    if (target !== '/' && target === pathOf(window.location.pathname)) return;
    if (target === '/') bootMain(true); else swapInfo(target, true);
  }, true);

  window.addEventListener('popstate', function () {
    if (booted) return;
    var target = pathOf(window.location.pathname);
    if (target && target !== '/') swapInfo(target, false);
    else if (target === '/') bootMain(false);
  });
})();
