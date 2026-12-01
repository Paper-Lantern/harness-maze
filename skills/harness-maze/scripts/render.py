#!/usr/bin/env python3
"""harness-maze render: turn audit.json (+ optional flows.json) into one self-contained HTML map.

Usage:
  python3 render.py audit.json [flows.json] [-o maze.html] [--title "My harness"]

audit.json comes from scan.py and holds the *data view* (counts, dead links, duplicates).
flows.json is written by you or your agent and holds the *algorithm view*: entry points,
the steps from each entry to the first real action, contradictions, and loops.
See references/flows-format.md for the schema.
"""
import argparse, html, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
KINDS = {'read', 'branch', 'act', 'first', 'conflict', 'dead', 'ambig'}


def check_flows(fl, files):
    """Fail loudly on malformed flows instead of drawing something misleading."""
    errs = []
    for e in fl.get('entries', []):
        for k in ('id', 'name', 'nodes'):
            if k not in e:
                errs.append(f"entry missing '{k}': {e.get('name', e)}")
        kinds = [n.get('kind') for n in e.get('nodes', [])]
        for n in e.get('nodes', []):
            if n.get('kind') not in KINDS:
                errs.append(f"{e.get('id')}: unknown kind {n.get('kind')!r} (use {sorted(KINDS)})")
            for f in n.get('files', []):
                if f not in files:
                    errs.append(f"{e.get('id')}: node '{n.get('label')}' names file {f!r} not in audit.json")
        if 'first' not in kinds:
            errs.append(f"{e.get('id')}: no node with kind 'first' (the first real action)")
    for c in fl.get('contradictions', []):
        if not all(k in c for k in ('situation', 'a', 'b')):
            errs.append(f"contradiction needs situation, a, b: {c}")
    for lp in fl.get('loops', []):
        if len(lp.get('nodes', [])) < 2:
            errs.append(f"loop needs at least 2 nodes: {lp.get('name')}")
    if errs:
        sys.exit('flows.json problems:\n  ' + '\n  '.join(errs))


def reading_cost(entry, files):
    """KB read before the first real action: each file counted once, plus any explicit kb."""
    seen, total, steps = set(), 0.0, 0
    for n in entry['nodes']:
        if n['kind'] == 'first':
            break
        steps += 1
        for f in n.get('files', []):
            if f not in seen:
                seen.add(f)
                total += files[f]['bytes'] / 1024
        total += n.get('kb', 0)
        n['cum_kb'] = round(total, 1)
    return steps, round(total, 1)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('audit')
    ap.add_argument('flows', nargs='?')
    ap.add_argument('-o', '--out', default='maze.html')
    ap.add_argument('--title', default='Harness maze')
    a = ap.parse_args()
    audit = json.load(open(a.audit, encoding='utf-8'))
    flows = json.load(open(a.flows, encoding='utf-8')) if a.flows else {}
    check_flows(flows, audit['files'])
    for e in flows.get('entries', []):
        e['steps'], e['first_kb'] = reading_cost(e, audit['files'])
    audit.pop('records', None)  # keep the page small; the full lines stay in audit.json
    data = dict(audit=audit, flows=flows, title=flows.get('title') or a.title)
    blob = json.dumps(data, ensure_ascii=False).replace('</', '<\\/')
    tpl = open(os.path.join(HERE, 'template.html'), encoding='utf-8').read()
    page = tpl.replace('__TITLE__', html.escape(data['title'])).replace('__DATA__', blob)
    open(a.out, 'w', encoding='utf-8').write(page)
    print(f'wrote {a.out}')


if __name__ == '__main__':
    main()
