#!/usr/bin/env python3
"""harness-maze scan: read every instruction file an agent receives and measure it as data.

Usage:
  python3 scan.py <repo-root> [<repo-root> ...] [-o audit.json]
                  [--include GLOB:LAYER ...] [--concepts concepts.json]

Layers describe *when* the agent sees a file:
  auto   - attached to every turn (root CLAUDE.md, AGENTS.md, rules with no path filter, @imports)
  path   - attached when a matching file is opened (nested CLAUDE.md, path-scoped rules)
  skill  - loaded when a skill, command or subagent is invoked
  read   - read only when something points to it (docs you pass with --include)
  memory - recalled memory files (pass with --include)

What is structural here works in any language: file discovery, splitting text into rule
units, link checking, near-duplicate search. What is semantic (is this unit an order? does
it say why?) is only *guessed* by the word lists in lexicon.json, for the languages listed
there. The guess is a first pass. label.py replaces it with a reader's judgement and puts
an error bar on the result; see SKILL.md step 2.

Standard library only.
"""
import argparse, hashlib, json, os, re, sys, unicodedata
from collections import defaultdict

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
    ('skills/**/SKILL.md', 'skill'), ('plugins/*/skills/**/SKILL.md', 'skill'),
    ('.claude/agents/**/*.md', 'skill'), ('.claude/commands/**/*.md', 'skill'),
]

LINK_EXT = r"(?:md|mdc|mdx|rst|txt|py|mjs|cjs|js|jsx|ts|tsx|json|sh|yml|yaml|toml|html|css|rs|go|rb|java|kt|swift|c|h|cpp|cs|sql)"
LINK = re.compile(r"`([A-Za-z0-9_.@/\-]+\." + LINK_EXT + r")`"
                  r"|\]\(([^)#\s]+?\." + LINK_EXT + r")(?:#[^)]*)?\)")
IMPORT = re.compile(r"(?:^|(?<=\s))@((?:~/|\.{1,2}/|/)?[A-Za-z0-9_.\-/]+)")
LIST_ITEM = re.compile(r'^(\s*)(?:[-*+]|\d+[.)])\s+(?:\[[ xX]\]\s+)?')
FENCE = re.compile(r'^\s*(```|~~~)')
TABLE_SEP = re.compile(r'^\|?[\s:|-]+\|[\s:|-]*$')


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



def walk(root):
    """Every file under root as a posix relative path, never descending into SKIP_DIRS."""
    rels = []
    for d, dirs, names in os.walk(root):
        dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS)
        base = os.path.relpath(d, root)
        for n in sorted(names):
            rels.append(n if base == '.' else (base + '/' + n).replace(os.sep, '/'))
    return rels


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


def discover(root, includes):
    rels = walk(root)
    found, seen = [], set()

    def add(rel, layer, via=None):
        path = os.path.join(root, *rel.split('/'))
        rp = os.path.realpath(path)
        if rp in seen or not os.path.isfile(path):
            return None
        seen.add(rp)
        text = read_text(path)
        f = dict(path=path, rel=rel, layer=rule_layer(rel, text, layer), root=root, text=text)
        if via:
            f['imported_by'] = via
        found.append(f)
        return f

    for pattern, layer in DEFAULT_SOURCES:
        rx = glob_re(pattern)
        for rel in rels:
            if rx.match(rel):
                add(rel, layer)
    for spec in includes:
        pattern, _, layer = spec.rpartition(':')
        if not pattern:
            sys.exit(f'--include needs GLOB:LAYER, got {spec!r}')
        if os.path.isabs(pattern):
            pattern = os.path.relpath(pattern, root)
        rx = glob_re(pattern.replace(os.sep, '/'))
        for rel in rels:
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
            if os.path.isfile(target) and os.path.realpath(target).startswith(os.path.realpath(root) + os.sep):
                rel = os.path.relpath(target, root).replace(os.sep, '/')
                g = add(rel, f['layer'], via=f['rel']) if depth[id(f)] < 5 else None
                if g:
                    depth[id(g)] = depth[id(f)] + 1
                    queue.append(g)
            elif re.search(r'\.(md|mdc|txt)$', ref) and not os.path.isfile(target):
                dead_imports.append((f['rel'], ln, '@' + ref))
    return found, set(rels), dead_imports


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

