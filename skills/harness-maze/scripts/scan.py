#!/usr/bin/env python3
"""harness-maze scan: read every instruction file an agent receives and measure it as data.

Usage:
  python3 scan.py <repo-root> [<repo-root> ...] [-o audit.json]
                  [--include GLOB:LAYER ...] [--concepts concepts.json]
                  [--external NAME[:LAYER]=FILE ...] [--follow-depth 3] [--dates git|mtime|off]

Layers describe *when* the agent sees a file:
  auto   - attached to every turn (root CLAUDE.md, AGENTS.md, rules with no path filter, @imports)
  path   - attached when a matching file is opened (nested CLAUDE.md, path-scoped rules)
  skill  - loaded when a skill, command or subagent is invoked
  read   - read only when something points to it (docs you pass with --include)
  memory - recalled memory files (pass with --include)

Besides the files it is told about, scan.py follows what the harness itself points to:
  - markdown links and `path.md` mentions to other text files in the repo (--follow-depth),
  - symlinked folders (a memory folder linked into the repo is read, and listed in meta),
  - tools: scripts and commands a rule names (`node tools/x.mjs --flag`, `npm run x`, `make x`).
    Each tool gets a row: does it exist, are the flags the rules use in its source, which data
    files its source names, are those there, and when they last changed.
Text that lives outside any repo (platform or project instructions pasted into a file) comes in
with --external, so quotes from it can be checked like any other file.

audit.json starts with 'meta': tool version, options, and a hash of every file read. compare.py
uses it to tell a change in the harness from a change in the tool.

What is structural here works in any language: file discovery, splitting text into rule
units, link checking, near-duplicate search. What is semantic (is this unit an order? does
it say why?) is only *guessed* by the word lists in lexicon.json, for the languages listed
there. The guess is a first pass. label.py replaces it with a reader's judgement and puts
an error bar on the result; see SKILL.md step 2.

Standard library only.
"""
import argparse, difflib, fnmatch, hashlib, json, os, re, shlex, subprocess, sys, time, unicodedata
from collections import defaultdict

if __package__:
    from . import bottlenecks, drift, sessions
else:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import bottlenecks, drift, sessions  # noqa: E402

VERSION = '0.13.0'
HERE = os.path.dirname(os.path.abspath(__file__))
SKIP_DIRS = {'.git', 'node_modules', '.venv', 'venv', 'dist', 'build', '__pycache__', '.next',
             'target', 'vendor', '.tox', '.mypy_cache', '.pytest_cache', 'site-packages'}

# (glob relative to root, layer). '**/' matches zero or more directories.
DEFAULT_SOURCES = [
    ('CLAUDE.md', 'auto'), ('AGENTS.md', 'auto'), ('GEMINI.md', 'auto'), ('CLAUDE.local.md', 'auto'),
    ('.claude/CLAUDE.md', 'auto'), ('.github/copilot-instructions.md', 'auto'),
    ('.cursorrules', 'auto'), ('.windsurfrules', 'auto'), ('.clinerules', 'auto'),
    ('.claude/output-styles/*.md', 'auto'),
    # A nested instruction file attaches only when the agent works under its directory.
    ('**/CLAUDE.md', 'path'), ('**/AGENTS.md', 'path'), ('**/GEMINI.md', 'path'),
    # Rules: 'path' unless the file's own frontmatter says it always applies (see rule_layer).
    ('.claude/rules/**/*.md', 'path'), ('.cursor/rules/**/*.mdc', 'path'), ('.cursor/rules/**/*.md', 'path'),
    ('.github/instructions/**/*.instructions.md', 'path'),
    ('.claude/skills/**/SKILL.md', 'skill'), ('.agents/skills/**/SKILL.md', 'skill'),
    ('.cursor/skills/**/SKILL.md', 'skill'), ('.gemini/skills/**/SKILL.md', 'skill'),
    ('.codex/skills/**/SKILL.md', 'skill'),
    ('skills/**/SKILL.md', 'skill'), ('plugins/*/skills/**/SKILL.md', 'skill'),
    ('.claude/agents/**/*.md', 'skill'), ('.cursor/agents/**/*.md', 'skill'), ('.claude/commands/**/*.md', 'skill'),
    ('.github/agents/**/*.md', 'skill'),
]

LINK_EXT = r"(?:md|mdc|mdx|rst|txt|py|mjs|cjs|js|jsx|ts|tsx|json|sh|yml|yaml|toml|html|css|rs|go|rb|java|kt|swift|c|h|cpp|cs|sql)"
LINK = re.compile(r"`([A-Za-z0-9_.@/\-]+\." + LINK_EXT + r")`"
                  r"|\]\(([^)#\s]+?\." + LINK_EXT + r")(?:#[^)]*)?\)")
IMPORT = re.compile(r"(?:^|(?<=\s))@((?:~/|\.{1,2}/|/)?[A-Za-z0-9_.\-/]+)")
LIST_ITEM = re.compile(r'^(\s*)(?:[-*+]|\d+[.)])\s+(?:\[[ xX]\]\s+)?')
FENCE = re.compile(r'^\s*(```|~~~)')
TABLE_SEP = re.compile(r'^\|?[\s:|-]+\|[\s:|-]*$')
INLINE_IGNORE_RX = re.compile(r'<!--\s*harness-maze-ignore(?::[^>]*)?\s*-->', re.I)


# ---------- discovery ----------

def glob_re(pattern):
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

def load(path):
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)



def walk(root, follow_symlinks=True):
    """Every file under root as a posix relative path, never descending into SKIP_DIRS.

    Symlinked folders are followed (a memory folder is often linked in), each real folder once so
    a link back up the tree cannot loop. Every symlinked folder is returned, followed or not, so
    nothing drops out without a trace."""
    rels, links, seen = [], [], set()
    for d, dirs, names in os.walk(root, followlinks=follow_symlinks):
        real = os.path.realpath(d)
        if real in seen:
            dirs[:] = []
            continue
        seen.add(real)
        base = os.path.relpath(d, root)
        rel = lambda n: n if base == '.' else (base + '/' + n).replace(os.sep, '/')
        keep = []
        for x in sorted(dirs):
            if x in SKIP_DIRS:
                continue
            if os.path.islink(os.path.join(d, x)):
                links.append(dict(dir=rel(x), to=os.readlink(os.path.join(d, x)), followed=follow_symlinks))
                if not follow_symlinks:
                    continue
            keep.append(x)
        dirs[:] = keep
        for n in sorted(names):
            rels.append(rel(n))
    return rels, links


def read_text(path):
    with open(path, encoding='utf-8-sig', errors='replace') as fh:
        return fh.read().replace('\r\n', '\n')


def frontmatter(text):
    if not text.startswith('---'):
        return {}
    out = {}
    for line in text.split('\n')[1:]:
        if line.strip() == '---':
            break
        m = re.match(r'^([A-Za-z_-]+):\s*(.*)$', line)
        if m:
            out[m.group(1)] = m.group(2).strip()
    return out


def rule_layer(rel, text, layer):
    """A rule file with no path filter is attached to every turn, whatever folder it sits in."""
    fm = frontmatter(text)
    if rel.startswith('.claude/rules/') and not (fm.get('paths') or 'paths' in fm):
        return 'auto'
    if rel.startswith('.cursor/rules/') and fm.get('alwaysApply', '').lower() == 'true':
        return 'auto'
    if rel.startswith('.github/instructions/') and fm.get('applyTo', '').strip('"\'') in ('**', '**/*'):
        return 'auto'
    return layer


DOC_EXT = re.compile(r'\.(md|mdc|mdx|txt|rst)$', re.I)
SKIP_FOLLOW = re.compile(r'(?i)(?:^|/)(?:changelog|changes|history|license|code_of_conduct)(?:\.[^/]+)?$|(?:^|/)changelogs/')


def resolve_in_root(ref, file_path, root, rels):
    """The repo-relative path a link names, if it names a file in this root exactly (no guessing)."""
    if re.match(r'[a-z]+:', ref) or re.search(r'[*<>{}$]|\.\.\.', ref):
        return None
    for base in (os.path.dirname(file_path), root):
        rel = os.path.relpath(os.path.normpath(os.path.join(base, ref.lstrip('/') if base == root else ref)), root)
        rel = rel.replace(os.sep, '/')
        if not rel.startswith('../') and rel in rels:
            return rel
    return None


def discover(root, includes, follow_depth=3, follow_symlinks=True):
    """Files the agent can receive under one root.

    Returns (files, rels, dead_imports, symlinks, unfollowed). 'unfollowed' lists links to text
    files in the repo that were not read because of --follow-depth, so the page can say what it
    did not look at."""
    rel_list, symlinks = walk(root, follow_symlinks)
    rels = set(rel_list)
    found, seen = [], set()

    def add(rel, layer, **via):
        path = os.path.join(root, *rel.split('/'))
        rp = os.path.realpath(path)
        if rp in seen or not os.path.isfile(path):
            return None
        seen.add(rp)
        text = read_text(path)
        f = dict(path=path, rel=rel, layer=rule_layer(rel, text, layer), root=root, text=text, **via)
        found.append(f)
        return f

    for pattern, layer in DEFAULT_SOURCES:
        rx = glob_re(pattern)
        for rel in rel_list:
            if rx.match(rel):
                add(rel, layer)
    for spec in includes:
        pattern, _, layer = spec.rpartition(':')
        if not pattern:
            sys.exit(f'--include needs GLOB:LAYER, got {spec!r}')
        if os.path.isabs(pattern):
            pattern = os.path.relpath(pattern, root)
        rx = glob_re(pattern.replace(os.sep, '/'))
        for rel in rel_list:
            if rx.match(rel):
                add(rel, layer)

    # CLAUDE.md `@path` imports are pulled into the same turn as the file that names them.
    queue, depth = list(found), {id(f): 0 for f in found}
    dead_imports = []
    while queue:
        f = queue.pop(0)
        if not re.search(r'(^|/)(CLAUDE(\.local)?\.md)$|^\.claude/', f['rel']) and 'imported_by' not in f:
            continue
        for ln, ref in imports(f['text']):
            target = os.path.normpath(os.path.join(os.path.dirname(f['path']), os.path.expanduser(ref)))
            rel = os.path.relpath(target, root).replace(os.sep, '/')
            if os.path.isfile(target) and not rel.startswith('../'):
                g = add(rel, f['layer'], imported_by=f['rel']) if depth[id(f)] < 5 else None
                if g:
                    depth[id(g)] = depth[id(f)] + 1
                    queue.append(g)
            elif re.search(r'\.(md|mdc|txt)$', ref) and not os.path.isfile(target):
                dead_imports.append((f['rel'], ln, '@' + ref))

    # A doc reached only by a link is still part of the harness: the agent opens it when told to.
    queue, depth, unfollowed = list(found), {id(f): 0 for f in found}, []
    while queue:
        f = queue.pop(0)
        for ln, raw in plain_lines(f['text']):
            if raw is None:
                continue
            for m in LINK.finditer(raw):
                ref = m.group(1) or m.group(2)
                if not DOC_EXT.search(ref):
                    continue
                rel = resolve_in_root(ref, f['path'], root, rels)
                if rel is None or os.path.realpath(os.path.join(root, *rel.split('/'))) in seen:
                    continue
                if depth[id(f)] >= follow_depth or SKIP_FOLLOW.search(rel):
                    unfollowed.append((f['rel'], ln, rel))
                    continue
                g = add(rel, 'read', linked_by=f['rel'])
                if g:
                    depth[id(g)] = depth[id(f)] + 1
                    queue.append(g)
    return found, rels, dead_imports, symlinks, unfollowed


