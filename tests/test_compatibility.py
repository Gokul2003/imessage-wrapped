"""Python 3.9 (Apple's own) to 3.14, checked without having to install them all."""
import ast
import os
import re
import shutil
import subprocess
import sys
import tokenize

import pytest

from conftest import ROOT
from test_privacy import tracked_files

SOURCES = [f for f in tracked_files() if f.suffix == ".py"]


@pytest.mark.parametrize("path", SOURCES, ids=[f.relative_to(ROOT).as_posix() for f in SOURCES])
def test_source_is_python_39(path):
    text = path.read_text(encoding="utf-8")
    tree = ast.parse(text, str(path), feature_version=(3, 9))
    lazy = any(isinstance(n, ast.ImportFrom) and n.module == "__future__" and any(a.name == "annotations" for a in n.names) for n in tree.body)
    for node in ast.walk(tree):
        assert type(node).__name__ not in ("Match", "TryStar", "TypeAlias"), "line %d" % node.lineno
        if lazy or not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.AnnAssign)):
            continue
        a = [node.annotation] if isinstance(node, ast.AnnAssign) else [
            x.annotation for x in node.args.args + node.args.kwonlyargs + node.args.posonlyargs if x.annotation] + ([node.returns] if node.returns else [])
        for part in a:
            assert not any(isinstance(x, ast.BinOp) and isinstance(x.op, ast.BitOr) for x in ast.walk(part)), \
                "line %d: X | Y needs Python 3.10" % node.lineno
    newer = re.search(r"\bdatetime\.UTC\b|\bfrom datetime import .*\bUTC\b|\bimport tomllib\b|\bitertools\.(?:pairwise|batched)\b|\bzip\([^\n]*strict\s*=", text)
    assert not newer, newer.group()


def quotes(token):
    """The quote characters of a string token: ", ', \"\"\" or \'\'\'."""
    text = token.lstrip("rRbBfFuU")
    return text[:3] if text[:3] in ('"""', "'''") else text[:1]


@pytest.mark.skipif(sys.version_info < (3, 12), reason="older Pythons refuse such files on their own")
@pytest.mark.parametrize("path", SOURCES, ids=[f.relative_to(ROOT).as_posix() for f in SOURCES])
def test_no_f_strings_that_need_python_312(path):
    """f"{d["key"]}": the same quotes inside the braces, or a backslash or comment there."""
    found, outer = [], []
    with open(path, "rb") as f:
        for t in tokenize.tokenize(f.readline):
            kind = tokenize.tok_name[t.type]
            if kind in ("STRING", "FSTRING_START") and outer:
                if any(quotes(t.string)[0] == q[0] and len(quotes(t.string)) >= len(q) for q in outer) or "\\" in t.string:
                    found.append(t.start[0])
            if kind == "COMMENT" and outer:
                found.append(t.start[0])
            if kind == "FSTRING_START":
                outer.append(quotes(t.string))
            elif kind == "FSTRING_END":
                outer.pop()
    assert not found, "line %s" % sorted(set(found))


def other_pythons():
    found = {}
    for name in ["/usr/bin/python3"] + ["python3.%d" % n for n in range(9, 15)]:
        exe = shutil.which(name)
        if not exe:
            continue
        if exe == "/usr/bin/python3" and sys.platform == "darwin":
            # Without the command line tools this is a stub that opens an install window
            tools = subprocess.run(["/usr/bin/xcode-select", "-p"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, encoding="utf-8")
            if tools.returncode or not os.access(tools.stdout.strip() + "/usr/bin/python3", os.X_OK):
                continue
        found[name] = exe
    return found


@pytest.mark.parametrize("name", list(other_pythons()) or [pytest.param("none", marks=pytest.mark.skip("no other Python here"))])
def test_every_python_on_this_mac_can_read_the_sources(name):
    code = "import sys\nfor f in sys.argv[1:]:\n    compile(open(f, encoding='utf-8').read(), f, 'exec')\nprint('ok')"
    p = subprocess.run([other_pythons()[name], "-I", "-c", code] + [str(f) for f in SOURCES], stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8")
    assert p.returncode == 0 and "ok" in p.stdout, p.stderr[-1500:]


def test_every_import_is_a_listed_requirement():
    """A fresh install has only what requirements*.txt name."""
    package = {"sklearn": "scikit-learn", "Contacts": "pyobjc-framework-contacts", "Foundation": "pyobjc-framework-contacts",
               "dateutil": "python-dateutil"}
    listed = set()
    for f in ROOT.glob("requirements*.txt"):
        listed |= {re.split(r"[<>=!~;\[ ]", line.strip())[0].lower() for line in f.read_text(encoding="utf-8").splitlines()
                   if line.strip() and not line.startswith(("#", "-"))}
    own = {f.stem for f in ROOT.glob("*.py")} | {d.name for d in ROOT.iterdir() if d.is_dir()} | {
        f.stem for folder in ("tests", "web", "mac") for f in (ROOT / folder).rglob("*.py")}
    standard = getattr(sys, "stdlib_module_names", None)
    if standard is None:
        pytest.skip("needs Python 3.10 to know the standard library")
    missing = set()
    for f in SOURCES:
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                [node.module] if isinstance(node, ast.ImportFrom) and node.module and not node.level else []
            for n in names:
                top = n.split(".")[0]
                if top not in standard and top not in own and package.get(top, top).lower() not in listed:
                    missing.add("%s (%s)" % (top, f.name))
    assert not missing
