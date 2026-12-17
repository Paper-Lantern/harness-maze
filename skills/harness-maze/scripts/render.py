#!/usr/bin/env python3
"""harness-maze render: turn audit.json (+ optional flows.json) into one self-contained HTML map.

Usage:
  python3 render.py audit.json [flows.json] [-o maze.html] [--title "My harness"]

Every contradiction quote is checked against the scanned text at its file:line. A side whose
source was not scanned (a platform prompt, a file you cannot share) carries "unverified": "why";
only that side goes unchecked and the page marks it. Files given to scan.py --external are
checkable as ext:NAME:LINE.

audit.json comes from scan.py and holds the *data view* (counts, dead links, duplicates).
flows.json is written by you or your agent and holds the *algorithm view*: entry points,
the steps from each entry to the first real action, contradictions, and loops.
See references/flows-format.md for the schema.
"""
import argparse, html, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
if __package__:
    from . import sessions
else:
    sys.path.insert(0, HERE)
    import sessions  # noqa: E402
KINDS = {'read', 'branch', 'act', 'first', 'conflict', 'dead', 'ambig'}

def load(path):
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)



def norm(s):
    """Text as a reader compares it: no markdown marks, one space between words, lower case."""
    return re.sub(r'\s+', ' ', re.sub(r'[`*_]|^\s*(?:[-+]|\d+[.)])\s+', '', str(s))).strip().lower()


def check_quote(side, records):
    """A contradiction is only checkable if its quote really is where it says. Returns an error or None."""
    src, quote = str(side.get('source', '')), side.get('quote', '')
    m = re.match(r'^(.*):(\d+)$', src)
    if not m:
        return f"source {src!r} must be file:line"
    label, line = m.group(1), int(m.group(2))
    units = [r for r in records if r['file'] == label]
    if not units:
        return f"source file {label!r} is not in audit.json"
    parts = [p for p in (norm(x) for x in re.split(r'\.\.\.|…', quote)) if p]
    if not parts:
        return f"{src}: empty quote"

    def holds(r):
        text, at = norm(r['text']), 0
        for p in parts:
            at = text.find(p, at)
            if at < 0:
                return False
            at += len(p)
        return True

    here = [r for r in units if r['line'] <= line <= r.get('end', r['line'])]
    if any(holds(r) for r in here):
        return None
    for r in units:
        if holds(r):
            return f"{src}: the quote is at line {r['line']}, not {line}"
    return f"{src}: quote not found in that file: {quote[:70]!r}"


def check_flows(fl, files, records=None):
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
            if not isinstance(n.get('kb', 0), (int, float)) or n.get('kb', 0) < 0:
                errs.append(f"{e.get('id')}: node '{n.get('label')}' has a kb that is not a number")
        n_nodes = len(e.get('nodes', []))
        for w in e.get('walks', []):
            who = w.get('who') if isinstance(w, dict) else None
            if not (isinstance(who, str) and who.strip()):
                errs.append(f"{e.get('id')}: every walk needs 'who' (which agent or model walked it)")
                continue
            ok = lambda v: isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= n_nodes
            for s in w.get('stops', []):
                if not (isinstance(s, dict) and ok(s.get('step'))):
                    errs.append(f"{e.get('id')}: walk {who!r} has a stop whose 'step' is not a step number from 1 to {n_nodes}")
                elif not isinstance(s.get('lost', False), bool):
                    errs.append(f"{e.get('id')}: walk {who!r} step {s['step']}: 'lost' must be true or false")
            if w.get('stuck') is not None and not ok(w['stuck']):
                errs.append(f"{e.get('id')}: walk {who!r}: 'stuck' must be a step number from 1 to {n_nodes}, or left out")
        if kinds.count('first') != 1:
            errs.append(f"{e.get('id')}: needs exactly one node with kind 'first' (the first real action), has {kinds.count('first')}")
    for c in fl.get('contradictions', []):
        if not all(k in c for k in ('situation', 'a', 'b')):
            errs.append(f"contradiction needs situation, a, b: {c}")
            continue
        for side in (c['a'], c['b']):
            if not all(k in side for k in ('source', 'quote', 'does')):
                errs.append(f"contradiction side needs source, quote, does: {side}")
                continue
            if 'unverified' in side and not (isinstance(side['unverified'], str) and side['unverified'].strip()):
                errs.append(f"{side['source']}: 'unverified' must say why the quote cannot be checked")
            elif side.get('unverified') or records is None:
                side['checked'] = False
            else:
                err = check_quote(side, records)
                if err and str(side['source']).startswith('ext:') and 'not in audit' in err:
                    err += " (scan it with --external NAME=PATH, or mark this side \"unverified\": \"why\")"
                if err:
                    errs.append(err)
                side['checked'] = True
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


