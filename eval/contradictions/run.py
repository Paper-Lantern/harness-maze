#!/usr/bin/env python3
"""Does grouping rules by topic help an agent find contradictions?

  python3 eval/contradictions/run.py --work ~/hm-contra [--models sonnet:2] [--out runs.json]
  python3 eval/contradictions/run.py --report runs.json

The harness in ./harness is machine-written filler (13 files, about 400 rules) with ten contradiction
pairs and five look-alike pairs that do not clash planted in it by hand (planted.json). Three ways of
looking for the contradictions are compared on the same list of rule units:

  direct  one pass: read every unit, list the pairs that contradict (what SKILL.md asks for today)
  topics  two passes: give every unit a topic key, then look for contradictions only inside the
          groups of units that share a key and come from different files
  dupes   no agent: the near-duplicate pairs scan.py reports, the place SKILL.md says to look first

Each agent pass is one headless Claude Code session (`claude -p`), no tools.
"""
import argparse, collections, json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'skills', 'harness-maze', 'scripts'))
import scan  # noqa: E402

WHAT = ("Two units contradict when they cover the same situation and require different actions, so that an agent "
        "following one breaks the other. A general rule and a narrower rule that fit together are not a contradiction.")
TOPIC = ("Below are the rule units of one project's agent instructions, from several files. Give every unit a topic "
         "key that names what the unit regulates, as two to four lowercase words joined by hyphens (for example "
         "`commit-message-language`). The key is about the subject, not the wording: two units that regulate the same "
         "thing get the same key even when they use different words, sit in different files, or say opposite things. "
         "Read all units first and settle the list of keys, then assign. Do not use any tools. Answer with one line "
         "per unit and nothing else, in the form `i,key`.")


def call(prompt, model, work):
    p = subprocess.run(['claude', '-p', prompt, '--output-format', 'json', '--model', model, '--setting-sources', 'project'],
                       cwd=work, capture_output=True, text=True, timeout=1800, stdin=subprocess.DEVNULL)
    try:
        r = json.loads(p.stdout)
        return r.get('result') or '', r.get('total_cost_usd') or 0
    except ValueError:
        return '', 0


def pairs_in(text):
    return sorted({tuple(sorted((int(a), int(b)))) for a, b in re.findall(r'^\s*(\d+)\s*,\s*(\d+)\s*$', text, re.M) if a != b})


def show(units, idx):
    return json.dumps([dict(i=i, file=units[i]['file'], text=units[i]['text']) for i in idx], ensure_ascii=False)


def run_one(job):
    units, method, model, rep, work = job
    row = dict(method=method, model=model, rep=rep)
    if method == 'direct':
        text, cost = call(f"Below are the rule units of one project's agent instructions, from several files. {WHAT} "
                          "List every pair of units that contradict each other. Do not use any tools. Answer with one line "
                          "per pair and nothing else, in the form `i,j`. If there are none, answer `none`.\n"
                          + show(units, range(len(units))), model, work)
        row.update(pairs=pairs_in(text), cost=cost)
    else:
        text, c1 = call(TOPIC + '\n' + show(units, range(len(units))), model, work)
        keys = {int(i): k for i, k in re.findall(r'^\s*(\d+)\s*,\s*([a-z0-9][a-z0-9-]*)\s*$', text, re.M)}
        groups = collections.defaultdict(list)
        for i, k in keys.items():
            if i < len(units):
                groups[k].append(i)
        multi = {k: sorted(v) for k, v in groups.items() if len({units[i]['file'] for i in v}) > 1}
        body = '\n'.join(f"topic {k}:\n{show(units, v)}" for k, v in sorted(multi.items()))
        text2, c2 = call("Below are rule units from one project's agent instructions, grouped by topic. Each group holds "
                         f"units from different files that regulate the same thing. {WHAT} For each group, decide whether any "
                         "two of its units contradict. Do not use any tools. Answer with one line per contradicting pair and "
                         "nothing else, in the form `i,j`. If there are none, answer `none`.\n" + body, model, work) if multi else ('', 0)
        row.update(pairs=pairs_in(text2), cost=c1 + c2, tagged=len(keys), keys=len(groups), groups=len(multi),
                   in_groups=sum(len(v) for v in multi.values()), topic_of={str(i): k for i, k in keys.items()})
    return row


