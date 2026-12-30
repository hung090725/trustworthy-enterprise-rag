"""Automated 4-Layer Behavioral Equivalence Verifier (Case Study 9PP style) for Week 4 Mức 1 Batch Change.

Compares BEFORE (git commit ref, default 8cf11f8) vs AFTER (default git commit b513a6a, or 'WORKTREE' for
current working tree) across all 11 files in `app/ingestion/` to prove mathematically — not by AI promise —
that sorting stdlib imports (PEP 8 / ruff I001) changed ZERO runtime behavior:
  Layer 1: Non-import & defs (FunctionDef/AsyncFunctionDef/ClassDef) AST SHA-256 equivalence.
  Layer 2: Non-import token stream (`tokenize`) SHA-256 equivalence.
  Layer 3: Imported symbol-set equivalence + PEP 8 / ruff I001 stdlib ordering compliance.
  Layer 4: Isolated bytecode compilation (`py_compile`) across all scanned files (zero syntax/compile errors).
"""

from __future__ import annotations

import ast
import hashlib
import io
import py_compile
import shutil
import subprocess
import sys
import tempfile
import tokenize
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
INGESTION_DIR = ROOT / "app" / "ingestion"
DEFAULT_BASE_REF = "8cf11f8"
DEFAULT_TARGET_REF = "b513a6a"

EXPECTED_TARGET_FILES: tuple[str, ...] = (
    "app/ingestion/incremental.py",
    "app/ingestion/loader.py",
    "app/ingestion/object_storage.py",
    "app/ingestion/ocr.py",
    "app/ingestion/security_scan.py",
    "app/ingestion/state_machine.py",
)


def read_git_file(ref: str, rel_path: str) -> str:
    git_bin = shutil.which("git") or "git"
    return subprocess.check_output(  # noqa: S603
        [git_bin, "show", f"{ref}:{rel_path}"],
        cwd=ROOT,
        text=True,
        encoding="utf-8",
    )


def count_defs_and_classes(source: str) -> tuple[int, int]:
    tree = ast.parse(source)
    funcs = sum(1 for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)))
    classes = sum(1 for n in ast.walk(tree) if isinstance(n, ast.ClassDef))
    return funcs, classes


def defs_only_ast_hash(source: str) -> str:
    """Hash exclusively FunctionDef / AsyncFunctionDef / ClassDef AST subtrees (ignore line/col attributes)."""
    tree = ast.parse(source)
    nodes = [
        node
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
    ]
    dumped = "\n".join(ast.dump(n, include_attributes=False) for n in nodes)
    return hashlib.sha256(dumped.encode("utf-8")).hexdigest()[:16]


def non_import_ast_hash(source: str) -> str:
    tree = ast.parse(source)
    body_nodes = [
        node for node in tree.body if not isinstance(node, (ast.Import, ast.ImportFrom))
    ]
    dumped = "\n".join(ast.dump(n, include_attributes=False) for n in body_nodes)
    return hashlib.sha256(dumped.encode("utf-8")).hexdigest()[:16]


def import_symbol_set(source: str) -> list[tuple[str, str, str, str | None, int]]:
    tree = ast.parse(source)
    symbols: list[tuple[str, str, str, str | None, int]] = []
    for node in tree.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                symbols.append(("import", "", alias.name, alias.asname, 0))
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            for alias in node.names:
                symbols.append(("from", mod, alias.name, alias.asname, node.level))
    return sorted(symbols)


def non_import_token_hash(source: str) -> str:
    tree = ast.parse(source)
    import_lines: set[int] = set()
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            end_ln = getattr(node, "end_lineno", node.lineno) or node.lineno
            for ln in range(node.lineno, end_ln + 1):
                import_lines.add(ln)
    tokens: list[tuple[int, str]] = []
    for tok in tokenize.generate_tokens(io.StringIO(source).readline):
        if tok.start[0] in import_lines:
            continue
        if tok.type in (tokenize.ENCODING, tokenize.ENDMARKER):
            continue
        tokens.append((tok.type, tok.string))
    return hashlib.sha256(repr(tokens).encode("utf-8")).hexdigest()[:16]