def imports(text):
    for ln, s in plain_lines(text):
        if s is None:
            continue
        for m in IMPORT.finditer(re.sub(r'`[^`]*`', '', s)):
            ref = m.group(1).rstrip('.,;:)')
            if '/' in ref or '.' in ref:
                yield ln, ref


# ---------- units ----------

def plain_lines(text):
    """(line_no, raw line) outside frontmatter, fenced code and HTML comments."""
    in_front = in_comment = False
    fence = None
    for i, raw in enumerate(text.split('\n'), 1):
        s = raw.strip()
        if i == 1 and s == '---':
            in_front = True
            continue
        if in_front:
            in_front = s != '---'
            continue
        m = FENCE.match(raw)
        if m and (fence is None or fence == m.group(1)):
            fence = None if fence else m.group(1)
            yield i, None      # a fence ends the block before it
            continue
        if fence:
            continue
        if in_comment:
            in_comment = '-->' not in s
            continue
        if s.startswith('<!--'):
            in_comment = '-->' not in s
            continue
        yield i, raw


def units(text):
    """Split a file into rule units: one list item, one paragraph or one table row each.

    A unit is the smallest block a writer treats as one rule. Hard-wrapped lines are joined,
    so a reason on the next line of the same item is still part of the rule. Yields dicts with
    line, end, text and the heading trail the unit sits under. No words are inspected here.
    """
    trail, cur = [], None

    def flush():
        nonlocal cur
        if cur and cur['text'].strip():
            cur['text'] = re.sub(r'\s+', ' ', cur['text']).strip()
            out.append(cur)
        cur = None

    out = []
    for i, raw in plain_lines(text):
        if raw is None or not raw.strip():
            flush()
            continue
        s = raw.strip()
        h = re.match(r'^(#{1,6})\s+(.*?)\s*#*$', s)
        if h:
            flush()
            del trail[len(h.group(1)) - 1:]
            trail += [''] * (len(h.group(1)) - 1 - len(trail)) + [h.group(2)]
            continue
        if TABLE_SEP.match(s) and '|' in s:
            flush()
            if out and out[-1]['kind'] == 'row' and out[-1]['end'] == i - 1:
                out.pop()       # the row above a separator is the table's header, not a rule
            continue
        if re.match(r'^(-{3,}|\*{3,}|_{3,}|={3,})$', s):
            flush()
            continue
        item = LIST_ITEM.match(raw)
        if item or s.startswith('|'):
            flush()
            cur = dict(line=i, end=i, text=s[len(item.group(0).lstrip()):] if item else s,
                       section=' > '.join(t for t in trail if t), kind='item' if item else 'row' if s.startswith('|') else 'para')
            if s.startswith('|'):
                flush()
            continue
        if cur:
            cur['text'] += ' ' + s
            cur['end'] = i
        else:
            cur = dict(line=i, end=i, text=s, section=' > '.join(t for t in trail if t), kind='para')
    flush()
    return out


# ---------- semantic first pass (lexicon) ----------

EN_WORDS = set(
    'the to of and with that this you your when from are if by must should never always'
    ' before after into can any only not use for is it be do does did have has had'
    ' will would may might all each every no or in on at as an a'.split()
)

NON_EN_LATIN = {
    'es': set('el la los las un una unos unas y o pero porque para por con sin sobre entre cuando antes después siempre nunca haz hagas debe deben puedes puede esta este esto ese esa eso son es está están equipo rama'.split()),
    'fr': set('le la les un une des du de et ou mais parce que pour avec sans sur entre quand avant après toujours jamais ne pas doit doivent peut peuvent est sont dans cette cet ces'.split()),
    'de': set('der die das ein eine einen einem einer und oder aber weil für mit ohne auf über wenn bevor nach immer niemals nicht muss müssen darf dürfen kann können ist sind im zum zur zu'.split()),
    'pt': set('o os as um uma uns umas e ou mas porque para com sem sobre entre quando antes depois sempre nunca não deve devem pode podem está são neste nesta isso'.split()),
    'it': set('il lo la i gli le un una uno e o ma perché per con senza su tra quando prima dopo sempre mai non deve devono può possono è sono questo questa questi'.split()),
}
NON_EN_EXCL = {k: v - EN_WORDS for k, v in NON_EN_LATIN.items()}


def _latin_words(text):
    """Prose words in Latin script, dropping inline code, URLs, and snake_case/camelCase identifiers."""
    prose = re.sub(r'`[^`]*`|\]\([^)]*\)|https?://\S+', ' ', text)
    out = []
    for tok in re.findall(r"[A-Za-zÀ-ÿĀ-ž_']+", prose):
        tok = tok.strip("'")
        if not tok or '_' in tok or re.search(r'[a-z][A-Z]|[A-Z]{2,}[a-z]', tok):
            continue
        low = tok.lower()
        if len(low) == 1 and low not in ('a', 'y', 'o', 'e', 'i'):
            continue
        out.append(low)
    return out


def _latin_accents(text):
    prose = re.sub(r'`[^`]*`|\]\([^)]*\)|https?://\S+', ' ', text)
    return sum(1 for ch in prose if ch.isalpha() and 0xC0 <= ord(ch) < 0x250)


def script(text):
    """The script a unit is written in: 'ko', 'ja', 'zh', 'latin', another script's name, or None
    when there are no words to judge (a bare command, a path)."""
    prose = re.sub(r'`[^`]*`|\]\([^)]*\)|https?://\S+', ' ', text)
    counts = defaultdict(int)
    for ch in prose:
        if not ch.isalpha():
            continue
        o = ord(ch)
        if 0xAC00 <= o <= 0xD7A3 or 0x1100 <= o <= 0x11FF or 0x3130 <= o <= 0x318F:
            counts['hangul'] += 1
        elif 0x3040 <= o <= 0x30FF:
            counts['kana'] += 1
        elif 0x4E00 <= o <= 0x9FFF or 0x3400 <= o <= 0x4DBF:
            counts['han'] += 1
        elif o < 0x250:
            counts['latin'] += 1
        else:
            counts[unicodedata.name(ch, 'OTHER').split(' ')[0].lower()] += 1
    total = sum(counts.values())
    if total < 3:
        return None
    if counts['hangul'] / total >= 0.2:
        return 'ko'
    if counts['kana'] / total >= 0.1:
        return 'ja'
    if counts['han'] / total >= 0.3:
        return 'zh'
    return max(counts, key=counts.get)


def latin_language(texts):
    """Identify the dominant Latin-script language of a file without misclassifying technical English."""
    joined = ' '.join(texts)
    words = _latin_words(joined)
    if len(words) < 12:
        return 'en'      # too little to tell; stray Latin lines in a non-Latin file are usually English
    en_hits = sum(w in EN_WORDS for w in words)
    best_lang, other_hits = max(((k, sum(w in ws for w in words)) for k, ws in NON_EN_EXCL.items()),
                                key=lambda kv: kv[1])
    if other_hits >= 3 and other_hits / len(words) >= 0.06 and other_hits > en_hits:
        return best_lang
    if en_hits / len(words) >= 0.06:
        return 'en'
    accents = _latin_accents(joined)
    if accents >= 6 and en_hits / len(words) < 0.04:
        return 'latin-other'
    if len(words) >= 40 and en_hits / len(words) < 0.03:
        return 'latin-other'
    return 'en'


def load_lexicon(path=None):
    with open(path or os.path.join(HERE, 'lexicon.json'), encoding='utf-8') as fh:
        raw = json.load(fh)
    lex = {}
    for lang, x in raw.items():
        if lang.startswith('_'):
            continue
        lex[lang] = {k: re.compile('|'.join(f'(?:{p})' for p in x[k]), re.I) if x.get(k) else None
                     for k in ('directive', 'directive_weak', 'not_directive', 'reason')}
    return lex


def guess(text, lang, lex):
    """(directive, reason) by word list, or (None, None) when the language has no list."""
    if lang is None:
        return False, False
    if lang not in lex:
        return None, None
    L = lex[lang]
    t = re.sub(r'\s+', ' ', re.sub(r'\*\*|__|(?<![\w*])[*_](?=\w)|(?<=\w)[*_](?![\w*])', '', text)).strip()
    d = bool(L['directive'] and L['directive'].search(t))
    if not d and L['directive_weak'] and L['directive_weak'].search(t):
        d = not (L['not_directive'] and L['not_directive'].search(t))
    return d, bool(L['reason'] and L['reason'].search(t))


# ---------- links, duplicates ----------

def _ignored_lines(text):
    """Line numbers covered by `<!-- harness-maze-ignore -->` (same line, next line, or an ignored fence block)."""
    lines = text.split('\n')
    ignored = set()
    fence = None
    fence_ign = False
    for idx, raw in enumerate(lines, 1):
        if INLINE_IGNORE_RX.search(raw):
            ignored.add(idx)
            if idx + 1 <= len(lines):
                ignored.add(idx + 1)
        m = FENCE.match(raw)
        if m and (fence is None or fence == m.group(1)):
            if fence is None:
                fence = m.group(1)
                fence_ign = idx in ignored
            else:
                if fence_ign:
                    ignored.add(idx)
                fence = None
                fence_ign = False
        elif fence and fence_ign:
            ignored.add(idx)
    return ignored


def link_ok(ref, file_path, roots, index):
    if os.path.isabs(ref) and len(ref) > 1 and not ref.startswith('//'):
        ref = ref.lstrip('/')
    cands = [os.path.normpath(os.path.join(os.path.dirname(file_path), ref))]
    cands += [os.path.normpath(os.path.join(r, ref)) for r in roots]
    if any(os.path.exists(c) for c in cands):
        return True
    if roots:
        # A single repo may name itself too: `shop/docs/a.md` inside the shop checkout.
        norm_ref = str(ref).replace('\\', '/').lstrip('./')
        root_map = [(os.path.basename(os.path.abspath(r)), os.path.abspath(r)) for r in roots]
        for rname, rabs in root_map:
            if norm_ref.startswith(rname + '/'):
                if os.path.exists(os.path.normpath(os.path.join(rabs, norm_ref[len(rname) + 1:]))):
                    return True
        if norm_ref.startswith('../'):
            after_up = re.sub(r'^(?:\.\./)+', '', norm_ref)
            for rname, rabs in root_map:
                if after_up.startswith(rname + '/'):
                    if os.path.exists(os.path.normpath(os.path.join(rabs, after_up[len(rname) + 1:]))):
                        return True
    # `package.json` or `src/x.ts` written from memory of some subfolder: alive if any file ends that way.
    tail = os.path.normpath(ref).replace(os.sep, '/').lstrip('./')
    return any(rel == tail or rel.endswith('/' + tail) for rel in index) if tail else False


NEIGHBOUR_RX = re.compile(r'(?<![\w./])\.\./([A-Za-z0-9_][\w.\-]*)')


def named_neighbours(texts, roots):
    """{name: path} of checkouts next to a root that the harness itself names as `../name`."""
    out = {}
    names = sorted({n.rstrip('.') for t in texts for n in NEIGHBOUR_RX.findall(t)})
    for r in roots:
        parent = os.path.dirname(os.path.abspath(r))
        for n in names:
            p = os.path.join(parent, n)
            if n and n not in out and os.path.exists(os.path.join(p, '.git')) and \
                    not any(os.path.realpath(p) == os.path.realpath(q) for q in roots):
                out[n] = p
    return out


