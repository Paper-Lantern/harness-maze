"""python3 -m unittest discover tests"""
import json, os, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, 'skills', 'harness-maze', 'scripts')
sys.path.insert(0, SCRIPTS)
import scan, label, render  # noqa: E402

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
    for rel, text in files.items():
        p = os.path.join(d, *rel.split('/'))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'w', encoding='utf-8') as fh:
            fh.write(text)
    return d


def run(script, *args):
    return subprocess.run([sys.executable, os.path.join(SCRIPTS, script), *args], capture_output=True, text=True)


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
        ]) + '\n'})
        s = scan.scan([d])['summary']
        self.assertEqual(s['languages'], {'latin-other': 4, 'ja': 2, 'zh': 2})
        self.assertEqual((s['unjudged'], s['unjudged_pct'], s['directive']), (8, 100, 0))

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

    def test_example_rebuilds_to_the_committed_files(self):
        d = tempfile.mkdtemp()
        audit, page = os.path.join(d, 'audit.json'), os.path.join(d, 'maze.html')
        steps = [('scan.py', 'harness', '--include', 'docs/*.md:read', '--concepts', 'concepts.json', '-o', audit),
                 ('label.py', 'apply', audit, 'labels.json'),
                 ('render.py', audit, 'flows.json', '-o', page)]
        for s in steps:
            r = subprocess.run([sys.executable, os.path.join(SCRIPTS, s[0]), *s[1:]], cwd=self.EX, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
        for name, built in (('audit.json', audit), ('maze.html', page)):
            self.assertEqual(text(built), text(os.path.join(self.EX, name)), name)
        self.assertNotIn('</script><', json.dumps(load(audit)))


if __name__ == '__main__':
    unittest.main()
