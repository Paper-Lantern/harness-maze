#!/usr/bin/env python3
"""harness-maze scan: read every instruction file an agent receives and measure it as data.

Usage:
  python3 scan.py <repo-root> [<repo-root> ...] [-o audit.json]
                  [--include GLOB:LAYER ...] [--concepts concepts.json]

Layers describe *when* the agent sees a file:
  auto   - attached to every turn (CLAUDE.md, AGENTS.md, ...)
  path   - attached when a matching file is opened (.claude/rules, .cursor/rules)
  skill  - loaded when a skill is invoked (SKILL.md)
  read   - read only when something points to it (docs you pass with --include)
  memory - recalled memory files (pass with --include)

Standard library only. The directive / reason split is a regex estimate (English + Korean):
treat numbers as a direction, not a verdict.
"""
import argparse, glob, json, os, re, sys
from collections import defaultdict

SKIP_DIRS = {'.git', 'node_modules', '.venv', 'venv', 'dist', 'build', '__pycache__', '.next'}

# (glob relative to root, layer)
DEFAULT_SOURCES = [
    ('CLAUDE.md', 'auto'), ('AGENTS.md', 'auto'), ('GEMINI.md', 'auto'),
    ('.github/copilot-instructions.md', 'auto'), ('.claude/CLAUDE.md', 'auto'),
    ('**/CLAUDE.md', 'auto'), ('**/AGENTS.md', 'auto'),
    ('.claude/rules/**/*.md', 'path'), ('.cursor/rules/**/*.mdc', 'path'),
    ('.claude/skills/*/SKILL.md', 'skill'), ('skills/*/SKILL.md', 'skill'),
    ('plugins/*/skills/*/SKILL.md', 'skill'), ('.claude/agents/*.md', 'skill'),
    ('.claude/output-styles/*.md', 'auto'), ('CLAUDE.local.md', 'auto'),
    ('.cursorrules', 'auto'), ('.windsurfrules', 'auto'), ('.claude/commands/**/*.md', 'skill'),
]

# A line that tells the agent to do or not do something.
DIRECTIVE = re.compile(
    r"\b(must|never|always|do not|don't|should|shall|required?|only|avoid|make sure|ensure|"
    r"prefer|forbidden|not allowed|need to|have to|no more than|at most|at least)\b"
    r"|^(?:[-*+]|\d+[.)])?\s*(?:\*\*)?(use|run|ask|wait|stop|merge|push|commit|write|read|keep|follow|"
    r"check|put|add|open|call|create|update|delete|leave|tell|post|reply|save|record|mark|close|"
    r"start|end|send|link|name|give|load|skip|treat|report|confirm|verify|bump|tag|take|watch|flag|"
    r"pick|list|look|set|install|test|review|move|remove|rename|set up)\b"
    r"|^(?:[-*+]|\d+[.)])?\s*(?:if|when|unless|whenever)\b[^,]*,"
    r"|(한다|않는다|말라|마라|금지|반드시|하지 말|안 된다|쓴다|둔다|적는다|묻는다|올린다|따른다|연다|"
    r"읽는다|닫는다|붙인다|남긴다|돌린다|고친다|멈춘다|넘긴다|맡긴다|본다|준다|만든다|지운다|"
    r"확인한다|받는다|보낸다|정한다|먼저|하라|할 것|해야)", re.I)
# A line that also says why.
REASON = re.compile(
    r"\b(because|since|so that|otherwise|in order to|to avoid|to prevent|why|reason|"
    r"incident|lesson|caused|broke|so we|which means|this keeps|this avoids)\b"
    r"|(까닭|때문|이유|그래서|탓|사고|실수|교훈|원인|근거|목적|위해|하려고|라서|니까|므로)"
    r"|\(see ", re.I)
LINK = re.compile(r"`([A-Za-z0-9_./\-]+\.(?:md|mdc|py|mjs|js|ts|json|sh|yml|yaml|toml|html))`"
                  r"|\]\(([^)#\s]+?\.(?:md|mdc|py|mjs|js|ts|json|sh|yml|yaml|toml|html))(?:#[^)]*)?\)")
FRONTMATTER_KEY = re.compile(r'^(name|description|title|tags|paths|globs|alwaysApply|metadata|type|version|model|tools|allowed-tools):')


def discover(root, includes):
    found, seen = [], set()
    def add(path, layer):
        rp = os.path.realpath(path)
        if rp in seen or not os.path.isfile(path):
            return
        if any(part in SKIP_DIRS for part in os.path.relpath(path, root).split(os.sep)):
            return
        seen.add(rp)
        found.append(dict(path=path, rel=os.path.relpath(path, root), layer=layer, root=root))
    for pattern, layer in DEFAULT_SOURCES:
        for p in sorted(glob.glob(os.path.join(root, pattern), recursive=True)):
            add(p, layer)
    for spec in includes:
        pattern, _, layer = spec.rpartition(':')
        if not pattern:
            sys.exit(f'--include needs GLOB:LAYER, got {spec!r}')
        base = pattern if os.path.isabs(pattern) else os.path.join(root, pattern)
        for p in sorted(glob.glob(base, recursive=True)):
            add(p, layer)
    return found


