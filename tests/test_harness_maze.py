"""python3 -m unittest discover tests"""
import atexit, json, os, re, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, 'skills', 'harness-maze', 'scripts')
sys.path.insert(0, ROOT)
sys.path.insert(0, SCRIPTS)
import scan, label, render, compare  # noqa: E402

_TEMP_DIRS = []
atexit.register(lambda: [shutil.rmtree(d, ignore_errors=True) for d in _TEMP_DIRS])


def load(path):
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)


def dump(obj, path):
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(obj, fh)


def text(path):
    with open(path, encoding='utf-8') as fh:
        return fh.read()


def tree(files):
    d = tempfile.mkdtemp()
    _TEMP_DIRS.append(d)
    for rel, body in files.items():
        p = os.path.join(d, *rel.split('/'))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'w', encoding='utf-8') as fh:
            fh.write(body)
    return d


def run(script, *args):
    return subprocess.run([sys.executable, os.path.join(SCRIPTS, script), *args], capture_output=True, text=True, encoding='utf-8')


class Units(unittest.TestCase):
    def test_wrapped_item_is_one_unit_and_keeps_its_reason(self):
        us = scan.units("# T\n\n- Never force-push,\n  because it erases\n  other people's work.\n- Run tests.\n")
        self.assertEqual([(u['line'], u['end']) for u in us], [(3, 5), (6, 6)])
        self.assertIn("because it erases other people's work", us[0]['text'])
        self.assertEqual(us[0]['section'], 'T')

    def test_skips_frontmatter_code_comments_and_table_header(self):
        text = ("---\nname: x\ndescription: Always do y.\n---\n# H\n```\nNever in code\n```\n~~~\nnor here\n~~~\n"
                "<!-- Never\nin comment -->\n| Rule | Why |\n|---|---|\n| Always a | b |\n\nPara one\ncontinues.\n")
        self.assertEqual([u['text'] for u in scan.units(text)], ['| Always a | b |', 'Para one continues.'])

    def test_bom_and_crlf(self):
        d = tree({'CLAUDE.md': '﻿---\r\nname: x\r\n---\r\n- Never push.\r\n'})
        self.assertEqual([r['text'] for r in scan.scan([d])['records']], ['Never push.'])


class Discovery(unittest.TestCase):
    def test_layers_imports_and_pruning(self):
        d = tree({
            'CLAUDE.md': 'Read @docs/extra.md and @docs/gone.md. Mail a@b.co, use `@scope/pkg`.\n',
            'docs/extra.md': '- Always x.\n',
            'pkg/CLAUDE.md': '- Never y.\n',
            'node_modules/dep/CLAUDE.md': '- Never z.\n',
            '.claude/rules/always.md': '- Always a.\n',
            '.claude/rules/scoped.md': '---\npaths: api/**\n---\n- Always b.\n',
            '.claude/skills/deep/nested/SKILL.md': '---\nname: n\n---\n- Do c.\n',
        })
        a = scan.scan([d])
        layers = {k: v['layer'] for k, v in a['files'].items()}
        self.assertEqual(layers, {'CLAUDE.md': 'auto', 'docs/extra.md': 'auto', 'pkg/CLAUDE.md': 'path',
                                  '.claude/rules/always.md': 'auto', '.claude/rules/scoped.md': 'path',
                                  '.claude/skills/deep/nested/SKILL.md': 'skill'})
        self.assertEqual(a['files']['docs/extra.md']['imported_by'], 'CLAUDE.md')
        self.assertEqual([x['ref'] for x in a['dead_links']], ['@docs/gone.md'])

    def test_links(self):
        d = tree({'CLAUDE.md': 'See `tools/run.py`, `run.py`, `missing.py`, [d](docs/a.md), [x](https://e.com/a.md), `src/*.ts`.\n',
                  'tools/run.py': '', 'docs/a.md': ''})
        a = scan.scan([d])
        self.assertEqual(a['summary']['links'], 4)
        self.assertEqual([x['ref'] for x in a['dead_links']], ['missing.py'])

    def test_multi_root_labels_use_forward_slashes(self):
        a, b = tree({'CLAUDE.md': '- Never x.\n'}), tree({'.claude/rules/r.md': '- Always y.\n'})
        labels = list(scan.scan([a, b])['files'])
        self.assertEqual(labels, [os.path.basename(a) + '/CLAUDE.md', os.path.basename(b) + '/.claude/rules/r.md'])


class Languages(unittest.TestCase):
    def test_uncovered_languages_are_unjudged_not_zero(self):
        d = tree({'CLAUDE.md': '\n'.join([
            '- コミットする前に必ずテストを実行してください。',
            '- 絶対に main ブランチへ強制プッシュしないこと。',
            '- 提交之前必须运行测试。',
            '- 禁止强制推送到主分支，因为会覆盖别人的提交。',
            '- Nunca hagas force-push a la rama principal porque borra el trabajo de otras personas del equipo.',
            '- Ejecuta siempre las pruebas antes de hacer commit, y pide revisión a otra persona del equipo.',
            '- Escribe los mensajes de commit en modo imperativo y en una sola línea para que sean fáciles de leer.',
            '- Antes de empezar una tarea nueva, lee la documentación de arquitectura que está en la carpeta docs.',
            '- Nigdy nie rób force-push na główną gałąź repozytorium, ponieważ niszczy pracę innych członków zespołu.',
        ]) + '\n'})
        a = scan.scan([d], dates='off')
        s = a['summary']
        self.assertEqual(s['languages'], {'es': 4, 'ja': 2, 'zh': 2, 'latin-other': 1})
        self.assertEqual(s['unjudged_languages'], {'es': 4, 'ja': 2, 'zh': 2, 'latin-other': 1})
        self.assertEqual((s['unjudged'], s['unjudged_pct'], s['directive']), (9, 100, 0))
        self.assertEqual(len(a['unjudged_units']), 9)
        self.assertIn('es', {u['lang'] for u in a['unjudged_units']})

    def test_long_latin_unit_gets_its_own_language(self):
        d = tree({'CLAUDE.md': '\n'.join([
            '- Nunca hagas force-push a la rama principal porque borra el trabajo de otras personas del equipo.',
            '- Ejecuta siempre las pruebas antes de hacer commit, y pide revisión a otra persona del equipo.',
            '- Always run the full test suite before you open a pull request, because a broken build blocks the whole team.',
        ]) + '\n'})
        langs = [r['lang'] for r in scan.scan([d], dates='off')['records']]
        self.assertEqual(langs, ['es', 'es', 'en'])

    def test_english_tech_tables_and_identifiers_are_not_latin_other(self):
        d = tree({
            'CLAUDE.md': '\n'.join([
                '| Module | Allowed tokens | Notes |',
                '|---|---|---|',
                '| `scripts/raid/sim/` | `arena` · `soft-sep` · `tick_loop` | `SharedBase` paint, `CanvasModulate` readable band, `AgentState` |',
                '- Validate `renderConfig`, `parseAuditJson`, `computeEstTokens`, `extractHooks`, and `traceFlows` before export.',
                '- Follow empirical layout constraints (Smith et al., 2024; Lee, Park, and Chen, 2023) for orthogonal grids.',
            ]) + '\n',
            'docs/ko-mix.md': '\n'.join([
                '- 자세한 레이아웃은 `docs/guide.md` 를 참고하세요.',
                '- `parseAuditJson`, `computeEstTokens`, `buildReadingMap`, `normalizeSlug`, `traceEntryStep`, `formatSarifOutput` 함수만 사용.',
            ]) + '\n',
        })
        a = scan.scan([d], includes=['docs/ko-mix.md:read'], dates='off')
        s = a['summary']
        self.assertEqual(s['unjudged'], 0, a.get('unjudged_units'))
        self.assertEqual(s.get('unjudged_languages', {}), {})
        self.assertEqual(a.get('unjudged_units', []), [])

    def test_korean_and_english_are_judged(self):
        lex = scan.load_lexicon()
        self.assertEqual(scan.guess('커밋 전에 테스트를 돌린다. 깨진 빌드가 main에 들어가는 것을 막기 위해서다.', 'ko', lex), (True, True))
        self.assertEqual(scan.guess('스토어프런트는 Next.js 앱이다.', 'ko', lex), (False, False))
        self.assertEqual(scan.guess('**Docs:** Do **not** cite line numbers; they go stale.', 'en', lex), (True, True))
        self.assertEqual(scan.guess('`pnpm build` - Run the build', 'en', lex), (False, False))
        self.assertEqual(scan.guess('`src/` holds the source.', 'en', lex), (False, False))


