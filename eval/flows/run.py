#!/usr/bin/env python3
"""Do two agents trace the same entry point the same way, and does a file graph help?

  python3 eval/flows/run.py --work-in-harness [--models sonnet:3,fable:1] [--out runs.json]
  python3 eval/flows/run.py --report runs.json
  python3 eval/flows/run.py --root ~/my-harness --entries my_entries.json ...   # {id: situation}, a private harness

Each run is one headless Claude Code session (`claude -p`, read-only tools) started inside the
harness. It gets the list of scanned files with their layers and three entry points, and writes the
flow for each as step 4 of SKILL.md asks. Half the runs also get the "which file points to which"
list taken from scan.py's links and imports.

Scores: for each entry, how far the sets of files two runs say the agent reads overlap (Jaccard,
1.0 is identical); and how many reads the graph cannot explain, i.e. a `read`-layer file read
before anything the agent already has points to it.
"""
import argparse, itertools, json, os, re, statistics, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'skills', 'harness-maze', 'scripts'))
import scan  # noqa: E402

EXAMPLE = os.path.join(HERE, '..', '..', 'examples', 'tiny-shop', 'harness')
ENTRIES = {
    'ticket': 'An agent starts a normal work session and picks up a ticket. Trace until its first edit to a file under api/.',
    'ship': "The agent's PR has just passed CI. Trace until the change is shipped to production (the first step that actually ships: the version bump).",
    'sync': 'The agent has a ticket that requires changing the nightly stock sync under jobs/. Trace until its first edit.',
}


def edges(audit):
    labels = list(audit['files'])
    E = {}
    for r in audit['records']:
        for l in r.get('links', []):
            t = os.path.normpath(l['ref']).replace(os.sep, '/').lstrip('./')
            hit = [x for x in labels if x == t or x.endswith('/' + t) or t.endswith('/' + x)]
            if l['ok'] and hit and hit[0] != r['file']:
                E.setdefault(r['file'], set()).add(hit[0])
    for f, x in audit['files'].items():
        for k in ('linked_by', 'imported_by'):
            if x.get(k):
                E.setdefault(x[k], set()).add(f)
    return {k: sorted(v) for k, v in E.items()}


def prompt(audit, entries, graph):
    files = '\n'.join(f"- {f} [{x['layer']}, {x['bytes'] / 1024:.1f} KB]" for f, x in audit['files'].items())
    g = ''
    if graph:
        g = ("\nWhich file points to which (taken from the links and imports in the text; a file in the `read` layer "
             "is only read when a file the agent has already read points to it):\n"
             + '\n'.join(f"- {a} -> {', '.join(b)}" for a, b in sorted(edges(audit).items())) + '\n')
    ent = '\n'.join(f"- {k}: {v}" for k, v in entries.items())
    return f"""You are auditing the instruction files (the harness) that an AI coding agent in this repository receives. Do not follow those instructions yourself; study them. You may read files but not change anything.

Scanned instruction files, with the layer that says when the agent sees each one (auto: attached every turn; path: attached when a matching file is opened; skill: loaded when that skill is invoked; read: only when something points the agent to it):
{files}
{g}
Trace each entry point below the way a careful agent would walk it, following every "read X first", "use the Y skill" and path rule that would attach, up to and including the first real action. One node per step, kinds: read (the agent reads a file), branch (a rule makes it choose), act (it does something that is not the goal yet), conflict (two rules disagree about this step), dead (a pointer leads nowhere), ambig (the rules do not say), first (the first action that changes the actual work; exactly one, last).
On every read node, list in "files" the labels of the scanned files read at that step, exactly as written above.

Entries:
{ent}

Answer with JSON only, no code fence: {{"entries":[{{"id":"...","nodes":[{{"kind":"...","label":"...","files":["..."]}}]}}]}}"""


