#!/usr/bin/env python3
"""Silent maze bottlenecks inspired by harness-doctor tools: shadowed entries,
mis-scoped rules, dead path globs, context truncation folds, skill trigger
budgets, excessive @import depth/cycles, broken markdown anchors, emphasis walls,
and two ICM-inspired checks: two-way references and entry files that carry body
instead of routing.

Standard library only.
"""
import json, os, re, unicodedata, urllib.parse
from collections import defaultdict, deque

FENCE = re.compile(r'^\s*(```|~~~)')
HEADING_RX = re.compile(r'^(#{1,6})\s+(.+?)\s*#*\s*$')
MD_LINK_ANCHOR_RX = re.compile(r'(?<!!)\[[^\]]*\]\(([^)\s]+)#([^)\s]+)(?:\s+"[^"]*")?\)')
SAME_FILE_ANCHOR_RX = re.compile(r'(?<!!)\[[^\]]*\]\(#([^)\s]+)(?:\s+"[^"]*")?\)')
HTML_ID_RX = re.compile(r'\bid=["\']([^"\']+)["\']|<a\b[^>]*\bname=["\']([^"\']+)["\']', re.I)
IMPORT_RX = re.compile(r'(?:^|(?<=\s))@((?:~/|\.{1,2}/|/)?[A-Za-z0-9_.\-/]+)')
SHOUT_EN_RX = re.compile(r'\b(?:CRITICAL|IMPORTANT|NEVER|ALWAYS|MUST|STRICTLY|MANDATORY|FORBIDDEN|DO NOT)\b')
SHOUT_KO_RX = re.compile(r'(?:절대|반드시|무조건|엄격히).*(?:절대|반드시|무조건|금지|!!)|!!')
LINE_ANCHOR_RX = re.compile(r'^l\d+(?:-l?\d+)?$')
MD_DOC_EXT = re.compile(r'\.(?:md|mdc|mdx)$', re.I)
IMPORT_EXT = re.compile(r'\.(?:md|mdc|txt)$', re.I)
AGENT_FILE_RX = re.compile(r'^(?:\.claude|\.cursor|\.github)/agents/.+\.md$', re.I)
SECRET_VAL_RX = re.compile(
    r'^(?:sk-[A-Za-z0-9_-]{16,}|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|'
    r'AIza[0-9A-Za-z_-]{20,}|xox[baprs]-[0-9A-Za-z-]{10,}|AKIA[0-9A-Z]{16})$'
)
LOCAL_SCRIPT_RX = re.compile(r'^(?:\./|\../|[A-Za-z0-9_.-]+/)[A-Za-z0-9_./\-]+\.(?:py|js|mjs|cjs|ts|sh|ps1)$')
DANGEROUS_PERM_RX = re.compile(
    r'^bash\(\s*(?:\*|rm\s+-rf\b.*|sudo\b.*|git\s+push\s+--force.*|curl\b.*\|\s*(?:ba)?sh.*)\s*\)$',
    re.I,
)
SEV_ORDER = {'high': 0, 'medium': 1, 'low': 2}


def parse_frontmatter(text):
    """Parse YAML frontmatter preserving multiline scalars, lists, and key line numbers.

    Returns (values_dict, key_lines_dict). Values are strings or lists of strings.
    """
    lines = text.split('\n')
    if not lines or lines[0].strip() != '---':
        return {}, {}
    end = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == '---':
            end = idx
            break
    if end is None:
        return {}, {}

    vals = {}
    key_lines = {}
    cur_key = None
    block_mode = None  # None | 'list' | 'folded' | 'literal' | 'plain'
    buf = []

    def strip_quotes(s):
        s = s.strip()
        if len(s) >= 2 and s[0] == s[-1] and s[0] in ('"', "'"):
            return s[1:-1]
        return s

    def flush():
        nonlocal cur_key, block_mode, buf
        if cur_key is None:
            return
        if block_mode == 'list':
            vals[cur_key] = list(buf)
        elif block_mode == 'literal':
            vals[cur_key] = '\n'.join(buf).strip()
        elif block_mode in ('folded', 'plain'):
            vals[cur_key] = ' '.join(x.strip() for x in buf if x.strip()).strip()
        cur_key = None
        block_mode = None
        buf = []

    for i in range(1, end):
        ln = i + 1
        raw = lines[i]
        stripped = raw.strip()
        if not stripped or stripped.startswith('#'):
            if block_mode in ('literal', 'folded'):
                buf.append('')
            continue

        # Block list item (e.g. `  - "src/**"` or `- src/**`)
        m_list = re.match(r'^\s*-\s+(.*)$', raw)
        if m_list and cur_key is not None and block_mode in ('list', None):
            item = strip_quotes(m_list.group(1))
            if block_mode is None:
                block_mode = 'list'
                buf = []
            buf.append(item)
            continue

        # Indented continuation line for block scalar / multiline plain string
        if cur_key is not None and raw[:1].isspace() and block_mode in ('folded', 'literal', 'plain'):
            buf.append(raw.strip())
            continue

        # Top-level `key: value`
        m_kv = re.match(r'^([A-Za-z0-9_-]+):\s*(.*)$', raw)
        if m_kv:
            flush()
            k, v = m_kv.group(1), m_kv.group(2).strip()
            key_lines[k] = ln
            if v in ('>', '>-', '>+'):
                cur_key, block_mode, buf = k, 'folded', []
            elif v in ('|', '|-', '|+'):
                cur_key, block_mode, buf = k, 'literal', []
            elif v == '':
                cur_key, block_mode, buf = k, None, []
                vals[k] = ''
            elif v.startswith('[') and v.endswith(']'):
                inner = v[1:-1].strip()
                vals[k] = [strip_quotes(x) for x in _split_outside_braces(inner) if x.strip()]
            else:
                vals[k] = strip_quotes(v)
                cur_key, block_mode, buf = k, 'plain', [vals[k]]
            continue

        # Fallback: ignore unrecognized indented YAML structures cleanly
    flush()
    return vals, key_lines