class Labels(unittest.TestCase):
    def setUp(self):
        self.d = tree({'CLAUDE.md': ''.join(f'- Always do thing {i}.\n- Thing {i} lives in `x{i}`.\n' for i in range(120))})
        self.audit = os.path.join(self.d, 'audit.json')
        self.labels = os.path.join(self.d, 'labels.json')
        self.assertEqual(run('scan.py', self.d, '-o', self.audit).returncode, 0)

    def fill(self, fn):
        L = load(self.labels)
        for u in L['units']:
            self.assertNotIn('directive', u)        # the guess is hidden from the reader
            u['d'], u['r'] = fn(u)
        dump(L, self.labels)
        return L

    def test_sample_gives_estimate_with_interval(self):
        self.assertEqual(run('label.py', 'sample', self.audit, '-o', self.labels, '-n', '60').returncode, 0)
        L = self.fill(lambda u: (True, 'lives' in u['text']))     # the reader calls every unit an order
        self.assertLess(len(L['units']), 240)
        r = run('label.py', 'apply', self.audit, self.labels)
        self.assertEqual(r.returncode, 0, r.stderr)
        s = load(self.audit)['summary']
        self.assertEqual(s['method'], 'sample')
        e = s['estimate']
        self.assertEqual((e['directive'], e['no_reason_pct']), (240, 50))
        self.assertLessEqual(e['no_reason_pct_low'], 50)
        self.assertGreaterEqual(e['no_reason_pct_high'], 50)
        self.assertEqual(s['lexicon_check']['directive_recall'], 0.5)

    def test_census_is_exact_and_unfinished_labels_are_refused(self):
        self.assertEqual(run('label.py', 'sample', self.audit, '-o', self.labels, '--all').returncode, 0)
        self.assertNotEqual(run('label.py', 'apply', self.audit, self.labels).returncode, 0)
        self.fill(lambda u: ('Always' in u['text'], False))
        self.assertEqual(run('label.py', 'apply', self.audit, self.labels).returncode, 0)
        s = load(self.audit)['summary']
        self.assertEqual((s['method'], s['directive'], s['no_reason_pct']), ('reader', 120, 100))
        self.assertNotIn('estimate', s)

    def test_kinds_give_the_same_counts_and_an_unknown_kind_is_refused(self):
        self.assertEqual(run('label.py', 'sample', self.audit, '-o', self.labels, '--all').returncode, 0)
        L = load(self.labels)
        self.assertIn('kind', L['units'][0])
        for u in L['units']:
            u['kind'], u['r'] = ('Rule', False) if 'Always' in u['text'] else ('pointer', True)
        L['units'][0]['kind'] = 'order'
        dump(L, self.labels)
        r = run('label.py', 'apply', self.audit, self.labels)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('kind must be one of', r.stderr)
        L['units'][0]['kind'] = 'rule' if 'Always' in L['units'][0]['text'] else 'pointer'
        dump(L, self.labels)
        self.assertEqual(run('label.py', 'apply', self.audit, self.labels).returncode, 0)
        A = load(self.audit)
        self.assertEqual((A['summary']['directive'], A['summary']['no_reason_pct']), (120, 100))   # r on a non-rule is ignored
        self.assertEqual({r['kind'] for r in A['records']}, {'rule', 'pointer'})


class Render(unittest.TestCase):
    EX = os.path.join(ROOT, 'examples', 'tiny-shop')

    def test_quote_must_be_where_it_says(self):
        recs = load(os.path.join(self.EX, 'audit.json'))['records']
        ok = dict(source='CLAUDE.md:8', quote='Merge your own PR as soon as CI is green.', does='x')
        self.assertIsNone(render.check_quote(ok, recs))
        self.assertIsNone(render.check_quote(dict(ok, quote='Merge your own PR ... CI is green'), recs))
        self.assertIn('line 8', render.check_quote(dict(ok, source='CLAUDE.md:9'), recs))
        self.assertIn('not found', render.check_quote(dict(ok, quote='Merge whenever you like.'), recs))
        self.assertIn('not in audit', render.check_quote(dict(ok, source='NOPE.md:1'), recs))

    def test_bad_flows_are_refused(self):
        d = tempfile.mkdtemp()
        flows = load(os.path.join(self.EX, 'flows.json'))
        flows['contradictions'][0]['a']['quote'] = 'Something nobody wrote.'
        flows['entries'][0]['nodes'].append(dict(kind='first', label='second first'))
        p = os.path.join(d, 'flows.json')
        dump(flows, p)
        r = run('render.py', os.path.join(self.EX, 'audit.json'), p, '-o', os.path.join(d, 'm.html'))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('quote not found', r.stderr)
        self.assertIn("exactly one node with kind 'first'", r.stderr)

    def test_walks_are_checked(self):
        flows = load(os.path.join(self.EX, 'flows.json'))
        flows['entries'][0]['walks'] = [dict(who='a', stops=[dict(step=0, did='x')]), dict(who='b', stuck=99), dict(stops=[])]
        d = tempfile.mkdtemp()
        p = os.path.join(d, 'flows.json')
        dump(flows, p)
        r = run('render.py', os.path.join(self.EX, 'audit.json'), p, '-o', os.path.join(d, 'm.html'))
        self.assertNotEqual(r.returncode, 0)
        for msg in ("walk 'a' has a stop whose 'step'", "walk 'b': 'stuck' must be", "every walk needs 'who'"):
            self.assertIn(msg, r.stderr)

    def test_example_rebuilds_to_the_committed_files(self):
        d = tempfile.mkdtemp()
        audit, page = os.path.join(d, 'audit.json'), os.path.join(d, 'maze.html')
        steps = [('scan.py', 'harness', '--include', 'docs/*.md:read', '--concepts', 'concepts.json',
                  '--external', 'platform=platform.md', '--dates', 'off', '-o', audit),
                 ('label.py', 'apply', audit, 'labels.json'),
                 ('render.py', audit, 'flows.json', '-o', page)]
        for s in steps:
            r = subprocess.run([sys.executable, os.path.join(SCRIPTS, s[0]), *s[1:]], cwd=self.EX, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
        for name, built in (('audit.json', audit), ('maze.html', page)):
            self.assertEqual(text(built), text(os.path.join(self.EX, name)), name)
        self.assertNotIn('</script><', json.dumps(load(audit)))


class Following(unittest.TestCase):
    def test_linked_docs_are_read_up_to_the_depth(self):
        d = tree({'CLAUDE.md': 'See [guide](docs/guide.md).\n',
                  'docs/guide.md': '- Always x. More in [deep](deep.md).\n',
                  'docs/deep.md': '- Never y.\n'})
        a = scan.scan([d], dates='off')
        self.assertEqual(a['files']['docs/guide.md']['linked_by'], 'CLAUDE.md')
        self.assertEqual(a['files']['docs/deep.md']['linked_by'], 'docs/guide.md')
        b = scan.scan([d], follow_depth=1, dates='off')
        self.assertIn('docs/guide.md', b['files'])
        self.assertNotIn('docs/deep.md', b['files'])
        self.assertEqual([(u['file'], u['ref']) for u in b['meta']['unfollowed']], [('docs/guide.md', 'docs/deep.md')])

    @unittest.skipIf(os.name == 'nt', 'symlinks need privileges on Windows')
    def test_symlinked_folder_is_read_and_reported(self):
        outside = tree({'r.md': '- Always z.\n'})
        d = tree({'CLAUDE.md': '- Never y.\n'})
        os.makedirs(os.path.join(d, '.claude'))
        os.symlink(outside, os.path.join(d, '.claude', 'rules'))
        a = scan.scan([d], dates='off')
        self.assertIn('.claude/rules/r.md', a['files'])
        self.assertEqual([(l['dir'], l['followed']) for l in a['meta']['symlinks']], [('.claude/rules', True)])
        b = scan.scan([d], follow_symlinks=False, dates='off')
        self.assertNotIn('.claude/rules/r.md', b['files'])
        self.assertEqual([l['followed'] for l in b['meta']['symlinks']], [False])


class ToolsFromRules(unittest.TestCase):
    def test_missing_flag_stale_data_and_fork(self):
        d = tree({'CLAUDE.md': ('- Run `scripts/a.sh --fast` to look up stock.\n'
                                '- Run `tools/b.py` to look up stock.\n'
                                '- Run `scripts/gone.sh`.\n'
                                '- The code lives in `src/app.ts`.\n'),
                  'concepts.json': '{"look up stock": "look up stock"}',
                  'scripts/a.sh': 'cat "data/old.json"\n',
                  'data/old.json': '{}',
                  'tools/b.py': 'open("data/none.csv")\n',
                  'src/app.ts': ''})
        old = 1_000_000_000
        os.utime(os.path.join(d, 'data', 'old.json'), (old, old))
        a = scan.scan([d], concepts_path=os.path.join(d, 'concepts.json'), dates='mtime', stale_days=30)
        rows = {t['key']: t['problems'] for t in a['tools']}
        self.assertEqual(rows['scripts/gone.sh'], ['missing'])
        self.assertIn('flag not in source: --fast', rows['scripts/a.sh'])
        self.assertTrue(any(p.startswith('data unchanged') and p.endswith('data/old.json') for p in rows['scripts/a.sh']))
        self.assertEqual(rows['tools/b.py'], ['data missing: data/none.csv'])
        self.assertNotIn('src/app.ts', rows)                      # a source path in prose is not a tool
        self.assertEqual([(f['why'], sorted(f['tools'])) for f in a['tool_forks']],
                         [('concept', ['scripts/a.sh', 'tools/b.py'])])


    def test_no_false_positives_from_script_args_shims_and_example_paths(self):
        d = tree({'CLAUDE.md': ('- Run `node scripts/run.mjs case.txt -- --point 3 --sec 5`.\n'
                                '- Run `python tools/sync.py --fast`.\n'
                                '- Run `python tools/notes.py --dry`.\n'),
                  'scripts/run.mjs': 'console.log(process.argv)\n',
                  'tools/sync.py': 'from sync import main\nmain()\n',
                  'tools/sync/__init__.py': 'def main():\n    flag = "--fast"\n',
                  'tools/notes.py': ('"""Usage: notes.py --dry\n\nReads docs/x.md and a.md for example."""\n'
                                     '# e.g. data/sample.json\n'
                                     'import argparse\n'
                                     'argparse.ArgumentParser().add_argument("--dry", help="like out/report.jsonl")\n'
                                     'open("out/log.jsonl", "a")\n'
                                     'open("data/real.csv")\n')})
        a = scan.scan([d], dates='off')
        rows = {t['key']: t['problems'] for t in a['tools']}
        self.assertEqual(rows.get('scripts/run.mjs', []), [])
        self.assertEqual(rows.get('tools/sync.py', []), [])
        self.assertEqual(rows['tools/notes.py'], ['data missing: data/real.csv'])

class External(unittest.TestCase):
    def test_external_file_is_quotable_and_one_side_can_stay_unverified(self):
        d = tree({'CLAUDE.md': '- Merge your own PR when CI is green.\n'})
        ext = os.path.join(tree({'p.md': '- Never merge a pull request yourself.\n'}), 'p.md')
        a = scan.scan([d], externals=[f'platform={ext}'], dates='off')
        self.assertEqual(a['files']['ext:platform']['origin'], 'external')
        side = dict(source='ext:platform:1', quote='Never merge a pull request yourself.', does='x')
        self.assertIsNone(render.check_quote(side, a['records']))
        flows = dict(contradictions=[dict(situation='s', a=dict(source='CLAUDE.md:1', quote='Merge your own PR', does='a'),
                                          b=dict(source='hidden:1', quote='anything', does='b', unverified='not shareable'))])
        render.check_flows(flows, a['files'], a['records'])
        c = flows['contradictions'][0]
        self.assertEqual((c['a']['checked'], c['b']['checked']), (True, False))
        bad = dict(contradictions=[dict(situation='s', a=c['a'], b=dict(c['b'], unverified=' '))])
        with self.assertRaises(SystemExit):
            render.check_flows(bad, a['files'], a['records'])


class Compare(unittest.TestCase):
    def test_tool_or_harness_or_both(self):
        d = tree({'CLAUDE.md': '- Never x.\n'})
        old = scan.scan([d], dates='off')
        self.assertEqual(compare.cause(old, old)[0], 'same')
        with open(os.path.join(d, 'CLAUDE.md'), 'a', encoding='utf-8') as fh:
            fh.write('- Always y.\n')
        new = scan.scan([d], dates='off')
        c = compare.compare(old, new)
        self.assertEqual(c['verdict'], 'harness')
        self.assertEqual(c['units']['added'], [('CLAUDE.md', 'Always y.')])
        retooled = json.loads(json.dumps(old))
        retooled['meta']['tool_version'] = '9.9.9'
        self.assertEqual(compare.cause(old, retooled)[0], 'tool')
        retooled['meta']['harness'] = new['meta']['harness']
        self.assertEqual(compare.cause(old, retooled)[0], 'both')
        del retooled['meta']
        self.assertEqual(compare.cause(old, retooled)[0], 'unknown')

    def test_git_rescans_both_refs_with_this_tool(self):
        d = tree({'CLAUDE.md': '- Never x.\n'})
        g = lambda *a: subprocess.run(['git', '-C', d, '-c', 'user.name=t', '-c', 'user.email=t@t', *a],
                                      capture_output=True, check=True)
        g('init', '-q'); g('add', '.'); g('commit', '-qm', 'one')
        with open(os.path.join(d, 'CLAUDE.md'), 'a', encoding='utf-8') as fh:
            fh.write('- Always y.\n')
        g('commit', '-qam', 'two')
        r = run('compare.py', '--git', d, 'HEAD~1', 'HEAD', '--json', '--', '.', '--dates', 'off')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)['verdict'], 'harness')


