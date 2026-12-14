"""Start the Epidemic Model Studio on this computer.

    python start.py                 (Windows: double-click start.bat; Mac/Linux: ./start.sh)

First run: makes a private Python environment in the folder .venv and installs the libraries (needs internet, a few minutes).
Later runs start in seconds. The page opens in your browser at http://127.0.0.1:8000. Nothing is sent anywhere: the analysis runs on this computer.
"""
import argparse
import hashlib
import os
import platform
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.request
import venv
import webbrowser

ROOT = os.path.dirname(os.path.abspath(__file__))
MIN_PYTHON = (3, 11)
REQUIREMENTS = ("requirements.txt", "requirements-api.txt")


def python_ok(version=None):
    return tuple(version or sys.version_info[:2]) >= MIN_PYTHON


def venv_python(root=ROOT):
    sub = ("Scripts", "python.exe") if os.name == "nt" else ("bin", "python")
    return os.path.join(root, ".venv", *sub)


def requirements_hash(root=ROOT):
    h = hashlib.sha256()
    for name in REQUIREMENTS:
        with open(os.path.join(root, name), "rb") as f:
            h.update(f.read())
    return h.hexdigest()


def port_is_free(port, host="127.0.0.1"):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind((host, port))
            return True
        except OSError:
            return False


def pick_port(preferred, tries=20):
    """The preferred port if it is free, otherwise the next free one (None when none is free)."""
    for p in range(preferred, preferred + tries):
        if port_is_free(p):
            return p
    return None


def ensure_environment(root=ROOT, say=print):
    """Create .venv and install the libraries, once (again only when the requirements files change)."""
    py = venv_python(root)
    marker = os.path.join(root, ".venv", ".epimodelstudio_installed")
    want = requirements_hash(root)
    have = open(marker).read().strip() if os.path.exists(marker) else ""
    if os.path.exists(py) and have == want:
        return py
    if not os.path.exists(py):
        say("Setting up a private Python environment (first run only)...")
        venv.EnvBuilder(with_pip=True).create(os.path.join(root, ".venv"))
    say("Installing the libraries. This needs internet and takes a few minutes the first time...")
    cmd = [py, "-m", "pip", "install", "--disable-pip-version-check"]
    for name in REQUIREMENTS:
        cmd += ["-r", os.path.join(root, name)]
    if subprocess.run(cmd).returncode != 0:
        raise SystemExit("The libraries could not be installed. Check your internet connection and run this again.")
    with open(marker, "w") as f:
        f.write(want)
    return py


def wait_until_up(port, proc, timeout=90):
    url = f"http://127.0.0.1:{port}/api/health"
    end = time.time() + timeout
    while time.time() < end:
        if proc.poll() is not None:
            return False
        try:
            with urllib.request.urlopen(url, timeout=2):
                return True
        except Exception:
            time.sleep(0.5)
    return False