def _split_outside_braces(s):
    """Split a comma-separated string while keeping `{a,b}` brace groups intact."""
    out, cur, depth = [], [], 0
    for ch in s:
        if ch == '{':
            depth += 1
            cur.append(ch)
        elif ch == '}':
            depth = max(0, depth - 1)
            cur.append(ch)
        elif ch == ',' and depth == 0:
            out.append(''.join(cur))
            cur = []
        else:
            cur.append(ch)
    out.append(''.join(cur))
    return out


def expand_braces(pattern, limit=64):
    """Expand `{a,b}` glob alternatives up to `limit` combinations."""
    results = [pattern]
    while len(results) < limit:
        progressed = False
        nxt = []
        for pat in results:
            m = re.search(r'\{([^{}]+)\}', pat)
            if not m:
                nxt.append(pat)
                continue
            progressed = True
            alts = m.group(1).split(',')
            for alt in alts:
                nxt.append(pat[:m.start()] + alt + pat[m.end():])
                if len(nxt) >= limit:
                    break
            if len(nxt) >= limit:
                break
        results = nxt
        if not progressed:
            break
    return results[:limit]


def _glob_re(pattern):
    out, i = '', 0
    while i < len(pattern):
        if pattern.startswith('**/', i):
            out += '(?:[^/]+/)*'; i += 3
        elif pattern.startswith('**', i):
            out += '.*'; i += 2
        elif pattern[i] == '*':
            out += '[^/]*'; i += 1
        elif pattern[i] == '?':
            out += '[^/]'; i += 1
        else:
            out += re.escape(pattern[i]); i += 1
    return re.compile(out + r'\Z')


def _normalize_scope_patterns(raw):
    if isinstance(raw, list):
        items = raw
    elif isinstance(raw, str) and raw.strip():
        items = _split_outside_braces(raw)
    else:
        return []
    out = []
    for it in items:
        s = str(it).strip().strip('"\'').replace('\\', '/')
        if not s:
            continue
        out.append(s)
    return out


def _pattern_matches_any(pat, rels, root=None):
    if pat.startswith('!'):
        return True  # negation pattern does not assert positive presence
    clean = re.sub(r'^(?:\./|/)+', '', pat).rstrip('/')
    if not clean:
        return True
    for exp in expand_braces(clean):
        rx = _glob_re(exp)
        prefix = exp + '/' if not any(ch in exp for ch in '*?[]') else None
        if any(rx.match(rel) or (prefix and rel.startswith(prefix)) for rel in rels):
            return True
        if root:
            # Also check directories pruned by scan.SKIP_DIRS (e.g. repo `build/` scripts in vscode)
            static_parts = []
            for part in exp.split('/'):
                if any(ch in part for ch in '*?[]'):
                    break
                static_parts.append(part)
            if static_parts:
                cand = os.path.join(root, *static_parts)
                if os.path.isfile(cand) and (rx.match('/'.join(static_parts)) or prefix):
                    return True
                if os.path.isdir(cand):
                    base_prefix = '/'.join(static_parts)
                    if prefix and any(os.scandir(cand)):
                        return True
                    for d, _, names in os.walk(cand):
                        rel_dir = os.path.relpath(d, root).replace(os.sep, '/')
                        for n in names:
                            rpath = (n if rel_dir == '.' else rel_dir + '/' + n)
                            if rx.match(rpath):
                                return True
    return False


def _plain_lines(text):
    """Yield (line_no, raw) outside YAML frontmatter and fenced code blocks."""
    in_front = False
    fence = None
    for i, raw in enumerate(text.split('\n'), 1):
        s = raw.strip()
        if i == 1 and s == '---':
            in_front = True
            continue
        if in_front:
            if s == '---':
                in_front = False
            continue
        m = FENCE.match(raw)
        if m and (fence is None or fence == m.group(1)):
            fence = None if fence else m.group(1)
            continue
        if fence:
            continue
        yield i, raw


def _claude_effective_dir(rel):
    rel_p = rel.replace('\\', '/')
    if rel_p == '.claude/CLAUDE.md':
        return ''
    name = os.path.basename(rel_p)
    if name in ('CLAUDE.md', 'CLAUDE.local.md'):
        d = os.path.dirname(rel_p)
        return '' if d in ('', '.') else d
    return None


def _is_ancestor_dir(anc, target):
    if anc == '':
        return True
    return target == anc or target.startswith(anc + '/')


def _extract_imports(text):
    for ln, raw in _plain_lines(text):
        cleaned = re.sub(r'`[^`]*`', '', raw)
        for m in IMPORT_RX.finditer(cleaned):
            ref = m.group(1).rstrip('.,;:)')
            if '/' in ref or '.' in ref:
                yield ln, ref


def _github_slug(heading_text):
    s = re.sub(r'!\[[^\]]*\]\([^)]*\)', '', heading_text)
    s = re.sub(r'\[([^\]]+)\]\([^)]*\)', r'\1', s)
    s = re.sub(r'<[^>]+>', '', s)
    s = s.replace('`', '').replace('*', '').strip().lower()
    # Keep letters (L), marks (M), numbers (N), spaces, hyphens, and underscores
    kept = []
    for ch in s:
        if ch in (' ', '-', '_'):
            kept.append(ch)
        else:
            cat = unicodedata.category(ch)
            if cat and cat[0] in ('L', 'M', 'N'):
                kept.append(ch)
    return ''.join(kept).replace(' ', '-')


def _extract_anchors(text):
    """Return (anchor_set, collapsed_map, heading_slugs) for a markdown file."""
    anchors = set()
    collapsed = {}
    headings = []
    counts = defaultdict(int)
    for _, raw in _plain_lines(text):
        for hm in HTML_ID_RX.finditer(raw):
            hid = (hm.group(1) or hm.group(2) or '').strip().lower()
            if hid:
                anchors.add(hid)
                collapsed[re.sub(r'-{2,}', '-', hid).strip('-')] = hid
        m = HEADING_RX.match(raw)
        if not m:
            continue
        base = _github_slug(m.group(2))
        if not base:
            continue
        c = counts[base]
        counts[base] += 1
        slug = base if c == 0 else f'{base}-{c}'
        anchors.add(slug)
        headings.append(slug)
        norm_c = re.sub(r'-{2,}', '-', slug).strip('-')
        collapsed.setdefault(norm_c, slug)
    return anchors, collapsed, headings


