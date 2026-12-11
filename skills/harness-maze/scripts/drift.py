"""Where the harness and the code have drifted apart, in two ways a link check cannot see.

line_refs: a rule that names a line ("`app.py:120`", "around line 120", "120줄") keeps pointing
  at that number while the file moves under it. Each one is checked against the file: is the line
  still there, and (with git) how many commits changed the file after the rule's line was written.

attention: a pointer doc can exist, open, and describe code nobody works on any more. This compares
  where the work is (commits per code folder over the last N days) with where the harness points
  (rule units naming that folder or a file in it), so a busy folder the harness hardly mentions,
  and a quiet one it mentions all the time, stand out.

Both are measurements for the owner to read, not verdicts: a line ref in a decision record may be
meant as history, and a folder can be busy because it is generated.

Standard library only.
"""
import os, re, subprocess
from collections import defaultdict

CODE_EXT = {'py', 'js', 'mjs', 'cjs', 'jsx', 'ts', 'tsx', 'gd', 'gdshader', 'c', 'h', 'cc', 'cpp', 'hpp', 'cs',
            'rs', 'go', 'rb', 'java', 'kt', 'swift', 'php', 'lua', 'scala', 'sh', 'sql', 'vue', 'svelte', 'dart'}
_EXT = r'(?:' + '|'.join(sorted(CODE_EXT | {'md', 'json', 'yml', 'yaml', 'toml', 'txt', 'html', 'css'}, key=len,
                                reverse=True)) + r')'
_PATH = r'([A-Za-z0-9_.@/\-]+\.' + _EXT + r')(?![A-Za-z0-9])'
# `file.py:120` or file.py:120-140
LINE_COLON = re.compile(_PATH + r'`?:(\d+)(?:-\d+)?(?!\d)')
# `file.py` line 120 / (L120) / 120줄 / 120행 / 120번째 줄, with a few characters of glue between.
LINE_WORD = re.compile(_PATH + r'`?\)?[^\S\n]*[,(]?[^\S\n]*(?:(?:lines?|L)[^\S\n]*(\d+)|(\d+)[^\S\n]*(?:번째[^\S\n]*)?(?:줄|행))',
                       re.I)


def _git(root, *args, timeout=30):
    try:
        r = subprocess.run(['git', '-C', root, *args], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout)
        return r.stdout if r.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def _is_repo(root):
    return _git(root, 'rev-parse', '--is-inside-work-tree') is not None


def _resolve(ref, file_path, roots, rels_by_root):
    """Absolute path and root of the file a ref names, or (None, None). A bare name must be unique."""
    for base in [os.path.dirname(file_path)] + list(roots):
        p = os.path.normpath(os.path.join(base, ref.lstrip('/')))
        if os.path.isfile(p):
            for r in roots:
                if not os.path.relpath(p, r).startswith('..'):
                    return p, r
            return p, None
    tail = os.path.normpath(ref).replace(os.sep, '/').lstrip('./')
    hits = [(r, rel) for r in roots for rel in rels_by_root.get(r, ()) if rel == tail or rel.endswith('/' + tail)]
    if len(hits) == 1:
        r, rel = hits[0]
        return os.path.join(r, *rel.split('/')), r
    return None, None


def find_line_refs(text):
    """(path, line) pairs a unit names, in order, without repeats."""
    out = []
    for m in LINE_COLON.finditer(text):
        out.append((m.group(1), int(m.group(2))))
    for m in LINE_WORD.finditer(text):
        out.append((m.group(1), int(m.group(2) or m.group(3))))
    seen, uniq = set(), []
    for x in out:
        if x not in seen and x[1] > 0:
            seen.add(x)
            uniq.append(x)
    return uniq


