from __future__ import annotations

import ast
import difflib
import pathlib


ROOT = pathlib.Path(__file__).resolve().parents[1]


def method_source(path: pathlib.Path, class_name: str, method_name: str) -> str:
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == class_name:
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name == method_name:
                    segment = ast.get_source_segment(source, item)
                    if segment is not None:
                        return segment
    raise RuntimeError(f"{class_name}.{method_name} not found in {path.name}")


def main() -> int:
    old = ROOT / "livezoom.test.py"
    new = ROOT / "livezoom_pyside6.py"
    methods = (
        ("_RecordingEdgeProxy", "mag_hide"),
        ("_RecordingEdgeProxy", "_activate_prepared_proxy"),
        ("_RecordingEdgeProxy", "arm_zone"),
        ("_RecordingEdgeProxy", "_park_persistent_proxy"),
        ("_RecordingEdgeProxy", "enter_zone"),
        ("RecordingCursorGuard", "_run"),
    )
    intentional_differences = {
        ("_RecordingEdgeProxy", "_activate_prepared_proxy"),
        ("_RecordingEdgeProxy", "_park_persistent_proxy"),
        ("_RecordingEdgeProxy", "enter_zone"),
        ("RecordingCursorGuard", "_run"),
    }
    unexpected_differences = []
    for class_name, method_name in methods:
        left = method_source(old, class_name, method_name)
        right = method_source(new, class_name, method_name)
        print(f"\n===== {class_name}.{method_name} =====")
        if left == right:
            print("IDENTICAL")
            continue
        diff = difflib.unified_diff(
            left.splitlines(), right.splitlines(),
            fromfile=f"{old.name}:{class_name}.{method_name}",
            tofile=f"{new.name}:{class_name}.{method_name}",
            lineterm="")
        if (class_name, method_name) in intentional_differences:
            print("EXPECTED_DIVERGENCE")
        else:
            unexpected_differences.append(f"{class_name}.{method_name}")
            print("\n".join(diff))
    if unexpected_differences:
        print("Unexpected differences: " + ", ".join(unexpected_differences))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
