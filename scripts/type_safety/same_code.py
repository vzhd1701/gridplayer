"""Whether only types were written since a commit: `just typing-same-code [commit]`,
the last one if none is given.

Compares each Python file changed with the annotations taken out of both. Fails
where anything else differs. Says what is to be looked at by eye, too: what is
imported now as the app runs, which can make a cycle, and annotations in the
body of a class, which make fields of it in a pydantic model or a dataclass.
"""

import ast
import subprocess
import sys
from collections.abc import Iterator
from itertools import zip_longest
from pathlib import Path
from typing import TypeGuard

ROOT = Path(__file__).resolve().parents[2]

# what is only there for types
TYPING_MODULES = {"collections.abc", "typing"}

# the line it is on, how deep it is in functions and classes, and its text
Statement = tuple[int, int, str]


def main() -> None:
    commit = sys.argv[1] if len(sys.argv) > 1 else "HEAD"

    others = is_to_look_at = False
    for line in _git("diff", "--name-status", "--no-renames", commit).splitlines():
        status, name = line.split("\t")
        if not name.endswith(".py"):
            continue
        if status != "M":
            print(f"DIFFERS   {name}: {'made' if status == 'A' else 'gone'}")
            others = True
            continue

        before = _git("show", f"{commit}:{name}")
        after = (ROOT / name).read_text("utf-8")

        if place := difference(before, after):
            print(f"DIFFERS   {name}: {place}")
            others = True
        for what in to_look_at(before, after):
            print(f"look at   {name}: {what}")
            is_to_look_at = True

    for name in _git("ls-files", "--others", "--exclude-standard").splitlines():
        if name.endswith(".py"):
            print(f"DIFFERS   {name}: made")
            others = True

    if others:
        raise SystemExit(1)
    print(f"Only types were written{', if those are fine' * is_to_look_at}")


def _git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=ROOT, capture_output=True, check=True, encoding="utf-8"
    ).stdout


def difference(before: str, after: str) -> str | None:
    """The first place, in the code after, that isn't the same but for types."""

    old, new = (list(_statements(_without_types(code))) for code in (before, after))

    for was, now in zip_longest(old, new):
        if now is None:
            return f"no longer has {_first_line(was)}"
        # (the line it is on may be another)
        if was is None or was[1:] != now[1:]:
            return f"line {now[0]}: {_first_line(now)}"

    return None


def _first_line(statement: Statement) -> str:
    return statement[2].splitlines()[0]


def to_look_at(before: str, after: str) -> list[str]:
    old, new = ast.parse(before), ast.parse(after)

    found = []
    for what, those in (("imports", _imports), ("has the field", _class_fields)):
        was, now = those(old), those(new)
        found += [f"no longer {what} {one}" for one in sorted(was - now)]
        found += [f"{what} {one}" for one in sorted(now - was)]

    return found


def _statements(tree: ast.Module) -> Iterator[Statement]:
    """Each statement down to those in functions and classes, a block's own
    line apart from what is in it."""

    def go(body: list[ast.stmt], depth: int) -> Iterator[Statement]:
        for node in body:
            if isinstance(node, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
                inside, node.body = node.body, []
                yield node.lineno, depth, ast.unparse(node)
                yield from go(inside, depth + 1)
            else:
                yield node.lineno, depth, ast.unparse(node)

    return go(tree.body, 0)


def _without_types(code: str) -> ast.Module:
    tree = ast.parse(code)
    # told of apart; one anywhere else is code as any other
    tree.body = [
        node
        for node in tree.body
        if not _is_import(node) and not _is_only_for_types(node)
    ]

    return ast.fix_missing_locations(_WithoutTypes().visit(tree))


def _is_import(node: ast.stmt) -> TypeGuard[ast.Import | ast.ImportFrom]:
    # (that one changes what annotations are as the app runs)
    if isinstance(node, ast.ImportFrom):
        return node.module != "__future__"
    return isinstance(node, ast.Import)


def _is_only_for_types(node: ast.stmt) -> bool:
    """A type variable, or a protocol that nothing asks about as the app runs."""

    if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
        return ast.unparse(node.value.func) in {"TypeVar", "ParamSpec"}
    return (
        isinstance(node, ast.ClassDef)
        and [ast.unparse(base) for base in node.bases] == ["Protocol"]
        and not node.decorator_list
    )


class _WithoutTypes(ast.NodeTransformer):
    def visit_arg(self, node: ast.arg) -> ast.arg:
        node.annotation = None
        return node

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.FunctionDef | None:
        if [ast.unparse(one) for one in node.decorator_list] == ["overload"]:
            return None
        node.returns = None
        self.generic_visit(node)
        return node

    def visit_AsyncFunctionDef(
        self, node: ast.AsyncFunctionDef
    ) -> ast.AsyncFunctionDef:
        node.returns = None
        self.generic_visit(node)
        return node

    def visit_AnnAssign(self, node: ast.AnnAssign) -> ast.stmt | None:
        self.generic_visit(node)
        if node.value is None:
            return None
        return ast.copy_location(ast.Assign([node.target], node.value), node)

    def visit_If(self, node: ast.If) -> ast.stmt | list[ast.stmt]:
        self.generic_visit(node)
        if ast.unparse(node.test) in {"TYPE_CHECKING", "typing.TYPE_CHECKING"}:
            # what is after its `else:` runs
            return node.orelse
        return node

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        # gives back what it is given
        if ast.unparse(node.func) == "cast" and len(node.args) == 2:
            return node.args[1]
        return node


def _imports(tree: ast.Module) -> set[str]:
    """What the module imports first of all, as the app runs, but for what is
    only of types."""

    found = set()
    for node in filter(_is_import, tree.body):
        if isinstance(node, ast.Import):
            found.update(ast.unparse(alias) for alias in node.names)
        elif node.module not in TYPING_MODULES:
            where = f"{'.' * node.level}{node.module or ''}"
            found.update(f"{where}.{ast.unparse(alias)}" for alias in node.names)

    return found


def _class_fields(tree: ast.Module) -> set[str]:
    """What is annotated in a class, and as what."""

    return {
        f"{node.name}.{ast.unparse(child.target)}: {ast.unparse(child.annotation)}"
        for node in ast.walk(tree)
        if isinstance(node, ast.ClassDef)
        for child in node.body
        if isinstance(child, ast.AnnAssign)
    }


if __name__ == "__main__":
    main()
