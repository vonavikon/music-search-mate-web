"""Tests of the front-end PoW seam (web/static/app.js).

Contract: a 429 of the tight limit on /api/search carries the JSON field pow
{salt, bits}. The front end (the fetch fallback in requestSearch, the only
path where the 429 body is read; SSE over EventSource does not read the body
and is not touched) silently solves sha256(salt + ':' + nonce) with bits
leading zero bits (msmSolvePow, crypto.subtle, a budget of 2500 ms, a yield
every ~5000 attempts) and repeats the request exactly once with the header
X-Msm-Pow: '<salt>:<nonce>'; the guard by powValue prevents a second retry,
a failed solution or a repeated 429 goes to the regular rate handling.

The checks are text checks over the source (the pattern of
test_front_layout.py). The unit of the bit check itself: the pure
msmPowOk(hex, bits) runs in node (when it is in PATH) on known vectors from
hashlib; a copy of the same logic in Python always runs and is compared with
the reference by the bit string. The front end picks up no external URLs or
scripts (CSP 'self').
"""
import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

_SRC = Path(__file__).resolve().parents[2] / "web" / "static" / "app.js"


def _src():
    return _SRC.read_text(encoding="utf-8")


def _pow_region():
    """The piece of the source between the start of msmPowOk and the next helper."""
    src = _src()
    start = src.index("const msmPowOk")
    end = src.index("const stripArtistPrefix")
    assert start < end
    return src[start:end]


def _leading_zero_bits(hex_str):
    """The reference: the position of the first set bit of the bit string of hex."""
    n = 0
    for ch in hex_str:
        v = int(ch, 16)
        for shift in (3, 2, 1, 0):
            if (v >> shift) & 1:
                return n
            n += 1
    return n


def _pow_ok_py(hex_str, bits):
    """A copy of the msmPowOk logic in Python (the same walk over nibbles and mask)."""
    need = int(bits)
    if need <= 0:
        return True
    s = str(hex_str or "")
    i = 0
    while i < len(s) and need > 0:
        try:
            v = int(s[i], 16)
        except ValueError:
            return False
        if need >= 4:
            if v != 0:
                return False
            need -= 4
        else:
            return (v & (15 << (4 - need))) == 0
        i += 1
    return need <= 0


def _cases():
    """Vectors (hex, bits, expected): real sha256 values and synthetic ones."""
    hexes = []
    for msg in ("salt:0", "abcdef0123456789:1337", "ff:42"):
        hexes.append(hashlib.sha256(msg.encode()).hexdigest())
    hexes += ["0" * 64, "f" * 64, "8", "4", "2", "1", "7", "000f", ""]
    out = []
    for h in hexes:
        lz = _leading_zero_bits(h)
        for b in list(range(0, 28)) + [lz, lz + 1, 63, 64, 255, 256, 257, 1000]:
            out.append((h, b, b <= lz))
    for bad in ("00zz", "0x1", "gg", " ", "00.0"):
        lz = _leading_zero_bits(re.match(r"[0-9a-fA-F]*", bad).group(0))
        for b in (0, 1, 4, 8, 17):
            out.append((bad, b, b <= lz))
    return out


# ---------- text checks: the solver and its budget ----------

def test_pow_helpers_present():
    """msmPowOk and msmSolvePow are declared next to the helpers, without UI calls."""
    region = _pow_region()
    assert "const msmPowOk = (hashHex, bits) =>" in region
    assert "parseInt(" in region and ", 16)" in region
    assert "const msmSolvePow = async (challenge) =>" in region
    for token in (
        "crypto.subtle",
        "digest('SHA-256'",
        "TextEncoder",
        "performance.now",
        "2500",
        "5000",
        "setTimeout(r, 0)",
        "String(nonce)",
        "return null",
    ):
        assert token in region, token
    # the solver is silent: no toasts/analytics/UI inside
    for token in ("showRateLimited", "msmTrack(", "toast"):
        assert token not in region, token


def test_pow_solver_shape():
    """The nonce loop from 0, sha256(salt + ':' + nonce), the budget and the yield are in place."""
    region = _pow_region()
    assert "for (let nonce = 0; ; nonce++)" in region
    assert "enc.encode(salt + ':' + nonce)" in region
    assert "perfNow() - t0 > 2500" in region
    assert "nonce % 5000 === 0" in region
    assert "new Uint8Array(buf)" in region


