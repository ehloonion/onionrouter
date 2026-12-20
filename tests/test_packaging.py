import ast
from pathlib import Path


def test_setup_requires_python_311_or_newer():
    setup_py = Path(__file__).resolve().parents[1] / "setup.py"
    module = ast.parse(setup_py.read_text(encoding="utf-8"))
    requires = None
    classifiers = None
    for node in module.body:
        if not isinstance(node, ast.Expr) or not isinstance(node.value, ast.Call):
            continue
        call = node.value
        if not isinstance(call.func, ast.Name) or call.func.id != "setup":
            continue
        for keyword in call.keywords:
            if keyword.arg == "python_requires":
                requires = ast.literal_eval(keyword.value)
            if keyword.arg == "classifiers":
                classifiers = ast.literal_eval(keyword.value)
    assert requires == ">=3.11"
    assert classifiers is not None
    assert "Programming Language :: Python :: 3.9" not in classifiers
    assert "Programming Language :: Python :: 3.10" not in classifiers
    assert "Programming Language :: Python :: 3.11" in classifiers
    assert "Programming Language :: Python :: 3.13" in classifiers
