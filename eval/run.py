#!/usr/bin/env python3
"""Re-measure the word lists against the public gold set, and check the sampling estimate.

  python3 eval/run.py [--cache DIR] [--lexicon lexicon.json]

Fetches the public instruction files named in public_gold.json (raw.githubusercontent.com),
splits them into rule units with scan.py, and scores the first-pass guess against one reader's
labels. Then it treats those labels as the reader and replays label.py's sample-and-estimate
many times to see how often the 95% interval holds the true value.
"""
import argparse, hashlib, json, os, random, re, sys, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'skills', 'harness-maze', 'scripts'))
import scan, label  # noqa: E402

# The v0.1.0 patterns, kept only as the baseline to compare against.
V1_DIRECTIVE = re.compile(
    r"\b(must|never|always|do not|don't|should|shall|required?|only|avoid|make sure|ensure|"
    r"prefer|forbidden|not allowed|need to|have to|no more than|at most|at least)\b"
    r"|^(?:[-*+]|\d+[.)])?\s*(?:\*\*)?(use|run|ask|wait|stop|merge|push|commit|write|read|keep|follow|"
    r"check|put|add|open|call|create|update|delete|leave|tell|post|reply|save|record|mark|close|"
    r"start|end|send|link|name|give|load|skip|treat|report|confirm|verify|bump|tag|take|watch|flag|"
    r"pick|list|look|set|install|test|review|move|remove|rename|set up)\b"
    r"|^(?:[-*+]|\d+[.)])?\s*(?:if|when|unless|whenever)\b[^,]*,", re.I)
V1_REASON = re.compile(
    r"\b(because|since|so that|otherwise|in order to|to avoid|to prevent|why|reason|"
    r"incident|lesson|caused|broke|so we|which means|this keeps|this avoids)\b|\(see ", re.I)

def load(path):
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)



def fetch(name, s, cache):
    path = os.path.join(cache, name)
    if not os.path.exists(path):
        url = f"https://raw.githubusercontent.com/{s['repo']}/{s['branch']}/{s['path']}"
        with urllib.request.urlopen(url, timeout=30) as r, open(path, 'wb') as fh:
            fh.write(r.read())
    return path


def score(rows, guess):
    tp = fp = fn = rt = rf = rn = pd = pn = gd = gn = 0
    for text, d, r in rows:
        p, w = guess(text)
        tp += p and d; fp += p and not d; fn += (not p) and d
        if p and d:
            rt += w and r; rf += w and not r; rn += (not w) and r
        pd += p; pn += p and not w; gd += d; gn += d and not r
    P, R = tp / max(tp + fp, 1), tp / max(tp + fn, 1)
    return (f"directive P {P:.2f} R {R:.2f} F1 {2 * P * R / max(P + R, 1e-9):.2f} | "
            f"reason P {rt / max(rt + rf, 1):.2f} R {rt / max(rt + rn, 1):.2f} | "
            f"no-reason share: guessed {100 * pn / max(pd, 1):.0f}%, reader {100 * gn / max(gd, 1):.0f}%")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--cache', default=os.path.join(HERE, '.cache'))
    ap.add_argument('--lexicon')
    ap.add_argument('--rounds', type=int, default=400)
    a = ap.parse_args()
    os.makedirs(a.cache, exist_ok=True)
    gold = load(os.path.join(HERE, 'public_gold.json'))
    lex = scan.load_lexicon(a.lexicon)

    text_of, lines, wrapped, drifted = {}, 0, 0, 0
    for name, s in gold['sources'].items():
        raw = open(fetch(name, s, a.cache), 'rb').read()
        drifted += hashlib.sha256(raw).hexdigest() != s['sha256']
        for u in scan.units(raw.decode('utf-8', 'replace')):
            text_of[(name, hashlib.sha1(u['text'].encode()).hexdigest()[:12])] = u['text']
            n = u['end'] - u['line'] + 1
            lines += n
            wrapped += n if n > 1 else 0
    rows = {'dev': [], 'test': []}
    for u in gold['units']:
        t = text_of.get((u['src'], u['hash']))
        if t is not None:
            rows[u['split']].append((t, u['d'], u['r']))
    found = len(rows['dev']) + len(rows['test'])
    print(f"{len(gold['sources'])} files ({drifted} changed since the labels were made), "
          f"{found} of {len(gold['units'])} gold units found")
    print(f"{len(text_of)} rule units from {lines} content lines; {100 * wrapped / lines:.0f}% of lines sit in a "
          f"unit that spans several lines (a line-by-line reader splits those rules apart)\n")
    new = lambda t: scan.guess(t, 'en', lex)
    old = lambda t: (bool(V1_DIRECTIVE.search(t)), bool(V1_REASON.search(t)))
    for split in ('dev', 'test'):
        print(f"{split} (n={len(rows[split])})")
        print(f"  v0.1 regex : {score(rows[split], old)}")
        print(f"  word lists : {score(rows[split], new)}")

    # Sampling check: the gold labels play the reader on a 'harness' made of all found units.
    pop = rows['dev'] + rows['test']
    truth = 100 * sum(d and not r for _, d, r in pop) / max(sum(d for _, d, _ in pop), 1)
    strata = {}
    for t, d, r in pop:
        g = new(t)
        strata.setdefault(label.stratum(dict(directive=g[0], reason=g[1])), []).append((d, bool(d and r)))
    rng, hit, width = random.Random(0), 0, 0.0
    n = 120
    for i in range(a.rounds):
        smp = {k: (len(v), rng.sample(v, min(len(v), max(20, round(n * len(v) / len(pop)))))) for k, v in strata.items()}
        e = label.estimate(smp, seed=i, rounds=400)
        hit += e['no_reason_pct_low'] - 0.5 <= truth <= e['no_reason_pct_high'] + 0.5
        width += e['no_reason_pct_high'] - e['no_reason_pct_low']
    judged = sum(len(s) for _, s in smp.values())
    print(f"\nsampling check: true no-reason share {truth:.0f}% over {len(pop)} units; judging {judged} of them, "
          f"the 95% interval held the truth in {100 * hit / a.rounds:.0f}% of {a.rounds} runs "
          f"(mean width {width / a.rounds:.0f} points)")


if __name__ == '__main__':
    main()
