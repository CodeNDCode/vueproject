#!/usr/bin/env python3
"""
Robust launcher for local services:
 - auto-discovers your project root (searches upward for known folders)
 - uses .venv Python if present
 - validates required service folders exist
 - launches: embed_service (uvicorn:8001), index_service (uvicorn:8002), backend (python:5000)
"""

import os
import sys
import subprocess
import time
import signal

# ---------- Config ----------
# Folder-based service structure
EXPECTED_MARKERS = ["embed_service", "index_service", "backend"]

SERVICES = [
    {
        "name": "Embed Service",
        # run embed_service/embed_service.py -> uvicorn embed_service.embed_service:app
        "cmd": ["uvicorn", "embed_service.embed_service:app", "--port", "8001", "--reload"],
        "port": 8001
    },
    {
        "name": "Index Service",
        "cmd": ["uvicorn", "index_service.index_service:app", "--port", "8002", "--reload"],
        "port": 8002
    },
    {
        "name": "Backend API",
        # run backend/app.py with python
        "cmd": ["python", "backend/app.py"],
        "port": 5000
    }
]

# ---------- Helpers ----------
def find_project_root(start_path=None):
    """
    Walk up directories from start_path (or this script's dir) looking for project markers.
    Returns the directory path if found, otherwise None.
    """
    if start_path is None:
        start_path = os.path.abspath(os.path.dirname(__file__))

    cur = start_path
    while True:
        # If any of the expected marker folders exist in this directory, accept it as project root.
        for m in EXPECTED_MARKERS:
            if os.path.exists(os.path.join(cur, m)):
                return cur
        parent = os.path.dirname(cur)
        if parent == cur:
            return None
        cur = parent

def pick_python_executable(project_root):
    """
    Prefer project .venv Python (Windows: .venv\\Scripts\\python.exe),
    otherwise fall back to sys.executable.
    """
    venv_py_win = os.path.join(project_root, ".venv", "Scripts", "python.exe")
    venv_py_unix = os.path.join(project_root, ".venv", "bin", "python")
    if os.path.exists(venv_py_win):
        return venv_py_win
    if os.path.exists(venv_py_unix):
        return venv_py_unix
    return sys.executable

def ensure_dirs_exist(project_root):
    missing = []
    # Expect embed_service, index_service, backend directories
    for d in EXPECTED_MARKERS:
        if not os.path.exists(os.path.join(project_root, d)):
            missing.append(d)
    return missing

# ---------- Main ----------
def main():
    print("Launcher starting...")

    # find project root
    project_root = find_project_root()
    if project_root is None:
        print("⚠️  Could not auto-detect project root.")
        print("Please set PROJECT_ROOT variable at top of this file or run the script from a subfolder of your project.")
        project_root = input("Enter full path to project root (or press Enter to abort): ").strip()
        if not project_root:
            print("Aborting.")
            return
        if not os.path.exists(project_root):
            print("Path does not exist. Aborting.")
            return

    print(f"Project root detected: {project_root}")

    # use .venv python if available
    python_exec = pick_python_executable(project_root)
    print(f"Using Python executable: {python_exec}")

    # validate existence of key folders/files
    missing = ensure_dirs_exist(project_root)
    if missing:
        print("⚠️  Missing expected folders:")
        for m in missing:
            print("   -", m)
        print("Fix the missing folders and run again. Aborting.")
        return

    # change cwd to project root for reliable imports and relative paths
    os.chdir(project_root)
    print("Changed working directory to project root.")

    processes = []
    try:
        for svc in SERVICES:
            name = svc["name"]
            cmd = svc["cmd"].copy()

            # If command begins with "uvicorn" or "python" we replace with proper python exec where needed
            if cmd[0] == "uvicorn":
                # run uvicorn as a module with the python of the project venv
                cmd = [python_exec, "-m", "uvicorn"] + cmd[1:]
            elif cmd[0] == "python":
                # use chosen python executable
                # replace literal "python" with python_exec
                cmd[0] = python_exec

            print(f"▶ Starting {name} with command: {' '.join(cmd)}")
            # Start process, inherit console output so you can see uvicorn logs
            p = subprocess.Popen(cmd, cwd=project_root)
            processes.append((name, p))
            time.sleep(1.5)

        print("\n✅ All services launched. Press Ctrl+C in this window to stop everything.")
        # monitor processes (simple loop)
        while True:
            alive = [ (n,p) for (n,p) in processes if p.poll() is None ]
            if not alive:
                print("All processes exited.")
                break
            time.sleep(1)

    except KeyboardInterrupt:
        print("\n🛑 Keyboard interrupt received — terminating services...")
    finally:
        for name, p in processes:
            if p.poll() is None:
                try:
                    print(f"Stopping {name} (pid={p.pid})...")
                    p.terminate()
                except Exception as e:
                    print(f"Error stopping {name}: {e}")
        print("Done. Goodbye.")

if __name__ == "__main__":
    main()