class LabelReuse(unittest.TestCase):
    def setUp(self):
        self.d = tree({'CLAUDE.md': ''.join(f'- Always do thing {i}.\n' for i in range(30))})
        self.audit = os.path.join(self.d, 'audit.json')
        self.assertEqual(run('scan.py', self.d, '--dates', 'off', '-o', self.audit).returncode, 0)

    def test_sample_is_stable_and_reuse_and_agree(self):
        one, two = os.path.join(self.d, 'one.json'), os.path.join(self.d, 'two.json')
        run('label.py', 'sample', self.audit, '-o', one, '-n', '10')
        run('label.py', 'sample', self.audit, '-o', two, '-n', '10')
        self.assertEqual(text(one), text(two))
        L = load(one)
        for u in L['units']:
            u['d'], u['r'] = True, False
        dump(L, one)
        with open(os.path.join(self.d, 'CLAUDE.md'), 'r+', encoding='utf-8') as fh:
            body = fh.read()
            fh.seek(0)
            fh.write('# Intro line that moves everything\n\n' + body)
        self.assertEqual(run('scan.py', self.d, '--dates', 'off', '-o', self.audit).returncode, 0)
        r = run('label.py', 'sample', self.audit, '-o', two, '-n', '10', '--reuse', one)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('0 left for the reader', r.stdout)
        M = load(two)
        self.assertEqual(len(M['units']), len(L['units']))
        M['units'][0]['r'] = True
        dump(M, two)
        r = run('label.py', 'agree', one, two, '--json')
        self.assertEqual(r.returncode, 0, r.stderr)
        res = json.loads(r.stdout)
        self.assertEqual((res['units'], res['directive_agreement_pct'], len(res['disagreements'])), (len(L['units']), 100, 1))


class Version(unittest.TestCase):
    def test_plugin_and_audit_carry_the_tool_version(self):
        plugin = load(os.path.join(ROOT, '.claude-plugin', 'plugin.json'))
        self.assertEqual(plugin['version'], scan.VERSION)
        pyproj = text(os.path.join(ROOT, 'pyproject.toml'))
        m_py = re.search(r'^version\s*=\s*"([^"]+)"', pyproj, re.M)
        self.assertIsNotNone(m_py)
        self.assertEqual(m_py.group(1), scan.VERSION)
        changelog = text(os.path.join(ROOT, 'CHANGELOG.md'))
        m_cl = re.search(r'^##\s+(\d+\.\d+\.\d+)\b', changelog, re.M)
        self.assertIsNotNone(m_cl)
        self.assertEqual(m_cl.group(1), scan.VERSION)
        self.assertEqual(scan.scan([tree({'CLAUDE.md': '- Never x.\n'})], dates='off')['meta']['tool_version'], scan.VERSION)


def git_repo(files):
    """A repo with one commit per item of files (a list of dicts), dated a day apart."""
    d = tree({})
    env = dict(os.environ, GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@example.com',
               GIT_COMMITTER_NAME='t', GIT_COMMITTER_EMAIL='t@example.com')
    subprocess.run(['git', 'init', '-q', d], check=True)
    for i, step in enumerate(files):
        for rel, body in step.items():
            p = os.path.join(d, *rel.split('/'))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, 'w', encoding='utf-8') as fh:
                fh.write(body)
        stamp = f'@{1_800_000_000 + i * 86400} +0000'
        e = dict(env, GIT_AUTHOR_DATE=stamp, GIT_COMMITTER_DATE=stamp)
        subprocess.run(['git', '-C', d, 'add', '-A'], check=True, env=e)
        subprocess.run(['git', '-C', d, 'commit', '-q', '-m', f'c{i}'], check=True, env=e)
    return d


class Drift(unittest.TestCase):
    def test_finds_line_refs_in_several_spellings(self):
        import drift
        refs = drift.find_line_refs('See `app/main.py:12`, `lib/x.py` 120줄 근처, and `util.ts` line 40.')
        self.assertEqual(refs, [('app/main.py', 12), ('lib/x.py', 120), ('util.ts', 40)])

    def test_line_ref_past_the_end_and_moved_since(self):
        code = ''.join(f'line {i}\n' for i in range(50))
        d = git_repo([{'CLAUDE.md': '# Rules\n\n- The guard is in `src/app.py:40`.\n- Also `src/app.py:80`.\n',
                       'src/app.py': code},
                      {'src/app.py': 'new\n' + code},
                      {'src/app.py': 'newer\n' + code}])
        a = scan.scan([d], dates='git', active_days=0)
        rows = {x['target_line']: x for x in a['line_refs']}
        self.assertEqual(rows[40]['changed_since'], 2)
        self.assertIn('past the end', rows[80]['problem'])
        self.assertEqual(a['summary']['stale_line_refs'], 2)

    def test_no_dates_no_history_check(self):
        d = tree({'CLAUDE.md': '- See `src/app.py:2`.\n', 'src/app.py': 'a\nb\nc\n'})
        a = scan.scan([d], dates='off')
        self.assertEqual(a['line_refs'][0].get('problem'), None)
        self.assertNotIn('attention', a)

    def test_attention_flags_a_busy_folder_the_rules_never_name(self):
        steps = [{'CLAUDE.md': '- Combat lives in `src/old/fight.py` and `src/old/rules.py`.\n',
                  'src/old/fight.py': 'x\n', 'src/old/rules.py': 'x\n', 'src/new/battle.py': 'x\n'}]
        steps += [{'src/new/battle.py': f'x{i}\n'} for i in range(6)]
        d = git_repo(steps)
        import drift
        recs = scan.scan([d], dates='off')['records']
        att = drift.attention(recs, [d], False, days=100000, min_commits=1)
        by = {r['folder']: r for r in att['folders']}
        self.assertEqual(by['src/new']['flag'], 'busy, rarely named')
        self.assertEqual(by['src/new']['mentions'], 0)
        self.assertGreater(by['src/old']['mentions'], 0)


