#!/usr/bin/env python3
"""harness-maze compare: say whether a change between two audits came from the harness or from the tool.

Usage:
  python3 compare.py old.json new.json [--json]
  python3 compare.py --git REPO OLD_REF [NEW_REF|WORKTREE] [-- scan args...]

The first form reads meta from both audits. The harness fingerprint covers the text of every scanned
instruction file; tool_version and options cover the tool. If only one of them moved, the change is
assigned to it. If both moved, the two cannot be separated from the files alone: rescan the old
harness with the current tool (the --git form does that) and compare again.

The --git form checks out both refs with `git archive` into temporary folders, scans each with this
version of the tool and the same arguments, and compares. Every difference it shows is caused by
the harness, because the tool and its options are the same on both sides. Scan args are given as
they would be to scan.py, relative to the repo root; the default is "." (the whole repo).
"""
import argparse, io, json, os, subprocess, sys, tarfile, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
if __package__:
    from . import scan
else:
    sys.path.insert(0, HERE)
    import scan  # noqa: E402

COUNTS = ('files', 'bytes', 'lines', 'directive', 'no_reason', 'no_reason_pct', 'links', 'dead_links',
          'dead_links_sure', 'outside_links', 'duplicate_pairs', 'unjudged', 'tools', 'tool_problems', 'tool_forks',
          'line_refs', 'stale_line_refs', 'attention_flags', 'bottlenecks', 'bottlenecks_high')


def load(path):
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)


def cause(old, new):
    """Which side moved: returns (verdict, reasons)."""
    mo, mn = old.get('meta'), new.get('meta')
    if not mo or not mn:
        return 'unknown', ['one audit has no meta (written before 0.3.0): rescan it, or use --git']
    why = []
    tool = mo.get('tool_version') != mn.get('tool_version')
    if tool:
        why.append(f"tool version {mo.get('tool_version')} -> {mn.get('tool_version')}")
    oo, on = mo.get('options', {}), mn.get('options', {})
    opts = sorted(k for k in set(oo) | set(on) if oo.get(k) != on.get(k))
    if opts:
        why.append('options changed: ' + ', '.join(f'{k} {oo.get(k)!r} -> {on.get(k)!r}' for k in opts))
    harness = mo.get('harness') != mn.get('harness')
    if harness:
        why.append(f"harness text changed (fingerprint {mo.get('harness')} -> {mn.get('harness')})")
    method = (old['summary'].get('method'), new['summary'].get('method'))
    if method[0] != method[1]:
        why.append(f'directive counts made differently: {method[0]} -> {method[1]}')
    tooling = tool or bool(opts) or method[0] != method[1]
    if tooling and harness:
        return 'both', why
    if tooling:
        return 'tool', why
    if harness:
        return 'harness', why
    if summary_delta(old, new) or tool_delta(old, new):
        return 'outside', why + ['instruction text, tool and options are the same: a script or data file '
                                 'the docs point at changed, or the scan date did']
    return 'same', why


def summary_delta(old, new):
    so, sn = old['summary'], new['summary']
    return {k: (so.get(k), sn.get(k)) for k in COUNTS if so.get(k) != sn.get(k)}


def file_delta(old, new):
    fo, fn = old['files'], new['files']
    ho, hn = old.get('meta', {}).get('file_hashes', {}), new.get('meta', {}).get('file_hashes', {})
    added, removed = sorted(set(fn) - set(fo)), sorted(set(fo) - set(fn))
    changed = sorted(f for f in set(fo) & set(fn)
                     if (ho.get(f) != hn.get(f) if f in ho and f in hn else fo[f]['bytes'] != fn[f]['bytes']))
    return dict(added=added, removed=removed, changed=changed)


def unit_delta(old, new):
    """Rule units by (file, text), so a moved line is not counted as a change."""
    key = lambda r: (r['file'], r['text'])
    ko = {key(r) for r in old.get('records') or []}
    kn = {key(r) for r in new.get('records') or []}
    if not ko and not kn:
        return None
    return dict(added=sorted(kn - ko), removed=sorted(ko - kn))


def tool_delta(old, new):
    to = {t['key']: t for t in old.get('tools', [])}
    tn = {t['key']: t for t in new.get('tools', [])}
    out = []
    for k in sorted(set(to) | set(tn)):
        a, b = to.get(k), tn.get(k)
        pa, pb = (a or {}).get('problems', []), (b or {}).get('problems', [])
        if a is None:
            out.append(dict(key=k, change='new', problems=pb))
        elif b is None:
            out.append(dict(key=k, change='gone', problems=pa))
        elif pa != pb:
            out.append(dict(key=k, change='problems', was=pa, now=pb))
    return out


