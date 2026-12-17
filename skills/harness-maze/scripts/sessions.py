#!/usr/bin/env python3
"""Parse AI coding agent session logs (.jsonl / .json) to measure actual instruction reads."""
import json, os
from collections import defaultdict

READ_TOOL_NAMES = {'read', 'view', 'open', 'read_file', 'view_file', 'cat'}
READ_EVENT_TYPES = {'file_read', 'read', 'read_file', 'open_file'}


def _collect_log_files(paths):
    out = []
    seen = set()
    for raw in paths or ():
        p = os.path.abspath(raw)
        if os.path.isfile(p):
            if p not in seen:
                seen.add(p)
                out.append(p)
        elif os.path.isdir(p):
            for d, dirs, names in os.walk(p):
                dirs.sort()
                for n in sorted(names):
                    if n.lower().endswith(('.jsonl', '.json')):
                        fp = os.path.join(d, n)
                        if fp not in seen:
                            seen.add(fp)
                            out.append(fp)
    return out


def _extract_from_obj(obj, out):
    if isinstance(obj, list):
        for item in obj:
            if isinstance(item, str):
                out.append(item)
            else:
                _extract_from_obj(item, out)
        return
    if not isinstance(obj, dict):
        return

    # 1. Direct summary format: {"reads": [...]} or {"files_read": [...]}
    for k in ('reads', 'files_read'):
        v = obj.get(k)
        if isinstance(v, list):
            for item in v:
                if isinstance(item, str):
                    out.append(item)

    # 2. Generic read event: {"type": "file_read"|"read", "path"|"file_path"|"file": "..."}
    ev_type = str(obj.get('type', '')).lower()
    if ev_type in READ_EVENT_TYPES:
        for k in ('file_path', 'path', 'file', 'Path'):
            v = obj.get(k)
            if isinstance(v, str) and v.strip():
                out.append(v)
                return

    # 3. Tool-call block: {"type": "tool_use", "name": "Read"|"read_file", "input": {...}}
    #    or {"tool": "read_file", "args": {...}}
    tname = str(obj.get('name') or obj.get('tool') or '').strip().lower()
    if tname in READ_TOOL_NAMES:
        args = obj.get('input') if isinstance(obj.get('input'), dict) else obj.get('args')
        if isinstance(args, dict):
            for k in ('file_path', 'path', 'Path', 'target_file', 'file'):
                v = args.get(k)
                if isinstance(v, str) and v.strip():
                    out.append(v)
                    return

    # 4. Recurse into Claude Code / generic message containers
    for k in ('message', 'content', 'tool_uses', 'events'):
        if k in obj:
            _extract_from_obj(obj[k], out)


def _extract_reads_from_file(path):
    reads = []
    try:
        with open(path, encoding='utf-8-sig', errors='replace') as fh:
            raw = fh.read()
    except OSError:
        return reads
    stripped = raw.strip()
    if not stripped:
        return reads
    if path.lower().endswith('.json'):
        try:
            _extract_from_obj(json.loads(stripped), reads)
            return reads
        except ValueError:
            pass
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            _extract_from_obj(json.loads(line), reads)
        except ValueError:
            continue
    return reads


def _match_label(raw_path, file_labels, root_norms):
    norm = str(raw_path).replace('\\', '/').strip()
    if not norm:
        return None
    norm_low = norm.lower()
    by_exact = {lb: lb for lb in file_labels}
    if norm in by_exact:
        return by_exact[norm]
    trimmed = norm.lstrip('./')
    if trimmed in by_exact:
        return by_exact[trimmed]

    for rbase, rnorm in root_norms:
        rnorm_low = rnorm.lower().rstrip('/') + '/'
        if norm_low.startswith(rnorm_low):
            rel = norm[len(rnorm_low):].lstrip('/')
            if rbase and f'{rbase}/{rel}' in by_exact:
                return f'{rbase}/{rel}'
            if rel in by_exact:
                return rel

    # Fallback: unique suffix match when an absolute path points into one scanned root
    cand = [lb for lb in file_labels if norm_low == lb.lower() or norm_low.endswith('/' + lb.lower())]
    if len(cand) == 1:
        return cand[0]
    if len(cand) > 1:
        return max(cand, key=len)
    return None


def parse_sessions(paths, files_dict, roots=()):
    """Aggregate actual instruction file reads across session logs."""
    log_files = _collect_log_files(paths)
    labels = sorted(files_dict.keys())
    root_norms = []
    multi = len(roots) > 1
    for r in roots:
        ap = os.path.abspath(r).replace('\\', '/')
        rbase = os.path.basename(ap) if multi else ''
        root_norms.append((rbase, ap))

    reads_count = defaultdict(int)
    session_sets = defaultdict(set)
    total_reads = 0

    for idx, lf in enumerate(log_files):
        for raw_path in _extract_reads_from_file(lf):
            lb = _match_label(raw_path, labels, root_norms)
            if lb is None:
                continue
            reads_count[lb] += 1
            session_sets[lb].add(idx)
            total_reads += 1

    n_sessions = len(log_files)
    file_stats = {}
    for lb in labels:
        rc = reads_count.get(lb, 0)
        sc = len(session_sets.get(lb, ()))
        if rc > 0:
            file_stats[lb] = dict(
                reads=rc,
                sessions=sc,
                session_pct=round(100 * sc / n_sessions) if n_sessions else 0,
            )

    on_demand = [lb for lb in labels if files_dict[lb].get('layer') != 'auto']
    target_pool = on_demand if on_demand else labels
    matched_on_demand = sum(1 for lb in target_pool if lb in file_stats)
    coverage_pct = round(100 * matched_on_demand / len(target_pool)) if target_pool else 0

    hot_files = sorted(
        [
            dict(
                file=lb,
                layer=files_dict[lb].get('layer', 'read'),
                reads=st['reads'],
                sessions=st['sessions'],
                session_pct=st['session_pct'],
            )
            for lb, st in file_stats.items()
        ],
        key=lambda x: (-x['reads'], -x['sessions'], x['file']),
    )[:15]

    cold_files = sorted(
        [
            dict(
                file=lb,
                layer=files_dict[lb].get('layer', 'read'),
                bytes=files_dict[lb].get('bytes', 0),
                est_tokens=files_dict[lb].get('est_tokens', 0),
            )
            for lb in target_pool
            if lb not in file_stats
        ],
        key=lambda x: (-x['bytes'], x['file']),
    )

    return dict(
        session_count=n_sessions,
        total_reads=total_reads,
        matched_files=len(file_stats),
        total_files=len(labels),
        on_demand_matched=matched_on_demand,
        on_demand_total=len(target_pool),
        coverage_pct=coverage_pct,
        files=file_stats,
        hot_files=hot_files,
        cold_files=cold_files,
    )
