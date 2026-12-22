#!/usr/bin/env python3
"""Unified CLI entrypoint for harness-maze."""
import argparse, json, os, sys, webbrowser
from pathlib import Path

try:
    from ._scripts import compare, label, render, scan
except ModuleNotFoundError:
    _scripts = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            'skills', 'harness-maze', 'scripts')
    if _scripts not in sys.path:
        sys.path.insert(0, _scripts)
    import compare, label, render, scan  # noqa: E402

SUBCOMMANDS = {'scan', 'label', 'render', 'compare', 'init', 'map'}


def _run_init(argv):
    ap = argparse.ArgumentParser(prog='harness-maze init', description='Create a starter .harness-maze.json config.')
    ap.add_argument('path', nargs='?', default='.', help='repository root (default: .)')
    ap.add_argument('--force', action='store_true', help='overwrite existing .harness-maze.json')
    a = ap.parse_args(argv)
    root = os.path.abspath(a.path)
    if not os.path.isdir(root):
        sys.exit(f'not a directory: {a.path}')
    dest = os.path.join(root, '.harness-maze.json')
    if os.path.exists(dest) and not a.force:
        sys.exit(f'{dest} already exists (pass --force to overwrite)')
    cfg = {
        'include': [],
        'ignore_links': [],
        'ignore_tools': [],
        'follow_depth': 3,
        'stale_days': 30,
        'active_days': 30,
        'fail_on': ['dead_links', 'tool_problems', 'stale_line_refs'],
    }
    with open(dest, 'w', encoding='utf-8') as fh:
        json.dump(cfg, fh, indent=2)
        fh.write('\n')
    print(f'wrote {dest}')
    if os.path.isdir(os.path.join(root, 'docs')):
        print("tip: add \"docs/**/*.md:read\" to \"include\" if your harness points agents into docs/.")