VERDICT = {
    'same': 'No change.',
    'tool': 'Every difference comes from the tool (version, options or counting method). The harness text is the same.',
    'harness': 'Every difference comes from the harness. The tool and its options are the same.',
    'both': 'The tool and the harness both changed, so this diff mixes the two. '
            'Rescan the old harness with the current tool (compare.py --git) to see the harness part alone.',
    'outside': 'The instruction text, the tool and its options are the same, yet the result moved.',
    'unknown': 'Cannot tell what caused the change.',
}


def compare(old, new):
    verdict, why = cause(old, new)
    return dict(verdict=verdict, why=why, summary=summary_delta(old, new), files=file_delta(old, new),
                units=unit_delta(old, new), tools=tool_delta(old, new))


def report(c, names=('old', 'new')):
    out = [f"{c['verdict'].upper()}: {VERDICT[c['verdict']]}"]
    out += [f'  - {w}' for w in c['why']]
    if c['summary']:
        out.append('Counts:')
        out += [f'  {k}: {a} -> {b}' for k, (a, b) in c['summary'].items()]
    f = c['files']
    for k in ('added', 'removed', 'changed'):
        if f[k]:
            out.append(f'Files {k}: ' + ', '.join(f[k]))
    u = c['units']
    if u and (u['added'] or u['removed']):
        out.append(f"Rule units: +{len(u['added'])} -{len(u['removed'])}")
        for sign, rows in (('+', u['added']), ('-', u['removed'])):
            for fl, text in rows[:10]:
                out.append(f'  {sign} {fl}: {text[:90]}')
            if len(rows) > 10:
                out.append(f'  {sign} ... {len(rows) - 10} more')
    for t in c['tools']:
        if t['change'] == 'problems':
            out.append(f"Tool {t['key']}: {', '.join(t['was']) or 'ok'} -> {', '.join(t['now']) or 'ok'}")
        else:
            out.append(f"Tool {t['key']}: {t['change']}" + (f" ({', '.join(t['problems'])})" if t['problems'] else ''))
    return '\n'.join(out)


def scan_ref(repo, ref, args, where, n):
    d = os.path.join(where, f'side{n}')
    os.makedirs(d)
    out = d + '.json'
    if ref == 'WORKTREE':  # the files as they are now, committed or not
        d = os.path.abspath(repo)
        return run_scan(d, args, out, ref)
    arch = subprocess.run(['git', '-C', repo, 'archive', '--format=tar', ref], capture_output=True)
    if arch.returncode:
        sys.exit(f'git archive {ref} failed: {arch.stderr.decode(errors="replace").strip()}')
    with tarfile.open(fileobj=io.BytesIO(arch.stdout), mode='r:*') as tf:
        if hasattr(tarfile, 'data_filter'):
            tf.extractall(d, filter='data')
        else:
            tf.extractall(d)
    return run_scan(d, args, out, ref)


def run_scan(d, args, out, ref):
    r = subprocess.run([sys.executable, os.path.join(HERE, 'scan.py'), *(args or ['.']), '-o', out],
                       cwd=d, capture_output=True, text=True, encoding='utf-8', errors='replace',
                       env={**os.environ, 'PYTHONIOENCODING': 'utf-8'})
    if r.returncode:
        sys.exit(f'scan of {ref} failed:\n{r.stderr}')
    return load(out)


def main():
    # Windows pipes default to the ANSI code page (cp949, cp1252...): printing a non-ASCII report crashed.
    for _s in (sys.stdout, sys.stderr):
        if hasattr(_s, 'reconfigure'):
            _s.reconfigure(encoding='utf-8')
    argv = sys.argv[1:]
    scan_args = []
    if '--' in argv:
        i = argv.index('--')
        argv, scan_args = argv[:i], argv[i + 1:]
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('paths', nargs='*', help='old.json new.json, or with --git: OLD_REF [NEW_REF] (NEW_REF WORKTREE: the files as they are now)')
    ap.add_argument('--git', metavar='REPO', help='rescan two refs of REPO with this tool and compare them')
    ap.add_argument('--json', action='store_true', help='print the comparison as JSON')
    ap.add_argument('--version', action='version', version=f'harness-maze {scan.VERSION}')
    a = ap.parse_args(argv)
    if a.git:
        if not 1 <= len(a.paths) <= 2:
            ap.error('--git takes OLD_REF and optionally NEW_REF (default HEAD)')
        refs = (a.paths + ['HEAD'])[:2]
        with tempfile.TemporaryDirectory() as tmp:
            old, new = (scan_ref(a.git, r, scan_args, tmp, i) for i, r in enumerate(refs))
        names = refs
    else:
        if len(a.paths) != 2 or scan_args:
            ap.error('give old.json and new.json (scan args only go with --git)')
        old, new = load(a.paths[0]), load(a.paths[1])
        names = a.paths
    c = compare(old, new)
    if a.json:
        print(json.dumps(c, ensure_ascii=False, indent=1))
    else:
        print(f'{names[0]} -> {names[1]}')
        print(report(c, names))


if __name__ == '__main__':
    main()
