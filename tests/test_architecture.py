import ast
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "src" / "pitch_booking"


def imported_modules(package: str) -> set[str]:
    modules: set[str] = set()
    for path in (SRC / package).rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                modules.add(node.module)
            elif isinstance(node, ast.Import):
                modules.update(alias.name for alias in node.names)
    return modules


@pytest.mark.parametrize(
    ("package", "forbidden"),
    [
        ("domain", ("pitch_booking.application", "pitch_booking.infrastructure", "pitch_booking.api", "fastapi", "pydantic", "httpx")),
        ("application", ("pitch_booking.infrastructure", "pitch_booking.api", "fastapi", "pydantic", "httpx")),
        ("api/controllers", ("pitch_booking.infrastructure", "pitch_booking.domain")),
    ],
)
def test_dependencies_point_inwards(package, forbidden):
    offending = {m for m in imported_modules(package) if m.startswith(forbidden)}
    assert offending == set()