def rule_lines(text):
    """Yield (line_no, text) for lines that carry content (skip code, headings, frontmatter keys)."""
    in_code = in_front = False
    for i, raw in enumerate(text.split('\n'), 1):
        s = raw.strip()
        if i == 1 and s == '---':
            in_front = True
            continue
        if in_front:
            if s == '---':
                in_front = False
            continue
        if s.startswith('```'):
            in_code = not in_code
            continue
        if in_code or not s or s.startswith('#') or s == '---' or re.match(r'^\|[-: |]+\|$', s):
            continue
        if FRONTMATTER_KEY.match(s):
            continue
        yield i, s


def resolve(ref, file_path, roots):
    cands = [os.path.normpath(os.path.join(os.path.dirname(file_path), ref))]
    cands += [os.path.normpath(os.path.join(r, ref.lstrip('/'))) for r in roots]
    return any(os.path.exists(c) for c in cands)


def grams(s):
    s = re.sub(r"[`*|()\[\]「」:·,.\-\s]", '', s.lower())
    return {s[i:i + 3] for i in range(len(s) - 2)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('roots', nargs='+')
    ap.add_argument('-o', '--out', default='audit.json')
    ap.add_argument('--include', action='append', default=[], help='extra files as GLOB:LAYER')
    ap.add_argument('--concepts', help='JSON {"rule name": "regex"} to count repetition')
    ap.add_argument('--dup-threshold', type=float, default=0.45)
    a = ap.parse_args()
    roots = [os.path.abspath(r) for r in a.roots]
    multi = len(roots) > 1

    files = []
    for r in roots:
        files += discover(r, a.include)
    if not files:
        sys.exit('No instruction files found. Point at a repo root or add --include GLOB:LAYER.')

    recs, fsum = [], {}
    for f in files:
        label = (os.path.basename(f['root']) + '/' if multi else '') + f['rel']
        f['label'] = label
        text = open(f['path'], encoding='utf-8', errors='replace').read()
        fsum[label] = dict(layer=f['layer'], bytes=len(text.encode('utf-8')), lines=0,
                           directive=0, no_reason=0, links=0, dead_links=0)
        for ln, s in rule_lines(text):
            d, w = bool(DIRECTIVE.search(s)), bool(REASON.search(s))
            refs = []
            for m in LINK.finditer(s):
                ref = m.group(1) or m.group(2)
                if ref.startswith('http') or '*' in ref or '<' in ref:
                    continue
                refs.append(dict(ref=ref, ok=resolve(ref, f['path'], roots)))
            recs.append(dict(file=label, layer=f['layer'], line=ln, text=s, directive=d, reason=w, links=refs))
            x = fsum[label]
            x['lines'] += 1
            x['directive'] += d
            x['no_reason'] += d and not w
            x['links'] += len(refs)
            x['dead_links'] += sum(not r['ok'] for r in refs)

    # Near-duplicate directive lines in different files: the seed of most contradictions.
    D = [r for r in recs if r['directive'] and len(r['text']) > 25]
    G = [grams(r['text']) for r in D]
    dups = []
    for i in range(len(D)):
        for j in range(i + 1, len(D)):
            if D[i]['file'] == D[j]['file'] or not (G[i] & G[j]):
                continue
            jac = len(G[i] & G[j]) / len(G[i] | G[j])
            if jac >= a.dup_threshold:
                dups.append(dict(score=round(jac, 2),
                                 a=dict(file=D[i]['file'], line=D[i]['line'], text=D[i]['text'][:160]),
                                 b=dict(file=D[j]['file'], line=D[j]['line'], text=D[j]['text'][:160])))
    dups.sort(key=lambda d: -d['score'])

    concepts = {}
    if a.concepts:
        for name, pat in json.load(open(a.concepts, encoding='utf-8')).items():
            hit = defaultdict(list)
            for r in recs:
                if re.search(pat, r['text'], re.I):
                    hit[r['file']].append(r['line'])
            concepts[name] = dict(hit)

    layers = defaultdict(lambda: dict(files=0, bytes=0, lines=0, directive=0, no_reason=0))
    for label, x in fsum.items():
        L = layers[x['layer']]
        L['files'] += 1
        for k in ('bytes', 'lines', 'directive', 'no_reason'):
            L[k] += x[k]

    dead = [dict(file=r['file'], line=r['line'], ref=l['ref']) for r in recs for l in r['links'] if not l['ok']]
    tot_dir = sum(x['directive'] for x in fsum.values())
    tot_nor = sum(x['no_reason'] for x in fsum.values())
    summary = dict(files=len(fsum), bytes=sum(x['bytes'] for x in fsum.values()), lines=len(recs),
                   directive=tot_dir, no_reason=tot_nor,
                   no_reason_pct=round(100 * tot_nor / tot_dir) if tot_dir else 0,
                   links=sum(x['links'] for x in fsum.values()), dead_links=len(dead),
                   duplicate_pairs=len(dups))
    out = dict(summary=summary, layers=layers, files=fsum, dead_links=dead,
               duplicates=dups[:300], concepts=concepts, records=recs)
    with open(a.out, 'w', encoding='utf-8') as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    s = summary
    print(f"{s['files']} files, {s['bytes']/1024:.1f} KB, {s['directive']} directives, "
          f"{s['no_reason']} without a reason ({s['no_reason_pct']}%), "
          f"{s['dead_links']}/{s['links']} dead links, {s['duplicate_pairs']} near-duplicate pairs -> {a.out}")


if __name__ == '__main__':
    main()