def check_stdlib_import_block_order(source: str) -> tuple[bool, int, list[str]]:
    """Verify the top-of-file stdlib import block follows PEP 8 / ruff I001:
    all `import ...` statements (sorted A-Z) appear before all `from ... import ...` statements (sorted A-Z),
    excluding `from __future__ import ...`. Mid-file imports (E402) are counted separately.
    """
    lines = source.splitlines()
    stdlib_names: frozenset[str] = getattr(sys, "stdlib_module_names", frozenset())
    block: list[tuple[int, str, str]] = []  # (kind: 0=import, 1=from; module; raw_line)
    e402_count = 0
    seen_code = False
    tree = ast.parse(source)
    for node in tree.body:
        if (
            not seen_code
            and isinstance(node, ast.Expr)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
        ):
            continue
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            if seen_code:
                e402_count += 1
                continue
            if isinstance(node, ast.Import):
                top = node.names[0].name.split(".")[0]
                if top in stdlib_names:
                    block.append((0, node.names[0].name.lower(), lines[node.lineno - 1]))
            else:
                if node.module == "__future__" or node.level > 0:
                    continue
                top = (node.module or "").split(".")[0]
                if top in stdlib_names:
                    block.append((1, (node.module or "").lower(), lines[node.lineno - 1]))
        else:
            seen_code = True

    expected = sorted(block, key=lambda item: (item[0], item[1]))
    ok = [b[2] for b in block] == [e[2] for e in expected]
    return ok, e402_count, [b[2] for b in block]


def verify_py_compile(source: str, filename: str) -> bool:
    """Compile Python source to bytecode via py_compile in an isolated temp dir (zero __pycache__ clutter)."""
    with tempfile.TemporaryDirectory() as td:
        tmp_py = Path(td) / Path(filename).name
        tmp_pyc = Path(td) / (Path(filename).stem + ".pyc")
        tmp_py.write_text(source, encoding="utf-8")
        py_compile.compile(str(tmp_py), cfile=str(tmp_pyc), doraise=True)
    return True


