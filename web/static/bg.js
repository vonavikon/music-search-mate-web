// Music Search Mate — background visuals

(function () {
  'use strict';

  var VERT_SRC =
    'attribute vec2 aPos;' +
    'void main() { gl_Position = vec4(aPos, 0.0, 1.0); }';

  var FRAG_SRC = [
    '#ifdef GL_FRAGMENT_PRECISION_HIGH',
    'precision highp float;',
    '#else',
    'precision mediump float;',
    '#endif',

    'uniform vec2  uRes;',
    'uniform float uTime;',
    'uniform float uDark;',

    'uniform vec4  uLensRect;',

    'uniform vec2  uCursor;',

    'uniform float uLensAmp;',
    'uniform float uCursorGlow;',

    'vec3 permute(vec3 x) { return mod(((x * 34.0) + 1.0) * x, 289.0); }',

    'float snoise(vec2 v) {',
    '  const vec4 C = vec4(0.211324865405187, 0.366025403784439,',
    '                      -0.577350269189626, 0.024390243902439);',
    '  vec2 i  = floor(v + dot(v, C.yy));',
    '  vec2 x0 = v - i + dot(i, C.xx);',
    '  vec2 i1 = (x0.x > x0.y) ? vec2(1.0, 0.0) : vec2(0.0, 1.0);',
    '  vec4 x12 = x0.xyxy + C.xxzz;',
    '  x12.xy -= i1;',
    '  i = mod(i, 289.0);',
    '  vec3 p = permute(permute(i.y + vec3(0.0, i1.y, 1.0)) + i.x + vec3(0.0, i1.x, 1.0));',
    '  vec3 m = max(0.5 - vec3(dot(x0, x0), dot(x12.xy, x12.xy), dot(x12.zw, x12.zw)), 0.0);',
    '  m = m * m;',
    '  m = m * m;',
    '  vec3 x = 2.0 * fract(p * C.www) - 1.0;',
    '  vec3 h = abs(x) - 0.5;',
    '  vec3 ox = floor(x + 0.5);',
    '  vec3 a0 = x - ox;',
    '  m *= 1.79284291400159 - 0.85373472095314 * (a0 * a0 + h * h);',
    '  vec3 g;',
    '  g.x  = a0.x * x0.x + h.x * x0.y;',
    '  g.yz = a0.yz * x12.xz + h.yz * x12.yw;',
    '  return 130.0 * dot(m, g);',
    '}',

    'float fbm(vec2 p) {',
    '  float v = 0.0;',
    '  float a = 0.5;',
    '  for (int i = 0; i < 4; i++) {',
    '    v += a * snoise(p);',
    '    p = mat2(0.80, 0.60, -0.60, 0.80) * p * 2.03;',
    '    a *= 0.5;',
    '  }',
    '  return v;',
    '}',

    'vec3 lavenderField(vec2 p, float t, float dark) {',
    '  vec2 q = vec2(',
    '    fbm(p + vec2(0.0, 0.9) + t * vec2( 0.030,  0.052)),',
    '    fbm(p + vec2(5.2, 1.3) + t * vec2(-0.040,  0.024))',
    '  );',
    '  vec2 r = vec2(',
    '    fbm(p + mix(0.35, 1.9, dark) * q + vec2(1.7, 9.2) + t * vec2( 0.020, -0.032)),',
    '    fbm(p + mix(0.35, 1.9, dark) * q + vec2(8.3, 2.8) + t * vec2(-0.024,  0.036))',
    '  );',
    '  float f = fbm(p + mix(0.30, 1.6, dark) * r);',

    '  vec3 base      = mix(vec3(0.055, 0.055, 0.071), vec3(0.973, 0.969, 0.988), dark);',
    '  vec3 champagne = mix(vec3(0.545, 0.408, 0.855), vec3(0.871, 0.843, 0.961), dark);',
    '  vec3 sky       = mix(vec3(0.290, 0.420, 0.850), vec3(0.788, 0.847, 0.969), dark);',
    '  vec3 rose      = mix(vec3(0.620, 0.420, 0.900), vec3(0.902, 0.871, 0.976), dark);',
    '  vec3 mint      = mix(vec3(0.340, 0.560, 0.920), vec3(0.831, 0.894, 0.984), dark);',

    '  float k = mix(1.0, 1.4, dark);',

    '  float w1 = mix(0.42, 1.0, dark);',
    '  float w2 = mix(0.32, 0.78, dark);',
    '  float w3 = mix(0.28, 0.66, dark);',
    '  float w4 = mix(0.24, 0.55, dark);',
    '  vec3 col = mix(base, mix(base, champagne, k), w1 * smoothstep(-0.35, 0.75, f));',
    '  col = mix(col, mix(base, sky,  k), w2 * smoothstep(-0.10, 0.85, r.x));',
    '  col = mix(col, mix(base, rose, k), w3 * smoothstep( 0.00, 0.90, q.y));',
    '  col = mix(col, mix(base, mint, k), w4 * smoothstep( 0.10, 0.95, q.x));',
    '  return col;',
    '}',

    'void main() {',
    '  vec2 uv = gl_FragCoord.xy / uRes;',
    '  float aspect = uRes.x / uRes.y;',
    '  vec2 p = vec2(uv.x * aspect, uv.y);',
    '  float t = uTime;',

    '  vec2  refr  = vec2(0.0);',
    '  float rim   = 0.0;',

    '  vec2 lc = uLensRect.xy + 0.5 * uLensRect.zw;',
    '  vec2 cc = mix(lc, uCursor, 0.0);',
    '  vec2 half2 = 0.5 * uLensRect.zw * vec2(aspect, 1.0);',
    '  float rad = 0.045;',

    '  vec2 pp = (uv - cc) * vec2(aspect, 1.0);',
    '  vec2 qq = abs(pp) - half2 + rad;',
    '  float sd = min(max(qq.x, qq.y), 0.0) + length(max(qq, 0.0)) - rad;',
    '  float bezel = (1.0 - smoothstep(-0.05, 0.0, sd)) * smoothstep(-0.055, -0.012, sd);',
    '  vec2 nn = normalize(pp - clamp(pp, -(half2 - rad), (half2 - rad)) + vec2(0.0001));',
    '  vec2 lrefr = -nn * bezel * 0.16;',
    '  refr += lrefr * uLensAmp;',
    '  rim = min(rim + bezel * uLensAmp * 0.9, 1.0);',

    '  vec2  cDir  = (uv - uCursor) * vec2(aspect, 1.0);',
    '  float cDist = length(cDir);',
    '  float cFall = 1.0 - smoothstep(0.0, 0.26, cDist);',
    '  float cGlow = cFall * uCursorGlow;',
    '  vec2  cWarp = (cDir / max(cDist, 0.0001)) * cGlow * mix(0.024, 0.020, uDark);',

    '  vec3 col = lavenderField((p + refr * mix(0.15, 1.4, uDark) + cWarp) * mix(1.05, 1.5, uDark), t, uDark);',

    '  col *= 0.986 + 0.014 * sin(t * 0.11);',
    '  col += vec3(0.018, 0.020, 0.024) * (uv.y - 0.4);',

    '  float cLum = dot(col, vec3(0.299, 0.587, 0.114));',
    '  col = mix(vec3(cLum), col, 1.0 + 0.35 * cGlow);',
    '  col *= 1.0 + mix(0.14, 0.08, uDark) * cGlow;',
    '  col += mix(vec3(0.085, 0.058, 0.150), vec3(0.070, 0.055, 0.115), uDark) * cGlow;',

    '  col = clamp(col, 0.0, 1.0);',

    '  float dith = fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453);',
    '  col += (dith - 0.5) * 0.0055;',

    '  gl_FragColor = vec4(col, 1.0);',
    '}'
  ].join('\n');

  var canvas = null;
  var gl = null;
  var uResLoc = null;
  var uTimeLoc = null;
  var uDarkLoc = null;
  var uLensRectLoc = null;
  var uCursorLoc = null;
  var uLensAmpLoc = null;
  var uCursorGlowLoc = null;

  var lensRect = [0, 0, 0, 0];
  var lensRectTgt = [0, 0, 0, 0];
  var lensAmp = 0;
  var lensAmpTgt = 0;
  var lensCheckT = 0;
  var lensRectBound = false;
  var lensRo = null;
  var lensRoHost = null;

  var glowX = 0.5, glowY = 0.5;
  var glowTX = 0.5, glowTY = 0.5;
  var glowAmp = 0;
  var glowTgt = 0;
  var glowLastX = 0.5, glowLastY = 0.5;
  var glowLastT = 0;
  var glowLastMove = -1e9;
  var glowBound = false;
  var rafId = 0;
  var timeAcc = 0;
  var prevNow = 0;
  var running = false;
  var glOk = false;
  var darkMq = null;
  var darkTarget = 0;
  var darkCur = 0;

  function onReducedMotion() {
    try {
      return window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    } catch (e) {
      return false;
    }
  }

  function markGl(on) {
    if (!document.body) return;
    if (on) document.body.setAttribute('data-bg', 'gl');
    else document.body.removeAttribute('data-bg');
  }

  function markBgOff() {
    try {
      if (document.body && document.body.classList) {
        document.body.classList.add('msm-bg_off');
      }
    } catch (e) {  }
  }

  function effectiveDark() {
    var b = document.body;
    var th = b && b.getAttribute ? b.getAttribute('data-theme') : '';
    if (th === 'dark') return true;
    if (th === 'light') return false;
    return !!(darkMq && darkMq.matches);
  }

  function syncDarkTarget() {
    darkTarget = effectiveDark() ? 1 : 0;
  }

  function makeShader(type, src) {
    var sh = gl.createShader(type);
    gl.shaderSource(sh, src);
    gl.compileShader(sh);
    if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) return null;
    return sh;
  }

  function setup() {
    canvas = document.createElement('canvas');
    canvas.className = 'msm-bg';
    canvas.setAttribute('aria-hidden', 'true');

    canvas.style.cssText =
      'position:fixed;top:0;left:0;right:0;bottom:0;z-index:-1;' +
      'pointer-events:none;width:100%;height:100%;display:block;';

    var opts = {
      alpha: false,
      depth: false,
      stencil: false,
      antialias: false,
      powerPreference: 'low-power'
    };

    gl = canvas.getContext('webgl', opts) || canvas.getContext('experimental-webgl', opts);
    if (!gl) return false;

    var vs = makeShader(gl.VERTEX_SHADER, VERT_SRC);
    var fs = makeShader(gl.FRAGMENT_SHADER, FRAG_SRC);
    if (!vs || !fs) return false;

    var prog = gl.createProgram();
    gl.attachShader(prog, vs);
    gl.attachShader(prog, fs);
    gl.linkProgram(prog);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) return false;
    gl.useProgram(prog);

    var buf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    var aPos = gl.getAttribLocation(prog, 'aPos');
    gl.enableVertexAttribArray(aPos);
    gl.vertexAttribPointer(aPos, 2, gl.FLOAT, false, 0, 0);

    uResLoc = gl.getUniformLocation(prog, 'uRes');
    uTimeLoc = gl.getUniformLocation(prog, 'uTime');
    uDarkLoc = gl.getUniformLocation(prog, 'uDark');
    uLensRectLoc = gl.getUniformLocation(prog, 'uLensRect');
    uCursorLoc = gl.getUniformLocation(prog, 'uCursor');
    uLensAmpLoc = gl.getUniformLocation(prog, 'uLensAmp');
    uCursorGlowLoc = gl.getUniformLocation(prog, 'uCursorGlow');

    if (darkTarget > 0.5) gl.clearColor(0.055, 0.055, 0.071, 1.0);
    else gl.clearColor(0.984, 0.972, 0.949, 1.0);
    gl.clear(gl.COLOR_BUFFER_BIT);

    document.body.appendChild(canvas);
    return true;
  }

  function resize() {
    if (!gl || !canvas) return;
    var dpr = window.devicePixelRatio || 1;
    if (dpr > 2) dpr = 2;
    var w = Math.max(1, Math.round((canvas.clientWidth || window.innerWidth) * dpr));
    var h = Math.max(1, Math.round((canvas.clientHeight || window.innerHeight) * dpr));
    var budget = 2100000;

    if (w * h > budget) {
      var k = Math.sqrt(budget / (w * h));
      w = Math.max(1, Math.round(w * k));
      h = Math.max(1, Math.round(h * k));
    }
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w;
      canvas.height = h;
      gl.viewport(0, 0, w, h);
    }
  }

  function lensUpdateRect() {
    try {
      var host = document.querySelector('[data-bg-lens]:not([hidden])');

      if (!host || !canvas) {
        lensRectTgt[0] = 0; lensRectTgt[1] = 0; lensRectTgt[2] = 0; lensRectTgt[3] = 0;
        lensAmpTgt = 0;
        lensSyncObserver(host);
        return;
      }
      var r = host.getBoundingClientRect();
      if (r.width < 8 || r.height < 8) {
        lensRectTgt[0] = 0; lensRectTgt[1] = 0; lensRectTgt[2] = 0; lensRectTgt[3] = 0;
        lensAmpTgt = 0;
        lensSyncObserver(host);
        return;
      }
      var vw = window.innerWidth || 1;
      var vh = window.innerHeight || 1;
      lensRectTgt[0] = r.left / vw;
      lensRectTgt[1] = (vh - r.bottom) / vh;
      lensRectTgt[2] = r.width / vw;
      lensRectTgt[3] = r.height / vh;
      lensAmpTgt = 1;
      lensSyncObserver(host);
    } catch (e) {  }
  }

  function lensSyncObserver(host) {
    if (!lensRo || host === lensRoHost) return;
    try {
      lensRo.disconnect();
      if (host) lensRo.observe(host);
      lensRoHost = host;
    } catch (e) {  }
  }

  function lensInitRectHooks() {
    if (lensRectBound) return;
    lensRectBound = true;
    window.addEventListener('scroll', function () { lensUpdateRect(); },
      { capture: true, passive: true });
    if (window.ResizeObserver) {
      lensRo = new window.ResizeObserver(function () { lensUpdateRect(); });
    }
  }

  function glowInitPointer() {
    if (glowBound) return;
    try {
      if (window.matchMedia && !window.matchMedia('(hover: hover) and (pointer: fine)').matches) {
        return;
      }
    } catch (e) {  }
    glowBound = true;
    window.addEventListener('mousemove', function (e) {
      var vw = window.innerWidth || 1;
      var vh = window.innerHeight || 1;
      var x = e.clientX / vw;
      var y = 1 - e.clientY / vh;
      var tEv = e.timeStamp;
      if (glowLastT && tEv > glowLastT) {
        var dx = x - glowLastX;
        var dy = y - glowLastY;
        var v = Math.sqrt(dx * dx + dy * dy) / (tEv - glowLastT);
        var m = v / 0.0008;
        if (m > 1) m = 1;
        glowTgt = 0.3 + 0.7 * m;
      }
      glowLastX = x; glowLastY = y; glowLastT = tEv;
      glowLastMove = tEv;
      glowTX = x; glowTY = y;
    }, { passive: true });
  }

  function draw(tSec) {
    gl.uniform2f(uResLoc, canvas.width, canvas.height);
    gl.uniform1f(uTimeLoc, tSec);
    gl.uniform1f(uDarkLoc, 1.0 - darkCur);

    if (uCursorLoc) gl.uniform2f(uCursorLoc, glowX, glowY);
    if (uCursorGlowLoc) gl.uniform1f(uCursorGlowLoc, glowAmp);
    if (uLensRectLoc) {
      gl.uniform4f(uLensRectLoc, lensRect[0], lensRect[1], lensRect[2], lensRect[3]);
      gl.uniform1f(uLensAmpLoc, lensAmp);
    }
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }

  function frame(now) {
    if (!running) { rafId = 0; return; }
    rafId = window.requestAnimationFrame(frame);
    if (prevNow === 0) prevNow = now;
    var dt = now - prevNow;
    prevNow = now;

    if (document.hidden || dt <= 0) return;
    if (dt > 200) dt = 200;
    timeAcc += dt;

    if (darkCur !== darkTarget) {
      darkCur += (darkTarget - darkCur) * Math.min(1, dt / 110);
      if (Math.abs(darkTarget - darkCur) < 0.004) darkCur = darkTarget;
    }

    lensCheckT += dt;
    if (lensCheckT > 400) { lensCheckT = 0; lensUpdateRect(); }
    if (lensAmp !== lensAmpTgt || lensAmp > 0) {
      lensAmp += (lensAmpTgt - lensAmp) * Math.min(1, dt / 350);
      if (Math.abs(lensAmpTgt - lensAmp) < 0.004) lensAmp = lensAmpTgt;
    }

    var k = Math.min(1, dt / 90);
    lensRect[0] += (lensRectTgt[0] - lensRect[0]) * k;
    lensRect[1] += (lensRectTgt[1] - lensRect[1]) * k;
    lensRect[2] += (lensRectTgt[2] - lensRect[2]) * k;
    lensRect[3] += (lensRectTgt[3] - lensRect[3]) * k;

    var kg = 1 - Math.exp(-dt / 280);
    glowX += (glowTX - glowX) * kg;
    glowY += (glowTY - glowY) * kg;
    if (Math.abs(glowTX - glowX) < 0.0004 && Math.abs(glowTY - glowY) < 0.0004) {
      glowX = glowTX; glowY = glowTY;
    }
    if (now - glowLastMove > 700) glowTgt = 0;
    var glowTau = glowTgt > glowAmp ? 130 : 350;
    glowAmp += (glowTgt - glowAmp) * (1 - Math.exp(-dt / glowTau));
    if (glowAmp < 0.004) glowAmp = 0;

    draw(timeAcc * 0.001);
  }

  function start() {
    markGl(true);
    canvas.hidden = false;
    resize();
    glowInitPointer();
    lensInitRectHooks();
    lensUpdateRect();
    running = true;
    prevNow = 0;
    if (!rafId) rafId = window.requestAnimationFrame(frame);
  }

  function suspend() {
    running = false;
    if (rafId) { window.cancelAnimationFrame(rafId); rafId = 0; }
    prevNow = 0;
    glowAmp = 0;

    glowTgt = 0;
    if (canvas) canvas.hidden = true;
    markGl(false);
  }

  function onResize() { resize(); }

  function onVisible() { prevNow = 0; }

  function onLost(e) {
    e.preventDefault();
    glOk = false;
    markBgOff();
    suspend();
  }

  function onMotionChange(e) {
    if (e.matches) suspend();
    else if (glOk) start();
  }

  function init() {
    if (onReducedMotion()) { markBgOff(); return; }

    darkMq = window.matchMedia('(prefers-color-scheme: dark)');
    syncDarkTarget();
    darkCur = darkTarget;

    if (!setup()) { markBgOff(); return; }

    glOk = true;
    start();

    window.addEventListener('resize', onResize, false);
    document.addEventListener('visibilitychange', onVisible, false);
    canvas.addEventListener('webglcontextlost', onLost, false);

    var mq = window.matchMedia('(prefers-reduced-motion: reduce)');
    if (mq.addEventListener) mq.addEventListener('change', onMotionChange);
    else if (mq.addListener) mq.addListener(onMotionChange);

    var onThemeEnvChange = function () { syncDarkTarget(); };
    if (darkMq.addEventListener) darkMq.addEventListener('change', onThemeEnvChange);
    else if (darkMq.addListener) darkMq.addListener(onThemeEnvChange);
    if (window.MutationObserver) {
      new window.MutationObserver(onThemeEnvChange).observe(document.body, {
        attributes: true,
        attributeFilter: ['data-theme']
      });
    }
  }

  if (document.body) init();
  else document.addEventListener('DOMContentLoaded', init);
})();
