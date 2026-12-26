"""A test class that starts after the call of unittest.main() never runs (work order 99).

Usage: python -B docs/shared-harness/check_test_classes.py [--root DIR] [FILE ...]
Without FILE it checks every test_*.py or test-*.py file under DIR (default: the repository), with the same skip folders as run-tests.js.
A folder whose name starts with a dot and that holds no tracked file is a scratch copy: it is not entered, as in run-tests.js (issue #105).
A file is read with the `ast` module, so `unittest.main()` inside a string, a docstring or a comment is not a call.
The call that counts stands at module level (also inside `if __name__ == "__main__":`, `try` or `with`, never inside a def or class).
Test class: a class whose base name ends with `TestCase`, whose name starts with `Test`, or that has a method named `test...`.
Output: one line per finding `FILE:LINE: test class NAME starts after unittest.main() at line N (it never runs)`; a file that cannot be parsed
is a finding too. Exit 0: no finding, 1: findings, 2: usage.
Limits (review 99, false negatives that no file has today): a `unittest.main()` inside a wrapper function that the main block calls, `TextTestRunner().run(...)` and `pytest.main` are not seen.
`main = unittest.main` (an alias by assignment) is seen. The folder walk skips the SKIP_DIRS folders without entering them.
Why: the reviews of 2026-12 found whole test files whose classes were written below the `unittest.main()` line: green, and the tests never ran.
"""
import ast
import os
import subprocess
import sys
from pathlib import Path

SKIP_DIRS = {'.git', 'node_modules', '.venv', 'screenshots', '__pycache__', 'portfolio-assets'}


def _names_for_unittest(tree):
    """Names that stand for the unittest module and names that stand for unittest.main itself."""
    modules, mains = set(), set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == 'unittest':
                    modules.add(alias.asname or 'unittest')
        elif isinstance(node, ast.ImportFrom) and node.module == 'unittest':
            for alias in node.names:
                if alias.name == 'main':
                    mains.add(alias.asname or 'main')
    for node in ast.walk(tree):   # second pass: the aliases by assignment need the module names of the first pass
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Attribute) and node.value.attr == 'main' \
                and isinstance(node.value.value, ast.Name) and node.value.value.id in modules:
            for target in node.targets:
                if isinstance(target, ast.Name):
                    mains.add(target.id)
    return modules, mains


def _module_level_nodes(tree):
    """Every node outside a def, lambda or class body (the statements that run when the file runs as a script)."""
    stack = list(tree.body)
    while stack:
        node = stack.pop()
        yield node
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue
        stack.extend(ast.iter_child_nodes(node))


def main_call_line(tree):
    """Line of the first module-level call of unittest.main (any import spelling), or None."""
    modules, mains = _names_for_unittest(tree)
    lines = []
    for node in _module_level_nodes(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if isinstance(func, ast.Attribute) and func.attr == 'main' and isinstance(func.value, ast.Name) and func.value.id in modules:
            lines.append(node.lineno)
        elif isinstance(func, ast.Name) and func.id in mains:
            lines.append(node.lineno)
    return min(lines) if lines else None


def is_test_class(node):
    if node.name.startswith('Test'):
        return True
    for base in node.bases:
        name = base.attr if isinstance(base, ast.Attribute) else base.id if isinstance(base, ast.Name) else ''
        if name.endswith('TestCase'):
            return True
    return any(isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name.startswith('test') for item in node.body)


def check_source(source, name='<source>'):
    """Findings of one file's text: a list of (line, message)."""
    try:
        tree = ast.parse(source, filename=name)
    except (SyntaxError, ValueError) as error:
        return [(getattr(error, 'lineno', None) or 1, f'cannot parse the file: {error}')]
    line = main_call_line(tree)
    if line is None:
        return []
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.lineno > line and is_test_class(node):
            found.append((node.lineno, f'test class {node.name} starts after unittest.main() at line {line} (it never runs)'))
    return sorted(found)


def check_file(path):
    return [f'{path}:{line}: {message}' for line, message in check_source(Path(path).read_text(encoding='utf-8-sig'), str(path))]


def tracked_dot_folders(root):
    """The folders below root whose name starts with a dot and that hold a tracked file; None when git has no answer (then every folder is entered)."""
    try:
        done = subprocess.run(['git', '-C', str(root), 'ls-files'], capture_output=True, encoding='utf-8', errors='replace')
    except OSError:
        return None
    if done.returncode:
        return None
    parents = (parent for line in done.stdout.splitlines() for parent in Path(line).parents)
    return {parent.as_posix() for parent in parents if parent.name.startswith('.')}


def discover(root):
    out = []
    known = tracked_dot_folders(root)
    for folder, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS   # never enter .venv, .git, screenshots ...
                   and (known is None or not d.startswith('.') or (Path(folder) / d).relative_to(root).as_posix() in known)]
        for name in names:
            if name.startswith(('test_', 'test-')) and name.endswith('.py') and '.bak' not in name:
                out.append(Path(folder) / name)
    return sorted(out)


def main(argv):
    args = list(argv)
    root = Path(__file__).resolve().parents[2]
    if '--root' in args:
        i = args.index('--root')
        if i + 1 >= len(args):
            print('usage: check_test_classes.py [--root DIR] [FILE ...]', file=sys.stderr)
            return 2
        root = Path(args[i + 1]).resolve()
        del args[i:i + 2]
    if any(a.startswith('--') for a in args):
        print('usage: check_test_classes.py [--root DIR] [FILE ...]', file=sys.stderr)
        return 2
    files = [Path(a) for a in args] or discover(root)
    findings = []
    for path in files:
        findings.extend(check_file(path))
    for line in findings:
        print(line)
    if findings:
        print(f'TEST_CLASS_ORDER FAIL: {len(findings)} finding(s) in {len(files)} file(s)')
        return 1
    print(f'TEST_CLASS_ORDER PASS: {len(files)} file(s), no test class after unittest.main()')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