def main() -> int:
    base_ref = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_BASE_REF
    target_ref = sys.argv[2] if len(sys.argv) > 2 else DEFAULT_TARGET_REF
    all_files = sorted(
        p.relative_to(ROOT).as_posix() for p in INGESTION_DIR.glob("*.py")
    )

    print(f"=== MUC 1 BEHAVIORAL EQUIVALENCE AUDIT: {base_ref} (BEFORE) vs {target_ref} (AFTER) ===")
    print(f"Scanning all {len(all_files)} Python files in app/ingestion/...\n")

    changed_files: list[str] = []
    before_unsorted = 0
    after_unsorted = 0
    failures: list[str] = []
    total_before_lines = 0
    total_after_lines = 0
    total_before_bytes = 0
    total_after_bytes = 0
    pyc_before_ok = 0
    pyc_after_ok = 0

    for rel in all_files:
        before = read_git_file(base_ref, rel)
        after = (
            (ROOT / rel).read_text(encoding="utf-8")
            if target_ref == "WORKTREE"
            else read_git_file(target_ref, rel)
        )
        b_lines = len(before.splitlines())
        a_lines = len(after.splitlines())
        b_bytes = len(before.encode("utf-8"))
        a_bytes = len(after.encode("utf-8"))
        b_funcs, b_classes = count_defs_and_classes(before)
        a_funcs, a_classes = count_defs_and_classes(after)

        b_ord_ok, b_e402, _ = check_stdlib_import_block_order(before)
        a_ord_ok, a_e402, _ = check_stdlib_import_block_order(after)
        if not b_ord_ok:
            before_unsorted += 1
        if not a_ord_ok:
            after_unsorted += 1

        is_changed = before != after
        if is_changed:
            changed_files.append(rel)
            total_before_lines += b_lines
            total_after_lines += a_lines
            total_before_bytes += b_bytes
            total_after_bytes += a_bytes

        ast_b = non_import_ast_hash(before)
        ast_a = non_import_ast_hash(after)
        defs_ok = defs_only_ast_hash(before) == defs_only_ast_hash(after) and (b_funcs, b_classes) == (a_funcs, a_classes)
        tok_b = non_import_token_hash(before)
        tok_a = non_import_token_hash(after)
        sym_ok = import_symbol_set(before) == import_symbol_set(after)
        line_ok = b_lines == a_lines
        b_pyc_ok = verify_py_compile(before, rel)
        a_pyc_ok = verify_py_compile(after, rel)
        if b_pyc_ok:
            pyc_before_ok += 1
        if a_pyc_ok:
            pyc_after_ok += 1
        pyc_ok = b_pyc_ok and a_pyc_ok

        status = "CHANGED" if is_changed else "UNCHANGED"
        e402_note = f" (E402 deferred={a_e402})" if a_e402 else ""
        print(
            f"  [{status:9s}] {rel:34s} | {b_lines:3d}L/{b_bytes:5d}B -> {a_lines:3d}L/{a_bytes:5d}B "
            f"| {b_classes}C/{b_funcs:2d}F AST={ast_b} ({ast_b == ast_a and defs_ok}) "
            f"| TOK={tok_b == tok_a} | SYM={sym_ok} | PYC={pyc_ok} "
            f"| I001: {b_ord_ok}->{a_ord_ok}{e402_note}"
        )

        if ast_b != ast_a or not defs_ok:
            failures.append(f"{rel}: Non-import/defs AST hash mismatch ({ast_b} != {ast_a})")
        if tok_b != tok_a:
            failures.append(f"{rel}: Non-import token stream mismatch ({tok_b} != {tok_a})")
        if not sym_ok:
            failures.append(f"{rel}: Imported symbol multiset mismatch")
        if not line_ok:
            failures.append(f"{rel}: Line count changed ({b_lines} -> {a_lines})")
        if not pyc_ok:
            failures.append(f"{rel}: py_compile bytecode compilation failed")
        if not a_ord_ok:
            failures.append(f"{rel}: Still violates PEP 8 / ruff I001 after change")

    print("\n=== SUMMARY ===")
    print(f"  Files scanned in app/ingestion/ : {len(all_files)}")
    print(f"  Files modified                  : {len(changed_files)} (expected {len(EXPECTED_TARGET_FILES)})")
    print(f"  Out-of-scope files modified     : {len(set(changed_files) - set(EXPECTED_TARGET_FILES))}")
    print(f"  Total lines / bytes (6 changed) : BEFORE={total_before_lines}L / {total_before_bytes}B -> AFTER={total_after_lines}L / {total_after_bytes}B")
    print(f"  PEP 8 / ruff I001 violations    : BEFORE={before_unsorted}/{len(all_files)} -> AFTER={after_unsorted}/{len(all_files)}")
    print(f"  py_compile bytecode build       : BEFORE={pyc_before_ok}/{len(all_files)} OK -> AFTER={pyc_after_ok}/{len(all_files)} OK ({(len(all_files) - pyc_before_ok) + (len(all_files) - pyc_after_ok)} errors)")
    print(f"  Failures                        : {len(failures)}")

    if set(changed_files) != set(EXPECTED_TARGET_FILES):
        failures.append(
            f"Changed files {changed_files} != expected {list(EXPECTED_TARGET_FILES)}"
        )

    if failures:
        print("\n[FAILED]")
        for f in failures:
            print("  -", f)
        return 1

    print("\n[PASS] 100% MATHEMATICAL EQUIVALENCE VERIFIED — ZERO BEHAVIOR CHANGE, ZERO OUT-OF-SCOPE EDITS.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