def outside_link(ref, source, file_path, roots, neighbours):
    """Why a link that does not open here is not this repo's dead link, or None when it is.

    A string names the neighbouring checkout that has the file; '' means the path leaves the scanned
    roots for a folder that is not checked out, so nobody can tell from here.
    """
    clean = str(ref).lstrip('@').replace('\\', '/')
    if source == 'backtick' and not clean.startswith(('/', '../')):
        for name, path in neighbours.items():
            tail = clean[len(name) + 1:] if clean.startswith(name + '/') else clean
            if tail and os.path.exists(os.path.join(path, tail)):
                return name
    if not clean.startswith('../'):
        return None
    # A markdown link is relative to its file. Prose usually means the repo root.
    bases = [os.path.dirname(file_path)] if source != 'backtick' else [os.path.dirname(file_path)] + list(roots)
    for b in bases:
        p = os.path.normpath(os.path.join(b, clean))
        for r in roots:
            parent = os.path.dirname(os.path.abspath(r))
            rel = os.path.relpath(p, parent).replace(os.sep, '/')
            first = rel.split('/')[0]
            if first == '..' or (first != os.path.basename(os.path.abspath(r)) and
                                 not os.path.isdir(os.path.join(parent, first))):
                return ''
    return None


def closest_path_hint(ref, index):
    """Best-effort existing path suggestion for a dead link."""
    raw = str(ref).lstrip('@').replace('\\', '/').lstrip('./')
    clean = re.sub(r'^(?:\.\./)+', '', raw)
    if not clean or not index:
        return None
    base = os.path.basename(clean)
    candidates = sorted(index)
    same_base = [p for p in candidates if os.path.basename(p) == base] if base else []
    if len(same_base) == 1:
        return same_base[0]
    if len(same_base) > 1:
        return max(same_base, key=lambda p: (difflib.SequenceMatcher(None, clean, p).ratio(), -len(p)))
    matches = difflib.get_close_matches(clean, candidates, n=1, cutoff=0.72)
    return matches[0] if matches else None


def grams(s):
    s = re.sub(r"[`*|()\[\]「」:·,.\-\s]", '', s.lower())
    return {s[i:i + 3] for i in range(len(s) - 2)}


def near_duplicates(D, threshold):
    G = [grams(r['text']) for r in D]
    order = sorted(range(len(D)), key=lambda i: len(G[i]))
    pairs, parent, paired = [], list(range(len(D))), set()

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, i in enumerate(order):
        for j in order[a + 1:]:
            if len(G[i]) < threshold * len(G[j]):
                break       # sorted by size: every later one is even larger, Jaccard cannot reach the bar
            if D[i]['file'] == D[j]['file']:
                continue
            inter = len(G[i] & G[j])
            if not inter:
                continue
            jac = inter / (len(G[i]) + len(G[j]) - inter)
            if jac >= threshold:
                x, y = sorted((i, j))
                pairs.append(dict(score=round(jac, 2),
                                  a=dict(file=D[x]['file'], line=D[x]['line'], text=D[x]['text'][:160]),
                                  b=dict(file=D[y]['file'], line=D[y]['line'], text=D[y]['text'][:160])))
                parent[find(i)] = find(j)
                paired |= {i, j}
    pairs.sort(key=lambda d: (-d['score'], d['a']['file'], d['a']['line']))
    clusters = len({find(i) for i in paired})
    return pairs, clusters


# ---------- tools ----------

SCRIPT_EXT = r'(?:sh|bash|py|mjs|cjs|js|ts|rb|pl|ps1)'
SHELL_LANGS = {'', 'sh', 'bash', 'zsh', 'shell', 'console', 'pwsh', 'powershell', 'cmd', 'fish'}
RUN_RX = re.compile(r'(?:^|[\s;&|(])(?:node|python3?|bash|sh|zsh|deno(?:\s+run)?|bun|tsx|ts-node|ruby|perl|pwsh)\s+'
                    r'(?:-\S+\s+)*([\w.@~/\-]+\.' + SCRIPT_EXT + r')(?![\w.])(.*)')
BARE_RX = re.compile(r'^\s*(?:[A-Za-z_][A-Za-z0-9_]*=\S+\s+)*(\.{0,2}/?[\w.@\-]+(?:/[\w.@\-]+)+\.' + SCRIPT_EXT + r')(?![\w.])(.*)')
PLACEHOLDER_PATH_RX = re.compile(
    r'(?:^/(?:var/)?tmp/|'
    r'(?:^|/)path/to/|'
    r'(?:^|/)my[_-]?(?:project|app|repo)/|'
    r'(?:^|/)your[_-]?(?:project|app|repo)/|'
    r'(?:^|/)(?:foo|bar|baz|qux)\.[A-Za-z0-9]+$|'
    r'\b(?:MINOR|MAJOR|PATCH)\b|'
    r'[-_]ISSUE(?:\.[A-Za-z0-9]+)?$)'
)


def is_placeholder_path(ref):
    return bool(PLACEHOLDER_PATH_RX.search(str(ref).replace('\\', '/')))
PKG_RX = re.compile(r'(?:^|[\s;&|(])(npm|pnpm|yarn|bun)\s+(run\s+)?([A-Za-z0-9_@][\w:.\-/]*)(.*)')
MAKE_RX = re.compile(r'(?:^|[\s;&|(])make\s+(?:-\S+\s+)*([A-Za-z_][\w.\-]*)(.*)')
PKG_BUILTIN = {'install', 'i', 'ci', 'add', 'remove', 'rm', 'uninstall', 'update', 'up', 'init', 'publish', 'exec',
               'dlx', 'x', 'link', 'why', 'outdated', 'audit', 'version', 'view', 'info', 'config', 'cache',
               'login', 'logout', 'pack', 'create', 'list', 'ls', 'help', 'whoami', 'set', 'get'}
NPM_DIRECT = {'test', 't', 'start', 'stop', 'restart'}
DATA_RX = re.compile(r'''['"`]([\w.@\-]+(?:/[\w.@\-]+)+\.(?:json|jsonl|ndjson|csv|tsv|sql|ya?ml|toml|db|sqlite|md|txt))['"`]''')
FLAG_RX = re.compile(r'(?<![\w-])(--[A-Za-z][\w-]*)')
PLACEHOLDER = {'x', 'y', 'z', 'a', 'b', 'c', 'foo', 'bar', 'baz', 'example', 'sample', 'file', 'path', 'name', 'my', 'your'}
WRITE_RX = re.compile(r'''open\([^)]*,\s*['"][wax]|write_?(?:text|bytes|File(?:Sync)?)|appendFile|createWriteStream|'''
                      r'''makedirs|mkdir|\.dump\(|>>?\s*['"]?[\w.]''')
EXAMPLE_RX = re.compile(r'(?i)\bhelp\s*=|\busage\b|\be\.g\.|\bexample|\bfor instance\b|예[:)：]|예시|예를 들')
PY_IMPORT = re.compile(r'^\s*(?:from\s+(\.*[\w.]*)\s+import|import\s+([\w.]+))', re.M)
JS_IMPORT = re.compile(r'''(?:from\s+|require\(\s*|import\(\s*|^\s*import\s+)['"](\.{1,2}/[^'"]+)['"]''', re.M)
HANDOFF_RX = re.compile(r'''['"`]((?:\.{0,2}/)?[\w.@\-]+(?:/[\w.@\-]+)*\.(?:mjs|cjs|js|ts|py|sh))['"`]''')
HISTORY_RX = re.compile(r'(?i)(?:^|/)(?:_?archived?|_?archives|attic|deprecated|_old)(?:/|$)|(?:^|/)[^/]*[_\-.]archive[_\-.][^/]*$|'
                        r'(?:^|/)(?:[^/]*[_\-.])?(?:19|20)\d\d-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])(?:[_\-. ][^/]*)?\.[A-Za-z]+$')
SH_SOURCE = re.compile(r'''(?:^|[\s;&|])(?:source|\.|bash|sh|python3?|node)\s+['"]?([\w.@\-/$\{\}]+\.(?:sh|py|mjs|cjs|js))''', re.M)


def own_args(args):
    """The arguments a tool itself takes: everything after a lone `--` belongs to whatever it runs next."""
    return re.split(r'(?:^|\s)--(?=\s|$)', args or '', maxsplit=1)[0]


def code_only(src, path):
    """Source with comments and docstrings blanked, line count kept, so example paths in prose do not count."""
    src = re.sub(r'(?s)(\"\"\"|\'\'\').*?\1', lambda m: '\n' * m.group(0).count('\n'), src)
    if path.endswith(('.js', '.mjs', '.cjs', '.ts')):
        src = re.sub(r'(?s)/\*.*?\*/', lambda m: '\n' * m.group(0).count('\n'), src)
        src = re.sub(r'(?m)^\s*//.*$', '', src)
    else:
        src = re.sub(r'(?m)^\s*#.*$', '', src)
    return src


def data_refs(src, path):
    """Data paths a script reads: quoted in code, not in a comment, help or usage text, not written, not a placeholder."""
    out = set()
    for line in code_only(src, path).split('\n'):
        if EXAMPLE_RX.search(line) or WRITE_RX.search(line):
            continue
        for ref in DATA_RX.findall(line):
            stem = os.path.splitext(os.path.basename(ref))[0].lower()
            if stem in PLACEHOLDER or '$' in ref or '{' in ref:
                continue
            out.add(ref)
    return out


def local_modules(path, src):
    """Files a script hands its work to: local imports, a same-name package, sourced scripts. One step."""
    d, out = os.path.dirname(path), []
    stem = os.path.splitext(os.path.basename(path))[0]
    if path.endswith('.py'):
        names = [m.group(1) or m.group(2) for m in PY_IMPORT.finditer(src)] + [stem]
        for n in names:
            rel = n.lstrip('.').replace('.', '/')
            if not rel:
                continue
            for cand in (os.path.join(d, rel + '.py'), os.path.join(d, rel)):
                if os.path.isfile(cand) and cand != path:
                    out.append(cand)
                elif os.path.isdir(cand):
                    for r, _, fs in os.walk(cand):
                        out += [os.path.join(r, f) for f in sorted(fs) if f.endswith('.py')]
    elif path.endswith(('.js', '.mjs', '.cjs', '.ts')):
        for ref in JS_IMPORT.findall(src):
            for cand in (ref, ref + '.js', ref + '.mjs', ref + '.ts', os.path.join(ref, 'index.js')):
                c = os.path.normpath(os.path.join(d, cand))
                if os.path.isfile(c):
                    out.append(c)
                    break
    for ref in SH_SOURCE.findall(src):
        c = os.path.normpath(os.path.join(d, ref))
        if '$' not in ref and os.path.isfile(c) and c != path:
            out.append(c)
    return out[:50]


def commands(text):
    """Shell-like fragments a unit names: its inline code spans and script links."""
    out = re.findall(r'`([^`\n]+)`', text)
    out += [m.group(2) for m in LINK.finditer(text) if m.group(2) and re.search(r'\.' + SCRIPT_EXT + r'$', m.group(2))]
    return out