class Forks(unittest.TestCase):
    def test_tool_far_from_the_concept_in_one_long_row_is_not_a_fork(self):
        row = ('| d1 | Before merging run `node tools/merge-check.mjs <PR>` yourself. ' + 'Background. ' * 20 +
               'Lints are widened (`tools/lint-time.mjs`) to catch wall-clock use. |\n')
        d = tree({'CLAUDE.md': '# Rules\n\n| id | rule |\n|---|---|\n' + row,
                  'tools/merge-check.mjs': '//\n', 'tools/lint-time.mjs': '//\n'})
        c = os.path.join(d, 'c.json')
        dump({'merge check': 'merge-check|before merging'}, c)
        a = scan.scan([d], concepts_path=c, dates='off')
        self.assertEqual(a['tool_forks'], [])


class FailOn(unittest.TestCase):
    def test_exit_code_follows_the_counts(self):
        d = tree({'CLAUDE.md': '- Read [guide](docs/missing.md).\n'})
        out = os.path.join(d, 'a.json')
        self.assertEqual(run('scan.py', d, '-o', out, '--dates', 'off', '--fail-on', 'dead_links').returncode, 1)
        self.assertEqual(run('scan.py', d, '-o', out, '--dates', 'off', '--fail-on', 'tool_problems').returncode, 0)
        self.assertNotEqual(run('scan.py', d, '-o', out, '--dates', 'off', '--fail-on', 'nope').returncode, 0)


class ConfigAndOutputs(unittest.TestCase):
    def test_config_ignore_links_and_tools(self):
        d = tree({
            'CLAUDE.md': '- Read [out](outputs/report.md) and [gone](docs/missing.md).\n- Run `scripts/ignored.sh --bogus` and `scripts/broken.sh --bad`.\n',
            'scripts/ignored.sh': '#!/bin/sh\necho ok\n',
            'scripts/broken.sh': '#!/bin/sh\necho ok\n',
            '.harness-maze.json': json.dumps({
                'ignore_links': ['outputs/*.md'],
                'ignore_tools': ['scripts/ignored.sh'],
            }),
        })
        out = os.path.join(d, 'audit.json')
        r = run('scan.py', d, '-o', out, '--dates', 'off')
        self.assertEqual(r.returncode, 0, r.stderr)
        a = load(out)
        self.assertEqual([x['ref'] for x in a['dead_links']], ['docs/missing.md'])
        self.assertEqual(a['meta']['ignored'], {'links': 1, 'tools': 1})
        self.assertEqual(a['summary']['dead_links'], 1)
        self.assertEqual(a['summary']['tool_problems'], 1)

    def test_est_tokens_and_hooks_checked(self):
        d = tree({
            'CLAUDE.md': '- Always run tests before commit.\n',
            '.claude/settings.json': json.dumps({
                'hooks': {
                    'SessionStart': [{'hooks': [{'type': 'command', 'command': 'bash "$CLAUDE_PROJECT_DIR"/scripts/ok.sh'}]}],
                    'PreToolUse': [{'hooks': [{'type': 'command', 'command': 'python scripts/missing_hook.py'}]}],
                }
            }),
            'scripts/ok.sh': '#!/bin/sh\necho ok\n',
        })
        a = scan.scan([d], dates='off')
        self.assertGreater(a['summary']['auto_est_tokens'], 0)
        self.assertEqual(a['summary']['auto_bytes'], a['layers']['auto']['bytes'])
        self.assertEqual(a['meta']['hooks_checked'], 2)
        self.assertNotIn('.claude/settings.json', a['files'])
        tools = {t['key']: t['problems'] for t in a['tools']}
        self.assertEqual(tools['scripts/ok.sh'], [])
        self.assertEqual(tools['scripts/missing_hook.py'], ['missing'])

    def test_markdown_and_sarif_formats(self):
        d = tree({'CLAUDE.md': '- See [missing](docs/nope.md).\n'})
        md = run('scan.py', d, '--dates', 'off', '--format', 'markdown')
        self.assertEqual(md.returncode, 0, md.stderr)
        self.assertIn('Always-on (`auto`)', md.stdout)
        self.assertIn('docs/nope.md', md.stdout)
        sr = run('scan.py', d, '--dates', 'off', '--format', 'sarif')
        self.assertEqual(sr.returncode, 0, sr.stderr)
        sarif = json.loads(sr.stdout)
        self.assertEqual(sarif['version'], '2.1.0')
        self.assertEqual(sarif['runs'][0]['results'][0]['ruleId'], 'HM001')

    def test_compare_tracks_drift_counts(self):
        code = ''.join(f'line {i}\n' for i in range(10))
        d = git_repo([
            {'CLAUDE.md': '- Guard at `src/app.py:5`.\n', 'src/app.py': code},
            {'CLAUDE.md': '- Guard at `src/app.py:50`.\n', 'src/app.py': code},
        ])
        r = run('compare.py', '--git', d, 'HEAD~1', 'HEAD', '--json', '--', '.', '--dates', 'off')
        self.assertEqual(r.returncode, 0, r.stderr)
        c = json.loads(r.stdout)
        self.assertEqual(c['summary']['stale_line_refs'], [0, 1])

    def test_static_map_render_without_flows(self):
        d = tree({'CLAUDE.md': '- Read @docs/guide.md.\n', 'docs/guide.md': '- Always test.\n'})
        a = scan.scan([d], dates='off')
        html_out = render.render_html(a, title='Static test')
        self.assertIn('Static reading map', html_out)
        self.assertIn('initStaticMap', html_out)

    def test_cli_shorthand_and_init(self):
        from harness_maze import cli
        d = tree({'CLAUDE.md': '- Always verify.\n'})
        out_html = os.path.join(d, 'out.html')
        cli.main([d, '-o', out_html, '--dates', 'off'])
        self.assertTrue(os.path.isfile(out_html))
        self.assertIn('Static reading map', text(out_html))
        cli.main(['init', d])
        cfg = load(os.path.join(d, '.harness-maze.json'))
        self.assertIn('ignore_links', cfg)


class RealWorldFalsePositives(unittest.TestCase):
    def test_non_shell_fences_and_command_args_are_not_tools(self):
        d = tree({
            'CLAUDE.md': (
                '- Check `cargo run --bin ty -- check src/example.py` and `pytest tests/a.py`.\n'
                '- Run `ENV=1 scripts/check.sh` and `scripts/run.sh --fast`.\n'
                '```python\n'
                'scripts/not_a_shell_tool.py --flag\n'
                '```\n'
                '```bash\n'
                'scripts/real_shell_tool.sh\n'
                '```\n'
            ),
            'scripts/check.sh': '#!/bin/sh\necho ok\n',
        })
        a = scan.scan([d], dates='off')
        keys = {t['key'] for t in a['tools']}
        self.assertIn('scripts/check.sh', keys)
        self.assertIn('scripts/run.sh', keys)
        self.assertIn('scripts/real_shell_tool.sh', keys)
        self.assertNotIn('src/example.py', keys)
        self.assertNotIn('tests/a.py', keys)
        self.assertNotIn('scripts/not_a_shell_tool.py', keys)

    def test_placeholder_paths_ignored_while_real_missing_paths_caught(self):
        d = tree({
            'CLAUDE.md': (
                '- Writes to `/tmp/claude-execution-output.json`.\n'
                '- Copy `./my_project/pyproject.toml`, `/path/to/pyproject.toml`, `foo.py`, `changelogs/0.MINOR.x.md`.\n'
                '- Run `python /tmp/ty-issue-ISSUE.py` or `cargo run --bin ruff -- check path/to/file.py`.\n'
                '- Follow [style](docs/STYLE.md) and [faq](docs/reference/typing-faq.md) and `scripts/old-deploy.sh`.\n'
            ),
        })
        a = scan.scan([d], dates='off')
        dead_refs = sorted(x['ref'] for x in a['dead_links'])
        self.assertEqual(dead_refs, ['docs/STYLE.md', 'docs/reference/typing-faq.md', 'scripts/old-deploy.sh'])
        tool_keys = {t['key'] for t in a['tools']}
        self.assertEqual(tool_keys, {'scripts/old-deploy.sh'})

    def test_changelogs_not_auto_followed_unless_included(self):
        d = tree({
            'CLAUDE.md': 'Read [contributing](CONTRIBUTING.md).\n',
            'CONTRIBUTING.md': 'See [changes](CHANGELOG.md) and [guide](docs/guide.md).\n',
            'CHANGELOG.md': '- Old note `scripts/ancient.sh`.\n',
            'docs/guide.md': '- Always test.\n',
        })
        a = scan.scan([d], dates='off')
        self.assertIn('CONTRIBUTING.md', a['files'])
        self.assertIn('docs/guide.md', a['files'])
        self.assertNotIn('CHANGELOG.md', a['files'])
        self.assertTrue(any(u['ref'] == 'CHANGELOG.md' for u in a['meta']['unfollowed']))
        b = scan.scan([d], includes=['CHANGELOG.md:read'], dates='off')
        self.assertIn('CHANGELOG.md', b['files'])

    def test_npm_flags_and_bare_suffix_conventions_not_flagged(self):
        d = tree({
            'CLAUDE.md': (
                '- Run `npm run -All` to check everything.\n'
                '- Follow naming suffixes `.service.ts`, `.controller.ts`, `.repository.ts`.\n'
                '- Missing doc [guide](docs/missing.md).\n'
            ),
        })
        a = scan.scan([d], dates='off')
        self.assertEqual([x['ref'] for x in a['dead_links']], ['docs/missing.md'])
        self.assertEqual(a['tools'], [])


