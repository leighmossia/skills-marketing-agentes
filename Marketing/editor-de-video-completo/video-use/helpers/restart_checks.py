"""Conservative editorial candidates, never automatic deletions. Seconds throughout."""
import hashlib
import json
import math
import re
import unicodedata


def normalized(text):
    return re.findall(r"\w+", unicodedata.normalize('NFKD', text.lower()).encode('ascii', 'ignore').decode())


def restart_candidates(words, speech=()):
    words = sorted(words, key=lambda w: float(w.get('start', w.get('start_sec', 0))))
    tokens = []
    for w in words:
        for token in normalized(w.get('text', '')):
            tokens.append((token, float(w.get('start', w.get('start_sec', 0))), float(w.get('end', w.get('end_sec', 0)))))
    flags = []
    def add(kind, start, end, **details):
        item = dict(type=kind, severity='blocker', start=start, end=end, **details)
        item['id'] = hashlib.sha256(json.dumps(item, sort_keys=True).encode()).hexdigest()[:20]
        if item not in flags:
            flags.append(item)
    # Adjacent repetitions and repeated prefixes after up to three repair words.
    # No silence requirement; includes single-word stutters and rhetorical repeats.
    for i in range(len(tokens)):
        for size in range(1, min(8, len(tokens)-i)+1):
            for skip in range(4 if size > 1 or len(tokens[i][0]) > 3 else 1):
                j = i + size + skip
                if j+size > len(tokens) or tokens[j][1]-tokens[i][2] > 8:
                    continue
                if [t[0] for t in tokens[i:i+size]] == [t[0] for t in tokens[j:j+size]]:
                    add('repeated_word_or_prefix', tokens[i][1], tokens[j+size-1][2], text=' '.join(t[0] for t in tokens[i:i+size]))
    for w in words:
        if re.search(r'(?:\.\.\.|…|—|-)\s*$', w.get('text', '')):
            add('abandoned_phrase', float(w.get('start', w.get('start_sec', 0))), float(w.get('end', w.get('end_sec', 0))))
    for left, right in zip(speech, speech[1:]):
        gap = right[0]-left[1]
        if not .08 <= gap < .75:
            continue
        spanning = [t for t in tokens if t[1] < left[1] and t[2] > right[0] and t[2]-t[1] >= .45]
        if spanning or left[1]-left[0] <= 1.5:
            add('short_restart_candidate', left[0], right[1], gap_ms=round(gap*1000), spanning_tokens=[t[0] for t in spanning])
    return flags


def review_signature(source, start, end, words, speech):
    payload = [source, start, end, words, speech]
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def restart_gate(review, signature, start, end, flags):
    """Require full interval coverage and explicit resolutions, bound to current data."""
    if not isinstance(review, dict) or review.get('signature') != signature:
        return False
    if not review.get('checked_by') or review.get('method') not in ('audition', 'overlapping_window_asr') or not review.get('evidence'):
        return False
    cursor = start
    try:
        for a, b in sorted(review.get('coverage', [])):
            if not math.isfinite(a) or not math.isfinite(b) or a > cursor + .001 or b < a:
                return False
            cursor = max(cursor, b)
        if cursor < end - .001:
            return False
    except (TypeError, ValueError):
        return False
    resolutions = review.get('resolutions', {})
    return all(isinstance(resolutions.get(f['id']), dict)
               and resolutions[f['id']].get('decision') == 'keep_intentional'
               and resolutions[f['id']].get('reason')
               and resolutions[f['id']].get('evidence') for f in flags)