EN_WORDS = set('the to of and with that this you your when from are if by must should never always'
               ' before after into can any only not use for is it be'.split())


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
    """English or not, decided once per file from its Latin-script units. Short imperative lines
    ("Add debug prints") carry no function words, so a per-line test would misjudge them."""
    words = re.findall(r"[a-zà-ÿ']+", re.sub(r'`[^`]*`|\]\([^)]*\)|https?://\S+', ' ', ' '.join(texts)).lower())
    if len(words) < 40:
        return 'en'      # too little to tell; stray Latin lines in a non-Latin file are usually English
    return 'en' if sum(w in EN_WORDS for w in words) / len(words) >= 0.08 else 'latin-other'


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

def link_ok(ref, file_path, roots, index):
    if os.path.isabs(ref) and len(ref) > 1 and not ref.startswith('//'):
        ref = ref.lstrip('/')
    cands = [os.path.normpath(os.path.join(os.path.dirname(file_path), ref))]
    cands += [os.path.normpath(os.path.join(r, ref)) for r in roots]
    if any(os.path.exists(c) for c in cands):
        return True
    # `package.json` or `src/x.ts` written from memory of some subfolder: alive if any file ends that way.
    tail = os.path.normpath(ref).replace(os.sep, '/').lstrip('./')
    return any(rel == tail or rel.endswith('/' + tail) for rel in index) if tail else False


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


# ---------- main ----------

def scan(roots, includes=(), concepts_path=None, dup_threshold=0.45, lexicon_path=None):
    roots = [os.path.abspath(r) for r in roots]
    multi = len(roots) > 1
    lex = load_lexicon(lexicon_path)
    files, index, dead_imports = [], set(), []
    for r in roots:
        found, rels, di = discover(r, includes)
        prefix = os.path.basename(r) + '/' if multi else ''
        for f in found:
            f['label'] = prefix + f['rel']
        files += found
        index |= rels
        dead_imports += [(prefix + rel, ln, ref) for rel, ln, ref in di]
    if not files:
        sys.exit('No instruction files found. Point at a repo root or add --include GLOB:LAYER.')

    recs, fsum = [], {}
    for f in files:
        label, text = f['label'], f['text']
        x = fsum[label] = dict(layer=f['layer'], bytes=len(text.encode('utf-8')), chars=len(text), lines=0,
                               directive=0, no_reason=0, unjudged=0, links=0, dead_links=0)
        if f.get('imported_by'):
            x['imported_by'] = f['imported_by']
        us = units(text)
        for u in us:
            u['lang'] = script(u['text'])
        latin = latin_language([u['text'] for u in us if u['lang'] == 'latin'])
        for u in us:
            lang = latin if u['lang'] == 'latin' else u['lang']
            d, w = guess(u['text'], lang, lex)
            refs = []
            for m in LINK.finditer(u['text']):
                ref = m.group(1) or m.group(2)
                if re.match(r'https?:|mailto:', ref) or re.search(r'[*<>{}$]|\.\.\.', ref):
                    continue
                refs.append(dict(ref=ref, ok=link_ok(ref, f['path'], roots, index)))
            uid = hashlib.sha1(f"{label}:{u['line']}:{u['text']}".encode('utf-8')).hexdigest()[:10]
            recs.append(dict(id=uid, file=label, layer=f['layer'], line=u['line'], end=u['end'], section=u['section'],
                             text=u['text'], lang=lang, directive=d, reason=w, by='lexicon', links=refs))
            x['links'] += len(refs)
            x['dead_links'] += sum(not r['ok'] for r in refs)

    D = [r for r in recs if r['directive'] is not False and len(r['text']) > 25]
    dups, clusters = near_duplicates(D, dup_threshold)

    concepts = {}
    if concepts_path:
        for name, pat in load(concepts_path).items():
            hit = defaultdict(list)
            for r in recs:
                if re.search(pat, r['text'], re.I):
                    hit[r['file']].append(r['line'])
            concepts[name] = dict(hit)

    dead = [dict(file=r['file'], line=r['line'], ref=l['ref']) for r in recs for l in r['links'] if not l['ok']]
    dead += [dict(file=f, line=ln, ref=ref) for f, ln, ref in dead_imports]
    for f, _, _ in dead_imports:
        fsum[f]['links'] += 1
        fsum[f]['dead_links'] += 1
    out = dict(summary={}, layers={}, files=fsum, dead_links=dead, duplicates=dups[:300],
               duplicate_pairs=len(dups), duplicate_clusters=clusters, concepts=concepts, records=recs)
    summarize(out)
    return out