def lan_address():
    """The address of this computer on the local network, or None."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))          # no data is sent; this only picks the network card
            ip = s.getsockname()[0]
        return None if ip.startswith("127.") else ip
    except OSError:
        return None


def child_env(share=False, environ=None):
    """The settings the server is started with. On a student's own laptop the hourly cap on new analyses (30 for a public server) is raised,
    because changing parameters over and over is the normal way to use the program; a value the user has set is kept."""
    env = dict(os.environ if environ is None else environ)
    env.setdefault("EPIMODELSTUDIO_JOBS_PER_IP_PER_HOUR", "200" if share else "1000")
    return env


MIN_FREE_GB = 1.0


def check_python(version=None):
    v = tuple(version or sys.version_info[:2])
    ok = python_ok(v)
    return ok, f"Python {v[0]}.{v[1]}" + ("" if ok else f" is too old; version {MIN_PYTHON[0]}.{MIN_PYTHON[1]} or newer is needed")


def check_disk(path, minimum_gb=MIN_FREE_GB):
    free = shutil.disk_usage(path).free / 1e9
    ok = free >= minimum_gb
    return ok, f"{free:.1f} GB free on the disk" + ("" if ok else f" (at least {minimum_gb:g} GB is needed)")


def check_folder(path):
    """Warnings about where the folder is kept: synchronised folders and temporary folders cause trouble for the private environment."""
    low = path.lower().replace("\\", "/")
    notes = []
    if "onedrive" in low or "dropbox" in low or "google drive" in low or "icloud" in low:
        notes.append("the folder is inside a synchronised folder (OneDrive, Dropbox, Google Drive or iCloud); move it to a plain folder such as C:/epimodelstudio or your home folder")
    if "/temp/" in low or "/tmp/" in low or "/downloads/" in low or ".zip" in low:
        notes.append("the folder looks like a temporary or download location, or the zip file was not unzipped; unzip it to a permanent folder first")
    if len(path) > 120:
        notes.append("the folder path is very long; move the folder closer to the top of the disk")
    return (not notes), (notes or ["the folder location is fine"])


def check_internet(url="https://pypi.org/simple/", timeout=8):
    try:
        with urllib.request.urlopen(url, timeout=timeout):
            return True, "the internet is reachable (pypi.org)"
    except Exception as e:
        return False, f"pypi.org cannot be reached ({type(e).__name__}); the libraries cannot be installed until it can"


def check_analysis(py, limit_s=240):
    """Run one small analysis through the same path the program uses, in a temporary folder. Returns (ok, text, seconds)."""
    import tempfile
    t0 = time.time()
    with tempfile.TemporaryDirectory() as d:
        model, out = os.path.join(d, "m.json"), os.path.join(d, "out")
        env = dict(os.environ, PYTHONPATH=ROOT, PYTHONIOENCODING="utf-8", MPLBACKEND="Agg")
        try:
            a = subprocess.run([py, "-m", "epimodelstudio", "template", "sir_closed", model], cwd=ROOT, env=env, capture_output=True, text=True, timeout=limit_s)
            b = subprocess.run([py, "-m", "epimodelstudio", "run", model, out], cwd=ROOT, env=env, capture_output=True, text=True, timeout=limit_s)
        except subprocess.TimeoutExpired:
            return False, f"the test analysis did not finish within {limit_s} seconds", time.time() - t0
        ok = a.returncode == 0 and b.returncode == 0 and os.path.exists(os.path.join(out, "results.json"))
        secs = time.time() - t0
        if not ok:
            return False, "the test analysis failed: " + (b.stderr or b.stdout or a.stderr or a.stdout).strip()[-300:], secs
    return True, f"a test analysis ran in {secs:.0f} seconds", secs


def run_checks(root=ROOT, say=print, install=True, preferred_port=8000):
    """The self-check. Prints each line as it goes, writes self_check.txt and returns True when everything passed."""
    lines, bad = [], []

    def report(ok, text, label=None):
        mark = "OK     " if ok else "PROBLEM"
        for t in (text if isinstance(text, list) else [text]):
            line = f"[{mark}] {t}"
            lines.append(line); say(line)
        if not ok:
            bad.append(text)

    say("Epidemic Model Studio: self-check\n")
    lines.append(time.strftime("Run on %Y-%m-%d %H:%M"))
    lines.append(f"System: {platform.system()} {platform.release()} ({platform.machine()})")
    say(lines[-1]); say("")
    report(*check_python())
    report(*check_disk(root))
    report(*check_folder(root))
    if not os.path.exists(os.path.join(root, "web", "dist", "index.html")):
        report(False, "the built web page (web/dist) is missing; use the full zip file")
    py = venv_python(root)
    marker = os.path.join(root, ".venv", ".epimodelstudio_installed")
    installed = os.path.exists(py) and os.path.exists(marker) and open(marker).read().strip() == requirements_hash(root)
    if not installed:
        report(*check_internet())
        if install and not bad:
            try:
                py = ensure_environment(root, say=say)
                installed = True
            except SystemExit as e:
                report(False, str(e) or "the libraries could not be installed")
    if installed:
        report(True, "the libraries are installed")
        env = dict(os.environ, PYTHONPATH=root, MPLBACKEND="Agg")
        r = subprocess.run([py, "-c", "import numpy, scipy, sympy, matplotlib, fastapi, uvicorn, epimodelstudio as E; print(E.ENGINE_VERSION, len(E.TEMPLATES))"],
                           cwd=root, env=env, capture_output=True, text=True)
        if r.returncode == 0:
            ver, n = r.stdout.split()
            report(True, f"program version {ver}, {n} library models")
            ok, text, secs = check_analysis(py)
            report(ok, text)
        else:
            report(False, "the libraries could not be loaded: " + r.stderr.strip()[-200:])
    port = pick_port(preferred_port)
    if port is None:
        report(False, f"no free port was found from {preferred_port} upwards")
    else:
        report(True, f"port {port} is free" + ("" if port == preferred_port else f" (port {preferred_port} is in use by another program)"))
    say("")
    result = "RESULT: everything is in order." if not bad else f"RESULT: {len(bad)} problem(s) found. Send this window or the file self_check.txt to your helper."
    lines.append(result); say(result)
    try:
        with open(os.path.join(root, "self_check.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        say("The result is also saved in the file self_check.txt in this folder.")
    except OSError:
        pass
    return not bad


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", "-port", type=int, default=8000)
    ap.add_argument("--no-browser", action="store_true", help="do not open the page automatically")
    ap.add_argument("--share", action="store_true", help="also let phones and other computers on the same Wi-Fi open the tool (trusted networks only)")
    ap.add_argument("--check", action="store_true", help="check that this computer can run the program (installs the libraries if needed), then stop")
    ap.add_argument("--setup-only", action="store_true", help="install the libraries and stop")
    a = ap.parse_args(argv)

    if a.check:
        return 0 if run_checks() else 1
    if not python_ok():
        raise SystemExit(f"This program needs Python {MIN_PYTHON[0]}.{MIN_PYTHON[1]} or newer; you have {sys.version_info[0]}.{sys.version_info[1]}. "
                         "Install a newer one from https://www.python.org/downloads/ and run this again.")
    if not os.path.exists(os.path.join(ROOT, "web", "dist", "index.html")):
        raise SystemExit("The built web page (web/dist) is missing from this folder. Use the full zip file you were given, or run `cd web && npm install && npm run build`.")
    py = ensure_environment()
    if a.setup_only:
        print("Setup finished.")
        return 0

    port = pick_port(a.port)
    if port is None:
        raise SystemExit(f"No free port found from {a.port} upwards. Close other programs or use --port.")
    if port != a.port:
        print(f"\nNote: port {a.port} is in use (is another copy still running?), so this copy uses {port}.\n"
              f"Saved projects belong to the address in the browser, so projects saved at port {a.port} will not show here. Close the other copy and start again to see them.\n")
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))     # a normal "stop" request also shuts the server down
    proc = subprocess.Popen([py, "-m", "epimodelstudio_api", "--host", "0.0.0.0" if a.share else "127.0.0.1", "--port", str(port)], cwd=ROOT, env=child_env(a.share))
    try:
        if not wait_until_up(port, proc):
            proc.terminate()
            raise SystemExit("The program did not start. Read the messages above; if you cannot fix it, send them to the person who gave you this program.")
        url = f"http://127.0.0.1:{port}"
        print(f"\nEpidemic Model Studio is running at {url}")
        if a.share:
            ip = lan_address()
            if ip:
                print(f"Sharing is ON. On a phone or computer on the same Wi-Fi, open:  http://{ip}:{port}")
            else:
                print("Sharing is ON, but this computer's network address could not be found. Run `ipconfig` and open http://<that address>:" + str(port))
            print("Anyone on this network can open the tool and see saved projects of this copy while it runs. Use only a network you trust.")
            print("If Windows asks about the firewall, allow Python on PRIVATE networks only.\n")
        print("Keep this window open while you work. To stop: press Ctrl+C or close the window.\n")
        if not a.no_browser:
            webbrowser.open(url)
        proc.wait()
    except KeyboardInterrupt:
        print("\nStopping...")
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
    return 0


if __name__ == "__main__":
    sys.exit(main())