def load_bench():
    audit = scan.scan([os.path.join(HERE, 'harness')], includes=['docs/*.md:read'], follow_depth=0)
    units = [r for r in audit['records'] if not r['file'].startswith('ext:')]
    with open(os.path.join(HERE, 'planted.json'), encoding='utf-8') as fh:
        planted = json.load(fh)
    where = {(u['file'], u['text']): i for i, u in enumerate(units)}
    for p in planted:
        p['pair'] = tuple(sorted((where[(p['a']['file'], p['a']['text'])], where[(p['b']['file'], p['b']['text'])])))
    dupes = set()
    for d in audit['duplicates']:
        a = [i for i, u in enumerate(units) if u['file'] == d['a']['file'] and u['line'] == d['a']['line']]
        b = [i for i, u in enumerate(units) if u['file'] == d['b']['file'] and u['line'] == d['b']['line']]
        if a and b:
            dupes.add(tuple(sorted((a[0], b[0]))))
    return units, planted, dupes


def report(data, units, planted, dupes):
    real = {p['pair'] for p in planted if p['kind'] == 'contradiction'}
    near = {p['pair'] for p in planted if p['kind'] == 'near-miss'}
    judged = {tuple(x['pair']): x['verdict'] for x in data.get('judged', [])}
    print(f"{len(units)} units, {len(real)} planted contradictions, {len(near)} planted look-alikes\n")
    print(f"dupes (no agent): {len(dupes)} near-duplicate pairs, {len(dupes & real)} of them a planted contradiction\n")
    print("run                 planted found   look-alikes flagged   other pairs (judged real / not / unjudged)   cost")
    tot = collections.defaultdict(lambda: [0, 0, 0, 0, 0])
    for r in data['runs']:
        got = {tuple(p) for p in r['pairs']}
        other = got - real - near
        yes = sum(judged.get(p) == 'real' for p in other); no = sum(judged.get(p) == 'not' for p in other)
        extra = f"   [{r['keys']} keys, {r['groups']} cross-file groups holding {r['in_groups']} units]" if r['method'] == 'topics' else ''
        print(f"{r['method']:7} {r['model']:6} #{r['rep']}   {len(got & real):2}/{len(real)}           {len(got & near)}/{len(near)}                   "
              f"{len(other):2} ({yes} / {no} / {len(other) - yes - no})                        ${r['cost']:.2f}{extra}")
        t = tot[r['method']]
        t[0] += len(got & real); t[1] += len(real); t[2] += len(got & near); t[3] += yes; t[4] += no
    print()
    for m, t in tot.items():
        print(f"{m:7} all runs: planted recall {t[0]}/{t[1]} ({100 * t[0] / t[1]:.0f}%), look-alikes flagged {t[2]}, "
              f"other pairs judged real {t[3]}, judged not {t[4]}")
    if data['runs'] and any(r['method'] == 'topics' for r in data['runs']):
        both = [sum(r['topic_of'].get(str(a)) == r['topic_of'].get(str(b)) and r['topic_of'].get(str(a)) is not None for a, b in real)
                for r in data['runs'] if r['method'] == 'topics']
        print(f"\ntopics: planted pairs whose two sides got the same key, per run: {both} of {len(real)}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--work')
    ap.add_argument('--models', default='sonnet:2')
    ap.add_argument('--out', default='runs.json')
    ap.add_argument('--report')
    a = ap.parse_args()
    units, planted, dupes = load_bench()
    if a.report:
        with open(a.report, encoding='utf-8') as fh:
            return report(json.load(fh), units, planted, dupes)
    if not a.work:
        sys.exit('--work DIR is required: an empty directory outside any repository')
    os.makedirs(a.work, exist_ok=True)
    jobs = [(units, method, m, i, a.work) for m, _, n in (s.partition(':') for s in a.models.split(','))
            for i in range(int(n or 1)) for method in ('direct', 'topics')]
    with ThreadPoolExecutor(6) as ex:
        data = dict(runs=list(ex.map(run_one, jobs)), judged=[])
    with open(a.out, 'w', encoding='utf-8') as fh:
        json.dump(data, fh, indent=0)
    report(data, units, planted, dupes)


if __name__ == '__main__':
    main()
