"""Start the Epidemic Model Studio on this computer.

    python start.py                 (Windows: double-click start.bat; Mac/Linux: ./start.sh)

First run: makes a private Python environment in the folder .venv and installs the libraries (needs internet, a few minutes).
Later runs start in seconds. The page opens in your browser at http://127.0.0.1:8000. Nothing is sent anywhere: the analysis runs on this computer.
"""
import argparse
import hashlib
import os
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


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", "-port", type=int, default=8000)
    ap.add_argument("--no-browser", action="store_true", help="do not open the page automatically")
    ap.add_argument("--share", action="store_true", help="also let phones and other computers on the same Wi-Fi open the tool (trusted networks only)")
    ap.add_argument("--setup-only", action="store_true", help="install the libraries and stop")
    a = ap.parse_args(argv)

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
    proc = subprocess.Popen([py, "-m", "epimodelstudio_api", "--host", "0.0.0.0" if a.share else "127.0.0.1", "--port", str(port)], cwd=ROOT)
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
