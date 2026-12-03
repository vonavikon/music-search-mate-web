/* Info pages (/about, /contact, /privacy, /author): the same header as the
   main page, without the search app. Theme and UI sounds share the app's
   localStorage preferences (msm_theme, msm_sounds). window.msmInfoWire
   re-binds a page swapped in place (called by infodock.js). */
(function () {
  'use strict';

  var sound = function (name) {
    try {
      if (window.msm && window.msm.sounds && typeof window.msm.sounds.play === 'function') window.msm.sounds.play(name);
    } catch (e) { }
  };

  var isDark = function () {
    return document.body.getAttribute('data-theme') === 'dark';
  };

  var wire = function () {
    var themeBtn = document.querySelector('.msm-iconbtn_theme');
    if (themeBtn) themeBtn.addEventListener('click', function () {
      var goingDark = !isDark();
      sound(goingDark ? 'whoosh_down' : 'whoosh_up');
      document.body.setAttribute('data-theme', goingDark ? 'dark' : 'light');
      try { window.localStorage.setItem('msm_theme', goingDark ? 'dark' : 'light'); } catch (e) { }
    });
    var snd = document.querySelector('.msm-iconbtn_sound');
    var on = '1';
    try {
      var s = window.localStorage.getItem('msm_sounds');
      if (s === '0' || s === '1') on = s;
    } catch (e) { }
    if (snd) {
      snd.setAttribute('aria-pressed', on === '1' ? 'true' : 'false');
      snd.addEventListener('click', function () {
        var next = null;
        try {
          var s = window.msm && window.msm.sounds;
          if (s && typeof s.toggle === 'function') next = s.toggle();
          else {
            var cur = window.localStorage.getItem('msm_sounds') !== '0';
            next = !cur;
            window.localStorage.setItem('msm_sounds', next ? '1' : '0');
          }
        } catch (e) { }
        if (typeof next !== 'boolean') next = snd.getAttribute('aria-pressed') !== 'true';
        snd.setAttribute('aria-pressed', next ? 'true' : 'false');
      });
    }
    var fact = document.querySelector('.msm-card__fact');
    if (fact) {
      var factBtn = fact.querySelector('.msm-card__fact-title');
      if (factBtn) factBtn.addEventListener('click', function () {
        var open = !fact.classList.toggle('is-collapsed');
        factBtn.setAttribute('aria-expanded', open ? 'true' : 'false');
      });
    }
  };

  var saved = null;
  try { saved = window.localStorage.getItem('msm_theme'); } catch (e) { saved = null; }
  var theme = (saved === 'light' || saved === 'dark') ? saved
    : (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
  document.body.setAttribute('data-theme', theme);
  wire();
  window.msmInfoWire = wire;
})();
