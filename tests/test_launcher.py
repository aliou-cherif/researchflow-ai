"""Exercise the instructions a Windows reviewer sees before the server can start."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(os.name != "nt", reason="The double-click entry point uses Windows cmd.exe.")
@pytest.mark.parametrize("empty_venv", [False, True], ids=["missing-environment", "missing-dependencies"])
def test_launcher_explains_setup_from_another_directory(tmp_path, empty_venv):
    checkout = tmp_path / "Research workspace & notes"
    (checkout / "scripts").mkdir(parents=True)
    for name in ("launch.bat", "streamlit_app.py", "scripts/launch_workspace.py"):
        shutil.copyfile(ROOT / name, checkout / name)
    if empty_venv:
        subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(checkout / ".venv")],
                       check=True, timeout=40)

    result = subprocess.run(f'cmd.exe /d /s /c ""{checkout / "launch.bat"}""', cwd=tmp_path,
                            input="\n", capture_output=True, text=True, timeout=30)

    assert result.returncode == 3
    assert "pip install -r requirements.txt" in result.stdout
    expected = "load its application dependencies" if empty_venv else "py -3.13 -m venv .venv"
    assert expected in result.stdout
    assert not (checkout / ".runtime").exists()