def _run_map(argv):
    ap = argparse.ArgumentParser(
        prog='harness-maze',
        description='Scan instruction files and render maze.html in one command.',
    )
    ap.add_argument('roots', nargs='*', default=['.'], help='repository roots to scan (default: .)')
    ap.add_argument('-o', '--out', default='maze.html', help='output HTML path (default: maze.html)')
    ap.add_argument('--audit-out', help='also save audit.json to this path')
    ap.add_argument('--flows', help='optional flows.json for execution maze, contradictions and loops')
    ap.add_argument('--title', help='page title')
    ap.add_argument('--open', action='store_true', help='open the generated HTML file in your browser')
    ap.add_argument('--config', help='path to .harness-maze.json')
    ap.add_argument('--no-config', action='store_true', help='ignore .harness-maze.json in the repo root')
    ap.add_argument('--include', action='append', default=[], help='extra files as GLOB:LAYER')
    ap.add_argument('--concepts', help='JSON {"rule name": "regex"} to count repetition')
    ap.add_argument('--dup-threshold', type=float, default=0.45)
    ap.add_argument('--lexicon', help='word lists to use instead of the bundled lexicon.json')
    ap.add_argument('--external', action='append', default=[], metavar='NAME[:LAYER]=FILE')
    ap.add_argument('--follow-depth', type=int, default=None)
    ap.add_argument('--no-follow-symlinks', action='store_true')
    ap.add_argument('--dates', choices=('git', 'mtime', 'off'), default='git')
    ap.add_argument('--stale-days', type=int, default=None)
    ap.add_argument('--active-days', type=int, default=None)
    ap.add_argument('--baseline', help='previous audit.json to compute deltas against')
    ap.add_argument('--fail-on-regression', default=None, metavar='KEY[,KEY...]')
    ap.add_argument('--markdown-out', help='also write Markdown report to this file')
    ap.add_argument('--sarif-out', help='also write SARIF report to this file')
    ap.add_argument('--sessions', action='append', default=[], metavar='PATH',
                    help='session log file or directory (.jsonl/.json) to overlay actual reads')
    ap.add_argument('--fail-on', default=None, metavar='KEY[,KEY...]')
    ap.add_argument('--skip-quote-check', action='store_true')
    ap.add_argument('--version', action='version', version=f'harness-maze {scan.VERSION}')
    a = ap.parse_args(argv)

    roots = a.roots or ['.']
    for r in roots:
        if not os.path.isdir(r):
            sys.exit(f'not a directory: {r}')

    cfg, cfg_path = scan.resolve_config(roots, a.config, a.no_config)
    cfg_dir = os.path.dirname(cfg_path) if isinstance(cfg_path, str) else None
    cfg_label = scan.config_label_from(roots, cfg_path)

    includes = list(cfg.get('include', [])) + list(a.include)
    includes_by_root = cfg.get('includes_by_root') or None
    externals = list(cfg.get('external', [])) + list(a.external)
    if cfg_dir and cfg.get('external'):
        fixed_ext = []
        for spec in externals:
            lhs, eq, rhs = spec.partition('=')
            if eq and not os.path.isabs(rhs) and not os.path.isfile(rhs) and os.path.isfile(os.path.join(cfg_dir, rhs)):
                fixed_ext.append(f'{lhs}={os.path.join(cfg_dir, rhs)}')
            else:
                fixed_ext.append(spec)
        externals = fixed_ext
    concepts_dict = cfg.get('concepts') if isinstance(cfg.get('concepts'), dict) else None
    concepts_path = a.concepts or (
        cfg['concepts'] if isinstance(cfg.get('concepts'), str) and os.path.isabs(cfg['concepts'])
        else (os.path.join(cfg_dir, cfg['concepts']) if isinstance(cfg.get('concepts'), str) and cfg_dir else None)
    )
    follow_depth = a.follow_depth if a.follow_depth is not None else cfg.get('follow_depth', 3)
    stale_days = a.stale_days if a.stale_days is not None else cfg.get('stale_days', 30)
    active_days = a.active_days if a.active_days is not None else cfg.get('active_days', 30)
    ignore_links = cfg.get('ignore_links', [])
    ignore_tools = cfg.get('ignore_tools', [])
    cfg_fail = cfg.get('fail_on', [])
    fail_str = a.fail_on if a.fail_on is not None else (','.join(cfg_fail) if isinstance(cfg_fail, list) else str(cfg_fail or ''))
    cfg_reg = cfg.get('fail_on_regression', [])
    reg_str = a.fail_on_regression if a.fail_on_regression is not None else (','.join(cfg_reg) if isinstance(cfg_reg, list) else str(cfg_reg or ''))
    thresholds = cfg.get('thresholds') if isinstance(cfg.get('thresholds'), dict) else None

    audit = scan.scan(
        roots, includes, concepts_path, a.dup_threshold, a.lexicon, follow_depth,
        not a.no_follow_symlinks, externals, a.dates, stale_days, active_days=active_days,
        ignore_links=ignore_links, ignore_tools=ignore_tools, concepts_dict=concepts_dict,
        config_label=cfg_label, includes_by_root=includes_by_root, session_paths=a.sessions,
        thresholds=thresholds,
    )
    if a.baseline:
        audit['baseline'] = scan.compute_baseline(audit, a.baseline)
    if a.audit_out:
        with open(a.audit_out, 'w', encoding='utf-8') as fh:
            json.dump(audit, fh, ensure_ascii=False, indent=1)
    if a.markdown_out:
        with open(a.markdown_out, 'w', encoding='utf-8') as fh:
            fh.write(scan.format_markdown(audit) + '\n')
    if a.sarif_out:
        with open(a.sarif_out, 'w', encoding='utf-8') as fh:
            fh.write(scan.format_sarif(audit) + '\n')

    flows = render.load(a.flows) if a.flows else {}
    default_title = f'{os.path.basename(os.path.abspath(roots[0]))}: harness maze' if len(roots) == 1 else 'Harness maze'
    page = render.render_html(audit, flows, a.title or default_title, a.skip_quote_check)
    with open(a.out, 'w', encoding='utf-8') as fh:
        fh.write(page)

    s = audit['summary']
    print(
        f"harness-maze {scan.VERSION}: {s['files']} files, {s['bytes']/1024:.1f} KB "
        f"(always-on {s.get('auto_bytes', 0)/1024:.1f} KB / ~{s.get('auto_est_tokens', 0):,} tok), "
        f"{s['lines']} units, {s['no_reason_pct']}% without reason, "
        f"{s['dead_links']}/{s['links']} dead links ({s['dead_links_sure']} sure), "
        f"{s['tool_problems']}/{s['tools']} tool problems, "
        f"{s['stale_line_refs']}/{s['line_refs']} line refs moved, "
        f"{s['attention_flags']} attention gaps, "
        f"{s.get('bottlenecks', 0)} bottlenecks -> {a.out}"
    )
    if a.open:
        webbrowser.open(Path(a.out).resolve().as_uri())

    scan.check_fail_gates(audit, fail_str, reg_str)


def main(argv=None):
    # Windows pipes default to the ANSI code page (cp949, cp1252...): printing a non-ASCII report crashed.
    for _s in (sys.stdout, sys.stderr):
        if hasattr(_s, 'reconfigure'):
            _s.reconfigure(encoding='utf-8')
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] in SUBCOMMANDS:
        cmd, rest = args[0], args[1:]
        if cmd == 'init':
            _run_init(rest)
        elif cmd == 'map':
            _run_map(rest)
        else:
            dispatch = {'scan': scan.main, 'label': label.main, 'render': render.main, 'compare': compare.main}
            old_argv = sys.argv
            try:
                sys.argv = [f'harness-maze {cmd}', *rest]
                dispatch[cmd]()
            finally:
                sys.argv = old_argv
        return
    _run_map(args)