WALK_READS = 2          # ICM walk test: the entry file plus at most two reads to know where to work
WALK_STEP_TOKENS = 8000  # ... and no single step pulls in more than about 8k tokens


def walk_test(entry, files):
    """ICM-style cold-start check on a traced path, up to the first real action.

    reads: distinct files the agent opened itself (not attached for it: auto and path layers load on their own).
    heavy: the step that pulled in the most new tokens, counting each file once plus any explicit kb.
    """
    seen, opened, heavy = set(), [], None
    for i, n in enumerate(entry['nodes']):
        if n['kind'] == 'first':
            break
        tok = 0
        for f in n.get('files', []):
            if f in seen or f not in files:
                continue
            seen.add(f)
            meta = files[f]
            tok += meta.get('est_tokens') or round(meta.get('bytes', 0) / 4)
            if meta.get('layer') not in ('auto', 'path'):
                opened.append(f)
        tok += round(n.get('kb', 0) * 1024 / 4)
        if tok and (heavy is None or tok > heavy['tokens']):
            heavy = dict(step=i + 1, label=n.get('label', ''), tokens=tok)
    return dict(reads=len(opened), opened=opened, max_reads=WALK_READS,
                heavy=heavy, max_step_tokens=WALK_STEP_TOKENS,
                ok=len(opened) <= WALK_READS and (heavy is None or heavy['tokens'] <= WALK_STEP_TOKENS))


def render_html(audit, flows=None, title='Harness maze', skip_quote_check=False):
    audit_copy = dict(audit)
    flows_copy = json.loads(json.dumps(flows)) if flows else {}
    records = audit_copy.get('records')
    if flows_copy.get('contradictions') and records is None and not skip_quote_check:
        sys.exit('audit.json has no records to check quotes against. Use the file scan.py wrote.')
    check_flows(flows_copy, audit_copy['files'], None if skip_quote_check else records)
    sides = [s for c in flows_copy.get('contradictions', []) for s in (c['a'], c['b'])]
    flows_copy['quotes_checked'] = bool(sides) and all(s['checked'] for s in sides)
    flows_copy['quotes_unchecked'] = sum(not s['checked'] for s in sides)
    for e in flows_copy.get('entries', []):
        e['steps'], e['first_kb'] = reading_cost(e, audit_copy['files'])
        e['walk_test'] = walk_test(e, audit_copy['files'])
    audit_copy.pop('records', None)  # keep the page small; the full lines stay in audit.json
    if 'meta' in audit_copy:
        audit_copy['meta'] = {k: v for k, v in audit_copy['meta'].items() if k != 'file_hashes'}
    data = dict(audit=audit_copy, flows=flows_copy, title=flows_copy.get('title') or title)
    blob = json.dumps(data, ensure_ascii=False).replace('<', '\\u003c')  # nothing in the data can end the script tag
    with open(os.path.join(HERE, 'template.html'), encoding='utf-8') as fh:
        tpl = fh.read()
    return tpl.replace('__TITLE__', html.escape(data['title'])).replace('__DATA__', blob)


def main():
    # Windows pipes default to the ANSI code page (cp949, cp1252...): printing a non-ASCII report crashed.
    for _s in (sys.stdout, sys.stderr):
        if hasattr(_s, 'reconfigure'):
            _s.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('audit')
    ap.add_argument('flows', nargs='?')
    ap.add_argument('-o', '--out', default='maze.html')
    ap.add_argument('--title', default='Harness maze')
    ap.add_argument('--sessions', action='append', default=[], metavar='PATH',
                    help='session log file or directory (.jsonl/.json) to overlay actual reads')
    ap.add_argument('--skip-quote-check', action='store_true',
                    help='deprecated: check no quote at all. Prefer "unverified": "why" on the one side that cannot be checked')
    a = ap.parse_args()
    audit = load(a.audit)
    if a.sessions:
        audit['sessions'] = sessions.parse_sessions(a.sessions, audit.get('files', {}), tools_list=audit.get('tools', []))
    flows = load(a.flows) if a.flows else {}
    page = render_html(audit, flows, a.title, a.skip_quote_check)
    with open(a.out, 'w', encoding='utf-8') as fh:
        fh.write(page)
    print(f'wrote {a.out}')


if __name__ == '__main__':
    main()