def fenced_lines(text):
    """(line_no, line) inside shell-like fenced code blocks: command catalogues often live there."""
    fence = None
    keep = False
    for i, raw in enumerate(text.split('\n'), 1):
        m = FENCE.match(raw)
        if m and (fence is None or fence == m.group(1)):
            if fence is None:
                info = raw[m.end():].strip()
                lang = re.split(r'[\s,{]+', info, maxsplit=1)[0].lower() if info else ''
                fence = m.group(1)
                keep = lang in SHELL_LANGS
            else:
                fence = None
                keep = False
            continue
        if fence and keep:
            yield i, raw.strip().lstrip('$ ')


TOOL_DIRS = {'scripts', 'script', 'tools', 'tool', 'bin'}


def bare_is_tool(path, args, fenced):
    """A path named without a runner is a tool only if it looks run, not just pointed at:
    'see jobs/sync.js' is source, 'scripts/x.sh --reset' is a command."""
    return (fenced or re.search(r'\.(?:sh|bash|ps1)$', path) or FLAG_RX.search(args)
            or any(p in TOOL_DIRS for p in path.split('/')[:-1]))


def tool_mentions(cmd, fenced=False):
    """[(kind, name, args)] for every tool a command fragment calls. kind is script, pkg or make."""
    seen, out = set(), []
    for part in re.split(r'&&|\|\||;|\|', cmd):
        for rx, bare in ((RUN_RX, False), (BARE_RX, True)):
            for m in rx.finditer(part):
                if bare and not bare_is_tool(m.group(1), m.group(2), fenced):
                    continue
                if ('script', m.group(1)) not in seen:
                    seen.add(('script', m.group(1)))
                    out.append(('script', m.group(1), m.group(2)))
        m = PKG_RX.search(part)
        if m:
            mgr, run, name, args = m.groups()
            if run or (name in NPM_DIRECT if mgr == 'npm' else name not in PKG_BUILTIN):
                out.append(('pkg', name, args))
        m = MAKE_RX.search(part)
        if m:
            out.append(('make', m.group(1), m.group(2)))
    return out