def _closest_anchor(target_slug, headings):
    if not headings:
        return None
    t_words = set(w for w in target_slug.split('-') if w)
    best, best_score = None, 0.0
    for h in headings:
        if target_slug in h or h in target_slug:
            score = min(len(target_slug), len(h)) / max(len(target_slug), len(h), 1) + 0.5
        elif t_words:
            h_words = set(w for w in h.split('-') if w)
            union = t_words | h_words
            score = len(t_words & h_words) / len(union) if union else 0.0
        else:
            score = 0.0
        if score > best_score:
            best_score = score
            best = h
    return best if best_score >= 0.35 else None


DEFAULT_THRESHOLDS = {
    'memory_lines': 200,
    'memory_bytes': 25600,
    'agents_bytes': 32768,
    'windsurfrules_chars': 12000,
    'auto_lines': 200,
    'skill_desc_chars': 1536,
    'skill_total_chars': 15000,
    'import_max_depth': 4,
    'emphasis_min_units': 8,
    'emphasis_min_shouts': 5,
    'emphasis_ratio': 0.30,
    'entry_router_lines': 60,
    'entry_router_targets': 3,
    'thin_pointer_lines': 6,
}


def resolve_thresholds(overrides=None):
    """Merge user threshold overrides into DEFAULT_THRESHOLDS safely."""
    out = dict(DEFAULT_THRESHOLDS)
    if isinstance(overrides, dict):
        for k, v in overrides.items():
            if k in out and isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0:
                out[k] = float(v) if isinstance(out[k], float) else int(v)
    return out