class Bottlenecks(unittest.TestCase):
    def test_shadowed_entry_and_import_suppression(self):
        shadowed = tree({
            'CLAUDE.md': '# Guide\n\nFollow repo conventions.\n',
            'AGENTS.md': '- Always run pytest.\n',
        })
        a = scan.scan([shadowed], dates='off')
        kinds = [(b['kind'], b['file'], b['severity']) for b in a['bottlenecks']]
        self.assertIn(('shadowed_entry', 'AGENTS.md', 'high'), kinds)

        prose = tree({
            'CLAUDE.md': 'Please read AGENTS.md before editing.\n',
            'AGENTS.md': '- Always run pytest.\n',
        })
        b_prose = scan.scan([prose], dates='off')['bottlenecks']
        self.assertTrue(any(x['kind'] == 'shadowed_entry' and x['file'] == 'CLAUDE.md' and x['severity'] == 'medium' for x in b_prose))

        imported = tree({
            'CLAUDE.md': '@AGENTS.md\n',
            'AGENTS.md': '- Always run pytest.\n',
        })
        b_imp = scan.scan([imported], dates='off')['bottlenecks']
        self.assertFalse(any(x['kind'] == 'shadowed_entry' for x in b_imp))

    def test_misscoped_rule_and_dead_glob_with_multiline_braces(self):
        d = tree({
            'CLAUDE.md': '- Keep code clean.\n',
            '.claude/rules/bad-key.md': '---\nglobs: "**/*.ts"\n---\n- Use strict mode.\n',
            '.claude/rules/good-brace.md': '---\npaths:\n  - "src/**/*.{ts,tsx}"\n---\n- Export types.\n',
            '.claude/rules/dead-scope.md': '---\npaths:\n  - "legacy/**/*.rb"\n---\n- Dead rule.\n',
            '.github/instructions/rulesets.instructions.md': '---\napplyTo: ".github/rulesets/**"\n---\n- Apply rulesets.\n',
            '.github/instructions/build-scripts.instructions.md': '---\napplyTo: "build/next/**"\n---\n- Build scripts.\n',
            '.github/rulesets/README.md': '# Rulesets\n',
            'build/next/index.ts': 'export const ok = true;\n',
            '.cursor/rules/plain.md': '---\nalwaysApply: true\n---\n- Cursor ignores plain md.\n',
            'src/app/index.tsx': 'export const x = 1;\n',
        })
        a = scan.scan([d], dates='off')
        hits = {(b['kind'], b['file']) for b in a['bottlenecks']}
        self.assertIn(('misscoped_rule', '.claude/rules/bad-key.md'), hits)
        self.assertIn(('misscoped_rule', '.cursor/rules/plain.md'), hits)
        self.assertIn(('dead_glob', '.claude/rules/dead-scope.md'), hits)
        self.assertNotIn(('dead_glob', '.claude/rules/good-brace.md'), hits)
        self.assertNotIn(('dead_glob', '.github/instructions/rulesets.instructions.md'), hits)
        self.assertNotIn(('dead_glob', '.github/instructions/build-scripts.instructions.md'), hits)

    def test_budget_overflow_and_skill_budget(self):
        long_claude = '\n'.join(f'- Rule number {i}.' for i in range(215)) + '\n'
        long_agents = '- Keep code modular and tested.\n' * 1200  # > 32 KB
        long_memory = '\n'.join(f'- Memory line {i}.' for i in range(205)) + '\n'
        long_desc = 'Trigger when editing authentication and billing handlers. ' * 35  # > 1536 chars
        d = tree({
            'CLAUDE.md': long_claude,
            'AGENTS.md': long_agents,
            'docs/MEMORY.md': long_memory,
            '.claude/skills/no-desc/SKILL.md': '---\nname: no-desc\n---\n# Body\n- Run tests.\n',
            '.claude/skills/long-desc/SKILL.md': f'---\nname: long-desc\ndescription: >\n  {long_desc}\n---\n- Check auth.\n',
        })
        # Make skills > 15k aggregate by adding extra verbose skills
        extra_desc = 'Detailed routing guidance for database migrations. ' * 90  # ~4410 chars each
        for k in range(4):
            p = os.path.join(d, '.claude', 'skills', f'extra-{k}', 'SKILL.md')
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, 'w', encoding='utf-8') as fh:
                fh.write(f'---\nname: extra-{k}\ndescription: {extra_desc}\n---\n- Migrate safely.\n')

        a = scan.scan([d], includes=['docs/MEMORY.md:memory'], dates='off')
        budgets = [b for b in a['bottlenecks'] if b['kind'] == 'budget_overflow']
        self.assertTrue(any(b['file'] == 'CLAUDE.md' and b['severity'] == 'medium' for b in budgets))
        self.assertTrue(any(b['file'] == 'AGENTS.md' and b['severity'] == 'high' for b in budgets))
        self.assertTrue(any(b['file'] == 'docs/MEMORY.md' and b['severity'] == 'high' for b in budgets))

        skills = [b for b in a['bottlenecks'] if b['kind'] == 'skill_budget']
        self.assertTrue(any(b['file'] == '.claude/skills/no-desc/SKILL.md' and b['severity'] == 'high' for b in skills))
        self.assertTrue(any(b['file'] == '.claude/skills/long-desc/SKILL.md' and b['severity'] == 'medium' for b in skills))
        self.assertTrue(any('Skill listing budget overflow' in b['title'] and b['severity'] == 'high' for b in skills))

    def test_import_depth_and_cycle(self):
        d = tree({
            'CLAUDE.md': '@docs/a.md\n',
            'docs/a.md': '@b.md\n- A rule.\n',
            'docs/b.md': '@c.md\n- B rule.\n',
            'docs/c.md': '@d.md\n- C rule.\n',
            'docs/d.md': '@e.md\n- D rule.\n',
            'docs/e.md': '@a.md\n- E rule past hop 4.\n',
        })
        a = scan.scan([d], dates='off')
        kinds = {b['kind'] for b in a['bottlenecks']}
        self.assertIn('import_depth', kinds)
        self.assertIn('import_cycle', kinds)

        # Clean 4-hop chain should NOT trigger import_depth or import_cycle
        clean = tree({
            'CLAUDE.md': '@docs/a.md\n',
            'docs/a.md': '@b.md\n- A.\n',
            'docs/b.md': '@c.md\n- B.\n',
            'docs/c.md': '@d.md\n- C.\n',
            'docs/d.md': '- D.\n',
        })
        b_clean = scan.scan([clean], dates='off')['bottlenecks']
        self.assertFalse(any(x['kind'] in ('import_depth', 'import_cycle') for x in b_clean))

    def test_broken_anchor_with_closest_hint_and_valid_slugs(self):
        d = tree({
            'CLAUDE.md': (
                'See [missing](docs/guide.md#old-build-steps), '
                '[ok](docs/guide.md#build-steps), '
                '[dup](docs/guide.md#build-steps-1), '
                '[ko](docs/guide.md#빌드-규칙), '
                'and [line link](docs/guide.md#L12-L20).\n'
            ),
            'docs/guide.md': (
                '# Build steps\nRun build.\n\n'
                '## Build steps\nDuplicate heading.\n\n'
                '## 빌드 규칙\n한국어 제목.\n'
            ),
        })
        a = scan.scan([d], dates='off')
        anchors = [b for b in a['bottlenecks'] if b['kind'] == 'broken_anchor']
        self.assertEqual(len(anchors), 1)
        self.assertIn('#old-build-steps', anchors[0]['title'])
        self.assertIn('closest: `#build-steps`', anchors[0]['detail'])

    def test_emphasis_wall_detection(self):
        d = tree({
            'CLAUDE.md': '\n'.join([
                '- CRITICAL: Do step 1.',
                '- NEVER skip step 2.',
                '- ALWAYS check step 3.',
                '- MUST validate step 4.',
                '- FORBIDDEN to edit step 5.',
                '- Normal rule 6.',
                '- Normal rule 7.',
                '- Normal rule 8.',
            ]) + '\n',
        })
        a = scan.scan([d], dates='off')
        self.assertTrue(any(b['kind'] == 'emphasis_wall' and b['file'] == 'CLAUDE.md' for b in a['bottlenecks']))

        calm = tree({
            'CLAUDE.md': '\n'.join(f'- Run check {i} cleanly before merge.' for i in range(1, 10)) + '\n',
        })
        b_calm = scan.scan([calm], dates='off')['bottlenecks']
        self.assertFalse(any(b['kind'] == 'emphasis_wall' for b in b_calm))

    def test_sarif_markdown_fail_on_and_html_include_bottlenecks(self):
        d = tree({
            'CLAUDE.md': '# Top\nFollow project guidelines.\n',
            'AGENTS.md': '- Always test before commit.\n',
        })
        out_sarif = run('scan.py', d, '--dates', 'off', '--format', 'sarif')
        self.assertEqual(out_sarif.returncode, 0, out_sarif.stderr)
        sarif = json.loads(out_sarif.stdout)
        rule_ids = [r['ruleId'] for r in sarif['runs'][0]['results']]
        self.assertIn('HM005', rule_ids)

        out_md = run('scan.py', d, '--dates', 'off', '--format', 'markdown')
        self.assertIn('Maze bottlenecks', out_md.stdout)

        fail_high = run('scan.py', d, '--dates', 'off', '--fail-on', 'bottlenecks_high')
        self.assertEqual(fail_high.returncode, 1)

        audit_p = os.path.join(d, 'audit.json')
        html_p = os.path.join(d, 'maze.html')
        dump(scan.scan([d], dates='off'), audit_p)
        r = run('render.py', audit_p, '-o', html_p)
        self.assertEqual(r.returncode, 0, r.stderr)
        page = text(html_p)
        self.assertIn('Silent maze bottlenecks', page)
        self.assertIn('shadowed_entry', page)