class Tools:
    """Resolves tool mentions against the repo and checks what can be checked without running them."""

    def __init__(self, roots, multi, dates, stale_days, now):
        self.roots, self.multi, self.dates, self.stale = roots, multi, dates, stale_days
        self.now = now if now is not None else time.time()
        self.rows, self._changed = {}, {}
        self.neighbours = {}

    def label(self, path):
        for r in self.roots:
            rel = os.path.relpath(path, r).replace(os.sep, '/')
            if not rel.startswith('../'):
                return (os.path.basename(r) + '/' if self.multi else '') + rel, r
        return path, None

    def find(self, ref, base_dirs):
        ref = os.path.expanduser(ref)
        for b in base_dirs:
            p = os.path.normpath(os.path.join(b, ref.lstrip('/') if b in self.roots else ref))
            if os.path.isfile(p):
                return p
        return None

    def changed(self, path, root):
        if self.dates == 'off' or path is None:
            return None
        if path not in self._changed:
            t = None
            if self.dates == 'git' and root:
                try:
                    r = subprocess.run(['git', '-C', root, 'log', '-1', '--format=%ct', '--', path],
                                       capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=20)
                    t = int(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip() else None
                except (OSError, ValueError, subprocess.SubprocessError):
                    t = None
            self._changed[path] = t if t is not None else int(os.path.getmtime(path))
        return self._changed[path]

    def age(self, t):
        return None if t is None else int((self.now - t) // 86400)

    def check_source(self, row, path, root, args):
        """Flags the rules pass that the source never mentions, and data files the source names."""
        try:
            src = read_text(path)
        except OSError:
            return
        flags = FLAG_RX.findall(own_args(args))
        if flags and any(fl not in src for fl in flags):
            for m in local_modules(path, src):
                try:
                    src += '\n' + read_text(m)
                except OSError:
                    pass
        lost = []
        if flags and any(fl not in src for fl in flags):
            # A forwarder hands its arguments to another script it names as a string: follow that one step,
            # also into sibling checkouts of the roots, where a shared tools repo usually sits.
            for ref in self.handoffs(path, src):
                q = self.find(ref, self.handoff_bases(path))
                if q is not None and os.path.samefile(q, path):
                    continue
                if q is None:
                    lost.append(ref)
                    continue
                try:
                    body = read_text(q)
                    src += '\n' + body
                    for m in local_modules(q, body):
                        src += '\n' + read_text(m)
                except OSError:
                    pass
        for fl in flags:
            if fl not in row['flags_used']:
                row['flags_used'].append(fl)
            if fl not in src and lost:
                for ref in lost:
                    if ref not in row.setdefault('handoff_unresolved', []):
                        row['handoff_unresolved'].append(ref)
            elif fl not in src and fl not in row['flags_missing']:
                row['flags_missing'].append(fl)
        if row['data'] is None:
            row['data'] = []
            for ref in sorted(data_refs(read_text(path), path)):
                p = self.find(ref, [root or os.path.dirname(path), os.path.dirname(path)] + self.roots)
                t = self.changed(p, root)
                age = self.age(t)
                row['data'].append(dict(path=self.label(p)[0] if p else ref, exists=p is not None, changed=t,
                                        age_days=age, stale=age is not None and age > self.stale))

    @staticmethod
    def handoffs(path, src):
        """Script paths a source names as plain strings in code (a forwarder's target), not its own imports."""
        out = []
        for ref in HANDOFF_RX.findall(code_only(src, path)):
            if ref not in out and not ref.startswith(('./_', '_')):
                out.append(ref)
        return out[:5]

    def handoff_bases(self, path):
        """The source's folder, the roots, and every sibling folder of a root (a neighbouring checkout)."""
        out = [os.path.dirname(path)] + list(self.roots)
        for r in self.roots:
            parent = os.path.dirname(os.path.abspath(r))
            try:
                for n in sorted(os.listdir(parent)):
                    q = os.path.join(parent, n)
                    if os.path.isdir(q) and not n.startswith('.') and q not in out:
                        out.append(q)
            except OSError:
                pass
        return out

    def add(self, kind, name, args, file_label, file_path, line):
        bases = ([os.path.dirname(file_path)] if file_path else []) + self.roots
        if kind == 'script':
            p = self.find(name, bases)
            if p is None and is_placeholder_path(name):
                return None
            key, root = self.label(p) if p else (os.path.normpath(name).replace(os.sep, '/').lstrip('./'), None)
            row = self.rows.get(key) or dict(key=key, kind='script', name=name, path=key if p else None, exists=bool(p))
            if p is None:
                other = next((n for n, d in self.neighbours.items() if self.find(name, [d])), None)
                if other:
                    row['found_in'] = other
        elif kind == 'pkg':
            pj = next((q for q in (os.path.join(b, 'package.json') for b in self._up(file_path)) if os.path.isfile(q)), None)
            scripts = {}
            if pj:
                try:
                    scripts = load(pj).get('scripts') or {}
                except (OSError, ValueError):
                    scripts = {}
            key = f'npm run {name}'
            row = self.rows.get(key) or dict(key=key, kind='pkg', name=name, exists=name in scripts,
                                             defined_in=self.label(pj)[0] if pj else None, command=scripts.get(name))
            p = root = None
            if name in scripts:
                for k2, n2, a2 in tool_mentions(scripts[name]):
                    if k2 == 'script':
                        p = self.find(n2, [os.path.dirname(pj)])
                        if p:
                            root = self.label(p)[1]
                            row['path'] = self.label(p)[0]
                            args = (a2 or '') + ' ' + (args.split(' -- ', 1)[1] if ' -- ' in (args or '') else '')
                        break
        else:
            mk = next((q for q in (os.path.join(b, n) for b in self._up(file_path) for n in ('Makefile', 'makefile', 'GNUmakefile'))
                       if os.path.isfile(q)), None)
            body = read_text(mk) if mk else ''
            key = f'make {name}'
            row = self.rows.get(key) or dict(key=key, kind='make', name=name, defined_in=self.label(mk)[0] if mk else None,
                                             exists=bool(re.search(r'^' + re.escape(name) + r'\s*:(?!=)', body, re.M)))
            p = root = None
        row.setdefault('refs', [])
        row.setdefault('flags_used', [])
        row.setdefault('flags_missing', [])
        row.setdefault('data', None)
        if kind == 'script' and p:
            root = self.label(p)[1]
        if p:
            t = self.changed(p, root)
            row.update(changed=t, age_days=self.age(t))
            self.check_source(row, p, root, args)
        if dict(file=file_label, line=line) not in row['refs']:
            row['refs'].append(dict(file=file_label, line=line))
        self.rows[row['key']] = row
        return row['key']

    def _up(self, file_path):
        """Folders from the file's own up to its root, then every root."""
        out = []
        if file_path:
            d = os.path.dirname(file_path)
            for r in self.roots:
                if not os.path.relpath(d, r).startswith('..'):
                    while True:
                        out.append(d)
                        if os.path.samefile(d, r) or d == os.path.dirname(d):
                            break
                        d = os.path.dirname(d)
        return out + [r for r in self.roots if r not in out]

    def result(self):
        rows = sorted(self.rows.values(), key=lambda t: t['key'])
        for t in rows:
            t['data'] = t['data'] or []
            if t.get('handoff_unresolved'):
                t['notes'] = ['flags unchecked, hands off to: ' + ', '.join(t['handoff_unresolved'])]
            if t.get('found_in'):
                t.setdefault('notes', []).append(f"not in the scanned roots, found in ../{t['found_in']}")
            t['problems'] = (['missing'] if not t['exists'] and not t.get('found_in') else []) + \
                            (['flag not in source: ' + ', '.join(t['flags_missing'])] if t['flags_missing'] else []) + \
                            [('data missing: ' if not d['exists'] else f"data unchanged {d['age_days']} days: ") + d['path']
                             for d in t['data'] if not d['exists'] or d['stale']]
        return rows


def tied_to_concept(text, keys, pat):
    """Tools a unit ties to the concept. A long unit (one row of a decision table) can name the concept and
    several tools for other reasons, so each mention of the concept claims only the tool named nearest to it.
    A tool whose name is not in the text (a package script, a make target) is kept."""
    spots = {k: [m.start() for m in re.finditer(re.escape(k.rsplit('/', 1)[-1]), text)] for k in keys}
    found = {k: v for k, v in spots.items() if v}
    out = {k for k in keys if k not in found}
    for m in re.finditer(pat, text, re.I):
        if found:
            out.add(min(found, key=lambda k: min(abs(x - m.start()) for x in found[k])))
    return [k for k in keys if k in out]


def tool_forks(tools, recs, concepts):
    """Two or more tools for one job: by concept (rules about the same thing point at different tools)
    and by name (the same script name at different paths)."""
    out = []
    for name, pat in concepts.items():
        keys = defaultdict(list)
        for r in recs:
            if r.get('tools') and re.search(pat, r['text'], re.I):
                for k in tied_to_concept(r['text'], r['tools'], pat):
                    keys[k].append(f"{r['file']}:{r['line']}")
        if len(keys) > 1:
            out.append(dict(why='concept', name=name, tools={k: v for k, v in sorted(keys.items())}))
    stems = defaultdict(list)
    for t in tools:
        if t['kind'] == 'script':
            stems[re.sub(r'\.[^.]+$', '', t['key'].rsplit('/', 1)[-1])].append(t)
    for stem, ts in sorted(stems.items()):
        if len(ts) > 1:
            out.append(dict(why='same name', name=stem,
                            tools={t['key']: [f"{x['file']}:{x['line']}" for x in t['refs']] for t in ts}))
    return out


# ---------- main ----------

def file_language(us):
    """The main script of a file, from its worded units."""
    c = defaultdict(int)
    for u in us:
        if u['lang']:
            c[u['lang']] += 1
    return max(c, key=c.get) if c else None


def unit_latin(text):
    """Language for one Latin unit when clear, or None to inherit the file's language."""
    words = _latin_words(text)
    if len(words) < 8:
        return None
    en_hits = sum(w in EN_WORDS for w in words)
    best_lang, other_hits = max(((k, sum(w in ws for w in words)) for k, ws in NON_EN_EXCL.items()),
                                key=lambda kv: kv[1])
    if other_hits >= 2 and other_hits / len(words) >= 0.08 and other_hits > en_hits:
        return best_lang
    if en_hits >= 2 and en_hits / len(words) >= 0.08 and en_hits >= other_hits:
        return 'en'
    if _latin_accents(text) >= 3 and en_hits == 0:
        return 'latin-other'
    return None


def sha(text):
    return hashlib.sha1(text.encode('utf-8')).hexdigest()


def est_tokens(text):
    """Rough CJK-aware token estimate (not a model tokenizer count)."""
    if not text or not text.strip():
        return 0
    cjk = sum(1 for ch in text
              if 0xAC00 <= ord(ch) <= 0xD7A3 or 0x1100 <= ord(ch) <= 0x11FF or 0x3130 <= ord(ch) <= 0x318F
              or 0x3040 <= ord(ch) <= 0x30FF or 0x4E00 <= ord(ch) <= 0x9FFF or 0x3400 <= ord(ch) <= 0x4DBF)
    other = len(text) - cjk
    return max(1, round(cjk / 1.5 + other / 4.0))


def matches_any(value, patterns):
    if not patterns:
        return False
    val = str(value).replace('\\', '/')
    stripped = val.lstrip('./')
    for pat in patterns:
        p = str(pat).strip()
        if not p:
            continue
        if p.startswith('re:'):
            if re.search(p[3:], val):
                return True
        elif fnmatch.fnmatchcase(val, p) or fnmatch.fnmatchcase(stripped, p):
            return True
        elif p.endswith('/') and (val.startswith(p) or ('/' + p) in val):
            return True
        elif stripped == p.lstrip('./') or stripped.endswith('/' + p.lstrip('./')):
            return True
    return False


def load_config(path):
    try:
        cfg = load(path)
    except (OSError, ValueError) as exc:
        sys.exit(f'could not read config {path}: {exc}')
    if not isinstance(cfg, dict):
        sys.exit(f'config {path} must be a JSON object')
    return cfg


def match_ignore_link(rule, file_label, ref):
    if isinstance(rule, str):
        return matches_any(ref, [rule]) or matches_any(f"{file_label}:{ref}", [rule])
    if isinstance(rule, dict):
        ref_pat = str(rule.get('ref', '')).strip()
        if not ref_pat:
            return False
        ref_ok = (ref == ref_pat) if rule.get('exact') else (ref_pat == '*' or matches_any(ref, [ref_pat]))
        if not ref_ok:
            return False
        file_pat = rule.get('file')
        if file_pat:
            return matches_any(file_label, [file_pat])
        return True
    return False


def _match_rule_ref(rule, ref):
    ref_pat = str(rule.get('ref', '')).strip()
    if not ref_pat:
        return False
    if rule.get('exact'):
        return ref == ref_pat
    return ref_pat == '*' or matches_any(ref, [ref_pat])


def filter_tool_problems(tool, ignore_tools):
    """Apply string or conditional dict rules to one tool row; return (remaining_problems, dropped_entries)."""
    probs = list(tool.get('problems') or ())
    if not probs or not ignore_tools:
        return probs, []
    str_rules = [r for r in ignore_tools if isinstance(r, str)]
    dict_rules = [r for r in ignore_tools if isinstance(r, dict)]
    if str_rules and (matches_any(tool['key'], str_rules) or matches_any(tool['name'], str_rules)):
        return [], [dict(tool=tool['key'], ref=tool['name'], problem='all')]

    rem, dropped = [], []
    for p in probs:
        matched_rule = None
        matched_ref = None
        if p.startswith('data missing: '):
            target = p[14:]
            for r in dict_rules:
                if _match_rule_ref(r, target) and (not r.get('file') or matches_any(tool['key'], [r['file']])):
                    matched_rule, matched_ref = r, target
                    break
        elif p.startswith('data unchanged ') and ': ' in p:
            target = p.split(': ', 1)[1]
            for r in dict_rules:
                if _match_rule_ref(r, target) and (not r.get('file') or matches_any(tool['key'], [r['file']])):
                    matched_rule, matched_ref = r, target
                    break
        elif p == 'missing':
            for r in dict_rules:
                if _match_rule_ref(r, tool['name']) or _match_rule_ref(r, tool['key']):
                    file_pat = r.get('file')
                    if file_pat:
                        refs = tool.get('refs') or []
                        if refs and all(matches_any(u['file'], [file_pat]) for u in refs):
                            matched_rule, matched_ref = r, tool['name']
                            break
                    else:
                        matched_rule, matched_ref = r, tool['name']
                        break
        if matched_rule is not None:
            entry = dict(tool=tool['key'], ref=matched_ref, problem=p)
            if matched_rule.get('kind'):
                entry['kind'] = matched_rule['kind']
            if matched_rule.get('why'):
                entry['why'] = matched_rule['why']
            dropped.append(entry)
        else:
            rem.append(p)
    return rem, dropped


def _scope_dict_rule(rule, root_name):
    if not isinstance(rule, dict):
        return rule
    out = dict(rule)
    fp = out.get('file')
    if isinstance(fp, str) and fp and not fp.startswith('*') and not fp.startswith(root_name + '/'):
        out['file'] = root_name + '/' + fp.lstrip('./')
    return out


def resolve_config(roots, config_path=None, no_config=False):
    if config_path:
        if not os.path.isfile(config_path):
            sys.exit(f'config file not found: {config_path}')
        p = os.path.abspath(config_path)
        return load_config(p), p
    if no_config:
        return {}, None
    if len(roots) == 1:
        cand = os.path.join(os.path.abspath(roots[0]), '.harness-maze.json')
        if os.path.isfile(cand):
            return load_config(cand), cand
        return {}, None

    merged = {
        'include': [],
        'includes_by_root': {},
        'external': [],
        'ignore_links': [],
        'ignore_tools': [],
        'fail_on': [],
        'thresholds': {},
    }
    loaded_paths = []
    concepts_merged = {}
    has_concepts_dict = False
    for r in roots:
        abs_r = os.path.abspath(r)
        rname = os.path.basename(abs_r)
        cand = os.path.join(abs_r, '.harness-maze.json')
        if not os.path.isfile(cand):
            continue
        loaded_paths.append(cand)
        rcfg = load_config(cand)
        if rcfg.get('include'):
            merged['includes_by_root'][abs_r] = list(rcfg['include'])
        for spec in rcfg.get('external', []):
            lhs, eq, rhs = str(spec).partition('=')
            if eq and not os.path.isabs(rhs) and os.path.isfile(os.path.join(abs_r, rhs)):
                merged['external'].append(f"{lhs}={os.path.join(abs_r, rhs)}")
            else:
                merged['external'].append(spec)
        for rule in rcfg.get('ignore_links', []):
            merged['ignore_links'].append(_scope_dict_rule(rule, rname))
        for rule in rcfg.get('ignore_tools', []):
            merged['ignore_tools'].append(_scope_dict_rule(rule, rname))
        fo = rcfg.get('fail_on') or []
        if isinstance(fo, str):
            fo = [k.strip() for k in fo.split(',') if k.strip()]
        for k in fo:
            if k not in merged['fail_on']:
                merged['fail_on'].append(k)
        for opt_k in ('follow_depth', 'stale_days', 'active_days'):
            if opt_k not in merged and opt_k in rcfg and rcfg[opt_k] is not None:
                merged[opt_k] = rcfg[opt_k]
        if isinstance(rcfg.get('thresholds'), dict):
            merged['thresholds'].update(rcfg['thresholds'])
        if isinstance(rcfg.get('concepts'), dict):
            has_concepts_dict = True
            concepts_merged.update(rcfg['concepts'])
        elif isinstance(rcfg.get('concepts'), str) and 'concepts' not in merged:
            cpath = os.path.join(abs_r, rcfg['concepts'])
            if os.path.isfile(cpath):
                merged['concepts'] = cpath
    if has_concepts_dict:
        merged['concepts'] = concepts_merged
    if not loaded_paths:
        return {}, None
    return merged, loaded_paths


def config_label_from(roots, cfg_path):
    if not cfg_path:
        return None
    paths = cfg_path if isinstance(cfg_path, (list, tuple)) else [cfg_path]
    labels = []
    for cp in paths:
        lb = None
        for r in roots:
            rel = os.path.relpath(cp, os.path.abspath(r)).replace(os.sep, '/')
            if not rel.startswith('../'):
                lb = (os.path.basename(os.path.abspath(r)) + '/' + rel) if len(roots) > 1 else rel
                break
        labels.append(lb or cp)
    return ', '.join(labels)


def scan_claude_hooks(root, prefix, tools):
    """Check hook commands in .claude/settings.json and .gemini/settings.json without adding JSON to prose records."""
    count = 0
    for rel_cfg in ('.claude/settings.json', '.gemini/settings.json'):
        path = os.path.join(root, *rel_cfg.split('/'))
        if not os.path.isfile(path):
            continue
        try:
            data = load(path)
        except (OSError, ValueError):
            continue
        hooks = data.get('hooks') if isinstance(data, dict) else None
        if not isinstance(hooks, (dict, list)):
            continue
        label = prefix + rel_cfg
        for raw_cmd in _iter_hook_commands(hooks):
            count += 1
            cmd = re.sub(r'["\']?\$\{?CLAUDE_PROJECT_DIR\}?["\']?/', '', raw_cmd)
            for kind, name, args in tool_mentions(cmd, fenced=True):
                tools.add(kind, name, args, label, path, 1)
    return count


def _iter_hook_commands(obj):
    if isinstance(obj, dict):
        cmd = obj.get('command')
        if isinstance(cmd, str) and cmd.strip():
            yield cmd.strip()
        for v in obj.values():
            yield from _iter_hook_commands(v)
    elif isinstance(obj, list):
        for x in obj:
            yield from _iter_hook_commands(x)


def scan(roots, includes=(), concepts_path=None, dup_threshold=0.45, lexicon_path=None, follow_depth=3,
         follow_symlinks=True, externals=(), dates='git', stale_days=30, now=None, active_days=30,
         ignore_links=(), ignore_tools=(), concepts_dict=None, config_label=None,
         includes_by_root=None, session_paths=(), thresholds=None):
    roots = [os.path.abspath(r) for r in roots]
    multi = len(roots) > 1
    lex = load_lexicon(lexicon_path)
    files, index, dead_imports, symlinks, unfollowed, rels_by_root = [], set(), [], [], [], {}
    for r in roots:
        root_inc = list((includes_by_root or {}).get(r, ())) + list(includes)
        found, rels, di, links, unf = discover(r, root_inc, follow_depth, follow_symlinks)
        rels_by_root[r] = rels
        prefix = os.path.basename(r) + '/' if multi else ''
        for f in found:
            f['label'] = prefix + f['rel']
        files += found
        index |= rels
        dead_imports += [(prefix + rel, ln, ref) for rel, ln, ref in di]
        symlinks += [dict(l, dir=prefix + l['dir']) for l in links]
        unfollowed += [dict(file=prefix + a, line=ln, ref=prefix + b) for a, ln, b in unf]
    for spec in externals:
        name, _, path = spec.partition('=')
        name, _, layer = name.partition(':')
        if not name or not path or not os.path.isfile(path):
            sys.exit(f'--external needs NAME[:LAYER]=FILE with an existing file, got {spec!r}')
        files.append(dict(path=os.path.abspath(path), rel=None, layer=layer or 'auto', root=None,
                          text=read_text(path), label='ext:' + name, origin='external'))
    if not files:
        sys.exit('No instruction files found. Point at a repo root or add --include GLOB:LAYER.')

    concepts = dict(concepts_dict) if concepts_dict else (load(concepts_path) if concepts_path else {})
    tools = Tools(roots, multi, dates, stale_days, now)
    neighbours = tools.neighbours = named_neighbours([f['text'] for f in files], roots)
    path_of = {f['label']: f['path'] for f in files}
    hooks_checked = 0
    for r in roots:
        prefix = os.path.basename(r) + '/' if multi else ''
        hooks_checked += scan_claude_hooks(r, prefix, tools)
    recs, fsum = [], {}
    inline_ignored = 0
    for f in files:
        label, text = f['label'], f['text']
        x = fsum[label] = dict(layer=f['layer'], bytes=len(text.encode('utf-8')), chars=len(text),
                               est_tokens=est_tokens(text), lines=0,
                               directive=0, no_reason=0, unjudged=0, links=0, dead_links=0)
        for k in ('imported_by', 'linked_by', 'origin'):
            if f.get(k):
                x[k] = f[k]
        us = units(text)
        ign = _ignored_lines(text)
        for u in us:
            u['lang'] = script(u['text'])
        main_lang = file_language(us)
        latin = latin_language([u['text'] for u in us if u['lang'] == 'latin'])
        for u in us:
            lang = u['lang']
            if lang == 'latin':
                # A long unit is judged on its own words; a short one borrows the file's answer, and in
                # a file written mostly in another script a short Latin line is nearly always English.
                lang = unit_latin(u['text']) or ('en' if main_lang not in (None, 'latin') else latin)
            d, w = guess(u['text'], lang, lex)
            unit_ignored = any(ln in ign for ln in range(u['line'], u['end'] + 1))
            refs = []
            used = []
            if unit_ignored:
                inline_ignored += 1
            else:
                for m in LINK.finditer(u['text']):
                    ref = m.group(1) or m.group(2)
                    if re.match(r'https?:|mailto:', ref) or re.search(r'[*<>{}$]|\.\.\.', ref):
                        continue
                    ok = link_ok(ref, f['path'], roots, index)
                    if not ok and (is_placeholder_path(ref) or re.match(r'^\.[A-Za-z0-9_-]+\.[a-z0-9]+$', ref)):
                        continue
                    refs.append(dict(ref=ref, ok=ok, source='markdown' if m.group(2) else 'backtick'))
                for cmd in commands(u['text']):
                    for kind, name, args in tool_mentions(cmd):
                        k = tools.add(kind, name, args, label, f['path'], u['line'])
                        if k and k not in used:
                            used.append(k)
            uid = hashlib.sha1(f"{label}:{u['line']}:{u['text']}".encode('utf-8')).hexdigest()[:10]
            rec = dict(id=uid, file=label, layer=f['layer'], line=u['line'], end=u['end'], section=u['section'],
                       text=u['text'], lang=lang, directive=d, reason=w, by='lexicon', links=refs)
            if used:
                rec['tools'] = used
            if unit_ignored:
                rec['ignored'] = True
            recs.append(rec)
            x['links'] += len(refs)
            x['dead_links'] += sum(not r['ok'] for r in refs)
        for ln, line in fenced_lines(text):
            if ln in ign:
                continue
            for kind, name, args in tool_mentions(line, fenced=True):
                tools.add(kind, name, args, label, f['path'], ln)

    # Files kept as history (an archive folder, or a name like `x_archive_y.md` or `2026-01-31_y.md`) still
    # load when something links them, but their old paths, line numbers and repeated rules are not live drift.
    history = {f['label'] for f in files if f.get('rel') and HISTORY_RX.search(f['rel'])}
    for lb in history:
        fsum[lb]['history'] = True
    D = [r for r in recs if r['directive'] is not False and len(r['text']) > 25 and r['file'] not in history]
    dups, clusters = near_duplicates(D, dup_threshold)

    chits = {}
    for name, pat in concepts.items():
        hit = defaultdict(list)
        for r in recs:
            if re.search(pat, r['text'], re.I):
                hit[r['file']].append(r['line'])
        chits[name] = dict(hit)
    trows = tools.result()
    ignored_tools = 0
    ignored_tool_details = []
    if ignore_tools:
        for t in trows:
            if not t.get('problems'):
                continue
            orig_probs = list(t['problems'])
            rem, dropped = filter_tool_problems(t, ignore_tools)
            if dropped:
                t['ignored_problems'] = [d['problem'] for d in dropped] if len(dropped) < len(orig_probs) or dropped[0].get('problem') != 'all' else orig_probs
                for d_item in dropped:
                    if d_item.get('kind') or d_item.get('why'):
                        ignored_tool_details.append(d_item)
                t['problems'] = rem
                if not rem:
                    t['ignored'] = True
                    ignored_tools += 1

    raw_dead = [dict(file=r['file'], line=r['line'], ref=l['ref'], source=l.get('source', 'markdown'))
                for r in recs for l in r['links'] if not l['ok']]
    raw_dead += [dict(file=f, line=ln, ref=ref, source='import') for f, ln, ref in dead_imports]
    for f, _, _ in dead_imports:
        fsum[f]['links'] += 1
        fsum[f]['dead_links'] += 1
    dead, history_dead, outside, ignored_link_details = [], [], [], []
    ignored_links = 0
    for d in raw_dead:
        if d['file'] in history:
            history_dead.append(d)
            fsum[d['file']]['dead_links'] = max(0, fsum[d['file']]['dead_links'] - 1)
            continue
        matched_link_rule = None
        if ignore_links:
            for rule in ignore_links:
                if match_ignore_link(rule, d['file'], d['ref']):
                    matched_link_rule = rule
                    break
        if matched_link_rule is not None:
            ignored_links += 1
            fsum[d['file']]['dead_links'] = max(0, fsum[d['file']]['dead_links'] - 1)
            if isinstance(matched_link_rule, dict) and (matched_link_rule.get('kind') or matched_link_rule.get('why')):
                entry = dict(file=d['file'], line=d['line'], ref=d['ref'])
                if matched_link_rule.get('kind'):
                    entry['kind'] = matched_link_rule['kind']
                if matched_link_rule.get('why'):
                    entry['why'] = matched_link_rule['why']
                ignored_link_details.append(entry)
        elif (where := outside_link(d['ref'], d['source'], path_of[d['file']], roots, neighbours)) is not None:
            fsum[d['file']]['dead_links'] = max(0, fsum[d['file']]['dead_links'] - 1)
            outside.append(dict(d, found_in=where) if where else d)
        else:
            hint = closest_path_hint(d['ref'], index)
            if hint and hint != d['file']:
                d['hint'] = hint
            dead.append(d)

    hashes = {f['label']: sha(f['text']) for f in files}
    meta = dict(tool='harness-maze', tool_version=VERSION,
                options=dict(includes=sorted(includes), externals=sorted(s.partition('=')[0] for s in externals),
                             follow_depth=follow_depth, follow_symlinks=follow_symlinks, dup_threshold=dup_threshold,
                             concepts=sha(json.dumps(concepts, sort_keys=True))[:12] if concepts else None,
                             lexicon=sha(read_text(lexicon_path or os.path.join(HERE, 'lexicon.json')))[:12],
                             dates=dates, stale_days=stale_days),
                harness=sha('\n'.join(f'{k}:{v}' for k, v in sorted(hashes.items())))[:16],
                file_hashes=hashes, symlinks=symlinks, unfollowed=unfollowed)
    if config_label:
        meta['config'] = config_label
    if ignore_links or ignore_tools or inline_ignored:
        ig = dict(links=ignored_links, tools=ignored_tools)
        if inline_ignored:
            ig['inline'] = inline_ignored
        meta['ignored'] = ig
    if ignored_link_details or ignored_tool_details:
        meta['ignored_details'] = {}
        if ignored_link_details:
            meta['ignored_details']['links'] = ignored_link_details
        if ignored_tool_details:
            meta['ignored_details']['tools'] = ignored_tool_details
    if hooks_checked:
        meta['hooks_checked'] = hooks_checked
    by_label = {f['label']: f for f in files}
    lrefs = [x for x in drift.line_refs(recs, by_label, roots, rels_by_root, dates) if x['file'] not in history]
    att = drift.attention(recs, roots, multi, active_days) if dates == 'git' and active_days else None
    bns = bottlenecks.analyze(files, rels_by_root, recs, roots, multi=multi, thresholds=thresholds)
    meta['options']['active_days'] = active_days
    out = dict(meta=meta, summary={}, layers={}, files=fsum, dead_links=dead, duplicates=dups[:300],
               duplicate_pairs=len(dups), duplicate_clusters=clusters, concepts=chits,
               tools=trows, tool_forks=tool_forks(trows, recs, concepts), line_refs=lrefs,
               bottlenecks=bns, records=recs)
    if history:
        out['history'] = dict(files=sorted(history), dead_links=history_dead)
    if outside:
        out['outside_links'] = outside
    if att is not None:
        out['attention'] = att
    summarize(out)
    if session_paths:
        out['sessions'] = sessions.parse_sessions(session_paths, fsum, roots, tools_list=trows)
    return out


FIX_KIND = {'bottleneck': 'bottleneck', 'link': 'link', 'tool': 'tool', 'reasons': 'reasons in', 'path': 'path in prose'}
LAYER_ORDER = {'auto': 0, 'skill': 1, 'path': 2}


def fix_first(audit, limit=10):
    """What to repair first, ordered by what was shown to change agent behaviour (eval/RESULTS.md), then by reach.

    1 breaks:  a rule that never loads, a link or import that does not open, a command that cannot run.
    2 reasons: files with the most orders that give no reason, always-on files first.
    3 maybe:   a path in backticks that is not there. It may be an example or a file made later, so read it first.
    Size, repetition and attention stay out: they are worth reading, but no run showed they change what an agent does.
    """
    files = audit['files']
    depth = lambda label: LAYER_ORDER.get((files.get(label) or {}).get('layer'), 3)
    rows = []

    def add(tier, kind, what, refs, why):
        refs = sorted(refs, key=lambda x: (depth(x['file']), x['file'], x['line']))
        rows.append(dict(tier=tier, kind=kind, what=what, file=refs[0]['file'], line=refs[0]['line'],
                         count=len(refs), why=why))

    for b in audit.get('bottlenecks', []):
        if b.get('severity') == 'high':
            add(1, 'bottleneck', b['title'], [dict(file=b['file'], line=b.get('line', 1))], 'fails without an error')
    links = defaultdict(list)
    for d in audit.get('dead_links', []):
        links[(d.get('source') == 'backtick', d['ref'])].append(d)
    for (prose, ref), refs in links.items():
        if prose:
            add(3, 'path', ref, refs, 'not found, may be an example or made later')
        else:
            add(1, 'link', ref, refs, 'does not open')
    for t in audit.get('tools', []):
        broken = [p for p in t.get('problems') or () if p == 'missing' or p.startswith(('flag not', 'data missing'))]
        if broken and t.get('refs'):
            add(1, 'tool', t['key'], t['refs'], '; '.join(broken))
    for label, x in files.items():
        if x.get('no_reason') and x.get('layer') in LAYER_ORDER and not x.get('history'):
            first = next(r for r in audit['records'] if r['file'] == label and r['directive'] and not r['reason'])
            rows.append(dict(tier=2, kind='reasons', what=label, file=label, line=first['line'], count=x['no_reason'],
                             why=f"{x['no_reason']} of {x['directive']} orders give no reason"))
    rows.sort(key=lambda r: (r['tier'], depth(r['file']), -r['count'], r['file'], r['line'], r['what']))
    # Room for every tier: a long list of breaks must not hide that the always-on file gives no reasons.
    keep = [r for r in rows if r['tier'] == 1][:limit - 4]
    keep += [r for r in rows if r['tier'] == 2][:2]
    keep += [r for r in rows if r['tier'] == 3][:max(0, min(limit - len(keep), 5))]
    return keep


def summarize(audit):
    """(Re)compute per-file, per-layer and total counts from records. label.py calls this too."""
    recs, fsum = audit['records'], audit['files']
    for x in fsum.values():
        x.update(lines=0, directive=0, no_reason=0, unjudged=0)
    langs = defaultdict(int)
    unjudged_langs = defaultdict(int)
    unjudged_samples = []
    for r in recs:
        x = fsum[r['file']]
        x['lines'] += 1
        is_unj = r['directive'] is None
        x['unjudged'] += is_unj
        x['directive'] += bool(r['directive'])
        x['no_reason'] += bool(r['directive']) and not r['reason']
        if r.get('lang'):
            langs[r['lang']] += 1
            if is_unj:
                unjudged_langs[r['lang']] += 1
        if is_unj and len(unjudged_samples) < 40:
            unjudged_samples.append(dict(file=r['file'], line=r['line'], lang=r.get('lang'), text=r['text'][:140]))
    layers = defaultdict(lambda: dict(files=0, bytes=0, est_tokens=0, lines=0, directive=0, no_reason=0, unjudged=0))
    for x in fsum.values():
        L = layers[x['layer']]
        L['files'] += 1
        for k in ('bytes', 'est_tokens', 'lines', 'directive', 'no_reason', 'unjudged'):
            L[k] += x.get(k, 0)
    tot = lambda k: sum(x.get(k, 0) for x in fsum.values())
    by = defaultdict(int)
    for r in recs:
        by[r.get('by', 'lexicon')] += 1
    worded = sum(langs.values())
    unjudged = tot('unjudged')
    prev = audit.get('summary', {})
    audit['layers'] = dict(layers)
    auto_layer = layers.get('auto', {})
    audit['summary'] = dict(
        files=len(fsum), bytes=tot('bytes'), chars=tot('chars'), est_tokens=tot('est_tokens'),
        auto_bytes=auto_layer.get('bytes', 0), auto_est_tokens=auto_layer.get('est_tokens', 0),
        lines=len(recs),
        directive=tot('directive'), no_reason=tot('no_reason'),
        no_reason_pct=round(100 * tot('no_reason') / tot('directive')) if tot('directive') else 0,
        links=tot('links'), dead_links=len(audit['dead_links']),
        dead_links_sure=sum(d.get('source') != 'backtick' for d in audit['dead_links']),
        outside_links=len(audit.get('outside_links', [])),
        duplicate_pairs=audit.get('duplicate_pairs', len(audit.get('duplicates', []))),
        duplicate_clusters=audit.get('duplicate_clusters', 0),
        languages=dict(sorted(langs.items(), key=lambda kv: -kv[1])),
        unjudged=unjudged, unjudged_pct=round(100 * unjudged / worded) if worded else 0,
        unjudged_languages=dict(sorted(unjudged_langs.items(), key=lambda kv: (-kv[1], kv[0]))),
        tools=len(audit.get('tools', [])),
        tool_problems=sum(bool(t.get('problems')) for t in audit.get('tools', [])),
        tool_forks=len(audit.get('tool_forks', [])),
        line_refs=len(audit.get('line_refs', [])),
        stale_line_refs=sum(bool(x.get('problem')) for x in audit.get('line_refs', [])),
        attention_flags=sum(bool(x.get('flag')) for x in (audit.get('attention') or {}).get('folders', [])),
        bottlenecks=len(audit.get('bottlenecks', [])),
        bottlenecks_high=sum(b.get('severity') == 'high' for b in audit.get('bottlenecks', [])),
        # lexicon: word-list guess. reader: every unit judged by a reader. sample: see 'estimate'.
        method=prev.get('method', 'lexicon'))
    for k in ('estimate', 'lexicon_check'):
        if k in prev:
            audit['summary'][k] = prev[k]
    audit['fix_first'] = fix_first(audit)
    if unjudged_samples:
        audit['unjudged_units'] = unjudged_samples
    else:
        audit.pop('unjudged_units', None)
    return audit['summary']


def compute_baseline(audit, baseline_path):
    try:
        base = load(baseline_path)
    except (OSError, ValueError) as exc:
        sys.exit(f'could not read baseline {baseline_path}: {exc}')
    bs = base.get('summary') if isinstance(base, dict) else None
    if not isinstance(bs, dict):
        sys.exit(f'invalid baseline audit (missing summary): {baseline_path}')
    s = audit.get('summary', {})
    deltas = {}
    for k, val in s.items():
        if isinstance(val, int) and isinstance(bs.get(k), int):
            deltas[k] = val - bs[k]
    return dict(
        path=os.path.basename(baseline_path),
        tool_version=(base.get('meta') or {}).get('tool_version'),
        deltas=deltas,
    )


def check_fail_gates(audit, fail_str, regression_str):
    s = audit['summary']
    over = []
    keys = [k.strip() for k in (fail_str or '').split(',') if k.strip()]
    bad = [k for k in keys if k not in s or not isinstance(s[k], int)]
    if bad:
        sys.exit(f"--fail-on: unknown count {', '.join(bad)}")
    for k in keys:
        if s[k] > 0:
            over.append(f'{k}={s[k]}')

    reg_keys = [k.strip() for k in (regression_str or '').split(',') if k.strip()]
    if reg_keys:
        bl = audit.get('baseline')
        if not bl:
            sys.exit('--fail-on-regression requires --baseline AUDIT_JSON')
        deltas = bl.get('deltas') or {}
        bad_reg = [k for k in reg_keys if k not in s or not isinstance(s[k], int)]
        if bad_reg:
            sys.exit(f"--fail-on-regression: unknown count {', '.join(bad_reg)}")
        for k in reg_keys:
            d = deltas.get(k, 0)
            if d > 0:
                over.append(f'{k}=+{d} vs baseline')
    if over:
        print('fail: ' + ', '.join(over), file=sys.stderr)
        sys.exit(1)


def _fmt_delta(deltas, key):
    if deltas is None or key not in deltas:
        return ''
    d = deltas[key]
    if d > 0:
        return f' | +{d}'
    if d < 0:
        return f' | {d}'
    return ' | 0'


def format_markdown(audit):
    s = audit['summary']
    m = audit.get('meta', {})
    bl = audit.get('baseline')
    deltas = bl.get('deltas') if bl else None
    hdr = '| Metric | Value | vs baseline |' if deltas is not None else '| Metric | Value |'
    sep = '|---|---|---|' if deltas is not None else '|---|---|'
    fd = lambda k: _fmt_delta(deltas, k)
    lines = [
        f"## harness-maze audit ({m.get('tool_version', VERSION)})",
        '',
        hdr,
        sep,
        f"| Files / Rule units | {s['files']} files, {s['bytes'] / 1024:.1f} KB, {s['lines']} units |{fd('files')}",
        f"| Always-on (`auto`) | {s.get('auto_bytes', 0) / 1024:.1f} KB (~{s.get('auto_est_tokens', 0):,} est. tokens/turn) |{fd('auto_est_tokens')}",
        f"| Directives without a reason | {s['no_reason']} / {s['directive']} ({s['no_reason_pct']}%, {s.get('method', 'lexicon')}) |{fd('no_reason')}",
        f"| Dead links | {s['dead_links']} / {s['links']} ({s.get('dead_links_sure', 0)} sure, rest are paths in prose) |{fd('dead_links')}",
        f"| Tools with problems / forks | {s['tool_problems']} / {s['tools']} ({s['tool_forks']} forks) |{fd('tool_problems')}",
        f"| Line refs moved | {s['stale_line_refs']} / {s['line_refs']} |{fd('stale_line_refs')}",
        f"| Attention gaps | {s['attention_flags']} |{fd('attention_flags')}",
        f"| Maze bottlenecks | {s.get('bottlenecks', 0)} ({s.get('bottlenecks_high', 0)} high) |{fd('bottlenecks')}",
        f"| Near-duplicate pairs | {s['duplicate_pairs']} |{fd('duplicate_pairs')}",
    ]
    sess = audit.get('sessions')
    if sess:
        cov_delta = ' |' if deltas is not None else ''
        lines.append(
            f"| Actual session usage | {sess['coverage_pct']}% on-demand coverage ({sess['on_demand_matched']}/{sess['on_demand_total']} files across {sess['session_count']} sessions) |{cov_delta}"
        )
    if audit.get('fix_first'):
        lines += ['', '### Fix first']
        lines += [f"{i}. `{x['file']}:{x['line']}` {FIX_KIND[x['kind']]} `{x['what']}`: {x['why']}"
                  + (f" ({x['count']} places)" if x['kind'] != 'reasons' and x['count'] > 1 else '')
                  for i, x in enumerate(audit['fix_first'], 1)]
    bns = audit.get('bottlenecks', [])
    if bns:
        lines += ['', '### Maze bottlenecks']
        lines += [f"- **[{b['severity']}]** `{b['file']}:{b['line']}` ({b['kind']}): {b['title']} — {b['detail']}" for b in bns[:15]]
        if len(bns) > 15:
            lines.append(f"- ... and {len(bns) - 15} more")
    if audit.get('dead_links'):
        lines += ['', '### Dead links']
        for d in audit['dead_links'][:15]:
            hint_txt = f" *(did you mean `{d['hint']}`?)*" if d.get('hint') else ''
            src_txt = ' `[backtick]`' if d.get('source') == 'backtick' else ''
            lines.append(f"- `{d['file']}:{d['line']}` -> `{d['ref']}`{src_txt}{hint_txt}")
        if len(audit['dead_links']) > 15:
            lines.append(f"- ... and {len(audit['dead_links']) - 15} more")
    bad_tools = [t for t in audit.get('tools', []) if t.get('problems')]
    if bad_tools:
        lines += ['', '### Tools with problems']
        for t in bad_tools[:15]:
            refs = ', '.join(f"`{r['file']}:{r['line']}`" for r in t.get('refs', [])[:3])
            lines.append(f"- `{t['key']}`: {'; '.join(t['problems'])} ({refs})")
    stale = [x for x in audit.get('line_refs', []) if x.get('problem')]
    if stale:
        lines += ['', '### Line numbers that moved']
        lines += [f"- `{x['file']}:{x['line']}` -> `{x['ref']}` line {x['target_line']}: {x['problem']}" for x in stale[:15]]
    flagged = [f for f in (audit.get('attention') or {}).get('folders', []) if f.get('flag')]
    if flagged:
        lines += ['', '### Attention gaps']
        lines += [f"- `{f['folder']}`: {f['flag']} ({round(100 * f['commit_share'])}% commits vs {round(100 * f['mention_share'])}% mentions)" for f in flagged[:10]]
    if sess and (sess.get('signals') or sess.get('linked_failures')):
        lines += ['', '### Session behavior signals']
        for sig in sess.get('signals', []):
            lines.append(f"- **[{sig['severity']}]** {sig['title']}: {sig['rationale']}")
        for lf in sess.get('linked_failures', [])[:10]:
            cites = ', '.join(f"`{c}`" for c in lf.get('cited_by', [])[:3])
            lines.append(f"- Failed command `{lf['tool']}` ({lf['failures']}x, {lf['unrecovered']} unrecovered)" + (f" — cited by {cites}" if cites else ''))
    return '\n'.join(lines)


def format_sarif(audit):
    rules = {
        'dead_link': {'id': 'HM001', 'name': 'DeadLink', 'shortDescription': {'text': 'Link points to a missing file'}},
        'tool_problem': {'id': 'HM002', 'name': 'ToolProblem', 'shortDescription': {'text': 'Referenced script, flag or data file has a problem'}},
        'stale_line_ref': {'id': 'HM003', 'name': 'StaleLineRef', 'shortDescription': {'text': 'Line number reference may have drifted'}},
        'attention_gap': {'id': 'HM004', 'name': 'AttentionGap', 'shortDescription': {'text': 'Code folder commits and harness mentions diverge'}},
        'maze_bottleneck': {'id': 'HM005', 'name': 'MazeBottleneck', 'shortDescription': {'text': 'Silent routing, scoping, budget, import or anchor bottleneck'}},
    }
    results = []

    def loc(file_label, line):
        return [{'physicalLocation': {'artifactLocation': {'uri': str(file_label)},
                                      'region': {'startLine': max(1, int(line or 1))}}}]

    for d in audit.get('dead_links', []):
        lvl = 'note' if d.get('source') == 'backtick' else 'warning'
        msg = f"Dead link: {d['ref']}" + (f" (did you mean: {d['hint']})" if d.get('hint') else '')
        results.append({'ruleId': 'HM001', 'level': lvl,
                        'message': {'text': msg},
                        'locations': loc(d['file'], d['line'])})
    for t in audit.get('tools', []):
        if not t.get('problems'):
            continue
        ref = (t.get('refs') or [{'file': t['key'], 'line': 1}])[0]
        results.append({'ruleId': 'HM002', 'level': 'warning',
                        'message': {'text': f"Tool {t['key']}: {'; '.join(t['problems'])}"},
                        'locations': loc(ref['file'], ref['line'])})
    for x in audit.get('line_refs', []):
        if not x.get('problem'):
            continue
        results.append({'ruleId': 'HM003', 'level': 'note',
                        'message': {'text': f"{x['ref']} line {x['target_line']}: {x['problem']}"},
                        'locations': loc(x['file'], x['line'])})
    for f in (audit.get('attention') or {}).get('folders', []):
        if not f.get('flag'):
            continue
        results.append({'ruleId': 'HM004', 'level': 'note',
                        'message': {'text': f"{f['folder']}: {f['flag']} ({f['commits']} commits, {f['mentions']} mentions)"},
                        'locations': loc(f['folder'], 1)})
    sev_map = {'high': 'error', 'medium': 'warning', 'low': 'note'}
    for b in audit.get('bottlenecks', []):
        results.append({'ruleId': 'HM005', 'level': sev_map.get(b.get('severity'), 'warning'),
                        'message': {'text': f"[{b['kind']}] {b['title']}: {b['detail']}"},
                        'locations': loc(b['file'], b.get('line', 1))})

    return json.dumps({
        '$schema': 'https://json.schemastore.org/sarif-2.1.0.json',
        'version': '2.1.0',
        'runs': [{
            'tool': {'driver': {'name': 'harness-maze',
                                'version': audit.get('meta', {}).get('tool_version', VERSION),
                                'informationUri': 'https://github.com/Paper-Lantern/harness-maze',
                                'rules': list(rules.values())}},
            'results': results,
        }],
    }, ensure_ascii=False, indent=2)


def main():
    # Windows pipes default to the ANSI code page (cp949, cp1252...): printing a non-ASCII report crashed.
    for _s in (sys.stdout, sys.stderr):
        if hasattr(_s, 'reconfigure'):
            _s.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('roots', nargs='+')
    ap.add_argument('-o', '--out', default=None, help='output audit JSON path (default: audit.json for summary format)')
    ap.add_argument('--config', help='path to .harness-maze.json')
    ap.add_argument('--no-config', action='store_true', help='ignore .harness-maze.json in the repo root')
    ap.add_argument('--format', choices=('summary', 'json', 'markdown', 'sarif'), default='summary',
                    help='stdout output format (default: one-line summary)')
    ap.add_argument('--markdown-out', help='also write Markdown report to this file in the same pass')
    ap.add_argument('--sarif-out', help='also write SARIF report to this file in the same pass')
    ap.add_argument('--baseline', help='previous audit.json to compute deltas against')
    ap.add_argument('--fail-on-regression', default=None, metavar='KEY[,KEY...]',
                    help='exit 1 if any of these summary counts increased vs --baseline')
    ap.add_argument('--sessions', action='append', default=[], metavar='PATH',
                    help='session log file or directory (.jsonl/.json) to overlay actual read counts')
    ap.add_argument('--include', action='append', default=[], help='extra files as GLOB:LAYER')
    ap.add_argument('--concepts', help='JSON {"rule name": "regex"} to count repetition')
    ap.add_argument('--dup-threshold', type=float, default=0.45)
    ap.add_argument('--lexicon', help='word lists to use instead of the bundled lexicon.json')
    ap.add_argument('--external', action='append', default=[], metavar='NAME[:LAYER]=FILE',
                    help='instructions that live outside the repo (platform or project text saved to a file)')
    ap.add_argument('--follow-depth', type=int, default=None, help='how many links deep to follow docs (0: do not follow)')
    ap.add_argument('--no-follow-symlinks', action='store_true', help='list symlinked folders but do not read them')
    ap.add_argument('--dates', choices=('git', 'mtime', 'off'), default='git',
                    help='how to date tools and their data files (off: reproducible output)')
    ap.add_argument('--stale-days', type=int, default=None, help='a data file a tool reads is stale after this many days')
    ap.add_argument('--active-days', type=int, default=None,
                    help='window for "where the work is": commits per code folder over this many days (0: skip)')
    ap.add_argument('--fail-on', default=None, metavar='KEY[,KEY...]',
                    help='exit 1 if any of these summary counts is above zero, for CI: dead_links, dead_links_sure, tool_problems, '
                         'tool_forks, stale_line_refs, attention_flags, duplicate_pairs, bottlenecks, bottlenecks_high')
    ap.add_argument('--version', action='version', version=f'harness-maze {VERSION}')
    a = ap.parse_args()
    for r in a.roots:
        if not os.path.isdir(r):
            sys.exit(f'not a directory: {r}')

    cfg, cfg_path = resolve_config(a.roots, a.config, a.no_config)
    cfg_dir = os.path.dirname(cfg_path) if isinstance(cfg_path, str) else None
    cfg_label = config_label_from(a.roots, cfg_path)

    includes = list(cfg.get('include', [])) + list(a.include)
    includes_by_root = cfg.get('includes_by_root') or None
    externals = list(cfg.get('external', [])) + list(a.external)
    if cfg_dir and cfg.get('external'):
        fixed_ext = []
        for spec in externals:
            lhs, eq, rhs = spec.partition('=')
            if eq and not os.path.isabs(rhs) and not os.path.isfile(rhs) and os.path.isfile(os.path.join(cfg_dir, rhs)):
                fixed_ext.append(f"{lhs}={os.path.join(cfg_dir, rhs)}")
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

    out = scan(a.roots, includes, concepts_path, a.dup_threshold, a.lexicon, follow_depth,
               not a.no_follow_symlinks, externals, a.dates, stale_days, active_days=active_days,
               ignore_links=ignore_links, ignore_tools=ignore_tools, concepts_dict=concepts_dict,
               config_label=cfg_label, includes_by_root=includes_by_root, session_paths=a.sessions,
               thresholds=thresholds)
    if a.baseline:
        out['baseline'] = compute_baseline(out, a.baseline)
    out_path = a.out if a.out is not None else ('audit.json' if a.format == 'summary' else None)
    if out_path:
        with open(out_path, 'w', encoding='utf-8') as fh:
            json.dump(out, fh, ensure_ascii=False, indent=1)
    if a.markdown_out:
        with open(a.markdown_out, 'w', encoding='utf-8') as fh:
            fh.write(format_markdown(out) + '\n')
    if a.sarif_out:
        with open(a.sarif_out, 'w', encoding='utf-8') as fh:
            fh.write(format_sarif(out) + '\n')
    s = out['summary']
    if a.format == 'json':
        print(json.dumps(out, ensure_ascii=False, indent=1))
    elif a.format == 'markdown':
        print(format_markdown(out))
    elif a.format == 'sarif':
        print(format_sarif(out))
    else:
        print(f"harness-maze {VERSION}: {s['files']} files, {s['bytes']/1024:.1f} KB, {s['lines']} rule units, {s['directive']} directives, "
              f"{s['no_reason']} without a reason ({s['no_reason_pct']}%, word-list guess), "
              f"{s['dead_links']}/{s['links']} dead links ({s['dead_links_sure']} sure), {s['duplicate_pairs']} near-duplicate pairs, "
              f"{s['tool_problems']}/{s['tools']} tools with a problem, {s['tool_forks']} tool forks, "
              f"{s['stale_line_refs']}/{s['line_refs']} line refs moved, {s['attention_flags']} attention gaps, "
              f"{s.get('bottlenecks', 0)} bottlenecks -> {out_path}")
        for i, x in enumerate(out['fix_first'][:5], 1):
            print(f"  fix {i}: {x['file']}:{x['line']} {FIX_KIND[x['kind']]} {x['what']}: {x['why']}")
    m = out['meta']
    for l in m['symlinks']:
        print(f"symlinked folder {l['dir']} -> {l['to']}: {'read' if l['followed'] else 'NOT read (--no-follow-symlinks)'}",
              file=sys.stderr)
    if m['unfollowed']:
        print(f"note: {len(m['unfollowed'])} linked docs not read (deeper than --follow-depth {follow_depth})",
              file=sys.stderr)
    if s['unjudged']:
        ul = s.get('unjudged_languages') or {}
        detail = ', '.join(f'{k}: {v}' for k, v in ul.items()) if ul else ', '.join(k for k in s['languages'] if k not in load_lexicon(a.lexicon))
        print(f"note: {s['unjudged']} units ({s['unjudged_pct']}%) are in a language with no word list "
              f"({detail}). They are not counted above. Run label.py so a reader judges them.", file=sys.stderr)
    check_fail_gates(out, fail_str, reg_str)


if __name__ == '__main__':
    main()
