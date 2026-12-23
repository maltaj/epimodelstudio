"""Analysis jobs. Each job is a child process running `python -m epimodelstudio run`, so it can be killed on a time limit (including the
helper processes the engine itself starts) and a crash or a runaway model cannot take the server down. State lives on disk, one folder per job."""
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

ID_RE = re.compile(r"^[0-9a-f]{32}$")
QUEUED, RUNNING, DONE, FAILED, TIMEOUT = "queued", "running", "done", "failed", "timeout"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))          # the folder that contains the epimodelstudio package

# files a client may download, with their media types. Everything else in a job folder stays private.
PUBLIC_FILES = {
    "report.html": "text/html; charset=utf-8", "report.pdf": "application/pdf", "report.md": "text/markdown; charset=utf-8",
    "report.tex": "application/x-tex", "latex_bundle.zip": "application/zip", "model.json": "application/json",
    "run_record.json": "application/json", "results.json": "application/json",
    "how_to_cite.txt": "text/plain; charset=utf-8", "reproducibility_bundle.zip": "application/zip",
    "fit_record.json": "application/json", "model_before_fit.json": "application/json", "fit.png": "image/png",
    "diagram.png": "image/png", "timeseries.png": "image/png", "phase.png": "image/png", "sweep.png": "image/png",
    "sensitivity.png": "image/png", "bifurcation.png": "image/png",
}


def kill_tree(proc):
    """Stop a child process and everything it started."""
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, timeout=20)
        else:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
    except (ProcessLookupError, PermissionError, OSError, subprocess.SubprocessError):
        pass
    try:
        proc.kill()
    except OSError:
        pass


FIT_GRACE_S = 300                    # seconds a fit may take beyond its time budget to analyse the model at the fitted values and write the report


class Full(Exception):
    pass