def line_refs(recs, files_by_label, roots, rels_by_root, dates='git'):
    """Check every line a rule names. files_by_label maps an audit file label to its path and root."""
    out, blame_cache, since_cache, len_cache = [], {}, {}, {}
    repo = {r: dates == 'git' and _is_repo(r) for r in roots}
    for rec in recs:
        f = files_by_label.get(rec['file'])
        if not f or not f.get('path'):
            continue
        for ref, ln in find_line_refs(rec['text']):
            target, troot = _resolve(ref, f['path'], roots, rels_by_root)
            if target is None:
                continue  # a missing file is the link check's business
            if target not in len_cache:
                try:
                    with open(target, encoding='utf-8', errors='replace') as fh:
                        len_cache[target] = sum(1 for _ in fh)
                except OSError:
                    continue
            row = dict(file=rec['file'], line=rec['line'], ref=ref, target_line=ln, target_lines=len_cache[target])
            if ln > len_cache[target]:
                row['problem'] = f'past the end ({len_cache[target]} lines)'
            froot = f.get('root')
            if repo.get(froot) and repo.get(troot):
                key = (f['path'], rec['line'], rec.get('end', rec['line']))
                if key not in blame_cache:
                    t = None
                    s = _git(froot, 'blame', '--porcelain', '-L', f'{key[1]},{key[2]}', '--', f['path'])
                    if s:
                        ts = [int(x) for x in re.findall(r'^committer-time (\d+)$', s, re.M)]
                        # Not yet committed lines blame to a zero hash with the current time: skip them.
                        if ts and not re.search(r'^0{40} ', s, re.M):
                            t = max(ts)
                    blame_cache[key] = t
                t = blame_cache[key]
                if t:
                    k2 = (target, t)
                    if k2 not in since_cache:
                        s = _git(troot, 'log', f'--since=@{t + 1}', '--format=%h', '--', target)
                        since_cache[k2] = len(s.split()) if s is not None else None
                    n = since_cache[k2]
                    if n:
                        row['changed_since'] = n
                        row.setdefault('problem', f'file changed in {n} commit{"s" if n > 1 else ""} since this line was written')
            out.append(row)
    return out


def _folder(rel):
    parts = rel.split('/')
    return '/'.join(parts[:2]) if len(parts) > 2 else parts[0] if len(parts) > 1 else None


def attention(recs, roots, multi, days=30, min_commits=3):
    """Commits per code folder against rule units that name it. Folders are two levels deep."""
    rows = []
    texts = [r['text'] for r in recs]
    for root in roots:
        if not _is_repo(root):
            continue
        prefix = os.path.basename(root) + '/' if multi else ''
        listed = _git(root, 'ls-files', timeout=60) or ''
        names = defaultdict(set)  # folder -> distinctive file names in it
        for rel in listed.splitlines():
            ext = rel.rsplit('.', 1)[-1].lower() if '.' in rel.rsplit('/', 1)[-1] else ''
            d = _folder(rel)
            if ext in CODE_EXT and d and not any(p.startswith('.') for p in rel.split('/')[:-1]):
                names[d].add(rel.rsplit('/', 1)[-1])
        if not names:
            continue
        log = _git(root, 'log', f'--since={days}.days', '--name-only', '--format=@@%h', timeout=120) or ''
        commits = defaultdict(set)
        cur = None
        for line in log.splitlines():
            if line.startswith('@@'):
                cur = line[2:]
            elif line and cur:
                d = _folder(line)
                if d in names and line.rsplit('.', 1)[-1].lower() in CODE_EXT:
                    commits[d].add(cur)
        # A file name counts as a mention of its folder only if no other folder has a file of that name.
        owner = defaultdict(set)
        for d, ns in names.items():
            for n in ns:
                owner[n].add(d)
        for d, ns in names.items():
            if '/' in d:
                pat_dir = re.compile(r'(?<![A-Za-z0-9_])' + re.escape(d) + r'(?![A-Za-z0-9_])')
            else:
                # A top-level folder holds only its own loose files here; `tools/x.mjs` names it, `tools/dev/` does not.
                pat_dir = re.compile(r'(?<![A-Za-z0-9_])' + re.escape(d) + r'/(?:' + '|'.join(map(re.escape, ns)) +
                                     r')(?![A-Za-z0-9_])')
            own = [n for n in ns if len(owner[n]) == 1 and len(n) >= 8]
            pat_file = re.compile(r'(?<![A-Za-z0-9_./-])(?:' + '|'.join(map(re.escape, own)) + r')(?![A-Za-z0-9_])') \
                if own else None
            m_dir = sum(bool(pat_dir.search(t)) for t in texts)
            m_any = sum(bool(pat_dir.search(t) or (pat_file and pat_file.search(t))) for t in texts)
            rows.append(dict(folder=prefix + d, commits=len(commits.get(d, ())), files=len(ns),
                             named=m_dir, mentions=m_any))
    rows = [r for r in rows if r['commits'] >= min_commits or r['mentions'] >= 10]
    tc, tm = sum(r['commits'] for r in rows), sum(r['mentions'] for r in rows)
    for r in rows:
        r['commit_share'] = round(r['commits'] / tc, 3) if tc else 0
        r['mention_share'] = round(r['mentions'] / tm, 3) if tm else 0
        if r['commit_share'] >= 0.1 and r['mention_share'] < r['commit_share'] / 3:
            r['flag'] = 'busy, rarely named'
        elif r['mention_share'] >= 0.1 and r['commit_share'] < r['mention_share'] / 3:
            r['flag'] = 'named often, little work'
    rows.sort(key=lambda r: (-r['commits'], -r['mentions']))
    return dict(days=days, folders=rows)
