"""Choose speech cut edges from the speaker's own energy, anchored by ASR words.

ASR word times say WHICH word a range starts or ends on; they are often
100-400 ms early on phrase-final words and blind to a quiet second voice
(prompter, director, crew). This helper finds where the main speaker's voice
actually starts/ends around each anchor word:

* envelope: 20 ms RMS, 5 ms hop, broadband + 2.5-9 kHz band (keeps s/z/x
  hiss and nasal decays that broadband RMS drops);
* active voice: either envelope above its local floor (10th percentile over
  +/-3 s) + ``--active-db``;
* main-speaker level: an active island counts as the speaker only when its
  peak reaches ``p75(word peaks) - --speaker-drop`` dB; quieter islands are
  "other sound" (prompter, room) and never extend a kept word;
* an end follows the speaker's island, crosses internal gaps up to
  ``--max-gap`` when the next island is the speaker and starts before the
  excluded neighbour word, then keeps the decaying tail until the level rises
  again (another voice attached without a pause);
* room: ``--lead`` before the onset and ``--tail`` after the decay, clamped so
  the cut never reaches the next/previous sound.

Usage:
    python helpers/edge_energy.py edit/edl.json -o edit/edl.safe.json
    python helpers/edge_energy.py edit/edl.json --check-only

EDL ranges keep their transcript anchors in ``start``/``end`` (or
``word_start``/``word_end``). Output ranges get the acoustic cut in
``start``/``end`` plus ``edge_energy`` metadata. Exceptions: ``unsafe`` when no
speaker voice is found near an anchor, or a cut lands inside continuous voice;
``tight`` when less than 30 ms of room exists. Review every exception in
``timeline_view`` before rendering.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

SR = 48000
WIN = 0.020
HOP = 0.005
ANCHOR_TOLERANCE = 0.600
OPEN_CLOSE_ROOM = 0.120
CACHE_VERSION = 1


def resolve_path(value: str, base: Path) -> Path:
    path = Path(value)
    return path if path.is_absolute() else (base / path).resolve()


def load_words(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return [w for w in data.get("words", [])
            if w.get("type", "word") == "word" and w.get("start") is not None and w.get("end") is not None]


def decode_mono(path: Path) -> np.ndarray:
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"]
    raw = subprocess.run(cmd, check=True, capture_output=True).stdout
    return np.frombuffer(raw, dtype=np.float32).astype(np.float64)


def envelopes(x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Broadband and 2.5-9 kHz energy in dB per 5 ms hop (frame centre = i*HOP + WIN/2)."""
    w, h = int(WIN * SR), int(HOP * SR)
    n = max(0, (len(x) - w) // h + 1)
    csum = np.concatenate([[0.0], np.cumsum(x * x)])
    idx = np.arange(n) * h
    broad = 10 * np.log10((csum[idx + w] - csum[idx]) / w + 1e-12)
    freqs = np.fft.rfftfreq(w, 1 / SR)
    band = (freqs >= 2500) & (freqs <= 9000)
    win = np.hanning(w)
    hf = np.empty(n)
    step = 4096
    for a in range(0, n, step):
        b = min(n, a + step)
        frames = np.lib.stride_tricks.sliding_window_view(x[a * h:(b - 1) * h + w], w)[::h]
        spec = np.abs(np.fft.rfft(frames * win, axis=1)) ** 2
        hf[a:b] = 10 * np.log10(spec[:, band].sum(axis=1) / (w * w) + 1e-14)
    return broad, hf


def local_floor(env: np.ndarray, seconds: float = 6.0) -> np.ndarray:
    k = 20
    sub = env[::k]
    width = int(seconds / (HOP * k)) | 1
    pad = width // 2
    padded = np.pad(sub, pad, mode="edge")
    view = np.lib.stride_tricks.sliding_window_view(padded, width)
    floor = np.percentile(view, 10, axis=1)
    return np.interp(np.arange(len(env)), np.arange(len(sub)) * k, floor)


def energy_cache(source: Path, edit_dir: Path) -> dict:
    cache_dir = edit_dir / "energy"
    cache_dir.mkdir(parents=True, exist_ok=True)
    stat = source.stat()
    cache = cache_dir / f"{source.stem}.npz"
    key = f"{CACHE_VERSION}:{source.resolve()}:{stat.st_size}:{stat.st_mtime_ns}"
    if cache.exists():
        data = np.load(cache, allow_pickle=False)
        if str(data["key"]) == key:
            return {"broad": data["broad"], "hf": data["hf"]}
    broad, hf = envelopes(decode_mono(source))
    np.savez_compressed(cache, key=np.array(key), broad=broad, hf=hf)
    return {"broad": broad, "hf": hf}


class Track:
    def __init__(self, broad: np.ndarray, hf: np.ndarray, words: list[dict], active_db: float, speaker_drop: float, join_gap: float):
        self.eb = broad
        self.hf = hf
        self.fb, self.fh = local_floor(broad), local_floor(hf)
        # activity above the local floor in either band: a fricative tail (s/z/x) lives in the 2.5-9 kHz band
        self.act = np.maximum(broad - self.fb, hf - self.fh)
        active = (broad > self.fb + active_db) | (hf > self.fh + active_db)
        # drop blips shorter than 25 ms
        idx = np.flatnonzero(active)
        if len(idx):
            brk = np.flatnonzero(np.diff(idx) > 1)
            for s, e in zip(np.r_[idx[0], idx[brk + 1]], np.r_[idx[brk], idx[-1]]):
                if (e - s + 1) * HOP < 0.025:
                    active[s:e + 1] = False
        self.active = active
        g = int(round(join_gap / HOP))
        idx = np.flatnonzero(active)
        if len(idx):
            brk = np.flatnonzero(np.diff(idx) > g)
            self.S = np.r_[idx[0], idx[brk + 1]]
            self.E = np.r_[idx[brk], idx[-1]]
        else:
            self.S = self.E = np.array([], dtype=int)
        self.peak = np.array([broad[s:e + 1].max() for s, e in zip(self.S, self.E)])
        # hiss share: fricatives (s/z/x) keep the 2.5-9 kHz band within ~15 dB of
        # broadband; a quiet voiced prompter sits 20-30 dB below.
        self.hiss = np.array([float(np.median(hf[s:e + 1] - broad[s:e + 1])) for s, e in zip(self.S, self.E)])
        peaks = [broad[self.fr(w["start"]):self.fr(w["end"]) + 1].max()
                 for w in words if float(w["end"]) - float(w["start"]) > 0.08 and self.fr(w["end"]) < len(broad)]
        ref = float(np.percentile(peaks, 75)) if peaks else float(np.percentile(broad, 95))
        self.speaker_level = ref - speaker_drop

    @staticmethod
    def fr(t: float) -> int:
        return max(0, int(round((float(t) - WIN / 2) / HOP)))

    @staticmethod
    def t(i: int) -> float:
        return i * HOP + WIN / 2

    def is_speaker(self, k: int) -> bool:
        return self.peak[k] >= self.speaker_level

    def is_tail(self, k: int) -> bool:
        """Short hiss island (s/z/x end of a word), not another voice."""
        return self.hiss[k] > -15.0 and (self.E[k] - self.S[k]) * HOP <= 0.30


def find_anchor_word(words: list[dict], value: float, key: str) -> int | None:
    if not words:
        return None
    i = min(range(len(words)), key=lambda k: abs(float(words[k][key]) - value))
    return i if abs(float(words[i][key]) - value) <= ANCHOR_TOLERANCE else None


DIP_SEARCH = 0.08  # s around the ASR boundary in which to look for the energy dip


def _dip_inside_island(track: Track, word: dict, neighbour: dict | None, kind: str, k: int) -> dict | None:
    """Cut inside running speech.

    When the dropped neighbour word is spoken by the speaker in the same breath
    (no pause, so kept and dropped words share one voice island), extending the
    edge to the island end would keep the dropped words. Cut at the energy dip
    between the two words instead and report it as tight so it gets reviewed.
    A quieter neighbour (prompter) is left to the normal decay logic.
    """
    if neighbour is None:
        return None
    S, E, eb, fr, T = track.S, track.E, track.eb, track.fr, track.t
    n0, n1 = fr(neighbour["start"]), fr(neighbour["end"])
    if n1 <= n0 or n1 >= len(eb) or eb[n0:n1 + 1].max() < track.speaker_level:
        return None
    margin = int(round(0.03 / HOP))
    # the neighbour must really share the island: its middle lies inside it.
    # (An inflated ASR time can push the boundary into an island the neighbour never reached.)
    nb_mid = fr((float(neighbour["start"]) + float(neighbour["end"])) / 2)
    if not (S[k] <= nb_mid <= E[k]):
        return None
    if kind == "end":
        boundary = fr(neighbour["start"])
        if not (S[k] + margin < boundary < E[k] - margin):
            return None
        lo = min(fr(word["end"]), boundary)
        hi = max(fr(word["end"]), boundary)
    else:
        boundary = fr(neighbour["end"])
        if not (S[k] + margin < boundary < E[k] - margin):
            return None
        lo = min(fr(word["start"]), boundary)
        hi = max(fr(word["start"]), boundary)
    if float(word["end"]) - float(word["start"]) < 0.06:
        # a squashed ASR token: its real extent is unknown, so the dip found
        # near it may sit inside the kept word itself. Probe a 1-3 s piece.
        return {"status": "unsafe", "cut": None, "voice": None, "room_ms": None, "gap_ms": 0,
                "blockers": ["running speech and the kept word's ASR timing is implausible (<60 ms): "
                             "transcribe a 1-3 s piece to place this cut"]}
    w = int(round(DIP_SEARCH / HOP))
    a, b = max(S[k], lo - w), min(E[k], hi + w)
    if b <= a:
        return None
    p = a + int(np.argmin(track.act[a:b + 1]))
    cut = T(p)
    blockers = ["no pause next to the dropped neighbour word: cut at the energy dip between the words"]
    # A sibilant run (s/z/x) next to the dip is shared by the two words ("dez só").
    # It belongs to the kept word when that word ends (or starts) with a sibilant
    # letter; otherwise it is the dropped word's and stays out.
    hiss = lambda i: track.hf[i] - eb[i] > -15.0 and track.act[i] > 6.0
    kept = _fold_word(word.get("text", ""))
    if kind == "end":
        q0 = _hiss_run_start(hiss, p, len(eb))
        q = q0 if q0 is not None else p
        while q0 is not None and q + 2 < len(eb) and (hiss(q + 1) or hiss(q + 2)):  # tolerate a 5 ms hole
            q += 1
        if q0 is not None and q - q0 >= 4 and kept[-1:] in SIBILANT:
            cut = T(q) + HOP / 2
            blockers.append("word-final sibilant shared with the dropped word: kept with the kept word")
    else:
        r0 = _hiss_run_start(hiss, p, len(eb))
        r = r0 if r0 is not None else p
        while r0 is not None and r + 2 < len(eb) and (hiss(r + 1) or hiss(r + 2)):
            r += 1
        if r0 is not None and r - r0 >= 4 and kept[:1] not in SIBILANT:
            cut = T(r) + HOP / 2   # hiss after the dip is the dropped word's final sibilant
            blockers.append("sibilant after the dip belongs to the dropped word: start after it")
    return {"status": "tight", "cut": round(float(cut), 4), "voice": round(float(cut), 4), "room_ms": 0, "gap_ms": 0,
            "dip_db": round(float(eb[p]), 1), "dip_above_floor_db": round(float(track.act[p]), 1),
            "blockers": blockers}


SIBILANT = set("szx")


def _hiss_run_start(hiss, p: int, n: int, reach: int = 6) -> int | None:
    """First sibilant frame within ~30 ms after the dip (the dip sits just before the hiss)."""
    return next((i for i in range(p + 1, min(n, p + reach + 1)) if hiss(i)), None)


def _fold_word(t: str) -> str:
    import unicodedata
    t = "".join(c for c in unicodedata.normalize("NFKD", t.lower()) if not unicodedata.combining(c))
    return "".join(c for c in t if c.isalpha())


def edge(track: Track, word: dict, neighbour: dict | None, kind: str, lead: float, tail: float, max_gap: float, desc_db: float) -> dict:
    S, E, pk, eb, T, fr = track.S, track.E, track.peak, track.eb, track.t, track.fr
    lvl = track.speaker_level
    mid = fr((float(word["start"]) + float(word["end"])) / 2)
    near = [k for k in range(len(S)) if E[k] >= mid - 60 and S[k] <= mid + 60]
    cand = [k for k in near if pk[k] >= lvl] or near
    if not cand:
        return {"status": "unsafe", "reason": "no voice near the anchor word", "cut": None}
    k = max(cand, key=lambda j: (S[j] <= mid <= E[j], pk[j]))
    blockers = []
    if pk[k] < lvl:
        blockers.append("only quieter-than-speaker voice near the anchor (prompter/room?)")
    dip = _dip_inside_island(track, word, neighbour, kind, k)
    if dip is not None:
        return dip
    if kind == "end":
        lim = fr(float(neighbour["start"]) - 0.05) if neighbour else 10 ** 9
        j = k
        while j + 1 < len(S) and (track.is_speaker(j + 1) or track.is_tail(j + 1)) and (S[j + 1] - E[j]) * HOP <= max_gap and S[j + 1] < lim:
            j += 1
        e = E[j]
        strong = [i for i in range(S[j], e + 1) if eb[i] >= lvl - desc_db] if pk[j] >= lvl else []
        p = max(strong) if strong else e
        while p < e and not (eb[p + 1] > eb[p] + 3):
            p += 1
        voice = T(p) + HOP / 2
        nxt = T(S[j + 1]) - HOP / 2 if j + 1 < len(S) else None
        if p < e:  # another (quieter) voice is glued to the decay
            nxt = T(p + 1)
            blockers.append("decay runs into a quieter voice without a pause")
        cut = voice + tail
        room_limit = None if nxt is None else nxt - 0.02
        if room_limit is not None and cut > room_limit:
            cut = max(room_limit, voice + 0.01) if room_limit > voice else (voice + nxt) / 2
        room = cut - voice
        gap = None if nxt is None else nxt - voice
    else:
        lim = fr(float(neighbour["end"]) + 0.05) if neighbour else -1
        j = k
        while j - 1 >= 0 and pk[j - 1] >= lvl and (S[j] - E[j - 1]) * HOP <= max_gap and E[j - 1] > lim:
            j -= 1
        s0 = S[j]
        strong = [i for i in range(s0, E[j] + 1) if eb[i] >= lvl - desc_db] if pk[j] >= lvl else []
        p = min(strong) if strong else s0
        while p > s0 and not (eb[p - 1] > eb[p] + 3):
            p -= 1
        voice = T(p) - HOP / 2
        prv = T(E[j - 1]) + HOP / 2 if j > 0 else None
        if p > s0:
            prv = T(p - 1)
            blockers.append("onset is glued to a quieter voice without a pause")
        cut = voice - lead
        room_limit = None if prv is None else prv + 0.02
        if room_limit is not None and cut < room_limit:
            cut = min(room_limit, voice - 0.01) if room_limit < voice else (voice + prv) / 2
        room = voice - cut
        gap = None if prv is None else voice - prv
    status = "safe"
    if gap is not None and gap < 0.03:
        status = "tight"
    if pk[k] < lvl:
        status = "unsafe"
    return {"status": status, "cut": round(float(cut), 4), "voice": round(float(voice), 4),
            "room_ms": round(room * 1000), "gap_ms": None if gap is None else round(gap * 1000), "blockers": blockers}


def protect_ranges(edl: dict, edit_dir: Path, lead=0.03, tail=0.08, active_db=12.0, speaker_drop=13.0,
                   join_gap=0.07, max_gap=0.16, desc_db=12.0) -> tuple[dict, dict]:
    sources = edl.get("sources", {})
    ctx: dict[str, tuple[list[dict], Track]] = {}
    for name in {r["source"] for r in edl.get("ranges", [])}:
        if name not in sources:
            raise ValueError(f"EDL source is not declared: {name}")
        tp = edit_dir / "transcripts" / f"{name}.json"
        if not tp.exists():
            raise FileNotFoundError(f"transcript missing: {tp}")
        words = load_words(tp)
        env = energy_cache(resolve_path(sources[name], edit_dir), edit_dir)
        ctx[name] = (words, Track(env["broad"], env["hf"], words, active_db, speaker_drop, join_gap))
    out, exceptions = [], []
    for index, item in enumerate(edl.get("ranges", [])):
        words, track = ctx[item["source"]]
        si = find_anchor_word(words, float(item.get("word_start", item["start"])), "start")
        ei = find_anchor_word(words, float(item.get("word_end", item["end"])), "end")
        new = dict(item)
        if si is None or ei is None or si > ei:
            exceptions.append({"range": index, "source": item["source"], "edge": "range", "status": "unsafe",
                               "reason": "no transcript word anchor within 600 ms (or start after end)"})
            out.append(new)
            continue
        first, last = words[si], words[ei]
        n = len(edl.get("ranges", []))
        # the first/last range of the program gets more room: nothing is joined there
        st_lead = max(lead, OPEN_CLOSE_ROOM) if index == 0 else lead
        en_tail = max(tail, OPEN_CLOSE_ROOM) if index == n - 1 else tail
        st = edge(track, first, words[si - 1] if si > 0 else None, "start", st_lead, tail, max_gap, desc_db)
        en = edge(track, last, words[ei + 1] if ei + 1 < len(words) else None, "end", lead, en_tail, max_gap, desc_db)
        new["semantic_start"], new["semantic_end"] = float(first["start"]), float(last["end"])
        if st["cut"] is not None:
            new["start"] = st["cut"]
        if en["cut"] is not None:
            new["end"] = en["cut"]
        new["edge_energy"] = {"start": {**st, "word": first.get("text", "")}, "end": {**en, "word": last.get("text", "")},
                              "speaker_level_db": round(track.speaker_level, 1)}
        for side, d, w in (("start", st, first), ("end", en, last)):
            if d["status"] != "safe":
                exceptions.append({"range": index, "source": item["source"], "edge": side, "word": w.get("text", ""), **d})
        if new["end"] <= new["start"]:
            exceptions.append({"range": index, "source": item["source"], "edge": "range", "status": "unsafe",
                               "reason": "zero or negative duration after edge refinement"})
        out.append(new)
    protected = dict(edl)
    protected["ranges"] = out
    protected["edge_method"] = "energy"
    unsafe = [e for e in exceptions if e.get("status") == "unsafe"]
    tight = [e for e in exceptions if e.get("status") == "tight"]
    report = {"status": "unsafe" if unsafe else ("tight" if tight else "safe"), "ranges": len(out),
              "edges": 2 * len(out), "unsafe": len(unsafe), "tight": len(tight), "exceptions": exceptions}
    return protected, report


def main() -> None:
    ap = argparse.ArgumentParser(description="Speech cut edges from the speaker's energy, anchored by transcript words")
    ap.add_argument("edl", type=Path)
    ap.add_argument("-o", "--output", type=Path)
    ap.add_argument("--report", type=Path)
    ap.add_argument("--edit-dir", type=Path)
    ap.add_argument("--lead", type=float, default=0.03, help="room before the voice onset (s)")
    ap.add_argument("--tail", type=float, default=0.08, help="room after the voice decay (s)")
    ap.add_argument("--active-db", type=float, default=12.0)
    ap.add_argument("--speaker-drop", type=float, default=13.0, help="dB below p75 word peak that still counts as the speaker")
    ap.add_argument("--max-gap", type=float, default=0.16, help="largest pause inside one word/phrase to cross (s)")
    ap.add_argument("--check-only", action="store_true")
    a = ap.parse_args()
    edit_dir = (a.edit_dir or a.edl.parent).resolve()
    edl = json.loads(a.edl.read_text(encoding="utf-8"))
    protected, report = protect_ranges(edl, edit_dir, lead=a.lead, tail=a.tail, active_db=a.active_db,
                                       speaker_drop=a.speaker_drop, max_gap=a.max_gap)
    print(f"edge energy: {report['status']} | {report['edges']} edges | {report['tight']} tight | {report['unsafe']} unsafe")
    for e in report["exceptions"]:
        print(f"  range {e['range']} {e['edge']} {e.get('word','')}: {e['status']} {e.get('reason') or '; '.join(e.get('blockers', []))}")
    if a.report:
        a.report.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    if not a.check_only:
        out = a.output or a.edl.with_name(a.edl.stem + ".safe.json")
        out.write_text(json.dumps(protected, indent=2, ensure_ascii=False), encoding="utf-8")
    sys.exit(2 if report["status"] == "unsafe" else 0)


if __name__ == "__main__":
    main()
