"""Test: the subprocess cache key covers the files a program loads (require / import graph)."""
import shutil
import tempfile
import unittest
from pathlib import Path

import subprocess_cache as sc

ROOT = Path(__file__).resolve().parents[4]


class KeyCoversDependencies(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp/'phone').mkdir()
        (self.tmp/'phone/main.js').write_text("const a = require('../algo.js');\nfunction f(){ return require('./late'); }\n")
        (self.tmp/'algo.js').write_text("const b = require('./phone/deep.js');\n")
        (self.tmp/'phone/deep.js').write_text('1')
        (self.tmp/'phone/late.js').write_text('1')
        (self.tmp/'phone/tool.py').write_text('import helper\nfrom other import x\n')
        (self.tmp/'phone/helper.py').write_text('X=1\n')
        (self.tmp/'phone/other.py').write_text('x=1\n')

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def key(self, name):
        return sc.key(['node', str(self.tmp/name)], b'')

    def test_every_dependency_changes_the_key(self):
        for name, dep in (('phone/main.js', 'algo.js'), ('phone/main.js', 'phone/deep.js'), ('phone/main.js', 'phone/late.js'),
                          ('phone/tool.py', 'phone/helper.py'), ('phone/tool.py', 'phone/other.py')):
            before = self.key(name)
            f = self.tmp/dep
            old = f.read_text()
            f.write_text(old + '\n// change\n')
            self.assertNotEqual(before, self.key(name), dep)
            f.write_text(old)
            self.assertEqual(before, self.key(name))

    def test_cycle_is_safe(self):
        (self.tmp/'phone/deep.js').write_text("require('../algo.js')")
        self.key('phone/main.js')

    def test_real_solver_graph(self):
        names = {p.name for p in sc.local_deps(ROOT/'phone/autospin.js')}
        self.assertTrue({'algorithm.js', 'parallel.js', 'puzzle-outline.js', 'puzzle-mode.js'} <= names, names)
        shadow = {p.name for p in sc.local_deps(ROOT/'phone/tools/shadow_board.py')}
        self.assertTrue({'rune_data.py', 'model_store.py', 'train_cell_classifier.py'} <= shadow, shadow)

    def test_layout_data_is_covered_when_layout_py_is_in_the_closure(self):
        tools = self.tmp/'phone/tools'
        tools.mkdir()
        (tools/'layout.py').write_text('X=1\n')
        (tools/'reader.py').write_text('import layout\n')
        geo = self.tmp/'.agents/skills/tos-phone-tour/layouts/v1/geometry.json'
        geo.parent.mkdir(parents=True)
        geo.write_text('{"cell": 1}')
        before = sc.key(['python', str(tools/'reader.py')], b'')
        geo.write_text('{"cell": 2}')
        self.assertNotEqual(before, sc.key(['python', str(tools/'reader.py')], b''))

    def test_comma_and_dotted_imports_and_same_names_in_other_folders(self):
        (self.tmp/'phone/multi.py').write_text('import helper, other\n')
        (self.tmp/'phone/dotted.py').write_text('import helper.sub\n')
        self.assertEqual({p.name for p in sc.local_deps(self.tmp/'phone/multi.py')}, {'helper.py', 'other.py'})
        (self.tmp/'phone/helper').mkdir()
        (self.tmp/'phone/helper/sub.py').write_text('1\n')
        self.assertEqual([p.name for p in sc.local_deps(self.tmp/'phone/dotted.py')], ['sub.py'])
        (self.tmp/'a').mkdir(); (self.tmp/'b').mkdir()
        (self.tmp/'a/m.js').write_text("require('./x.js')"); (self.tmp/'b/m.js').write_text("require('./x.js')")
        (self.tmp/'a/x.js').write_text('1'); (self.tmp/'b/x.js').write_text('2')
        self.assertNotEqual(sc.closure_digest(self.tmp/'a/m.js'), sc.closure_digest(self.tmp/'b/m.js'))
        swapped = sc.closure_digest(self.tmp/'a/m.js')
        (self.tmp/'a/x.js').write_text('2')   # now a/ == b/ in content, but the paths differ
        self.assertNotEqual(swapped, sc.closure_digest(self.tmp/'a/m.js'))

    def test_real_shadow_reader_closure_includes_the_layout_files(self):
        self.assertEqual(sc.data_dirs(ROOT/'phone/tools/layout.py')[0].name, 'layouts')

    def test_strict_miss_on_one_line_algorithm_change(self):
        # the work order check: a one-line change in algorithm.js changes the autospin.js key
        work = Path(tempfile.mkdtemp())
        try:
            shutil.copytree(ROOT/'phone', work/'phone', ignore=shutil.ignore_patterns('screenshots', 'datasets', 'fixtures'))
            shutil.copy(ROOT/'algorithm.js', work/'algorithm.js')
            before = sc.key(['node', str(work/'phone/autospin.js'), '--dry'], b'')
            with open(work/'algorithm.js', 'a') as f:
                f.write('\n// one line\n')
            self.assertNotEqual(before, sc.key(['node', str(work/'phone/autospin.js'), '--dry'], b''))
        finally:
            shutil.rmtree(work)


if __name__ == '__main__':
    unittest.main()
