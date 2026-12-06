// Music Search Mate — web client

(() => {
  'use strict';

  const L10N = {
    ru: {
      pageTitle: 'Найти песню по словам или описанию | Music Search Mate',
      metaDescription: 'Напишите строчку текста, сцену из фильма или настроение и получите трек: название, исполнителя, плеер и слова. Бесплатно, без регистрации.',
      searchLabel: 'Поиск музыки',
      searchPlaceholder: 'Трек, артист или описание',
      clearLabel: 'Очистить',
      themeLabel: 'Переключить тему',
      themeLabelMode: (m) => 'Переключить тему (сейчас: ' + m + ')',
      themeModeAuto: 'авто',
      themeModeLight: 'светлая',
      themeModeDark: 'тёмная',
      soundLabel: 'Включить или выключить звук',
      langBtnAria: 'Переключить язык на английский',

      diceLabel: 'Удиви меня',

      ghostPhrases: [
        'дип перпл кинг оф дримс',
        'музыка которая играла в мадагаскаре где алекс видел шницели',
        'что-то вроде alice in chains только на русском языке',
        'песня из погони на такси с мерседесом',


        'похожее на fleetwood mac но потяжелее',
        'что-то как у portishead только легче',
        'похожее на кино но поновее',
        'немного в духе massive attack',
      ],

      searchStatuses: ['Изучаю запрос…', 'Ищу кандидатов…', 'Выбираю лучший…'],

      verdictHit: 'То',
      verdictMiss: 'Не то',

      similarLabel: 'Найти похожее',
      similarPrefix: 'похожее на ',
      btnCancel: 'Отменить',
      chipSearching: 'Ищу:',
      newSearch: 'Новый поиск',

      historyTitle: 'Недавние',
      historyClear: 'Очистить',

      historyClearAria: 'Очистить недавние',

      historyDelete: 'Удалить из недавних',

      historyDeleteConfirm: 'Удалить трек из недавних?',

      confirmClearText: 'Вы уверены, что хотите удалить все треки?',
      confirmClearDelete: 'Удалить',
      confirmClearCancel: 'Отмена',

      historyPage: 'Навигация по недавним',
      historyPrev: 'Назад',
      historyNext: 'Вперёд',
      shareLabel: 'Поделиться треком',
      toastCopied: 'Ссылка скопирована',
      toastInvalidLink: 'Ссылка недействительна',
      shareBoxHint: 'Скопируйте ссылку',
      closeLabel: 'Закрыть',
      checkingPick: 'Проверяю выбранный трек…',
      loadingTrack: 'Загружаю трек…',

      svcSpotify: 'Открыть в Spotify',
      svcApple: 'Открыть в Apple Music',
      pickTimeout: 'Проверка затянулась. Попробуйте ещё раз.',
      alertDegraded: 'Источники не ответили. Попробуйте ещё раз.',
      stageBackup: 'Проверяю дополнительные источники…',
      factError: 'Факт пока недоступен.',
      factTitle: 'Интересный факт',

      lyricsTitle: 'Текст песни',
      lyricsDownloadLrc: 'Скачать текст с таймкодами',
      lyricsDownloadTxt: 'Скачать текст',
      cardArtAlt: 'Обложка трека',
      reactionTag: 'Не потеряй',
      reactionCopy: 'Скопировать',
      reactionCopied: 'Скопировано',
      reactionCopyFail: 'Не вышло, выдели руками',
      reactionHack: 'взлом…',
      reactionFound: 'файл найден: password.txt',
      reactionDone: 'файл найден',
      reactionWin: '~/взлом · 80×24',
      reactionStamp: 'Доступ разрешён ✔',

      albumFlipLabel: 'Список песен альбома',

      prevTrack: 'Предыдущий трек',
      nextTrack: 'Следующий трек',
      alertEmpty: 'Ничего не нашлось. Попробуйте описать иначе.',
      alertBlocked: 'Такое мы не ищем. Попробуйте другой запрос.',
      alertRateLimit: 'Слишком много запросов. Подождите час.',
      alertRateLimitWait: (t) => 'Слишком много запросов, подождите ' + t + '.',
      alertUnavailable: 'Поиск сейчас недоступен. Попробуйте позже.',
      goneTitle: 'Видео больше не доступно на YouTube',
      goneWas: (t) => 'Это был: ' + t,
      goneSearchAgain: 'Искать заново',
      goneHint: 'Воспользуйтесь поиском, чтобы найти нужный трек.',
      rateLimitPopover: (t) => t
        ? 'Запросы на этот час закончились, попробуйте через ' + t + '.'
        : 'Запросы на этот час закончились, попробуйте через час.',
      shareTitle: (artist, title) => (artist ? artist + ' - ' : '') + title + ' | Music Search Mate',

      footerTgAria: 'Бот в Telegram',
      footerInAria: 'Страница в LinkedIn',
      footerGhAria: 'Профиль на GitHub',
      playerPlay: 'Слушать',
      playerPause: 'Пауза',
      playerDownload: 'Скачать',
      svcYouTube: 'Смотреть на YouTube',
      playerNoAudio: 'Аудио недоступно',
      queueTrackGone: 'Трек недоступен, удалён из очереди',
      dockRegion: 'Плеер',
      queueRegion: 'Очередь',
      queueClose: 'Закрыть очередь',
      removeQueueRow: 'Удалить из очереди',
      openCardAria: 'Открыть карточку трека',
      repeatOff: 'Повтор выключен',
      repeatAll: 'Повтор всех',
      repeatOne: 'Повтор трека',
      repeatShuffle: 'Перемешать',
      seekAria: 'Позиция трека',
      queueEmptyStatus: 'Очередь пуста, сначала найдите трек',
      queueFindPlaceholder: 'Поиск по очереди',
      queueFindClear: 'Очистить поиск по очереди',
      queueFindNone: 'Ничего не найдено',
      queueEmptyHint: 'Пока пусто. Отметьте трек кнопкой «То», и он появится здесь',
      confirmQueueText: 'Удалить «{t}» из очереди?',
      confirmQueueTextAny: 'Удалить трек из очереди?',
      heroLead: 'Что будем слушать?',
      searchChipAria: 'Поиск идёт, вернуться к поиску',
      linkNotVideo: 'Ссылка ведёт не на отдельный трек. Вставьте ссылку на видео на YouTube',
      linkNotTrack: 'Это не ссылка на трек. Вставьте ссылку на трек на YouTube, SoundCloud, Bandcamp или VK либо опишите трек словами',
      linkVkAudio: 'Трек из VK по ссылке открыть не получится: VK не отдаёт музыку наружу без входа. Найдите трек по названию или исполнителю.',
      linkGoneTitle: 'Трек по этой ссылке больше недоступен',
      svcSoundcloud: 'Открыть на SoundCloud',
      svcBandcamp: 'Открыть на Bandcamp',
      svcVk: 'Открыть на VK',
      volumeLabel: 'Громкость',
      volumeMuted: 'выкл',
      navAria: 'О сервисе, автор, контакты и конфиденциальность',
      dockExpandAria: 'Развернуть плеер',
      viewsWord: (n) => {

        try {
          const cat = new Intl.PluralRules('ru-RU').select(Number(n) || 0);
          return cat === 'one' ? 'просмотр' : cat === 'few' ? 'просмотра' : 'просмотров';
        } catch (e) { return 'просмотров'; }
      },

      albumTracksWord: (n) => {
        try {
          const cat = new Intl.PluralRules('ru-RU').select(Number(n) || 0);
          return cat === 'one' ? 'трек' : cat === 'few' ? 'трека' : 'треков';
        } catch (e) { return 'треков'; }
      },
      durH: 'ч', durM: 'мин', durS: 'с',
      unitMin: 'мин', unitSec: 'с',
      numberLocale: 'ru-RU',
    },
    en: {
      pageTitle: 'Find That Song by Lyrics or Description | Music Search Mate',
      metaDescription: 'Type a few lyrics, a movie scene or a mood, and get the song: artist, title, a full-track player and lyrics. Free, no account, in English and Russian.',
      searchLabel: 'Search music',
      searchPlaceholder: 'Track, artist or description',
      clearLabel: 'Clear',
      themeLabel: 'Toggle theme',
      themeLabelMode: (m) => 'Toggle theme (now: ' + m + ')',
      themeModeAuto: 'auto',
      themeModeLight: 'light',
      themeModeDark: 'dark',
      soundLabel: 'Toggle sound',
      langBtnAria: 'Switch language to Russian',

      diceLabel: 'Surprise me',

      ghostPhrases: [
        'deep purple king of dreams',
        'the music from Madagascar where Alex saw the schnitzels',
        'something like alice in chains but in russian',
        'the song from the taxi chase with the mercedes',
        'similar to fleetwood mac but heavier',
        'something like portishead only lighter',
        'like kino but newer',
        'a bit like massive attack',
      ],

      searchStatuses: ['Analyzing your request…', 'Looking for candidates…', 'Picking the best one…'],

      verdictHit: 'Yes',
      verdictMiss: 'Nope',

      similarLabel: 'Find similar',
      similarPrefix: 'similar to ',
      btnCancel: 'Cancel',
      chipSearching: 'Searching for:',
      newSearch: 'New search',

      historyTitle: 'Recent',
      historyClear: 'Clear',

      historyClearAria: 'Clear recent',

      historyDelete: 'Remove from recent',

      historyDeleteConfirm: 'Remove this track from recent?',

      confirmClearText: 'Delete all your recent tracks?',
      confirmClearDelete: 'Delete',
      confirmClearCancel: 'Cancel',

      historyPage: 'Recent tracks',
      historyPrev: 'Back',
      historyNext: 'Forward',
      shareLabel: 'Share this track',
      toastCopied: 'Link copied',
      toastInvalidLink: 'Invalid link',
      shareBoxHint: 'Copy the link',
      closeLabel: 'Close',
      checkingPick: 'Checking your pick…',
      loadingTrack: 'Loading track…',

      svcSpotify: 'Open in Spotify',
      svcApple: 'Open in Apple Music',
      pickTimeout: 'This is taking too long. Please try again.',
      alertDegraded: 'Sources didn\'t respond. Please try again.',
      stageBackup: 'Checking more sources…',
      factError: 'No fact available right now.',
      factTitle: 'Fun fact',

      lyricsTitle: 'Lyrics',
      lyricsDownloadLrc: 'Download timed lyrics',
      lyricsDownloadTxt: 'Download lyrics',
      cardArtAlt: 'Album cover',
      reactionTag: "Don't lose it",
      reactionCopy: 'Copy',
      reactionCopied: 'Copied',
      reactionCopyFail: 'Could not copy, select it yourself',
      reactionHack: 'hacking…',
      reactionFound: 'file found: password.txt',
      reactionDone: 'file found',
      reactionWin: '~/hack · 80×24',
      reactionStamp: 'Access granted ✔',

      albumFlipLabel: 'Album tracklist',

      prevTrack: 'Previous track',
      nextTrack: 'Next track',
      alertEmpty: 'Nothing found. Try describing it differently.',
      alertBlocked: 'We do not search for that. Try another query.',
      alertRateLimit: 'Too many searches, please wait an hour.',
      alertRateLimitWait: (t) => 'Too many searches, please wait ' + t + '.',
      alertUnavailable: 'Search is unavailable right now. Try again later.',
      goneTitle: 'This video is no longer available on YouTube',
      goneWas: (t) => 'It was: ' + t,
      goneSearchAgain: 'Search again',
      goneHint: 'Use search to find the track you need.',
      rateLimitPopover: (t) => t
        ? "This hour's searches are used up, come back in " + t + '.'
        : "This hour's searches are used up, come back in an hour.",
      shareTitle: (artist, title) => (artist ? artist + ' - ' : '') + title + ' | Music Search Mate',
      footerTgAria: 'Telegram bot',
      footerInAria: 'LinkedIn page',
      footerGhAria: 'GitHub profile',
      playerPlay: 'Play',
      playerPause: 'Pause',
      playerDownload: 'Download',
      svcYouTube: 'Watch on YouTube',
      playerNoAudio: 'Audio unavailable',
      queueTrackGone: 'Track unavailable, removed from queue',
      dockRegion: 'Player',
      queueRegion: 'Queue',
      queueClose: 'Close queue',
      removeQueueRow: 'Remove from queue',
      openCardAria: 'Open track card',
      repeatOff: 'Repeat off',
      repeatAll: 'Repeat all',
      repeatOne: 'Repeat one',
      repeatShuffle: 'Shuffle',
      seekAria: 'Track position',
      queueEmptyStatus: 'The queue is empty, find a track first',
      queueFindPlaceholder: 'Search queue',
      queueFindClear: 'Clear queue search',
      queueFindNone: 'Nothing found',
      queueEmptyHint: 'Nothing here yet. Tap "Yes" on a track you like and it will show up here',
      confirmQueueText: 'Remove "{t}" from the queue?',
      confirmQueueTextAny: 'Remove this track from the queue?',
      heroLead: 'What shall we listen to?',
      searchChipAria: 'Search in progress, back to search',
      linkNotVideo: 'The link does not point to a single track. Paste a link to a YouTube video',
      linkNotTrack: 'This is not a track link. Paste a link to a track on YouTube, SoundCloud, Bandcamp or VK, or describe the track in words',
      linkVkAudio: 'A VK track cannot be opened by link: VK does not share its music without signing in. Search for the track by title or artist.',
      linkGoneTitle: 'The track at this link is no longer available',
      svcSoundcloud: 'Open on SoundCloud',
      svcBandcamp: 'Open on Bandcamp',
      svcVk: 'Open on VK',
      volumeLabel: 'Volume',
      volumeMuted: 'off',
      navAria: 'About, author, contact and privacy',
      dockExpandAria: 'Expand player',
      viewsWord: (n) => {

        try {
          return new Intl.PluralRules('en-US').select(Number(n) || 0) === 'one' ? 'view' : 'views';
        } catch (e) { return 'views'; }
      },

      albumTracksWord: (n) => (Number(n) === 1 ? 'track' : 'tracks'),
      durH: 'h', durM: 'min', durS: 's',
      unitMin: 'min', unitSec: 's',
      numberLocale: 'en-US',
    },
  };

  const LANG_KEY = 'msm_lang';

  const storage = {
    get(k) { try { return window.localStorage.getItem(k); } catch (e) { return null; } },
    set(k, v) { try { window.localStorage.setItem(k, v); } catch (e) {  } },
  };

  const detectLang = () => {
    const saved = storage.get(LANG_KEY);
    if (saved === 'ru' || saved === 'en') return saved;
    if (/^\/ru\/?$/.test(location.pathname)) return 'ru';
    try {
      return String(navigator.language || '').toLowerCase().indexOf('en') === 0 ? 'en' : 'ru';
    } catch (e) { return 'ru'; }
  };

  const MSM_EVENT_URL = '/api/events';
  const MSM_FLUSH_MS = 15000;
  const MSM_FLUSH_MIN = 10;
  const MSM_BATCH_MAX = 50;
  const MSM_BUF_MAX = 200;
  const MSM_SN_KEY = 'msm_sn';
  const MSM_SK_KEY = 'msm_sk';
  const MSM_ST_KEY = 'msm_st';
  const MSM_LAND_KEY = 'msm_land';
  const MSM_PV_KEY = 'msm_pv';

  const sesStore = {
    get(k) { try { return window.sessionStorage.getItem(k); } catch (e) { return null; } },
    set(k, v) { try { window.sessionStorage.setItem(k, v); } catch (e) {  } },
  };

  const msmUuid = () => {
    try {
      if (window.crypto && typeof window.crypto.randomUUID === 'function') {
        return window.crypto.randomUUID();
      }
    } catch (e) {  }
    let out = '';
    try {
      const b = new Uint8Array(16);
      if (window.crypto && typeof window.crypto.getRandomValues === 'function') window.crypto.getRandomValues(b);
      else for (let i = 0; i < 16; i += 1) b[i] = Math.floor(Math.random() * 256);
      b[6] = (b[6] & 0x0f) | 0x40;
      b[8] = (b[8] & 0x3f) | 0x80;
      for (let i = 0; i < 16; i += 1) {
        out += (i === 4 || i === 6 || i === 8 || i === 10 ? '-' : '') + b[i].toString(16).padStart(2, '0');
      }
    } catch (e) {
      out = 'x' + Date.now().toString(36) + Math.random().toString(36).slice(2, 10);
    }
    return out;
  };

  const msmDntOff = () => {
    try {
      if (navigator.globalPrivacyControl === true) return true;
      const dnt = navigator.doNotTrack != null ? navigator.doNotTrack : window.doNotTrack;
      return dnt === '1';
    } catch (e) { return false; }
  };

  const msmCookiePuid = () => {
    try {
      const m = /(?:^|;\s*)msm_puid=([^;]+)/.exec(document.cookie || '');
      return m ? decodeURIComponent(m[1]) : '';
    } catch (e) { return ''; }
  };

  const msmLanding = () => {
    const empty = { ref_origin: '', utm_source: '', utm_medium: '', utm_campaign: '', gclid: '' };
    try {
      const cached = sesStore.get(MSM_LAND_KEY);
      if (cached) {
        const j = JSON.parse(cached);
        if (j && typeof j === 'object') return Object.assign({}, empty, j);
      }
    } catch (e) {  }
    const land = Object.assign({}, empty);
    try {
      if (document.referrer) land.ref_origin = new URL(document.referrer).origin;
    } catch (e) { land.ref_origin = ''; }
    try {
      const p = new URLSearchParams(window.location.search);
      land.utm_source = p.get('utm_source') || '';
      land.utm_medium = p.get('utm_medium') || '';
      land.utm_campaign = p.get('utm_campaign') || '';
      land.gclid = p.get('gclid') || '';
    } catch (e) {  }
    sesStore.set(MSM_LAND_KEY, JSON.stringify(land));
    return land;
  };

  const msmSharedLanding = () => {
    try { return !!new URLSearchParams(window.location.search).get('v'); } catch (e) { return false; }
  };

  let msmOn = !msmDntOff();
  let msmBuf = [];
  let msmPending = 0;
  let msmKey = '';
  let msmStartTs = 0;
  let msmEnded = false;
  let msmSearches = 0;
  let msmVerdicts = 0;
  let msmChainAt = 0;
  let msmPlayUser = false;
  let msmScrollMarks = [];
  let msmGhostSeen = {};

  const msmTrack = (event, props) => {
    if (!msmOn) return;
    try {
      msmBuf.push({
        event: event,
        ts: Date.now(),
        puid: msmCookiePuid(),
        session_key: msmKey,
        session_start_ts: msmStartTs,
        event_uid: msmUuid(),
        props: props || {},
      });
      if (msmBuf.length > MSM_BUF_MAX) msmBuf.splice(0, msmBuf.length - MSM_BUF_MAX);
      if (msmBuf.length >= MSM_FLUSH_MIN) msmFlush();
    } catch (e) {  }
  };









  const msmTrackEssential = (event, props) => {
    try {
      const item = { event: event, ts: Date.now(), props: props || {} };
      if (msmOn) {
        item.puid = msmCookiePuid();
        item.session_key = msmKey;
        item.session_start_ts = msmStartTs;
        item.event_uid = msmUuid();
      }
      fetch(MSM_EVENT_URL, {
        method: 'POST',
        keepalive: true,
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify([item]),
      }).catch(() => null);
    } catch (e) {  }
  };

  const msmSend = (batch) => {
    if (!batch.length) return;
    const drop = () => {
      if (msmBuf.length >= batch.length && msmBuf[0] && batch[0]
        && msmBuf[0].event_uid === batch[0].event_uid) msmBuf.splice(0, batch.length);
    };
    msmPending += 1;
    try {
      fetch(MSM_EVENT_URL, {
        method: 'POST',
        keepalive: true,
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(batch),
      })
        .then((r) => { if (r.ok) drop(); return r; })
        .catch(() => null)
        .then(() => { msmPending -= 1; });
    } catch (e) { msmPending -= 1; }
  };

  const msmFlush = () => {
    if (!msmOn || msmPending > 0) return;
    for (let i = 0; i < msmBuf.length; i += MSM_BATCH_MAX) {
      msmSend(msmBuf.slice(i, i + MSM_BATCH_MAX));
    }
  };

  const msmFlushLeave = () => {
    if (!msmOn || !msmBuf.length) return;
    const batch = msmBuf.slice(0, MSM_BATCH_MAX);
    let sent = false;
    try {
      if (navigator.sendBeacon) {
        sent = navigator.sendBeacon(MSM_EVENT_URL, new Blob([JSON.stringify(batch)], { type: 'application/json' }));
      }
    } catch (e) { sent = false; }
    if (!sent) { msmSend(batch); return; }
    if (msmBuf.length <= batch.length) msmBuf = [];
    else msmBuf.splice(0, batch.length);
  };

  let msmVitals = { lcp: 0, cls: 0, inp: 0, ttfb: 0, sent: false };

  const msmVitalsInit = () => {
    try {
      const nav = performance.getEntriesByType('navigation')[0];
      if (nav && nav.responseStart > 0) msmVitals.ttfb = Math.round(nav.responseStart);
      if (typeof PerformanceObserver !== 'function') return;
      const lcpObs = new PerformanceObserver((l) => {
        const e = l.getEntries();
        if (e.length) msmVitals.lcp = Math.round(e[e.length - 1].startTime);
      });
      lcpObs.observe({ type: 'largest-contentful-paint', buffered: true });
      const clsObs = new PerformanceObserver((l) => {
        for (const en of l.getEntries()) if (!en.hadRecentInput) msmVitals.cls += en.value;
      });
      clsObs.observe({ type: 'layout-shift', buffered: true });





      try {
        const inpObs = new PerformanceObserver((l) => {
          for (const en of l.getEntries()) {
            if (en.interactionId) msmVitals.inp = Math.max(msmVitals.inp, Math.round(en.duration));
          }
        });
        inpObs.observe({ type: 'event', buffered: true, durationThreshold: 40 });
      } catch (e) {  }
    } catch (e) {  }
  };

  const msmVitalsSend = () => {
    if (msmVitals.sent) return;
    msmVitals.sent = true;
    try {
      msmTrack('web_vitals', {
        lcp_ms: msmVitals.lcp,
        cls: Math.round(msmVitals.cls * 1000) / 1000,
        inp_ms: msmVitals.inp,
        ttfb_ms: msmVitals.ttfb,
      });
    } catch (e) {  }
  };

  const msmSessionEnd = () => {
    if (msmEnded) return;
    msmEnded = true;
    try {
      msmVitalsSend();
      msmTrack('session_end', {
        duration_sec: Math.max(0, Math.round(Date.now() / 1000 - msmStartTs)),
        searches_n: msmSearches,
        verdicts_n: msmVerdicts,
      });
    } catch (e) {  }
  };

  const msmOnLeave = () => {
    if (!msmOn) return;
    try { if (document.hidden) msmSessionEnd(); } catch (e) {  }
    msmFlushLeave();
  };

  const msmScrollDepth = () => {
    if (!msmOn) return;
    let ratio = 0;
    try {
      const doc = document.documentElement;
      const dh = doc.scrollHeight - window.innerHeight;
      if (dh > 0) ratio = Math.max(ratio, Math.min(1, (window.scrollY || doc.scrollTop || 0) / dh));
    } catch (e) {  }
    const pg = document.querySelector('.msm-page');
    if (pg) {
      try {
        const ph = pg.scrollHeight - pg.clientHeight;
        if (ph > 0) ratio = Math.max(ratio, Math.min(1, pg.scrollTop / ph));
      } catch (e) {  }
    }
    const marks = [0.25, 0.5, 0.75, 1];
    for (let i = 0; i < marks.length; i += 1) {
      if (marks[i] <= ratio && msmScrollMarks.indexOf(marks[i]) < 0) {
        msmScrollMarks.push(marks[i]);
        msmTrack('scroll_depth', { v: marks[i] });
      }
    }
  };

  const msmClickZone = (node) => {
    try {
      if (!node || typeof node.closest !== 'function') return '';
      if (node.closest('.msm-player')) return 'player';
      if (node.closest('.msm-queue')) return 'queue';
      if (node.closest('.msm-searchbar') || node.closest('.msm-chips') || node.closest('.msm-querychip')) return 'searchbar';
      if (node.closest('.msm-card') || node.closest('.msm-stage') || node.closest('.msm-cardzone') || node.closest('.msm-picks')) return 'card';
      if (node.closest('.msm-history')) return 'history';
      if (node.closest('.msm-top')) return 'header';
      if (node.closest('.msm-footer')) return 'footer';
    } catch (e) {  }
    return '';
  };

  const msmClick = (e) => {
    if (!msmOn || !e) return;
    try {
      const w = window.innerWidth || 0;
      const h = window.innerHeight || 0;
      if (!w || !h) return;
      let zone = msmClickZone(e.target);
      if (!zone) {
        zone = (e.target === document.body || e.target === document.documentElement) ? 'bg' : 'other';
      }
      msmTrack('click', {
        x: +(e.clientX / w).toFixed(4),
        y: +(e.clientY / h).toFixed(4),
        w: w,
        h: h,
        zone: zone,
      });
    } catch (err) {  }
  };

  const msmGhostSeenFire = (phrase) => {
    if (!msmOn || !phrase) return;
    try {
      const k = String(phrase);
      if (msmGhostSeen[k]) return;
      msmGhostSeen[k] = true;
      msmTrack('ghost_seen', { phrase: k });
    } catch (e) {  }
  };

  const msmPageView = () => {
    if (!msmOn) return;
    const first = !sesStore.get(MSM_PV_KEY);
    sesStore.set(MSM_PV_KEY, '1');
    const land = msmLanding();
    let theme = '';
    try { theme = els.body.dataset.theme || ''; } catch (e) { theme = ''; }
    let vw = 0;
    let vh = 0;
    try { vw = window.innerWidth || 0; vh = window.innerHeight || 0; } catch (e) {  }
    msmTrack('page_view', {
      path: '/',
      is_shared: msmSharedLanding(),
      ref_origin: first ? land.ref_origin : '',
      utm_source: first ? land.utm_source : '',
      utm_medium: first ? land.utm_medium : '',
      utm_campaign: first ? land.utm_campaign : '',
      gclid: first ? land.gclid : '',
      theme: theme,
      vw: vw,
      vh: vh,
    });
  };

  const msmBootstrap = () => {
    if (!msmOn) return;
    let key = sesStore.get(MSM_SK_KEY);
    const fresh = !key;
    if (fresh) {
      key = msmUuid();
      sesStore.set(MSM_SK_KEY, key);
      msmStartTs = Math.floor(Date.now() / 1000);
      sesStore.set(MSM_ST_KEY, String(msmStartTs));
    } else {
      msmStartTs = parseInt(sesStore.get(MSM_ST_KEY) || '0', 10) || Math.floor(Date.now() / 1000);
    }
    msmKey = key;
    if (fresh) {
      let n = 0;
      try {
        n = parseInt(storage.get(MSM_SN_KEY) || '0', 10);
        if (!isFinite(n) || n < 0) n = 0;
      } catch (e) { n = 0; }
      const sn = n + 1;
      storage.set(MSM_SN_KEY, String(sn));
      const land = msmLanding();
      msmTrack('session_start', {
        session_number: sn,
        entry: msmSharedLanding() ? 'shared' : 'organic',
        ref_origin: land.ref_origin,
        utm_source: land.utm_source,
        utm_medium: land.utm_medium,
        utm_campaign: land.utm_campaign,
        gclid: land.gclid,
      });
    }
    window.setInterval(msmFlush, MSM_FLUSH_MS);
    msmVitalsInit();
    window.addEventListener('scroll', msmScrollDepth, { passive: true });
    const pg = document.querySelector('.msm-page');
    if (pg) pg.addEventListener('scroll', msmScrollDepth, { passive: true });
    document.addEventListener('click', msmClick, true);
    document.addEventListener('visibilitychange', () => {
      try { if (document.hidden) msmOnLeave(); } catch (e) {  }
    });
    window.addEventListener('pagehide', msmOnLeave);
  };

  const API_TIMEOUT_MS = 80000;
  const STATUS_PERIOD_MS = 4000;





  const PRELOAD_HOLD_MS = 2400;
  const PRELOAD_HOLD_MIN_MS = 1200;
  const RESOLVE_TIMEOUT_MS = 65000;
  const FACT_TIMEOUT_MS = 18000;
  const FACT_ERROR_MS = 30000;
  const FACT_TYPE_MS = 30;
  let factBodySeq = 0;

  const FACTS_KEY = 'msm_facts';
  const FACTS_TTL_MS = 30 * 24 * 3600 * 1000;
  const FACTS_LIMIT = 100;
  const factCacheGet = (videoId) => {
    if (!videoId) return '';
    try {
      const all = JSON.parse(storage.get(FACTS_KEY) || '{}');
      if (!all || typeof all !== 'object') return '';
      const e = all[videoId + '|' + lang];
      if (!e || typeof e.text !== 'string' || !e.text) return '';
      if (Date.now() - (e.ts || 0) > FACTS_TTL_MS) return '';
      return e.text;
    } catch (err) { return ''; }
  };
  const factCachePut = (videoId, text) => {
    if (!videoId || !text) return;
    try {
      let all = {};
      try { all = JSON.parse(storage.get(FACTS_KEY) || '{}') || {}; } catch (err) { all = {}; }
      all[videoId + '|' + lang] = { text: text, ts: Date.now() };
      const keys = Object.keys(all);
      if (keys.length > FACTS_LIMIT) {

        keys.sort((x, y) => (all[x].ts || 0) - (all[y].ts || 0));
        for (let i = 0; i < keys.length - FACTS_LIMIT; i += 1) delete all[keys[i]];
      }
      storage.set(FACTS_KEY, JSON.stringify(all));
    } catch (err) {  }
  };

  const LYRICS_KEY = 'msm_lyrics';
  const LYRICS_TTL_MS = 30 * 24 * 3600 * 1000;
  const LYRICS_LIMIT = 100;
  const LYRICS_TIMEOUT_MS = 12000;
  const LYRICS_TICK_MS = 250;
  const LYRICS_USER_SCROLL_MS = 4000;

  const lyricsNormalize = (s) => String(s == null ? '' : s).toLowerCase().replace(/\s+/g, ' ').trim();
  const lyricsKey = (artist, title) => lyricsNormalize(artist) + '|' + lyricsNormalize(title);
  const lyricsCacheGet = (key) => {
    if (!key) return null;
    try {
      const all = JSON.parse(storage.get(LYRICS_KEY) || '{}');
      if (!all || typeof all !== 'object') return null;
      const e = all[key];
      if (!e || typeof e !== 'object') return null;
      if (Date.now() - (e.ts || 0) > LYRICS_TTL_MS) return null;
      if (typeof e.synced !== 'string' && typeof e.plain !== 'string') return null;
      return { synced: e.synced || null, plain: e.plain || null };
    } catch (err) { return null; }
  };
  const lyricsCachePut = (key, synced, plain) => {
    if (!key || (!synced && !plain)) return;
    try {
      let all = {};
      try { all = JSON.parse(storage.get(LYRICS_KEY) || '{}') || {}; } catch (err) { all = {}; }
      all[key] = { synced: synced || null, plain: plain || null, ts: Date.now() };
      const keys = Object.keys(all);
      if (keys.length > LYRICS_LIMIT) {

        keys.sort((x, y) => (all[x].ts || 0) - (all[y].ts || 0));
        for (let i = 0; i < keys.length - LYRICS_LIMIT; i += 1) delete all[keys[i]];
      }
      storage.set(LYRICS_KEY, JSON.stringify(all));
    } catch (err) {  }
  };

  const LRC_TIME_RE = /\[(\d{1,3}):(\d{1,2})(?:[.:](\d{1,3}))?\]/g;
  const LRC_META_RE = /^\s*\[([A-Za-z_#][\w#\s-]*?)\s*:\s*([^\]]*)\]\s*$/;
  const parseLrc = (raw) => {
    const rows = String(raw || '').split(/\r\n|\n|\r/);
    let offsetMs = 0;
    const timed = [];
    let gapAfter = false;
    rows.forEach((row) => {
      const line = row.replace(/\t/g, ' ').trim();
      if (!line) { gapAfter = timed.length > 0; return; }
      const meta = LRC_META_RE.exec(line);
      if (meta && !LRC_TIME_RE.test(line)) {
        LRC_TIME_RE.lastIndex = 0;
        if (meta[1].toLowerCase() === 'offset') {
          const v = Number(meta[2]);
          if (isFinite(v)) offsetMs = v;
        }
        return;
      }
      LRC_TIME_RE.lastIndex = 0;
      const tags = [];
      let m;
      while ((m = LRC_TIME_RE.exec(line)) !== null) {
        const min = parseInt(m[1], 10) || 0;
        const sec = parseInt(m[2], 10) || 0;

        let frac = 0;
        if (m[3]) {
          const f = m[3];
          frac = parseInt(f.length === 1 ? f + '00' : f.length === 2 ? f + '0' : f, 10) || 0;
        }
        tags.push(min * 60 + sec + frac / 1000);
      }
      const text = line.replace(LRC_TIME_RE, '').replace(/\s+/g, ' ').trim();
      if (!tags.length) return;
      if (!text) {

        if (timed.length) gapAfter = true;
        return;
      }
      if (gapAfter && timed.length) timed.push({ gap: true });
      gapAfter = false;
      tags.forEach((t0) => {

        timed.push({ t: Math.max(0, t0 - offsetMs / 1000), text: text });
      });
    });

    let nextT = Infinity;
    for (let i = timed.length - 1; i >= 0; i -= 1) {
      if (timed[i].gap) timed[i].k = nextT;
      else { timed[i].k = timed[i].t; nextT = timed[i].t; }
    }
    timed.sort((a, b) => a.k - b.k);
    return { items: timed };
  };

  const clockToSec = (v) => {
    const m = /^(\d{1,2}):(\d{2})(?::(\d{2}))?$/.exec(String(v == null ? '' : v).trim());
    if (!m) return 0;
    return m[3] != null
      ? (parseInt(m[1], 10) || 0) * 3600 + (parseInt(m[2], 10) || 0) * 60 + (parseInt(m[3], 10) || 0)
      : (parseInt(m[1], 10) || 0) * 60 + (parseInt(m[2], 10) || 0);
  };
  const durToSec = (v) => {
    const n = Number(v);
    if (isFinite(n) && n > 0) return n;
    return clockToSec(v);
  };

  const lyricsInflight = {};
  const lyricsFetch = (key, qs) => {
    if (lyricsInflight[key]) return lyricsInflight[key];
    const ctrl = new AbortController();
    const killer = window.setTimeout(() => {
      try { ctrl.abort(); } catch (e) {  }
    }, LYRICS_TIMEOUT_MS);
    const base = fetch('/api/lyrics?' + qs, { signal: ctrl.signal })
      .then((r) => r.json().then((j) => ({ ok: r.ok, j: j }), () => ({ ok: false, j: {} })))
      .catch(() => ({ ok: false, j: {} }))
      .then((res) => {
        window.clearTimeout(killer);
        return res;
      });



    let p = null;
    const done = (v) => {
      if (lyricsInflight[key] === p) delete lyricsInflight[key];
      return v;
    };
    p = base.then(done, done);
    lyricsInflight[key] = p;
    return p;
  };
  const VOLUME_KEY = 'msm_volume';
  const THEME_KEY = 'msm_theme';

  const GHOST_TYPE_MS = 70;
  const GHOST_HOLD_MS = 1400;
  const GHOST_ERASE_MS = 35;
  const GHOST_GAP_MS = 600;
  const GHOST_CARET = '\u258F';
  const GHOST_NARROW_MAX = 26;

  const MEDIA_REDUCE = (() => {
    try { return window.matchMedia ? window.matchMedia('(prefers-reduced-motion: reduce)') : null; }
    catch (e) { return null; }
  })();
  const prefersReducedMotion = () => {
    try { return !!(MEDIA_REDUCE && MEDIA_REDUCE.matches); } catch (e) { return false; }
  };

  const EXIT_EASE = 'cubic-bezier(0.3, 0, 0.8, 0.15)';

  const nodeExit = (node, frames, ms) => {
    if (!node || !node.isConnected) return;
    if (node.dataset.exiting || prefersReducedMotion() || typeof node.animate !== 'function') { node.remove(); return; }
    node.dataset.exiting = '1';
    node.classList.add('is-exiting');
    const anim = node.animate(frames, { duration: ms, easing: EXIT_EASE, fill: 'forwards' });
    const done = () => { node.remove(); };
    anim.onfinish = done;
    anim.oncancel = done;
  };

  const dialogExit = (dialog) => {
    if (!dialog || !dialog.isConnected) return;
    const scrim = dialog.querySelector('.msm-dialog__scrim');
    const card = dialog.querySelector('.msm-dialog__card');
    if (dialog.dataset.exiting || !card || typeof card.animate !== 'function') { dialog.remove(); return; }
    if (prefersReducedMotion()) { dialog.remove(); return; }
    dialog.dataset.exiting = '1';
    dialog.classList.add('is-exiting');
    const from = (node, withTransform) => {
      const cs = getComputedStyle(node);
      const frame = { opacity: cs.opacity };
      if (withTransform) frame.transform = cs.transform;
      return frame;
    };
    if (scrim) scrim.animate([from(scrim, false), { opacity: '0' }], { duration: 250, easing: EXIT_EASE, fill: 'forwards' });
    const anim = card.animate([from(card, true), { opacity: '0', transform: 'scale(0.96)' }],
      { duration: 250, easing: EXIT_EASE, fill: 'forwards' });
    const done = () => { dialog.remove(); };
    anim.onfinish = done;
    anim.oncancel = done;
  };


















  const CRUMBLE_MS = 344;
  const CRUMBLE_STAGGER_MS = 30;
  const CRUMBLE_FROST_MARGIN = 96;
  const crumbleCard = (card, fromBtn) => {
    if (!card || !card.isConnected || typeof card.animate !== 'function' || prefersReducedMotion()) return;
    const box = card.getBoundingClientRect();
    if (!box.width || !box.height) return;


    const artNode = card.querySelector('.msm-card__artbox');
    const art = artNode ? artNode.getBoundingClientRect() : null;
    const fx = Math.floor(box.left);
    const fy = Math.floor(art ? Math.min(box.top, art.top) : box.top);
    const fw = Math.ceil(box.right) - fx;
    const fh = Math.ceil(art ? Math.max(box.bottom, art.bottom) : box.bottom) - fy;
    const rnd = (a, b) => a + Math.random() * (b - a);



    const fbRect = fromBtn && fromBtn.getBoundingClientRect ? fromBtn.getBoundingClientRect() : null;
    const wrap = document.createElement('div');
    const anims = [];
    const clones = [];
    const fm = CRUMBLE_FROST_MARGIN;
    let frost = null;
    let ox0 = 0;
    let oy0 = 0;
    const scrolled = [];

    try {




      const tpl = card.cloneNode(true);
      tpl.classList.remove('is-drop', 'is-crumble');
      tpl.classList.add('msm-crumb');




      tpl.querySelectorAll('.liq-sweep').forEach((n) => { n.style.visibility = 'hidden'; });
      tpl.querySelectorAll('img').forEach((n) => { n.loading = 'eager'; n.decoding = 'sync'; });
      ox0 = box.left - fx;
      oy0 = box.top - fy;
      const cardBox = 'left:' + ox0.toFixed(1) + 'px;top:' + oy0.toFixed(1) + 'px;width:' + box.width.toFixed(1) + 'px;';
      tpl.style.cssText += ';position:absolute;' + cardBox + 'margin:0;';
      const scrub = (n) => {
        if (n.hasAttribute('id')) n.removeAttribute('id');
        for (let i = n.attributes.length - 1; i >= 0; i -= 1) {
          if (/^aria-/.test(n.attributes[i].name)) n.removeAttribute(n.attributes[i].name);
        }
      };
      scrub(tpl);
      tpl.querySelectorAll('*').forEach(scrub);



      const srcAll = card.querySelectorAll('*');
      for (let i = 0; i < srcAll.length; i += 1) {
        if (srcAll[i].scrollTop) scrolled.push([i, srcAll[i].scrollTop]);
      }
      tpl.querySelectorAll('button, a[href], input, select, textarea, [tabindex]').forEach((n) => {
        n.setAttribute('tabindex', '-1');
      });

      wrap.className = 'msm-crumbs';
      wrap.setAttribute('aria-hidden', 'true');
      wrap.inert = true;
      wrap.style.cssText = 'left:' + fx + 'px;top:' + fy + 'px;width:' + fw + 'px;height:' + fh + 'px;';



      if (typeof window.DOMMatrix === 'function' && (!window.CSS || !CSS.supports || CSS.supports('clip-path', 'path("M 0 0 L 1 0 L 1 1 Z")'))) {
        frost = document.createElement('div');
        frost.className = 'msm-crumbs__frost';
        frost.style.cssText = 'left:' + -fm + 'px;top:' + -fm + 'px;width:' + (fw + 2 * fm) + 'px;height:' + (fh + 2 * fm) + 'px;';
        wrap.appendChild(frost);
      }




      const cs = window.getComputedStyle(card);
      const outer = cs.boxShadow === 'none' ? '' : cs.boxShadow.split(/,(?![^(]*\))/).filter((s) => !/inset/.test(s)).join(',');
      if (outer) {
        const shadow = document.createElement('div');
        shadow.className = 'msm-crumbs__shadow';
        shadow.style.cssText = cardBox + 'height:' + box.height.toFixed(1) + 'px;border-radius:' + cs.borderRadius + ';box-shadow:' + outer + ';';
        wrap.appendChild(shadow);
        anims.push(shadow.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 160, easing: 'ease-out', fill: 'forwards' }));
      }


      const stage = document.createElement('div');
      stage.className = 'msm-stage';
      const results = document.createElement('div');
      results.className = 'msm-results';
      results.appendChild(stage);
      wrap.appendChild(results);
      document.body.appendChild(wrap);



      const cols = box.width >= 620 ? 5 : 4;
      const rows = Math.max(4, Math.min(6, Math.round(fh / 96)));
      const cw = fw / cols;
      const ch = fh / rows;
      const xs = [];
      const ys = [];
      for (let i = 0; i <= cols; i += 1) {
        xs[i] = [];
        ys[i] = [];
        for (let j = 0; j <= rows; j += 1) {
          xs[i][j] = cw * i + ((i === 0 || i === cols) ? 0 : rnd(-0.34, 0.34) * cw);
          ys[i][j] = ch * j + ((j === 0 || j === rows) ? 0 : rnd(-0.34, 0.34) * ch);
        }
      }


      const cardTop = box.top - fy;
      const artL = art ? art.left - fx : 0;
      const artR = art ? art.right - fx : 0;
      const ox = fbRect ? fbRect.left + fbRect.width / 2 - fx : fw;
      const oy = fbRect ? fbRect.top + fbRect.height / 2 - fy : fh / 2;
      const far = Math.hypot(fw, fh);

      for (let i = 0; i < cols; i += 1) {
        for (let j = 0; j < rows; j += 1) {

          const pts = [xs[i][j], ys[i][j], xs[i + 1][j], ys[i + 1][j], xs[i + 1][j + 1], ys[i + 1][j + 1], xs[i][j + 1], ys[i][j + 1]];
          let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
          for (let k = 0; k < 8; k += 2) {
            x0 = Math.min(x0, pts[k]);
            x1 = Math.max(x1, pts[k]);
            y0 = Math.min(y0, pts[k + 1]);
            y1 = Math.max(y1, pts[k + 1]);
          }
          if (y1 < cardTop && (x1 < artL || x0 > artR)) continue;
          const cx = (x0 + x1) / 2;
          const cy = (y0 + y1) / 2;


          const grow = 1 + 0.7 / Math.min(x1 - x0, y1 - y0);
          const clone = tpl.cloneNode(true);
          const cut = [];
          let poly = '';
          for (let k = 0; k < 8; k += 2) {
            cut.push(+(Math.min(fw, Math.max(0, cx + (pts[k] - cx) * grow)) - ox0).toFixed(1), +(Math.min(fh, Math.max(0, cy + (pts[k + 1] - cy) * grow)) - oy0).toFixed(1));
            poly += (k ? ', ' : '') + cut[k] + 'px ' + cut[k + 1] + 'px';
          }
          clone.style.clipPath = 'polygon(' + poly + ')';
          clone.style.transformOrigin = (cx - ox0).toFixed(1) + 'px ' + (cy - oy0).toFixed(1) + 'px';
          stage.appendChild(clone);
          clones.push({ el: clone, cut, ox: cx - ox0, oy: cy - oy0 });

          const nx = (cx / fw) * 2 - 1;
          const ny = (cy / fh) * 2 - 1;
          const dx = fw * (nx * 0.09 + rnd(-0.03, 0.03));
          const dy = fh * (0.2 + 0.125 * (1 - ny)) * rnd(0.85, 1.15);
          const rot = (nx < 0 ? -1 : 1) * rnd(4, 18);
          const delay = Math.round(CRUMBLE_STAGGER_MS * Math.min(1, Math.hypot(cx - ox, cy - oy) / far));
          const timing = { duration: CRUMBLE_MS, delay, fill: 'both' };


          anims.push(clone.animate([
            { transform: 'translate3d(0,0,0) rotate(0deg) scale(1)', easing: 'cubic-bezier(0.2, 0.7, 0.3, 1)' },
            { transform: 'translate3d(' + (dx * 0.22).toFixed(1) + 'px,' + (dy * 0.05).toFixed(1) + 'px,0) rotate(' + (rot * 0.3).toFixed(1) + 'deg) scale(0.95)',
              offset: 0.24, easing: 'cubic-bezier(0.5, 0, 0.8, 0.5)' },
            { transform: 'translate3d(' + dx.toFixed(1) + 'px,' + dy.toFixed(1) + 'px,0) rotate(' + rot.toFixed(1) + 'deg) scale(' + rnd(0.86, 0.95).toFixed(2) + ')' },
          ], timing));

          anims.push(clone.animate([
            { opacity: 1 },
            { opacity: 1, offset: 0.4, easing: 'cubic-bezier(0.4, 0, 0.7, 0.6)' },
            { opacity: 0 },
          ], timing));
        }
      }
    } catch (e) {


      if (wrap.isConnected) wrap.remove();
      return;
    }
    if (!anims.length) { wrap.remove(); return; }




    const STILL = { a: 1, b: 0, c: 0, d: 1, e: 0, f: 0 };
    const frostClip = (moved) => {
      let d = '';
      for (const c of clones) {
        let m = STILL;
        if (moved) {
          const t = getComputedStyle(c.el).transform;
          if (t && t !== 'none') m = new DOMMatrix(t);
        }
        for (let k = 0; k < c.cut.length; k += 2) {
          const px = c.cut[k] - c.ox, py = c.cut[k + 1] - c.oy;
          d += (k ? ' L ' : ' M ') + (m.a * px + m.c * py + c.ox + m.e + ox0 + fm).toFixed(1)
            + ' ' + (m.b * px + m.d * py + c.oy + m.f + oy0 + fm).toFixed(1);
        }
        d += ' Z';
      }
      return 'path("' + d + '")';
    };







    let done = false;
    const finish = () => {
      if (done) return;
      done = true;
      window.clearTimeout(guard);
      document.removeEventListener('visibilitychange', finish);
      anims.forEach((a) => { try { a.cancel(); } catch (e) { } });
      if (wrap.isConnected) wrap.remove();
    };
    const guard = window.setTimeout(finish, CRUMBLE_MS + CRUMBLE_STAGGER_MS + 200);

    document.addEventListener('visibilitychange', finish, { once: true });
    const started = performance.now();
    const track = () => {
      if (done) return;
      const t = performance.now() - started;
      if (t >= CRUMBLE_MS + CRUMBLE_STAGGER_MS) { finish(); return; }
      for (const a of anims) { try { a.currentTime = t; } catch (e) { } }
      if (scrolled.length) {
        for (const c of clones) {
          const all = c.el.querySelectorAll('*');
          for (const s of scrolled) if (all[s[0]]) all[s[0]].scrollTop = s[1];
        }
        scrolled.length = 0;
      }
      if (frost) {
        try {
          frost.style.clipPath = frostClip(true);
        } catch (e) {
          frost.remove();
          frost = null;
        }
      }
      window.requestAnimationFrame(track);
    };
    if (frost) {
      try {
        frost.style.clipPath = frostClip(false);
      } catch (e) {
        frost.remove();
        frost = null;
      }
    }
    for (const a of anims) { try { a.pause(); } catch (e) { } }
    window.requestAnimationFrame(track);
  };





  const verdictLinkProps = (tr) => {
    const p = {};
    if (state.fbSearchId) p.search_id = state.fbSearchId;
    if (tr && tr.videoId) p.video_id = String(tr.videoId);
    if (state.fbIntent) p.intent = String(state.fbIntent);
    return p;
  };
  const fbForget = () => {
    state.fbSearchId = '';
    state.fbIntent = '';
    state.dicePrompt = 0;
  };

  const els = {
    body: document.body,
    html: document.documentElement,
    page: document.querySelector('.msm-page'),
    hero: document.querySelector('.msm-hero'),
    form: document.querySelector('.msm-searchbar'),
    input: document.querySelector('.msm-searchbar__input'),
    clear: document.querySelector('.msm-searchbar__clear'),
    dice: document.querySelector('.msm-searchbar__dice'),
    wordmark: document.querySelector('.msm-wordmark'),
    status: document.querySelector('.msm-status'),
    results: document.querySelector('.msm-results'),
    themeBtn: document.querySelector('.msm-iconbtn_theme'),
    langBtn: document.querySelector('.msm-langbtn'),
    soundBtn: document.querySelector('.msm-iconbtn_sound'),
    footerTg: document.querySelector('.msm-top__social[href*="t.me"]'),
    footerIn: document.querySelector('.msm-top__social[href*="linkedin"]'),
    footerGh: document.querySelector('.msm-top__social[href*="github"]'),
  };

  const state = {
    lastQuery: '',
    lastRef: null,
    context: '',
    rejected: [],
    rejectedArtists: [],
    rejectedTitles: [],


    shown: [],
    missStreak: 0,
    currentVideoId: '',
    accepted: '',
    seq: 0,
    es: null,
    ctrl: null,
    searchCtrl: null,
    abortSearch: null,
    statusTimer: null,
    statusIdx: 0,
    lastResponse: null,
    lastLyrics: null,
    sharedView: false,
    settledView: false,

    likeOnlyView: false,
    renderEpoch: 0,
    playerSnapshot: null,
    verdictBusy: false,
    fbSearchId: '',
    fbIntent: '',
    dicePrompt: 0,
    diceMisses: 0,
    diceAfterMiss: false,
  };

  let lang = detectLang();
  let T = L10N[lang];

  const loadVolume = () => {
    const raw = storage.get(VOLUME_KEY);
    if (raw === null || raw === undefined || String(raw).trim() === '') return 1;
    const v = Number(raw);
    return isFinite(v) && v >= 0 && v <= 1 ? v : 1;
  };
  let volume = loadVolume();

  const play = (name) => {
    try {
      if (window.msm && window.msm.sounds && typeof window.msm.sounds.play === 'function') {
        window.msm.sounds.play(name);
      }
    } catch (e) {  }
  };

  const el = (tag, cls, text) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text) node.textContent = text;
    return node;
  };

  let toastTimer = null;
  const toast = (msg) => {
    let node = document.querySelector('.msm-toast');
    if (!node) {
      node = el('div', 'msm-toast');

      node.setAttribute('role', 'status');
      node.setAttribute('aria-live', 'polite');
      els.body.appendChild(node);
      void node.offsetWidth;
    }
    node.textContent = msg;
    node.classList.add('is-on');
    if (toastTimer) { window.clearTimeout(toastTimer); toastTimer = null; }
    toastTimer = window.setTimeout(() => {
      toastTimer = null;
      node.classList.remove('is-on');
    }, 2600);
  };

  const copyText = (text) => new Promise((resolve) => {
    const fallbackCopy = () => {
      try {
        const ta = el('textarea', 'msm-offscreen');
        ta.value = text;
        els.body.appendChild(ta);
        ta.select();
        const ok = document.execCommand('copy');
        ta.remove();
        return !!ok;
      } catch (e) { return false; }
    };
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(() => resolve(true), () => resolve(fallbackCopy()));
        return;
      }
    } catch (e) {  }
    resolve(fallbackCopy());
  });

  const pickStr = (...vals) => {
    for (const v of vals) {
      if (typeof v === 'string' && v.trim()) return v.trim();
    }
    return '';
  };

  const pickNum = (...vals) => {
    for (const v of vals) {
      if (v === null || v === undefined || v === '') continue;
      const n = Number(v);
      if (isFinite(n)) return n;
    }
    return null;
  };

  const msmPowOk = (hashHex, bits) => {
    let need = Math.floor(Number(bits));
    if (!isFinite(need)) return false;
    if (need <= 0) return true;
    const s = String(hashHex || '');
    for (let i = 0; i < s.length && need > 0; i++) {
      const v = parseInt(s.charAt(i), 16);
      if (!isFinite(v)) return false;
      if (need >= 4) {
        if (v !== 0) return false;
        need -= 4;
      } else {
        return (v & (15 << (4 - need))) === 0;
      }
    }
    return need <= 0;
  };

  const msmSolvePow = async (challenge) => {
    if (!challenge || typeof challenge !== 'object') return null;
    const salt = pickStr(challenge.salt);
    const bits = pickNum(challenge.bits);
    const subtle = window.crypto && window.crypto.subtle;
    if (!salt || bits === null || !subtle || typeof subtle.digest !== 'function' || typeof TextEncoder !== 'function') return null;
    const enc = new TextEncoder();
    const perfNow = window.performance && typeof window.performance.now === 'function'
      ? () => window.performance.now()
      : () => Date.now();
    const t0 = perfNow();
    for (let nonce = 0; ; nonce++) {
      if (perfNow() - t0 > 2500) return null;
      if (nonce > 0 && nonce % 5000 === 0) await new Promise((r) => setTimeout(r, 0));
      let buf = null;
      try { buf = await subtle.digest('SHA-256', enc.encode(salt + ':' + nonce)); }
      catch (e) { return null; }
      let hex = '';
      const bytes = new Uint8Array(buf);
      for (let i = 0; i < bytes.length; i++) {
        hex += bytes[i] < 16 ? '0' + bytes[i].toString(16) : bytes[i].toString(16);
      }
      if (msmPowOk(hex, bits)) return String(nonce);
    }
  };



  const TITLE_JOINERS = /^(?:of|the|a|an|in|on|at|to|and|or|nor|for|with|from|by|de|la|le|les|du|des|el|los|las|y|et|und|и|в|во|на|о|об|с|со|к|ко|для|из|от|до|по|у|без)(?![\p{L}])/iu;
  const stripArtistPrefix = (artist, title) => {
    const a = (artist || '').trim();
    const t = (title || '').trim();
    if (!a || !t) return t;
    if (!t.toLowerCase().startsWith(a.toLowerCase())) return t;







    const sep = (/^(?:\s+[-–—:·|,]?|[-–—]\s+|[:·|,])\s{0,8}/.exec(t.slice(a.length)) || [''])[0];
    const rest = t.slice(a.length + sep.length).trim();
    if (!sep || !rest) return t;


    if (/^\s+$/.test(sep) && TITLE_JOINERS.test(rest)) return t;
    return rest;
  };






  const TRACK_LINK_RX = /(?:https?:\/\/)?(?:[\w-]+\.)*(?:youtu\.be\/|youtube\.com\/(?:watch\??[^#\s]*?[?&]v=|shorts\/|live\/|embed\/|e\/))([A-Za-z0-9_-]{11})(?![A-Za-z0-9_-])/i;




  const PLATFORM_LINK_RX = /(?:^|[\s(\["'«„“])((?:https?:\/\/)?(?:[\w-]+\.)*(?:soundcloud\.com|bandcamp\.com|vk\.com|vk\.ru|vk\.video|music\.vk\.com)\/\S*)/i;


  const VK_AUDIO_RX = /^(?:https?:\/\/)?(?:[\w-]+\.)*(?:vk\.com|vk\.ru|vk\.video|music\.vk\.com)\/audio/i;
  const trackLinkFromQuery = (q) => {
    const text = String(q || '').trim();
    const linkish = /(?:https?:\/\/|www\.)\S+/i.test(text);
    if (linkish) {
      const m = TRACK_LINK_RX.exec(text);
      if (m) return { ok: true, id: m[1] };
    }
    const pm = PLATFORM_LINK_RX.exec(text);
    if (pm) {

      const raw = pm[1].replace(/[)\]}"'»›>,.;:!?]+$/, '');
      if (VK_AUDIO_RX.test(raw)) return { ok: false, kind: 'vk-audio' };
      return { ok: true, kind: 'link', url: /^https?:\/\//i.test(raw) ? raw : 'https://' + raw };
    }
    if (!linkish) return null;
    if (/(?:[\w-]+\.)*(?:youtube\.com|youtu\.be)\//i.test(text)) return { ok: false, kind: 'yt' };
    return { ok: false, kind: 'url' };
  };

  const safeUrl = (u) => (/^(https?:\/\/|\/(?!\/))/i.test(u) ? u : '');

  const escHtml = (u) => String(u == null ? '' : u).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  const absUrl = (u) => (/^https?:\/\//i.test(u) ? u : '');




  const LINK_HOSTS = {
    soundcloud: /(?:^|\.)soundcloud\.com$/i,
    bandcamp: /(?:^|\.)bandcamp\.com$/i,
    vk: /(?:^|\.)(?:vk\.com|vk\.ru|vk\.video|music\.vk\.com)$/i,
  };
  const linkPlatform = (card) => {
    const src = pickStr(card && card.source).toLowerCase();
    if (LINK_HOSTS[src]) return src;
    let host = '';
    try { host = new URL(absUrl(pickStr(card && card.page_url, card && card.pageUrl))).hostname; } catch (e) { host = ''; }
    return Object.keys(LINK_HOSTS).find((p) => LINK_HOSTS[p].test(host)) || '';
  };
  const linkPlatformLabel = (p) => (p === 'soundcloud' ? T.svcSoundcloud : p === 'bandcamp' ? T.svcBandcamp : p === 'vk' ? T.svcVk : '');

  const fmtViews = (n) => {
    try {
      return new Intl.NumberFormat(T.numberLocale, { notation: 'compact', maximumFractionDigits: 1 }).format(n);
    } catch (e) { return String(n); }
  };

  const fmtDurWords = (sec) => {
    const total = Math.max(0, Math.round(sec));
    const h = Math.floor(total / 3600);
    const m = Math.floor((total % 3600) / 60);
    const s = total % 60;
    const out = [];
    if (h) out.push(h + ' ' + T.durH);
    if (m) out.push(m + ' ' + T.durM);
    if (s || !out.length) out.push(s + ' ' + T.durS);
    return out.join(' ');
  };

  const fmtDuration = (v) => {
    if (typeof v === 'string' && /^\d{1,2}:\d{2}(:\d{2})?$/.test(v.trim())) return v.trim();
    const n = Number(v);
    if (!isFinite(n) || n <= 0) return '';
    return fmtDurWords(n);
  };

  const fmtClock = (sec) => {
    let v = Number(sec);
    if (!isFinite(v) || v < 0) v = 0;
    const h = Math.floor(v / 3600);
    const m = Math.floor((v % 3600) / 60);
    const s = Math.floor(v % 60);
    const mm = String(m).padStart(2, '0');
    const ss = String(s).padStart(2, '0');
    return h > 0 ? h + ':' + mm + ':' + ss : m + ':' + ss;
  };

  const fmtWait = (sec) => {
    const n = Math.max(0, Math.round(sec));
    return n >= 60 ? Math.ceil(n / 60) + ' ' + T.unitMin : n + ' ' + T.unitSec;
  };

  const kindOf = (data) => {
    let k = String(pickStr(data.status, data.kind, data.type)).toLowerCase();
    if (k === 'result' || k === 'track' || k === 'found') k = 'ok';
    if (!k) k = (data.card || data.track || data.result || pickStr(data.title)) ? 'ok' : '';
    return k;
  };

  const parseAlbumTracks = (raw) => {
    if (!Array.isArray(raw)) return [];
    const out = [];
    for (let i = 0; i < raw.length && out.length < 15; i += 1) {
      const it = raw[i];
      if (!it || typeof it !== 'object') continue;
      const title = pickStr(it.t, it.title, it.name);
      if (!title) continue;
      const num = pickNum(it.n, it.no, it.num, it.number);
      const dRaw = it.d != null ? it.d
        : it.dur != null ? it.dur
          : it.duration != null ? it.duration : it.length;
      let dur = '';
      if (typeof dRaw === 'string' && /^\d{1,2}:\d{2}(:\d{2})?$/.test(dRaw.trim())) {
        dur = dRaw.trim();
      } else {
        const sec = Number(dRaw);
        if (isFinite(sec) && sec > 0) dur = fmtClock(sec);
      }
      out.push({
        n: num > 0 ? String(num) : String(out.length + 1),
        t: title,
        d: dur,
      });
    }
    return out;
  };

  const parseTrack = (data) => {

    const src = (data.card && typeof data.card === 'object') ? data.card
      : (data.track && typeof data.track === 'object') ? data.track
        : (data.result && typeof data.result === 'object') ? data.result
          : data;
    const year = pickNum(src.year, src.release_year, src.releaseYear);
    const views = pickNum(src.views, src.view_count, src.viewCount, src.viewCountText);
    return {
      videoId: pickStr(src.video_id, src.videoId, src.vid, src.id),
      title: pickStr(src.title, src.name),
      artist: pickStr(src.artist, src.channel, src.author, src.channel_title, src.channelTitle),
      album: pickStr(src.album, src.album_title, src.albumTitle),
      year: year && year >= 1000 ? String(year) : '',
      duration: fmtDuration(src.duration != null ? src.duration : src.length),

      durationSec: src.duration != null ? src.duration : src.length,
      views: views && views > 0 ? fmtViews(views) + ' ' + T.viewsWord(views) : '',
      bio: pickStr(src.bio, src.description, src.summary),
      reaction: pickStr(data.injection, data.card && data.card.injection, src.injection),
      art: safeUrl(pickStr(src.artwork_url, src.artworkUrl, src.art, src.art_url, src.artUrl, src.thumbnail, src.thumbnail_url, src.cover)),

      tracks: parseAlbumTracks(src.tracks),

      albumLabel: pickStr(src.album_label, src.albumLabel),
      albumTracksTotal: pickNum(src.album_tracks_total, src.albumTracksTotal),

      platform: linkPlatform(src),
      pageUrl: absUrl(pickStr(src.page_url, src.pageUrl)),
    };
  };

  const parsePicks = (data) => {
    const arr = data.picks || data.variants || data.items || data.list || data.results;
    if (!Array.isArray(arr)) return [];
    return arr
      .map((p) => ({
        videoId: pickStr(p && p.video_id, p && p.videoId, p && p.vid),
        title: pickStr(p && p.title, p && p.name),
        channel: pickStr(p && p.channel, p && p.artist, p && p.author, p && p.channel_title, p && p.channelTitle, p && p.meta),
        art: safeUrl(pickStr(p && p.artwork_url, p && p.artworkUrl, p && p.art, p && p.art_url, p && p.thumbnail, p && p.thumbnail_url)),
      }))
      .filter((p) => p.title);
  };

  const statusInExitingSplash = () => {
    const st = els.status;
    const par = st && st.parentNode;
    const cls = par && par.classList;
    return !!(cls && cls.contains('is-out') || cls && cls.contains('is-yield'));
  };

  const statusClear = () => {
    if (statusInExitingSplash()) return;
    els.status.textContent = '';
  };

  const setStatus = (txt) => {


    if (searchBg) return;
    const slot = document.querySelector('.msm-card.is-skeleton .msm-card__sk-status');
    if (slot) {
      slot.textContent = txt;
      els.status.textContent = '';
      return;
    }
    if (splash.statusHold) { splash.pendingStatus = txt; return; }
    els.status.textContent = txt;
  };

  const splashStatusRelease = (node) => {
    const st = els.status;
    const home = node && node.msmStatusHome;
    if (node) node.msmStatusHome = null;
    if (!node || !st || st.parentNode !== node) return false;
    if (home) { try { home.parent.insertBefore(st, home.next || null); } catch (e) {  } }
    st.textContent = '';
    return true;
  };

  const MSM_FACTS_URL = '/assets/facts.json';
  let msmFacts = null;
  let msmFactsTimer = null;
  let msmFactsRecent = [];
  const msmFactPick = () => {
    const n = msmFacts.length;
    if (n < 2) return 0;
    let i = Math.floor(Math.random() * n);
    for (let t = 0; t < 8 && msmFactsRecent.indexOf(i) >= 0; t += 1) {
      i = Math.floor(Math.random() * n);
    }
    msmFactsRecent.push(i);
    if (msmFactsRecent.length > 12) msmFactsRecent.shift();
    return i;
  };
  const msmFactsLoad = () => {
    if (msmFacts) return Promise.resolve(msmFacts);
    if (!msmFactsLoad.p) {
      msmFactsLoad.p = fetch(MSM_FACTS_URL, { headers: { Accept: 'application/json' } })
        .then((r) => (r.ok ? r.json() : []))
        .then((a) => {
          msmFacts = Array.isArray(a) ? a : [];
          return msmFacts;
        })
        .catch(() => { msmFacts = []; return msmFacts; });
    }
    return msmFactsLoad.p;
  };
  let msmFactNode = null;
  const msmFactRelocate = (slot) => {
    if (!slot) return null;
    const st = els.status;
    if (st && st.closest('.msm-splash')) { st.after(slot); return slot; }
    const sk = document.querySelector('.msm-splash-sk');
    if (sk && sk.isConnected) { sk.appendChild(slot); return slot; }
    return null;
  };
  const msmFactSlot = () => {
    if (!msmFactNode) msmFactNode = el('span', 'msm-fact');
    return msmFactRelocate(msmFactNode);
  };
  const msmFactShow = () => {
    if (document.body.dataset.state !== 'searching') { msmFactsStop(); return; }
    if (!msmFacts || !msmFacts.length) return;
    const slot = msmFactSlot();
    if (!slot) return;
    const f = msmFacts[msmFactPick()];
    slot.textContent = lang === 'en' ? f.en : f.ru;
    slot.classList.add('is-on');
    let h = 0;
    const src = f.en;
    for (let i = 0; i < src.length; i++) { h = (h * 31 + src.charCodeAt(i)) | 0; }
    msmTrack('facts_shown', { h: (h >>> 0).toString(16).slice(0, 8) });
  };
  const msmFactsStop = () => {
    if (msmFactsTimer) { window.clearInterval(msmFactsTimer); msmFactsTimer = null; }
    const slot = document.querySelector('.msm-fact');
    if (slot) { slot.classList.remove('is-on'); slot.textContent = ''; }
  };
  const msmFactsStart = () => {
    msmFactsStop();
    msmFactsLoad().then(() => {
      if (!msmFacts.length) return;
      msmFactShow();
      msmFactsTimer = window.setInterval(msmFactShow, 10000);
    });
  };

  const startStatusCycle = () => {

    if (state.statusTimer) { window.clearInterval(state.statusTimer); state.statusTimer = null; }
    msmFactsStart();

    if (!state.statusIdx) {
      setStatus(T.searchStatuses[0]);
      state.statusIdx = 1;
    }
    state.statusTimer = window.setInterval(() => {
      setStatus(T.searchStatuses[state.statusIdx % T.searchStatuses.length]);
      state.statusIdx += 1;
    }, STATUS_PERIOD_MS);
  };

  const stopStatusCycle = () => {
    if (state.statusTimer) { window.clearInterval(state.statusTimer); state.statusTimer = null; }
    state.statusIdx = 0;

    statusClear();
  };

  const STAGE_FALLBACK_RX = /запасн|fallback/i;
  const pushStage = (text) => {
    if (state.statusTimer) { window.clearInterval(state.statusTimer); state.statusTimer = null; }
    splashSetPrefer(text);
    setStatus(STAGE_FALLBACK_RX.test(String(text)) ? T.stageBackup : text);
  };

  const resetToIdle = () => {
    searchBgDone();
    dockViewOnly = false;
    splashStop();
    stopStatusCycle();
    clearResults();
    ratePopoverHide();
    state.lastResponse = null;
    state.lastRef = null;
    state.lastFact = null;
    state.sharedView = false;
    state.settledView = false;
    state.likeOnlyView = false;
    state.rejected = [];
    state.rejectedArtists = [];
    state.rejectedTitles = [];
    state.shown = [];
    state.missStreak = 0;
    state.accepted = '';
    state.context = '';
    msmChainAt = 0;
    setHeroState('idle');
    els.input.value = '';
    els.input.focus();
    ghostStop();
    ghostMaybeStart();
  };

  const abortActiveRequests = () => {
    if (state.abortSearch) { try { state.abortSearch(); } catch (e) {  } }
    if (state.searchCtrl) { try { state.searchCtrl.abort(); } catch (e) {  } state.searchCtrl = null; }
    if (state.ctrl) { try { state.ctrl.abort(); } catch (e) {  } state.ctrl = null; }
  };




  let searchBg = false;
  const searchChipHide = () => {
    searchBg = false;
    els.body.classList.remove('msm-search-bg');
  };
  const searchBgDone = () => { searchChipHide(); };


  const searchScreenRestore = () => {
    searchChipHide();
    dockPanelClose();
    clearResults();
    setHeroState('searching');
    splash.statusHold = true;
    splash.pendingStatus = '';
    startStatusCycle();
    splashStart();
  };
  const cardOpenDuringSearch = () => {
    if (els.body.dataset.state !== 'searching') return;
    stopStatusCycle();
    statusClear();
    searchBg = true;
    els.body.classList.add('msm-search-bg');
  };
  const searchChipInit = () => {
    const chip = document.getElementById('searchChip');
    if (!chip) return;
    chip.setAttribute('aria-label', T.searchChipAria);
    chip.addEventListener('click', () => {
      play('tap');
      searchChipHide();
      searchScreenRestore();
    });
  };

  const cancelBtn = el('button', 'msm-btn msm-btn_cancel', T.btnCancel);
  cancelBtn.type = 'button';
  cancelBtn.addEventListener('click', () => {
    play('tap');
    abortActiveRequests();
    resetToIdle();
  });

  const queryChip = el('div', 'msm-querychip');
  queryChip.hidden = true;
  const chipLens = document.querySelector('.msm-searchbar__icon');
  if (chipLens) queryChip.appendChild(chipLens.cloneNode(true));
  const chipLabel = el('span', 'msm-querychip__label', T.chipSearching);
  const chipQ = el('span', 'msm-querychip__q');
  queryChip.appendChild(chipLabel);
  queryChip.appendChild(chipQ);
  queryChip.appendChild(cancelBtn);
  els.hero.insertBefore(queryChip, els.form);

  const startNewSearch = () => {
    if (searchBg) {
      play('tap');
      searchChipHide();
      searchScreenRestore();
      return;
    }
    play('tap');
    abortActiveRequests();
    resetToIdle();
  };

  const setHeroState = (s, opts) => {
    els.hero.dataset.state = s;
    els.body.dataset.state = s;

    queryChip.hidden = s !== 'searching'
      || !!(opts && opts.quiet && s === 'searching');
    if (s === 'searching') {
      chipQ.textContent = String(state.lastQuery || '');

      chipLabel.hidden = !chipQ.textContent;
      chipQ.hidden = !chipQ.textContent;
    }

    if (els.dice) els.dice.disabled = s !== 'idle';
  };

  const clearResults = () => {
    state.renderEpoch += 1;
    els.results.textContent = '';
    heroGoneClear();
  };

  const heroGoneClear = () => {
    els.hero.querySelectorAll('.msm-gone').forEach((g) => g.remove());
  };

  const renderAlert = (msg) => { els.results.appendChild(el('div', 'msm-alert', msg)); };

  let shakeTimer = null;
  const shakeSearchbar = () => {
    if (shakeTimer) { window.clearTimeout(shakeTimer); shakeTimer = null; }
    els.form.classList.remove('is-shake');
    void els.form.offsetWidth;
    els.form.classList.add('is-shake');
    shakeTimer = window.setTimeout(() => { shakeTimer = null; els.form.classList.remove('is-shake'); }, 460);
  };

  let ratePopoverNode = null;
  let ratePopoverTimer = null;
  let ratePopoverOutside = null;
  const ratePopoverHide = () => {
    if (ratePopoverTimer) { window.clearTimeout(ratePopoverTimer); ratePopoverTimer = null; }
    if (ratePopoverOutside) {
      document.removeEventListener('pointerdown', ratePopoverOutside);
      ratePopoverOutside = null;
    }
    const node = ratePopoverNode;
    ratePopoverNode = null;
    if (!node || !node.isConnected) return;
    node.classList.remove('is-on');
    window.setTimeout(() => node.remove(), 260);
  };
  const ratePopoverShow = (retryAfter) => {
    ratePopoverHide();
    const wait = (retryAfter && isFinite(retryAfter) && retryAfter > 0) ? fmtWait(retryAfter) : '';
    const pop = el('div', 'msm-ratelimit-pop', T.rateLimitPopover(wait));
    pop.setAttribute('role', 'status');
    els.form.appendChild(pop);
    ratePopoverNode = pop;
    requestAnimationFrame(() => { if (ratePopoverNode === pop) pop.classList.add('is-on'); });
    ratePopoverTimer = window.setTimeout(ratePopoverHide, 4000);
    const onDoc = (e) => { if (ratePopoverNode === pop && !pop.contains(e.target)) ratePopoverHide(); };
    ratePopoverOutside = onDoc;
    document.addEventListener('pointerdown', onDoc);
  };

  const showRateLimited = (retryAfter) => {
    clearResults();
    state.lastResponse = null;
    setHeroState('idle');
    shakeSearchbar();
    ratePopoverShow(retryAfter);
  };

  const SPLASH_PERIOD_MS = 700;
  const SPLASH_PRELOAD_N = 24;

  const SPLASH_SLOTS = [

    { tx: '63%', ty: '8px', rot: '0deg', ry: '26deg', sc: 0.75, bl: '1.5px', z: 30 },
    { tx: '0%', ty: '0px', rot: '0deg', ry: '0deg', sc: 1, bl: '0px', z: 40 },
    { tx: '-52%', ty: '10px', rot: '0deg', ry: '-24deg', sc: 0.68, bl: '0px', z: 20 },
    { tx: '-156%', ty: '12px', rot: '0deg', ry: '-24deg', sc: 0.68, bl: '0px', z: 5 },
  ];

  const SPLASH_PARK = { tx: '189%', ty: '8px', rot: '0deg', ry: '26deg', sc: 0.75, bl: '1.5px', z: 5 };

  const splash = {
    promise: null,
    list: null,
    on: false,
    node: null,
    skNode: null,
    cap: null,
    bar: null,
    cards: [],
    imgs: [],
    entries: [],
    idxs: [],
    timer: null,
    recycleTimer: null,
    outTimer: null,
    crownedAt: 0,
    next: -1,
    prefer: '',
    genreSubs: null,
    recent: [],
    statusHome: null,
    chipHome: null,
    statusHold: false,
    pendingStatus: '',
  };

  const splashArtUrl = (e) => '/artcache/' + encodeURIComponent(e.file);

  const splashStagePrefer = (text) => {
    const raw = String(text || '');
    if (!raw) return '';
    const parts = raw.split(/[:：]/);
    const tail = (parts.length > 1 ? parts[parts.length - 1] : raw).trim();
    const word = (tail.split(/\s+/)[0] || '');
    const clean = word.replace(/[^\p{L}\p{N}&'.\-]/gu, '');
    return clean.length >= 3 ? clean.toLowerCase() : '';
  };

  const GENRE_GROUPS = [
    { sub: ['rock', 'metal', 'alternat', 'punk', 'grunge'], tr: ['rock', 'рок', 'metal', 'метал'] },
    { sub: ['rap', 'hip'], tr: ['rap', 'рэп', 'hip', 'hop', 'хип', 'хоп'] },
    { sub: ['classical', 'classic'], tr: ['classical', 'классич', 'классик'] },
    { sub: ['jazz'], tr: ['jazz', 'джаз'] },
    { sub: ['r&b', 'soul'], tr: ['rnb', 'ритм'] },
    { sub: ['blues'], tr: ['blues', 'блюз'] },
    { sub: ['electr', 'techno', 'house', 'dance', 'edm'], tr: ['electronic', 'электрон', 'techno', 'техно', 'house', 'хаус', 'edm'] },
    { sub: ['folk'], tr: ['folk', 'фолк', 'народ'] },
    { sub: ['soundtrack', 'score'], tr: ['soundtrack', 'саундтрек', 'кино', 'ost'] },
    { sub: ['pop'], tr: ['pop', 'поп'] },
  ];

  const splashWords = (text) => String(text || '')
    .toLowerCase().replace(/[^\p{L}\p{N}]+/gu, ' ').trim().split(' ').filter(Boolean);

  const splashGenreSubs = (text) => {
    const words = splashWords(text);
    if (!words.length) return null;
    for (let g = 0; g < GENRE_GROUPS.length; g += 1) {
      const group = GENRE_GROUPS[g];
      for (let t = 0; t < group.tr.length; t += 1) {
        const tr = group.tr[t];
        for (let w = 0; w < words.length; w += 1) {
          if (words[w] === tr || (tr.length >= 4 && words[w].indexOf(tr) === 0)) return group.sub;
        }
      }
    }
    return null;
  };

  const splashPool = () => {
    const list = splash.list;
    const all = () => {
      const idxs = [];
      for (let i = 0; i < list.length; i += 1) idxs.push(i);
      return idxs;
    };
    if (splash.genreSubs) {
      const pool = [];
      for (let i = 0; i < list.length; i += 1) {
        const g = list[i].genre;
        if (typeof g !== 'string' || !g) continue;
        const gl = g.toLowerCase();
        for (let s = 0; s < splash.genreSubs.length; s += 1) {
          if (gl.indexOf(splash.genreSubs[s]) >= 0) { pool.push(i); break; }
        }
      }
      if (pool.length) return pool;
      return all();
    }
    if (splash.prefer) {
      const pool = [];
      for (let i = 0; i < list.length; i += 1) {
        const a = list[i].artist;
        if (typeof a === 'string' && a.toLowerCase().indexOf(splash.prefer) >= 0) pool.push(i);
      }
      if (pool.length) return pool;
    }
    return all();
  };

  const splashSetPrefer = (text) => {
    const subs = splashGenreSubs(text);
    if (subs) {
      splash.genreSubs = subs;
      splash.prefer = '';
      return;
    }
    const p = splashStagePrefer(text);
    if (p) splash.prefer = p;
  };

  const splashManifest = () => {
    if (splash.list) return Promise.resolve(splash.list);
    if (!splash.promise) {
      splash.promise = fetch('/artcache/manifest.json', { headers: { Accept: 'application/json' } })
        .then((resp) => (resp.ok ? resp.json() : []))
        .then((list) => {
          splash.list = (Array.isArray(list) ? list : []).filter(
            (e) => e && typeof e.file === 'string' && e.file
          );
          return splash.list;
        })
        .catch(() => {
          splash.list = [];
          return splash.list;
        });
    }
    return splash.promise;
  };

  const SPLASH_RECENT_N = 24;
  const splashRemember = (idx) => {
    if (idx < 0) return;
    const at = splash.recent.indexOf(idx);
    if (at >= 0) splash.recent.splice(at, 1);
    splash.recent.push(idx);
    if (splash.recent.length > SPLASH_RECENT_N) {
      splash.recent.splice(0, splash.recent.length - SPLASH_RECENT_N);
    }
  };
  const splashPick = (avoid) => {
    const pool = splashPool();
    const n = pool.length;
    if (n <= 0) return -1;
    if (n === 1) { splashRemember(pool[0]); return pool[0]; }
    let fresh = pool.filter((i) => avoid.indexOf(i) < 0 && splash.recent.indexOf(i) < 0);
    if (!fresh.length) {

      splash.recent = [];
      fresh = pool.filter((i) => avoid.indexOf(i) < 0);
      if (!fresh.length) fresh = pool.slice();
    }
    const idx = fresh[Math.floor(Math.random() * fresh.length)];
    splashRemember(idx);
    return idx;
  };

  const splashPlaceSlot = (card, s, delayMs) => {

    if (delayMs) card.style.transitionDelay = delayMs + 'ms';
    else card.style.transitionDelay = '';
    card.style.setProperty('--tx', s.tx);
    card.style.setProperty('--ty', s.ty);
    card.style.setProperty('--rot', s.rot);
    card.style.setProperty('--ry', s.ry);
    card.style.setProperty('--sc', String(s.sc));
    card.style.setProperty('--bl', s.bl);
    card.style.zIndex = String(s.z);
  };
  const splashPlace = (card, i) => splashPlaceSlot(card, SPLASH_SLOTS[i]);

  const splashAdoptStatus = () => {
    const st = els.status;
    if (!st || !splash.node || !splash.bar || st.parentNode === splash.node) return;
    const cur = st.parentNode;
    splash.statusHome = (cur && cur.msmStatusHome) || { parent: cur, next: st.nextSibling };
    splash.node.msmStatusHome = splash.statusHome;
    splash.node.insertBefore(st, splash.bar);
  };

  const splashReleaseStatus = () => {
    const st = els.status;
    const home = splash.statusHome;
    splash.statusHome = null;
    if (!home || !st || st.parentNode !== splash.node) return;
    try { home.parent.insertBefore(st, home.next || null); } catch (e) {  }
  };

  const splashAdoptChip = () => {
    if (!splash.node || !queryChip || queryChip.parentNode === splash.node) return;
    splash.chipHome = { parent: queryChip.parentNode, next: queryChip.nextSibling };
    splash.node.insertBefore(queryChip, splash.node.firstChild);
  };

  const splashReleaseChip = () => {
    const home = splash.chipHome;
    splash.chipHome = null;
    if (!home || !queryChip || queryChip.parentNode !== splash.node) return;
    try { home.parent.insertBefore(queryChip, home.next || null); } catch (e) {  }
  };

  const splashBuild = () => {
    const list = splash.list;
    const reduced = prefersReducedMotion();
    const node = el('div', 'msm-splash');
    const deck = el('div', 'msm-splash__deck');
    const n = (reduced || list.length < 4) ? 1 : 4;
    const cards = [];
    const imgs = [];
    const entries = [];
    const idxs = [];
    for (let i = 0; i < n; i += 1) {
      const idx = splashPick(idxs);
      const entry = list[idx];
      const card = el('div', 'msm-splash__card');
      const img = el('img');
      img.alt = '';
      img.decoding = 'async';
      img.src = splashArtUrl(entry);
      card.appendChild(img);
      splashPlace(card, n === 1 ? 1 : i);
      deck.appendChild(card);
      cards.push(card);
      imgs.push(img);
      entries.push(entry);
      idxs.push(idx);
    }
    const cap = el('div', 'msm-splash__cap');
    const capEntry = entries[n === 1 ? 0 : 1];
    if (capEntry) cap.textContent = capEntry.artist + ' · ' + capEntry.album;
    const bar = el('div', 'msm-splash__bar');

    deck.setAttribute('aria-hidden', 'true');
    cap.setAttribute('aria-hidden', 'true');
    bar.setAttribute('aria-hidden', 'true');
    node.appendChild(deck);
    node.appendChild(cap);
    node.appendChild(bar);
    splash.node = node;
    splash.cap = cap;
    splash.bar = bar;
    splash.cards = cards;
    splash.imgs = imgs;
    splash.entries = entries;
    splash.idxs = idxs;
    els.results.appendChild(node);
    splashAdoptChip();
    splashAdoptStatus();
    msmFactRelocate(msmFactNode);

    if (reduced || n < 3) return;

    for (let i = 0; i < list.length && i < SPLASH_PRELOAD_N; i += 1) {
      const warm = new Image();
      warm.src = splashArtUrl(list[i]);
    }

    splash.next = splashPick(idxs);
    const warm = new Image();
    warm.src = splashArtUrl(list[splash.next]);
  };

  const splashTick = (mySeq) => {
    splash.timer = null;
    if (state.seq !== mySeq) { splashStop(true); return; }
    if (!splash.node || splash.cards.length < 4) return;
    const list = splash.list;
    const cards = splash.cards;

    splashPlace(cards[1], 2, 90);
    splashPlace(cards[0], 1, 180);
    splashPlace(cards[2], 3, 0);

    const goneCard = cards[3];
    const goneImg = splash.imgs[3];
    const idx = splash.next >= 0 ? splash.next : splashPick(splash.idxs.slice());
    splash.next = -1;
    const entry = list[idx];
    if (goneImg) goneImg.src = splashArtUrl(entry);

    splash.entries[3] = entry;
    splash.idxs[3] = idx;
    goneCard.style.transition = 'none';
    splashPlaceSlot(goneCard, SPLASH_PARK);
    void goneCard.offsetWidth;
    goneCard.style.transition = '';
    goneCard.style.transitionDelay = '';

    cards.unshift(cards.pop());
    splash.imgs.unshift(splash.imgs.pop());
    splash.entries.unshift(splash.entries.pop());
    splash.idxs.unshift(splash.idxs.pop());

    if (splash.recycleTimer) { window.clearTimeout(splash.recycleTimer); }
    splash.recycleTimer = window.setTimeout(() => {
      splash.recycleTimer = null;
      if (splash.cards[0] === goneCard) splashPlace(goneCard, 0, 270);
    }, 60);

    const midE = splash.entries[1];
    if (midE) splash.cap.textContent = midE.artist + ' · ' + midE.album;

    const nIdx = splashPick(splash.idxs.slice());
    splash.next = nIdx;
    const warm = new Image();
    warm.src = splashArtUrl(list[nIdx]);
    splash.timer = window.setTimeout(() => splashTick(mySeq), SPLASH_PERIOD_MS);
  };

  const splashStop = (instant) => {
    splash.on = false;
    splash.crownedAt = 0;
    splash.statusHold = false;
    splash.pendingStatus = '';
    if (splash.timer) { window.clearTimeout(splash.timer); splash.timer = null; }
    if (splash.recycleTimer) { window.clearTimeout(splash.recycleTimer); splash.recycleTimer = null; }
    if (splash.skNode) { splash.skNode.remove(); splash.skNode = null; }
    splashReleaseChip();
    const node = splash.node;
    splash.node = null;
    splash.cap = null;
    splash.bar = null;
    splash.cards = [];
    splash.imgs = [];
    splash.entries = [];
    splash.idxs = [];
    if (!node) { splashReleaseStatus(); return; }
    if (splash.outTimer) { window.clearTimeout(splash.outTimer); splash.outTimer = null; }
    if (instant) { splashReleaseStatus(); node.remove(); return; }
    const r = node.getBoundingClientRect();
    node.classList.add('is-out');
    if (r.width > 0) {
      node.style.setProperty('--out-x', r.left + 'px');
      node.style.setProperty('--out-y', r.top + 'px');
      node.style.setProperty('--out-w', r.width + 'px');
    }
    els.body.appendChild(node);
    splash.statusHome = null;
    splash.outTimer = window.setTimeout(() => {
      splash.outTimer = null;
      splashStatusRelease(node);
      node.remove();
    }, 420);
  };

  const splashCrownWinner = (tr) => {
    const artUrl = tr && tr.art;
    if (!artUrl || prefersReducedMotion()) return;
    if (!splash.on || !splash.node) return;
    const card = splash.cards[1] || null;
    const base = splash.imgs[1] || null;
    if (!card || !base) return;

    if (splash.timer) { window.clearTimeout(splash.timer); splash.timer = null; }
    if (base.getAttribute('src') === artUrl) return;

    if (splash.cap) {
      const name = tr.artist ? tr.artist + ' · ' + (tr.album || tr.title) : (tr.album || tr.title);
      if (name) splash.cap.textContent = name;
    }
    const crown = el('img', 'msm-splash__crown');
    crown.alt = '';
    crown.decoding = 'async';
    let swapped = false;

    const settle = () => {
      if (swapped) return;
      swapped = true;
      if (!crown.isConnected) return;
      if (base.isConnected) base.src = artUrl;
      crown.remove();
      card.style.setProperty('--sc', '1.04');
      const flash = el('div', 'msm-splash__flash');
      flash.setAttribute('aria-hidden', 'true');
      let flashT = 0;
      const flashKill = () => {
        window.clearTimeout(flashT);
        if (flash.isConnected) flash.remove();
      };
      flashT = window.setTimeout(flashKill, 1200);
      flash.addEventListener('animationend', flashKill, { once: true });
      card.appendChild(flash);
    };
    const ignite = () => {
      if (!crown.isConnected) return;
      window.requestAnimationFrame(() => {
        if (!crown.isConnected) return;
        crown.classList.add('is-on');
        splash.crownedAt = Date.now();
        window.setTimeout(settle, 330);
      });
    };
    crown.addEventListener('load', ignite, { once: true });
    crown.addEventListener('error', () => { if (crown.isConnected) crown.remove(); }, { once: true });
    card.appendChild(crown);
    crown.src = artUrl;
    if (crown.complete && crown.naturalWidth) ignite();
  };

  const SPLASH_YIELD_HANDOFF_MS = 120;

  const SPLASH_CROWN_HOLD_MS = 550;

  const splashYield = () => {
    const node = splash.node;
    if (!node || !splash.on) return null;
    splash.on = false;
    splash.crownedAt = 0;
    if (splash.timer) { window.clearTimeout(splash.timer); splash.timer = null; }
    if (splash.recycleTimer) { window.clearTimeout(splash.recycleTimer); splash.recycleTimer = null; }
    if (splash.skNode) { splash.skNode.remove(); splash.skNode = null; }

    if (state.statusTimer) { window.clearInterval(state.statusTimer); state.statusTimer = null; }
    state.statusIdx = 0;

    const YIELD_TX = ['85%', '', '-90%', '-140%'];
    splash.cards.forEach((card, i) => {
      if (i === 1 || !YIELD_TX[i]) return;
      card.style.setProperty('--tx', YIELD_TX[i]);
      card.style.setProperty('--sc', String(SPLASH_SLOTS[i].sc * 0.75));
      card.style.setProperty('--op', '0');
    });
    const central = splash.cards[1] || null;

    const r = node.getBoundingClientRect();
    if (r.width > 0) {
      node.style.setProperty('--out-x', r.left + 'px');
      node.style.setProperty('--out-y', r.top + 'px');
      node.style.setProperty('--out-w', r.width + 'px');
    }
    node.classList.add('is-yield');
    els.body.appendChild(node);

    if (splash.outTimer) { window.clearTimeout(splash.outTimer); splash.outTimer = null; }
    splash.outTimer = window.setTimeout(() => {
      splash.outTimer = null;
      if (splash.node === node) {
        splashReleaseChip();
        splashStatusRelease(node);
        splash.node = null;
        splash.statusHome = null;
        splash.cap = null;
        splash.bar = null;
        splash.cards = [];
        splash.imgs = [];
        splash.entries = [];
        splash.idxs = [];
      }
      node.remove();
    }, 480);
    return central;
  };

  const splashStart = () => {
    if (splash.node) splashStop(true);
    if (splash.skNode) { splash.skNode.remove(); splash.skNode = null; }
    const mySeq = state.seq;
    splash.on = true;
    splash.prefer = '';
    splash.genreSubs = splashGenreSubs(state.lastQuery);
    const sk = el('div', 'msm-splash-sk');
    sk.setAttribute('aria-hidden', 'true');
    sk.appendChild(el('div', 'msm-skeleton msm-splash-sk__card'));
    sk.appendChild(el('div', 'msm-skeleton msm-splash-sk__line'));
    splash.skNode = sk;
    els.results.appendChild(sk);
    splashManifest().then((list) => {
      if (!splash.on || state.seq !== mySeq) return;
      if (splash.skNode) { splash.skNode.remove(); splash.skNode = null; }
      splash.statusHold = false;
      const pending = splash.pendingStatus;
      splash.pendingStatus = '';
      if (!list.length) {
        if (pending) els.status.textContent = pending;
        return;
      }
      splashBuild();
      if (pending) els.status.textContent = pending;
      if (prefersReducedMotion() || splash.cards.length < 4) return;
      splash.timer = window.setTimeout(() => splashTick(mySeq), SPLASH_PERIOD_MS);
    });
  };

  const initSplash = () => {

    window.addEventListener('pagehide', () => { splashStop(true); });
  };

  const SVG_DOWNLOAD = '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">' +
    '<path d="M12 4v10m0 0 4.2-4.2M12 14 7.8 9.8" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>' +
    '<path d="M5 18.5h14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>';

  const SVG_VERDICT_HEART = 'M12 20.7c-.3 0-.6-.1-.9-.3C5.6 15.5 2.2 12.3 2.2 8.5c0-3 2.3-5.4 5.2-5.4 1.8 0 3.5.9 4.6 2.4 1.1-1.5 2.8-2.4 4.6-2.4 2.9 0 5.2 2.4 5.2 5.4 0 3.8-3.4 7-8.9 11.9-.3.2-.6.3-.9.3z';
  const SVG_VERDICT_HIT = '<svg class="msm-verdict__icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">' +
    '<path d="' + SVG_VERDICT_HEART + '" fill="currentColor"/></svg>';




  const SVG_VERDICT_CRACK = 'M12 5.5 10.8 8.3 12.9 10.9 11 13.6 12.5 16.2 12 20.4';
  const SVG_VERDICT_HALF = '<path d="' + SVG_VERDICT_HEART + '" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linejoin="round"/>';
  const SVG_VERDICT_MISS = '<svg class="msm-verdict__icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">' +
    '<g class="msm-vhalf msm-vhalf-l">' + SVG_VERDICT_HALF + '</g>' +
    '<g class="msm-vhalf msm-vhalf-r">' + SVG_VERDICT_HALF + '</g>' +
    '<path class="msm-vcrack" d="' + SVG_VERDICT_CRACK + '" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>';

  const SVG_SIMILAR = '<svg viewBox="0 0 20 20" width="20" height="20" aria-hidden="true" focusable="false">' +
    '<rect x="6.5" y="3" width="10.5" height="10.5" rx="3" fill="none" stroke="currentColor" stroke-width="1.7" stroke-opacity=".55"/>' +
    '<rect x="3.5" y="6" width="10.5" height="10.5" rx="3" fill="none" stroke="currentColor" stroke-width="1.7"/></svg>';

  const preloader = { audio: null, videoId: '', warm: null };

  const PLAYER_FADE_IN_MS = 2400;
  const PLAYER_FADE_OUT_MS = 250;
  const easeOut3 = (k) => 1 - Math.pow(1 - k, 3);

  const easeInOutSine = (k) => 0.5 - 0.5 * Math.cos(Math.PI * k);

  const earlyFade = { raf: 0, guard: 0 };
  const earlyFadeStop = () => {
    if (earlyFade.raf) { window.cancelAnimationFrame(earlyFade.raf); earlyFade.raf = 0; }
    if (earlyFade.guard) { window.clearTimeout(earlyFade.guard); earlyFade.guard = 0; }
  };
  const clampVol = (v) => (v < 0 ? 0 : v > 1 ? 1 : v);
  const earlyFadeTo = (audio, target, ms, done, easing) => {
    earlyFadeStop();
    const curve = easing || easeOut3;
    const from = audio.volume;
    if (ms <= 0 || Math.abs(target - from) <= 0.001) {
      audio.volume = clampVol(target);
      if (done) done();
      return;
    }
    const t0 = performance.now();
    let finished = false;
    const finish = () => {
      if (finished) return;
      finished = true;
      earlyFade.raf = 0;
      if (earlyFade.guard) { window.clearTimeout(earlyFade.guard); earlyFade.guard = 0; }
      audio.volume = clampVol(target);
      if (done) done();
    };
    const step = (now) => {
      const k = Math.min(1, (now - t0) / ms);
      audio.volume = clampVol(from + (target - from) * curve(k));
      if (k < 1) { earlyFade.raf = window.requestAnimationFrame(step); return; }
      finish();
    };
    earlyFade.raf = window.requestAnimationFrame(step);

    earlyFade.guard = window.setTimeout(finish, ms + 80);
  };

  const startEarlyPlayback = (audio) => {

    const d = audio.duration;
    const startAt = (isFinite(d) && d > 0) ? Math.min(45, d * 0.4) : 45;
    try { if (startAt > 0) audio.currentTime = startAt; } catch (e) {  }
    let p = null;
    try { p = audio.play(); } catch (e) { p = null; }
    if (p && typeof p.then === 'function') {
      p.then(() => {

        if (preloader.audio !== audio || audio.paused) return;
        if (prefersReducedMotion() || volume <= 0.001) { audio.volume = clampVol(volume); return; }
        earlyFadeTo(audio, volume, PLAYER_FADE_IN_MS, null, easeInOutSine);
      }).catch(() => { msmTrack('play_blocked', {}); });
      return;
    }

    if (!audio.paused && preloader.audio === audio) {
      if (prefersReducedMotion() || volume <= 0.001) { audio.volume = clampVol(volume); return; }
      earlyFadeTo(audio, volume, PLAYER_FADE_IN_MS, null, easeInOutSine);
    }
  };

  const killPreloaded = () => {
    const a = preloader.audio;
    preloader.audio = null;
    preloader.videoId = '';
    preloader.warm = null;
    if (!a) return;
    earlyFadeStop();
    const teardown = () => {
      try { a.pause(); } catch (e) {  }
      a.removeAttribute('src');
      try { a.load(); } catch (e) {  }
    };
    if (!prefersReducedMotion() && !a.paused && a.volume > 0.001) {

      let torn = false;
      const hard = () => { if (torn) return; torn = true; teardown(); };
      earlyFadeTo(a, 0, PLAYER_FADE_OUT_MS, hard);
      window.setTimeout(hard, PLAYER_FADE_OUT_MS + 120);
      return;
    }
    teardown();
  };

  const preloadStream = (videoId, onReady, onFail) => {
    if (!videoId) return Promise.resolve(false);
    killPreloaded();
    const audio = new Audio();
    audio.preload = 'auto';
    audio.volume = 0;
    preloader.audio = audio;
    preloader.videoId = videoId;
    const warm = new Promise((resolve) => {
      let done = false;
      const ok = () => {
        if (done) return;
        done = true;
        if (typeof onReady === 'function') { try { onReady(audio); } catch (e) {  } }
        resolve(true);
      };
      const fail = () => {
        if (done) return;
        done = true;
        if (preloader.audio === audio && typeof onFail === 'function') { try { onFail(); } catch (e) { } }
        resolve(false);
      };
      audio.addEventListener('canplay', ok, { once: true });
      audio.addEventListener('error', fail, { once: true });
      audio.src = '/api/stream/' + encodeURIComponent(videoId);
    });

    preloader.warm = warm;
    return warm;
  };

  const warmTrackAudio = (videoId) => {
    const mySeq = state.seq;
    const myEpoch = state.renderEpoch;
    preloadStream(videoId, (audio) => {
      if (state.seq !== mySeq || state.renderEpoch !== myEpoch) return;
      if (preloader.audio !== audio || preloader.videoId !== videoId) return;
      if (!dockIsAudible()) startEarlyPlayback(audio);
    }, () => {
      if (state.seq === mySeq && state.renderEpoch === myEpoch) toast(T.playerNoAudio);
    });
  };


  let lyricsKill = null;
  const lyricsTeardown = () => {
    if (lyricsKill) { try { lyricsKill(); } catch (e) {  } }
    lyricsKill = null;
  };

  const SVG_LYRICS_MIC = '<svg viewBox="0 0 20 20" width="14" height="14" aria-hidden="true" focusable="false">' +
    '<rect x="7.2" y="2.8" width="5.6" height="9.2" rx="2.8" fill="none" stroke="currentColor" stroke-width="1.6"/>' +
    '<path d="M4.8 9.6a5.2 5.2 0 0 0 10.4 0M10 14.8V17.2M7.4 17.2h5.2" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>';

  const lyricsFileName = (tr, ext) => {
    const base = ((tr.artist ? tr.artist + ' - ' : '') + (tr.title || 'lyrics'))
      .replace(/[\\/:*?"<>|]+/g, ' ').replace(/\s+/g, ' ').trim() || 'lyrics';
    return base + '.' + ext;
  };

  const attachLyrics = (tr, card, playerBox, anchor) => {
    lyricsTeardown();
    if (!tr || !card) return;
    const artist = pickStr(tr.artist);
    const title = pickStr(tr.title);
    if (!artist || !title) return;

    const track = stripArtistPrefix(artist, title);
    const key = lyricsKey(artist, track);
    const audio = playerBox || null;

    card.classList.add('lyrics-slot');
    let slotPending = false;
    const slotDrop = () => {
      const ph = card.querySelector(':scope > .msm-card__lyrics_slot');
      if (ph) ph.remove();
    };

    const mount = (synced, plain) => {
      if (!card.isConnected || card.querySelector(':scope > .msm-card__lyrics')) return;
      slotPending = false;
      slotDrop();

      const ext = synced ? 'lrc' : 'txt';
      const blob = new Blob([synced || plain || ''], { type: 'text/plain;charset=utf-8' });
      let dlUrl = '';
      try { dlUrl = URL.createObjectURL(blob); } catch (e) { dlUrl = ''; }

      const box = el('div', 'msm-card__lyrics');
      const head = el('div', 'msm-card__lyrics-head');
      const cap = el('span', 'msm-card__lyrics-cap');
      cap.innerHTML = SVG_LYRICS_MIC;
      cap.appendChild(document.createTextNode(T.lyricsTitle));
      const dl = el('a', 'msm-card__lyrics-dl');
      if (dlUrl) dl.href = dlUrl;
      dl.setAttribute('download', lyricsFileName(tr, ext));
      dl.setAttribute('aria-label', synced ? T.lyricsDownloadLrc : T.lyricsDownloadTxt);
      dl.innerHTML = SVG_DOWNLOAD;
      head.appendChild(cap);
      head.appendChild(dl);

      const list = el('div', 'msm-card__lyrics-lines');
      const entries = [];
      if (synced) {
        parseLrc(synced).items.forEach((it) => {
          if (it.gap) {
            list.appendChild(el('div', 'msm-card__lyrics-gap'));
            return;
          }
          const line = el('button', 'msm-card__lyrics-line', it.text);
          line.type = 'button';
          line.addEventListener('click', () => {
            if (!audio) return;
            play('tap');
            try { audio.currentTime = Math.max(0, it.t); } catch (e) {  }
            userScrollUntil = 0;
            if (audio.paused || audio.ended) {
              msmPlayUser = true;
              try { audio.play().catch(() => {  }); } catch (e) {  }
            }
            update(true);
          });
          entries.push({ t: it.t, node: line });
          list.appendChild(line);
        });
      } else if (plain) {

        plain.split(/\n{2,}/).forEach((para) => {
          const p = para.replace(/[ \t]+/g, ' ').trim();
          if (p) list.appendChild(el('p', 'msm-card__lyrics-plain', p));
        });
      }
      box.appendChild(head);
      box.appendChild(list);
      card.insertBefore(box, anchor || null);
      card.classList.add('has-lyrics');

      const ab = card.querySelector('.msm-card__artbox');
      if (flipLive && ab && flipLive.artBox === ab) flipLive.move();

      try { historyMarquee(); } catch (e) {  }

      if (!synced || !audio || !entries.length) {
        lyricsKill = () => { if (dlUrl) { try { URL.revokeObjectURL(dlUrl); } catch (e) { } } };
        return;
      }

      const ac = new AbortController();
      const sig = { signal: ac.signal };
      let activeIdx = -2;
      let userScrollUntil = 0;
      let tickTimer = 0;
      const release = () => { userScrollUntil = Date.now() + LYRICS_USER_SCROLL_MS; };
      list.addEventListener('wheel', release, sig);
      list.addEventListener('touchstart', release, sig);
      list.addEventListener('pointerdown', release, sig);
      list.addEventListener('keydown', release, sig);

      const center = (node, instant) => {
        const top = node.offsetTop - list.clientHeight / 2 + node.offsetHeight / 2;
        const v = Math.max(0, top);
        if (prefersReducedMotion() || instant) { list.scrollTop = v; return; }
        try { list.scrollTo({ top: v, behavior: 'smooth' }); } catch (e) { list.scrollTop = v; }
      };

      const update = (force) => {
        if (!box.isConnected) { lyricsTeardown(); return; }
        const t = audio.currentTime || 0;
        let idx = -1;
        for (let i = 0; i < entries.length; i += 1) {
          if (entries[i].t <= t) idx = i; else break;
        }

        const moved = idx !== activeIdx;
        if (moved) {
          activeIdx = idx;
          for (let i = 0; i < entries.length; i += 1) {
            entries[i].node.classList.toggle('is-active', i === idx);
            entries[i].node.classList.toggle('is-future', i > idx);
          }
        }

        if (idx >= 0 && (moved || force) && Date.now() >= userScrollUntil) {
          center(entries[idx].node, !!force);
        }
      };

      audio.addEventListener('timeupdate', () => update(false), sig);
      audio.addEventListener('seeked', () => update(true), sig);

      tickTimer = window.setInterval(() => {
        if (!box.isConnected) { lyricsTeardown(); return; }
        if (!audio.paused) update(false);
      }, LYRICS_TICK_MS);
      update(true);

      lyricsKill = () => {
        try { ac.abort(); } catch (e) {  }
        window.clearInterval(tickTimer);
        if (dlUrl) { try { URL.revokeObjectURL(dlUrl); } catch (e) {  } }
      };
    };

    if (state.lastLyrics && state.lastLyrics.key === key
      && (state.lastLyrics.synced || state.lastLyrics.plain)) {
      mount(state.lastLyrics.synced, state.lastLyrics.plain);
      return;
    }

    const cached = lyricsCacheGet(key);
    if (cached) {
      state.lastLyrics = { key: key, synced: cached.synced, plain: cached.plain };
      mount(cached.synced, cached.plain);
      return;
    }

    let qs = 'artist=' + encodeURIComponent(artist) + '&track=' + encodeURIComponent(track);
    const durSec = durToSec(tr.durationSec);
    if (durSec > 0) qs += '&duration=' + Math.round(durSec);
    slotPending = true;
    if (!card.querySelector(':scope > .msm-card__lyrics_slot')) {
      const ph = el('div', 'msm-card__lyrics_slot');
      ph.setAttribute('aria-hidden', 'true');
      for (let i = 0; i < 6; i += 1) ph.appendChild(el('span', 'msm-skeleton msm-card__sk_lyr'));
      card.insertBefore(ph, anchor || null);
    }
    const slotSettle = () => {
      if (!slotPending) return;
      slotPending = false;
      slotDrop();
      card.classList.add('lyrics-empty');
    };
    lyricsFetch(key, qs).then((res) => {

      if (!card.isConnected) return;
      if (state.currentVideoId && state.currentVideoId !== tr.videoId) return;

      if (!res || !res.ok || !res.j || res.j.found !== true) return;
      const synced = (typeof res.j.synced === 'string' && res.j.synced.trim()) ? res.j.synced : null;
      const plain = (typeof res.j.plain === 'string' && res.j.plain.trim()) ? res.j.plain : null;
      if (!synced && !plain) return;
      lyricsCachePut(key, synced, plain);
      state.lastLyrics = { key: key, synced: synced, plain: plain };
      mount(synced, plain);
    }).then(slotSettle, slotSettle);
  };

  const buildShareBtn = (tr, anchor) => {
    let shareBoxOutside = null;
    const closeShareBox = (now) => {
      if (shareBoxOutside) {
        document.removeEventListener('pointerdown', shareBoxOutside);
        shareBoxOutside = null;
      }
      const b = els.body.querySelector('.msm-sharebox');
      if (!b) return;
      if (now) { b.remove(); return; }
      nodeExit(b, [{ opacity: '1', transform: 'translateY(0)' }, { opacity: '0', transform: 'translateY(8px)' }], 200);
    };
    const showShareBox = (url) => {
      closeShareBox(true);
      const box = el('div', 'msm-sharebox');
      const cap = el('div', 'msm-sharebox__cap', T.shareLabel);
      const row = el('div', 'msm-sharebox__row');
      const input = el('input', 'msm-sharebox__input');
      input.type = 'text';
      input.readOnly = true;
      input.value = url;
      input.setAttribute('aria-label', T.shareLabel);
      const closeBtn = el('button', 'msm-sharebox__close');
      closeBtn.type = 'button';
      closeBtn.setAttribute('aria-label', T.closeLabel);
      closeBtn.innerHTML = '<svg viewBox="0 0 14 14" aria-hidden="true" focusable="false">' +
        '<path d="M2.5 2.5l9 9M11.5 2.5l-9 9" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>';
      closeBtn.addEventListener('click', () => { play('tap'); closeShareBox(); });
      row.appendChild(input);
      row.appendChild(closeBtn);
      const hint = el('div', 'msm-sharebox__hint', T.shareBoxHint);
      box.appendChild(cap);
      box.appendChild(row);
      box.appendChild(hint);

      anchor.appendChild(box);

      window.setTimeout(() => { try { input.focus(); input.select(); } catch (e) {  } }, 0);
      const onDoc = (e) => {

        if (!box.isConnected) {
          document.removeEventListener('pointerdown', onDoc);
          if (shareBoxOutside === onDoc) shareBoxOutside = null;
          return;
        }
        if (!box.contains(e.target)) closeShareBox();
      };
      shareBoxOutside = onDoc;
      window.setTimeout(() => document.addEventListener('pointerdown', onDoc), 60);
    };
    const shareBtn = el('button', 'msm-btn msm-btn_share');
    shareBtn.type = 'button';
    shareBtn.setAttribute('aria-label', T.shareLabel);
    const SVG_SHARE_ICON = '<svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true" focusable="false">' +
      '<path d="M10 3.2v8.4" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/>' +
      '<path d="M7.1 6.1 10 3.2l2.9 2.9" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/>' +
      '<path d="M5.4 10.8v4.2c0 .8.6 1.4 1.4 1.4h6.4c.8 0 1.4-.6 1.4-1.4v-4.2" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/></svg>';

    let shareIconT = 0;
    const flashShared = () => {
      shareBtn.innerHTML = '<svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true" focusable="false">' +
        '<path d="M4.6 10.6l3.6 3.6 7.2-8.4" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/></svg>';
      window.clearTimeout(shareIconT);
      shareIconT = window.setTimeout(() => { shareBtn.innerHTML = SVG_SHARE_ICON; }, 1800);
    };
    shareBtn.innerHTML = SVG_SHARE_ICON;
    shareBtn.addEventListener('click', () => {
      play('tap');

      const cardQ = (tr.artist && tr.title) ? tr.artist + ' - ' + tr.title : (tr.title || tr.artist || '');
      const q = cardQ || (state.lastQuery || els.input.value.trim());
      if (!tr.videoId && !q) return;
      const url = tr.videoId
        ? window.location.origin + '/t/' + encodeURIComponent(tr.videoId)
        : window.location.origin + '/?q=' + encodeURIComponent(q);
      const shareTitle = T.shareTitle(tr.artist, tr.title);
      const copyThenBox = () => {
        copyText(url).then((ok) => {
          if (ok) {
            msmTrack('share_click', { method: 'copy' });
            flashShared();
            toast(T.toastCopied);
            return;
          }
          msmTrack('share_click', { method: 'link' });
          showShareBox(url);
        });
      };
      if (navigator.share) {
        msmTrack('share_click', { method: 'native' });
        navigator.share({ title: shareTitle, url: url })
          .catch((err) => {
            if (err && err.name === 'AbortError') return;
            copyThenBox();
          });
        return;
      }
      copyThenBox();
    });
    return shareBtn;
  };

  const buildServiceLinks = (tr, opts) => {

    const svcArtist = (tr.artist || '').trim();
    const svcTitle = stripArtistPrefix(svcArtist, tr.title);
    const svcQuery = encodeURIComponent((svcArtist + ' ' + svcTitle).trim());

    const SVG_SVC_SPOTIFY = '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" focusable="false">' +
      '<path fill="currentColor" d="M12 0C5.4 0 0 5.4 0 12s5.4 12 12 12 12-5.4 12-12S18.66 0 12 0zm5.521 17.34c-.24.359-.66.48-1.021.24-2.82-1.74-6.36-2.101-10.561-1.141-.418.122-.779-.24-.899-.6-.12-.421.24-.781.6-.901 4.561-1.021 8.52-.6 11.64 1.32.42.18.479.659.241 1.082zm1.44-3.3c-.301.42-.841.6-1.262.3-3.239-1.98-8.159-2.58-11.939-1.38-.479.12-1.02-.12-1.14-.6-.12-.48.12-1.021.6-1.141C9.6 9.9 15 10.561 18.72 12.84c.361.181.54.78.241 1.2zm.12-3.36C15.24 8.4 8.82 8.16 5.16 9.301c-.6.179-1.2-.181-1.38-.721-.18-.601.18-1.2.72-1.381 4.26-1.26 11.28-1.02 15.721 1.621.539.3.719 1.02.419 1.56-.299.421-1.02.599-1.559.3z"/></svg>';

    const SVG_SVC_APPLE = '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" focusable="false">' +
      '<path fill="currentColor" d="M12.152 6.896c-.948 0-2.415-1.078-3.96-1.04-2.04.027-3.91 1.183-4.961 3.014-2.117 3.675-.546 9.103 1.519 12.09 1.013 1.454 2.208 3.09 3.792 3.039 1.52-.065 2.09-.987 3.935-.987 1.831 0 2.35.987 3.96.948 1.637-.026 2.676-1.48 3.676-2.948 1.156-1.688 1.636-3.325 1.662-3.415-.039-.013-3.182-1.221-3.22-4.857-.026-3.04 2.48-4.494 2.597-4.559-1.429-2.09-3.623-2.324-4.39-2.376-2-.156-3.675 1.09-4.61 1.09zM15.53 3.83c.843-1.012 1.4-2.427 1.245-3.83-1.207.052-2.662.805-3.532 1.818-.78.896-1.454 2.338-1.273 3.714 1.338.104 2.715-.688 3.559-1.701"/></svg>';

    const wrap = el('div', 'msm-card__svcrow' + (opts && opts.withShare === false ? ' msm-card__svcrow_alone' : ''));
    const spot = el('a', 'msm-card__svclink');
    spot.href = 'https://open.spotify.com/search/' + svcQuery;
    spot.target = '_blank';
    spot.rel = 'noopener noreferrer';
    spot.setAttribute('aria-label', T.svcSpotify);
    spot.innerHTML = SVG_SVC_SPOTIFY;
    const apple = el('a', 'msm-card__svclink');
    apple.href = 'https://music.apple.com/' + (lang === 'ru' ? 'ru' : 'us') + '/search?term=' + svcQuery;
    apple.target = '_blank';
    apple.rel = 'noopener noreferrer';
    apple.setAttribute('aria-label', T.svcApple);
    apple.innerHTML = SVG_SVC_APPLE;
    spot.addEventListener('click', () => { msmTrack('svc_click', { service: 'spotify' }); });
    apple.addEventListener('click', () => { msmTrack('svc_click', { service: 'apple' }); });
    const SVG_SVC_YOUTUBE = '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" focusable="false">' +
      '<path fill="currentColor" fill-rule="evenodd" d="M21.6 7.2c-.23-1.04-.94-1.76-1.99-1.99C17.72 4.9 12 4.9 12 4.9s-5.72 0-7.61.31C3.34 5.44 2.63 6.16 2.4 7.2 2.1 9.1 2.1 12 2.1 12s0 2.9.3 4.8c.23 1.04.94 1.76 1.99 1.99 1.89.31 7.61.31 7.61.31s5.72 0 7.61-.31c1.05-.23 1.76-.95 1.99-1.99.3-1.9.3-4.8.3-4.8s0-2.9-.3-4.8zM10.2 15.5v-7l4.7 3.5-4.7 3.5z"/></svg>';


    const SVG_SVC_OPEN = '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" focusable="false">' +
      '<g fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">' +
      '<path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/><path d="M15 3h6v6"/><path d="M10 14 21 3"/></g></svg>';
    const openLabel = linkPlatformLabel(tr.platform);
    const origin = el('a', 'msm-card__svclink');
    origin.target = '_blank';
    origin.rel = 'noopener noreferrer';
    if (openLabel && tr.pageUrl) {
      origin.href = tr.pageUrl;
      origin.setAttribute('aria-label', openLabel);
      origin.title = openLabel;
      origin.innerHTML = SVG_SVC_OPEN;
      origin.addEventListener('click', () => { msmTrack('svc_click', { service: tr.platform }); });
    } else {
      origin.href = tr.videoId
        ? 'https://www.youtube.com/watch?v=' + encodeURIComponent(tr.videoId)
        : 'https://www.youtube.com/results?search_query=' + svcQuery;
      origin.setAttribute('aria-label', T.svcYouTube);
      origin.innerHTML = SVG_SVC_YOUTUBE;
      origin.addEventListener('click', () => { msmTrack('svc_click', { service: 'youtube' }); });
    }
    wrap.appendChild(spot);
    wrap.appendChild(apple);
    wrap.appendChild(origin);
    return wrap;
  };

  const morphSettledRect = (node) => {
    try {
      if (!document.getAnimations) return null;
      const around = document.getAnimations().filter((a) => {
        const eff = a.effect;
        const tgt = eff && eff.target;
        if (!tgt || !(tgt === node || tgt.contains(node) || node.contains(tgt))) return false;
        const et = eff.getComputedTiming().endTime;
        return typeof et === 'number' && isFinite(et) && et > 0;
      });
      if (!around.length) return null;
      const saved = around.map((a) => {
        const ct = a.currentTime;
        try {
          a.pause();
          a.currentTime = Math.max(0, a.effect.getComputedTiming().endTime - 1);
        } catch (e) {  }
        return ct;
      });
      const r = node.getBoundingClientRect();
      around.forEach((a, i) => {
        try {
          if (typeof saved[i] === 'number') a.currentTime = saved[i];
          a.play();
        } catch (e) {  }
      });
      return r;
    } catch (e) { return null; }
  };

  const FLIP_MORPH_MS = 540;
  let flipLive = null;

  const flipMorphArt = (deckCard, artBox, artUrl) => {
    if (prefersReducedMotion() || !deckCard || !artBox) return;
    requestAnimationFrame(() => {
      if (!deckCard.isConnected || !artBox.isConnected) return;
      const from = deckCard.getBoundingClientRect();
      if (!from.width || !from.height) return;
      const to = morphSettledRect(artBox) || artBox.getBoundingClientRect();
      if (!to.width || !to.height) return;
      const img = artBox.querySelector('img');
      const src = artUrl || (img ? String(img.getAttribute('src') || '') : '');
      if (!src) return;

      if (img) {
        img.style.transition = 'none';
        img.classList.add('is-ready');
        img.style.visibility = 'hidden';
        artBox.classList.remove('msm-skeleton');
      }
      artBox.classList.add('is-morphing');

      const clone = el('div', 'msm-flyart');
      const cloneImg = el('img');
      cloneImg.alt = '';
      cloneImg.decoding = 'async';
      cloneImg.src = src;
      clone.appendChild(cloneImg);
      let deckRadius = '22px';
      try { deckRadius = window.getComputedStyle(deckCard).borderRadius || deckRadius; } catch (e) {  }
      let artRadius = '20px';
      try { artRadius = window.getComputedStyle(artBox).borderRadius || artRadius; } catch (e) {  }
      clone.style.left = from.left + 'px';
      clone.style.top = from.top + 'px';
      clone.style.width = from.width + 'px';
      clone.style.height = from.height + 'px';
      clone.style.borderRadius = deckRadius;

      deckCard.classList.add('is-relay');
      deckCard.style.setProperty('--op', '0');
      els.body.appendChild(clone);
      const dx = (to.left + to.width / 2) - (from.left + from.width / 2);
      const dy = (to.top + to.height / 2) - (from.top + from.height / 2);
      const sx = to.width / from.width;
      const sy = to.height / from.height;
      let finished = false;
      let anim = null;
      let guardFlight = 0;
      let guardTotal = 0;
      const finish = () => {
        if (finished) return;
        finished = true;
        if (flipLive && flipLive.clone === clone) flipLive = null;
        window.clearTimeout(guardFlight);
        window.clearTimeout(guardTotal);
        if (anim) { try { anim.cancel(); } catch (e) {  } }
        if (clone.isConnected) clone.remove();
        if (artBox.isConnected) {
          artBox.classList.remove('is-morphing');
          if (img) {
            img.style.visibility = '';
            img.style.transition = 'none';
            window.requestAnimationFrame(() => {
              if (img.isConnected) img.style.transition = '';
            });
          }
        }
      };
      requestAnimationFrame(() => {
        if (finished || !clone.isConnected || !artBox.isConnected) return;

        clone.style.transition = 'border-radius ' + FLIP_MORPH_MS + 'ms cubic-bezier(0.32, 0.72, 0, 1)';
        clone.style.borderRadius = artRadius;
        try {
          anim = clone.animate([
            { transform: 'translate(0px, 0px) scale(1, 1)' },
            { transform: 'translate(' + dx + 'px, ' + dy + 'px) scale(' + sx + ', ' + sy + ')' },
          ], {
            duration: FLIP_MORPH_MS,
            easing: 'cubic-bezier(0.32, 0.72, 0, 1)',
            fill: 'forwards',
          });
        } catch (e) { finish(); return; }
        anim.onfinish = finish;
        guardFlight = window.setTimeout(finish, 700);
        flipLive = {
          artBox: artBox,
          clone: clone,
          move: () => {
            if (finished || !anim || !clone.isConnected || !artBox.isConnected) return;
            const prog = anim.effect ? anim.effect.getComputedTiming().progress : 1;
            if (typeof prog !== 'number') return;
            const to2 = morphSettledRect(artBox) || artBox.getBoundingClientRect();
            if (!to2.width || !to2.height) return;
            const dx2 = (to2.left + to2.width / 2) - (from.left + from.width / 2);
            const dy2 = (to2.top + to2.height / 2) - (from.top + from.height / 2);
            const rest = Math.max(80, FLIP_MORPH_MS - (Number(anim.currentTime) || 0));
            try {
              anim.cancel();
              anim = clone.animate([
                {
                  transform: 'translate(' + (dx * prog).toFixed(2) + 'px, ' + (dy * prog).toFixed(2) + 'px) ' +
                    'scale(' + (1 + (sx - 1) * prog).toFixed(4) + ', ' + (1 + (sy - 1) * prog).toFixed(4) + ')',
                },
                {
                  transform: 'translate(' + dx2 + 'px, ' + dy2 + 'px) ' +
                    'scale(' + (to2.width / from.width) + ', ' + (to2.height / from.height) + ')',
                },
              ], { duration: rest, easing: 'ease-out', fill: 'forwards' });
              anim.onfinish = finish;
            } catch (e) { finish(); }
          },
        };
      });
      guardTotal = window.setTimeout(finish, 900);
    });
  };

  const renderArtBack = (tr) => {
    const back = el('div', 'msm-card__artback');

    const head = el('div', 'msm-card__artback-head');
    head.appendChild(el('div', 'msm-card__artback-album', tr.album || tr.title));
    if (tr.artist) head.appendChild(el('div', 'msm-card__artback-artist', tr.artist));

    if (tr.albumLabel) {
      const label = (tr.albumTracksTotal > 0)
        ? tr.albumLabel + ' · ' + tr.albumTracksTotal + ' ' + T.albumTracksWord(tr.albumTracksTotal)
        : tr.albumLabel;
      head.appendChild(el('div', 'msm-card__artback-label', label));
    }
    back.appendChild(head);
    if (tr.tracks && tr.tracks.length) {

      const norm = (s) => String(s || '').toLowerCase().replace(/\s+/g, ' ').trim();
      const current = norm(tr.title);
      const list = el('div', 'msm-card__arttracks');
      tr.tracks.forEach((tk) => {
        const row = el('div', 'msm-card__arttrack');
        if (current && norm(tk.t) === current) row.classList.add('is-current');
        row.appendChild(el('span', 'msm-card__arttrack-n', tk.n));
        row.appendChild(el('span', 'msm-card__arttrack-t', tk.t));
        if (tk.d) row.appendChild(el('span', 'msm-card__arttrack-d', tk.d));
        list.appendChild(row);
      });
      back.appendChild(list);
      return back;
    }

    back.classList.add('msm-card__artback_vinyl');
    const vinylSlot = el('div', 'msm-card__vinyl-slot');
    const vinyl = el('div', 'msm-card__vinyl');
    vinyl.setAttribute('aria-hidden', 'true');
    vinylSlot.appendChild(vinyl);
    back.appendChild(vinylSlot);
    return back;
  };

  const makeArtFlip = (artBox, tr) => {
    const flip = el('div', 'msm-card__artflip');
    flip.setAttribute('role', 'button');
    flip.setAttribute('tabindex', '0');
    flip.setAttribute('aria-pressed', 'false');
    flip.setAttribute('aria-label', T.albumFlipLabel);
    flip.appendChild(artBox);
    flip.appendChild(renderArtBack(tr));
    const toggle = () => {

      if (artBox.classList.contains('is-morphing')) return;
      play('tap');
      const flipped = flip.classList.toggle('is-flipped');
      flip.setAttribute('aria-pressed', String(flipped));
    };
    flip.addEventListener('click', toggle);

    flip.addEventListener('keydown', (e) => {
      if (e.key !== 'Enter' && e.key !== ' ' && e.key !== 'Spacebar') return;
      e.preventDefault();
      toggle();
    });
    return flip;
  };


  let queuePlayArm = false;

  let queueSwipeBusy = false;
  let queueEnterDir = 0;

  const tryQueueAutoplay = () => {
    if (!queuePlayArm) return;
    queuePlayArm = false;
    if (state.playerStart) { try { state.playerStart(); } catch (e) {  } }
  };

  const REACTION_RE = /^login:\s*(.+?)\s*,\s*password:\s*(.+?)\s*$/i;

  const copyReaction = async (btn, text) => {
    play('tap');
    let ok = false;
    try { await navigator.clipboard.writeText(text); ok = true; } catch (e) { ok = false; }
    if (!ok) {
      try {
        const ta = document.createElement('textarea');
        ta.value = text;
        ta.setAttribute('readonly', '');
        ta.style.position = 'fixed';
        ta.style.opacity = '0';
        document.body.appendChild(ta);
        ta.select();
        ok = document.execCommand('copy');
        ta.remove();
      } catch (e) { ok = false; }
    }
    msmTrack('reaction_copy', { ok: ok });
    btn.textContent = ok ? T.reactionCopied : T.reactionCopyFail;
    btn.classList.toggle('is-done', ok);
    window.setTimeout(() => {
      btn.textContent = T.reactionCopy;
      btn.classList.remove('is-done');
    }, 1800);
  };

  const makeReaction = (text, host) => {
    const wrap = el('p', 'msm-card__bio msm-reaction');
    wrap.appendChild(el('span', 'msm-offscreen', text));
    const m = REACTION_RE.exec((text || '').trim());
    const pairs = m ? [['login:', m[1]], ['password:', m[2]]] : [['', text]];
    const win = el('span', 'msm-reaction__win');
    win.setAttribute('aria-hidden', 'true');
    const bar = el('span', 'msm-reaction__bar');
    for (let i = 0; i < 3; i += 1) bar.appendChild(el('i', ''));
    bar.appendChild(el('span', 'msm-reaction__wintitle', T.reactionWin));
    win.appendChild(bar);
    const prog = el('span', 'msm-reaction__prog');
    const plabel = el('span', 'msm-reaction__plabel');
    plabel.appendChild(el('span', 'msm-reaction__pmax', m ? T.reactionFound : T.reactionDone));
    const pnow = el('span', 'msm-reaction__pnow', T.reactionHack);
    pnow.dataset.found = m ? T.reactionFound : T.reactionDone;
    plabel.appendChild(pnow);
    prog.appendChild(plabel);
    const track = el('span', 'msm-reaction__track');
    track.appendChild(el('span', 'msm-reaction__fill'));
    prog.appendChild(track);
    win.appendChild(prog);
    const lines = el('span', 'msm-reaction__lines');
    lines.setAttribute('aria-hidden', 'true');
    pairs.forEach((pair) => {
      const line = el('span', 'msm-reaction__line');
      if (pair[0]) line.appendChild(el('span', 'msm-reaction__k', pair[0] + ' '));
      const val = el('span', 'msm-reaction__v');
      val.dataset.text = pair[1];
      line.appendChild(val);
      lines.appendChild(line);
    });
    win.appendChild(lines);
    const foot = el('span', 'msm-reaction__foot');
    foot.appendChild(el('span', 'msm-reaction__tag', T.reactionTag));
    const copy = el('button', 'msm-reaction__copy', T.reactionCopy);
    copy.type = 'button';
    copy.addEventListener('click', (e) => { e.stopPropagation(); copyReaction(copy, text); });
    foot.appendChild(copy);
    win.appendChild(foot);
    wrap.appendChild(win);
    const stamp = el('span', 'msm-reaction__stamp', T.reactionStamp);
    stamp.setAttribute('aria-hidden', 'true');
    (host || wrap).appendChild(stamp);
    return wrap;
  };

  const playReaction = (wrap) => {
    const vals = Array.prototype.slice.call(wrap.querySelectorAll('.msm-reaction__v'));
    const fill = wrap.querySelector('.msm-reaction__fill');
    const plabel = wrap.querySelector('.msm-reaction__pnow');
    const found = () => { if (plabel) plabel.textContent = plabel.dataset.found || ''; };
    const stamp = () => {
      const card = wrap.closest('.msm-card');
      if (card) card.classList.add('is-stamped');
    };
    const finish = (caret) => {
      if (caret && caret.parentNode) caret.remove();
      vals.forEach((v) => { v.textContent = v.dataset.text || ''; });
      if (fill) fill.style.width = '100%';
      found();
      wrap.classList.add('is-selecting', 'is-served');
      stamp();
    };
    if (!vals.length) return;
    if (prefersReducedMotion()) { finish(null); return; }
    const caret = el('span', 'msm-reaction__caret');
    let li = 0;
    let ci = 0;
    const step = () => {
      if (!wrap.isConnected) { finish(caret); return; }
      const v = vals[li];
      const full = v.dataset.text || '';
      ci += 1;
      v.textContent = full.slice(0, ci);
      v.parentNode.appendChild(caret);
      if (ci < full.length) { window.setTimeout(step, 26 + Math.random() * 30); return; }
      li += 1;
      ci = 0;
      if (li < vals.length) { window.setTimeout(step, 260); return; }
      window.setTimeout(() => {
        caret.remove();
        wrap.classList.add('is-selecting');
        window.setTimeout(() => { if (wrap.isConnected) { wrap.classList.add('is-served'); stamp(); play('result'); } }, 560);
      }, 240);
    };
    window.requestAnimationFrame(() => {
      if (!wrap.isConnected) { finish(null); return; }
      if (fill) fill.style.width = '100%';
      window.setTimeout(found, 1100);
      window.setTimeout(() => {
        if (!wrap.isConnected) { finish(caret); return; }
        step();
      }, 1500);
    });
  };

  const renderCard = (tr, opts) => {
    opts = opts || {};
    const shared = !!opts.shared;
    if (!opts.settled && !msmChainAt) msmChainAt = Date.now();
    const card = el('article', 'msm-card');
    const hitFx = el('span', 'msm-card__hitfx');
    hitFx.setAttribute('aria-hidden', 'true');
    card.appendChild(hitFx);
    card.tabIndex = -1;

    card.classList.add('is-entering');

    if (!opts.still) {
      const sweep = el('div', 'liq-sweep');
      sweep.setAttribute('aria-hidden', 'true');
      card.insertBefore(sweep, card.firstChild);

      let sweepT = 0;
      const sweepKill = () => {
        window.clearTimeout(sweepT);
        if (sweep.isConnected) sweep.remove();
      };
      sweepT = window.setTimeout(sweepKill, 2000);
      sweep.addEventListener('animationend', sweepKill, { once: true });
    }

    if (opts.still) card.classList.add('is-still');
    let artBox = null;

    const main = el('div', 'msm-card__main');

    const float = el('div', 'msm-card__float');
    if (tr.art) {

      artBox = el('div', 'msm-card__artbox msm-skeleton');
      const img = el('img', 'msm-card__art');
      img.addEventListener('error', function onerr() {
        img.removeEventListener('error', onerr); img.src = '/assets/art-placeholder.svg';
      });
      img.addEventListener('load', () => {
        img.classList.add('is-ready');
        artBox.classList.remove('msm-skeleton');
      });
      img.src = tr.art;
      img.alt = T.cardArtAlt;
      img.loading = 'lazy';
      img.decoding = 'async';
      artBox.appendChild(img);

      float.appendChild(makeArtFlip(artBox, tr));
      main.appendChild(float);
    }
    let bioNode = null;
    if (tr.bio && tr.reaction) {
      const bio = makeReaction(tr.bio, float);

      bioNode = bio;
      window.setTimeout(() => { playReaction(bio); }, 520);
    } else if (tr.bio) {
      const bio = el('p', 'msm-card__bio', tr.bio);

      bioNode = bio;
    }

    dockEnsureTrack(tr, opts);

    const settled = !!opts.settled;



    const likeOnly = !!opts.likeOnly;
    let stage = null;
    let hitFlank = null;
    let missFlank = null;
    if (!settled || likeOnly) {
      stage = el('div', 'msm-stage');


      const makeFlank = (btn, flankCls) => {
        const flank = el('div', 'msm-stage__flank ' + flankCls);
        flank.appendChild(btn);
        return flank;
      };
      const hitBtn = el('button', 'msm-verdict msm-verdict-hit');
      const missBtn = el('button', 'msm-verdict msm-verdict-miss');
      hitBtn.type = 'button';
      missBtn.type = 'button';

      hitBtn.setAttribute('aria-label', T.verdictHit);
      missBtn.setAttribute('aria-label', T.verdictMiss);
      hitBtn.innerHTML = SVG_VERDICT_HIT;
      missBtn.innerHTML = SVG_VERDICT_MISS;






      const spawnSparks = (btn, n) => {
        for (let i = 0; i < n; i += 1) {
          const s = document.createElement('span');
          s.className = 'msm-verdict__spark';
          s.setAttribute('aria-hidden', 'true');
          s.style.setProperty('--a', Math.round((360 / n) * i + (Math.random() * 24 - 12)) + 'deg');
          s.style.setProperty('--d', (34 + Math.random() * 12).toFixed(1) + 'px');
          s.style.setProperty('--s', (i % 2 ? 5 : 7) + 'px');
          s.style.setProperty('--i', (i * 9) + 'ms');
          btn.appendChild(s);
          const kill = () => { if (s.parentNode) s.parentNode.removeChild(s); };
          s.addEventListener('animationend', kill);
          window.setTimeout(kill, 1200);
        }
      };
      const replay = (node, cls) => {
        node.classList.remove(cls);
        void node.offsetWidth;
        node.classList.add(cls);
      };

      hitBtn.addEventListener('click', () => {
        if (state.verdictBusy) return;
        play('tap');
        msmVerdicts += 1;
        msmTrackEssential('verdict_hit', Object.assign({
          chain_pos: state.rejected.length,
          time_to_verdict_ms: msmChainAt ? Date.now() - msmChainAt : 0,
        }, verdictLinkProps(tr)));




        dockPromoteVideo(tr.videoId, tr);
        historyPush(tr);
        card.dataset.accepted = 'true';
        stage.dataset.accepted = 'true';
        state.accepted = tr.videoId;
        state.missStreak = 0;
        hitBtn.disabled = true;
        missBtn.disabled = true;
        hitBtn.classList.add('is-accepted');
        if (missFlank) missFlank.classList.add('is-gone');
        card.classList.add('is-hit-saved');
        if (!prefersReducedMotion()) {
          replay(hitBtn, 'is-pop');
          spawnSparks(hitBtn, 8);
          replay(hitFx, 'is-on');


          window.setTimeout(() => hitFlank.classList.add('is-gone'), 700);
        } else {
          hitFlank.classList.add('is-gone');
        }
      });

      const verdictsDone = !!(state.accepted && state.accepted === tr.videoId);
      if (verdictsDone) {
        card.dataset.accepted = 'true';
        stage.dataset.accepted = 'true';
        hitBtn.disabled = true;
        missBtn.disabled = true;
        hitBtn.classList.add('is-accepted');
      }

      missBtn.addEventListener('click', () => {
        if (state.verdictBusy) return;
        state.verdictBusy = true;
        play('miss');
        msmVerdicts += 1;
        msmTrackEssential('verdict_miss', Object.assign({
          chain_pos: state.rejected.length,
          time_to_verdict_ms: msmChainAt ? Date.now() - msmChainAt : 0,
        }, verdictLinkProps(tr)));
        hitBtn.disabled = true;
        missBtn.disabled = true;
        if (state.currentVideoId && !state.rejected.includes(state.currentVideoId)) {
          state.rejected.push(state.currentVideoId);
        }
        if (tr.artist && !state.rejectedArtists.includes(tr.artist)) {
          state.rejectedArtists.push(tr.artist);
        }
        if (tr.title && !state.rejectedTitles.includes(tr.title)) {
          state.rejectedTitles.push(tr.title);
        }
        state.missStreak += 1;





        const q = state.lastQuery || (tr.artist + ' ' + tr.title).trim();
        const mySeq = state.seq;
        const myEpoch = state.renderEpoch;
        const proceed = () => {
          state.verdictBusy = false;




          if (state.seq !== mySeq || state.renderEpoch !== myEpoch) {
            dockRejectVideo(tr.videoId);
            return;
          }
          dockRejectVideo(tr.videoId);
          if (missFlank) missFlank.classList.add('is-gone');




          if (state.dicePrompt && state.diceMisses < DICE_MISS_MAX) {
            state.diceAfterMiss = true;
            doSearch(q, { input: 'dice', dice: state.dicePrompt, exclude: diceShown() }, true);
            return;
          }
          doSearch(q, {
            context: state.context,
            exclude: state.rejected.slice(),
            excludedArtist: state.rejectedArtists.slice(),
            excludedTitle: state.rejectedTitles.slice(),
            restartStreak: state.missStreak,
            refine: 1,
          }, true);
        };
        if (prefersReducedMotion()) { proceed(); return; }




        replay(missBtn, 'is-break');
        hitFlank.classList.add('is-exit-left');
        hitFlank.classList.add('is-gone');
        crumbleCard(card, missBtn);
        card.classList.add('is-drop');
        card.classList.add('is-crumble');
        window.setTimeout(proceed, 380);
      });

      hitFlank = makeFlank(hitBtn, 'msm-stage__flank_hit');
      stage.appendChild(hitFlank);

      if (!likeOnly) missFlank = makeFlank(missBtn, 'msm-stage__flank_miss');
      if (verdictsDone) {
        hitFlank.classList.add('is-gone');
        if (missFlank) missFlank.classList.add('is-gone');
      }
    }

    if (!shared || settled) card.appendChild(buildShareBtn(tr, card));

    card.appendChild(buildServiceLinks(tr, { withShare: !shared || settled }));
    const factBody = el('div', 'msm-card__fact is-collapsed');

    factBody.id = 'msm-fact-' + String(tr.videoId || '').replace(/[^A-Za-z0-9_-]/g, '') + '-' + (++factBodySeq);

    const factHead = el('button', 'msm-card__fact-title');
    factHead.type = 'button';
    factHead.setAttribute('aria-expanded', 'false');
    factHead.setAttribute('aria-controls', factBody.id);
    const factLamp = el('span', 'msm-card__fact-lamp');
    factLamp.setAttribute('aria-hidden', 'true');
    factLamp.innerHTML = '<svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true" focusable="false"><path d="M10 2.6a4.8 4.8 0 0 0-2.9 8.6c.5.4.8 1 .9 1.6h4c.1-.6.4-1.2.9-1.6A4.8 4.8 0 0 0 10 2.6z" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/><path d="M8.4 14.6h3.2M8.9 16.4h2.2" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>';
    const factHeadText = el('span', 'msm-card__fact-title-text', T.factTitle);
    const factChevron = el('span', 'msm-card__fact-chevron');
    factChevron.setAttribute('aria-hidden', 'true');
    factHead.appendChild(factLamp);
    factHead.appendChild(factHeadText);
    factHead.appendChild(factChevron);
    const factText = el('span', 'msm-card__fact-text');
    factBody.appendChild(factHead);
    factBody.appendChild(factText);

    let factLoaded = false;

    let factTypeTimer = null;
    const stopFactTyping = () => {
      if (factTypeTimer) { window.clearInterval(factTypeTimer); factTypeTimer = null; }
    };
    const factBarsRemove = () => {
      factBody.querySelectorAll('.msm-card__fact-bar').forEach((b) => b.remove());
    };

    const showFactSkeleton = () => {
      stopFactTyping();
      factErrorClear();
      factText.textContent = '';
      factBarsRemove();
      factBody.classList.remove('is-error');
      factBody.classList.add('is-loading');
      for (let i = 0; i < 3; i += 1) factBody.appendChild(el('span', 'msm-skeleton msm-card__fact-bar'));
      if (!factBody.isConnected) card.appendChild(factBody);
    };

    let factErrTimer = null;
    const factErrorClear = () => {
      if (factErrTimer) { window.clearTimeout(factErrTimer); factErrTimer = null; }
      factBody.classList.remove('is-error');
    };
    const showFactError = (text) => {
      stopFactTyping();
      factErrorClear();
      factBarsRemove();
      factBody.classList.remove('is-loading');
      factBody.classList.remove('is-collapsed');
      factBody.classList.add('is-open');
      factHead.setAttribute('aria-expanded', 'true');
      factLoaded = false;
      if (!factBody.isConnected) card.appendChild(factBody);
      factText.textContent = text;
      factBody.classList.add('is-error');
      factErrTimer = window.setTimeout(() => {
        factErrTimer = null;
        if (!factBody.isConnected) return;
        factBody.classList.remove('is-error');
        factBody.remove();
      }, FACT_ERROR_MS);
    };
    const factShown = () => {
      factBody.classList.remove('is-loading');
    };
    const showFactInstant = (text) => {

      stopFactTyping();
      factBarsRemove();
      if (!factBody.isConnected) card.appendChild(factBody);
      factText.textContent = text;
      factLoaded = true;
      factShown();
    };
    const showFactTyped = (text) => {

      stopFactTyping();
      factBarsRemove();
      if (!factBody.isConnected) card.appendChild(factBody);
      factLoaded = true;
      if (prefersReducedMotion()) { factText.textContent = text; factShown(); return; }
      let pos = 0;
      factTypeTimer = window.setInterval(() => {
        if (!factBody.isConnected) { stopFactTyping(); return; }
        if (prefersReducedMotion()) {
          stopFactTyping();
          factText.textContent = text;
          factShown();
          return;
        }
        pos += 1;
        factText.textContent = text.slice(0, pos);
        if (pos >= text.length) { stopFactTyping(); factShown(); }
      }, FACT_TYPE_MS);
    };

    const loadFact = () => {
      const factCached = factCacheGet(tr.videoId);
      if (factCached) {
        state.lastFact = { videoId: tr.videoId, text: factCached };
        showFactTyped(factCached);
        return;
      }
      showFactSkeleton();

      const factCtrl = new AbortController();
      const factKiller = window.setTimeout(() => {
        try { factCtrl.abort(); } catch (e) {  }
      }, FACT_TIMEOUT_MS);
      const factQ = tr.reaction ? (tr.artist + ' ' + tr.title) : (state.lastQuery || (tr.artist + ' ' + tr.title));
      fetch('/api/fact?q=' + encodeURIComponent(factQ) +
            '&video_id=' + encodeURIComponent(tr.videoId) + '&lang=' + lang,
            { signal: factCtrl.signal })
        .then(r => r.json().then(j => ({ ok: r.ok, j })))
        .catch(() => ({ ok: false, j: {} }))
        .then(({ ok, j }) => {
          window.clearTimeout(factKiller);
          if (!state.currentVideoId || state.currentVideoId !== tr.videoId) return;
          if (ok && j.fact) {
            factCachePut(tr.videoId, j.fact);
            state.lastFact = { videoId: tr.videoId, text: j.fact };
            if (!card.isConnected) {

              rerenderResults();
              return;
            }
            showFactTyped(j.fact);
          } else {

            const detail = pickStr(j && j.detail);
            showFactError(detail.length > 120
              ? detail.slice(0, 119).trim() + '…'
              : (detail || T.factError));
          }
        });
    };

    factHead.addEventListener('click', () => {
      if (factBody.classList.contains('is-open')) {

        play('tap');
        factBody.classList.remove('is-open');
        factBody.classList.add('is-collapsed');
        factHead.setAttribute('aria-expanded', 'false');
        return;
      }
      play('tap');
      factBody.classList.remove('is-collapsed');
      factBody.classList.add('is-open');
      factHead.setAttribute('aria-expanded', 'true');
      if (!factLoaded) loadFact();
    });

    {

      const layRow = el('div', 'msm-card__layrow');
      if (float) layRow.appendChild(float);
      const layMeta = el('div', 'msm-card__laymeta');

      layMeta.appendChild(el('h2', 'msm-card__title msm-card__laytitle', stripArtistPrefix(tr.artist, tr.title)));
      if (tr.artist) layMeta.appendChild(el('div', 'msm-card__layrow-a', tr.artist));
      if (tr.album) layMeta.appendChild(el('div', 'msm-card__layrow-p', tr.album));
      if (tr.duration) layMeta.appendChild(el('div', 'msm-card__layrow-d', tr.duration));
      layRow.appendChild(layMeta);
      main.appendChild(layRow);
      main.classList.add('msm-card__main_layb');
      card.classList.add('msm-card_layb');
    }
    card.appendChild(main);
    if (bioNode) card.appendChild(bioNode);
    card.appendChild(factBody);

    if (state.lastFact && state.lastFact.videoId === tr.videoId && state.lastFact.text) {
      showFactInstant(state.lastFact.text);
    }

    if (stage) {
      stage.appendChild(card);
      if (missFlank) stage.appendChild(missFlank);
      els.results.appendChild(stage);
    } else if (settled) {

      const zone = el('div', 'msm-cardzone');

      const swipeWrap = el('div', 'msm-cardswipe');
      swipeWrap.appendChild(card);
      zone.appendChild(swipeWrap);
      els.results.appendChild(zone);

      ['msm-navghost-0', 'msm-navghost-1'].forEach((id) => {
        const g = document.getElementById(id);
        if (g) g.remove();
      });

      if (queueEnterDir && !prefersReducedMotion()) {
        const d = queueEnterDir;
        queueEnterDir = 0;
        swipeWrap.animate(
          [
            { transform: 'translateX(' + (d * 72) + 'px)', opacity: 0 },
            { transform: 'none', opacity: 1 }
          ],
          { duration: 340, easing: 'cubic-bezier(0.32, 0.72, 0, 1)', fill: 'backwards' }
        );
        window.setTimeout(() => { queueSwipeBusy = false; }, 380);
      } else if (queueSwipeBusy) {
        queueSwipeBusy = false;
      }
      window.setTimeout(() => { queueSwipeBusy = false; }, 900);
    } else {
      els.results.appendChild(card);
    }

    void card.offsetWidth;
    card.classList.remove('is-entering');

    if (opts.flipFrom && artBox) flipMorphArt(opts.flipFrom, artBox, tr.art);

    try { if (els.page) els.page.scrollTop = 0; else window.scrollTo(0, 0); } catch (e) {  }

    attachLyrics(tr, card, dockAudioFor(tr.videoId), bioNode || factBody);
    renderNewSearchBar();

    tryQueueAutoplay();
    return card;
  };

  const SVG_PICK_CHEVRON = '<svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" focusable="false">' +
    '<path d="M9 6l6 6-6 6" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  const renderPicks = (picks) => {
    const wrap = el('div', 'msm-picks');
    picks.forEach((p) => {
      const btn = el('button', 'msm-pick');
      btn.type = 'button';
      const title = el('div', 'msm-pick__title', p.title);
      const meta = p.channel ? el('div', 'msm-pick__meta', p.channel) : null;

      if (p.art) {

        const artBox = el('span', 'msm-pick__artbox msm-skeleton');
        const img = el('img', 'msm-pick__art');
        img.alt = '';
        img.loading = 'lazy';
        img.decoding = 'async';
        const sk1 = el('span', 'msm-skeleton msm-pick__sk msm-pick__sk_title');
        const sk2 = el('span', 'msm-skeleton msm-pick__sk msm-pick__sk_meta');
        title.hidden = true;
        if (meta) meta.hidden = true;
        const reveal = () => {
          artBox.classList.remove('msm-skeleton');
          sk1.remove();
          sk2.remove();
          title.hidden = false;
          if (meta) meta.hidden = false;
        };
        const revealTimer = setTimeout(reveal, 2400);
        img.addEventListener('load', () => { clearTimeout(revealTimer); img.classList.add('is-ready'); reveal(); }, { once: true });
        img.addEventListener('error', () => { clearTimeout(revealTimer); artBox.remove(); reveal(); }, { once: true });
        artBox.appendChild(img);
        btn.appendChild(artBox);
        btn.appendChild(sk1);
        btn.appendChild(sk2);
        img.src = p.art;
      }
      btn.appendChild(title);
      if (meta) btn.appendChild(meta);
      const chev = el('span', 'msm-pick__chev');
      chev.setAttribute('aria-hidden', 'true');
      chev.innerHTML = SVG_PICK_CHEVRON;
      btn.appendChild(chev);
      btn.addEventListener('click', () => {
        play('tap');
        if (p.videoId) { resolvePick(p); return; }
        state.lastRef = null;
        state.rejected = [];
        state.rejectedArtists = [];
        state.rejectedTitles = [];
        state.missStreak = 0;
        state.context = '';
        doSearch((p.title + ' ' + p.channel).trim(), {});
      });
      wrap.appendChild(btn);
    });
    els.results.appendChild(wrap);
    const first = wrap.querySelector('.msm-pick');
    if (first) first.focus();
  };

  const renderCardSkeleton = () => {

    const sk = el('div', 'msm-card is-skeleton');
    sk.setAttribute('aria-busy', 'true');
    const float = el('div', 'msm-card__float');
    const art = el('div', 'msm-card__artbox msm-skeleton');
    float.appendChild(art);

    sk.classList.add('msm-card_layb');
    const layRow = el('div', 'msm-card__layrow');
    layRow.appendChild(float);
    const layMeta = el('div', 'msm-card__laymeta');
    layMeta.appendChild(el('span', 'msm-skeleton msm-card__sk msm-card__sk_title'));
    layMeta.appendChild(el('span', 'msm-skeleton msm-card__sk msm-card__sk_artist'));
    layMeta.appendChild(el('span', 'msm-skeleton msm-card__sk msm-card__sk_facts'));

    const skStatusB = el('span', 'msm-card__sk-status', T.loadingTrack);
    skStatusB.setAttribute('data-w18', 'ctor4');
    layMeta.appendChild(skStatusB);
    layRow.appendChild(layMeta);
    sk.appendChild(layRow);

    const lyr = el('div', 'msm-card__lyrics msm-card__sk_lyrics');
    for (let i = 0; i < 5; i += 1) lyr.appendChild(el('span', 'msm-card__sk_lyr'));
    sk.appendChild(lyr);

    sk.appendChild(el('span', 'msm-skeleton msm-card__sk msm-card__sk_bio'));
    sk.appendChild(el('div', 'msm-skeleton msm-card__sk msm-card__sk_fact'));
    return sk;
  };

  const pinSkeletonRow = (sk) => {
    const res = sk.parentNode;
    if (!res) return;
    window.requestAnimationFrame(() => {
      if (!sk.isConnected || sk.parentNode !== res) return;
      let animY = 0;
      try {
        const tf = getComputedStyle(sk).transform;
        if (tf && tf !== 'none') animY = new DOMMatrixReadOnly(tf).m42 || 0;
      } catch (e) {  }
      const top = sk.getBoundingClientRect().top - animY;
      const want = res.getBoundingClientRect().top
        + (parseFloat(getComputedStyle(res).paddingTop) || 0)
        + (parseFloat(getComputedStyle(res).rowGap) || 0)
        + (parseFloat(getComputedStyle(sk).marginTop) || 0);
      const shift = top - want;
      if (shift > 0.5) {
        const pad = el('div', 'msm-sk-pad');
        pad.setAttribute('aria-hidden', 'true');
        pad.style.height = Math.ceil(shift * 2) + 'px';
        res.appendChild(pad);
      }
    });
  };

  const resolvePick = (pick) => {
    const mySeq = state.seq;
    const msmT0 = Date.now();
    const ctrl = new AbortController();
    state.ctrl = ctrl;
    let timedOut = false;
    const killer = window.setTimeout(() => {
      timedOut = true;
      try { ctrl.abort(); } catch (e) {  }
    }, RESOLVE_TIMEOUT_MS);


    splashStop();
    clearResults();
    const sk = renderCardSkeleton();
    els.results.appendChild(sk);

    els.results.querySelectorAll('.msm-card__sk-status').forEach((s) => { s.textContent = T.checkingPick; });
    statusClear();
    stopStatusCycle();

    setHeroState('results');
    pinSkeletonRow(sk);

    if (pick.videoId) warmTrackAudio(pick.videoId);

    fetch('/api/resolve', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      signal: ctrl.signal,
      body: JSON.stringify({ video_id: pick.videoId, q: state.lastQuery, lang: lang }),
    })
      .then(async (resp) => {
        let j = null;
        let xc = '';
        try { xc = resp.headers.get('X-Cache') || ''; } catch (e) { xc = ''; }
        try { j = await resp.json(); } catch (e) { j = null; }
        return { ok: resp.ok, status: resp.status, j: j, xc: xc };
      })
      .catch(() => null)
      .then((res) => {
        window.clearTimeout(killer);
        if (state.ctrl === ctrl) state.ctrl = null;
        if (!res || ctrl.signal.aborted || state.seq !== mySeq) {

          if (timedOut && state.seq === mySeq) {
            stopStatusCycle();
            setHeroState('results');
            toast(T.pickTimeout);
            clearResults();
            if (state.lastResponse) applyResponse(state.lastResponse, { silent: true });
            else renderAlert(T.alertUnavailable);
          }
          return;
        }
        stopStatusCycle();

        if (res.ok && res.j && res.j.card) {
          state.lastResponse = res.j;
          fbForget();
          state.sharedView = false;
          state.settledView = false;
          state.likeOnlyView = false;
          applyResponse(res.j, { still: true });
          msmTrack('resolve_open', {
            entry: 'pick',
            cache_hit: res.xc === 'hit',
            took_ms: Date.now() - msmT0,
          });
          return;
        }
        if (res.status === 429) {

          showRateLimited(pickNum(res.j && res.j.retry_after, res.j && res.j.retryAfter, res.j && res.j.retry));
          return;
        }

        toast(pickStr(res.j && res.j.detail) || T.alertUnavailable);
        clearResults();
        if (state.lastResponse) applyResponse(state.lastResponse, { silent: true });
        else renderAlert(T.alertUnavailable);
      });
  };

  const renderGoneBlock = (meta, videoId, q, headline) => {
    clearResults();
    stopStatusCycle();
    state.lastResponse = null;
    setHeroState('idle');
    const artist = pickStr(meta && meta.artist) || '';
    const title = pickStr(meta && meta.title) || '';
    const was = ((artist ? artist + ' - ' : '') + (title || '')).trim();
    const retry = (artist + ' ' + title).trim();
    const box = el('div', 'msm-gone');
    const art = pickStr(meta && meta.artwork_url) || '';
    if (art) {
      const img = el('img', 'msm-gone__art');
      img.src = art;
      img.alt = '';
      img.setAttribute('aria-hidden', 'true');
      img.addEventListener('error', () => { img.remove(); });
      box.appendChild(img);
    }
    const body = el('div', 'msm-gone__body');


    body.appendChild(el('p', 'msm-gone__title', headline || T.goneTitle));
    if (was) {
      body.appendChild(el('p', 'msm-gone__was', T.goneWas(was)));
    } else {
      body.appendChild(el('p', 'msm-gone__hint', T.goneHint));
    }
    if (was) {
      const btn = el('button', 'msm-gone__btn');
      btn.type = 'button';
      btn.appendChild(el('span', 'msm-gone__btnlabel', T.goneSearchAgain));
      btn.addEventListener('click', () => {
        els.input.value = retry;
        resetSession();
        doSearch(retry, { input: 'manual', exclude: [videoId] });
      });
      body.appendChild(btn);
    }
    box.appendChild(body);



    heroGoneClear();
    els.form.insertAdjacentElement('afterend', box);
    ghostStop();
    if (was) {
      if (retry) els.input.value = retry;
    } else if (q) {
      els.input.value = q;
      els.input.focus();
      try { els.input.select(); } catch (e) {  }
    } else {
      els.input.focus();
      ghostMaybeStart();
    }
  };

  const deepLinkGone = (videoId, q, mySeq, metaJ, headline) => {
    if (metaJ !== undefined) {
      if (state.seq !== mySeq) return;
      renderGoneBlock(metaJ, videoId, q, headline);
      return;
    }
    fetch('/api/meta/' + encodeURIComponent(videoId), {
      headers: { Accept: 'application/json' },
    })
      .then(async (resp) => {
        let j = null;
        try { j = await resp.json(); } catch (e) { j = null; }
        return { ok: resp.ok, j: j };
      })
      .catch(() => null)
      .then((res) => {
        if (state.seq !== mySeq) return;
        renderGoneBlock(res && res.ok ? res.j : null, videoId, q, headline);
      });
  };

  const deepLinkFail = (q, msg) => {
    clearResults();
    stopStatusCycle();
    state.lastResponse = null;

    setHeroState('idle');
    if (msg) renderAlert(msg);
    if (q) {
      els.input.value = q;
      ghostStop();
      els.input.focus();
      try { els.input.select(); } catch (e) {  }
    } else {
      ghostMaybeStart();
    }
  };

  const deepLinkResolve = (videoId, q, opts) => {




    const linkUrl = absUrl(pickStr(opts && opts.url));
    const fieldQ = linkUrl ? pickStr(opts && opts.fieldQuery) : q;
    state.lastQuery = q;
    state.lastRef = null;
    state.context = '';
    state.rejected = [];
    state.rejectedArtists = [];
    state.rejectedTitles = [];
    state.missStreak = 0;
    state.accepted = '';
    const mySeq = state.seq;
    const msmT0 = Date.now();
    const ctrl = new AbortController();
    state.ctrl = ctrl;
    let timedOut = false;
    const killer = window.setTimeout(() => {
      timedOut = true;
      try { ctrl.abort(); } catch (e) {  }
    }, RESOLVE_TIMEOUT_MS);


    splashStop();
    clearResults();
    const sk = renderCardSkeleton();
    els.results.appendChild(sk);

    els.results.querySelectorAll('.msm-card__sk-status').forEach((s) => { s.textContent = T.loadingTrack; });
    statusClear();
    stopStatusCycle();

    setHeroState('results');
    pinSkeletonRow(sk);
    ghostStop();


    if (videoId) warmTrackAudio(videoId);
    fetch('/api/resolve', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      signal: ctrl.signal,
      body: JSON.stringify(linkUrl
        ? { url: linkUrl, q: q, lang: lang }
        : { video_id: videoId, q: q, lang: lang }),
    })
      .then(async (resp) => {
        let j = null;
        let xc = '';
        try { xc = resp.headers.get('X-Cache') || ''; } catch (e) { xc = ''; }
        try { j = await resp.json(); } catch (e) { j = null; }
        return { ok: resp.ok, status: resp.status, j: j, xc: xc };
      })
      .catch(() => null)
      .then((res) => {
        window.clearTimeout(killer);
        if (state.ctrl === ctrl) state.ctrl = null;
        if (!res || ctrl.signal.aborted || state.seq !== mySeq) {

          if (timedOut && state.seq === mySeq) deepLinkFail(fieldQ, T.pickTimeout);
          return;
        }
        if (res.ok && res.j && res.j.card) {
          state.lastResponse = res.j;
          fbForget();
          state.sharedView = !(opts && opts.own);
          state.settledView = !!(opts && opts.settled);


          state.likeOnlyView = !!(opts && opts.entry === 'link');
          stopStatusCycle();

          applyResponse(res.j, { silent: true, shared: !(opts && opts.own), still: true, settled: !!(opts && opts.settled), likeOnly: state.likeOnlyView, autoplay: !!(opts && opts.autoplay), wasInQueue: opts && opts.wasInQueue });
          msmTrack('resolve_open', {
            entry: (opts && opts.entry) || 'shared',
            cache_hit: res.xc === 'hit',
            took_ms: Date.now() - msmT0,
          });


          if (linkUrl) msmTrack('link_open', { platform: linkPlatform(res.j.card) || 'other' });
          return;
        }

        if (res.status === 429) {
          const ra = pickNum(res.j && res.j.retry_after, res.j && res.j.retryAfter, res.j && res.j.retry);
          deepLinkFail(fieldQ, pickStr(res.j && res.j.detail)
            || (ra ? T.alertRateLimitWait(fmtWait(ra)) : T.alertRateLimit));
          return;
        }


        if (linkUrl) {
          deepLinkGone(videoId, fieldQ, mySeq, null, T.linkGoneTitle);
          return;
        }


        if (opts && opts.queue && res.status >= 500) {
          fetch('/api/meta/' + encodeURIComponent(videoId), { headers: { Accept: 'application/json' } })
            .then(async (resp) => {
              let j = null;
              try { j = await resp.json(); } catch (e) { j = null; }
              return j && (j.artist || j.title) ? j : null;
            })
            .catch(() => null)
            .then((j) => {
              if (searchBg) {
                const nm = j ? [pickStr(j.artist), pickStr(j.title)].filter(Boolean).join(' — ') : '';
                toast(nm ? nm + '. ' + T.queueTrackGone : T.queueTrackGone);
                dockEvictQueueRow(videoId);
                searchScreenRestore();
              } else {
                dockEvictQueueRow(videoId);
                deepLinkGone(videoId, q, mySeq, j || null);
              }
            });
          return;
        }
        deepLinkGone(videoId, q, mySeq);
      });
  };

  const resultBar = el('div', 'msm-resultbar');
  const renderFailed = () => {
    stopStatusCycle();
    splashStop();
    try { abortActiveRequests(); } catch (e) { }
    if (state.lastResponse) {
      setHeroState('results');
      renderAlert(T.alertUnavailable);
    } else {
      resetToIdle();
      toast(T.alertUnavailable);
    }
  };

  const renderNewSearchBar = () => {

    const tr = (state.lastResponse && kindOf(state.lastResponse) === 'ok')
      ? parseTrack(state.lastResponse) : null;
    const fromCard = tr ? ((tr.artist ? tr.artist + ' ' : '') + (tr.title || '')).trim() : '';
    const refOk = !!(state.lastRef && pickStr(state.lastRef.artist));
    similarTextBtn.hidden = !(refOk || fromCard);
    resultBar.appendChild(newSearchTextBtn);
    resultBar.appendChild(similarTextBtn);
    els.results.appendChild(resultBar);

    try { historyRelocate(true); } catch (e) {  }
  };

  const applyResponseCore = async (data, opts) => {
    opts = opts || {};

    if (data.__error) {
      splashStop();
      stopStatusCycle();
      killPreloaded();
      if (data.__error === 'rate') {

        showRateLimited(pickNum(data.retryAfter));
      } else {

        renderAlert(pickStr(data.detail) || T.alertUnavailable);
      }
      return;
    }

    const kind = kindOf(data);
    if (kind !== 'ok') killPreloaded();
    if (kind === 'ok') {
      const tr = parseTrack(data);

      if (!tr.title && state.lastQuery) tr.title = state.lastQuery;
      if (!tr.title) {
        splashStop();
        stopStatusCycle();
        renderAlert(T.alertEmpty);
        return;
      }
      state.currentVideoId = tr.videoId;
      const ref = data.reference;
      state.lastRef = (ref && typeof ref === 'object') ? ref : null;
      if (tr.videoId) {
        state.shown = [tr.videoId].concat(
          state.shown.filter((v) => v !== tr.videoId)).slice(0, SHOWN_MAX);
      }

      prefetchArt(tr.art);
      splashCrownWinner(tr);

      cardCachePut(data);

      const mySeq = state.seq;
      const myEpoch = state.renderEpoch;




      const wasInQueue = (opts && typeof opts.wasInQueue === 'boolean')
        ? opts.wasInQueue : dock.items.some((x) => x.v === tr.videoId);
      const goneFromQueue = () => {
        if (!wasInQueue || dock.items.some((x) => x.v === tr.videoId)) return false;
        if (state.seq === mySeq && state.renderEpoch === myEpoch) { splashStop(); stopStatusCycle(); }
        return true;
      };

      const reused = (preloader.videoId === tr.videoId && preloader.warm) || null;
      const warm = reused || preloadStream(tr.videoId, (audio) => {

        if (state.seq !== mySeq || state.renderEpoch !== myEpoch || goneFromQueue()) return;
        if (preloader.audio !== audio || preloader.videoId !== tr.videoId) return;
        if (!dockIsAudible()) startEarlyPlayback(audio);
      });
      if (!opts.restore) {

        const holdMin = (typeof opts.warmHoldMs === 'number' && opts.warmHoldMs >= 0)
          ? opts.warmHoldMs : PRELOAD_HOLD_MIN_MS;
        let warmDone = false;
        const done = warm.then(
          (v) => { warmDone = true; return v; },
          (v) => { warmDone = true; return v; }
        );
        let capT = 0;
        const cap = new Promise((res) => { capT = window.setTimeout(res, holdMin); });
        try { await Promise.race([done, cap]); } catch (e) {  }
        window.clearTimeout(capT);
        if (!warmDone) {

          let capT2 = 0;
          const cap2 = new Promise((res) => { capT2 = window.setTimeout(res, Math.max(0, PRELOAD_HOLD_MS - holdMin)); });
          try { await Promise.race([done, cap2]); } catch (e) {  }
          window.clearTimeout(capT2);
        }

        if (state.seq !== mySeq || state.renderEpoch !== myEpoch || goneFromQueue()) return;
      }

      if (splash.crownedAt) {
        const crownLeft = SPLASH_CROWN_HOLD_MS - (Date.now() - splash.crownedAt);
        if (crownLeft > 0) {
          await new Promise((res) => { window.setTimeout(res, crownLeft); });
        }

        if (state.seq !== mySeq || state.renderEpoch !== myEpoch || goneFromQueue()) return;
      }
      const flipFrom = prefersReducedMotion() ? null : splashYield();
      if (!flipFrom) {
        splashStop();
        stopStatusCycle();
      }
      const drawCard = () => {

        if (state.seq !== mySeq || state.renderEpoch !== myEpoch || goneFromQueue()) return;
        stopStatusCycle();
        clearResults();
        renderCard(tr, Object.assign({}, opts, { flipFrom: flipFrom }));
        if (!opts.silent) play('result');
      };
      if (opts.restore) {
        drawCard();
      } else {

        await new Promise((res) => { window.setTimeout(res, SPLASH_YIELD_HANDOFF_MS); });
        drawCard();
      }
      return;
    }

    splashStop();
    stopStatusCycle();
    state.currentVideoId = '';

    if (kind === 'clarify') {




      const q = pickStr(data.question) || '';
      const botGreeting = /^я бот поиска музыки/i.test(q) || /^i am a music search bot/i.test(q);
      renderAlert(botGreeting ? T.alertEmpty : (q || T.alertEmpty));
      if (state.lastQuery) {
        els.input.value = state.lastQuery;
        try { els.input.focus(); els.input.select(); } catch (e) { }
      }
      return;
    }
    if (kind === 'degraded') {

      renderAlert(T.alertDegraded);
      const picks = parsePicks(data);
      if (picks.length) renderPicks(picks);
      return;
    }
    if (kind === 'pick_list') {
      const picks = parsePicks(data);
      if (picks.length) { renderPicks(picks); return; }
      renderAlert(T.alertEmpty);
      return;
    }
    if (kind === 'empty') { renderAlert(T.alertEmpty); return; }
    if (kind === 'blocked') { renderAlert(T.alertBlocked); return; }
    renderAlert(T.alertUnavailable);
  };

  let applyResponse = async (data, opts) => {
    if (!(opts && opts.quiet)) els.results.classList.remove('is-rel10n');
    await applyResponseCore(data, opts);

    setHeroState('results');
    if (!data || data.__error !== 'rate') renderNewSearchBar();
  };
  const applyResponseRaw = applyResponse;
  applyResponse = async (...args) => {
    try { return await applyResponseRaw(...args); } catch (e) { renderFailed(); }
  };



  const SHOWN_MAX = 40;
  const MAX_EXCLUDE = 20;






  const similarOptions = (tr) => {




    const exclude = [];
    const push = (v) => { if (v && exclude.indexOf(v) < 0) exclude.push(v); };
    push(tr.videoId);
    state.shown.forEach(push);
    state.rejected.slice().reverse().forEach(push);
    const opts = { exclude: exclude.slice(0, MAX_EXCLUDE) };
    if (tr.artist) {
      opts.simRefArtist = tr.artist;
    }
    return opts;
  };

  const buildApiUrl = (path, q, opts) => {
    const p = new URLSearchParams();
    p.set('q', q);
    p.set('lang', lang);
    if (opts.context) p.set('context', opts.context);
    if (Array.isArray(opts.exclude) && opts.exclude.length) p.set('exclude', opts.exclude.join(','));
    if (Array.isArray(opts.excludedArtist) && opts.excludedArtist.length) p.set('excluded_artist', opts.excludedArtist.join('|'));
    if (Array.isArray(opts.excludedTitle) && opts.excludedTitle.length) p.set('excluded_title', opts.excludedTitle.join('|'));
    if (opts.restartStreak) p.set('restart_streak', String(opts.restartStreak));
    if (opts.refine) p.set('refine', '1');
    if (opts.simRefArtist) p.set('sim_ref_artist', opts.simRefArtist);
    if (opts.dice) p.set('dice', String(opts.dice));
    return path + '?' + p.toString();
  };

  const requestSearch = (q, opts) => new Promise((resolve) => {

    if (state.abortSearch) { try { state.abortSearch(); } catch (e) {  } }
    if (state.es) { try { state.es.close(); } catch (e) {  } state.es = null; }
    if (state.searchCtrl) { try { state.searchCtrl.abort(); } catch (e) {  } state.searchCtrl = null; }
    if (state.ctrl) { try { state.ctrl.abort(); } catch (e) {  } state.ctrl = null; }
    const mySeq = ++state.seq;
    const deadline = Date.now() + API_TIMEOUT_MS;

    let done = false;
    let es = null;
    let killer = null;
    let ctrl = null;
    let timedOut = false;

    const finish = (value) => {
      if (done) return;
      done = true;
      if (killer) { window.clearTimeout(killer); killer = null; }
      if (es) { try { es.close(); } catch (e) {  } if (state.es === es) state.es = null; }
      if (state.abortSearch === abortSelf) state.abortSearch = null;
      if (state.searchCtrl === ctrl) state.searchCtrl = null;
      resolve(mySeq === state.seq ? value : null);
    };
    const abortSelf = () => finish(null);
    state.abortSearch = abortSelf;

    const fallbackFetch = (url, powValue) => {
      const left = deadline - Date.now();
      if (left <= 0) { finish({ __error: 'server' }); return; }

      const reqHeaders = { Accept: 'application/json' };
      if (powValue) reqHeaders['X-Msm-Pow'] = powValue;
      if (!state.statusTimer) startStatusCycle();
      ctrl = new AbortController();
      state.searchCtrl = ctrl;
      const to = window.setTimeout(() => { timedOut = true; try { ctrl.abort(); } catch (e) { } }, left);
      fetch(url, { signal: ctrl.signal, headers: reqHeaders })
        .then(async (resp) => {
          window.clearTimeout(to);
          if (done) return;
          if (resp.status === 429) {
            let j = null;
            let retryAfter = null;
            let detail = '';
            try {
              j = await resp.json();
              retryAfter = pickNum(j.retry_after, j.retryAfter, j.retry);
              detail = pickStr(j.detail, j.message);
            } catch (e) {  }
            const ch = j && typeof j.pow === 'object' && j.pow ? j.pow : null;
            if (!powValue && ch) {
              const nonce = await msmSolvePow(ch);
              if (!done && nonce !== null) {
                fallbackFetch(url, pickStr(ch.salt) + ':' + nonce);
                return;
              }
            }
            finish({ __error: 'rate', retryAfter, detail });
            return;
          }
          if (!resp.ok) {
            let detail = '';
            try {
              const j = await resp.json();
              detail = pickStr(j.detail, j.message);
            } catch (e) {  }
            finish({ __error: 'server', detail });
            return;
          }
          let data = null;
          try { data = await resp.json(); } catch (e) { finish({ __error: 'server' }); return; }
          if (!data || typeof data !== 'object') { finish({ __error: 'server' }); return; }
          finish(data);
        })
        .catch((err) => {
          window.clearTimeout(to);
          if (done) return;
          if (err && err.name === 'AbortError') { finish(timedOut ? { __error: 'server' } : null); return; }
          finish({ __error: 'server' });
        });
    };

    if (typeof EventSource === 'function') {
      try {
        es = new EventSource(buildApiUrl('/api/search/stream', q, opts));
        state.es = es;
      } catch (e) { es = null; }
    }
    if (!es) { fallbackFetch(buildApiUrl('/api/search', q, opts)); return; }

    killer = window.setTimeout(() => finish({ __error: 'server' }), API_TIMEOUT_MS);
    es.onmessage = (ev) => {
      if (done) return;
      let msg = null;
      try { msg = JSON.parse(ev.data); } catch (e) { return; }
      if (!msg || typeof msg !== 'object') return;
      if (msg.type === 'stage' && typeof msg.text === 'string') {
        if (mySeq === state.seq) pushStage(String(msg.text));
      } else if (msg.type === 'track' && typeof msg.video_id === 'string') {

        if (mySeq === state.seq) warmTrackAudio(String(msg.video_id));
      } else if (msg.type === 'result') {
        finish(msg);
      } else if (msg.type === 'error') {

        const ra = pickNum(msg.retry_after, msg.retryAfter, msg.retry);
        const code = String(msg.code || msg.error || '');
        if (ra !== null || Number(msg.status) === 429 || /rate[-_ ]?limit/i.test(code)) {
          finish({ __error: 'rate', retryAfter: ra, detail: pickStr(msg.detail, msg.message) });
          return;
        }

        finish({ __error: 'server', detail: pickStr(msg.detail, msg.message) });
      }
    };
    es.onerror = () => {
      if (done) return;
      msmTrack('error_client', { code: 'sse_broken', stage: 'search_stream' });
      try { es.close(); } catch (e) {  }
      if (state.es === es) state.es = null;
      es = null;
      if (killer) { window.clearTimeout(killer); killer = null; }
      fallbackFetch(buildApiUrl('/api/search', q, opts));
    };
  });

  const msmSearchStatus = (data) => {
    if (data.__error === 'rate') return 'rate';
    if (data.__error) return 'error';
    const k = kindOf(data);
    if (k === 'ok') return 'ok';
    if (k === 'empty' || k === 'clarify') return 'empty';
    return k || 'error';
  };

  let doSearch = async (rawQ, opts, silent) => {
    ratePopoverHide();
    if (infoOpen) infoHide(true);
    const q = String(rawQ || '').trim();
    if (!q) { els.input.focus(); return; }
    opts = opts || {};
    const msmT0 = Date.now();
    if (!silent) play('tap');
    msmSearches += 1;
    msmTrack('search_start', { q_len: q.length, input: opts.input || 'manual' });
    state.lastQuery = q;
    state.context = opts.context || '';
    dockViewOnly = false;
    splashStop();
    clearResults();
    state.lastResponse = null;
    state.sharedView = false;
    state.settledView = false;
    state.likeOnlyView = false;
    ghostStop();
    setHeroState('searching');
    splash.statusHold = true;
    splash.pendingStatus = '';
    startStatusCycle();

    const searching = requestSearch(q, opts);
    splashStart();
    const data = await searching;
    searchBgDone();
    if (!data) return;




    state.fbSearchId = data.search_id ? String(data.search_id) : '';
    state.fbIntent = typeof data.intent === 'string' ? data.intent : '';
    state.dicePrompt = (data.dice_pool && data.dice_prompt) ? (Number(data.dice_prompt) || 0) : 0;


    if (data.dice_pool) {
      state.diceMisses = state.diceAfterMiss ? state.diceMisses + 1 : 0;
      state.diceAfterMiss = false;
    }
    if (data.dice_pool && data.card && data.card.video_id) diceShownPush(data.card.video_id);

    try {
      const msmDoneProps = {
        status: msmSearchStatus(data),
        took_ms: Date.now() - msmT0,
        cache_hit: data.cache === true,
      };
      if (data.search_id) msmDoneProps.search_id = String(data.search_id);
      msmTrack('search_done', msmDoneProps);
    } catch (e) {  }

    if (data.__error !== 'rate') state.lastResponse = data;
    if (data.__error === 'rate') {

      splashStop();
      stopStatusCycle();
      showRateLimited(pickNum(data.retryAfter));
      return;
    }

    applyResponse(data, {});
  };
  const doSearchRaw = doSearch;
  doSearch = async (...args) => {
    try { return await doSearchRaw(...args); } catch (e) { renderFailed(); }
  };

  const rerenderResults = (opts) => {
    if (!state.lastResponse) return;
    const restore = state.playerSnapshot ? state.playerSnapshot() : null;
    clearResults();
    els.results.classList.toggle('is-rel10n', !!(opts && opts.quiet));
    applyResponse(state.lastResponse, { silent: true, restore, shared: state.sharedView, settled: state.settledView, likeOnly: state.likeOnlyView, still: true, quiet: !!(opts && opts.quiet) });
  };

  const ghost = { timer: null, on: false, last: -1 };

  const ghostList = () => {
    const list = (T.ghostPhrases || []).filter((s) => typeof s === 'string' && s);
    let narrow = false;
    try { narrow = window.innerWidth < 480; } catch (e) {  }
    if (!narrow) return list;
    const out = [];
    list.forEach((s) => {
      let v = s;
      if (s.length > GHOST_NARROW_MAX) {
        const cut = s.slice(0, GHOST_NARROW_MAX);
        const sp = cut.lastIndexOf(' ');
        v = (sp > 12 ? cut.slice(0, sp) : cut).trim();
      }
      if (v && out.indexOf(v) < 0) out.push(v);
    });
    return out;
  };

  const ghostStop = () => {
    ghost.on = false;
    if (ghost.timer) { window.clearTimeout(ghost.timer); ghost.timer = null; }
    els.input.placeholder = T.searchPlaceholder;
  };

  const ghostMaybeStart = () => {

    if (prefersReducedMotion()) {
      const ghostStatic = ghostList()[0];
      els.input.placeholder = ghostStatic || T.searchPlaceholder;
      msmGhostSeenFire(ghostStatic);
      return;
    }
    if (ghost.on) return;
    if (els.hero.dataset.state !== 'idle') return;
    if (els.input.value) return;
    ghost.on = true;
    ghostRun();
  };

  function ghostRun() {
    if (!ghost.on) return;
    const list = ghostList();
    if (!list.length) { ghost.on = false; els.input.placeholder = T.searchPlaceholder; return; }
    let idx = 0;
    if (list.length > 1) {
      do { idx = Math.floor(Math.random() * list.length); } while (idx === ghost.last);
    }
    ghost.last = idx;
    const phrase = list[idx];
    let pos = 0;
    let mode = 'type';

    const step = () => {
      if (!ghost.on) return;
      if (mode === 'type') {
        pos += 1;
        els.input.placeholder = phrase.slice(0, pos) + GHOST_CARET;
        if (pos >= phrase.length) {
          mode = 'hold';
          msmGhostSeenFire(phrase);
          ghost.timer = window.setTimeout(step, GHOST_HOLD_MS);
        } else ghost.timer = window.setTimeout(step, GHOST_TYPE_MS);
        return;
      }
      if (mode === 'hold') { mode = 'erase'; step(); return; }
      if (mode === 'erase') {
        pos -= 1;
        if (pos > 0) {
          els.input.placeholder = phrase.slice(0, pos) + GHOST_CARET;
          ghost.timer = window.setTimeout(step, GHOST_ERASE_MS);
        } else {
          els.input.placeholder = GHOST_CARET;
          mode = 'gap';
          ghost.timer = window.setTimeout(step, GHOST_GAP_MS);
        }
        return;
      }
      ghostRun();
    };
    step();
  }

  const initGhost = () => {

    els.input.addEventListener('input', () => {
      if (els.input.value) ghostStop();
      else ghostMaybeStart();
    });

    window.addEventListener('pagehide', () => { ghostStop(); });
    document.addEventListener('visibilitychange', () => {
      if (document.hidden) ghostStop();
      else ghostMaybeStart();
    });
    ghostMaybeStart();
  };

  const initReducedMotionSwitch = () => {
    if (!MEDIA_REDUCE || typeof MEDIA_REDUCE.addEventListener !== 'function') return;
    MEDIA_REDUCE.addEventListener('change', (ev) => {
      if (!ev.matches) return;
      ghostStop();
      ghostMaybeStart();
    });
  };

  const THEMES = ['light', 'dark', 'auto'];

  const effectiveTheme = () => {
    const mode = els.body.dataset.theme;
    if (mode !== 'auto') return mode;
    try {
      return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
    } catch (e) { return 'light'; }
  };

  const applyTheme = (mode) => {
    els.body.dataset.theme = mode;
    storage.set(THEME_KEY, mode);
    const names = { auto: T.themeModeAuto, light: T.themeModeLight, dark: T.themeModeDark };
    const label = T.themeLabelMode(names[mode] || mode);
    els.themeBtn.setAttribute('aria-label', label);
    els.themeBtn.title = names[mode] || mode;
  };

  const initTheme = () => {
    const saved = storage.get(THEME_KEY);
    const sysDark = !!(window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches);
    applyTheme(THEMES.indexOf(saved) >= 0 ? saved : (sysDark ? 'dark' : 'light'));
    els.themeBtn.addEventListener('click', toggleTheme);
  };

  const syncThemeBtns = () => {
    Array.prototype.forEach.call(document.querySelectorAll('.msm-iconbtn_theme'), (btn) => {
      if (btn === els.themeBtn) return;
      btn.setAttribute('aria-label', els.themeBtn.getAttribute('aria-label') || '');
      btn.title = els.themeBtn.title || '';
    });
  };

  const toggleTheme = () => {
    const goingDark = effectiveTheme() !== 'dark';
    play(goingDark ? 'whoosh_down' : 'whoosh_up');
    applyTheme(goingDark ? 'dark' : 'light');
    msmTrack('theme_switch', { theme: goingDark ? 'dark' : 'light' });
    syncThemeBtns();
  };

  const syncSoundBtn = () => {
    try {
      const s = window.msm && window.msm.sounds;
      if (s && typeof s.enabled === 'function') {
        const on = s.enabled();
        if (typeof on === 'boolean') {
          els.soundBtn.setAttribute('aria-pressed', String(on));
          Array.prototype.forEach.call(document.querySelectorAll('.msm-iconbtn_sound'), (btn) => {
            if (btn !== els.soundBtn) btn.setAttribute('aria-pressed', String(on));
          });
        }
      }
    } catch (e) {  }
  };

  const toggleSound = () => {
    try {
      const s = window.msm && window.msm.sounds;
      if (s && typeof s.toggle === 'function') {
        const on = s.toggle();
        if (typeof on === 'boolean') els.soundBtn.setAttribute('aria-pressed', String(on));
        else syncSoundBtn();
        syncSoundBtn();
      }
    } catch (e) {  }
  };

  const initSoundBtn = () => {
    syncSoundBtn();
    els.soundBtn.addEventListener('click', toggleSound);
  };

  const resetSession = () => {
    state.lastRef = null;
    state.rejected = [];
    state.rejectedArtists = [];
    state.rejectedTitles = [];
    state.shown = [];
    state.missStreak = 0;
    state.context = '';
    state.accepted = '';
    msmChainAt = 0;
  };






  const DICE_KEY = 'msm_dice';
  let diceLastPrompt = 0;
  const DICE_MEMORY = 14;
  const DICE_CAT_WINDOW = 3;
  const DICE_POOL = [
    { cat: 'источник', ru: 'песня из погони на такси с мерседесом', en: 'the song from the taxi chase with the Mercedes' },
    { cat: 'похоже на', ru: 'что-то как Daft Punk, но спокойнее', en: 'something like Daft Punk, but calmer' },
    { cat: 'сцена', ru: 'мрачный synthwave для ночной дороги', en: 'dark synthwave for a night drive' },
    { cat: 'жанр', ru: 'весёлая полька, от которой танцуют даже соседи', en: 'a cheerful polka that gets even the neighbors dancing' },
    { cat: 'жанр', ru: 'баллада под гитару про потерянную любовь', en: 'a guitar ballad about lost love' },
    { cat: 'похоже на', ru: 'что-нибудь как Rammstein, но для романтического ужина', en: 'something like Rammstein, but for a romantic dinner' },
    { cat: 'источник', ru: 'трек из рекламы автомобилей 90-х', en: 'a track from a 90s car commercial' },
    { cat: 'сцена', ru: 'агрессивный рэп для тренировки в зале', en: 'aggressive rap for a gym workout' },
    { cat: 'сцена', ru: 'спокойный джаз для дождливого воскресенья', en: 'calm jazz for a rainy Sunday' },
    { cat: 'сцена', ru: 'песня, которую включают на выпускном под конец вечера', en: 'the song they play at prom at the end of the night' },
    { cat: 'источник', ru: 'музыка из титров старого вестерна', en: 'music from the credits of an old western' },
    { cat: 'похоже на', ru: 'что-то среднее между Depeche Mode и попсой 90-х', en: 'something between Depeche Mode and 90s pop' },
    { cat: 'жанр', ru: 'диско 70-х для кухни и танцев', en: '70s disco for cooking and dancing' },
    { cat: 'жанр', ru: 'соул 60-х, как с виниловой пластинки', en: '60s soul, straight off a vinyl record' },
    { cat: 'жанр', ru: 'панк-рок, чтобы кричать хором', en: 'punk rock to shout along to' },
    { cat: 'жанр', ru: 'тяжёлый метал, чтобы проснуться', en: 'heavy metal to wake up to' },
    { cat: 'жанр', ru: 'регги под летнее солнце', en: 'reggae under the summer sun' },
    { cat: 'жанр', ru: 'босса-нова, как в кафе у моря', en: 'bossa nova, like in a café by the sea' },
    { cat: 'жанр', ru: 'кантри-баллада про дорогу', en: 'a country ballad about the road' },
    { cat: 'жанр', ru: 'афробит, чтобы двигаться', en: 'afrobeat to move to' },
    { cat: 'жанр', ru: 'фанк с жирной басовой линией', en: 'funk with a fat bassline' },
    { cat: 'жанр', ru: 'госпел с большим хором', en: 'gospel with a big choir' },
    { cat: 'жанр', ru: 'свинговый оркестр, как на балу в 50-х', en: 'a swing orchestra, like at a 50s ball' },
    { cat: 'жанр', ru: 'инди-поп для поездки на велосипеде', en: 'indie pop for a bike ride' },
    { cat: 'регион', ru: 'французский шансон про любовь', en: 'french chanson about love' },
    { cat: 'регион', ru: 'немецкий синти-поп 80-х', en: 'german synth-pop from the 80s' },
    { cat: 'регион', ru: 'латиноамериканская вечеринка', en: 'a latin american party' },
    { cat: 'регион', ru: 'кельтская музыка с волынкой и скрипкой', en: 'celtic music with bagpipes and fiddle' },
    { cat: 'регион', ru: 'восточные ритмы с флейтой', en: 'middle eastern rhythms with a flute' },
    { cat: 'регион', ru: 'народная песня с гармошкой', en: 'a folk song with an accordion' },
    { cat: 'сцена', ru: 'хаус для уборки квартиры', en: 'house music for cleaning the flat' },
    { cat: 'сцена', ru: 'электроника без слов для работы', en: 'wordless electronica for working' },
    { cat: 'сцена', ru: 'классика для утреннего кофе', en: 'classical music for morning coffee' },
    { cat: 'источник', ru: 'саундтрек из космического фильма', en: 'a soundtrack from a space movie' },
    { cat: 'источник', ru: 'песня из мультфильма, которую смотрел в детстве', en: 'a song from a childhood cartoon' },
    { cat: 'инструмент', ru: 'джаз с саксофоном, как в ночном баре', en: 'jazz with a saxophone, like in a late-night bar' },
    { cat: 'инструмент', ru: 'пианино и дождь за окном', en: 'piano and rain outside the window' },
    { cat: 'инструмент', ru: 'рок с церковным органом, как на стадионе', en: 'rock with a church organ, like at a stadium' },
  ];
  const dicePick = () => {
    if (!DICE_POOL.length) return '';
    let mem = [];
    try { mem = JSON.parse(storage.get(DICE_KEY) || '[]'); } catch (e) { mem = []; }
    if (!Array.isArray(mem)) mem = [];
    const recent = mem.slice(-DICE_MEMORY);
    let cand = DICE_POOL.map((d, i) => ({ i, cat: d.cat })).filter((d) => recent.indexOf(d.i) < 0);
    if (!cand.length) cand = DICE_POOL.map((d, i) => ({ i, cat: d.cat }));
    const cats = mem.slice(-DICE_CAT_WINDOW).map((i) => (DICE_POOL[i] || {}).cat);
    const otherCat = cand.filter((d) => cats.indexOf(d.cat) < 0);
    if (otherCat.length) cand = otherCat;
    const pick = cand[Math.floor(Math.random() * cand.length)];
    mem.push(pick.i);
    try { storage.set(DICE_KEY, JSON.stringify(mem.slice(-DICE_MEMORY))); } catch (e) { }
    diceLastPrompt = pick.i + 1;
    return lang === 'en' ? DICE_POOL[pick.i].en : DICE_POOL[pick.i].ru;
  };




  const DICE_SHOWN_KEY = 'msm_dice_shown';
  const DICE_SHOWN_MAX = 12;
  const DICE_MISS_MAX = 3;
  const diceShown = () => {
    try {
      const a = JSON.parse(storage.get(DICE_SHOWN_KEY) || '[]');
      return Array.isArray(a) ? a.filter((v) => typeof v === 'string') : [];
    } catch (e) { return []; }
  };
  const diceShownPush = (vid) => {
    try {
      storage.set(DICE_SHOWN_KEY, JSON.stringify([String(vid)].concat(diceShown()).slice(0, DICE_SHOWN_MAX)));
    } catch (e) { }
  };

  const initSearchForm = () => {
    els.form.addEventListener('submit', (e) => {
      e.preventDefault();
      const q = els.input.value.trim();
      if (!q) { els.input.focus(); shakeSearchbar(); return; }


      const link = trackLinkFromQuery(q);
      if (link) {
        if (!link.ok) {
          play('miss');
          toast(link.kind === 'yt' ? T.linkNotVideo
            : link.kind === 'vk-audio' ? T.linkVkAudio : T.linkNotTrack);
          msmTrack('link_unsupported', { kind: link.kind });
          els.input.focus();
          return;
        }
        play('tap');
        resetSession();
        deepLinkResolve(link.id || '', '', {
          quiet: true, own: true, settled: true, autoplay: true, entry: 'link',

          url: link.url || '', fieldQuery: link.url ? q : '',
        });
        return;
      }
      try {
        resetSession();
        doSearch(q, { input: 'manual' })
          .catch(() => { msmTrack('error_client', { code: 'submit_failed', stage: 'search_submit' }); });
      } catch (err) {
        msmTrack('error_client', { code: 'submit_failed', stage: 'search_submit' });
      }
    });
    els.clear.addEventListener('click', () => {
      els.input.value = '';
      els.input.focus();
      ghostMaybeStart();
    });

    if (els.dice) {
      els.dice.addEventListener('click', () => {
        const q = dicePick();
        if (!q) return;
        els.input.value = q;
        resetSession();
        doSearch(q, { input: 'dice', dice: diceLastPrompt, exclude: diceShown() });
      });
    }
  };


  const HISTORY_KEY = 'msm_history';

  const HISTORY_LIMIT = 100;

  const HISTORY_PAGE_SIZE = 12;

  const HISTORY_MARQUEE_MAX = 24;

  let historyPage = 0;

  let historyInResults = false;

  let historyFlyBusy = false;

  let historyFlyEnd = null;

  let historyCycle = 0;

  const HISTORY_APPLY_MIN_MS = 650;
  const HISTORY_APPLY_MIN_NOFLY_MS = 350;

  const HISTORY_LANDED_GRACE_MS = 60;

  const HISTORY_WARM_HOLD_MS = 120;

  let historyItems = [];

  const historyLoad = () => {
    try {
      const arr = JSON.parse(storage.get(HISTORY_KEY) || '[]');
      return Array.isArray(arr) ? arr.filter((x) => x && x.v && x.t) : [];
    } catch (e) { return []; }
  };

  const CARDS_KEY = 'msm_cards';
  const CARDS_TTL_MS = 7 * 24 * 3600 * 1000;
  const CARDS_LIMIT = 30;
  const cardCacheGet = (videoId) => {
    if (!videoId) return null;
    try {
      const all = JSON.parse(storage.get(CARDS_KEY) || '{}');
      if (!all || typeof all !== 'object') return null;
      const e = all[videoId + '|' + lang];
      if (!e || !e.j || !e.j.card) return null;
      if (Date.now() - (e.ts || 0) > CARDS_TTL_MS) return null;
      return e.j;
    } catch (err) { return null; }
  };
  const cardCachePut = (data) => {
    try {
      const tr = parseTrack(data);
      if (!tr || !String(tr.videoId || '').trim()) return;

      const j = Object.assign({}, data);
      delete j.took_ms;
      delete j.remaining;
      delete j.cache;
      let all = {};
      try { all = JSON.parse(storage.get(CARDS_KEY) || '{}') || {}; } catch (err) { all = {}; }
      delete all[tr.videoId];
      all[tr.videoId + '|' + lang] = { j: j, ts: Date.now() };
      const keys = Object.keys(all);
      if (keys.length > CARDS_LIMIT) {

        keys.sort((x, y) => (all[x].ts || 0) - (all[y].ts || 0));
        for (let i = 0; i < keys.length - CARDS_LIMIT; i += 1) delete all[keys[i]];
      }
      storage.set(CARDS_KEY, JSON.stringify(all));
    } catch (err) {  }
  };

  const cardCacheDrop = (videoId) => {
    if (!videoId) return;
    try {
      let all = {};
      try { all = JSON.parse(storage.get(CARDS_KEY) || '{}') || {}; } catch (err) { return; }
      const drop = Object.keys(all).filter((k) => k === videoId || k.startsWith(videoId + '|'));
      if (!drop.length) return;
      drop.forEach((k) => { delete all[k]; });
      storage.set(CARDS_KEY, JSON.stringify(all));
    } catch (err) {  }
  };

  const historySection = el('section', 'msm-history');
  historySection.hidden = true;
  const historyTitle = el('div', 'msm-history__title', T.historyTitle);
  const historyClearBtn = el('button', 'msm-history__clear', T.historyClear);
  historyClearBtn.type = 'button';

  historyClearBtn.setAttribute('aria-label', T.historyClearAria);
  const historyHead = el('div', 'msm-history__head');
  historyHead.appendChild(historyTitle);
  historyHead.appendChild(historyClearBtn);

  const historyPager = el('nav', 'msm-history__pager');
  historyPager.setAttribute('aria-label', T.historyPage);
  const historyPrevBtn = el('button', 'msm-history__page-btn', '\u2039');
  historyPrevBtn.type = 'button';
  historyPrevBtn.setAttribute('aria-label', T.historyPrev);
  const historyPageNum = el('span', 'msm-history__page-num', '1/1');
  const historyNextBtn = el('button', 'msm-history__page-btn', '\u203A');
  historyNextBtn.type = 'button';
  historyNextBtn.setAttribute('aria-label', T.historyNext);
  historyPager.appendChild(historyPrevBtn);
  historyPager.appendChild(historyPageNum);
  historyPager.appendChild(historyNextBtn);
  historyPager.hidden = true;
  const historyList = el('ul', 'msm-history__list');
  historySection.appendChild(historyHead);
  historySection.appendChild(historyPager);
  historySection.appendChild(historyList);
  els.hero.appendChild(historySection);

  historyPrevBtn.addEventListener('click', () => {
    if (historyPage <= 0) return;
    historyPage -= 1;
    play('tap');
    historyRender();
  });
  historyNextBtn.addEventListener('click', () => {
    if (historyPage >= Math.ceil(historyItems.length / HISTORY_PAGE_SIZE) - 1) return;
    historyPage += 1;
    play('tap');
    historyRender();
  });

  function historyRelocate(force) {
    const st = els.body.dataset.state;
    const want = (st === 'results') ? els.results : els.hero;
    if (force && st === 'results' && !historySection.hidden) {
      els.results.appendChild(historySection);

      historyCarousel();
      historyMarquee();
      return;
    }
    if (historySection.parentNode !== want) {
      want.appendChild(historySection);
      historyCarousel();
      if (st === 'results') historyMarquee();
    }
  }

  const historyCarousel = () => {
    if (prefersReducedMotion()) return;
    historyList.classList.remove('is-in');
    void historyList.offsetWidth;
    historyList.classList.add('is-in');
  };

  let historyMarqueeMode = '';
  const historyMarqueeStop = () => {
    historyList.querySelectorAll('li[data-clone]').forEach((n) => { n.remove(); });
    historyList.classList.remove('msm-history__list_static');
    historyMarqueeMode = '';
  };
  const historyMarquee = () => {
    if (prefersReducedMotion()) return;

    const originals = Array.prototype.filter.call(
      historyList.children, (li) => !li.hasAttribute('data-clone')
        && !li.classList.contains('msm-history__item_slot'));
    if (!originals.length) return;

    let gap = 0;
    try {
      const g = parseFloat(window.getComputedStyle(historyList).columnGap);
      gap = isFinite(g) ? g : 0;
    } catch (e) { gap = 0; }
    let setW = gap * originals.length;
    originals.forEach((li) => { setW += li.offsetWidth; });
    if (setW <= 0) return;
    let vw = 0;
    try { vw = window.innerWidth || 0; } catch (e) { vw = 0; }

    const mode = (vw > 0 && setW >= vw * 1.1) ? 'marquee' : 'static';

    if (mode === historyMarqueeMode
      && (mode === 'static' || historyList.querySelector('li[data-clone]'))) return;
    historyMarqueeStop();
    if (mode === 'static') {
      historyMarqueeMode = 'static';
      historyList.classList.add('msm-history__list_static');
      return;
    }

    historyMarqueeMode = 'marquee';
    originals.forEach((li) => {
      const c = li.cloneNode(true);
      c.setAttribute('data-clone', '');
      historyList.appendChild(c);
    });
  };

  if (MEDIA_REDUCE && typeof MEDIA_REDUCE.addEventListener === 'function') {
    MEDIA_REDUCE.addEventListener('change', (ev) => {
      if (ev.matches) historyMarqueeStop();
      else if (els.body.dataset.state === 'results') historyMarquee();
    });
  }

  const HISTORY_FLOW_GAP = 28;
  const historyFitCheck = () => {
    const measurable = els.hero.dataset.state === 'idle'
      && historySection.parentNode === els.hero
      && !historySection.hidden;
    if (!measurable) {
      if (els.hero.classList.contains('msm-hero_flow')) els.hero.classList.remove('msm-hero_flow');
      return;
    }

    const flowed = els.hero.classList.contains('msm-hero_flow');
    if (flowed) els.hero.classList.remove('msm-hero_flow');
    if (historySection.hidden) return;
    const chipsBottom = els.chips
      ? els.chips.getBoundingClientRect().bottom
      : els.hero.getBoundingClientRect().top;
    const gap = historySection.getBoundingClientRect().top - chipsBottom;
    els.hero.classList.toggle('msm-hero_flow', gap < HISTORY_FLOW_GAP);
  };

  let historyFitResizeT = 0;
  const historyFitSchedule = () => {
    window.clearTimeout(historyFitResizeT);
    historyFitResizeT = window.setTimeout(historyFitCheck, 150);
  };
  window.addEventListener('resize', historyFitSchedule);
  if (typeof ResizeObserver === 'function') {
    new ResizeObserver(historyFitSchedule).observe(els.hero);
  }

  let historyMarqueeResizeT = 0;
  window.addEventListener('resize', () => {
    window.clearTimeout(historyMarqueeResizeT);
    historyMarqueeResizeT = window.setTimeout(() => {
      if (els.body.dataset.state === 'results' && !historySection.hidden) historyMarquee();
    }, 150);
  });

  const historySync = () => {

    if ((els.body.dataset.state === 'results') !== historyInResults) {
      historyRender();
      return;
    }
    historySection.hidden = true;
    historyRelocate();

    historyFitCheck();

  };
  new MutationObserver(historySync)
    .observe(els.body, { attributes: true, attributeFilter: ['data-state'] });

  const flyHistoryArt = (card, proceed, onDone) => {

    if (!card) { proceed(); return false; }
    const img = card.querySelector('.msm-history__img');
    const src = img ? String(img.getAttribute('src') || '') : '';

    if (!img || !src || /art-placeholder\.svg/.test(src) || prefersReducedMotion()) {
      proceed();
      return false;
    }
    const from = img.getBoundingClientRect();
    if (!from.width || !from.height) { proceed(); return false; }

    let radius = '';
    try {
      if (img.parentNode) radius = window.getComputedStyle(img.parentNode).borderRadius || '';
      if (!radius || radius === '0px') radius = window.getComputedStyle(img).borderRadius || '';
    } catch (e) { radius = ''; }

    const cs = window.getComputedStyle(img);
    const clone = img.cloneNode(false);
    clone.removeAttribute('class');
    clone.removeAttribute('loading');
    clone.removeAttribute('decoding');
    clone.setAttribute('aria-hidden', 'true');
    clone.style.cssText = 'position:fixed;left:' + from.left + 'px;top:' + from.top + 'px;'
      + 'width:' + from.width + 'px;height:' + from.height + 'px;'
      + 'object-fit:' + (cs.objectFit || 'cover') + ';'
      + (radius ? 'border-radius:' + radius + ';' : '')
      + 'box-shadow:0 14px 34px rgba(0,0,0,.25);z-index:9999;pointer-events:none;margin:0;';
    els.body.appendChild(clone);
    img.style.visibility = 'hidden';

    let done = false;
    let notified = false;
    let target = null;
    let settle = null;
    let anim = null;
    let guardT = 0;
    let settleT = 0;
    let landedAt = 0;
    let handed = false;
    let watching = false;

    let fx = 0, fy = 0, fsx = 1, fsy = 1;
    let pinnedBox = null;
    const finish = () => {
      if (done) return;
      done = true;
      window.clearTimeout(guardT);
      window.clearTimeout(settleT);
      if (anim) { try { anim.cancel(); } catch (e) {  } }
      if (target) target.style.visibility = '';
      if (settle) {

        const im = settle.querySelector('img');
        if (im && (im.classList.contains('is-ready') || (im.complete && im.naturalWidth))) {
          settle.classList.remove('msm-skeleton');
          im.style.transition = 'none';
          im.classList.add('is-ready');
          window.requestAnimationFrame(() => { im.style.transition = ''; });
        }
        settle.style.visibility = '';
      }
      img.style.visibility = '';
      if (clone.isConnected) clone.remove();
      if (historyFlyEnd === finish) historyFlyEnd = null;
      historyFlyBusy = false;

      if (!notified && typeof onDone === 'function') {
        notified = true;
        try { onDone(); } catch (e) {  }
      }
    };
    historyFlyEnd = finish;

    const landed = () => {
      if (done || notified) return;
      notified = true;
      landedAt = Date.now();
      window.clearTimeout(guardT);
      guardT = 0;
      img.style.visibility = '';
      historyFlyBusy = false;
      if (typeof onDone === 'function') { try { onDone(); } catch (e) {  } }

      const pinTo = (settle && settle.isConnected) ? settle
        : (target && target.isConnected ? target : null);
      if (pinTo) repin(pinTo.getBoundingClientRect());
      watchStart();
    };

    const watch = () => {
      if (done) { watching = false; return; }
      const ab = document.querySelector('.msm-card:not(.is-skeleton) .msm-card__artbox');
      if (ab) {

        if (!settle) { settle = ab; ab.style.visibility = 'hidden'; }
        if (!landedAt) { window.requestAnimationFrame(watch); return; }
        handoff(ab);
        return;
      }
      if (handed) return;
      if (document.querySelector('.msm-card.is-drop')) { finish(); return; }
      if (document.querySelector('.msm-card:not(.is-skeleton)')) { finish(); return; }
      if (target && !target.isConnected) { finish(); return; }
      window.requestAnimationFrame(watch);
    };

    const watchStart = () => {
      if (watching || done) return;
      watching = true;
      window.requestAnimationFrame(watch);
    };

    const watchSettle = () => {
      if (done) return;
      if (!settle || !settle.isConnected) { finish(); return; }
      if (settle.closest('.msm-card') && settle.closest('.msm-card').classList.contains('is-drop')) { finish(); return; }
      window.requestAnimationFrame(watchSettle);
    };

    const repin = (r) => {
      if (anim) { try { anim.cancel(); } catch (e) {  } anim = null; }
      const tf = (dx, dy, sx, sy) => 'translate(' + dx + 'px,' + dy + 'px) scale(' + sx + ',' + sy + ')';

      let cur = '';
      try { cur = window.getComputedStyle(clone).transform || ''; } catch (e) { cur = ''; }
      if (!cur || cur === 'none') cur = tf(fx, fy, fsx, fsy);
      const dx = (r.left + r.width / 2) - (from.left + from.width / 2);
      const dy = (r.top + r.height / 2) - (from.top + from.height / 2);
      const sx = r.width / from.width;
      const sy = r.height / from.height;
      const next = tf(dx, dy, sx, sy);
      clone.style.transform = cur;
      const moved = !pinnedBox
        || Math.abs(r.left - pinnedBox.left) > 2 || Math.abs(r.top - pinnedBox.top) > 2
        || Math.abs(r.width - pinnedBox.width) > 2 || Math.abs(r.height - pinnedBox.height) > 2;
      let ok = false;
      if (moved) {
        try {
          anim = clone.animate([{ transform: cur }, { transform: next }], {
            duration: 120,
            easing: 'cubic-bezier(0.32, 0.72, 0, 1)',
            fill: 'forwards',
          });
          ok = true;
        } catch (e) {  }
      }
      if (!ok) clone.style.transform = next;
      fx = dx; fy = dy; fsx = sx; fsy = sy;
      pinnedBox = { left: r.left, top: r.top, width: r.width, height: r.height };
    };

    const handoff = (ab) => {
      if (handed) return;
      handed = true;
      settle = ab;
      ab.style.visibility = 'hidden';
      repin(ab.getBoundingClientRect());

      try {
        const rad2 = window.getComputedStyle(ab).borderRadius;
        if (rad2 && rad2 !== '0px') clone.style.borderRadius = rad2;
      } catch (e) {  }
      const im = ab.querySelector('img');
      settleT = window.setTimeout(finish, 2500);
      if (!im) { finish(); return; }
      if (im.complete && im.naturalWidth) { finish(); return; }
      im.addEventListener('load', finish, { once: true });
      im.addEventListener('error', finish, { once: true });
      watchSettle();
    };

    const settledRect = morphSettledRect;
    const launch = (t, r0) => {
      target = t;

      const r = settledRect(t) || r0;
      pinnedBox = { left: r.left, top: r.top, width: r.width, height: r.height };
      t.style.visibility = 'hidden';
      const dx = (r.left + r.width / 2) - (from.left + from.width / 2);
      const dy = (r.top + r.height / 2) - (from.top + from.height / 2);
      const sx = r.width / from.width;
      const sy = r.height / from.height;
      fx = dx; fy = dy; fsx = sx; fsy = sy;
      window.clearTimeout(guardT);
      guardT = window.setTimeout(landed, 700);
      try {
        anim = clone.animate([
          { transform: 'translate(0px, 0px) scale(1, 1)' },
          { transform: 'translate(' + dx + 'px, ' + dy + 'px) scale(' + sx + ', ' + sy + ')' },
        ], {
          duration: 600,
          easing: 'cubic-bezier(0.32, 0.72, 0, 1)',
          fill: 'forwards',
        });
      } catch (e) { finish(); return; }
      anim.onfinish = landed;
      watchStart();
    };

    const seek = (left) => {
      if (done) return;
      window.requestAnimationFrame(() => {
        if (done) return;
        const t = document.querySelector('.msm-card .msm-card__artbox');
        const r = t ? t.getBoundingClientRect() : null;
        if (t && r && r.width && r.height) { launch(t, r); return; }
        if (left > 1) seek(left - 1);
        else finish();
      });
    };
    guardT = window.setTimeout(finish, 900);
    try {

      proceed();
    } catch (e) {
      finish();
      return false;
    }
    seek(10);
    return true;
  };

  const prefetchArt = (url) => {
    if (!url || /art-placeholder\.svg/.test(url)) return;
    try {
      const warm = new Image();
      warm.decoding = 'async';
      warm.src = url;
    } catch (e) {  }
  };

  const historyOpen = (it, card, hOpts) => {
    if (historyFlyBusy) return;
    if (infoOpen) infoHide(true);
    if (historyFlyEnd) historyFlyEnd();
    historyFlyBusy = true;
    play('tap');



    const live = !!(hOpts && hOpts.live);
    const hit = cardCacheGet(it.v);

    prefetchArt(hit ? parseTrack(hit).art : it.art);
    const myCycle = ++historyCycle;
    if (hit) {

      const started = Date.now();
      let myEpoch = -1;
      let applyT = 0;
      let released = false;
      const release = () => {
        if (released) return;
        released = true;
        if (applyT) { window.clearTimeout(applyT); applyT = 0; }

        if (historyCycle === myCycle) historyFlyBusy = false;
      };

      const prepare = (withSkeleton) => {
        if (!live) {
          state.lastQuery = it.q || '';
          state.lastRef = null;
          state.context = '';
          state.rejected = [];
          state.rejectedArtists = [];
          state.rejectedTitles = [];
          state.missStreak = 0;
        }



        state.accepted = '';

        if (state.ctrl) { try { state.ctrl.abort(); } catch (e) {  } state.ctrl = null; }
        clearResults();
        let sk = null;
        if (withSkeleton) {
          sk = renderCardSkeleton();
          els.results.appendChild(sk);

          els.results.querySelectorAll('.msm-card__sk-status').forEach((s) => { s.textContent = T.loadingTrack; });
        }
        statusClear();
        stopStatusCycle();
        setHeroState('results');
        if (sk) pinSkeletonRow(sk);
        ghostStop();
        state.lastResponse = hit;
        fbForget();
        state.sharedView = false;
        state.settledView = !live;
        state.likeOnlyView = false;
        myEpoch = state.renderEpoch;

        warmTrackAudio(it.v);
      };

      const apply = () => {
        applyT = 0;
        if (historyCycle !== myCycle || state.renderEpoch !== myEpoch) { release(); return; }
        historyFlyBusy = true;
        msmTrack('resolve_open', {
          entry: 'history',
          cache_hit: true,
          took_ms: Date.now() - started,
        });

        applyResponseCore(hit, { silent: false, shared: false, still: true, settled: !live, warmHoldMs: HISTORY_WARM_HOLD_MS })
          .then(() => {
            if (historyCycle === myCycle && state.renderEpoch === myEpoch) renderNewSearchBar();
          }, () => {  })
          .then(release, release);
      };

      let armed = false;
      const applyAfter = (minMs) => {
        if (armed || released) return;
        armed = true;
        historyFlyBusy = true;
        const left = minMs - (Date.now() - started);
        if (left > 0) applyT = window.setTimeout(apply, left);
        else apply();
      };
      if (prefersReducedMotion()) {

        prepare(false);
        apply();
        return;
      }

      if (!flyHistoryArt(card, () => prepare(true),
        () => applyAfter(Math.min(HISTORY_APPLY_MIN_MS, Date.now() - started + HISTORY_LANDED_GRACE_MS)))) {
        applyAfter(HISTORY_APPLY_MIN_NOFLY_MS);
      }
      return;
    }

    const fly = flyHistoryArt(card, () => {
      deepLinkResolve(it.v, it.q || (live ? state.lastQuery : ''), { quiet: true, own: true, settled: !live, entry: 'history', queue: !!(hOpts && hOpts.queue),


        wasInQueue: dock.items.some((x) => x.v === it.v) });
    });
    if (!fly) {

      window.setTimeout(() => { historyFlyBusy = false; }, HISTORY_APPLY_MIN_NOFLY_MS);
    }
  };

  const historyDelete = (vid) => {

    const items = historyLoad().filter((x) => x.v !== vid);
    storage.set(HISTORY_KEY, JSON.stringify(items));

    cardCacheDrop(vid);
    historyRender();

  };

  const historyDeleteAsk = (vid, srcBtn) => {
    play('tap');
    confirmDialog({
      text: T.historyDeleteConfirm,
      textId: 'msm-confirm-del-text',
      onConfirm: () => { historyDelete(vid); },

      focusBack: () => {
        if (srcBtn && srcBtn.isConnected) {
          try { srcBtn.focus(); } catch (e) {  }
        }
      },
    });
  };

  historyList.addEventListener('click', (e) => {
    if (!e.target || typeof e.target.closest !== 'function') return;
    const li = e.target.closest('li.msm-history__item');
    if (!li) return;
    const vid = li.getAttribute('data-vid');
    if (!vid) return;
    const del = e.target.closest('.msm-history__del');
    if (del) { historyDeleteAsk(vid, del); return; }
    const it = historyItems.find((x) => x.v === vid);
    if (!it) return;
    historyOpen(it, e.target.closest('.msm-history__card') || li.querySelector('.msm-history__card'));
  });

  const historyRender = () => {
    historyItems = historyLoad();

    historySection.classList.add('msm-history_layb');
    historyInResults = els.body.dataset.state === 'results';
    const pages = Math.max(1, Math.ceil(historyItems.length / HISTORY_PAGE_SIZE));
    if (historyPage > pages - 1) historyPage = pages - 1;
    if (historyPage < 0) historyPage = 0;
    const from = historyInResults ? 0 : historyPage * HISTORY_PAGE_SIZE;
    const till = historyInResults
      ? Math.min(historyItems.length, HISTORY_MARQUEE_MAX)
      : from + HISTORY_PAGE_SIZE;
    historyList.textContent = '';
    historyMarqueeStop();
    historyItems.slice(from, till).forEach((it, i) => {

      const al = it.a ? String(it.a).trim().toLowerCase() : '';
      const tl = it.t ? String(it.t).trim().toLowerCase() : '';
      const label = al && tl.lastIndexOf(al, 0) === 0
        ? it.t
        : (it.a ? it.a + ' - ' : '') + it.t;
      const card = el('button', 'msm-history__card');
      card.type = 'button';
      card.setAttribute('aria-label', label);
      card.title = label;
      card.style.setProperty('--d', String(Math.min(i, 12)));
      const art = el('span', 'msm-history__art');
      if (it.art) {
        const img = el('img', 'msm-history__img');
        img.addEventListener('error', function onerr() {
          img.removeEventListener('error', onerr); img.src = '/assets/art-placeholder.svg';
        });
        img.src = it.art;
        img.alt = '';
        img.loading = 'lazy';
        img.decoding = 'async';
        art.appendChild(img);
      }
      card.appendChild(art);
      card.appendChild(el('span', 'msm-history__cap', label));

      card.setAttribute('data-vid', it.v);
      const li = el('li', 'msm-history__item');
      li.setAttribute('data-vid', it.v);
      li.appendChild(card);

      const del = el('button', 'msm-history__del');
      del.type = 'button';
      del.setAttribute('aria-label', T.historyDelete);
      del.setAttribute('data-vid', it.v);

      del.innerHTML = '<svg viewBox="0 0 14 14" width="10" height="10" aria-hidden="true" focusable="false">' +
        '<path d="M2.5 2.5l9 9M11.5 2.5l-9 9" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>';
      li.appendChild(del);
      historyList.appendChild(li);
    });

    if (!historyInResults && pages > 1) {
      const shown = Math.max(0, Math.min(till, historyItems.length) - from);
      for (let s = shown; s < HISTORY_PAGE_SIZE; s += 1) {

        const slot = el('li', 'msm-history__item msm-history__item_slot');
        slot.setAttribute('aria-hidden', 'true');
        slot.appendChild(el('span', 'msm-history__art'));
        slot.appendChild(el('span', 'msm-history__cap', '\u00A0'));
        historyList.appendChild(slot);
      }
    }

    historyPager.hidden = historyInResults || pages <= 1 || !historyItems.length;
    historyPageNum.textContent = (historyPage + 1) + '/' + pages;
    historyPrevBtn.disabled = historyPage <= 0;
    historyNextBtn.disabled = historyPage >= pages - 1;
    historyCarousel();

    historySync();
    if (historyInResults) historyMarquee();
  };



  let dialogClickGuard = null;
  const confirmDialog = (opts) => {
    const leaving = els.body.querySelector('.msm-dialog.is-exiting');
    if (leaving) leaving.remove();
    if (els.body.querySelector('.msm-dialog')) return;



    if (dialogClickGuard) {
      document.removeEventListener('click', dialogClickGuard, true);
      dialogClickGuard = null;
    }
    const dialog = el('div', 'msm-dialog msm-dialog_confirm');
    dialog.setAttribute('role', 'dialog');
    dialog.setAttribute('aria-modal', 'true');
    const scrim = el('div', 'msm-dialog__scrim');
    const card = el('div', 'msm-dialog__card');
    const text = el('p', 'msm-dialog__text', opts.text);
    text.id = opts.textId;
    dialog.setAttribute('aria-labelledby', text.id);
    const actions = el('div', 'msm-dialog__actions');

    const cancelBtn = el('button', 'msm-dialog__btn', T.confirmClearCancel);
    cancelBtn.type = 'button';
    const deleteBtn = el('button', 'msm-dialog__btn msm-dialog__btn_danger', T.confirmClearDelete);
    deleteBtn.type = 'button';
    actions.appendChild(cancelBtn);
    actions.appendChild(deleteBtn);
    card.appendChild(text);
    card.appendChild(actions);
    dialog.appendChild(scrim);
    dialog.appendChild(card);
    els.body.appendChild(dialog);
    let closed = false;




    const swallowClicks = (ev) => {
      if (!closeClick || Date.now() - closeClick.t >= 350) {
        document.removeEventListener('click', swallowClicks, true);
        if (dialogClickGuard === swallowClicks) dialogClickGuard = null;
        return;
      }
      if (Math.abs(ev.clientX - closeClick.x) <= 24 && Math.abs(ev.clientY - closeClick.y) <= 24) {
        ev.stopPropagation();
        ev.preventDefault();
      }
    };
    let closeClick = null;
    const close = (restoreFocus, ev) => {
      if (closed) return;
      closed = true;
      if (ev && ev.detail >= 1) {
        closeClick = { x: ev.clientX, y: ev.clientY, t: Date.now() };
        dialogClickGuard = swallowClicks;
        document.addEventListener('click', swallowClicks, true);
        window.setTimeout(() => {
          document.removeEventListener('click', swallowClicks, true);
          if (dialogClickGuard === swallowClicks) dialogClickGuard = null;
        }, 450);
      }
      document.removeEventListener('keydown', onKey, true);
      dialogExit(dialog);

      if (restoreFocus && typeof opts.focusBack === 'function') opts.focusBack();
    };

    const onKey = (e) => {
      if (!dialog.isConnected) {
        document.removeEventListener('keydown', onKey, true);
        return;
      }
      if (e.key === 'Escape') {

        if (e.repeat) return;
        e.preventDefault();
        e.stopPropagation();
        play('tap');
        close(true);
        return;
      }
      if (e.key === 'Tab') {
        e.preventDefault();
        const order = [cancelBtn, deleteBtn];
        const idx = order.indexOf(document.activeElement);
        const next = e.shiftKey
          ? order[idx <= 0 ? order.length - 1 : idx - 1]
          : order[idx === -1 || idx === order.length - 1 ? 0 : idx + 1];
        next.focus();
      }
    };
    document.addEventListener('keydown', onKey, true);
    cancelBtn.focus({ preventScroll: true });


    const openedAt = Date.now();
    scrim.addEventListener('click', (e) => {
      if (Date.now() - openedAt < 350 || e.detail >= 2) {



        try { cancelBtn.focus({ preventScroll: true }); } catch (err) { }
        return;
      }
      play('tap');
      close(true, e);
    });
    cancelBtn.addEventListener('click', (e) => { play('tap'); close(true, e); });
    deleteBtn.addEventListener('click', (e) => {
      play('tap');
      close(false, e);
      opts.onConfirm();
    });
  };

  historyClearBtn.addEventListener('click', () => {
    play('tap');
    confirmDialog({
      text: T.confirmClearText,
      textId: 'msm-confirm-clear-text',
      onConfirm: () => {
        msmTrack('history_clear', { items_n: historyLoad().length });
        storage.set(HISTORY_KEY, '[]');
        historyRender();
      },

      focusBack: () => {
        if (historyClearBtn.isConnected && !historySection.hidden) {
          try { historyClearBtn.focus(); } catch (e) {  }
        }
      },
    });
  });

  const songKey = (tr) => {
    if (!tr) return '';

    const artist = String(tr.artist != null ? tr.artist : (tr.a || ''))
      .toLowerCase()
      .replace(/\s*[-–—]\s*topic\s*$/, '')
      .replace(/\s+/g, ' ').trim();

    let title = stripArtistPrefix(artist, String(tr.title != null ? tr.title : (tr.t || '')))
      .toLowerCase().replace(/\s+/g, ' ').trim();

    const BR = /\s*[(\[][^()[\]]*\b(?:remaster(?:ed)?|live|mono|stereo|official|single\s+version|album\s+version)\b[^()[\]]*[)\]]/gi;
    const base = title.replace(BR, ' ').replace(/\s+/g, ' ').trim();
    title = base;

    title = title.replace(/\s+[-–—]?\s*\d{4}$/, '').trim() || base;
    return artist + '|' + title;
  };

  const historyPush = (tr) => {

    if (!tr || !String(tr.title || '').trim() || !String(tr.videoId || '').trim()) return;
    const item = {
      v: tr.videoId, t: tr.title, a: tr.artist || '',
      art: safeUrl(tr.art || ''), q: String(state.lastQuery || ''), ts: Date.now(),
    };

    const key = songKey(item);
    storage.set(HISTORY_KEY, JSON.stringify(
      [item].concat(historyLoad().filter((x) => x.v !== item.v && songKey(x) !== key)).slice(0, HISTORY_LIMIT)
    ));
    historyPage = 0;
    historyRender();

  };

  historyRender();

  const applyStaticL10n = () => {
    els.html.lang = lang;
    document.title = T.pageTitle;
    const meta = document.querySelector('meta[name="description"]');
    if (meta) meta.setAttribute('content', T.metaDescription);
    const heroLeadNode = document.getElementById('heroLead');
    if (heroLeadNode) heroLeadNode.textContent = T.heroLead;
    const miniDockBtn = document.getElementById('miniDock');
    if (miniDockBtn) miniDockBtn.setAttribute('aria-label', T.dockExpandAria);
    const navLinks = document.querySelector('.msm-pagelinks');
    if (navLinks) navLinks.setAttribute('aria-label', T.navAria);
    els.input.placeholder = T.searchPlaceholder;
    els.input.setAttribute('aria-label', T.searchLabel);
    els.clear.setAttribute('aria-label', T.clearLabel);
    if (els.dice) els.dice.setAttribute('aria-label', T.diceLabel);
    els.themeBtn.setAttribute('aria-label', T.themeLabel);
    els.soundBtn.setAttribute('aria-label', T.soundLabel);
    if (els.footerTg) els.footerTg.setAttribute('aria-label', T.footerTgAria);
    if (els.footerIn) els.footerIn.setAttribute('aria-label', T.footerInAria);
    if (els.footerGh) els.footerGh.setAttribute('aria-label', T.footerGhAria);
    cancelBtn.textContent = T.btnCancel;
    chipLabel.textContent = T.chipSearching;
    newSearchBtn.setAttribute('aria-label', T.newSearch);
    newSearchBtn.title = T.newSearch;
    newSearchLabel.textContent = T.newSearch;
    historyTitle.textContent = T.historyTitle;
    historyClearBtn.textContent = T.historyClear;
    historyClearBtn.setAttribute('aria-label', T.historyClearAria);
    historyPager.setAttribute('aria-label', T.historyPage);
    historyPrevBtn.setAttribute('aria-label', T.historyPrev);
    historyNextBtn.setAttribute('aria-label', T.historyNext);
    similarTextBtn.setAttribute('aria-label', T.similarLabel);
    similarTextBtn.title = T.similarLabel;
    const wandBtn = document.getElementById('btnSimilar');
    if (wandBtn) { wandBtn.setAttribute('aria-label', T.similarLabel); wandBtn.title = T.similarLabel; }
    const volBtn = document.getElementById('btnVol');
    if (volBtn) volBtn.setAttribute('aria-label', T.volumeLabel);
    const volRangeEl = document.getElementById('dockVol');
    if (volRangeEl) volRangeEl.setAttribute('aria-label', T.volumeLabel);
    similarLabelSpan.textContent = T.similarLabel;
    if (els.langBtn) {

      els.langBtn.title = lang.toUpperCase();
      els.langBtn.setAttribute('aria-label', T.langBtnAria);
    }
    dockApplyLang();
  };

  const newSearchBtn = el('button', 'msm-iconbtn msm-iconbtn_new');
  newSearchBtn.type = 'button';
  newSearchBtn.setAttribute('aria-label', T.newSearch);
  newSearchBtn.title = T.newSearch;
  newSearchBtn.innerHTML = '<svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true"><circle cx="8.5" cy="8.5" r="5.75" fill="none" stroke="currentColor" stroke-width="1.8"/><line x1="13" y1="13" x2="17.2" y2="17.2" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>';
  newSearchBtn.hidden = true;
  newSearchBtn.addEventListener('click', startNewSearch);
  document.querySelector('.msm-top__actions').appendChild(newSearchBtn);
  new MutationObserver(() => {
    newSearchBtn.hidden = document.body.dataset.state !== 'results';
  }).observe(document.body, { attributes: true, attributeFilter: ['data-state'] });

  const newSearchTextBtn = el('button', 'msm-newsearch');
  newSearchTextBtn.type = 'button';
  newSearchTextBtn.innerHTML = '<svg viewBox="0 0 20 20" aria-hidden="true" focusable="false">' +
    '<circle cx="8.5" cy="8.5" r="5.75" fill="none" stroke="currentColor" stroke-width="1.8"/>' +
    '<line x1="13" y1="13" x2="17.2" y2="17.2" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/>' +
    '<path d="M8.5 5.9v5.2M5.9 8.5h5.2" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>';
  const newSearchLabel = el('span', 'msm-newsearch__label', T.newSearch);
  newSearchTextBtn.appendChild(newSearchLabel);
  newSearchTextBtn.addEventListener('click', startNewSearch);

  const similarTextBtn = el('button', 'msm-newsearch msm-newsearch_similar');
  similarTextBtn.type = 'button';
  similarTextBtn.hidden = true;
  similarTextBtn.setAttribute('aria-label', T.similarLabel);
  similarTextBtn.innerHTML = SVG_SIMILAR;
  const similarLabelSpan = el('span', 'msm-newsearch__label', T.similarLabel);
  similarTextBtn.appendChild(similarLabelSpan);
  similarTextBtn.addEventListener('click', () => {
    if (state.verdictBusy) return;
    const tr = (state.lastResponse && kindOf(state.lastResponse) === 'ok')
      ? parseTrack(state.lastResponse) : null;
    if (!tr || !tr.videoId || !tr.title) return;


    const base = tr.artist ? stripArtistPrefix(tr.artist, tr.title) + ' - ' + tr.artist : tr.title;
    doSearch(T.similarPrefix + base, similarOptions(tr));
  });

  const setLang = (l) => {
    if (!L10N[l] || l === lang) return;
    lang = l;
    T = L10N[l];
    storage.set(LANG_KEY, l);
    msmTrack('lang_switch', { lang: l });
    applyStaticL10n();
    applyTheme(els.body.dataset.theme);

    if (!state.ctrl) rerenderResults({ quiet: true });

    historyRender();
    if (state.statusTimer) { stopStatusCycle(); startStatusCycle(); }
    ghostStop();
    ghostMaybeStart();
  };

  const initLangBtn = () => {
    if (!els.langBtn) return;
    els.langBtn.addEventListener('click', () => {
      play('tap');
      setLang(lang === 'ru' ? 'en' : 'ru');
    });
  };

  const initNewSearchPaths = () => {

    if (els.wordmark) {
      els.wordmark.addEventListener('click', () => {
        if (els.body.dataset.state === 'results') startNewSearch();
      });
    }

    document.addEventListener('keydown', (e) => {
      if (e.key !== 'Escape' || e.defaultPrevented || e.repeat) return;
      if (document.fullscreenElement) return;
      const st = els.body.dataset.state;
      if (st === 'searching') {

        play('tap');
        abortActiveRequests();
        resetToIdle();
        return;
      }
      if (st === 'results') startNewSearch();
    });

    try {




      const permalink = /^\/t\/([A-Za-z0-9_-]{11})\/?$/.exec(window.location.pathname);
      if (permalink) {

        const keep = window.location.search.replace(/^[?&]+/, '');
        window.history.replaceState(null, '', '/?v=' + permalink[1]
          + (keep ? '&' + keep : '') + window.location.hash);
      }
      const params = new URLSearchParams(window.location.search);
      const v = (params.get('v') || '').trim();
      if (/^[A-Za-z0-9_-]{11}$/.test(v)) {
        deepLinkResolve(v, (params.get('q') || '').trim());
        return;
      }
      if (v) toast(T.toastInvalidLink);
      const q = params.get('q');
      if (q && q.trim()) els.input.value = q.trim().slice(0, 150);
    } catch (e) {  }
  };






  const QUEUE_KEY = 'msm_queue';
  const NOW_KEY = 'msm_now';
  const NOW_FRESH_MS = 30000;
  const NOW_TTL_MS = 12 * 60 * 60 * 1000;
  const TAB_KEY = 'msm_tab';
  const dockTabId = () => {
    try {
      let id = sesStore.get(TAB_KEY);
      if (!id) {
        id = msmUuid();
        sesStore.set(TAB_KEY, id);
      }
      return id;
    } catch (e) { return ''; }
  };
  const SVG_DOCK_REPEAT = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M17 2.5l3 3-3 3" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/><path d="M20 5.5H7.5A3.5 3.5 0 0 0 4 9v1.5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/><path d="M7 21.5l-3-3 3-3" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/><path d="M4 18.5h12.5A3.5 3.5 0 0 0 20 15v-1.5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>';
  const SVG_DOCK_SHUFFLE = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 7h3l11 10h4M3 17h3l2.7-2.4M14.3 9.4 17 7h4" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/><path d="m18.5 4.5 2.5 2.5-2.5 2.5M18.5 14.5l2.5 2.5-2.5 2.5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>';
  const DOCK_GRIP_SVG = '<svg viewBox="0 0 10 14" aria-hidden="true"><path d="M2 2h6M2 7h6M2 12h6" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>';

  const dock = {
    items: [],
    idx: -1,
    repeat: 0,
    audio: null,
    videoId: '',
    playing: false,
    dur: 0,
    startedTracked: false,
    errRun: 0,
    lrcKey: '',
    lrc: [],
    lrcIdx: -2,
    scrub: false,

    lrcPlainAll: [],
    lrcBoxKey: '',
    lrcBoxIdx: -2,
    lrcBoxOpen: false,


    lrcSettledKey: '',


    guest: null,
  };
  let dockReady = false;
  let dockViewOnly = false;
  let dockArtCache = { src: '' };
  const dockEls = {};


  const dockTrack = () => (dock.guest
    || (dock.idx >= 0 && dock.idx < dock.items.length ? dock.items[dock.idx] : null));








  const dockDisplayTitle = (tr) => stripArtistPrefix(
    tr && typeof tr.a === 'string' ? tr.a : '', tr && typeof tr.t === 'string' ? tr.t : '');
  const dockIsAudible = () => dock.playing && !!dock.audio;

  const dockQueueSave = () => {
    try {
      storage.set(QUEUE_KEY, JSON.stringify({ v: 2, items: dock.items, idx: dock.idx, repeat: dock.repeat }));
    } catch (e) { }
  };

  const dockNowWrite = (tr, a) => {
    try {
      storage.set(NOW_KEY, JSON.stringify({
        v: tr.v, t: tr.t || '', a: tr.a || '', art: tr.art || '', d: tr.d || 0,
        pos: a.currentTime || 0, playing: !a.paused && !a.ended,
        q: dock.items.some((x) => x.v === tr.v), owner: dockTabId(), ts: Date.now(),
      }));
    } catch (e) { }
  };

  const dockHandoff = () => {
    const tr = dockTrack();
    const a = dock.audio;
    if (tr && a && dock.videoId === tr.v) dockNowWrite(tr, a);
  };
  let dockHandoffAt = 0;
  const dockHandoffTick = () => {
    const now = Date.now();
    if (now - dockHandoffAt < 1000) return;
    dockHandoffAt = now;
    dockHandoff();
  };
  const dockHandoffClear = () => { try { storage.set(NOW_KEY, ''); } catch (e) { } };

  const dockHandoffRead = () => {
    try {
      const n = JSON.parse(storage.get(NOW_KEY) || 'null');
      if (!n || typeof n.v !== 'string' || !(n.ts > 0) || Date.now() - n.ts > NOW_TTL_MS) return null;
      return n;
    } catch (e) { return null; }
  };

  const dockHandoffResume = () => {
    const n = dockHandoffRead();
    if (!n || dock.videoId || dock.guest || dock.audio) return;
    const at = dock.items.findIndex((x) => x.v === n.v);
    if (at >= 0 && at !== dock.idx && dock.idx >= 0) return;
    if (at >= 0) {
      dock.idx = at;
    } else {
      dock.guest = { v: n.v, t: pickStr(n.t), a: pickStr(n.a), art: pickStr(n.art), d: Number(n.d) || 0 };
    }
    dockShow();
    const live = window.__msmHandoff && window.__msmHandoff.audio;
    if (live && String(live.currentSrc || live.src || '').indexOf(encodeURIComponent(n.v)) >= 0 && !live.ended) {
      dock.audio = live;
      dock.videoId = n.v;
      dockBindAudio(live);
      dock.playing = !live.paused;
      dock.startedTracked = true;
      dock.lrcKey = '';
      dock.lrcHit = false;
      dock.lrc = [];
      dock.lrcIdx = -2;
      dock.dur = (isFinite(live.duration) && live.duration > 0) ? live.duration : ((dockTrack() && dockTrack().d) || 0);
      dockMediaSession();
      dockRenderDock();
      dockRenderProgress();
      dockMarkCurrent();
      return;
    }
    window.__msmHandoff = null;
    const resume = !!n.playing && Date.now() - n.ts <= NOW_FRESH_MS;
    const pos = Math.max(0, Number(n.pos) || 0);
    dockLoad(n.v, resume && pos <= 1);
    if (pos > 1 && dock.audio) {
      const jump = () => {
        try { if (dock.audio) dock.audio.currentTime = Math.min(pos, Math.max(0, (dock.audio.duration || pos) - 1)); } catch (e) { }
        if (resume) dockPlay(false);
      };
      if (dock.audio.readyState >= 1) jump();
      else dock.audio.addEventListener('loadedmetadata', jump, { once: true });
    }
  };

  const dockHandoffOtherTab = (e) => {
    if (e.key !== NOW_KEY || !e.newValue) return;
    let n = null;
    try { n = JSON.parse(e.newValue); } catch (err) { n = null; }
    if (n && n.owner && n.owner !== dockTabId() && n.playing && dock.playing) dockPause();
  };

  const dockQueueSubText = (n) => {
    if (lang === 'ru') {
      const m10 = n % 10;
      const m100 = n % 100;
      const word = (m10 === 1 && m100 !== 11) ? 'трек' : (m10 >= 2 && m10 <= 4 && (m100 < 10 || m100 >= 20)) ? 'трека' : 'треков';
      return n + ' ' + word + ' · понравившиеся';
    }
    return n + (n === 1 ? ' track' : ' tracks') + ' · liked';
  };







  let dockQueueFilter = '';
  let dockQueueFilterTrackT = 0;
  const dockQueueFilterWords = () => (dockQueueFilter ? dockQueueFilter.split(/\s+/) : []);
  const dockQueueFilterMatches = (tr, words) => {
    const hay = ((tr.t || '') + ' ' + (tr.a || '')).toLowerCase();
    return words.every((w) => hay.includes(w));
  };
  const dockQueueFilterText = (shown, total) => (
    lang === 'ru' ? shown + ' из ' + total : shown + ' of ' + total);
  const dockQueueFilterClear = (focus) => {
    const had = !!dockQueueFilter;
    dockQueueFilter = '';
    window.clearTimeout(dockQueueFilterTrackT);
    if (dockEls.queueSearch && dockEls.queueSearch.value) dockEls.queueSearch.value = '';
    if (had) dockRenderQueue();
    if (focus && dockEls.queueSearch && els.body.classList.contains('msm-queue-open')) {
      dockEls.queueSearch.focus({ preventScroll: true });
    }
  };



  const dockShow = () => {
    els.body.classList.add('msm-hasq');
    dockMiniArm();
    dockTickStart();
  };

  const dockHideAll = () => {
    dock.playing = false;
    dockTeardownAudio();
    dockHandoffClear();
    dock.items = [];
    dock.idx = -1;
    dock.guest = null;
    dock.videoId = '';
    dock.audio = null;
    els.body.classList.remove('msm-hasq');
    dockPanelClose();
    dockLyricsBoxOpen(false);
    dockRenderQueue();
    dockQueueSave();
    if (els.status) {
      els.status.textContent = T.queueEmptyStatus;
      window.setTimeout(() => { if (els.status && els.status.textContent === T.queueEmptyStatus) els.status.textContent = ''; }, 1600);
    }
    if (els.body.dataset.state === 'results') {
      clearResults();
      setHeroState('idle');
    }
  };



  const dockTeardownEl = (a) => {
    if (!a) return;
    try { a.pause(); } catch (e) { }
    earlyFadeStop();
    a.removeAttribute('src');
    try { a.load(); } catch (e) { }
  };

  const dockTeardownAudio = () => {
    if (dock.audio) dockTeardownEl(dock.audio);
    dock.audio = null;
    dock.videoId = '';
  };

  const dockBindAudio = (a) => {
    if (!a || a.dataset.msmDock) return;
    a.dataset.msmDock = '1';
    a.preload = 'auto';
    a.addEventListener('play', () => { dock.playing = true; dockRenderPlay(); dockMarkCurrent(); dockHandoff(); });
    a.addEventListener('pause', () => { dock.playing = false; dockRenderPlay(); dockMarkCurrent(); dockEls.btnPlay.classList.remove('is-waiting'); dockHandoff(); });
    a.addEventListener('timeupdate', dockHandoffTick);
    a.addEventListener('waiting', () => { if (dock.audio === a) dockEls.btnPlay.classList.add('is-waiting'); });
    a.addEventListener('playing', () => {
      dock.errRun = 0;
      dockEls.btnPlay.classList.remove('is-waiting');
      if (!dock.startedTracked) {
        dock.startedTracked = true;
        msmTrack('play_start', { autoplay: !msmPlayUser });
        dockCacheHitBeacon();
      }
    });
    a.addEventListener('durationchange', () => {
      if (isFinite(a.duration) && a.duration > 0) {
        dock.dur = a.duration;
        const tr = dockTrack();
        if (tr && !tr.d && a.duration >= 1) {
          tr.d = Math.round(a.duration);
          if (!dock.lrc.length) {
            dock.lrcKey = '';
            dock.lrcHit = false;
            dockLrcFetchKey = '';
          }
        }
        dockRenderDock();
      }
    });
    a.addEventListener('error', () => {
      if (dock.audio !== a) return;
      dockEls.btnPlay.classList.remove('is-waiting');
      dock.playing = false;
      dockRenderPlay();
      dockMarkCurrent();
      toast(T.playerNoAudio);

      const total = dock.items.length + (dock.guest ? 1 : 0);
      dock.errRun += 1;
      if (dock.repeat !== 2 && total > 1 && dock.errRun < total) window.setTimeout(() => { dockStep(1, 'auto'); }, 600);
    });
    a.addEventListener('ended', () => {
      if (dock.audio !== a) return;
      dock.playing = false;
      dockRenderPlay();
      dockHandoff();
      if (dock.repeat === 2) {
        try { a.currentTime = 0; } catch (e) { }
        dockPlay(true);
        return;
      }



      if (!dock.items.length) return;
      if (dock.repeat === 0 && dock.idx === dock.items.length - 1) return;
      dockStep(1, 'auto', true);
    });
  };

  const dockLoad = (videoId, autoplay) => {
    if (!videoId) return;
    if (dock.videoId === videoId && dock.audio) {
      if (autoplay) dockPlay(false);
      return;
    }
    const wasPlaying = dock.playing;
    let adopted = null;
    if (preloader.audio && preloader.videoId === videoId) {
      if (preloader.audio.error || preloader.audio.networkState === 3) {
        killPreloaded();
      } else {
        adopted = preloader.audio;
        preloader.audio = null;
        preloader.videoId = '';
        preloader.warm = null;
      }
    }
    if (adopted) {
      if (dock.audio && dock.audio !== adopted) dockTeardownEl(dock.audio);
      dock.audio = adopted;
      dockBindAudio(adopted);
      dock.playing = !adopted.paused && !adopted.ended;
    } else if (dock.audio) {
      dock.audio.pause();
      dock.audio = dock.audio;
      dockBindAudio(dock.audio);
      try { dock.audio.src = '/api/stream/' + encodeURIComponent(videoId); } catch (e) { }
      dock.playing = false;
      if (dock.audio.volume > 0.001) dock.audio.volume = 0;
    } else {
      dock.audio = el('audio');
      dockBindAudio(dock.audio);
      dock.audio.src = '/api/stream/' + encodeURIComponent(videoId);
      dock.audio.volume = 0;
      dock.playing = false;
    }
    dock.videoId = videoId;
    dock.startedTracked = false;


    if (dock.playing) {
      dock.startedTracked = true;
      msmTrack('play_start', { autoplay: !msmPlayUser });
      dockCacheHitBeacon();
    }
    dock.lrcKey = '';
    dock.lrcHit = false;
    dock.lrc = [];
    dock.lrcIdx = -2;
    const tr = dockTrack();
    dock.dur = (tr && tr.d) || 0;
    dockMediaSession();
    if (autoplay || wasPlaying) dockPlay(false);
    dockRenderDock();
    dockRenderProgress();
  };



  const dockFindStart = (videoId) => {
    const a = dock.audio;
    if (!a || dock.videoId !== videoId) return;



    if (!a.paused && a.currentTime > 2) return;
    if (dockEls.btnPlay.classList.contains('is-inviting')) return;
    let hooked = false;
    const toHook = () => {
      if (hooked) return;
      hooked = true;
      const d = a.duration;
      if (isFinite(d) && d > 0) { try { a.currentTime = Math.min(45, d * 0.4); } catch (e) { } }
    };
    if (a.readyState >= 1) toHook();
    else a.addEventListener('loadedmetadata', toHook, { once: true });
    if (a.paused) dockPlay(false);
  };

  const dockPlay = (byUser) => {
    const a = dock.audio;
    if (!a) return;
    if (byUser) { msmPlayUser = true; dock.errRun = 0; }
    const p = a.play();
    if (p && typeof p.then === 'function') {
      p.then(() => {
        if (prefersReducedMotion() || volume <= 0.001 || a.volume >= volume - 0.001) {
          a.volume = clampVol(volume);
          return;
        }
        earlyFadeTo(a, volume, PLAYER_FADE_IN_MS, null, easeInOutSine);
      }).catch((err) => {


        if (err && err.name !== 'NotAllowedError') return;
        msmTrack('play_blocked', {});
        dockEls.btnPlay.classList.add('is-inviting');
      });
    }
    msmTrack('dock_play', {});
  };

  const dockPause = () => {
    const a = dock.audio;
    if (!a) return;
    msmTrack('dock_pause', {});
    if (prefersReducedMotion() || a.paused || a.volume <= 0.001) {
      a.pause();
      return;
    }
    earlyFadeTo(a, 0, PLAYER_FADE_OUT_MS, () => { a.pause(); });
  };

  const dockStep = (dir, by, navigate) => {
    if (!dock.items.length) return;
    if (by !== 'auto') dock.errRun = 0;
    msmTrack(dir > 0 ? 'track_next' : 'track_prev', { by: by || 'tap' });
    let i;
    if (dock.repeat === 3 && dock.items.length > 1) {
      do { i = Math.floor(Math.random() * dock.items.length); } while (i === dock.idx);
    } else if (dir < 0 && dock.guest) {

      i = dock.idx;
    } else {
      i = (dock.idx + dir + dock.items.length) % dock.items.length;
    }
    const item = dock.items[i];
    if (!item || !item.v) return;
    dockSetIndex(i, true);
    if (navigate && els.body.dataset.state !== 'searching' && !historyFlyBusy) {
      queuePlayArm = false;
      historyOpen(item, null, { queue: true });
    }
  };

  const dockSetIndex = (i, autoplay) => {
    if (!dock.items.length) return;
    dockViewOnly = false;
    dock.guest = null;
    dock.idx = ((i % dock.items.length) + dock.items.length) % dock.items.length;
    const tr = dockTrack();
    if (tr) dockLoad(tr.v, !!autoplay);
    dockRenderDock();
    dockRenderProgress();
    dockMarkCurrent();
    dockQueueSave();
  };










  const dockEnsureTrack = (tr, opts) => {
    if (!dockReady || !tr || !tr.videoId) return;
    const viewOnly = dockViewOnly;
    dockViewOnly = false;
    const item = {
      v: tr.videoId,
      t: pickStr(tr.title) || '',
      a: pickStr(tr.artist) || '',
      art: tr.art || '',
      d: durToSec(tr.durationSec) || 0,
    };
    if (opts && opts.shared) {




      if (!viewOnly) {
        dock.guest = item;
        dockShow();
        dockRenderDock();
        dockRenderQueue();
        dockLrcRefresh();
      }
      return;
    }
    const wasCurrent = dock.videoId === item.v;
    const at = dock.items.findIndex((x) => x.v === item.v);

    const guest = at < 0 && !historyLoad().some((x) => x.v === item.v);
    if (!guest && !viewOnly) dock.guest = null;
    if (guest) {
      if (!viewOnly) dock.guest = item;
    } else if (at < 0) {
      const insertAt = (dock.idx >= 0 && dock.idx < dock.items.length - 1) ? dock.idx + 1 : dock.items.length;
      dock.items.splice(insertAt, 0, item);
      if (!viewOnly) dock.idx = insertAt;
    } else if (!viewOnly && at !== dock.idx) {
      dock.idx = at;
    }
    if (!viewOnly) {
      dockLoad(item.v, !!queuePlayArm);




      if (!wasCurrent && !(opts && (opts.restore || opts.shared))
        && (!(opts && opts.settled) || !!(opts && opts.autoplay))) dockFindStart(item.v);
    }
    dockShow();
    dockRenderDock();
    dockRenderQueue();
    dockQueueSave();
  };






  const dockPromoteVideo = (videoId, tr) => {
    const i = dock.items.findIndex((x) => x.v === videoId);
    const guest = (dock.guest && dock.guest.v === videoId) ? dock.guest : null;
    if (i < 0) {
      const item = guest || (tr && tr.videoId === videoId ? {
        v: videoId,
        t: pickStr(tr.title) || '',
        a: pickStr(tr.artist) || '',
        art: tr.art || '',
        d: durToSec(tr.durationSec) || 0,
      } : null);
      if (!item) return;


      dock.guest = null;
      dock.items.unshift(item);
      if (guest || dock.idx < 0) {




        dock.idx = 0;
        if (!guest) dockShow();
      } else {
        dock.idx += 1;
      }
      dockPromotedAt = Date.now();
      dockRenderDock();
      if (guest || dock.items.length === 1) dockLrcRefresh();
      dockRenderQueue();
      dockPromoteFlash();
      dockQueueSave();
      msmTrack('queue_promote', { from: -1 });
      return;
    }
    if (i <= 0) return;
    dock.items.unshift(dock.items.splice(i, 1)[0]);



    if (i === dock.idx) dock.idx = 0;
    else if (i > dock.idx) dock.idx += 1;
    dockPromotedAt = Date.now();
    dockRenderQueue();
    dockPromoteFlash();
    dockQueueSave();
    msmTrack('queue_promote', { from: i });
  };



  let dockPromotedAt = 0;
  const dockPromoteFlash = () => {
    if (!dockEls.queueList || !els.body.classList.contains('msm-queue-open')) return;
    if (prefersReducedMotion()) return;
    const first = dockEls.queueList.firstElementChild;
    if (!first || !first.classList.contains('msm-qrow') || first.classList.contains('is-filtered')) return;
    first.classList.add('is-promoted');
    window.setTimeout(() => first.classList.remove('is-promoted'), 1000);
  };



  const dockDeleteVideo = (videoId) => {
    const i = dock.items.findIndex((x) => x.v === videoId);
    if (i < 0) return -1;
    msmTrack('queue_delete', { pos: i });
    const wasCurrent = i === dock.idx;
    const wasPlaying = dock.playing;
    const gone = dockQueueRowGone(videoId);
    dock.items.splice(i, 1);
    if (!dock.items.length) {
      if (dock.guest) {


        dock.idx = -1;
        dockRenderDock();
        dockRenderQueue();
        dockQueueSave();
        return i;
      }
      dockHideAll();
      return i;
    }
    if (i < dock.idx) dock.idx -= 1;
    else if (wasCurrent) {
      dock.idx = Math.min(dock.idx, dock.items.length - 1);

      if (!dock.guest) {
        const nt = dockTrack();
        if (nt) dockLoad(nt.v, wasPlaying);
      }
    }
    dockRenderDock();
    dockRenderQueue();
    dockQueueRowExit(gone.node, gone.nextVid);
    dockQueueSave();
    return i;
  };






  const dockFocusAfterDelete = (i) => {
    if (!els.body.classList.contains('msm-queue-open') || !dockEls.queueList) return;
    const rowFor = (item) => (item && item.v
      ? dockEls.queueList.querySelector('.msm-qrow[data-v="' + CSS.escape(item.v) + '"]:not(.is-filtered)') : null);
    const at = Math.min(Math.max(i, 0), Math.max(dock.items.length - 1, 0));
    let row = dock.items.length ? rowFor(dock.items[at]) : null;
    if (!row) {
      row = dock.items.slice(at + 1).map(rowFor).find(Boolean)
        || dock.items.slice(0, at).reverse().map(rowFor).find(Boolean)
        || null;
    }
    const btn = row ? row.querySelector('.msm-qrow__del') : null;
    if (btn) { try { btn.focus({ preventScroll: true }); } catch (e) { } return; }
    if (dockEls.queueSearch && dockEls.queueFind && !dockEls.queueFind.classList.contains('is-hidden')) {
      try { dockEls.queueSearch.focus({ preventScroll: true }); } catch (e) { }
    }
  };



  const dockDeleteAsk = (tr, srcBtn) => {
    play('tap');


    const chars = Array.from(dockDisplayTitle(tr));
    const title = chars.length ? (chars.length > 60 ? chars.slice(0, 59).join('').trimEnd() + '…' : chars.join('')) : '';
    const videoId = tr.v;
    confirmDialog({


      text: (title || tr.a
        ? T.confirmQueueText.replace('{t}', () => (title || String(tr.a || '').trim()))
        : T.confirmQueueTextAny),
      textId: 'msm-confirm-queue-text',
      onConfirm: () => { dockFocusAfterDelete(dockDeleteVideo(videoId)); },


      focusBack: () => {
        const row = dockEls.queueList
          ? dockEls.queueList.querySelector('.msm-qrow[data-v="' + CSS.escape(videoId) + '"] .msm-qrow__del') : null;
        if (row) { try { row.focus({ preventScroll: true }); } catch (e) { } return; }
        if (srcBtn && srcBtn.isConnected) { try { srcBtn.focus({ preventScroll: true }); } catch (e) { } }
      },
    });
  };

  const dockIsGuest = (tr) => !!(tr && dock.guest && dock.guest.v === tr.v);

  const dockAudioFor = (videoId) => {
    if (dock.videoId === videoId) return dock.audio;
    if (preloader.audio && preloader.videoId === videoId) return preloader.audio;
    return null;
  };

  const dockRejectVideo = (videoId) => {
    const i = dock.items.findIndex((x) => x.v === videoId);
    const guest = (dock.guest && dock.guest.v === videoId) ? dock.guest : null;
    if (i < 0 && !guest) return;
    const wasCurrent = i === dock.idx;
    const wasPlaying = dock.playing;
    if (i >= 0) dock.items.splice(i, 1);
    if (!dock.items.length) {
      dockHideAll();
      return;
    }
    if (guest) {

      dock.guest = null;
      dockSetIndex(dock.idx + 1, wasPlaying);
      dockRenderQueue();
      return;
    }
    if (i < dock.idx) dock.idx -= 1;
    else if (wasCurrent) {
      dock.idx = Math.min(dock.idx, dock.items.length - 1);
      const tr = dockTrack();
      if (tr) dockLoad(tr.v, wasPlaying);
    }
    dockRenderDock();
    dockRenderQueue();
    dockQueueSave();
  };



  const dockFmt = (s) => {
    const v = Math.max(0, Math.round(Number(s) || 0));
    return Math.floor(v / 60) + ':' + String(v % 60).padStart(2, '0');
  };

  const dockRenderDock = () => {
    const wandBtn = document.getElementById('btnSimilar');
    if (wandBtn) wandBtn.disabled = !dockTrack();
    const tr = dockTrack();
    if (!tr) return;
    const cover = dockEls.dockCover;
    if (cover) {
      const lastImg = cover.lastElementChild;
      const wantSrc = tr.art || '/assets/art-placeholder.svg';
      if (!lastImg || lastImg.tagName !== 'IMG' || lastImg.getAttribute('src') !== wantSrc) {
        const img = el('img', '');
        img.src = wantSrc;
        img.alt = '';
        img.loading = 'lazy';
        img.style.opacity = '0';
        Array.prototype.forEach.call(cover.querySelectorAll('img'), (old) => {
          old.style.opacity = '0';
          window.setTimeout(() => { if (old.parentNode) old.remove(); }, 360);
        });
        cover.appendChild(img);
        window.requestAnimationFrame(() => { img.style.opacity = '1'; });
      }
      if (dockEls.miniArt && dockEls.miniArt.getAttribute('src') !== wantSrc) dockEls.miniArt.src = wantSrc;
    }
    if (dockEls.dockMeta && dockArtCache.src !== (tr.art || '')) {
      dockArtCache.src = tr.art || '';
      dockEls.dockMeta.classList.remove('is-swap');
      void dockEls.dockMeta.offsetWidth;
      dockEls.dockMeta.classList.add('is-swap');
    }
    if (dockEls.dockT) dockEls.dockT.textContent = dockDisplayTitle(tr);
    if (dockEls.dockA) dockEls.dockA.textContent = tr.a || '';
    dockRenderPlay();
    if (dockEls.tDur) dockEls.tDur.textContent = (dock.dur || tr.d) ? dockFmt(dock.dur || tr.d) : '--:--';
    const dl = dockEls.btnDl;
    if (dl) {
      dl.href = '/api/download/' + encodeURIComponent(tr.v);
      dl.setAttribute('aria-label', T.playerDownload);
    }
    const rb = dockEls.repBadge;
    if (rb) rb.textContent = dock.repeat === 2 ? '1' : '';
    const br = dockEls.btnRepeat;
    if (br) {
      br.classList.toggle('is-on', dock.repeat > 0);
      br.classList.toggle('is-shuffle', dock.repeat === 3);
      if (dockEls.repIco) {
      if (dock.repeat === 3) dockEls.repIco.innerHTML = SVG_DOCK_SHUFFLE;
      else dockEls.repIco.innerHTML = SVG_DOCK_REPEAT;
    }
      br.setAttribute('aria-pressed', dock.repeat > 0 ? 'true' : 'false');
      br.setAttribute('aria-label', [T.repeatOff, T.repeatAll, T.repeatOne, T.repeatShuffle][dock.repeat]);
    }
  };

  const dockRenderPlay = () => {
    const b = dockEls.btnPlay;
    if (!b) return;
    b.toggleAttribute('data-playing', !!dock.playing);
    b.setAttribute('aria-label', dock.playing ? T.playerPause : T.playerPlay);
    b.classList.remove('is-inviting');
    if (dockEls.miniDock) dockEls.miniDock.classList.toggle('is-paused', !dock.playing);
  };

  const dockRenderProgress = () => {
    const tr = dockTrack();
    if (!tr || !dockEls.dockFill) return;
    const d = dock.dur || tr.d || 0;
    const cur = dock.audio ? (dock.audio.currentTime || 0) : 0;
    const k = d > 0 ? Math.max(0, Math.min(1, cur / d)) : 0;
    dockEls.dockFill.style.setProperty('--p', k);
    dockEls.dockThumb.style.setProperty('--p', k);
    if (dockEls.miniDock) dockEls.miniDock.style.setProperty('--p', k);
    if (dockEls.tCur) dockEls.tCur.textContent = dockFmt(cur);
    if (dockEls.dockTrack) {
      dockEls.dockTrack.setAttribute('aria-valuenow', String(Math.round(k * 100)));
      dockEls.dockTrack.setAttribute('aria-valuetext', dockFmt(cur) + ' / ' + (d ? dockFmt(d) : '--:--'));
    }
  };



  const dockLrcRefresh = () => {
    const tr = dockTrack();
    if (!tr) { dock.lrcKey = ''; dock.lrcHit = false; dock.lrc = []; dock.lrcPlain = null; dock.lrcPlainAll = []; dockLrcPlainKey = ''; return; }
    const key = lyricsKey(tr.a || '', stripArtistPrefix(tr.a || '', tr.t || ''));


    if (key !== dock.lrcKey) {
      dock.lrcPlain = null;
      dock.lrcPlainAll = [];
      dockLrcPlainKey = '';
    }
    let synced = (state.lastLyrics && state.lastLyrics.key === key) ? state.lastLyrics.synced : null;
    if (!synced) {
      const cached = lyricsCacheGet(key);
      if (cached && cached.synced) synced = cached.synced;
      else if (cached && cached.plain) dockLrcSetPlain(key, cached.plain);
    }
    const hit = !!synced;
    if (hit) dock.lrcSettledKey = key;
    if (key === dock.lrcKey && hit === dock.lrcHit) {
      if (!hit) dockLrcEnsureFetch(tr, key);
      return;
    }
    dock.lrcKey = key;
    dock.lrcHit = hit;
    dock.lrc = hit ? parseLrc(synced).items.filter((x) => !x.gap && x.text) : [];
    dock.lrcIdx = -2;
    if (!hit) dockLrcEnsureFetch(tr, key);
  };
  let dockLrcFetchKey = '';
  let dockLrcPlainKey = '';
  const dockLrcSetPlain = (key, plain) => {
    if (dockLrcPlainKey === key) return;
    dockLrcPlainKey = key;
    const lines = String(plain || '').split('\n').map((x) => x.trim()).filter(Boolean);
    dock.lrcPlainAll = lines;
    dock.lrcSettledKey = key;
    dock.lrcPlain = lines.slice(0, 2);
    dock.lrcPlain.push('');
  };
  const dockLrcEnsureFetch = (tr, key) => {
    if (dockLrcFetchKey === key) return;
    dockLrcFetchKey = key;
    const artist = tr.a || '';
    const track = stripArtistPrefix(artist, tr.t || '');
    if (!artist || !track) { dock.lrcSettledKey = key; return; }
    let qs = 'artist=' + encodeURIComponent(artist) + '&track=' + encodeURIComponent(track);
    if (tr.d > 0) qs += '&duration=' + Math.round(tr.d);
    lyricsFetch(key, qs).then((res) => {
      if (dockLrcFetchKey !== key) return;

      dock.lrcSettledKey = key;
      if (!res || !res.ok || !res.j || res.j.found !== true) return;
      const synced = (typeof res.j.synced === 'string' && res.j.synced.trim()) ? res.j.synced : null;
      const plain = (typeof res.j.plain === 'string' && res.j.plain.trim()) ? res.j.plain : null;
      if (!synced && !plain) return;
      lyricsCachePut(key, synced, plain);
      if (dock.lrcKey === key && synced) {
        dock.lrcHit = true;
        dock.lrc = parseLrc(synced).items.filter((x) => !x.gap && x.text);
        dock.lrcIdx = -2;
      } else if (dock.lrcKey === key && plain) {
        dockLrcSetPlain(key, plain);
      }
    }, () => { });
  };

  const dockLyricSync = () => {
    if (!dockEls.dockLyrics) return;
    dockLrcRefresh();
    const cur = dock.audio ? (dock.audio.currentTime || 0) : 0;
    if (!dock.lrc.length) {
      if (dock.lrcPlain && dock.lrcPlain.length) {
        dockEls.dockLyrics.classList.remove('is-empty');
        dockEls.dockLyr1.textContent = dock.lrcPlain[0] || '';
        dockEls.dockLyr2.textContent = dock.lrcPlain[1] || '';
        dockEls.dockLyr1.classList.remove('is-active');
        if (dock.lrcBoxOpen && dock.lrcBoxKey !== dockLrcBoxKeyNow()) dockLyricsBoxSync(-1);
        return;
      }
      if (dock.lrcBoxOpen) {



        if (dock.lrcSettledKey === dock.lrcKey) dockLyricsBoxOpen(false);
        else dockLyricsBoxHold();
      }
      dockEls.dockLyrics.classList.add('is-empty');

      dockEls.dockLyr1.textContent = '';
      dockEls.dockLyr2.textContent = '';
      dock.lrcIdx = -2;
      return;
    }
    let a = -1;
    for (let i = 0; i < dock.lrc.length; i += 1) {
      if (cur >= dock.lrc[i].t) a = i; else break;
    }
    const ai = a >= 0 ? a : 0;
    const l1 = dock.lrc[ai];
    const l2 = dock.lrc[ai + 1];
    const changed = ai !== dock.lrcIdx;
    dock.lrcIdx = ai;
    dockEls.dockLyr1.textContent = l1 ? l1.text : '';
    dockEls.dockLyr2.textContent = l2 ? l2.text : '';
    dockEls.dockLyrics.classList.remove('is-empty');
    dockEls.dockLyr1.classList.toggle('is-active', a >= 0);
    if (dock.lrcBoxOpen && (changed || dock.lrcBoxKey !== dockLrcBoxKeyNow())) dockLyricsBoxSync(ai);
    if (changed && l1) {
      [dockEls.dockLyr1, dockEls.dockLyr2].forEach((n) => {
        n.classList.remove('is-adv');
        void n.offsetWidth;
        n.classList.add('is-adv');
      });
    }
  };











  let dockLrcBoxCloseT = 0;
  let dockLrcBoxUserScroll = 0;
  const dockLrcBoxKeyNow = () => dock.lrcKey + '|' + (dock.lrc.length
    ? 's' + dock.lrc.length : 'p' + (dock.lrcPlainAll || []).length);

  const dockLyricsBoxPlace = () => {
    if (!dockEls.dockLyricsBox || !dockEls.dock) return;



    const bottomCss = parseFloat(getComputedStyle(dockEls.dock).bottom) || 0;
    dockEls.dockLyricsBox.style.bottom = Math.round(bottomCss + dockEls.dock.offsetHeight + 10) + 'px';
  };

  const dockLyricsBoxFill = () => {
    const host = dockEls.dockLyricsBoxLines;
    if (!host) return;
    const lines = dock.lrc.length ? dock.lrc : (dock.lrcPlainAll || []);





    if (dock.lrcBoxOpen && host.offsetHeight > 40) {
      dockEls.dockLyricsBox.style.minHeight = 'min(' + dockEls.dockLyricsBox.offsetHeight + 'px, var(--msm-lyrbox-max))';
    }
    host.style.visibility = '';
    host.innerHTML = '';
    const frag = document.createDocumentFragment();
    lines.forEach((ln) => {
      const node = el('div', 'msm-lyricsbox__line');

      node.textContent = typeof ln === 'string' ? ln : String((ln && ln.text) || '');
      frag.appendChild(node);
    });
    host.appendChild(frag);
    host.scrollTop = 0;
    dock.lrcBoxKey = dockLrcBoxKeyNow();
    dock.lrcBoxIdx = -2;
  };

  const dockLyricsBoxMark = (idx, force) => {
    const host = dockEls.dockLyricsBoxLines;
    if (!host) return;
    if (idx === dock.lrcBoxIdx && !force) return;
    dock.lrcBoxIdx = idx;
    const kids = host.children;
    for (let i = 0; i < kids.length; i += 1) kids[i].classList.toggle('is-active', i === idx);
    const node = idx >= 0 ? kids[idx] : null;
    if (node && Date.now() - dockLrcBoxUserScroll > 4000) {
      const top = node.offsetTop - host.clientHeight / 2 + node.offsetHeight / 2;
      host.scrollTo({ top: Math.max(0, top), behavior: (force || prefersReducedMotion()) ? 'auto' : 'smooth' });
    }
  };

  const dockLyricsBoxSync = (idx) => {
    if (!dock.lrcBoxOpen) return;
    if (dock.lrcBoxKey !== dockLrcBoxKeyNow()) dockLyricsBoxFill();
    dockLyricsBoxMark(idx, false);
  };

  const dockLyricsBoxOpen = (open) => {
    const box = dockEls.dockLyricsBox;
    if (!box) return;
    window.clearTimeout(dockLrcBoxCloseT);
    if (!open) {
      if (!dock.lrcBoxOpen) return;
      dock.lrcBoxOpen = false;
      box.classList.remove('is-open');


      window.setTimeout(() => { if (!dock.lrcBoxOpen) dockLyricsBoxClear(); }, 300);
      return;
    }
    if (dock.lrcBoxOpen) return;

    if (!dockTrack() || !dockEls.dockLyrics || dockEls.dockLyrics.classList.contains('is-empty')) return;
    dock.lrcBoxOpen = true;
    dockLyricsBoxPlace();
    dockLyricSync();
    box.classList.add('is-open');
  };
  const dockLyricsBoxArmClose = () => {
    window.clearTimeout(dockLrcBoxCloseT);
    dockLrcBoxCloseT = window.setTimeout(() => dockLyricsBoxOpen(false), 220);
  };

  const dockLyricsBoxClear = () => {
    const host = dockEls.dockLyricsBoxLines;
    if (!host) return;
    host.innerHTML = '';
    if (dockEls.dockLyricsBox) dockEls.dockLyricsBox.style.minHeight = '';
    host.style.visibility = '';
    dock.lrcBoxKey = '';
    dock.lrcBoxIdx = -2;
  };

  const dockLyricsBoxHold = () => {




    const host = dockEls.dockLyricsBoxLines;
    if (host && host.children.length) host.style.visibility = 'hidden';
  };



  let dockTickOn = false;
  let dockPrewarmGate = 0;
  const dockTick = () => {
    if (!dockTickOn) return;
    const now = Date.now();
    if (now - dockPrewarmGate > 2000) {
      dockPrewarmGate = now;
      dockPrewarmNext();
    }
    if (!dock.scrub) dockLyricSync();
    if (dock.audio && !dock.scrub) dockRenderProgress();
    window.requestAnimationFrame(dockTick);
  };
  const dockTickStart = () => {
    if (dockTickOn) return;
    dockTickOn = true;
    window.requestAnimationFrame(dockTick);
  };



  const dockPanelOpen = (open) => {
    const was = els.body.classList.contains('msm-queue-open');
    els.body.classList.toggle('msm-queue-open', open);
    if (open) dockViewOnly = false;
    if (open && dockPromotedAt && Date.now() - dockPromotedAt < 5000) dockPromoteFlash();
    dockPromotedAt = 0;
    if (dockEls.btnQueue) dockEls.btnQueue.setAttribute('aria-expanded', open ? 'true' : 'false');
    if (open !== was) msmTrack(open ? 'queue_open' : 'queue_close', {});
    if (!open) { dockQueueFilterClear(false); dockMiniArm(); }
  };
  const dockPanelClose = () => dockPanelOpen(false);


  const dockMarkCurrent = () => {
    if (!dockEls.queueList) return;
    const cur = dock.guest ? -1 : dock.idx;
    Array.prototype.forEach.call(dockEls.queueList.children, (r) => {
      const i = Number(r.dataset.i);
      r.classList.toggle('is-current', i === cur);
      r.classList.toggle('is-paused', i === cur && !dock.playing);
    });
  };

  const dockRenderQueue = () => {
    if (!dockEls.queueList) return;
    const qlist = dockEls.queueList;


    const focusWas = (document.activeElement && qlist.contains(document.activeElement))
      ? { row: document.activeElement.closest('.msm-qrow'), cls: String(document.activeElement.className || '').split(' ')[0] }
      : null;
    const focusVid = focusWas && focusWas.row ? focusWas.row.dataset.v : '';
    qlist.innerHTML = '';


    if (dockDragState && dockDragState.row && !dockDragState.row.isConnected) dockDragState = null;



    if (dockQueueFilter && dock.items.length < 2) {
      dockQueueFilter = '';
      window.clearTimeout(dockQueueFilterTrackT);
      if (dockEls.queueSearch && dockEls.queueSearch.value) dockEls.queueSearch.value = '';
    }
    const words = dockQueueFilterWords();
    const filtering = words.length > 0;
    let shown = 0;
    const cur = dock.guest ? -1 : dock.idx;
    dock.items.forEach((tr, i) => {
      const li = el('li', 'msm-qrow' + (i === cur ? ' is-current' : '') + (i === cur && !dock.playing ? ' is-paused' : ''));
      li.dataset.i = String(i);
      li.dataset.v = String(tr.v || '');
      if (filtering) {
        const hit = dockQueueFilterMatches(tr, words);
        li.classList.toggle('is-filtered', !hit);
        if (hit) shown += 1;
      }


      const rowTitle = escHtml(dockDisplayTitle(tr));
      const rowArtist = escHtml(tr.a || '');
      li.innerHTML = ''
        + '<span class="msm-qrow__grip" aria-hidden="true">' + DOCK_GRIP_SVG + '</span>'
        + '<button class="msm-qrow__art" type="button" aria-label="' + T.openCardAria + '" title="' + T.openCardAria + '"><img src="' + escHtml(safeUrl(tr.art) || '/assets/art-placeholder.svg') + '" alt="" loading="lazy"></button>'
        + '<button class="msm-qrow__meta" type="button" aria-label="' + rowTitle + ' - ' + rowArtist + '"><span class="msm-qrow__t">' + rowTitle + '</span><span class="msm-qrow__a">' + rowArtist + '</span></button>'
        + '<span class="msm-qrow__side">'
        + '<span class="msm-qrow__eq" aria-hidden="true"><span class="msm-qrow__eqbar"></span><span class="msm-qrow__eqbar"></span><span class="msm-qrow__eqbar"></span><span class="msm-qrow__eqbar"></span></span>'
        + '<span class="msm-qrow__d">' + (tr.d ? dockFmt(tr.d) : '') + '</span>'
        + '<button class="msm-qrow__del" type="button" aria-label="' + T.removeQueueRow + '"><svg viewBox="0 0 14 14" aria-hidden="true"><path d="M2.5 2.5l9 9M11.5 2.5l-9 9" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg></button>'
        + '</span>';
      li.addEventListener('click', () => {
        if (dockDragState || Date.now() - dockSuppressClick < 350) return;
        play('tap');
        msmTrack('queue_pick', { pos: i });


        if (i === dock.idx && !dock.guest) {
          const tr0 = dockTrack();
          if (!dock.audio || !tr0 || dock.videoId !== tr0.v) dockLoad(tr0 ? tr0.v : '', true);
          else dockPlay(true);
          dockMarkCurrent();
        } else {
          dockSetIndex(i, true);
        }
        cardOpenDuringSearch();
        if (!historyFlyBusy) { queuePlayArm = false; historyOpen(tr, null, { queue: true }); }
      });
      li.querySelector('.msm-qrow__del').addEventListener('click', (e) => {
        e.stopPropagation();
        dockSuppressClick = Date.now();

        dockDeleteAsk(tr, e.currentTarget);
      });

      dockAttachRowDrag(li, i);
      qlist.appendChild(li);
    });

    if (!dock.items.length && dock.guest && !filtering) {
      const empty = el('li', 'msm-queue__none');
      empty.textContent = T.queueEmptyHint;
      qlist.appendChild(empty);
    }
    qlist.classList.toggle('is-filtering', filtering);
    if (filtering && !shown) {
      const none = el('li', 'msm-queue__none');
      none.textContent = T.queueFindNone;
      qlist.appendChild(none);
    }
    if (dockEls.queueSub) {
      dockEls.queueSub.textContent = filtering
        ? dockQueueFilterText(shown, dock.items.length)
        : dockQueueSubText(dock.items.length);
    }
    if (dockEls.queueFind) dockEls.queueFind.classList.toggle('is-hidden', dock.items.length < 2);
    if (focusVid && focusWas.cls) {
      const again = qlist.querySelector('.msm-qrow[data-v="' + CSS.escape(focusVid) + '"] .' + focusWas.cls);
      if (again) { try { again.focus({ preventScroll: true }); } catch (e) { } }
    }
  };



  const dockQueueRowGone = (videoId) => {
    const list = dockEls.queueList;
    if (!list || typeof list.querySelector !== 'function') return { node: null, nextVid: null };
    const node = list.querySelector('.msm-qrow[data-v="' + CSS.escape(videoId) + '"]');
    const next = node ? node.nextElementSibling : null;
    const clone = (node && typeof node.cloneNode === 'function') ? node.cloneNode(true) : null;
    return { node: clone, nextVid: (next && next.dataset && next.dataset.v) || null };
  };

  const dockQueueRowExit = (gone, nextVid) => {
    try {
      const list = dockEls.queueList;
      if (!gone || !list || !list.isConnected || prefersReducedMotion()) return;
      if (typeof gone.animate !== 'function') return;
      const ghost = gone;
      ghost.className = 'msm-qrow_ghost is-exiting';
      ghost.removeAttribute('data-v');
      ghost.removeAttribute('data-i');
      ghost.setAttribute('aria-hidden', 'true');
      if ('inert' in ghost) ghost.inert = true;
      ghost.style.boxSizing = 'border-box';
      ghost.style.overflow = 'hidden';
      const anchor = (nextVid != null && typeof list.querySelector === 'function')
        ? list.querySelector('.msm-qrow[data-v="' + CSS.escape(nextVid) + '"]') : null;
      list.insertBefore(ghost, anchor || null);
      const cs = getComputedStyle(ghost);
      const anim = ghost.animate([
        { height: ghost.getBoundingClientRect().height + 'px', paddingTop: cs.paddingTop, paddingBottom: cs.paddingBottom, opacity: '1', transform: 'none' },
        { height: '0px', paddingTop: '0px', paddingBottom: '0px', opacity: '0', transform: 'translateX(16px)' },
      ], { duration: 220, easing: EXIT_EASE, fill: 'forwards' });
      const done = () => { ghost.remove(); };
      anim.onfinish = done;
      anim.oncancel = done;
    } catch (e) {  }
  };

  const dockEvictQueueRow = (videoId) => {
    const i = dock.items.findIndex((x) => x && x.v === videoId);
    if (i < 0) {

      if (!dock.guest || dock.guest.v !== videoId) return;
      dock.guest = null;
      if (!dock.items.length) { dockHideAll(); return; }
      dockSetIndex(dock.idx + 1, true);
      return;
    }
    const wasCurrent = i === dock.idx;
    const gone = dockQueueRowGone(videoId);
    dock.items.splice(i, 1);
    if (!dock.items.length) { dockHideAll(); return; }
    if (i < dock.idx) dock.idx -= 1;
    else if (wasCurrent) {
      dock.idx = Math.min(dock.idx, dock.items.length - 1);
      const nt = dockTrack();
      if (nt && dock.videoId === videoId) dockLoad(nt.v, true);
    }
    dockRenderDock();
    dockRenderQueue();
    dockQueueRowExit(gone.node, gone.nextVid);
    dockQueueSave();
  };



  let dockDragState = null;
  let dockSuppressClick = 0;

  function dockAttachRowDrag(row, idx) {
    const grip = row.querySelector('.msm-qrow__grip');
    const qlist = dockEls.queueList;
    grip.addEventListener('pointerdown', (e) => {
      if (e.button !== 0 && e.pointerType === 'mouse') return;
      if (dockQueueFilter) return;
      e.preventDefault();
      const rows = Array.prototype.slice.call(qlist.children);
      dockDragState = {
        row: row, i: idx, j: idx, startY: e.clientY, dy: 0, h: row.offsetHeight,
        moved: false, pid: e.pointerId,
        tops: rows.map((r) => r.getBoundingClientRect().top),
      };
      try { grip.setPointerCapture(e.pointerId); } catch (err) { }
    });
    grip.addEventListener('pointermove', (e) => {
      const d = dockDragState;
      if (!d || d.row !== row) return;
      d.dy = e.clientY - d.startY;
      if (!d.moved && Math.abs(d.dy) > 6) {
        d.moved = true;
        row.classList.add('is-dragging');
      }
      if (!d.moved) return;
      row.style.transform = 'translateY(' + d.dy + 'px) scale(1.02)';
      const spacing = d.tops.length > 1 ? d.tops[1] - d.tops[0] : d.h;
      const rel = d.tops[d.i] + d.dy - d.tops[0];
      const j = Math.max(0, Math.min(d.tops.length - 1, Math.round(rel / spacing)));
      if (j !== d.j) {
        d.j = j;
        Array.prototype.forEach.call(qlist.children, (r, k) => {
          if (r === row) return;
          let shift = 0;
          if (d.i < d.j && k > d.i && k <= d.j) shift = -d.h;
          if (d.i > d.j && k >= d.j && k < d.i) shift = d.h;
          if (shift) {
            r.classList.remove('is-shifting');
            void r.offsetWidth;
            r.classList.add('is-shifting');
            r.style.transform = 'translateY(' + shift + 'px)';
          } else {
            r.classList.remove('is-shifting');
            r.style.transform = '';
          }
        });
      }
    });
    const finish = () => {
      const d = dockDragState;
      if (!d || d.row !== row) return;
      dockDragState = null;
      if (!d.moved) {
        dockSuppressClick = Date.now();
        try { grip.releasePointerCapture(d.pid); } catch (err) { }
        return;
      }
      dockSuppressClick = Date.now();
      const from = d.i;
      const to = d.j;
      try { grip.releasePointerCapture(d.pid); } catch (err) { }
      if (to === from) {
        row.style.transform = '';
        row.classList.remove('is-dragging');
        dockClearShifts();
        return;
      }
      const moved = dock.items.splice(from, 1)[0];
      dock.items.splice(to, 0, moved);
      if (dock.idx === from) dock.idx = to;
      else if (from < dock.idx && to >= dock.idx) dock.idx -= 1;
      else if (from > dock.idx && to <= dock.idx) dock.idx += 1;
      play('tap');
      msmTrack('queue_reorder', { from: from, to: to });
      dockRenderQueue();
      const fresh = dockEls.queueList.children[to];
      if (fresh) {
        fresh.classList.add('is-settling', 'is-dragging');
        fresh.style.transform = 'translateY(' + (d.dy - (to - from) * d.h) + 'px) scale(1.02)';
        void fresh.offsetWidth;
        fresh.style.transform = '';
        window.setTimeout(() => { fresh.classList.remove('is-settling', 'is-dragging'); }, 400);
      }
      dockRenderDock();
      dockQueueSave();
    };
    grip.addEventListener('pointerup', finish);
    grip.addEventListener('pointercancel', finish);
  }

  const dockClearShifts = () => {
    if (!dockEls.queueList) return;
    Array.prototype.forEach.call(dockEls.queueList.children, (r) => {
      r.classList.remove('is-shifting');
      r.style.transform = '';
    });
  };



  let dockPrewarmEl = null;
  let dockPrewarmVid = '';
  const dockPrewarmNext = () => {
    if (!dock.playing || !dock.items.length) return;
    if (dock.repeat === 2) return;
    const tr = dockTrack();
    const d = dockDurOf();
    const left = d - (dock.audio ? dock.audio.currentTime : 0);
    if (!tr || d <= 0 || left > 60) return;
    let ni = (dock.idx + 1) % dock.items.length;
    if (dock.repeat === 0 && dock.idx === dock.items.length - 1) return;
    const next = dock.items[ni];
    if (!next || !next.v || next.v === dockPrewarmVid) return;
    if (dockPrewarmVid === next.v) return;
    dockPrewarmVid = next.v;
    try {
      if (!dockPrewarmEl) dockPrewarmEl = el('audio');
      dockPrewarmEl.pause();
      dockPrewarmEl.preload = 'auto';
      dockPrewarmEl.volume = 0;
      dockPrewarmEl.src = '/api/stream/' + encodeURIComponent(next.v);
    } catch (e) { }
  };

  let dockMiniTimer = 0;
  let dockHover = false;
  const dockMiniCancel = () => {
    if (dockMiniTimer) { window.clearTimeout(dockMiniTimer); dockMiniTimer = 0; }
  };
  const dockMiniArm = () => {
    dockMiniCancel();
    if (prefersReducedMotion()) return;
    dockMiniTimer = window.setTimeout(() => {
      dockMiniTimer = 0;
      if (dock.scrub || dockHover || els.body.classList.contains('msm-queue-open')) return;
      els.body.classList.add('msm-dock-mini');
    }, 8000);
  };
  let dockActivityT = 0;
  const dockActivity = () => {
    const now = Date.now();
    if (now - dockActivityT < 900) return;
    dockActivityT = now;
    if (dockMiniTimer) dockMiniArm();
  };
  document.addEventListener('pointermove', dockActivity, { passive: true });
  document.addEventListener('pointerdown', dockActivity, { passive: true });
  document.addEventListener('keydown', dockActivity);
  const dockExpand = () => {
    els.body.classList.remove('msm-dock-mini');
    dockMiniArm();
  };

  const dockCacheHitBeacon = () => {
    window.setTimeout(() => {
      try {
        const src = a_current_src();
        if (!src || src.indexOf('/api/stream/') < 0) return;
        const vid = src.split('/api/stream/')[1].split(/[?#]/)[0];
        const entries = performance.getEntriesByName(src, 'resource');
        const cached = entries.some((e) => e.transferSize === 0 && e.decodedBodySize > 0);
        if (!cached) return;
        fetch('/api/stream/' + encodeURIComponent(vid) + '/hit', { method: 'POST', keepalive: true }).catch(() => { });
      } catch (e) { }
    }, 1200);
  };
  const a_current_src = () => (dock.audio && (dock.audio.currentSrc || dock.audio.src)) || '';

  const dockMediaSession = () => {
    if (!('mediaSession' in navigator)) return;
    const tr = dockTrack();
    if (!tr) return;
    try {
      navigator.mediaSession.metadata = new MediaMetadata({
        title: dockDisplayTitle(tr),
        artist: tr.a || '',
        album: '',
        artwork: tr.art ? [{ src: tr.art, sizes: '512x512', type: 'image/jpeg' }] : [],
      });
    } catch (e) { }
  };



  const dockApplyLang = () => {
    const badge = document.getElementById('langBadge');
    if (badge) badge.textContent = lang.toUpperCase();
    const d = document.getElementById('dock');
    if (d) d.setAttribute('aria-label', T.dockRegion);
    const q = document.getElementById('queuePanel');
    if (q) q.setAttribute('aria-label', T.queueRegion);
    const qt = q ? q.querySelector('.msm-queue__title') : null;
    if (qt) qt.textContent = T.queueRegion;
    if (dockEls.queueClose) dockEls.queueClose.setAttribute('aria-label', T.queueClose);
    if (dockEls.queueSearch) {
      dockEls.queueSearch.setAttribute('placeholder', T.queueFindPlaceholder);
      dockEls.queueSearch.setAttribute('aria-label', T.queueFindPlaceholder);
    }
    if (dockEls.queueSearchClear) dockEls.queueSearchClear.setAttribute('aria-label', T.queueFindClear);
    if (dockEls.btnDl) dockEls.btnDl.setAttribute('aria-label', T.playerDownload);
    const searchChipNode = document.getElementById('searchChip');
    if (searchChipNode) searchChipNode.setAttribute('aria-label', T.searchChipAria);
    if (dockEls.btnQueue) dockEls.btnQueue.setAttribute('aria-label', T.queueRegion);
    if (dockEls.btnPrev) dockEls.btnPrev.setAttribute('aria-label', T.prevTrack);
    if (dockEls.btnNext) dockEls.btnNext.setAttribute('aria-label', T.nextTrack);
    if (dockEls.dockCover) dockEls.dockCover.setAttribute('aria-label', T.openCardAria);
    if (dockEls.dockMeta) dockEls.dockMeta.setAttribute('aria-label', T.openCardAria);
    if (dockEls.dockTrack) dockEls.dockTrack.setAttribute('aria-label', T.seekAria);
    dockRenderDock();
    dockRenderQueue();
  };



  const dockSeedItems = () => {
    try {
      const raw = storage.get(QUEUE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (parsed && (parsed.v === 1 || parsed.v === 2) && Array.isArray(parsed.items)) {
          let items = parsed.items
            .filter((x) => x && typeof x.v === 'string')
            .map((x) => ({ v: x.v, t: pickStr(x.t), a: pickStr(x.a), art: pickStr(x.art), d: Number(x.d) || 0 }));
          const wasCur = items[parsed.idx | 0];


          const migrate = parsed.v !== 2;
          if (migrate) {
            const liked = {};
            historyLoad().forEach((x) => { liked[x.v] = true; });
            items = items.filter((x) => liked[x.v]);
          }
          dock.items = items;

          const at = wasCur ? items.findIndex((x) => x.v === wasCur.v) : -1;
          dock.idx = at >= 0 ? at : Math.min(Math.max(-1, parsed.idx | 0), items.length - 1);
          dock.repeat = Math.min(3, Math.max(0, parsed.repeat | 0));

          if (migrate) dockQueueSave();
          return;
        }
      }
    } catch (e) { }
    const hist = historyLoad();
    dock.items = hist.filter((x) => x && x.v).slice(0, 30).map((x) => ({ v: x.v, t: x.t || '', a: x.a || '', art: x.art || '', d: 0 }));
    dock.idx = dock.items.length ? 0 : -1;
  };

  const initDock = () => {
    ['dock', 'dockCover', 'dockMeta', 'dockT', 'dockA', 'dockLyrics', 'dockLyr1', 'dockLyr2',
      'btnRepeat', 'repIco', 'repBadge', 'btnPrev', 'btnPlay', 'btnNext', 'btnQueue',
      'dockTrack', 'dockFill', 'dockThumb', 'tCur', 'tDur',
      'qscrim', 'queuePanel', 'queueClose', 'queueSub', 'queueList', 'miniDock', 'miniArt', 'btnDl',
      'queueFind', 'queueSearch', 'queueSearchClear', 'dockLyricsBox', 'dockLyricsBoxLines'].forEach((id) => {
      dockEls[id] = document.getElementById(id);
    });
    if (!dockEls.dock) return;

    dockSeedItems();
    dockReady = true;

    state.playerStart = () => { dockPlay(false); };
    state.playerSnapshot = () => ({ time: dock.audio ? (dock.audio.currentTime || 0) : 0, playing: dock.playing });

    dockEls.btnPlay.addEventListener('click', () => {
      play('tap');
      const tr = dockTrack();
      if (!tr) return;
      if (!dock.audio || dock.videoId !== tr.v) {
        dockLoad(tr.v, true);
        return;
      }
      if (dock.audio.paused || dock.audio.ended) {
        if (dock.audio.currentTime >= dockDurOf() - 1) { try { dock.audio.currentTime = 0; } catch (e) { } }
        dockPlay(true);
      } else {
        dockPause();
      }
    });
    dockEls.btnNext.addEventListener('click', () => { play('tap'); dockStep(1, 'tap'); });
    dockEls.btnPrev.addEventListener('click', () => { play('tap'); dockStep(-1, 'tap'); });
    dockEls.btnRepeat.addEventListener('click', () => {
      play('tap');
      dock.repeat = (dock.repeat + 1) % 4;
      msmTrack('repeat_mode', { mode: ['off', 'all', 'one', 'shuffle'][dock.repeat] });
      dockRenderDock();
      dockQueueSave();
    });

    const seek = dockEls.dockTrack;
    const seekPreview = (clientX) => {
      const r = seek.getBoundingClientRect();
      const k = Math.max(0, Math.min(1, (clientX - r.left) / (r.width || 1)));
      const d = dockDurOf();
      seek.style.setProperty('--p', k);
      if (dockEls.dockFill) dockEls.dockFill.style.setProperty('--p', k);
      if (dockEls.dockThumb) dockEls.dockThumb.style.setProperty('--p', k);
      if (dockEls.tCur) dockEls.tCur.textContent = dockFmt(k * d);
    };
    const seekCommit = (clientX) => {
      const r = seek.getBoundingClientRect();
      const k = Math.max(0, Math.min(1, (clientX - r.left) / (r.width || 1)));
      const d = dockDurOf();
      if (dock.audio && d > 0) {
        try { dock.audio.currentTime = k * d; } catch (e) { }
      }
      msmTrack('dock_seek', { by: 'slider' });
      dockRenderProgress();
      dockLyricSync();
    };
    seek.addEventListener('pointerdown', (e) => {
      dock.scrub = true;
      seek.classList.add('is-drag');
      try { seek.setPointerCapture(e.pointerId); } catch (err) { }
      seekPreview(e.clientX);
    });
    seek.addEventListener('pointermove', (e) => { if (dock.scrub) seekPreview(e.clientX); });
    const seekEnd = (e) => {
      if (!dock.scrub) return;
      dock.scrub = false;
      seek.classList.remove('is-drag');
      try { seek.releasePointerCapture(e.pointerId); } catch (err) { }
      seekCommit(e.clientX);
    };
    seek.addEventListener('pointerup', seekEnd);
    seek.addEventListener('pointercancel', seekEnd);
    seek.addEventListener('keydown', (e) => {
      const step = e.shiftKey ? 30 : 5;
      const d = dockDurOf();
      let next = null;
      if (e.key === 'ArrowRight') next = (dock.audio ? dock.audio.currentTime : 0) + step;
      else if (e.key === 'ArrowLeft') next = (dock.audio ? dock.audio.currentTime : 0) - step;
      else if (e.key === 'Home') next = 0;
      else if (e.key === 'End') next = d - 1;
      if (next === null) return;
      e.preventDefault();
      const t = Math.max(0, Math.min(Math.max(0, d - 1), next));
      if (dock.audio) { try { dock.audio.currentTime = t; } catch (err) { } }
      msmTrack('dock_seek', { by: 'keyboard' });
      dockRenderProgress();
      dockLyricSync();
    });

    dockEls.dockCover.addEventListener('click', () => {
      play('tap');
      msmTrack('dock_open_card', {});
      dockPanelClose();
      cardOpenDuringSearch();
      const tr = dockTrack();
      if (tr && !historyFlyBusy) { queuePlayArm = false; historyOpen(tr, null, { queue: true, live: dockIsGuest(tr) }); }
    });
    dockEls.dockMeta.addEventListener('click', () => {
      play('tap');
      cardOpenDuringSearch();
      const tr = dockTrack();
      if (tr && !historyFlyBusy) { queuePlayArm = false; historyOpen(tr, null, { queue: true, live: dockIsGuest(tr) }); }
    });
    dockEls.dockMeta.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        cardOpenDuringSearch();
        const tr = dockTrack();
        if (tr && !historyFlyBusy) { queuePlayArm = false; historyOpen(tr, null, { queue: true, live: dockIsGuest(tr) }); }
      }
    });


    const btnVol = document.getElementById('btnVol');
    const volWrap = document.getElementById('dockVolWrap');
    const volRange = document.getElementById('dockVol');
    if (btnVol && volWrap && volRange) {
      const volPaint = () => {
        const pct = Math.round(clampVol(volume) * 100);
        volRange.value = String(pct);
        volRange.style.setProperty('--val', pct + '%');
        btnVol.classList.toggle('is-muted', pct === 0);
        btnVol.setAttribute('aria-label', T.volumeLabel + ': ' + (pct === 0 ? T.volumeMuted : pct + '%'));
      };
      const volClose = () => { volWrap.classList.remove('is-open'); btnVol.setAttribute('aria-expanded', 'false'); };
      document.addEventListener('pointerdown', (e) => {
        if (!volWrap.classList.contains('is-open')) return;
        if (!volWrap.contains(e.target) && !btnVol.contains(e.target)) volClose();
      });
      document.addEventListener('keydown', (e) => {
        if (e.key !== 'Escape' || e.repeat || !volWrap.classList.contains('is-open')) return;
        e.preventDefault();
        e.stopImmediatePropagation();
        volClose();
        try { btnVol.focus({ preventScroll: true }); } catch (err) { }
      }, true);
      btnVol.addEventListener('click', () => {
        play('tap');
        const open = !volWrap.classList.contains('is-open');
        volWrap.classList.toggle('is-open', open);
        btnVol.setAttribute('aria-expanded', open ? 'true' : 'false');
      });
      volRange.addEventListener('input', () => {
        volume = clampVol(Number(volRange.value) / 100);
        try { storage.set(VOLUME_KEY, String(volume)); } catch (e) { }
        if (dock.audio) { earlyFadeStop(); dock.audio.volume = volume; }
        volPaint();
      });
      volRange.addEventListener('change', () => msmTrack('volume_set', { v: Math.round(volume * 100) }));
      volPaint();
    }


    const btnSimilar = document.getElementById('btnSimilar');
    if (btnSimilar) btnSimilar.addEventListener('click', () => {
      const tr = dockTrack();
      if (!tr || !tr.v || state.verdictBusy) return;
      play('tap');
      msmTrack('similar_click', { from: 'dock' });
      dockPanelClose();
      const base = tr.a ? dockDisplayTitle(tr) + ' - ' + tr.a : tr.t;

      doSearch(T.similarPrefix + base, similarOptions({ videoId: tr.v, artist: tr.a || '', title: tr.t || '' }));
    });

    if (dockEls.btnDl) dockEls.btnDl.addEventListener('click', (e) => {
      e.preventDefault();
      msmTrack('download_click', {});
      const href = dockEls.btnDl.getAttribute('href') || '';
      if (!href) return;
      const dlState = dockEls.btnDl;
      dlState.classList.add('is-busy');
      fetch(href).then((r) => {
        if (!r.ok) throw new Error(String(r.status));
        const cd = r.headers.get('content-disposition') || '';
        const m = /filename\*=utf-8''([^;]+)/.exec(cd) || /filename="?([^";]+)"?/.exec(cd);
        const name = m ? decodeURIComponent(m[1]) : 'track.m4a';
        return r.blob().then((b) => {
          const u = URL.createObjectURL(b);
          const a = el('a', '');
          a.href = u;
          a.download = name;
          document.body.appendChild(a);
          a.click();
          window.setTimeout(() => { a.remove(); URL.revokeObjectURL(u); }, 4000);
        });
      }).catch(() => {
        toast(T.playerNoAudio);
      }).then(() => { dlState.classList.remove('is-busy'); });
    });
    dockEls.btnQueue.addEventListener('click', () => {
      play('tap');
      dockPanelOpen(!els.body.classList.contains('msm-queue-open'));
    });
    dockEls.queueClose.addEventListener('click', () => { play('tap'); dockPanelClose(); });
    dockEls.qscrim.addEventListener('click', () => dockPanelClose());

    if (dockEls.dockLyrics && dockEls.dockLyricsBox && window.matchMedia('(hover: hover)').matches) {
      dockEls.dockLyrics.addEventListener('pointerenter', (e) => {
        if (e.pointerType === 'touch') return;
        dockLyricsBoxOpen(true);
      });
      dockEls.dockLyrics.addEventListener('pointerleave', () => {
        if (dock.lrcBoxOpen) dockLyricsBoxArmClose();
      });

      dockEls.dockLyricsBox.addEventListener('pointerenter', () => {
        window.clearTimeout(dockLrcBoxCloseT);
        dockHover = true;
        dockExpand();
      });
      dockEls.dockLyricsBox.addEventListener('pointerleave', () => {
        dockHover = false;
        dockMiniArm();
        if (dock.lrcBoxOpen) dockLyricsBoxArmClose();
      });
      if (dockEls.dockLyricsBoxLines) {
        const userScroll = () => { dockLrcBoxUserScroll = Date.now(); };
        ['wheel', 'touchmove', 'pointerdown'].forEach((name) => {
          dockEls.dockLyricsBoxLines.addEventListener(name, userScroll, { passive: true });
        });
      }
      window.addEventListener('resize', () => { if (dock.lrcBoxOpen) dockLyricsBoxPlace(); });
    }


    if (dockEls.queueSearch) {
      dockEls.queueSearch.addEventListener('input', () => {
        dockQueueFilter = (dockEls.queueSearch.value || '').trim().toLowerCase();
        dockRenderQueue();
        window.clearTimeout(dockQueueFilterTrackT);
        dockQueueFilterTrackT = window.setTimeout(() => {
          const words = dockQueueFilterWords();

          if (!words.length) return;
          msmTrack('queue_filter', {
            q_len: dockQueueFilter.length,
            hits: dock.items.filter((tr) => dockQueueFilterMatches(tr, words)).length,
            total: dock.items.length,
          });
        }, 600);
      });
      dockEls.queueSearch.addEventListener('keydown', (e) => {

        if (e.key === 'Enter' && !e.isComposing) { e.preventDefault(); dockEls.queueSearch.blur(); }
      });
    }
    if (dockEls.queueSearchClear) {
      dockEls.queueSearchClear.addEventListener('click', () => {
        play('tap');
        dockQueueFilterClear(true);
      });
    }
    document.addEventListener('keydown', (e) => {
      if (e.key !== 'Escape' || e.repeat) return;



      if (els.body.querySelector('.msm-dialog')) return;
      if (els.body.classList.contains('msm-queue-open')) {
        e.stopImmediatePropagation();


        if (dockEls.queueSearch && e.target === dockEls.queueSearch && String(dockEls.queueSearch.value || '').trim()) {
          e.preventDefault();
          dockQueueFilterClear(true);
          return;
        }
        dockPanelClose();
        if (dockEls.btnQueue) { try { dockEls.btnQueue.focus({ preventScroll: true }); } catch (err) { } }
      }
    }, true);

    if (dockEls.miniDock) {
      dockEls.miniDock.addEventListener('click', () => { play('tap'); dockExpand(); });
      dockEls.miniDock.addEventListener('pointerenter', () => { if (window.matchMedia('(hover: hover)').matches) dockExpand(); });
      dockEls.miniDock.addEventListener('focus', dockExpand);
    }
    if (dockEls.dock) {
      dockEls.dock.addEventListener('pointerenter', () => { dockHover = true; dockExpand(); });
      dockEls.dock.addEventListener('pointerleave', () => { dockHover = false; dockMiniArm(); });
      dockEls.dock.addEventListener('pointerdown', dockExpand, true);
      dockEls.dock.addEventListener('focusin', dockExpand);
    }

    if ('mediaSession' in navigator) {
      try {
        navigator.mediaSession.setActionHandler('play', () => dockPlay(true));
        navigator.mediaSession.setActionHandler('pause', () => dockPause());
        navigator.mediaSession.setActionHandler('previoustrack', () => dockStep(-1, 'media'));
        navigator.mediaSession.setActionHandler('nexttrack', () => dockStep(1, 'media'));
        navigator.mediaSession.setActionHandler('seekto', (d) => {
          if (dock.audio && d && typeof d.seekTime === 'number') {
            try { dock.audio.currentTime = Math.max(0, d.seekTime); } catch (e) { }
            dockRenderProgress();
          }
        });
      } catch (e) { }
    }

    if (dock.items.length) {
      dockShow();
      dockRenderDock();
      dockRenderQueue();
      dockRenderProgress();
      dockTickStart();
    }
    window.addEventListener('pagehide', dockHandoff);
    window.addEventListener('storage', dockHandoffOtherTab);
    dockHandoffResume();
    dockApplyLang();
  };

  const dockDurOf = () => {
    const tr = dockTrack();
    const d = dock.dur || (tr ? tr.d : 0);
    if (dock.audio && isFinite(dock.audio.duration) && dock.audio.duration > 0) return dock.audio.duration;
    return d || 0;
  };

  const INFO_PAGES = ['/about', '/author', '/contact', '/privacy'];
  const infoCache = new Map();
  let infoOpen = null;
  let infoBusy = false;
  let infoQueued = null;
  let infoMainPath = '/';
  let infoMainHead = { title: '', desc: '', canonical: '' };

  const infoPathOf = (href) => {
    if (!href) return '';
    try {
      const u = new URL(href, window.location.href);
      if (u.origin !== window.location.origin) return '';
      const p = u.pathname.replace(/\/+$/, '') || '/';
      if (INFO_PAGES.indexOf(p) >= 0) return p;
      return (p === '/' || p === '/ru') ? '/' : '';
    } catch (e) { return ''; }
  };

  const infoFetch = async (path) => {
    if (!infoCache.has(path)) {
      const r = await fetch(path, { headers: { Accept: 'text/html' }, credentials: 'same-origin' });
      if (!r.ok) throw new Error('info page ' + r.status);
      infoCache.set(path, await r.text());
    }
    const doc = new DOMParser().parseFromString(infoCache.get(path), 'text/html');
    const attr = (sel, name) => {
      const node = doc.querySelector(sel);
      return node ? (node.getAttribute(name) || '') : '';
    };
    const main = doc.querySelector('main.msm-page');
    if (!main) throw new Error('info page without main');
    return {
      header: doc.querySelector('header.msm-top'),
      main,
      styles: Array.prototype.slice.call(doc.querySelectorAll('style')),
      title: (doc.querySelector('title') || {}).textContent || '',
      desc: attr('meta[name="description"]', 'content'),
      canonical: attr('link[rel="canonical"]', 'href'),
    };
  };

  const infoBuild = (page, path) => {
    const sheet = el('div', 'msm-infosheet');
    sheet.dataset.page = path.slice(1);
    page.styles.forEach((st) => { sheet.appendChild(document.adoptNode(st)); });
    if (page.header) { page.header.lang = 'en'; sheet.appendChild(document.adoptNode(page.header)); }
    page.main.lang = 'en';
    sheet.appendChild(document.adoptNode(page.main));
    return sheet;
  };

  const infoHead = (head) => {
    if (head.title) document.title = head.title;
    const desc = document.querySelector('meta[name="description"]');
    if (desc && head.desc) desc.setAttribute('content', head.desc);
    const canon = document.querySelector('link[rel="canonical"]');
    if (canon && head.canonical) canon.setAttribute('href', head.canonical);
  };

  const infoDismiss = (node, instant) => {
    if (!node || !node.parentNode) return;
    if (instant || prefersReducedMotion()) { node.remove(); return; }
    node.classList.add('is-leaving');
    node.setAttribute('aria-hidden', 'true');
    window.setTimeout(() => { node.remove(); }, 280);
  };

  const infoShow = async (path, push) => {
    if (infoBusy) {
      infoQueued = { path, push };
      return;
    }
    if (infoOpen && infoOpen.path === path) return;
    infoBusy = true;
    let page;
    try {
      page = await infoFetch(path);
    } catch (e) {
      infoBusy = false;
      window.location.href = path;
      return;
    }
    const sheet = infoBuild(page, path);
    const prev = infoOpen;
    infoOpen = { path, el: sheet, head: { title: page.title, desc: page.desc, canonical: page.canonical } };
    document.body.appendChild(sheet);
    infoWire(sheet);
    els.body.classList.add('msm-info-open');
    infoHead(infoOpen.head);
    if (push) window.history.pushState({ msmInfo: path }, '', path);
    if (prev) infoDismiss(prev.el, true);
    dockPanelClose();
    syncThemeBtns();
    syncSoundBtn();
    play('whoosh_up');
    msmTrack('info_open', { page: path.slice(1) });
    if (!prefersReducedMotion()) sheet.classList.add('is-entering');
    const main = sheet.querySelector('main.msm-page');
    if (main) main.scrollTop = 0;
    infoBusy = false;
    const heading = sheet.querySelector('h1');
    if (heading) {
      heading.setAttribute('tabindex', '-1');
      if (window.matchMedia('(hover: hover)').matches) { try { heading.focus({ preventScroll: true }); } catch (e) { } }
    }
    const queued = infoQueued;
    infoQueued = null;
    if (queued) infoShow(queued.path, queued.push);
  };

  const infoHide = (push) => {
    if (!infoOpen) return;
    const cur = infoOpen;
    infoOpen = null;
    infoDismiss(cur.el, false);
    els.body.classList.remove('msm-info-open');
    infoHead({ title: T.pageTitle, desc: T.metaDescription, canonical: infoMainHead.canonical });
    if (push) window.history.pushState({ msmMain: true }, '', infoMainPath);
    play('whoosh_down');
    msmTrack('info_close', { page: cur.path.slice(1) });
    if (window.matchMedia('(hover: hover)').matches) { try { els.input.focus({ preventScroll: true }); } catch (e) { } }
  };

  const infoWire = (sheet) => {
    sheet.addEventListener('click', (e) => {
      const factBtn = e.target.closest('.msm-card__fact-title');
      if (factBtn) {
        const fact = factBtn.closest('.msm-card__fact');
        if (fact) {
          const open = !fact.classList.toggle('is-collapsed');
          factBtn.setAttribute('aria-expanded', open ? 'true' : 'false');
        }
        return;
      }
      if (e.target.closest('.msm-iconbtn_theme')) { toggleTheme(); return; }
      if (e.target.closest('.msm-iconbtn_sound')) { toggleSound(); return; }
      if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      const a = e.target.closest('a[href]');
      if (!a) return;
      const target = infoPathOf(a.getAttribute('href'));
      if (!target) return;
      e.preventDefault();
      if (target === '/') infoHide(true);
      else infoShow(target, true);
    });
  };

  const initInfoNav = () => {
    const bootPath = infoPathOf(window.location.pathname);
    infoMainPath = (bootPath && bootPath !== '/') ? '/' : (window.location.pathname + window.location.search + window.location.hash);
    const canon = document.querySelector('link[rel="canonical"]');
    const desc = document.querySelector('meta[name="description"]');
    infoMainHead = {
      title: document.title,
      desc: desc ? (desc.getAttribute('content') || '') : '',
      canonical: canon ? (canon.getAttribute('href') || '') : '',
    };
    const nav = document.querySelector('.msm-pagelinks');
    if (nav) {
      nav.addEventListener('click', (e) => {
        if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
        const a = e.target.closest('a[href]');
        if (!a) return;
        const target = infoPathOf(a.getAttribute('href'));
        if (!target || target === '/') return;
        e.preventDefault();
        infoShow(target, true);
      });
    }
    window.addEventListener('popstate', () => {
      const target = infoPathOf(window.location.pathname);
      if (target && target !== '/') infoShow(target, false);
      else infoHide(false);
    });
    document.addEventListener('keydown', (e) => {
      if (e.key !== 'Escape' || e.defaultPrevented || e.repeat || !infoOpen) return;
      if (els.body.querySelector('.msm-dialog') || els.body.classList.contains('msm-queue-open')) return;
      const vol = document.getElementById('dockVolWrap');
      if (vol && vol.classList.contains('is-open')) return;
      e.preventDefault();
      e.stopPropagation();
      infoHide(true);
    }, true);
  };

  const init = () => {
    msmBootstrap();
    applyStaticL10n();
    setHeroState('idle');
    initSearchForm();
    initTheme();
    initLangBtn();
    searchChipInit();
    initDock();
    initSoundBtn();
    initInfoNav();
    initGhost();
    initReducedMotionSwitch();
    initSplash();
    initNewSearchPaths();
    els.input.focus();
    play('open');
    msmPageView();
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
