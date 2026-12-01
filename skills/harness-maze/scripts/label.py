#!/usr/bin/env python3
"""harness-maze label: let a reader, not a word list, decide what is an order and what says why.

scan.py guesses with word lists. That guess depends on the language and misses rules written
as plain description. This script hands rule units to a reader (you, or your agent) with the
guess hidden, then folds the reader's answers back into audit.json.

  python3 label.py sample audit.json -o labels.json [-n 150] [--all] [--seed 1] [--reuse old_labels.json]
  # the reader fills "d" and "r" for every unit in labels.json
  python3 label.py apply audit.json labels.json
  python3 label.py agree labels_reader1.json labels_reader2.json

--reuse carries answers over from an earlier labels file by text, so after a rescan only new or
reworded units need a reader. The sample is chosen by a hash of each unit's text, so a small edit
to the harness changes the sample only where the text changed. agree compares two readers on the
same units: if they disagree often, the directive count is a matter of taste, not of the harness.

Small harness (at most -n units): every unit is judged, the numbers are exact for that reader.
Large harness: a random sample is judged, stratified by the word-list guess. The headline
number becomes an estimate with a 95% interval, and the report says how often the word list
agreed with the reader on this harness. Works the same in any language.

Standard library only.
"""
import argparse, hashlib, json, os, random, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scan import summarize  # noqa: E402

HOW = ("For each unit set d and r. d: true if the unit tells the agent what to do, what not to do, or how "
       "something must be done here, in whatever grammatical form (order, ban, norm stated as fact, "
       "permission, 'when X, do Y'). false for description, reference, examples, headings, command "
       "catalogues. r: true only if d is true and the unit itself gives a why: a cause, a purpose, or what "
       "goes wrong otherwise. A pointer to another file or a decision id is not a why. Judge the meaning, "
       "not the wording. 'section' is the heading the unit sits under; use it as context.")

def load(path):
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)



def order(seed, r):
    """A stable pseudo-random rank: the same text keeps its rank when other lines change."""
    return hashlib.sha1(f"{seed}:{r['file']}:{r['text']}".encode('utf-8')).hexdigest()


def stratum(r):
    if r['directive'] is None:
        return 'unjudged'
    return 'order, no reason' if r['directive'] and not r['reason'] else 'order, reason' if r['directive'] else 'not an order'


def cmd_sample(a):
    audit = load(a.audit)
    recs = [r for r in audit['records'] if r.get('by') != 'reader']
    if a.all or len(recs) <= a.n:
        pick = list(recs)
    else:
        groups = {}
        for r in recs:
            groups.setdefault(stratum(r), []).append(r)
        # proportional, but never fewer than 20 from a stratum (or all of it): the small strata are
        # where the word list is most often wrong, and they decide the width of the interval
        want = {k: min(len(g), max(20, round(a.n * len(g) / len(recs)))) for k, g in groups.items()}
        pick = [r for k, g in sorted(groups.items()) for r in sorted(g, key=lambda r: order(a.seed, r))[:want[k]]]
    pick.sort(key=lambda r: order(a.seed, r))
    units = [dict(id=r['id'], file=r['file'], line=r['line'], section=r.get('section', ''),
                  text=r['text'], d=None, r=None) for r in pick]
    reused = 0
    if a.reuse:
        old = load(a.reuse).get('units', [])
        by_ft, by_t = {}, {}
        for u in old:
            if isinstance(u.get('d'), bool):
                by_ft[(u['file'], u['text'])] = u
                by_t.setdefault(u['text'], []).append(u)
        for u in units:
            hit = by_ft.get((u['file'], u['text']))
            if hit is None and len({(x['d'], x.get('r')) for x in by_t.get(u['text'], [])}) == 1:
                hit = by_t[u['text']][0]     # moved to another file, and every earlier answer agrees
            if hit is not None:
                u['d'], u['r'] = hit['d'], hit.get('r') if hit['d'] else False
                reused += 1
    out = dict(how=HOW, units=units)
    with open(a.out, 'w', encoding='utf-8') as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    print(f"{len(pick)} of {len(recs)} units to judge -> {a.out}"
          + ('' if len(pick) < len(recs) else ' (all of them: the result will be exact)')
          + (f"; {reused} answered from {a.reuse}, {len(pick) - reused} left for the reader" if a.reuse else ''))