class IcmChecks(unittest.TestCase):
    def test_back_reference_only_across_levels(self):
        d = tree({
            'CLAUDE.md': '- Deploys follow [the runbook](docs/deploy.md).\n',
            'docs/deploy.md': '# Deploy\n\n- Back to [the entry](../CLAUDE.md) when done.\n- See [rollback](rollback.md).\n',
            'docs/rollback.md': '# Rollback\n\n- See [deploy](deploy.md) first.\n',
        })
        bns = [b for b in scan.scan([d], dates='off')['bottlenecks'] if b['kind'] == 'back_reference']
        self.assertEqual([(b['file'], b['line'], b['severity']) for b in bns], [('CLAUDE.md', 1, 'low')])
        self.assertIn('docs/deploy.md', bns[0]['title'])

    def test_back_reference_skill_and_its_reference(self):
        d = tree({
            'CLAUDE.md': '- Keep it small.\n',
            '.claude/skills/ship/SKILL.md': '---\nname: ship\ndescription: Ship a release.\n---\n- Details in `references/steps.md`.\n',
            '.claude/skills/ship/references/steps.md': '- Return to [the skill](../SKILL.md).\n',
        })
        bns = [b for b in scan.scan([d], dates='off')['bottlenecks'] if b['kind'] == 'back_reference']
        self.assertEqual(len(bns), 1)

    def test_entry_router(self):
        body = '\n'.join(f'- Convention {i}: keep things tidy.' for i in range(70))
        links = '- [a](docs/a.md)\n- [b](docs/b.md)\n- [c](docs/c.md)\n'
        docs = {f'docs/{n}.md': f'# {n}\n\n- Detail.\n' for n in 'abc'}
        fat = tree(dict({'CLAUDE.md': links + body + '\n'}, **docs))
        hits = [b for b in scan.scan([fat], dates='off')['bottlenecks'] if b['kind'] == 'entry_router']
        self.assertEqual([(b['file'], b['severity']) for b in hits], [('CLAUDE.md', 'low')])
        lean = tree(dict({'CLAUDE.md': links + '- Keep it small.\n'}, **docs))
        self.assertFalse(any(b['kind'] == 'entry_router' for b in scan.scan([lean], dates='off')['bottlenecks']))
        no_route = tree({'CLAUDE.md': body + '\n'})
        self.assertFalse(any(b['kind'] == 'entry_router' for b in scan.scan([no_route], dates='off')['bottlenecks']))

    def test_walk_test(self):
        files = {
            'CLAUDE.md': dict(layer='auto', bytes=400, est_tokens=100),
            'a.md': dict(layer='read', bytes=400, est_tokens=100),
            'b.md': dict(layer='read', bytes=400, est_tokens=100),
            'c.md': dict(layer='read', bytes=40000, est_tokens=10000),
            'rule.md': dict(layer='path', bytes=400, est_tokens=100),
        }
        def entry(*fs):
            return dict(nodes=[dict(kind='read', label=f, files=[f]) for f in fs] + [dict(kind='first', label='go')])
        ok = render.walk_test(entry('CLAUDE.md', 'a.md', 'rule.md', 'b.md', 'a.md'), files)
        self.assertTrue(ok['ok'])
        self.assertEqual(ok['opened'], ['a.md', 'b.md'])
        many = render.walk_test(entry('CLAUDE.md', 'a.md', 'b.md', 'c.md'), files)
        self.assertFalse(many['ok'])
        self.assertEqual(many['reads'], 3)
        self.assertEqual(many['heavy']['step'], 4)
        heavy = render.walk_test(entry('CLAUDE.md', 'c.md'), files)
        self.assertFalse(heavy['ok'])
        self.assertEqual(heavy['heavy']['tokens'], 10000)


class FalsePositives010(unittest.TestCase):
    def test_forwarder_flags_are_checked_in_the_sibling_checkout(self):
        base = tempfile.mkdtemp()
        _TEMP_DIRS.append(base)
        home, tools = os.path.join(base, 'home'), os.path.join(base, 'shared-tools')
        for p, body in {
            os.path.join(home, 'CLAUDE.md'): '- Record with `node tools/rec.mjs --game -m x`.\n- Plan with `node tools/plan.mjs --deep`.\n',
            os.path.join(home, 'tools', 'rec.mjs'): 'import { forward } from "./_fw.mjs";\nforward("studio/rec.mjs");\n',
            os.path.join(home, 'tools', 'plan.mjs'): 'import { forward } from "./_fw.mjs";\nforward("studio/plan.mjs");\n',
            os.path.join(home, 'tools', '_fw.mjs'): 'export function forward(rel) {}\n',
            os.path.join(tools, 'studio', 'rec.mjs'): 'const game = process.argv.includes("--game");\n',
        }.items():
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, 'w', encoding='utf-8') as fh:
                fh.write(body)
        rows = {t['key']: t for t in scan.scan([home], dates='off')['tools']}
        self.assertEqual(rows['tools/rec.mjs']['problems'], [])
        self.assertEqual(rows['tools/plan.mjs']['problems'], [])
        self.assertIn('studio/plan.mjs', rows['tools/plan.mjs']['notes'][0])

    def test_vendored_agents_md_and_pointer_agents_md(self):
        d = tree({
            'CLAUDE.md': '- Run the smoke test before merging.\n',
            'AGENTS.md': 'Read CLAUDE.md first.\n' + ''.join(f'- Rule {i}: always run check {i}.\n' for i in range(8)),
            'addons/thing/AGENTS.md': '- Never commit from this folder.\n',
            'addons/thing/plugin.cfg': '[plugin]\n',
        })
        bns = [(b['file'], b['severity']) for b in scan.scan([d], dates='off')['bottlenecks'] if b['kind'] == 'shadowed_entry']
        self.assertEqual(bns, [('AGENTS.md', 'low')])

    def test_thin_pointer_agents_md_is_not_flagged(self):
        d = tree({
            'CLAUDE.md': '- Run the smoke test before merging.\n',
            'AGENTS.md': '# AGENTS.md\n\nEvery rule lives in [CLAUDE.md](CLAUDE.md). Read it first.\n',
        })
        self.assertEqual([b for b in scan.scan([d], dates='off')['bottlenecks'] if b['kind'] == 'shadowed_entry'], [])

    def test_prose_mention_in_a_list_of_files_is_not_flagged(self):
        d = tree({
            'CLAUDE.md': 'Before changing CLAUDE.md, AGENTS.md or STUDIO.md, run the conflict check.\n',
            'AGENTS.md': '- Always run pytest.\n',
        })
        bns = [b for b in scan.scan([d], dates='off')['bottlenecks'] if b['kind'] == 'shadowed_entry' and b['file'] == 'CLAUDE.md']
        self.assertEqual(bns, [])

    def test_archive_folder_is_history(self):
        rule = '- Always run the full migration check before you merge a schema change.\n'
        d = tree({
            'CLAUDE.md': rule + '- Old notes: [archive](docs/_archive/old.md).\n',
            'docs/_archive/old.md': rule + '- Data lived in `data/gone.json`, see `app.py:900`.\n',
            'app.py': 'x = 1\n',
        })
        a = scan.scan([d], dates='off')
        self.assertEqual(a['dead_links'], [])
        self.assertEqual(a['duplicate_pairs'], 0)
        self.assertEqual(a['line_refs'], [])
        self.assertEqual(a['history']['files'], ['docs/_archive/old.md'])
        self.assertEqual([x['ref'] for x in a['history']['dead_links']], ['data/gone.json'])

    def test_links_that_leave_the_repo_are_not_its_dead_links(self):
        base = tree({
            'shop/CLAUDE.md': 'Shared scripts live in `../tools`.\n'
                              '- Always lint with `lib/lint.md` and read `tools/lib/lint.md`.\n'
                              '- Never skip `../elsewhere/x.md` or `../tools/lib/gone.md`.\n'
                              '- Always read `shop/docs/a.md` and [b](docs/b.md).\n'
                              '- Run `node lib/run.mjs`.\n',
            'shop/docs/a.md': 'a\n',
            'tools/.git/HEAD': 'ref\n',
            'tools/lib/lint.md': 'x\n',
            'tools/lib/run.mjs': 'x\n',
        })
        a = scan.scan([os.path.join(base, 'shop')], dates='off')
        self.assertEqual(sorted(x['ref'] for x in a['dead_links']), ['../tools/lib/gone.md', 'docs/b.md'])
        self.assertEqual({x['ref']: x.get('found_in') for x in a['outside_links']},
                         {'lib/lint.md': 'tools', 'tools/lib/lint.md': 'tools', '../elsewhere/x.md': None})
        self.assertEqual((a['summary']['dead_links_sure'], a['summary']['outside_links']), (1, 3))
        self.assertEqual([t['problems'] for t in a['tools'] if t.get('found_in') == 'tools'], [[]])

    def test_dated_file_is_history(self):
        d = tree({
            'CLAUDE.md': '- Old notes: [then](docs/2026-01-31_notes.md), [now](docs/v2026-plan.md).\n',
            'docs/2026-01-31_notes.md': '- Data lived in `data/gone.json`.\n',
            'docs/v2026-plan.md': '- Data lives in `data/new.json`.\n',
        })
        a = scan.scan([d], dates='off')
        self.assertEqual([x['ref'] for x in a['dead_links']], ['data/new.json'])
        self.assertEqual(a['history']['files'], ['docs/2026-01-31_notes.md'])

    def test_fix_first_puts_breaks_before_reasons_before_maybes(self):
        d = tree({
            'CLAUDE.md': '- Always run `scripts/gone.sh`.\n- See `docs/later.md`, then [guide](docs/guide.md).\n',
            'docs/guide.md': '- Never skip [the policy](policy.md).\n',
        })
        a = scan.scan([d], dates='off')
        self.assertEqual([(x['tier'], x['kind']) for x in a['fix_first']][:3], [(1, 'tool'), (1, 'link'), (2, 'reasons')])
        self.assertEqual((a['fix_first'][-1]['kind'], a['fix_first'][-1]['what']), ('path', 'docs/later.md'))
        self.assertIn('### Fix first', scan.format_markdown(a))
        self.assertLessEqual(len(a['fix_first']), 10)

    def test_table_cell_naming_an_entry_file_is_not_a_back_reference(self):
        d = tree({
            'CLAUDE.md': '- Project keys live in [PROJECT.md](PROJECT.md).\n',
            'PROJECT.md': '# Project\n\n| key | meaning | file |\n|---|---|---|\n| instructions | the game repo rules | `CLAUDE.md` |\n',
        })
        a = scan.scan([d], dates='off', includes=('PROJECT.md:read',))
        self.assertFalse(any(b['kind'] == 'back_reference' for b in a['bottlenecks']))


