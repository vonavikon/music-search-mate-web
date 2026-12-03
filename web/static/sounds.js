// Music Search Mate — ui sounds

(function () {
  'use strict';

  var STORAGE_KEY = 'msm_sounds';

  var ctx = null;
  var master = null;

  function readEnabled() {
    try {
      var v = window.localStorage.getItem(STORAGE_KEY);
      return v === null ? true : v === '1';
    } catch (e) {
      return true;
    }
  }

  function writeEnabled(on) {
    try {
      window.localStorage.setItem(STORAGE_KEY, on ? '1' : '0');
    } catch (e) {  }
  }

  var enabled = readEnabled();

  function ensureContext() {
    if (ctx) return ctx;
    var AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return null;
    ctx = new AC();
    master = ctx.createGain();
    master.gain.value = 0.9;
    master.connect(ctx.destination);
    return ctx;
  }

  function tone(cfg) {
    var t0 = ctx.currentTime;
    var osc = ctx.createOscillator();
    var g = ctx.createGain();

    osc.type = cfg.type || 'sine';
    osc.frequency.setValueAtTime(cfg.from, t0);
    if (cfg.to && cfg.to !== cfg.from) {
      osc.frequency.exponentialRampToValueAtTime(cfg.to, t0 + cfg.dur);
    }

    g.gain.setValueAtTime(0.0001, t0);
    g.gain.exponentialRampToValueAtTime(cfg.gain, t0 + (cfg.attack || 0.005));
    g.gain.exponentialRampToValueAtTime(0.0001, t0 + cfg.dur);

    osc.connect(g);
    g.connect(master);
    osc.start(t0);
    osc.stop(t0 + cfg.dur + 0.03);
  }

  var noiseBuf = null;

  function ensureNoise() {
    if (noiseBuf) return noiseBuf;
    var len = Math.floor(ctx.sampleRate * 1);
    noiseBuf = ctx.createBuffer(1, len, ctx.sampleRate);
    var data = noiseBuf.getChannelData(0);
    for (var i = 0; i < len; i++) data[i] = Math.random() * 2 - 1;
    return noiseBuf;
  }

  function whoosh(cfg) {
    var t0 = ctx.currentTime;
    var src = ctx.createBufferSource();
    src.buffer = ensureNoise();
    src.loop = true;

    var f = ctx.createBiquadFilter();
    f.type = 'bandpass';
    f.Q.value = cfg.q || 1;
    f.frequency.setValueAtTime(cfg.from, t0);
    f.frequency.exponentialRampToValueAtTime(cfg.to, t0 + cfg.dur);

    var g = ctx.createGain();
    g.gain.setValueAtTime(0, t0);
    g.gain.linearRampToValueAtTime(cfg.gain, t0 + cfg.attack);
    g.gain.linearRampToValueAtTime(0, t0 + cfg.dur);

    src.connect(f);
    f.connect(g);
    g.connect(master);
    src.start(t0);
    src.stop(t0 + cfg.dur + 0.05);
  }

  var bank = {

    tap: function () {
      tone({ type: 'sine', from: 1700, to: 1700, dur: 0.03, gain: 0.06, attack: 0.002 });
    },

    open: function () {
      tone({ type: 'sine', from: 400, to: 640, dur: 0.12, gain: 0.05, attack: 0.02 });
    },

    result: function () {
      tone({ type: 'sine', from: 520, to: 780, dur: 0.06, gain: 0.08, attack: 0.004 });
    },

    miss: function () {
      tone({ type: 'sine', from: 220, to: 210, dur: 0.09, gain: 0.06, attack: 0.01 });
    },

    whoosh_up: function () {
      whoosh({ from: 320, to: 1800, dur: 0.32, gain: 0.12, attack: 0.14, q: 1 });
    },

    whoosh_down: function () {
      whoosh({ from: 1500, to: 220, dur: 0.34, gain: 0.12, attack: 0.12, q: 1 });
    }
  };

  function playInternal(name) {
    var fn = bank[name];
    if (fn) {
      try { fn(); } catch (e) {  }
    }
  }

  var sounds = {

    play: function (name) {
      if (!enabled) return;
      var c = ensureContext();
      if (!c) return;
      if (c.state === 'suspended') {

        var fresh = true;
        window.setTimeout(function () { fresh = false; }, 250);
        c.resume().then(function () {
          if (enabled && fresh) playInternal(name);
        }).catch(function () {  });
        return;
      }
      playInternal(name);
    },

    toggle: function () {
      enabled = !enabled;
      writeEnabled(enabled);
      return enabled;
    },

    enabled: function () {
      return enabled;
    }
  };

  window.msm = window.msm || {};
  window.msm.sounds = sounds;

  function init() {
    enabled = readEnabled();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