def analyze(files, rels_by_root, records, roots, multi=False, thresholds=None):
    """Detect silent maze-causing harness bottlenecks across discovered files."""
    th = resolve_thresholds(thresholds)
    findings = []
    recs_by_file = defaultdict(list)
    for r in records:
        recs_by_file[r['file']].append(r)

    # Parse frontmatter once per non-external file
    fm_cache = {}
    for f in files:
        if f.get('origin') == 'external':
            continue
        fm_cache[f['label']] = parse_frontmatter(f['text'])

    # Map file path -> file dict for quick lookups
    by_norm_path = {}
    for f in files:
        if f.get('origin') == 'external':
            continue
        by_norm_path[os.path.normpath(f['path'])] = f

    THIN_POINTER_LINES = th['thin_pointer_lines']  # AGENTS.md that only sends the reader to CLAUDE.md

    def _vendored_dir(root, ad):
        """A folder (or one above it, below the root) that is its own project: addon, package or vendored code."""
        parts = ad.split('/')
        if any(p in ('addons', 'vendor', 'vendored', 'third_party', 'third-party', 'external', 'node_modules') for p in parts[:-1]):
            return True
        for i in range(len(parts), 0, -1):
            d = os.path.join(root, *parts[:i])
            for marker in ('plugin.cfg', 'package.json', 'pyproject.toml', 'Cargo.toml', 'go.mod', 'LICENSE', 'LICENSE.md', 'LICENSE.txt'):
                if os.path.isfile(os.path.join(d, marker)):
                    return True
        return False

    # ---- 1. shadowed_entry (CLAUDE.md shadows AGENTS.md; prose mention without @) ----
    # Pre-collect resolved @import targets from CLAUDE* / .claude/ files
    claude_import_targets = defaultdict(set)  # root -> set of resolved AGENTS.md rel paths
    claude_files_with_at = set()
    for f in files:
        if f.get('origin') == 'external' or not f.get('root'):
            continue
        rel = f['rel'].replace('\\', '/')
        if not re.search(r'(^|/)(CLAUDE(\.local)?\.md)$|^\.claude/', rel):
            continue
        root = f['root']
        for _, ref in _extract_imports(f['text']):
            if os.path.basename(ref) == 'AGENTS.md':
                claude_files_with_at.add(f['label'])
            target = os.path.normpath(os.path.join(os.path.dirname(f['path']), os.path.expanduser(ref)))
            t_rel = os.path.relpath(target, root).replace(os.sep, '/')
            if os.path.isfile(target) and not t_rel.startswith('../'):
                claude_import_targets[root].add(t_rel)

    for root in roots:
        root_files = [f for f in files if f.get('origin') != 'external' and f.get('root') == root]
        claude_dirs = []
        agents_by_dir = {}
        for f in root_files:
            rel = f['rel'].replace('\\', '/')
            cd = _claude_effective_dir(rel)
            if cd is not None:
                claude_dirs.append((cd, f))
            if os.path.basename(rel) == 'AGENTS.md':
                ad = os.path.dirname(rel)
                ad = '' if ad in ('', '.') else ad
                agents_by_dir[ad] = f

        for ad, af in agents_by_dir.items():
            arel = af['rel'].replace('\\', '/')
            if arel in claude_import_targets[root] or af.get('imported_by'):
                continue
            if not recs_by_file.get(af['label']):
                continue
            if ad and _vendored_dir(root, ad):
                continue  # another project's own entry (a vendored addon or package), not this harness's
            shadowers = [cf['rel'].replace('\\', '/') for cd, cf in claude_dirs if _is_ancestor_dir(cd, ad)]
            if shadowers:
                sh = shadowers[0]
                is_local = os.path.basename(sh) == 'CLAUDE.local.md'
                points_back = re.search(r'\bCLAUDE\.md\b', af['text']) is not None
                content = len([1 for _ln, raw in _plain_lines(af['text']) if raw.strip()])
                if points_back and content <= THIN_POINTER_LINES:
                    continue  # a thin pointer to CLAUDE.md: one source already, nothing left to drift
                findings.append(dict(
                    kind='shadowed_entry',
                    severity='low' if points_back and content <= 40 else 'medium' if points_back else 'high',
                    file=af['label'],
                    line=1,
                    title='AGENTS.md shadowed by ' + os.path.basename(sh),
                    detail=(
                        f"Claude Code skips `{arel}` because `{sh}` exists at or above it and does not `@import` it"
                        + (" (local machine only — teammates still load AGENTS.md)." if is_local else
                           ". Codex/Cursor read AGENTS.md while Claude Code ignores it.")
                        + (f" It already sends its reader to CLAUDE.md, so only lines it adds on its own ({content}) are at risk."
                           if points_back else '')
                    ),
                    fix=f"Import `@{'AGENTS.md' if ad == '' else arel}` from `{sh}`, or consolidate into one canonical source.",
                ))

        # Check short CLAUDE.md files mentioning AGENTS.md without @AGENTS.md
        for cd, cf in claude_dirs:
            if cf['label'] in claude_files_with_at:
                continue
            if os.path.basename(cf['rel']) == 'CLAUDE.local.md':
                continue
            if len(cf['text'].splitlines()) > 40:
                continue
            if cd not in agents_by_dir:
                continue
            for ln, raw in _plain_lines(cf['text']):
                if re.search(r'(?<!@)\bAGENTS\.md\b', raw) and len(set(re.findall(r'[\w.\-]+\.md\b', raw))) < 2:
                    findings.append(dict(
                        kind='shadowed_entry',
                        severity='medium',
                        file=cf['label'],
                        line=ln,
                        title='Prose reference to AGENTS.md without `@`',
                        detail=f"`{cf['rel']}` names `AGENTS.md` in prose rather than `@AGENTS.md`, so Claude Code does not expand it automatically.",
                        fix='Replace the prose mention with `@AGENTS.md` on its own line (outside backticks).',
                    ))
                    break

    # ---- 2. misscoped_rule & 3. dead_glob ----
    for f in files:
        if f.get('origin') == 'external' or not f.get('root'):
            continue
        rel = f['rel'].replace('\\', '/')
        fm, fm_lines = fm_cache.get(f['label'], ({}, {}))
        rels = rels_by_root.get(f['root'], set())

        if rel.startswith('.claude/rules/') and rel.endswith('.md'):
            bad_keys = [k for k in ('globs', 'applyTo', 'alwaysApply') if k in fm]
            if bad_keys and 'paths' not in fm:
                bk = bad_keys[0]
                findings.append(dict(
                    kind='misscoped_rule',
                    severity='high',
                    file=f['label'],
                    line=fm_lines.get(bk, 1),
                    title=f'Wrong scope key `{bk}:` in .claude/rules/',
                    detail=f"Claude Code only reads `paths:` in `.claude/rules/*.md`. `{bk}:` is ignored, so this file loads into `auto` on every turn.",
                    fix=f"Rename `{bk}:` to `paths:` (using YAML list syntax) or move the rule to `CLAUDE.md` if it is truly global.",
                ))
        elif rel.startswith('.cursor/rules/') and rel.endswith('.md'):
            findings.append(dict(
                kind='misscoped_rule',
                severity='high',
                file=f['label'],
                line=1,
                title='Plain `.md` file inside `.cursor/rules/`',
                detail='Cursor expects `.mdc` files under `.cursor/rules/`; plain `.md` files are silently ignored.',
                fix='Rename the file extension from `.md` to `.mdc` and set `globs:` or `alwaysApply:` frontmatter.',
            ))

        # dead_glob check
        pats = []
        scope_line = 1
        if rel.startswith('.claude/rules/') and rel.endswith('.md') and fm.get('paths'):
            pats = _normalize_scope_patterns(fm['paths'])
            scope_line = fm_lines.get('paths', 1)
        elif rel.startswith('.cursor/rules/') and rel.endswith('.mdc') and fm.get('globs'):
            if str(fm.get('alwaysApply', '')).lower() != 'true':
                pats = _normalize_scope_patterns(fm['globs'])
                scope_line = fm_lines.get('globs', 1)
        elif rel.startswith('.github/instructions/') and rel.endswith('.instructions.md') and fm.get('applyTo'):
            pats = _normalize_scope_patterns(fm['applyTo'])
            scope_line = fm_lines.get('applyTo', 1)
            if any(p in ('**', '**/*', '*', '**/**') for p in pats):
                pats = []

        pos_pats = [p for p in pats if not p.startswith('!')]
        if pos_pats and rels and not any(_pattern_matches_any(p, rels, f['root']) for p in pos_pats):
            findings.append(dict(
                kind='dead_glob',
                severity='medium',
                file=f['label'],
                line=scope_line,
                title='Scoped rule matches zero files',
                detail=f"Scope pattern `{', '.join(pos_pats[:3])}` matched 0 files in the repository, so this rule never loads.",
                fix='Update the glob to match live repository paths, or delete the obsolete rule file.',
            ))

    # ---- 4. budget_overflow (auto layer & MEMORY.md) ----
    for f in files:
        if f.get('origin') == 'external':
            continue
        rel = f['rel'].replace('\\', '/')
        base = os.path.basename(rel)
        text = f['text']
        n_lines = len(text.splitlines())
        n_bytes = len(text.encode('utf-8'))
        n_chars = len(text)

        if base == 'MEMORY.md':
            mem_l, mem_b = th['memory_lines'], th['memory_bytes']
            if n_lines > mem_l or n_bytes > mem_b:
                findings.append(dict(
                    kind='budget_overflow',
                    severity='high',
                    file=f['label'],
                    line=(mem_l + 1) if n_lines > mem_l else 1,
                    title=f'MEMORY.md exceeds {mem_l}-line / {round(mem_b / 1024)} KB load fold',
                    detail=f"`MEMORY.md` has {n_lines} lines ({n_bytes / 1024:.1f} KB). Claude Code stops loading after line {mem_l} or {round(mem_b / 1024)} KB; content below is silently dropped.",
                    fix=f'Prune stale memories or split details into linked topic files so the index stays under {mem_l} lines and {round(mem_b / 1024)} KB.',
                ))
        elif f['layer'] == 'auto':
            ag_b, ws_c, auto_l = th['agents_bytes'], th['windsurfrules_chars'], th['auto_lines']
            if base == 'AGENTS.md' and n_bytes > ag_b:
                findings.append(dict(
                    kind='budget_overflow',
                    severity='high',
                    file=f['label'],
                    line=1,
                    title=f'AGENTS.md exceeds {round(ag_b / 1024)} KB limit',
                    detail=f"`AGENTS.md` is {n_bytes / 1024:.1f} KB ({n_lines} lines), exceeding Codex's {round(ag_b / 1024)} KB truncation ceiling.",
                    fix=f'Move reference tables and workflow playbooks to `docs/` or `SKILL.md` so the always-on entrypoint stays under {round(ag_b / 1024)} KB.',
                ))
            elif base == '.windsurfrules' and n_chars > ws_c:
                findings.append(dict(
                    kind='budget_overflow',
                    severity='high',
                    file=f['label'],
                    line=1,
                    title=f'.windsurfrules exceeds {ws_c:,}-char limit',
                    detail=f"`.windsurfrules` is {n_chars:,} chars ({n_lines} lines), past Windsurf's {ws_c:,}-character budget.",
                    fix='Trim global prose or move path-specific details into scoped rules.',
                ))
            elif n_lines > auto_l:
                findings.append(dict(
                    kind='budget_overflow',
                    severity='medium',
                    file=f['label'],
                    line=auto_l + 1,
                    title=f'Always-on file exceeds {auto_l} lines ({n_lines} lines)',
                    detail=f"`{rel}` loads on every turn (`auto` layer) with {n_lines} lines ({n_bytes / 1024:.1f} KB), above Anthropic's {auto_l}-line adherence guideline.",
                    fix='Split path-specific conventions into `.claude/rules/` (`paths:`) and move rarely needed checklists to skills or `read` docs.',
                ))

    # ---- 5. skill_budget (per-skill trigger description + total ~15k listing budget) ----
    skill_totals = defaultdict(int)  # root -> total chars
    skill_counts = defaultdict(int)
    skill_first = {}
    for f in files:
        if f.get('origin') == 'external' or not f.get('root'):
            continue
        rel = f['rel'].replace('\\', '/')
        if os.path.basename(rel).lower() != 'skill.md':
            continue
        root = f['root']
        fm, fm_lines = fm_cache.get(f['label'], ({}, {}))
        desc = fm.get('description', '')
        when = fm.get('when_to_use', '')
        if isinstance(desc, list):
            desc = ' '.join(str(x) for x in desc)
        if isinstance(when, list):
            when = ' '.join(str(x) for x in when)
        desc = str(desc).strip()
        when = str(when).strip()
        combined = ' '.join(x for x in (desc, when) if x)
        skill_totals[root] += len(combined)
        skill_counts[root] += 1
        skill_first.setdefault(root, f['label'])

        if not desc:
            findings.append(dict(
                kind='skill_budget',
                severity='high',
                file=f['label'],
                line=1,
                title='Skill missing frontmatter `description:`',
                detail=f"`{rel}` has no `description:` in YAML frontmatter, so the agent has no trigger summary to discover when to load it.",
                fix='Add YAML frontmatter with `name:` and a concise trigger-oriented `description:`.',
            ))
        elif len(combined) > th['skill_desc_chars']:
            sk_c = th['skill_desc_chars']
            findings.append(dict(
                kind='skill_budget',
                severity='medium',
                file=f['label'],
                line=fm_lines.get('description', 1),
                title=f'Skill description exceeds {sk_c:,}-char truncation ({len(combined):,} chars)',
                detail=f"`description` + `when_to_use` in `{rel}` is {len(combined):,} characters; listings truncate past {sk_c:,} characters.",
                fix=f'Move usage examples and edge cases into the `SKILL.md` body and keep frontmatter under {sk_c:,} characters.',
            ))

    sk_tot_c = th['skill_total_chars']
    for root, tot_chars in skill_totals.items():
        if tot_chars > sk_tot_c:
            findings.append(dict(
                kind='skill_budget',
                severity='high',
                file=skill_first[root],
                line=1,
                title=f'Skill listing budget overflow ({tot_chars:,} chars across {skill_counts[root]} skills)',
                detail=f"Combined skill `description` metadata totals {tot_chars:,} chars, exceeding the ~{sk_tot_c:,}-character system-prompt skill budget where trailing skills become invisible.",
                fix=f'Shorten skill `description:` fields or disable/merge overlapping skills so the catalog fits below {sk_tot_c:,} characters.',
            ))

    # ---- 6. import_depth & import_cycle (@import graph) ----
    for root in roots:
        entries = [f for f in files if f.get('origin') != 'external' and f.get('root') == root
                   and re.search(r'(^|/)(CLAUDE(\.local)?\.md)$|^\.claude/', f['rel'].replace('\\', '/'))]
        adj = {}

        def edges_of(fpath):
            np = os.path.normpath(fpath)
            if np in adj:
                return adj[np]
            text = by_norm_path[np]['text'] if np in by_norm_path else open(np, encoding='utf-8-sig', errors='replace').read().replace('\r\n', '\n')
            out = []
            for ln, ref in _extract_imports(text):
                target = os.path.normpath(os.path.join(os.path.dirname(np), os.path.expanduser(ref)))
                rel_t = os.path.relpath(target, root).replace(os.sep, '/')
                if os.path.isfile(target) and not rel_t.startswith('../') and IMPORT_EXT.search(target):
                    out.append((ln, target, rel_t))
            adj[np] = out
            return out

        # BFS shortest depth from root CLAUDE entries
        min_depth = {}
        parent_edge = {}
        q = deque()
        for ef in entries:
            np = os.path.normpath(ef['path'])
            min_depth[np] = 0
            q.append(np)
        while q:
            cur = q.popleft()
            d = min_depth[cur]
            if d >= 8:
                continue
            for ln, tgt, tgt_rel in edges_of(cur):
                if tgt not in min_depth:
                    min_depth[tgt] = d + 1
                    parent_edge[tgt] = (cur, ln, tgt_rel)
                    q.append(tgt)

        prefix = (os.path.basename(root) + '/') if multi else ''
        max_depth = th['import_max_depth']
        for tgt, d in sorted(min_depth.items(), key=lambda kv: kv[1]):
            if d > max_depth and tgt in parent_edge:
                par, ln, tgt_rel = parent_edge[tgt]
                par_rel = os.path.relpath(par, root).replace(os.sep, '/')
                findings.append(dict(
                    kind='import_depth',
                    severity='high',
                    file=prefix + par_rel,
                    line=ln,
                    title=f'@import depth reaches {d} hops (limit {max_depth})',
                    detail=f"`@{tgt_rel}` sits {d} `@import` hops from a root `CLAUDE.md` entry; Claude Code stops expanding `@imports` past depth {max_depth}.",
                    fix='Flatten the import chain by referencing deep files directly from `CLAUDE.md` or converting them to on-demand skills.',
                ))

        # DFS cycle detection
        seen_cycles = set()
        visiting = set()
        visited = set()

        def dfs(node, stack):
            visiting.add(node)
            for ln, tgt, tgt_rel in edges_of(node):
                if tgt in visiting:
                    idx = next((i for i, (n_p, _) in enumerate(stack) if n_p == tgt), 0)
                    cyc_nodes = [os.path.relpath(n_p, root).replace(os.sep, '/') for n_p, _ in stack[idx:]] + [tgt_rel]
                    canon = tuple(sorted(set(cyc_nodes)))
                    if canon not in seen_cycles:
                        seen_cycles.add(canon)
                        src_rel = os.path.relpath(node, root).replace(os.sep, '/')
                        findings.append(dict(
                            kind='import_cycle',
                            severity='high',
                            file=prefix + src_rel,
                            line=ln,
                            title='Circular `@import` chain',
                            detail='`@import` cycle detected: ' + ' -> '.join(f'`{x}`' for x in cyc_nodes),
                            fix='Remove the back-edge import so instruction expansion forms a DAG.',
                        ))
                elif tgt not in visited and len(stack) < 8:
                    dfs(tgt, stack + [(tgt, ln)])
            visiting.remove(node)
            visited.add(node)

        for ef in entries:
            np = os.path.normpath(ef['path'])
            if np not in visited:
                dfs(np, [(np, 1)])

    # ---- 7. broken_anchor ([text](doc.md#missing-heading) or [text](#missing)) ----
    anchor_cache = {}

    def anchors_for(fpath):
        np = os.path.normpath(fpath)
        if np not in anchor_cache:
            txt = by_norm_path[np]['text'] if np in by_norm_path else open(np, encoding='utf-8-sig', errors='replace').read().replace('\r\n', '\n')
            anchor_cache[np] = _extract_anchors(txt)
        return anchor_cache[np]

    seen_broken = set()
    for f in files:
        if f.get('origin') == 'external' or not f.get('root'):
            continue
        root = f['root']
        fdir = os.path.dirname(f['path'])
        for ln, raw in _plain_lines(f['text']):
            cleaned = re.sub(r'`[^`]*`', '', raw)
            pairs = []
            for m in MD_LINK_ANCHOR_RX.finditer(cleaned):
                pairs.append((m.group(1), m.group(2)))
            for m in SAME_FILE_ANCHOR_RX.finditer(cleaned):
                pairs.append(('', m.group(1)))
            for target_ref, raw_anchor in pairs:
                if target_ref and (re.match(r'[a-z]+:', target_ref, re.I) or re.search(r'[*<>{}$]|\.\.\.', target_ref)):
                    continue
                if target_ref and not MD_DOC_EXT.search(target_ref):
                    continue
                anc = urllib.parse.unquote(raw_anchor).strip().lower()
                if not anc or LINE_ANCHOR_RX.match(anc):
                    continue
                if not target_ref:
                    tgt_path = f['path']
                    tgt_label = f['rel'].replace('\\', '/')
                else:
                    cand = os.path.normpath(os.path.join(root if target_ref.startswith('/') else fdir, target_ref.lstrip('/')))
                    rel_t = os.path.relpath(cand, root).replace(os.sep, '/')
                    if rel_t.startswith('../') or not os.path.isfile(cand):
                        continue  # missing file itself is already reported under dead_links
                    tgt_path = cand
                    tgt_label = rel_t

                anchors, collapsed, headings = anchors_for(tgt_path)
                anc_norm = re.sub(r'-{2,}', '-', anc).strip('-')
                if anc in anchors or anc_norm in collapsed:
                    continue
                key = (f['label'], ln, tgt_label, anc)
                if key in seen_broken:
                    continue
                seen_broken.add(key)
                hint = _closest_anchor(anc, headings)
                findings.append(dict(
                    kind='broken_anchor',
                    severity='medium',
                    file=f['label'],
                    line=ln,
                    title=f'Broken section anchor `#{anc}`',
                    detail=f"Heading `#{anc}` was not found in `{tgt_label}`" + (f" (closest: `#{hint}`)." if hint else '.'),
                    fix=(f"Update the anchor to `#{hint}`." if hint else f"Point the link at an existing heading in `{tgt_label}` or drop `#`."),
                ))

    # ---- 8. emphasis_wall (shouty directive saturation in auto/skill files) ----
    for f in files:
        if f.get('origin') == 'external' or f['layer'] not in ('auto', 'skill'):
            continue
        rs = recs_by_file.get(f['label'], [])
        if len(rs) < th['emphasis_min_units']:
            continue
        shouts = [r for r in rs if SHOUT_EN_RX.search(r['text']) or SHOUT_KO_RX.search(r['text'])]
        pct = round(100 * len(shouts) / len(rs))
        if len(shouts) >= th['emphasis_min_shouts'] and len(shouts) / len(rs) >= th['emphasis_ratio']:
            findings.append(dict(
                kind='emphasis_wall',
                severity='low',
                file=f['label'],
                line=shouts[0]['line'],
                title=f'Emphasis saturation ({len(shouts)}/{len(rs)} units, {pct}%)',
                detail=f"{pct}% of rule units in `{f['rel']}` use ALL-CAPS/strong emphasis words (`CRITICAL`, `NEVER`, `MUST`, etc.), flattening priority signals.",
                fix='Reserve `CRITICAL`/`MUST` for genuine invariants and convert repeatable bans into hooks or linters.',
            ))

    # ---- 9. back_reference (two harness files point at each other; ICM pattern 3) ----
    by_label = {f['label']: f for f in files if f.get('origin') != 'external'}

    def resolve_scanned(src, ref):
        ref = ref.split('#', 1)[0]
        if not ref:
            return None
        if os.path.isabs(ref) and len(ref) > 1 and not ref.startswith('//'):
            ref = ref.lstrip('/')
        cands = [os.path.normpath(os.path.join(os.path.dirname(src['path']), ref))]
        cands += [os.path.normpath(os.path.join(r, ref)) for r in roots]
        for c in cands:
            if c in by_norm_path and by_norm_path[c] is not src:
                return by_norm_path[c]
        return None

    first_link = {}  # (src_label, dst_label) -> first line
    for r in records:
        src = by_label.get(r['file'])
        if not src:
            continue
        in_table = r.get('text', '').lstrip().startswith('|')
        for l in r.get('links', []):
            if not l.get('ok'):
                continue
            # A bare entry-file name in a table cell or inline backtick prose (`CLAUDE.md`, `AGENTS.md`) usually
            # names a kind of file or another repo's copy rather than linking back to this root entry.
            if (in_table or l.get('source') == 'backtick') and '/' not in l['ref'] and l['ref'] in ('CLAUDE.md', 'AGENTS.md', 'GEMINI.md', 'README.md'):
                continue
            dst = resolve_scanned(src, l['ref'])
            if dst is None:
                continue
            key = (src['label'], dst['label'])
            if key not in first_link or r['line'] < first_link[key]:
                first_link[key] = r['line']
    LAYER_RANK = {'auto': 0, 'path': 1, 'skill': 2, 'read': 3, 'memory': 3}

    def parent_child(fa, fb):
        """True when the pair sits on two levels of one hierarchy: different load layers,
        or a SKILL.md and a file inside that skill's folder. Same-level siblings that
        cross-link are a "see also" web, not a back-pointer, and are left alone."""
        if LAYER_RANK.get(fa['layer'], 3) != LAYER_RANK.get(fb['layer'], 3):
            return True
        for p, c in ((fa, fb), (fb, fa)):
            if os.path.basename(p['path']) == 'SKILL.md' and \
                    os.path.normpath(c['path']).startswith(os.path.dirname(os.path.normpath(p['path'])) + os.sep):
                return True
        return False

    seen_pairs = set()
    for (a, b), ln in sorted(first_link.items()):
        if (b, a) not in first_link or (b, a) in seen_pairs:
            continue
        if not parent_child(by_label[a], by_label[b]):
            continue
        seen_pairs.add((a, b))
        back = first_link[(b, a)]
        findings.append(dict(
            kind='back_reference',
            severity='low',
            file=a,
            line=ln,
            title=f'Two-way reference with {b}',
            detail=(f"`{a}` links to `{b}` (line {ln}) and `{b}` links back (line {back}). "
                    "References that run both ways make every move or rename an edit in two places, and an agent "
                    "can bounce between the pair instead of going deeper (ICM pattern 3: one-way references)."),
            fix=(f"Keep the link that goes from the general file to the specific one and drop the back-pointer, "
                 f"or move what both need into a third file they each point to."),
        ))

    # ---- 10. entry_router (root entry carries body instead of routing; ICM pattern 6) ----
    ENTRY_NAMES = {'CLAUDE.md', 'AGENTS.md', '.claude/CLAUDE.md'}
    er_lines, er_targets = th['entry_router_lines'], th['entry_router_targets']
    for f in files:
        if f.get('origin') == 'external' or f['layer'] != 'auto':
            continue
        rel = (f['rel'] or '').replace('\\', '/')
        if rel not in ENTRY_NAMES:
            continue
        content = sum(1 for _, raw in _plain_lines(f['text']) if raw.strip())
        targets = {dst for (src, dst) in first_link if src == f['label']}
        if content > er_lines and len(targets) >= er_targets:
            findings.append(dict(
                kind='entry_router',
                severity='low',
                file=f['label'],
                line=er_lines + 1,
                title=f'Entry file routes and also carries body ({content} content lines)',
                detail=(f"`{rel}` already routes to {len(targets)} other harness files but still holds {content} "
                        f"content lines, past the ~{er_lines}-line routing budget. Everything here loads for every task, "
                        "including the parts only one task needs (ICM pattern 6: the entry routes, the stage files hold the work)."),
                fix=("Move sections that only some tasks need into the files this entry already routes to and leave a one-line "
                     "pointer. Splitting adds reads, so check the walk test on the map afterwards."),
            ))

    # ---- 11. mcp_config & 12. unsafe_permission (.mcp.json, .claude/settings*.json, .gemini/settings.json) ----
    SETTINGS_REL_PATHS = ('.mcp.json', '.claude/settings.json', '.claude/settings.local.json', '.gemini/settings.json')
    for root in roots:
        rname = os.path.basename(os.path.abspath(root))
        prefix = (rname + '/') if multi else ''
        for rel_cfg in SETTINGS_REL_PATHS:
            cfg_abs = os.path.join(root, *rel_cfg.split('/'))
            if not os.path.isfile(cfg_abs):
                continue
            cfg_label = prefix + rel_cfg
            try:
                with open(cfg_abs, encoding='utf-8-sig', errors='replace') as fh:
                    raw_cfg = fh.read()
                data = json.loads(raw_cfg)
            except (OSError, ValueError) as exc:
                findings.append(dict(
                    kind='mcp_config',
                    severity='high',
                    file=cfg_label,
                    line=1,
                    title=f'Invalid JSON in `{rel_cfg}`',
                    detail=f"`{rel_cfg}` could not be parsed ({exc}), so MCP servers, hooks, or permissions here are silently ignored.",
                    fix=f"Fix the JSON syntax in `{rel_cfg}`.",
                ))
                continue
            if not isinstance(data, dict):
                continue

            servers = data.get('mcpServers')
            if isinstance(servers, dict):
                for sname, scfg in sorted(servers.items()):
                    if not isinstance(scfg, dict):
                        continue
                    cmd = scfg.get('command')
                    url = scfg.get('url') or scfg.get('serverUrl') or scfg.get('httpUrl')
                    if not cmd and not url:
                        findings.append(dict(
                            kind='mcp_config',
                            severity='high',
                            file=cfg_label,
                            line=1,
                            title=f'MCP server `{sname}` missing command or url',
                            detail=f"MCP entry `{sname}` in `{rel_cfg}` defines neither `command` nor `url`/`serverUrl`, so it can never start.",
                            fix=f"Add a valid `command` (stdio) or `url` (HTTP/SSE) to `{sname}`, or remove the stale entry.",
                        ))
                    tokens_to_check = []
                    if isinstance(cmd, str):
                        tokens_to_check.append(cmd.strip())
                    if isinstance(scfg.get('args'), list):
                        tokens_to_check.extend(str(a).strip() for a in scfg['args'] if isinstance(a, str))
                    for tok in tokens_to_check:
                        if not tok or '$' in tok or '{' in tok:
                            continue
                        if LOCAL_SCRIPT_RX.match(tok):
                            cand = os.path.normpath(os.path.join(root, tok.lstrip('./')))
                            if not os.path.exists(cand):
                                findings.append(dict(
                                    kind='mcp_config',
                                    severity='medium',
                                    file=cfg_label,
                                    line=1,
                                    title=f'MCP server `{sname}` points to missing local script `{tok}`',
                                    detail=f"MCP server `{sname}` in `{rel_cfg}` references local script `{tok}`, which does not exist in the repository.",
                                    fix=f"Restore `{tok}` or update the path in `{rel_cfg}`.",
                                ))
                    env_map = scfg.get('env')
                    if isinstance(env_map, dict):
                        for ek, ev in sorted(env_map.items()):
                            if isinstance(ev, str) and SECRET_VAL_RX.match(ev.strip()):
                                findings.append(dict(
                                    kind='mcp_config',
                                    severity='high',
                                    file=cfg_label,
                                    line=1,
                                    title=f'Hardcoded secret in MCP server `{sname}` env `{ek}`',
                                    detail=f"`{rel_cfg}` stores a literal credential token under `mcpServers.{sname}.env.{ek}` instead of a variable reference.",
                                    fix=f"Replace the literal token with an environment placeholder (e.g. `${{{ek}}}`) and rotate the exposed credential.",
                                ))

            if rel_cfg == '.claude/settings.json':
                perms = data.get('permissions')
                if isinstance(perms, dict):
                    if perms.get('defaultMode') == 'bypassPermissions':
                        findings.append(dict(
                            kind='unsafe_permission',
                            severity='high',
                            file=cfg_label,
                            line=1,
                            title='Committed `.claude/settings.json` sets `bypassPermissions`',
                            detail='Shared `.claude/settings.json` sets `permissions.defaultMode` to `bypassPermissions`, disabling interactive safety prompts for every session.',
                            fix='Remove `bypassPermissions` from committed settings or narrow `permissions.allow` to explicit safe commands.',
                        ))
                    allow = perms.get('allow')
                    if isinstance(allow, list):
                        for rule in allow:
                            if isinstance(rule, str) and DANGEROUS_PERM_RX.match(re.sub(r'\s+', ' ', rule.strip())):
                                findings.append(dict(
                                    kind='unsafe_permission',
                                    severity='high',
                                    file=cfg_label,
                                    line=1,
                                    title=f'Overly broad allow rule `{rule.strip()}`',
                                    detail=f"Shared `{rel_cfg}` pre-approves `{rule.strip()}`, bypassing confirmation for unrestricted or destructive shell commands.",
                                    fix='Scope `permissions.allow` to specific subcommands (e.g. `Bash(npm test *)`) instead of wildcards or destructive flags.',
                                ))

    # ---- 13. agent_definition (.claude/agents, .cursor/agents, .github/agents) ----
    agent_names_by_root = defaultdict(list)
    for f in files:
        if f.get('origin') == 'external' or not f.get('root'):
            continue
        rel = (f['rel'] or '').replace('\\', '/')
        if not AGENT_FILE_RX.match(rel):
            continue
        fm, kl = parse_frontmatter(f['text'])
        desc = fm.get('description', '')
        has_desc = bool(' '.join(desc).strip() if isinstance(desc, list) else str(desc).strip())
        if not has_desc:
            findings.append(dict(
                kind='agent_definition',
                severity='medium',
                file=f['label'],
                line=kl.get('description', 1),
                title=f'Subagent `{os.path.basename(rel)}` has no description',
                detail=f"`{rel}` is missing a non-empty `description:` in frontmatter, so the coordinator agent does not know when to delegate to it.",
                fix='Add a clear one-sentence `description:` stating when to invoke this subagent.',
            ))
        lines_all = f['text'].split('\n')
        body_start = 1
        if lines_all and lines_all[0].strip() == '---':
            for idx in range(1, len(lines_all)):
                if lines_all[idx].strip() == '---':
                    body_start = idx + 1
                    break
        body_lines = [ln for ln in lines_all[body_start:] if ln.strip() and not ln.strip().startswith('#')]
        if not body_lines:
            findings.append(dict(
                kind='agent_definition',
                severity='medium',
                file=f['label'],
                line=min(len(lines_all), body_start + 1),
                title=f'Subagent `{os.path.basename(rel)}` has an empty prompt body',
                detail=f"`{rel}` defines no instructions after its frontmatter.",
                fix='Add role instructions and completion criteria, or delete the unused subagent file.',
            ))
        aname = fm.get('name') or os.path.splitext(os.path.basename(rel))[0]
        if isinstance(aname, str) and aname.strip():
            agent_names_by_root[(f['root'], aname.strip().lower())].append((f['label'], kl.get('name', 1)))
    for (_, aname), locs in sorted(agent_names_by_root.items()):
        if len(locs) > 1:
            names_str = ', '.join(f"`{lb}`" for lb, _ in locs[:4])
            for lb, ln in locs[1:]:
                findings.append(dict(
                    kind='agent_definition',
                    severity='medium',
                    file=lb,
                    line=ln,
                    title=f'Duplicate subagent name `{aname}`',
                    detail=f"Multiple agent files declare the same name `{aname}` ({names_str}); one definition can shadow the other.",
                    fix='Give each subagent a unique `name` or remove the redundant definition.',
                ))

    findings.sort(key=lambda b: (SEV_ORDER.get(b['severity'], 9), b['file'], b['line'], b['kind']))
    return findings