def rates(sample):
    """sample: list of (d, r). Returns (share that are orders, share that are orders with no reason)."""
    n = len(sample)
    return (sum(d for d, _ in sample) / n, sum(d and not r for d, r in sample) / n) if n else (0.0, 0.0)


def estimate(strata, seed=1, rounds=2000):
    """strata: {name: (N, [(d, r), ...])}. Stratified estimate of directives and the no-reason share,
    with a percentile bootstrap interval (resampling inside each stratum)."""
    def point(samples):
        D = NR = 0.0
        for k, (N, _) in strata.items():
            pd, pn = rates(samples[k])
            D += N * pd
            NR += N * pn
        return D, NR

    base = {k: s for k, (_, s) in strata.items()}
    D, NR = point(base)
    rng, boots = random.Random(seed), []
    for _ in range(rounds):
        d, nr = point({k: [rng.choice(s) for _ in s] if len(s) < strata[k][0] else s for k, s in base.items()})
        if d > 0:
            boots.append((100 * nr / d, d))
    boots.sort()
    pct = lambda xs, q: xs[min(len(xs) - 1, max(0, int(q * len(xs))))] if xs else 0.0
    ds = sorted(d for _, d in boots)
    return dict(directive=round(D), no_reason=round(NR), no_reason_pct=round(100 * NR / D) if D else 0,
                no_reason_pct_low=round(pct([p for p, _ in boots], 0.025)),
                no_reason_pct_high=round(pct([p for p, _ in boots], 0.975)),
                directive_low=round(pct(ds, 0.025)), directive_high=round(pct(ds, 0.975)))


def cmd_apply(a):
    audit = load(a.audit)
    labels = load(a.labels)
    by_id = {r['id']: r for r in audit['records']}
    if any(r.get('by') == 'reader' for r in audit['records']):
        sys.exit('audit.json already holds reader labels. Run scan.py again, then apply one labels file.')
    todo, bad = [], []
    for u in labels.get('units', []):
        if u.get('id') not in by_id:
            bad.append(f"unknown unit id {u.get('id')!r} (rescan changed the file? sample again)")
        elif not isinstance(u.get('d'), bool) or (u['d'] and not isinstance(u.get('r'), bool)):
            todo.append(u.get('id'))
    if bad or todo:
        sys.exit('labels problems:\n  ' + '\n  '.join(bad + ([f"{len(todo)} units still need d and r (true/false), first: {todo[0]}"] if todo else [])))

    # how the word list did on the units the reader judged, before the reader's answers replace it
    agree = dict(n=0, same=0, tp=0, fp=0, fn=0)
    strata = {}
    for r in audit['records']:
        if r.get('by') != 'reader':
            strata.setdefault(stratum(r), [0, []])[0] += 1
    for u in labels['units']:
        rec = by_id[u['id']]
        d, w = u['d'], bool(u['d'] and u['r'])
        if rec.get('by') != 'reader':
            strata[stratum(rec)][1].append((d, w))
            if rec['directive'] is not None:
                agree['n'] += 1
                agree['same'] += rec['directive'] == d and (not d or rec['reason'] == w)
                agree['tp'] += rec['directive'] and d
                agree['fp'] += rec['directive'] and not d
                agree['fn'] += (not rec['directive']) and d
        rec.update(directive=d, reason=w, by='reader')

    census = all(r.get('by') == 'reader' for r in audit['records'])
    audit['summary']['method'] = 'reader' if census else 'sample'
    audit['summary'].pop('estimate', None)
    s = summarize(audit)
    if not census:
        empty = [k for k, (N, smp) in strata.items() if N and not smp]
        if empty:
            sys.exit(f"no judged units in stratum {empty}: sample again with label.py sample")
        est = estimate({k: (N, smp) for k, (N, smp) in strata.items() if N}, a.seed)
        est.update(judged=len(labels['units']), of=len(audit['records']))
        s['estimate'] = est
    if agree['n']:
        s['lexicon_check'] = dict(
            judged=agree['n'], agreement_pct=round(100 * agree['same'] / agree['n']),
            directive_precision=round(agree['tp'] / (agree['tp'] + agree['fp']), 2) if agree['tp'] + agree['fp'] else None,
            directive_recall=round(agree['tp'] / (agree['tp'] + agree['fn']), 2) if agree['tp'] + agree['fn'] else None)
    with open(a.out or a.audit, 'w', encoding='utf-8') as fh:
        json.dump(audit, fh, ensure_ascii=False, indent=1)
    if census:
        print(f"reader judged all {s['lines']} units: {s['directive']} directives, "
              f"{s['no_reason']} without a reason ({s['no_reason_pct']}%)")
    else:
        e = s['estimate']
        print(f"reader judged {e['judged']} of {e['of']} units: about {e['directive']} directives "
              f"({e['directive_low']}-{e['directive_high']}), {e['no_reason_pct']}% without a reason "
              f"(95% interval {e['no_reason_pct_low']}-{e['no_reason_pct_high']}%)")
    c = s.get('lexicon_check')
    if c:
        print(f"word list vs reader on {c['judged']} units: same answer {c['agreement_pct']}%, "
              f"directive precision {c['directive_precision']}, recall {c['directive_recall']}")


