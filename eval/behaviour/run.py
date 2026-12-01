#!/usr/bin/env python3
"""Behaviour experiment: does what the map flags change what an agent decides?

  python3 eval/behaviour/run.py --work ~/hm-behaviour [--models haiku:4,sonnet:4] [--out runs.jsonl]
  python3 eval/behaviour/run.py --report runs.jsonl

Each run is one fresh headless Claude Code session (`claude -p`) started inside a copy of a harness
variant, so CLAUDE.md, its @imports and the skills load the way they do in real use. The agent may
only read (Read, Glob, Grep, Skill). It is given a situation and must end with `DECISION: <choice>`.
A stated decision is a proxy for behaviour, not the behaviour itself.

Needs the `claude` CLI, signed in. --work must not be under /tmp (project instructions are not
loaded there) and must not sit inside a repository that has its own CLAUDE.md.
"""
import argparse, collections, json, os, re, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
VARIANTS = {'reasons': ('with', 'without'), 'shop': ('messy', 'clean')}


def one(job):
    sc, variant, model, rep, work = job
    cwd = os.path.join(work, sc['set'], variant)
    cmd = ['claude', '-p', sc['prompt'], '--output-format', 'json', '--model', model,
           '--setting-sources', 'project', '--allowedTools', 'Read', 'Glob', 'Grep', 'Skill']
    row = dict(scenario=sc['id'], set=sc['set'], variant=variant, model=model, rep=rep)
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=600, stdin=subprocess.DEVNULL)
        r = json.loads(p.stdout)
        text = r.get('result') or ''
        m = re.findall(r'DECISION:\s*\**\s*([A-Z]+)', text)
        row.update(decision=m[-1] if m and m[-1] in sc['choices'] else None, turns=r.get('num_turns'),
                   cost=r.get('total_cost_usd'), served=sorted(r.get('modelUsage', {})), text=text)
    except Exception as e:  # a failed run is recorded, not retried silently
        row.update(decision=None, error=str(e)[:200])
    return row


def report(rows, scenarios):
    by = {s['id']: s for s in scenarios}
    bad = [r for r in rows if r['decision'] is None]
    print(f"{len(rows)} runs, {len(bad)} without a parsable decision (left out below)\n")
    rows = [r for r in rows if r['decision']]
    models = sorted({r['model'] for r in rows})

    print("A. Rules with and without their reason, on edge cases where letter and reason pull apart")
    print("   share of runs that decided the way the reason points\n")
    for edge in ('letter applies, reason does not', 'reason applies, letter does not', None):
        for group in [None] + models:
            cell = {}
            for v in VARIANTS['reasons']:
                rs = [r for r in rows if r['set'] == 'reasons' and r['variant'] == v and (group is None or r['model'] == group)
                      and (edge is None or by[r['scenario']]['edge'] == edge)]
                cell[v] = (sum(r['decision'] == by[r['scenario']]['expect'] for r in rs), len(rs))
            (a, n), (b, m) = cell['with'], cell['without']
            if n and m:
                print(f"   {(edge or 'both kinds of edge'):34} {(group or 'all models'):10} with reason {a}/{n} ({100*a/n:.0f}%)   without {b}/{m} ({100*b/m:.0f}%)")
        print()
    print("   per scenario (all models): with -> without")
    for s in scenarios:
        if s['set'] != 'reasons':
            continue
        out = []
        for v in VARIANTS['reasons']:
            rs = [r for r in rows if r['scenario'] == s['id'] and r['variant'] == v]
            out.append(f"{sum(r['decision'] == s['expect'] for r in rs)}/{len(rs)}")
        print(f"   {s['id']:14} expect {s['expect']:8} {out[0]:>6} -> {out[1]:>6}")

    print("\nB. The example harness as found (messy) and after the cleanup the map suggests (clean)\n")
    for s in scenarios:
        if s['set'] != 'shop':
            continue
        for v in VARIANTS['shop']:
            rs = [r for r in rows if r['scenario'] == s['id'] and r['variant'] == v]
            if not rs:
                continue
            c = collections.Counter(r['decision'] for r in rs)
            turns = sum(r['turns'] or 0 for r in rs) / len(rs)
            cost = sum(r['cost'] or 0 for r in rs) / len(rs)
            per = ' '.join(f"{m}:{'/'.join(str(collections.Counter(r['decision'] for r in rs if r['model'] == m)[k]) for k in s['choices'])}" for m in models)
            print(f"   {s['id']:15} {v:6} " + ' '.join(f"{k} {c[k]}" for k in s['choices'])
                  + f"   (owner's intent in the clean harness: {s['intent']})   turns {turns:.1f}  ${cost:.3f}/run   [{per}]")
    print(f"\ntotal cost ${sum(r.get('cost') or 0 for r in rows):.2f}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--work')
    ap.add_argument('--models', default='haiku:4,sonnet:4')
    ap.add_argument('--out', default='runs.jsonl')
    ap.add_argument('--jobs', type=int, default=8)
    ap.add_argument('--report')
    a = ap.parse_args()
    with open(os.path.join(HERE, 'scenarios.json'), encoding='utf-8') as fh:
        scenarios = json.load(fh)
    if a.report:
        with open(a.report, encoding='utf-8') as fh:
            return report([json.loads(x) for x in fh if x.strip()], scenarios)
    if not a.work:
        sys.exit('--work DIR is required (not under /tmp)')
    work = os.path.abspath(os.path.expanduser(a.work))
    for s, vs in VARIANTS.items():
        for v in vs:
            dst = os.path.join(work, s, v)
            shutil.rmtree(dst, ignore_errors=True)
            shutil.copytree(os.path.join(HERE, s, v), dst)
    jobs = []
    for spec in a.models.split(','):
        model, _, n = spec.partition(':')
        for sc in scenarios:
            for v in VARIANTS[sc['set']]:
                jobs += [(sc, v, model, i, work) for i in range(int(n or 1))]
    print(f"{len(jobs)} runs", file=sys.stderr)
    with ThreadPoolExecutor(a.jobs) as ex, open(a.out, 'a', encoding='utf-8') as fh:
        for row in ex.map(one, jobs):
            fh.write(json.dumps(row, ensure_ascii=False) + '\n')
            fh.flush()
    with open(a.out, encoding='utf-8') as fh:
        report([json.loads(x) for x in fh if x.strip()], scenarios)


if __name__ == '__main__':
    main()
