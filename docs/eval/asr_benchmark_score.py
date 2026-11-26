"""Chấm benchmark ASR 2026-11-26 (docs/eval-notes.md, add-transcribe-providers task 6.3).

Chạy: python3 -I docs/eval/asr_benchmark_score.py ~/.vietsub/benchmark-asr-2026-11-26
Chỉ đọc file JSON/VTT đã lưu, không gọi mạng.
"""
import json, re, sys, difflib
from pathlib import Path
B = Path(sys.argv[1])
def vtt_words(p):
    out = []
    seen = None
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or "-->" in line or line.startswith(("WEBVTT", "Kind:", "Language:", "NOTE")) or line.isdigit():
            continue
        line = re.sub(r"<[^>]+>", "", line)
        if line == seen: continue
        seen = line
        out.extend(line.split())
    return out
def dg(d): return [w.get("punctuated_word") or w["word"] for w in d["results"]["channels"][0]["alternatives"][0]["words"]]
def rev(d):
    out = []
    for m in d["transcript"]["monologues"]:
        for e in m["elements"]:
            if e["type"] == "text": out.append(e["value"])
    return out
def aai(d): return [w["text"] for w in d["words"]]
def wh(d):
    if d.get("words"): return [w["word"] for w in d["words"]]
    return d["text"].split()
LOADERS = {"whisper_informal.json": ("whisper-1", wh), "deepgram_nova3.json": ("Deepgram nova-3", dg),
           "assemblyai_37.json": ("AssemblyAI stt-3-7", aai), "revai_machine_verbatim.json": ("Rev.ai machine", rev)}
CONTR = {"gonna": ["going", "to"], "wanna": ["want", "to"], "gotta": ["got", "to"]}
FILL = {"um","umm","uh","uhh","uhm","erm","mm","hmm"}
def norm(tok):
    t = re.sub(r"[^a-z0-9']", "", tok.lower().replace("’", "'"))
    return "" if t in FILL else t
def toks(words): return [t for t in (norm(p) for w in words for p in w.replace("-", " ").split()) if t]
def expand(ts):
    out = []
    for t in ts: out.extend(CONTR.get(t, [t]))
    return out
def wer(ref, hyp):
    # khoảng cách Levenshtein theo token
    prev = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        cur = [i] + [0] * len(hyp)
        for j, h in enumerate(hyp, 1):
            cur[j] = min(prev[j] + 1, cur[j-1] + 1, prev[j-1] + (r != h))
        prev = cur
    return prev[-1] / len(ref)
res = {}
vid = B / "JN6TrB3Zfsk"
ref = toks(vtt_words(vid / "manual_subs.en.vtt"))
ref_c = [i for i, t in enumerate(ref) if t in CONTR]
res["ref_words"] = len(ref); res["ref_contractions"] = len(ref_c)
for f, (label, fn) in LOADERS.items():
    p = vid / f
    if not p.exists(): continue
    hyp = toks(fn(json.loads(p.read_text())))
    # contraction catch: align ref vs hyp; ref contraction counted if aligned hyp token equal
    sm = difflib.SequenceMatcher(None, ref, hyp, autojunk=False)
    m = {}
    for a, b, n in sm.get_matching_blocks():
        for k in range(n): m[a + k] = b + k
    caught = sum(1 for i in ref_c if i in m)
    extra = sum(1 for t in hyp if t in CONTR) 
    res[label] = {"caught": caught, "rate": round(caught / len(ref_c) * 100, 1), "hyp_contr": extra,
                  "wer": round(wer(expand(ref), expand(hyp)) * 100, 1), "words": len(hyp)}
for v in ("m0WGNHWzhvU", "29RNfxge9ws"):
    row = {}
    for f, (label, fn) in LOADERS.items():
        p = B / v / f
        if p.exists():
            ts = toks(fn(json.loads(p.read_text())))
            row[label] = {c: ts.count(c) for c in CONTR}
    res[v] = row
print(json.dumps(res, ensure_ascii=False, indent=1))

from datetime import datetime
for v in ("JN6TrB3Zfsk", "m0WGNHWzhvU", "29RNfxge9ws"):
    r = json.loads((B / v / "revai_machine_verbatim.json").read_text())["job"]
    f = lambda s: datetime.fromisoformat(s.replace("Z", "+00:00"))
    d = json.loads((B / v / "deepgram_nova3.json").read_text())["metadata"]["duration"]
    print(v, "rev.ai xử lý (s):", round((f(r["completed_on"]) - f(r["created_on"])).total_seconds()),
          "độ dài audio (s):", round(d, 1))