class GitOutputEncoding(unittest.TestCase):
    def test_git_output_with_non_ascii_commit_message_is_read(self):
        # On Windows text=True decodes with the ANSI code page (cp949, cp1252...) and a UTF-8 commit
        # message used to kill the reader thread, so the git result came back empty.
        import drift
        d = tempfile.mkdtemp()
        atexit.register(shutil.rmtree, d, True)
        g = lambda *a: subprocess.run(['git', '-C', d, '-c', 'user.name=t', '-c', 'user.email=t@example.invalid', *a], check=True, capture_output=True)
        g('init', '-q')
        with open(os.path.join(d, 'a.md'), 'w', encoding='utf-8') as f:
            f.write('x\n')
        g('add', 'a.md')
        g('commit', '-q', '-m', '규칙 고침 — règle')
        self.assertIn('규칙 고침 — règle', drift._git(d, 'log', '-1', '--format=%s'))


class V0110Upgrades(unittest.TestCase):
    def test_conditional_ignore_links_and_tools_with_all_refs_guard(self):
        d = tree({
            'CLAUDE.md': '- Read [runbook](docs/live.md) and run `scripts/live_missing.sh`.\n',
            'docs/live.md': '# Live\n- Active step.\n',
            'docs/done_ledger.md': '- Historical pointer `old/gone.json` and `scripts/legacy_only.sh` and `scripts/live_missing.sh`.\n',
            'scripts/app.py': 'import json\nOPEN = "data/optional.json"\n',
            'docs/ops.md': '- Run `python scripts/app.py`.\n',
            '.harness-maze.json': json.dumps({
                'include': ['docs/*.md:read'],
                'ignore_links': [
                    {'file': 'docs/*_ledger.md', 'ref': '*', 'kind': 'ledger', 'why': 'historical path'},
                ],
                'ignore_tools': [
                    {'ref': 'scripts/legacy_only.sh', 'file': 'docs/*_ledger.md', 'exact': True, 'why': 'ledger only'},
                    {'ref': 'scripts/live_missing.sh', 'file': 'docs/*_ledger.md', 'exact': True, 'why': 'must NOT hide live ref'},
                    {'file': 'scripts/app.py', 'ref': 'data/optional.json', 'why': 'generated at runtime'},
                ],
            }),
        })
        out = os.path.join(d, 'audit.json')
        r = run('scan.py', d, '-o', out, '--dates', 'off')
        self.assertEqual(r.returncode, 0, r.stderr)
        a = load(out)
        self.assertEqual(
            a['dead_links'],
            [{'file': 'CLAUDE.md', 'line': 1, 'ref': 'scripts/live_missing.sh', 'source': 'backtick'}],
        )
        self.assertEqual(a['meta']['ignored'], {'links': 3, 'tools': 2})
        self.assertEqual(len(a['meta']['ignored_details']['links']), 3)
        self.assertEqual(a['meta']['ignored_details']['links'][0]['kind'], 'ledger')
        tools = {t['key']: t['problems'] for t in a['tools']}
        self.assertEqual(tools['scripts/legacy_only.sh'], [])
        self.assertEqual(tools['scripts/app.py'], [])
        # Still flagged because CLAUDE.md (outside docs/*_ledger.md) also references it
        self.assertEqual(tools['scripts/live_missing.sh'], ['missing'])

    def test_multi_root_config_merging_and_cross_root_links(self):
        base = tempfile.mkdtemp()
        _TEMP_DIRS.append(base)
        ra = os.path.join(base, 'alpha')
        rb = os.path.join(base, 'beta')
        for p, body in {
            os.path.join(ra, 'CLAUDE.md'): '- See `beta/docs/shared.md` and `../beta/docs/extra.md` and [notes](docs/local.md).\n',
            os.path.join(ra, 'docs', 'local.md'): '- Old `runtime/ignored.json`.\n',
            os.path.join(ra, '.harness-maze.json'): json.dumps({
                'include': ['docs/*.md:read'],
                'ignore_links': [{'file': 'docs/local.md', 'ref': 'runtime/ignored.json', 'why': 'generated'}],
            }),
            os.path.join(rb, 'CLAUDE.md'): '- Read [shared](docs/shared.md).\n',
            os.path.join(rb, 'docs', 'shared.md'): '- Shared rules.\n',
            os.path.join(rb, 'docs', 'extra.md'): '- Extra rules.\n',
            os.path.join(rb, 'docs', 'local.md'): '- Missing in beta `runtime/ignored.json` must NOT be suppressed by alpha.\n',
            os.path.join(rb, '.harness-maze.json'): json.dumps({
                'include': ['docs/*.md:read'],
            }),
        }.items():
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, 'w', encoding='utf-8') as fh:
                fh.write(body)
        out = os.path.join(base, 'multi.json')
        r = run('scan.py', ra, rb, '-o', out, '--dates', 'off')
        self.assertEqual(r.returncode, 0, r.stderr)
        a = load(out)
        self.assertIn('alpha/.harness-maze.json', a['meta']['config'])
        self.assertIn('beta/.harness-maze.json', a['meta']['config'])
        dead = [(x['file'], x['ref']) for x in a['dead_links']]
        self.assertNotIn(('alpha/CLAUDE.md', 'beta/docs/shared.md'), dead)
        self.assertNotIn(('alpha/CLAUDE.md', '../beta/docs/extra.md'), dead)
        self.assertNotIn(('alpha/docs/local.md', 'runtime/ignored.json'), dead)
        self.assertIn(('beta/docs/local.md', 'runtime/ignored.json'), dead)

    def test_baseline_regression_gate_and_single_pass_outputs(self):
        d = tree({
            'CLAUDE.md': '- Known broken [old](docs/missing_old.md).\n',
        })
        base_json = os.path.join(d, 'baseline.json')
        r1 = run('scan.py', d, '-o', base_json, '--dates', 'off')
        self.assertEqual(r1.returncode, 0, r1.stderr)

        # Same state should pass --fail-on-regression even though dead_links == 1
        md_out = os.path.join(d, 'report.md')
        sarif_out = os.path.join(d, 'report.sarif')
        r2 = run('scan.py', d, '--dates', 'off', '--baseline', base_json,
                 '--fail-on-regression', 'dead_links', '--markdown-out', md_out, '--sarif-out', sarif_out)
        self.assertEqual(r2.returncode, 0, r2.stderr)
        self.assertIn('vs baseline', text(md_out))
        self.assertEqual(load(sarif_out)['version'], '2.1.0')

        # Adding a new dead link triggers --fail-on-regression
        with open(os.path.join(d, 'CLAUDE.md'), 'a', encoding='utf-8') as fh:
            fh.write('- New broken [new](docs/missing_new.md).\n')
        r3 = run('scan.py', d, '--dates', 'off', '--baseline', base_json, '--fail-on-regression', 'dead_links')
        self.assertEqual(r3.returncode, 1)
        self.assertIn('dead_links=+1 vs baseline', r3.stderr)

    def test_inline_ignore_link_source_hints_and_backtick_back_ref(self):
        d = tree({
            'CLAUDE.md': (
                '- Read [guide](docs/guide.md) and [typo](docs/guid.md).\n'
                '- Prose mentions `README.md` or `docs/not_here.md`.\n'
                '<!-- harness-maze-ignore -->\n'
                '- Example bad [skip](docs/example_only.md) and `scripts/example_only.sh`.\n'
            ),
            'docs/guide.md': '- Do not touch target repo `CLAUDE.md` without checks.\n',
        })
        a = scan.scan([d], dates='off')
        dead_by_ref = {x['ref']: x for x in a['dead_links']}
        self.assertNotIn('docs/example_only.md', dead_by_ref)
        self.assertEqual(a['meta']['ignored']['inline'], 1)
        self.assertEqual(dead_by_ref['docs/guid.md']['source'], 'markdown')
        self.assertEqual(dead_by_ref['docs/guid.md']['hint'], 'docs/guide.md')
        self.assertEqual(dead_by_ref['docs/not_here.md']['source'], 'backtick')
        self.assertEqual([t['key'] for t in a['tools']], [])

        sarif = json.loads(scan.format_sarif(a))
        levels = {r['message']['text']: r['level'] for r in sarif['runs'][0]['results'] if r['ruleId'] == 'HM001'}
        self.assertTrue(any(k.startswith('Dead link: docs/guid.md') and v == 'warning' for k, v in levels.items()))
        self.assertTrue(any(k == 'Dead link: docs/not_here.md' and v == 'note' for k, v in levels.items()))

        # Prose backtick `CLAUDE.md` in docs/guide.md must NOT trigger back_reference
        self.assertFalse(any(b['kind'] == 'back_reference' for b in a['bottlenecks']))

    def test_runtime_config_mcp_permissions_and_agent_definitions(self):
        fake_token = 'ghp_' + 'a' * 24
        d = tree({
            'CLAUDE.md': '- Keep rules clean.\n',
            '.mcp.json': json.dumps({
                'mcpServers': {
                    'empty_srv': {},
                    'local_missing': {'command': 'python', 'args': ['scripts/mcp_missing.py']},
                    'leaked_srv': {'command': 'npx', 'args': ['-y', 'pkg'], 'env': {'GITHUB_TOKEN': fake_token}},
                }
            }),
            '.claude/settings.json': json.dumps({
                'permissions': {
                    'defaultMode': 'bypassPermissions',
                    'allow': ['Bash(*)'],
                }
            }),
            '.cursor/agents/reviewer.md': '---\nname: reviewer\n---\n',
            '.claude/agents/reviewer2.md': '---\nname: reviewer\ndescription: Code review\n---\nReview diffs.\n',
        })
        a = scan.scan([d], dates='off')
        bns = a['bottlenecks']
        kinds = [b['kind'] for b in bns]
        self.assertIn('mcp_config', kinds)
        self.assertIn('unsafe_permission', kinds)
        self.assertIn('agent_definition', kinds)
        # Ensure hardcoded secret value is never leaked into findings detail/title
        joined = json.dumps(bns)
        self.assertNotIn(fake_token, joined)
        self.assertGreaterEqual(sum(b['kind'] == 'agent_definition' for b in bns), 3)

    def test_sessions_overlay_in_scan_render_and_html(self):
        d = tree({
            'CLAUDE.md': '- Always read [guide](docs/guide.md) or [unused](docs/unused.md).\n',
            'docs/guide.md': '- Build rule.\n',
            'docs/unused.md': '- Rarely opened instructions.\n',
        })
        logs_dir = os.path.join(d, 'logs')
        os.makedirs(logs_dir, exist_ok=True)
        s1 = os.path.join(logs_dir, 's1.jsonl')
        with open(s1, 'w', encoding='utf-8') as fh:
            fh.write(json.dumps({
                'type': 'assistant',
                'message': {'content': [{'type': 'tool_use', 'name': 'Read', 'input': {'file_path': os.path.join(d, 'docs', 'guide.md')}}]},
            }) + '\n')
        s2 = os.path.join(logs_dir, 's2.json')
        with open(s2, 'w', encoding='utf-8') as fh:
            fh.write(json.dumps({'reads': ['CLAUDE.md', 'docs/guide.md']}) + '\n')

        a = scan.scan([d], dates='off', session_paths=[logs_dir])
        sess = a['sessions']
        self.assertEqual(sess['session_count'], 2)
        self.assertEqual(sess['total_reads'], 3)
        self.assertEqual(sess['files']['docs/guide.md'], {'reads': 2, 'sessions': 2, 'session_pct': 100})
        self.assertEqual([c['file'] for c in sess['cold_files']], ['docs/unused.md'])
        self.assertEqual(sess['coverage_pct'], 50)

        page = render.render_html(a, title='Sessions test')
        self.assertIn('Actual session usage', page)
        self.assertIn('docs/unused.md', page)


