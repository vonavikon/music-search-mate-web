/* Applies the saved theme (msm_theme, or the system preference) and, on the
   info pages (body.msm-infopage), the link-strip language (msm_lang) before
   first paint. It sits right after <body>, so the page never flashes in the
   wrong theme. app.js and infopage.js repeat both steps once they load.
   CSP (script-src 'self') forbids inline scripts, hence a separate file. */
(function () {
  'use strict';

  var read = function (key) { try { return window.localStorage.getItem(key); } catch (e) { return null; } };
  var saved = read('msm_theme');
  var dark = saved === 'dark' ? true : saved === 'light' ? false
    : !!(window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches);
  if (document.body) document.body.setAttribute('data-theme', dark ? 'dark' : 'light');
  if (!document.body || !document.body.classList.contains('msm-infopage')) return;
  var lang = read('msm_lang');
  if (lang !== 'ru' && lang !== 'en') {
    var en = false;
    try { en = String(navigator.language || '').toLowerCase().indexOf('en') === 0; } catch (e) { en = false; }
    lang = /^\/ru\/?$/.test(String(window.location.pathname || '')) || !en ? 'ru' : 'en';
  }
  document.documentElement.setAttribute('data-msm-lang', lang);
})();