class JobStore:
    def __init__(self, cfg):
        self.cfg = cfg
        self.root = os.path.abspath(os.path.join(cfg.data_dir, "jobs"))
        os.makedirs(self.root, exist_ok=True)
        self.lock = threading.Lock()
        self.pool = ThreadPoolExecutor(max_workers=cfg.max_running, thread_name_prefix="analysis")
        self.hits = {}                                   # ip -> list of timestamps (in memory; a restart resets it)
        self.procs = {}                                  # job id -> running Popen
        self.busy = set()                                # job ids a worker thread is occupied with (counts cancelled jobs until their process is really gone)
        self._recover()
        self.purge()

    # ---------------------------------------------------------------- disk
    def dir(self, jid):
        if not ID_RE.match(jid or ""):
            raise KeyError(jid)
        return os.path.join(self.root, jid)

    def _read(self, jid):
        path = os.path.join(self.dir(jid), "job.json")
        for attempt in range(8):                      # on Windows a file being replaced can be briefly unreadable (also by antivirus scanners): try again
            try:
                with open(path, encoding="utf-8") as fh:
                    return json.load(fh)
            except PermissionError:
                time.sleep(0.05 * (attempt + 1))
            except (OSError, ValueError):
                break
        raise KeyError(jid) from None

    def _write(self, jid, rec):
        tmp = os.path.join(self.dir(jid), "job.json.tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(rec, fh)
        final = os.path.join(self.dir(jid), "job.json")
        for attempt in range(20):                     # Windows refuses to replace a file that another request is reading at that moment
            try:
                os.replace(tmp, final)
                return
            except PermissionError:
                if attempt == 19:
                    raise
                time.sleep(0.05 * (attempt + 1))

    def _recover(self):
        """Jobs that were queued or running when the server stopped cannot continue: say so instead of showing them as running forever."""
        for jid in os.listdir(self.root):
            try:
                rec = self._read(jid)
            except KeyError:
                continue
            if rec["status"] in (QUEUED, RUNNING):
                rec.update(status=FAILED, error="The server restarted while this analysis was waiting or running. Please submit it again.", finished=time.time())
                self._write(jid, rec)

    def purge(self):
        cutoff = time.time() - self.cfg.keep_hours * 3600
        for jid in os.listdir(self.root):
            try:
                rec = self._read(jid)
            except KeyError:
                continue
            if rec["status"] in (DONE, FAILED, TIMEOUT) and rec.get("finished", 0) < cutoff:
                shutil.rmtree(self.dir(jid), ignore_errors=True)

    # ---------------------------------------------------------------- submitting
    def _rate_check(self, ip):
        now = time.time()
        lst = [t for t in self.hits.get(ip, []) if now - t < 3600]
        if len(lst) >= self.cfg.per_ip_per_hour:
            self.hits[ip] = lst
            return False
        lst.append(now); self.hits[ip] = lst
        return True

    def find_cached(self, key):
        """A finished job for exactly this model and engine version: the analysis is deterministic, so the result can be reused."""
        for jid in os.listdir(self.root):
            try:
                rec = self._read(jid)
            except KeyError:
                continue
            if rec.get("key") == key and rec["status"] == DONE:
                return jid
        return None

    def submit(self, doc, key, name, model_hash, ip, kind="analysis", budget_s=None):
        """Queue a job. kind 'analysis' (a model document; results are cached by `key`) or 'fit' (a fit job document; never cached, `budget_s` is its time budget)."""
        with self.lock:
            cached = self.find_cached(key) if kind == "analysis" else None
            if cached:
                return cached, True
            active = sum(1 for j in os.listdir(self.root) if self._status(j) in (QUEUED, RUNNING))
            if active >= self.cfg.max_running + self.cfg.max_queued:
                raise Full("The server is busy with other analyses. Please try again in a few minutes.")
            if kind == "fit":
                fits = sum(1 for j in os.listdir(self.root) if self._status(j) in (QUEUED, RUNNING) and (self._read_safe(j) or {}).get("kind") == "fit")
                if fits >= self.cfg.max_fits:
                    raise Full("A fit is already running or waiting. Wait for it to finish, or cancel it first.")
            if not self._rate_check(ip):
                raise Full(f"Limit of {self.cfg.per_ip_per_hour} analyses per hour reached. Please try again later.")
            jid = uuid.uuid4().hex
            os.makedirs(self.dir(jid))
            with open(os.path.join(self.dir(jid), "input.json"), "w", encoding="utf-8") as fh:
                json.dump(doc, fh)
            self._write(jid, dict(id=jid, status=QUEUED, created=time.time(), key=key, name=name, model_hash=model_hash, error=None, kind=kind, budget_s=budget_s))
        self.pool.submit(self._run, jid)
        return jid, False

    def _read_safe(self, jid):
        try:
            return self._read(jid)
        except (KeyError, OSError, ValueError):
            return None

    def _status(self, jid):
        try:
            return self._read(jid)["status"]
        except KeyError:
            return None

    # ---------------------------------------------------------------- running
    def _gone(self, jid):
        """True when nobody wants this job any more (deleted or cancelled): its process must not keep a worker."""
        rec = self._read_safe(jid)
        return rec is None or rec.get("status") == "cancelled"

    def _run(self, jid):
        self.busy.add(jid)
        try:
            self._run_job(jid)
        except Exception as e:                        # never leave a job showing "waiting" or "running" for ever
            try:
                rec = self._read(jid)
                if rec["status"] in (QUEUED, RUNNING):
                    rec.update(status=FAILED, error=f"The analysis could not be started or finished ({type(e).__name__}).", finished=time.time())
                    self._write(jid, rec)
            except Exception:
                pass
        finally:
            self.busy.discard(jid)

    def _run_job(self, jid):
        d = self.dir(jid)
        try:
            rec = self._read(jid)
            if rec["status"] != QUEUED:               # cancelled or deleted while it was waiting
                return
            rec.update(status=RUNNING, started=time.time()); self._write(jid, rec)
        except KeyError:
            return
        out = os.path.join(d, "out")
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONPATH=ROOT + os.pathsep + os.environ.get("PYTHONPATH", ""))
        kw = dict(creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)) if os.name == "nt" else dict(start_new_session=True)
        status, error = FAILED, None
        is_fit = rec.get("kind") == "fit"
        limit = (rec.get("budget_s") or 0) + FIT_GRACE_S if is_fit else self.cfg.job_timeout_s        # a fit gets its own budget plus time to write the report
        what = "The fit" if is_fit else "The analysis"
        try:
            with open(os.path.join(d, "log.txt"), "w", encoding="utf-8") as log:
                proc = subprocess.Popen([sys.executable, "-m", "epimodelstudio", "fit" if is_fit else "run", os.path.join(d, "input.json"), out],
                                        stdout=log, stderr=subprocess.STDOUT, cwd=ROOT, env=env, **kw)
                self.procs[jid] = proc
                deadline = time.time() + limit
                code, cancelled = None, False
                while code is None:                               # short waits, so a cancelled job frees its worker within about a second
                    try:
                        code = proc.wait(timeout=1)
                    except subprocess.TimeoutExpired:
                        if self._gone(jid):
                            kill_tree(proc); proc.wait(); cancelled = True; break
                        if time.time() > deadline:
                            kill_tree(proc); proc.wait()
                            status, error = TIMEOUT, f"{what} did not finish within {int(limit)} seconds and was stopped."
                            break
                if cancelled:
                    return
                if status != TIMEOUT:
                    if code == 0 and os.path.exists(os.path.join(out, "results.json")):
                        status = DONE
                    else:
                        error = self._failure_text(out, code, what)
        except Exception as e:                                    # could not even start the child
            error = f"The analysis could not be started ({type(e).__name__})."
        finally:
            self.procs.pop(jid, None)
        try:
            rec = self._read(jid)
            if rec["status"] == "cancelled":
                return
            rec.update(status=status, error=error, finished=time.time())
            self._write(jid, rec)
        except (KeyError, OSError):                   # the job folder was deleted while it ran
            return

    @staticmethod
    def _failure_text(out, code, what):
        """The reason a fit gave (it writes fit_error.json for a problem with the job or the data), else a general sentence."""
        try:
            with open(os.path.join(out, "fit_error.json"), encoding="utf-8") as fh:
                msg = json.load(fh).get("error")
            if isinstance(msg, str) and msg.strip():
                return msg.strip()[:1000]
        except (OSError, ValueError):
            pass
        return f"{what} stopped with an error." if code else f"{what} finished without producing results."

    # ---------------------------------------------------------------- reading
    def get(self, jid):
        rec = self._read(jid)
        pub = {k: rec.get(k) for k in ("id", "status", "name", "model_hash", "error", "created", "started", "finished")}
        pub["kind"] = rec.get("kind", "analysis")
        if pub["kind"] == "fit":
            pub["budget_s"] = rec.get("budget_s")
            if rec["status"] == RUNNING:
                try:
                    with open(os.path.join(self.dir(jid), "out", "progress.json"), encoding="utf-8") as fh:
                        pub["progress"] = json.load(fh)
                except (OSError, ValueError):
                    pub["progress"] = None
        if rec["status"] == QUEUED:                                 # tell the person what they are waiting behind
            others = [self._read_safe(j) for j in os.listdir(self.root) if j != jid]
            others = [o for o in others if o and o["status"] in (QUEUED, RUNNING)]
            pub["queue"] = dict(running=max(sum(o["status"] == RUNNING for o in others), len(self.busy)),
                                ahead=sum(o["status"] == QUEUED and o.get("created", 0) < rec.get("created", 0) for o in others),
                                slots=self.cfg.max_running)
        if rec["status"] == DONE:
            try:
                with open(os.path.join(self.dir(jid), "out", "results.json"), encoding="utf-8") as fh:
                    pub["results"] = json.load(fh)
                pub["files"] = [f for f in PUBLIC_FILES if os.path.exists(os.path.join(self.dir(jid), "out", f))]
            except (OSError, ValueError):
                pub.update(status=FAILED, error="The results file could not be read.")
        return pub

    def file_path(self, jid, name):
        if name not in PUBLIC_FILES:
            raise KeyError(name)
        p = os.path.join(self.dir(jid), "out", name)
        if not os.path.isfile(p):
            raise KeyError(name)
        return p

    def delete(self, jid):
        rec = self._read(jid)
        proc = self.procs.get(jid)
        if rec["status"] in (QUEUED, RUNNING):
            rec["status"] = "cancelled"; self._write(jid, rec)
            if proc is not None:
                kill_tree(proc)
        shutil.rmtree(self.dir(jid), ignore_errors=True)

    def shutdown(self):
        for p in list(self.procs.values()):
            kill_tree(p)
        self.pool.shutdown(wait=False, cancel_futures=True)
