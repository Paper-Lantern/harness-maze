#!/usr/bin/env python3
"""Parse AI coding agent session logs (.jsonl / .json) to measure actual instruction reads and behavior signals."""
import json, os, re
from collections import defaultdict

READ_TOOL_NAMES = {'read', 'view', 'open', 'read_file', 'view_file', 'cat'}
READ_EVENT_TYPES = {'file_read', 'read', 'read_file', 'open_file'}
EXIT_FAIL_RX = re.compile(r'(?i)(?:exit\s*code|exited\s+with\s+code|return\s*code)\s*[:=]?\s*([1-9]\d*)\b')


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


def _result_text(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and isinstance(item.get('text'), str):
                parts.append(item['text'])
        return '\n'.join(parts)
    return ''


def _result_failed(block):
    if not isinstance(block, dict):
        return False
    if block.get('is_error') is True or block.get('error') is True or block.get('ok') is False:
        return True
    txt = _result_text(block.get('content'))
    if not txt:
        return False
    non_empty = [ln.strip() for ln in txt.splitlines() if ln.strip()]
    if non_empty and EXIT_FAIL_RX.search(non_empty[-1]):
        return True
    return False


def _norm_args(args, target_path=''):
    if target_path:
        return str(target_path).replace('\\', '/').strip()
    if isinstance(args, dict):
        for k in ('command', 'cmd', 'script', 'file_path', 'path', 'Path', 'target_file', 'file', 'pattern', 'query'):
            v = args.get(k)
            if isinstance(v, str) and v.strip():
                return re.sub(r'\s+', ' ', v.strip())
        if args:
            try:
                return json.dumps(args, sort_keys=True, ensure_ascii=False)
            except TypeError:
                return str(args)
    elif isinstance(args, str):
        return re.sub(r'\s+', ' ', args.strip())
    return ''


def _raw_command(args, obj):
    if isinstance(args, dict):
        for k in ('command', 'cmd', 'script'):
            v = args.get(k)
            if isinstance(v, str) and v.strip():
                return v.strip()
    for k in ('command', 'cmd'):
        v = obj.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ''


def _extract_events_from_obj(obj, events, results_by_id):
    if isinstance(obj, list):
        for item in obj:
            if isinstance(item, str):
                events.append(dict(tool='read', args_sig=item.replace('\\', '/'), target_path=item, raw_cmd='', failed=False, is_read=True))
            else:
                _extract_events_from_obj(item, events, results_by_id)
        return
    if not isinstance(obj, dict):
        return

    # Collect Claude Code tool_result status by tool_use_id
    if str(obj.get('type', '')).lower() == 'tool_result' and obj.get('tool_use_id'):
        results_by_id[str(obj['tool_use_id'])] = _result_failed(obj)
        return

    # Direct summary format: {"reads": [...]} or {"files_read": [...]}
    for k in ('reads', 'files_read'):
        v = obj.get(k)
        if isinstance(v, list):
            for item in v:
                if isinstance(item, str) and item.strip():
                    events.append(dict(tool='read', args_sig=item.replace('\\', '/'), target_path=item, raw_cmd='', failed=False, is_read=True))

    # Generic read event
    ev_type = str(obj.get('type', '')).lower()
    if ev_type in READ_EVENT_TYPES:
        for k in ('file_path', 'path', 'file', 'Path'):
            v = obj.get(k)
            if isinstance(v, str) and v.strip():
                failed = bool(obj.get('is_error') is True or obj.get('error') is True or obj.get('ok') is False)
                events.append(dict(tool='read', args_sig=v.replace('\\', '/'), target_path=v, raw_cmd='', failed=failed, is_read=True))
                return

    # Tool-call block (Claude Code tool_use or generic tool_call)
    tname = str(obj.get('name') or obj.get('tool') or '').strip()
    if tname:
        tlow = tname.lower()
        args = obj.get('input') if isinstance(obj.get('input'), dict) else (
            obj.get('args') if isinstance(obj.get('args'), dict) else {}
        )
        tpath = ''
        is_read = tlow in READ_TOOL_NAMES
        for k in ('file_path', 'path', 'Path', 'target_file', 'file'):
            v = args.get(k)
            if isinstance(v, str) and v.strip():
                tpath = v
                break
        if not tpath and is_read:
            for k in ('file_path', 'path', 'Path', 'file'):
                v = obj.get(k)
                if isinstance(v, str) and v.strip():
                    tpath = v
                    break
        failed = bool(
            obj.get('is_error') is True
            or obj.get('error') is True
            or obj.get('ok') is False
            or (isinstance(obj.get('exit_code'), int) and not isinstance(obj.get('exit_code'), bool) and obj['exit_code'] != 0)
        )
        call_id = obj.get('id')
        events.append(dict(
            id=str(call_id) if call_id else None,
            tool=tlow,
            args_sig=_norm_args(args, tpath) or _raw_command(args, obj),
            target_path=tpath,
            raw_cmd=_raw_command(args, obj),
            failed=failed,
            is_read=is_read,
        ))
        return

    for k in ('message', 'content', 'tool_uses', 'events'):
        if k in obj:
            _extract_events_from_obj(obj[k], events, results_by_id)


def _extract_session_events(path):
    events = []
    results_by_id = {}
    try:
        with open(path, encoding='utf-8-sig', errors='replace') as fh:
            raw = fh.read()
    except OSError:
        return events
    stripped = raw.strip()
    if not stripped:
        return events
    parsed_whole = False
    if path.lower().endswith('.json'):
        try:
            _extract_events_from_obj(json.loads(stripped), events, results_by_id)
            parsed_whole = True
        except ValueError:
            parsed_whole = False
    if not parsed_whole:
        for line in raw.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                _extract_events_from_obj(json.loads(line), events, results_by_id)
            except ValueError:
                continue
    for ev in events:
        cid = ev.get('id')
        if cid and cid in results_by_id and results_by_id[cid]:
            ev['failed'] = True
    return events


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

    cand = [lb for lb in file_labels if norm_low == lb.lower() or norm_low.endswith('/' + lb.lower())]
    if len(cand) == 1:
        return cand[0]
    if len(cand) > 1:
        return max(cand, key=len)
    return None


def _match_tool_row(ev, tools_list):
    hay = ' '.join(x for x in (ev.get('raw_cmd', ''), ev.get('args_sig', '')) if x).replace('\\', '/')
    if not hay or not tools_list:
        return None
    for t in tools_list:
        key = str(t.get('key', '')).replace('\\', '/')
        name = str(t.get('name', '')).replace('\\', '/')
        candidates = [c for c in (key, name) if c]
        for pat in candidates:
            if re.search(r'(?:^|[\s"\'`/])' + re.escape(pat) + r'(?:$|[\s"\'`;|&])', hay):
                return t
    return None


def parse_sessions(paths, files_dict, roots=(), tools_list=()):
    """Aggregate actual instruction reads and deterministic behavior signals across session logs."""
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

    repeat_extra_total = 0
    repeat_sessions = 0
    repeat_max = 0
    repeat_files = defaultdict(int)

    blind_clusters = 0
    blind_calls = 0
    blind_max_run = 0
    blind_tools = set()

    recovery = {'total_failures': 0, 'identical_retry': 0, 'changed_args': 0, 'switched_tool': 0, 'unrecovered': 0}
    linked_fail_counts = defaultdict(lambda: {'failures': 0, 'unrecovered': 0, 'cited_by': set()})

    for idx, lf in enumerate(log_files):
        events = _extract_session_events(lf)
        sess_file_reads = defaultdict(int)

        for ev in events:
            if ev.get('is_read') and ev.get('target_path'):
                lb = _match_label(ev['target_path'], labels, root_norms)
                if lb is not None:
                    reads_count[lb] += 1
                    session_sets[lb].add(idx)
                    sess_file_reads[lb] += 1
                    total_reads += 1

        sess_repeats = {lb: cnt for lb, cnt in sess_file_reads.items() if cnt >= 2}
        if sess_repeats:
            repeat_sessions += 1
            for lb, cnt in sess_repeats.items():
                repeat_extra_total += cnt - 1
                repeat_files[lb] += cnt - 1
                if cnt > repeat_max:
                    repeat_max = cnt

        # Consecutive same-(tool, args_sig) runs containing >=1 failure -> blind retry
        i = 0
        while i < len(events):
            ev = events[i]
            sig = ev.get('args_sig', '')
            if not sig:
                i += 1
                continue
            j = i + 1
            while j < len(events) and events[j]['tool'] == ev['tool'] and events[j].get('args_sig', '') == sig:
                j += 1
            run_len = j - i
            if run_len >= 2 and any(events[k]['failed'] for k in range(i, j)):
                blind_clusters += 1
                blind_calls += run_len
                if run_len > blind_max_run:
                    blind_max_run = run_len
                blind_tools.add(ev['tool'])
            i = j

        # Failure recovery classification & instruction-linked tool failures
        for i, ev in enumerate(events):
            if not ev['failed']:
                continue
            recovery['total_failures'] += 1
            later_ok = any(not e2['failed'] for e2 in events[i + 1:])
            if not later_ok:
                recovery['unrecovered'] += 1
            else:
                nxt = events[i + 1]
                if nxt['tool'] == ev['tool'] and nxt.get('args_sig', '') == ev.get('args_sig', ''):
                    recovery['identical_retry'] += 1
                elif nxt['tool'] == ev['tool']:
                    recovery['changed_args'] += 1
                else:
                    recovery['switched_tool'] += 1

            trow = _match_tool_row(ev, tools_list)
            if trow is not None:
                ent = linked_fail_counts[trow['key']]
                ent['failures'] += 1
                if not later_ok:
                    ent['unrecovered'] += 1
                for r in trow.get('refs') or ():
                    if r.get('file'):
                        ent['cited_by'].add(r['file'])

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

    signals = []
    if repeat_extra_total > 0:
        top_rep = sorted(repeat_files.items(), key=lambda kv: (-kv[1], kv[0]))
        signals.append(dict(
            id='repeated_reads',
            severity='high' if repeat_max >= 4 or repeat_sessions >= 3 else 'medium',
            title='Repeated instruction reads in same session',
            rationale=(
                f"{repeat_extra_total} extra re-read(s) across {repeat_sessions} session(s) "
                f"(peak {repeat_max}× on `{top_rep[0][0]}`); earlier rules may be pushed out of context."
            ),
            count=repeat_extra_total,
            files=[k for k, _ in top_rep[:8]],
        ))
    if blind_clusters > 0:
        signals.append(dict(
            id='blind_retry',
            severity='high' if blind_max_run >= 3 or blind_calls >= 4 else 'medium',
            title='Blind retries after tool failure',
            rationale=(
                f"{blind_calls} call(s) across {blind_clusters} identical failing cluster(s) "
                f"(longest {blind_max_run}× in {', '.join(sorted(blind_tools)[:3])})."
            ),
            count=blind_calls,
            files=[],
        ))
    if recovery['unrecovered'] > 0 or recovery['total_failures'] >= 2:
        signals.append(dict(
            id='tool_failure_chain',
            severity='high' if recovery['unrecovered'] >= 2 or recovery['total_failures'] >= 5 else 'medium',
            title='Tool failure & recovery chains',
            rationale=(
                f"{recovery['total_failures']} failure(s): {recovery['identical_retry']} identical retry, "
                f"{recovery['changed_args']} changed args, {recovery['switched_tool']} switched tool, "
                f"{recovery['unrecovered']} unrecovered."
            ),
            count=recovery['total_failures'],
            files=[],
        ))

    linked_failures = [
        dict(
            tool=tkey,
            failures=info['failures'],
            unrecovered=info['unrecovered'],
            cited_by=sorted(info['cited_by']),
        )
        for tkey, info in sorted(linked_fail_counts.items(), key=lambda kv: (-kv[1]['failures'], kv[0]))
    ]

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
        signals=signals,
        recovery=recovery,
        linked_failures=linked_failures,
    )