def kappa(pairs):
    """Cohen's kappa for two readers' labels on the same units."""
    n = len(pairs)
    if not n:
        return None
    po = sum(x == y for x, y in pairs) / n
    cats = {c for p in pairs for c in p}
    pe = sum((sum(x == c for x, _ in pairs) / n) * (sum(y == c for _, y in pairs) / n) for c in cats)
    return round((po - pe) / (1 - pe), 2) if pe < 1 else 1.0


def cmd_agree(a):
    one, two = load(a.first)['units'], load(a.second)['units']
    cls = lambda u: 'not an order' if not u['d'] else 'order, reason' if u.get('r') else 'order, no reason'
    by_id = {u['id']: u for u in two if isinstance(u.get('d'), bool)}
    by_text = {(u['file'], u['text']): u for u in two if isinstance(u.get('d'), bool)}
    pairs, diff = [], []
    for u in one:
        if not isinstance(u.get('d'), bool):
            continue
        v = by_id.get(u['id']) or by_text.get((u['file'], u['text']))
        if v is None:
            continue
        pairs.append((u, v))
        if cls(u) != cls(v):
            diff.append(f"{u['file']}:{u['line']}  {cls(u)} / {cls(v)}  {u['text'][:90]}")
    if not pairs:
        sys.exit('the two files share no judged units')
    d = [(u['d'], v['d']) for u, v in pairs]
    c = [(cls(u), cls(v)) for u, v in pairs]
    res = dict(units=len(pairs), directive_agreement_pct=round(100 * sum(x == y for x, y in d) / len(d)),
               directive_kappa=kappa(d), label_agreement_pct=round(100 * sum(x == y for x, y in c) / len(c)),
               label_kappa=kappa(c), disagreements=diff)
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return
    print(f"{res['units']} units judged by both: order or not agrees {res['directive_agreement_pct']}% "
          f"(kappa {res['directive_kappa']}), full label agrees {res['label_agreement_pct']}% (kappa {res['label_kappa']})")
    print('kappa below 0.6 means the readers do not share a definition yet: settle it before trusting the count.'
          if (res['label_kappa'] or 0) < 0.6 else 'the readers share a definition well enough to trust one of them.')
    for line in diff[:40]:
        print('  ' + line)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('sample', help='write the units a reader should judge')
    s.add_argument('audit')
    s.add_argument('-o', '--out', default='labels.json')
    s.add_argument('-n', type=int, default=150, help='judge everything up to this many units, sample beyond it')
    s.add_argument('--all', action='store_true', help='judge every unit however many there are')
    s.add_argument('--seed', type=int, default=1)
    s.add_argument('--reuse', metavar='OLD_LABELS', help='fill in answers from an earlier labels file by text')
    s.set_defaults(fn=cmd_sample)
    p = sub.add_parser('apply', help='fold judged units back into audit.json')
    p.add_argument('audit')
    p.add_argument('labels')
    p.add_argument('-o', '--out', help='write here instead of updating audit.json in place')
    p.add_argument('--seed', type=int, default=1)
    p.set_defaults(fn=cmd_apply)
    g = sub.add_parser('agree', help='how far two readers agree on the same units')
    g.add_argument('first')
    g.add_argument('second')
    g.add_argument('--json', action='store_true')
    g.set_defaults(fn=cmd_agree)
    a = ap.parse_args()
    a.fn(a)


if __name__ == '__main__':
    main()
