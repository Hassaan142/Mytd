import os
import platform
import subprocess
import sys
from pathlib import Path

# Check if venv already exists
asset_base_dir = Path(__file__).absolute().parent.parent
requirements_path = os.path.join(asset_base_dir, "requirements-dev.txt")
new_venv_path = os.path.join(asset_base_dir, ".venv")

possible_venv_relative_paths = [".venv", "_argos_permanent"]


def find_venv_python_executable():
    venv_python_path = None
    for dir_path in os.listdir(asset_base_dir):
        if dir_path in possible_venv_relative_paths:
            # Does it have python? Just a redundant check
            possible_path = os.path.join(
                asset_base_dir, dir_path, "Scripts", "python.exe"
            )
            if platform.system().lower() == "windows" and os.path.exists(possible_path):
                venv_python_path = possible_path
            else:
                venv_python_path = os.path.join(
                    asset_base_dir, dir_path, "bin", "python"
                )
            print(f"Using python at {venv_python_path}")
    return venv_python_path


def main():
    _venv_python_path = find_venv_python_executable()
    if not _venv_python_path:
        print(f"Creating new venv in {asset_base_dir}")
        subprocess.check_call([sys.executable, "-m", "venv", new_venv_path])
        _venv_python_path = find_venv_python_executable()

    if not _venv_python_path:
        raise RuntimeError("Could not find python venv executable anywhere.")

    print("Installing requirements")
    subprocess.check_call([_venv_python_path, "-m", "pip", "install", "wheel"])
    subprocess.check_call(
        [_venv_python_path, "-m", "pip", "install", "-r", requirements_path]
    )


if __name__ == "__main__":
    main()