def summarize(audit):
    """(Re)compute per-file, per-layer and total counts from records. label.py calls this too."""
    recs, fsum = audit['records'], audit['files']
    for x in fsum.values():
        x.update(lines=0, directive=0, no_reason=0, unjudged=0)
    langs = defaultdict(int)
    for r in recs:
        x = fsum[r['file']]
        x['lines'] += 1
        x['unjudged'] += r['directive'] is None
        x['directive'] += bool(r['directive'])
        x['no_reason'] += bool(r['directive']) and not r['reason']
        if r.get('lang'):
            langs[r['lang']] += 1
    layers = defaultdict(lambda: dict(files=0, bytes=0, lines=0, directive=0, no_reason=0, unjudged=0))
    for x in fsum.values():
        L = layers[x['layer']]
        L['files'] += 1
        for k in ('bytes', 'lines', 'directive', 'no_reason', 'unjudged'):
            L[k] += x[k]
    tot = lambda k: sum(x[k] for x in fsum.values())
    by = defaultdict(int)
    for r in recs:
        by[r.get('by', 'lexicon')] += 1
    worded = sum(langs.values())
    unjudged = tot('unjudged')
    prev = audit.get('summary', {})
    audit['layers'] = dict(layers)
    audit['summary'] = dict(
        files=len(fsum), bytes=tot('bytes'), chars=tot('chars'), lines=len(recs),
        directive=tot('directive'), no_reason=tot('no_reason'),
        no_reason_pct=round(100 * tot('no_reason') / tot('directive')) if tot('directive') else 0,
        links=tot('links'), dead_links=len(audit['dead_links']),
        duplicate_pairs=audit.get('duplicate_pairs', len(audit.get('duplicates', []))),
        duplicate_clusters=audit.get('duplicate_clusters', 0),
        languages=dict(sorted(langs.items(), key=lambda kv: -kv[1])),
        unjudged=unjudged, unjudged_pct=round(100 * unjudged / worded) if worded else 0,
        # lexicon: word-list guess. reader: every unit judged by a reader. sample: see 'estimate'.
        method=prev.get('method', 'lexicon'))
    for k in ('estimate', 'lexicon_check'):
        if k in prev:
            audit['summary'][k] = prev[k]
    return audit['summary']


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('roots', nargs='+')
    ap.add_argument('-o', '--out', default='audit.json')
    ap.add_argument('--include', action='append', default=[], help='extra files as GLOB:LAYER')
    ap.add_argument('--concepts', help='JSON {"rule name": "regex"} to count repetition')
    ap.add_argument('--dup-threshold', type=float, default=0.45)
    ap.add_argument('--lexicon', help='word lists to use instead of the bundled lexicon.json')
    a = ap.parse_args()
    for r in a.roots:
        if not os.path.isdir(r):
            sys.exit(f'not a directory: {r}')
    out = scan(a.roots, a.include, a.concepts, a.dup_threshold, a.lexicon)
    with open(a.out, 'w', encoding='utf-8') as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    s = out['summary']
    print(f"{s['files']} files, {s['bytes']/1024:.1f} KB, {s['lines']} rule units, {s['directive']} directives, "
          f"{s['no_reason']} without a reason ({s['no_reason_pct']}%, word-list guess), "
          f"{s['dead_links']}/{s['links']} dead links, {s['duplicate_pairs']} near-duplicate pairs -> {a.out}")
    if s['unjudged']:
        print(f"note: {s['unjudged']} units ({s['unjudged_pct']}%) are in a language with no word list "
              f"({', '.join(k for k in s['languages'] if k not in load_lexicon(a.lexicon))}). "
              f"They are not counted above. Run label.py so a reader judges them.", file=sys.stderr)


if __name__ == '__main__':
    main()
