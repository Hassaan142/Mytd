import os.path

import subprocess
import setup_python


setup_python.main()
venv_python_path = setup_python.find_venv_python_executable()
tests_dir = os.path.join(setup_python.asset_base_dir, "tests")

subprocess.check_call(
    [venv_python_path, "-m", "unittest", "discover"],
    cwd=tests_dir,
)
