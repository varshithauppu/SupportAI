import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.parametrize(
    ("entrypoint_name", "modules"),
    [
        (
            "customer_chat.py",
            [
                "frontend.runtime_config",
                "frontend.direct_services",
                "order_tracking",
                "supportai_ui",
            ],
        ),
        (
            "admin_dashboard.py",
            [
                "frontend.runtime_config",
                "frontend.direct_services",
                "conversation_sentiment",
                "supportai_ui",
                "ticket_assignments",
            ],
        ),
    ],
)
def test_streamlit_entrypoint_imports_work_from_its_script_directory(
    tmp_path,
    entrypoint_name,
    modules,
):
    project_root = Path(__file__).resolve().parent.parent
    entrypoint = project_root / "frontend" / entrypoint_name
    probe = """
import ast
import importlib
import sys
from pathlib import Path

entrypoint = Path(sys.argv[1]).resolve()
project_root = entrypoint.parents[1]
frontend_dir = entrypoint.parent
retained_paths = []
for path in sys.path:
    resolved = Path(path or Path.cwd()).resolve()
    if resolved not in {project_root, frontend_dir}:
        retained_paths.append(path)
sys.path[:] = [str(frontend_dir), *retained_paths]

tree = ast.parse(entrypoint.read_text(encoding="utf-8"))
bootstrap = []
for statement in tree.body:
    if isinstance(statement, ast.Import) and any(
        alias.name == "streamlit" for alias in statement.names
    ):
        break
    bootstrap.append(statement)
namespace = {"__file__": str(entrypoint)}
exec(
    compile(ast.Module(body=bootstrap, type_ignores=[]), str(entrypoint), "exec"),
    namespace,
)

for module_name in sys.argv[2:]:
    importlib.import_module(module_name)
"""
    subprocess.run(
        [
            sys.executable,
            "-c",
            probe,
            str(entrypoint),
            *modules,
        ],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
    )