class V0120Upgrades(unittest.TestCase):
    def test_tunable_thresholds_in_config(self):
        d = tree({
            'CLAUDE.md': ''.join(f'- Rule {i}: keep [doc{i % 3}](docs/d{i % 3}.md) clean.\n' for i in range(15)),
            'docs/d0.md': '# 0\n',
            'docs/d1.md': '# 1\n',
            'docs/d2.md': '# 2\n',
            '.harness-maze.json': json.dumps({
                'thresholds': {'auto_lines': 10, 'entry_router_lines': 10},
            }),
        })
        out = os.path.join(d, 'audit.json')
        r = run('scan.py', d, '-o', out, '--dates', 'off')
        self.assertEqual(r.returncode, 0, r.stderr)
        kinds = [b['kind'] for b in load(out)['bottlenecks']]
        self.assertIn('budget_overflow', kinds)
        self.assertIn('entry_router', kinds)

        # Raising thresholds suppresses both
        with open(os.path.join(d, '.harness-maze.json'), 'w', encoding='utf-8') as fh:
            json.dump({'thresholds': {'auto_lines': 50, 'entry_router_lines': 50}}, fh)
        r2 = run('scan.py', d, '-o', out, '--dates', 'off')
        self.assertEqual(r2.returncode, 0, r2.stderr)
        kinds2 = [b['kind'] for b in load(out)['bottlenecks']]
        self.assertNotIn('budget_overflow', kinds2)
        self.assertNotIn('entry_router', kinds2)

    def test_session_behavior_signals_and_linked_failures(self):
        d = tree({
            'CLAUDE.md': '- Always read [guide](docs/guide.md) and deploy via `bash scripts/deploy.sh`.\n',
            'docs/guide.md': '- Check tests first.\n',
            'scripts/deploy.sh': '#!/bin/sh\necho ok\n',
        })
        log_p = os.path.join(d, 'sess.jsonl')
        events = [
            {'type': 'assistant', 'message': {'content': [
                {'type': 'tool_use', 'id': 'u1', 'name': 'Read', 'input': {'file_path': os.path.join(d, 'docs', 'guide.md')}},
                {'type': 'tool_use', 'id': 'u2', 'name': 'Read', 'input': {'file_path': os.path.join(d, 'docs', 'guide.md')}},
                {'type': 'tool_use', 'id': 'u3', 'name': 'Bash', 'input': {'command': 'bash scripts/deploy.sh'}},
                {'type': 'tool_use', 'id': 'u4', 'name': 'Bash', 'input': {'command': 'bash scripts/deploy.sh'}},
            ]}},
            {'type': 'user', 'message': {'content': [
                {'type': 'tool_result', 'tool_use_id': 'u3', 'is_error': True, 'content': 'boom'},
                {'type': 'tool_result', 'tool_use_id': 'u4', 'is_error': False, 'content': 'exit code 1'},
            ]}},
        ]
        with open(log_p, 'w', encoding='utf-8') as fh:
            for ev in events:
                fh.write(json.dumps(ev) + '\n')

        a = scan.scan([d], dates='off', session_paths=[log_p])
        sess = a['sessions']
        sig_ids = {s['id']: s for s in sess['signals']}
        self.assertIn('repeated_reads', sig_ids)
        self.assertIn('blind_retry', sig_ids)
        self.assertIn('tool_failure_chain', sig_ids)
        self.assertEqual(sig_ids['repeated_reads']['files'], ['docs/guide.md'])
        self.assertEqual(sess['recovery']['total_failures'], 2)
        self.assertEqual(sess['recovery']['unrecovered'], 2)
        self.assertEqual(len(sess['linked_failures']), 1)
        self.assertEqual(sess['linked_failures'][0]['tool'], 'scripts/deploy.sh')
        self.assertEqual(sess['linked_failures'][0]['failures'], 2)
        self.assertEqual(sess['linked_failures'][0]['cited_by'], ['CLAUDE.md'])

        md = scan.format_markdown(a)
        self.assertIn('Session behavior signals', md)
        self.assertIn('scripts/deploy.sh', md)

        page = render.render_html(a, title='Signals test')
        self.assertIn('Session behavior signals', page)
        self.assertIn('save-png', page)
        self.assertIn('static-q', page)
        self.assertIn('data-jump-file', page)

    def test_v0120_interactive_markers_and_detour_inventory_in_showcases(self):
        tiny_html = text(os.path.join(ROOT, 'examples', 'tiny-shop', 'maze.html'))
        self.assertIn('save-png', tiny_html)
        self.assertIn('detour-inv', tiny_html)
        self.assertIn('data-jump-file', tiny_html)
        for slug in ('vscode', 'n8n', 'claude-code-action', 'ruff'):
            p = os.path.join(ROOT, 'examples', slug, 'maze.html')
            body = text(p)
            self.assertIn('save-png', body, slug)
            self.assertIn('data-jump-file', body, slug)
            m = re.search(r'<script id="data" type="application/json">(.*?)</script>', body, re.S)
            self.assertIsNotNone(m, slug)
            json.loads(m.group(1))


if __name__ == '__main__':
    unittest.main()
