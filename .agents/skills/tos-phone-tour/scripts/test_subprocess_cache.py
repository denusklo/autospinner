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
