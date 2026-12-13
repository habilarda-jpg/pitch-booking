import ast
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
FRONTEND_SRC = ROOT / "frontend" / "src"

VENDOR_LIBRARIES = ("jwt", "psycopg", "psycopg_pool", "supabase", "sqlite3", "sqlalchemy")
DELIVERY_LIBRARIES = ("fastapi", "starlette", "pydantic", "httpx")
SQL = re.compile(r"\bselect\b[\s\S]+\bfrom\b|\binsert\s+into\b|\bdelete\s+from\b|\bfor\s+update\b", re.I)


def python_files(package: str) -> list[Path]:
    return sorted((SRC / package).rglob("*.py"))


def imported_modules(path: Path) -> set[str]:
    modules: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
        elif isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
    return modules


def package_imports(package: str) -> set[str]:
    return set().union(*(imported_modules(path) for path in python_files(package)))


def sql_strings(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and SQL.search(node.value)
    ]


def top_level(module: str) -> str:
    return module.split(".")[0]


@pytest.mark.parametrize(
    ("package", "forbidden"),
    [
        ("pitch_booking/domain", ("pitch_booking.application", "pitch_booking.infrastructure", "pitch_booking.api", "pitch_booking.bootstrap")),
        ("pitch_booking/application", ("pitch_booking.infrastructure", "pitch_booking.api", "pitch_booking.bootstrap")),
        ("pitch_booking/api/controllers", ("pitch_booking.infrastructure", "pitch_booking.domain")),
        ("payment_service/domain", ("payment_service.application", "payment_service.infrastructure", "payment_service.controllers", "payment_service.bootstrap")),
        ("payment_service/application", ("payment_service.infrastructure", "payment_service.controllers", "payment_service.bootstrap")),
        ("payment_service/controllers", ("payment_service.infrastructure", "payment_service.domain")),
    ],
)
def test_dependencies_point_inwards(package, forbidden):
    offending = {m for m in package_imports(package) if m.startswith(forbidden)}
    assert offending == set()


@pytest.mark.parametrize(
    "package",
    ["pitch_booking/domain", "pitch_booking/application", "payment_service/domain", "payment_service/application"],
)
def test_core_is_free_of_frameworks_vendors_and_sql(package):
    imports = {top_level(m) for m in package_imports(package)}
    assert imports & set(VENDOR_LIBRARIES + DELIVERY_LIBRARIES) == set()
    assert [s for path in python_files(package) for s in sql_strings(path)] == []


def test_vendor_libraries_are_only_imported_by_infrastructure_adapters():
    offending = {
        str(path.relative_to(SRC))
        for package in ("pitch_booking", "payment_service")
        for path in python_files(package)
        if "infrastructure" not in path.parts
        and {top_level(m) for m in imported_modules(path)} & set(VENDOR_LIBRARIES)
    }
    assert offending == set()


def string_constants(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)]


@pytest.mark.parametrize(
    ("package", "own_schema", "other_schema"),
    [("pitch_booking", "booking", "payment"), ("payment_service", "payment", "booking")],
)
def test_each_service_only_touches_its_own_schema(package, own_schema, other_schema):
    strings = [s for path in python_files(package) for s in string_constants(path)]
    assert any(re.search(rf"\b{own_schema}\.[a-z_]+", s) for s in strings)
    assert [s for s in strings if re.search(rf"\b{other_schema}\.[a-z_]+", s)] == []


def test_frontend_only_talks_to_supabase_from_models():
    offending = [
        str(path.relative_to(FRONTEND_SRC))
        for path in FRONTEND_SRC.rglob("*.ts*")
        if "@supabase/" in path.read_text(encoding="utf-8") and path.parent.name != "models"
    ]
    assert offending == []


def test_frontend_views_do_not_call_fetch_or_models_with_side_effects():
    offending = [
        str(path.relative_to(FRONTEND_SRC))
        for path in (FRONTEND_SRC / "views").rglob("*.tsx")
        if re.search(r"\bfetch\(|from \"\.\./\.\./models/(auth|http)", path.read_text(encoding="utf-8"))
    ]
    assert offending == []


def test_payment_service_never_stores_or_logs_full_card_numbers():
    forbidden = re.compile(r"card_number|\blogging\b|\bprint\(")
    adapters = list((SRC / "payment_service" / "infrastructure").rglob("*.py"))
    offending = [str(p.relative_to(SRC)) for p in adapters if forbidden.search(p.read_text(encoding="utf-8"))]
    assert offending == []
