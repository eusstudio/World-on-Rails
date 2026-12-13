#!/usr/bin/env python3
"""List narration words the voice would skip (no pronunciation), for every episode in the queue.

  KOKORO_DIR=models/kokoro-multi-lang-v1_0 python3 tools/check_words.py [episode folders...]

Kokoro silently drops words it can't pronounce, so a place name missing here is missing from the video.
Fix one by adding it to the episode's "lexicon" (word -> phonemes) or, for accented spellings, "spell".
Exits 1 if any word is missing.
"""
import glob, json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import render_rail as R
sys.path.append(os.path.join(ROOT, "longform"))
import speech

eps = sys.argv[1:] or sorted(glob.glob(os.path.join(ROOT, "episodes", "*")) + glob.glob(os.path.join(ROOT, "episodes-long", "*")))
posted = json.load(open(os.path.join(ROOT, "state", "posted.json")))
tokens = {l.rsplit(" ", 1)[0] for l in open(os.path.join(R.KOKORO_DIR, "tokens.txt"), encoding="utf-8") if l.strip()}
bad = 0
for ep in eps:
    name = os.path.basename(ep.rstrip("/"))
    if name in posted: continue
    if os.path.exists(os.path.join(ep, "long.json")):
        E = json.load(open(os.path.join(ep, "long.json"), encoding="utf-8"))
        texts = [speech.say(b["say"]) for b in E["beats"] if b.get("say")] + ([speech.say(E["preview"]["say"])] if E.get("preview") else [])
    elif os.path.exists(os.path.join(ep, "episode.json")):
        E = json.load(open(os.path.join(ep, "episode.json"), encoding="utf-8"))
        texts = [R.spoken(s["say"], E.get("spell")) for s in E["scenes"]]
    else:
        continue
    lex = {**speech.LEX, **E.get("lexicon", {})}
    man = {k.lower() for k in lex}
    odd = sorted({p for v in lex.values() for p in v.split() if p not in tokens})
    if odd: bad += 1; print(f"{name}: unknown sound symbols in lexicon: {odd}")
    miss = sorted({w for t in texts for w in R.oov_words(t) if w.lower() not in man and not R.guess_phones(w)})
    bad += bool(miss)
    print(f"{name}: " + (", ".join(miss) if miss else "all words OK"))
sys.exit(1 if bad else 0)
