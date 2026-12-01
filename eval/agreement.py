#!/usr/bin/env python3
"""Do fresh agents judge rule units the way the gold reader did, and the way each other do?

  python3 eval/agreement.py --work ~/hm-agree [--models haiku:2,sonnet:2] [--out agreement_runs.json]
  python3 eval/agreement.py --report agreement_runs.json
  python3 eval/agreement.py --units my_units.json ...   # [{text, section, d, r}], e.g. a private sample

Each run is one headless Claude Code session (`claude -p`) that gets label.py's instructions and
the held-out half of the public gold set with every label and guess removed, and returns a kind
and r for each unit. Scores: against the gold reader, and Cohen's kappa between runs on the three
classes (not a directive / directive without a reason / directive with a reason).
"""
import argparse, hashlib, itertools, json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'skills', 'harness-maze', 'scripts'))
import scan, label  # noqa: E402


def load(path):
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)


def public_units(cache, split='test'):
    gold = load(os.path.join(HERE, 'public_gold.json'))
    found = {}
    for name in gold['sources']:
        path = os.path.join(cache, name)
        if not os.path.exists(path):
            sys.exit(f'{path} missing: run eval/run.py once to fetch the corpus')
        with open(path, encoding='utf-8') as fh:
            for u in scan.units(fh.read()):
                found[(name, hashlib.sha1(u['text'].encode()).hexdigest()[:12])] = u
    out = []
    for g in gold['units']:
        u = found.get((g['src'], g['hash']))
        if u and g['split'] == split:
            out.append(dict(key=g['hash'], text=u['text'], section=u['section'], d=g['d'], r=g['r']))
    return out


FORMATS = {
    'kind': "Answer with one line per unit and nothing else, in the form `i,K,r` where K is R (rule), F (fact), "
            "P (pointer), D (data) or O (other) and r is 1 or 0 (r is 0 unless K is R).",
    'dr': "Answer with one line per unit and nothing else, in the form `i,d,r` where d and r are 1 or 0 "
          "(r is 0 whenever d is 0).",
}


def ask(job):
    units, model, rep, work, how, fmt = job
    body = json.dumps([dict(i=i, section=u.get('section', ''), text=u['text']) for i, u in enumerate(units)], ensure_ascii=False)
    prompt = how + "\n\nDo not use any tools. " + (FORMATS[fmt] if fmt in FORMATS else fmt) + " Units:\n" + body
    p = subprocess.run(['claude', '-p', prompt, '--output-format', 'json', '--model', model, '--setting-sources', 'project'],
                       cwd=work, capture_output=True, text=True, timeout=1200, stdin=subprocess.DEVNULL)
    try:
        r = json.loads(p.stdout)
    except ValueError:
        return dict(model=model, rep=rep, labels=None, error=p.stderr[-200:])
    got = {int(i): (d in '1R', d in '1R' and w == '1') for i, d, w in re.findall(r'^\s*(\d+)\s*,\s*([01RFPDO])\s*,\s*([01])\s*$', r.get('result') or '', re.M)}
    ok = len(got) == len(units) and all(i in got for i in range(len(units)))
    return dict(model=model, rep=rep, cost=r.get('total_cost_usd'), served=sorted(r.get('modelUsage', {})),
                labels=[got[i] for i in range(len(units))] if ok else None, answered=len(got))


def cls(d, r):
    return 0 if not d else 2 if r else 1


def kappa(a, b):
    n = len(a)
    po = sum(x == y for x, y in zip(a, b)) / n
    pe = sum((a.count(k) / n) * (b.count(k) / n) for k in (0, 1, 2))
    return (po - pe) / (1 - pe) if pe < 1 else 1.0


def report(data):
    gold = [cls(d, r) for d, r in data['gold']]
    runs = [r for r in data['runs'] if r.get('labels')]
    print(f"{len(gold)} units, {len(runs)} complete runs of {len(data['runs'])}; gold: "
          f"{sum(g > 0 for g in gold)} directives, no-reason share {100 * gold.count(1) / max(sum(g > 0 for g in gold), 1):.0f}%\n")
    print("run            directive P / R / F1     reason P / R    no-reason share   same class as gold   kappa vs gold")
    for r in runs:
        c = [cls(d, w) for d, w in r['labels']]
        tp = sum(x > 0 and g > 0 for x, g in zip(c, gold)); fp = sum(x > 0 and g == 0 for x, g in zip(c, gold)); fn = sum(x == 0 and g > 0 for x, g in zip(c, gold))
        rt = sum(x == 2 and g == 2 for x, g in zip(c, gold)); rf = sum(x == 2 and g == 1 for x, g in zip(c, gold)); rn = sum(x == 1 and g == 2 for x, g in zip(c, gold))
        P, R = tp / max(tp + fp, 1), tp / max(tp + fn, 1)
        r['_c'] = c
        print(f"{r['model'] + ' #' + str(r['rep']):14} {P:.2f} / {R:.2f} / {2 * P * R / max(P + R, 1e-9):.2f}       {rt / max(rt + rf, 1):.2f} / {rt / max(rt + rn, 1):.2f}"
              f"     {100 * c.count(1) / max(sum(x > 0 for x in c), 1):3.0f}%              {100 * sum(x == g for x, g in zip(c, gold)) / len(gold):3.0f}%                 {kappa(c, gold):.2f}")
    pairs = [(a, b, kappa(a['_c'], b['_c'])) for a, b in itertools.combinations(runs, 2)]
    same = [k for a, b, k in pairs if a['model'] == b['model']]
    diff = [k for a, b, k in pairs if a['model'] != b['model']]
    mean = lambda xs: sum(xs) / len(xs) if xs else float('nan')
    print(f"\nkappa between runs: same model {mean(same):.2f} ({len(same)} pairs), different models {mean(diff):.2f} ({len(diff)} pairs)")
    print(f"total cost ${sum(r.get('cost') or 0 for r in data['runs']):.2f}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--work')
    ap.add_argument('--models', default='haiku:2,sonnet:2')
    ap.add_argument('--out', default='agreement_runs.json')
    ap.add_argument('--cache', default=os.path.join(HERE, '.cache'))
    ap.add_argument('--units')
    ap.add_argument('--format', default='kind', help="'kind' (label.py's kinds), 'dr' (the two yes/no answers used before 0.4), or your own sentence")
    ap.add_argument('--split', default='test', choices=['dev', 'test'])
    ap.add_argument('--how', help='a file with labelling instructions to use instead of label.HOW; '
                                  'how_before_codebook.txt with --format dr repeats the 0.3 baseline')
    ap.add_argument('--report')
    a = ap.parse_args()
    if a.report:
        return report(load(a.report))
    if not a.work:
        sys.exit('--work DIR is required: an empty directory outside any repository')
    os.makedirs(a.work, exist_ok=True)
    units = load(a.units) if a.units else public_units(a.cache, a.split)
    how = label.HOW
    if a.how:
        with open(a.how, encoding='utf-8') as fh:
            how = fh.read()
    jobs = [(units, m, i, a.work, how, a.format) for m, _, n in (s.partition(':') for s in a.models.split(',')) for i in range(int(n or 1))]
    with ThreadPoolExecutor(6) as ex:
        runs = list(ex.map(ask, jobs))
    data = dict(split=a.split, how=how, keys=[u.get('key') for u in units], gold=[(u['d'], bool(u['d'] and u['r'])) for u in units], runs=runs)
    with open(a.out, 'w', encoding='utf-8') as fh:
        json.dump(data, fh)
    report(data)


if __name__ == '__main__':
    main()