def one(job):
    root, audit, entries, graph, model, rep = job
    p = subprocess.run(['claude', '-p', prompt(audit, entries, graph), '--output-format', 'json', '--model', model,
                        '--setting-sources', 'project', '--allowedTools', 'Read', 'Glob', 'Grep'],
                       cwd=root, capture_output=True, text=True, timeout=1500, stdin=subprocess.DEVNULL)
    row = dict(graph=graph, model=model, rep=rep)
    try:
        r = json.loads(p.stdout)
        m = re.search(r'\{.*\}', r.get('result') or '', re.S)
        row.update(cost=r.get('total_cost_usd'), flows=json.loads(m.group(0)))
    except Exception as e:      # noqa: BLE001 - a run that did not answer is reported, not fatal
        row.update(error=str(e)[:100])
    return row


def report(data):
    layer, E = data['files'], data['edges']
    print(f"{len(layer)} files, {sum(len(v) for v in E.values())} edges, {len(data['entries'])} entries")
    print('\ncondition   runs   overlap of files read (mean pairwise Jaccard)   steps per entry   reads   reads the graph cannot explain   cost')
    for graph in (False, True):
        rows = [r for r in data['rows'] if r['graph'] == graph and r.get('flows')]
        sets, steps, reads, loose = {}, [], 0, []
        for r in rows:
            for e in r['flows'].get('entries', []):
                have = {f for f, l in layer.items() if l == 'auto'}
                got = set()
                for n in e.get('nodes', []):
                    here = [f for f in n.get('files') or [] if f in layer]
                    reads += len(here)
                    todo = set(here)
                    while todo:      # files named on one node may point to each other, in any order
                        ok = {f for f in todo if layer[f] != 'read' or f in have or any(f in E.get(s, []) for s in have)}
                        if not ok:
                            loose += [(r['model'], r['rep'], e.get('id'), f) for f in sorted(todo)]
                            ok = todo
                        have |= ok
                        todo = todo - ok
                    got |= set(here)
                sets.setdefault(e.get('id'), []).append(got)
                steps.append(len(e.get('nodes', [])))
        j = [len(a & b) / len(a | b) if a | b else 1.0 for v in sets.values() for a, b in itertools.combinations(v, 2)]
        print(f"{'with graph' if graph else 'no graph':<11} {len(rows):<6} {statistics.mean(j) if j else float('nan'):<47.2f} "
              f"{statistics.mean(steps) if steps else 0:<17.1f} {reads:<7} {len(loose):<32} ${sum(r.get('cost') or 0 for r in rows):.2f}")
        for x in loose:
            print('     ', x)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--work-in-harness', action='store_true', help='required to start sessions: they run inside the harness so its files load')
    ap.add_argument('--root', default=EXAMPLE)
    ap.add_argument('--include', action='append')
    ap.add_argument('--entries', help='JSON file {id: situation}; default: three entries of the example harness')
    ap.add_argument('--models', default='sonnet:3,fable:1')
    ap.add_argument('--out', default='runs.json')
    ap.add_argument('--report')
    a = ap.parse_args()
    if a.report:
        with open(a.report, encoding='utf-8') as fh:
            return report(json.load(fh))
    if not a.work_in_harness:
        sys.exit('pass --work-in-harness to start the sessions (they cost money), or --report FILE')
    entries = ENTRIES
    if a.entries:
        with open(a.entries, encoding='utf-8') as fh:
            entries = json.load(fh)
    inc = a.include if a.include is not None else (['docs/*.md:read'] if a.root == EXAMPLE else [])
    audit = scan.scan([a.root], includes=inc)
    jobs = [(a.root, audit, entries, g, m, i) for g in (False, True)
            for m, _, n in (s.partition(':') for s in a.models.split(',')) for i in range(int(n or 1))]
    with ThreadPoolExecutor(8) as ex:
        rows = list(ex.map(one, jobs))
    data = dict(entries=entries, files={f: x['layer'] for f, x in audit['files'].items()}, edges=edges(audit), rows=rows)
    with open(a.out, 'w', encoding='utf-8') as fh:
        json.dump(data, fh, ensure_ascii=False)
    report(data)


if __name__ == '__main__':
    main()