# ---------- text checks: the 429 seam and exactly one retry ----------

def test_pow_retry_wiring():
    """fallbackFetch carries powValue, reads j.pow, sets X-Msm-Pow."""
    src = _src()
    assert "const fallbackFetch = (url, powValue) =>" in src
    assert "reqHeaders['X-Msm-Pow'] = powValue;" in src
    assert "fetch(url, { signal: ctrl.signal, headers: reqHeaders })" in src
    assert "typeof j.pow === 'object'" in src
    # a guard against a repeated retry: solve only while the header was not set
    assert "if (!powValue && ch)" in src
    # exactly one retry: the only re-call with the same url and the header
    assert "fallbackFetch(url, pickStr(ch.salt) + ':' + nonce);" in src
    assert src.count("fallbackFetch(url,") == 1
    assert src.count("X-Msm-Pow") == 1
    # the seam is inside the 429 branch, after the body is read
    i429 = src.index("resp.status === 429")
    ipow = src.index("j.pow")
    iretry = src.index("fallbackFetch(url, pickStr(ch.salt)")
    assert i429 < ipow < iretry
    # a failed solution or a repeated 429 -> the regular rate ending
    assert "finish({ __error: 'rate', retryAfter, detail });" in src


def test_pow_sse_path_untouched():
    """The EventSource path (it does not read the 429 body) does not switch to
    fetch and takes no part in PoW: X-Msm-Pow does not spread beyond the
    fetch fallback."""
    src = _src()
    assert "new EventSource(buildApiUrl('/api/search/stream', q, opts))" in src
    assert src.count("new EventSource(") == 1


# ---------- the msmPowOk unit: hashlib vectors ----------

def test_pow_ok_py_mirror_matches_reference():
    """The copy of the msmPowOk logic agrees with the reference on all vectors:
    bits 0 is always True, the lz/lz+1 border, large bits -> False."""
    cases = _cases()
    assert len(cases) > 300
    for h, b, expected in cases:
        got = _pow_ok_py(h, b)
        assert got is expected, (h, b, expected, got)
    h0 = hashlib.sha256(b"salt:0").hexdigest()
    assert _pow_ok_py(h0, 0) is True
    lz = _leading_zero_bits(h0)
    assert _pow_ok_py(h0, lz) is True
    assert _pow_ok_py(h0, lz + 1) is False
    assert _pow_ok_py(h0, 10 ** 6) is False


def _extract_msm_pow_ok(src):
    m = re.search(r"const msmPowOk = \(hashHex, bits\) => \{.*?\n  \};", src, re.S)
    assert m, "msmPowOk not found in app.js"
    return m.group(0)


@pytest.mark.skipif(shutil.which("node") is None, reason="node not in PATH")
def test_msm_pow_ok_js_vectors():
    """The msmPowOk of app.js itself (run by node) on the same vectors."""
    fn = _extract_msm_pow_ok(_src())
    cases = _cases()
    script = (fn + "\nconst cases = " + json.dumps([[h, b] for h, b, _ in cases])
              + ";\nconsole.log(JSON.stringify(cases.map(c => msmPowOk(c[0], c[1]))));")
    proc = subprocess.run(["node", "-e", script], capture_output=True,
                          text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    got = json.loads(proc.stdout.strip().splitlines()[-1])
    assert len(got) == len(cases)
    for (h, b, expected), val in zip(cases, got):
        assert isinstance(val, bool) and val is expected, (h, b, expected, val)


# ---------- no external URLs or scripts (CSP 'self') ----------

def test_no_external_urls_or_scripts():
    """The PoW code pulls no external URLs; there are exactly three external
    literals in the file (the service links Spotify/Apple/YouTube, the clip
    button in the row of services), scripts are not inserted."""
    region = _pow_region()
    assert "http:" not in region and "https:" not in region
    src = _src()
    ext = re.findall(r"https?://[^'\"\s]+", src)
    assert ext, "baseline service links expected"
    assert all(u.startswith("https://open.spotify.com/")
               or u.startswith("https://music.apple.com/")
               or u.startswith("https://www.youtube.com/") for u in ext), ext
    assert "createElement('script')" not in src
    assert 'createElement("script")' not in src
    assert "document.write" not in src
