from harness import check, instead, python

ONE = "def test_one():\n    pass\n"


def collect(files, *options):
    args = ["--collect-only", "-p", "no:cacheprovider", *options]
    code = f"import sys, pytest; sys.exit(pytest.main({args!r}))"
    done = python(code, files={"pytest.ini": "[pytest]\n"} | files)
    if done.returncode not in (0, 5):
        raise RuntimeError(done.stdout[-300:])
    return done.stdout


def ids(files):
    return {line for line in collect(files, "-q").splitlines() if "::" in line}


@check("tree-module-top")
def module_at_top_level():
    return any(
        line.startswith("<Module") for line in collect({"test_a.py": ONE}).splitlines()
    )


@instead("tree-module-top")
def directory_at_top_level():
    return any(
        line.startswith("<Dir") for line in collect({"test_a.py": ONE}).splitlines()
    )


YAML_CONFTEST = """
import pytest

def pytest_collect_file(parent, file_path):
    if file_path.suffix == ".yaml":
        return YamlFile.from_parent(parent, path=file_path)

class YamlFile(pytest.File):
    def collect(self):
        yield YamlItem.from_parent(self, name="hello")

class YamlItem(pytest.Item):
    def runtest(self):
        pass
"""


@check("tree-package")
def package_in_the_tree():
    files = {
        "nonpython/__init__.py": "",
        "nonpython/conftest.py": YAML_CONFTEST,
        "nonpython/test_simple.yaml": "hello: 1\n",
    }
    return "<Package nonpython>" in collect(files)


@check("start-dir")
def starting_folder():
    files = {"test_outer.py": ONE, "inner/test_inner.py": ONE}
    limited = files | {"pytest.ini": "[pytest]\ntestpaths = inner\n"}
    return ids(limited) == {"inner/test_inner.py::test_one"} and len(ids(files)) == 2


@check("file-pattern")
def file_pattern():
    files = {"test_a.py": ONE, "b_test.py": ONE, "other.py": ONE}
    return ids(files) == {"test_a.py::test_one", "b_test.py::test_one"}


@check("norecurse")
def norecurse():
    files = {
        "pytest.ini": "[pytest]\nnorecursedirs = skipme\n",
        "skipme/test_no.py": ONE,
        "keep/test_yes.py": ONE,
    }
    return ids(files) == {"keep/test_yes.py::test_one"}


@check("test-prefix")
def test_prefix():
    body = ONE + "def helper():\n    pass\n"
    return ids({"test_a.py": body}) == {"test_a.py::test_one"}


@check("rootdir-package")
def package_name():
    body = "def test_one():\n    assert __name__ == 'foo.test_a'\n"
    code = "import sys, pytest; sys.exit(pytest.main(['-q', '-p', 'no:cacheprovider']))"
    files = {"pytest.ini": "[pytest]\n", "foo/__init__.py": "", "foo/test_a.py": body}
    return python(code, files=files).returncode == 0


@check("unittest")
def unittest_cases():
    body = (
        "import unittest\n"
        "class Sums(unittest.TestCase):\n"
        "    def test_sum(self):\n"
        "        pass\n"
    )
    return ids({"test_a.py": body}) == {"test_a.py::Sums::test_sum"}
