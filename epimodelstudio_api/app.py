import hashlib
from contextlib import asynccontextmanager
import json
import os
import tempfile
import threading
import time

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

import epimodelstudio as E
from epimodelstudio import fit_data as FD, fit_job as FJ, repro, units as U
from epimodelstudio.diagram import draw
from epimodelstudio.settings import ENGINE_VERSION
from epimodelstudio.validate import ModelError

from .config import Config
from .jobs import PUBLIC_FILES, ID_RE, JobStore, Full

_DRAW_LOCK = threading.Lock()          # matplotlib's pyplot interface is not thread-safe

# The report pages contain text the user typed (model name, labels, sources). They are served in a sandbox without access to this site's origin,
# so even a page that somehow contained a script could not read anything from the application.
def client_ip(request, cfg):
    """The address used for the per-IP limit. Behind a hosting proxy every request seems to come from the proxy, so with EPIMODELSTUDIO_TRUST_PROXY the LAST entry of
    X-Forwarded-For is used: the proxy appends the real client address there, while anything a visitor writes into the header comes earlier."""
    if cfg.trust_proxy:
        last = (request.headers.get("x-forwarded-for") or "").split(",")[-1].strip()
        if last:
            return last
    return request.client.host if request.client else "unknown"


REPORT_CSP = ("sandbox allow-scripts; default-src 'none'; script-src 'unsafe-inline' https://cdn.jsdelivr.net; "
              "style-src 'unsafe-inline'; img-src data:; font-src https://cdn.jsdelivr.net; connect-src https://cdn.jsdelivr.net")


# the web app itself: only its own scripts and styles, no framing by other sites, nothing sent anywhere else
APP_CSP = ("default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-src 'self'; frame-ancestors 'self'; "
           "base-uri 'none'; form-action 'self'; object-src 'none'")


def err(status, message, **extra):
    return JSONResponse(status_code=status, content=dict(error=message, **extra))


async def read_json(request, limit):
    """Read a JSON request body with a hard size limit (also when the client does not declare its length)."""
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > limit:
        raise HTTPException(413, f"The request is larger than the {limit} byte limit.")
    chunks, size = [], 0
    async for part in request.stream():
        size += len(part)
        if size > limit:
            raise HTTPException(413, f"The request is larger than the {limit} byte limit.")
        chunks.append(part)
    try:
        return json.loads(b"".join(chunks).decode("utf-8"))
    except (ValueError, UnicodeDecodeError, RecursionError):
        raise HTTPException(400, "The request body is not valid JSON.") from None


def build_model(doc, cfg):
    """Validate a model document and return the Model. Every failure becomes HTTP 422 with a message the researcher can act on."""
    if isinstance(doc, dict) and "schema" not in doc and "compartments" in doc:      # a bare model section is accepted too
        doc = {"schema": "epimodel-model/2", "model": doc}
    try:
        m = repro.model_from_doc(doc)
    except ModelError as e:
        raise HTTPException(422, str(e)) from None
    except Exception as e:                       # anything unexpected from a malformed document is still the client's problem, not a server error
        raise HTTPException(422, f"The model could not be read ({type(e).__name__}). Check its structure against a template.") from None
    for what, n, lim in (("compartments", len(m.compartments), cfg.max_compartments), ("flows", len(m.flows), cfg.max_flows),
                         ("parameters", len(m.parameters), cfg.max_parameters)):
        if n > lim:
            raise HTTPException(422, f"This server accepts at most {lim} {what}; the model has {n}.")
    return m


def _csv_of(body):
    if not isinstance(body, dict) or not isinstance(body.get("csv"), str):
        raise HTTPException(422, "Send the file's text in 'csv'.")
    return body["csv"]


def model_summary(m):
    rows = U.param_rows(m) if U.has_unit_info(m) else [dict(name=k, label="", value=float(v), unit="", entered="", range="", source="") for k, v in m.parameters.items()]
    return dict(name=m.name, hash=m.hash, compartments=list(m.compartments), infected=list(m.infected), time_unit=m.time_unit,
                population_unit=m.pop_unit, parameters=rows, flows=len(m.flows), warnings=list(m.warnings),
                observations=list(getattr(m, "observations", None) or []))


def create_app(cfg=None):
    cfg = cfg or Config()
    store = JobStore(cfg)

    @asynccontextmanager
    async def lifespan(app):
        yield
        store.shutdown()                              # stop running analyses when the server stops

    app = FastAPI(title="Epidemic model studio API", version=ENGINE_VERSION, docs_url="/api/docs", redoc_url=None, openapi_url="/api/openapi.json",
                  lifespan=lifespan)
    app.state.cfg, app.state.store = cfg, store
    if cfg.cors_origins:
        app.add_middleware(CORSMiddleware, allow_origins=cfg.cors_origins, allow_methods=["GET", "POST", "DELETE"], allow_headers=["Content-Type"])

    @app.middleware("http")
    async def headers(request, call_next):
        resp = await call_next(request)
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("Referrer-Policy", "no-referrer")
        if not request.url.path.startswith(("/api/docs", "/api/openapi")):      # the interactive docs page loads its viewer from a CDN
            resp.headers.setdefault("Content-Security-Policy", APP_CSP)          # report pages set their own, stricter policy first
        return resp

    @app.exception_handler(HTTPException)
    async def http_error(request, exc):
        return err(exc.status_code, str(exc.detail))

    @app.exception_handler(Exception)
    async def unexpected(request, exc):               # never show a traceback to the client
        return err(500, "Something went wrong on the server.")

    # ------------------------------------------------------------------ information
    @app.get("/api/health")
    def health():
        running = max(sum(1 for j in os.listdir(store.root) if store._status(j) == "running"), len(store.busy))
        return dict(status="ok", engine_version=ENGINE_VERSION, schema=E.repro.ST.SCHEMA, running=running)

    _templates = {}

    def template_models():
        if not _templates:
            for name, make in E.TEMPLATES.items():
                _templates[name] = make()
        return _templates

    @app.get("/api/templates")
    def templates():
        from epimodelstudio import evidence as EV, categories as C
        order = [c["id"] for c in C.categories()]
        rows = [dict(name=n, title=m.name, compartments=list(m.compartments), infected=list(m.infected), parameters=len(m.parameters),
                     population_unit=m.pop_unit, evidence=EV.record(n), **C.info(n)) for n, m in template_models().items()]
        rows.sort(key=lambda r: (order.index(r["category"]), (r["family_of"] or r["name"]), r["family_of"] is not None, r["name"]))   # originals first, their variants right after
        return rows

    @app.get("/api/categories")
    def template_categories():
        from epimodelstudio import categories as C
        return C.categories()

    @app.get("/api/glossary")
    def glossary():
        from epimodelstudio import glossary as G
        return G.entries()

    @app.get("/api/advisor")
    def advisor_questions():
        from epimodelstudio import advisor as A
        return A.questions()

    @app.post("/api/advisor/recommend")
    async def advisor_recommend(request: Request):
        from epimodelstudio import advisor as A
        body = await read_json(request, cfg.max_body_bytes)
        try:
            return A.recommend(body.get("answers", {}) if isinstance(body, dict) else None)
        except ValueError as e:
            raise HTTPException(422, str(e)) from None

    @app.get("/api/templates/{name}")
    def template(name: str):
        m = template_models().get(name)
        if m is None:
            raise HTTPException(404, "No such template.")
        return repro.model_to_doc(m)

    # ------------------------------------------------------------------ models (nothing is stored)
    @app.post("/api/models/validate")
    async def validate(request: Request):
        m = build_model(await read_json(request, cfg.max_body_bytes), cfg)
        return dict(ok=True, summary=model_summary(m), document=repro.model_to_doc(m))

    @app.post("/api/models/diagram")
    async def diagram(request: Request, format: str = "png"):
        if format not in ("png", "svg"):
            return err(400, "The diagram format must be png or svg.")
        m = build_model(await read_json(request, cfg.max_body_bytes), cfg)
        fd, path = tempfile.mkstemp(suffix="." + format)
        os.close(fd)
        try:
            with _DRAW_LOCK:
                draw(m, path)
            with open(path, "rb") as fh:
                data = fh.read()
        finally:
            try: os.remove(path)
            except OSError: pass
        if format == "svg":
            return Response(content=data, media_type="image/svg+xml", headers={"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox"})
        return Response(content=data, media_type="image/png")

    # ------------------------------------------------------------------ data and fits
    @app.post("/api/data/inspect")
    async def data_inspect(request: Request):
        body = await read_json(request, cfg.max_data_body_bytes)
        try:
            return FD.inspect_csv(_csv_of(body))
        except FD.DataError as e:
            raise HTTPException(422, str(e)) from None

    @app.post("/api/data/read")
    async def data_read(request: Request):
        body = await read_json(request, cfg.max_data_body_bytes)
        try:
            ds = FD.load_csv(_csv_of(body), body.get("mapping"), body.get("numeric_time_unit"))
        except FD.DataError as e:
            raise HTTPException(422, str(e)) from None
        try:
            suggested = ds.suggest_time_unit()
        except FD.DataError:
            suggested = None
        return dict(data=ds.to_dict(), summary=ds.summary(), notes=list(ds.notes), suggested_time_unit=suggested)

    @app.post("/api/fits/preview")
    async def fit_preview(request: Request):
        body = await read_json(request, cfg.max_data_body_bytes)
        if isinstance(body, dict) and "model" in body:
            build_model(body["model"], cfg)                 # the same size limits as for an analysis
        try:
            return FJ.preview(body, cfg.max_fit_budget_s)
        except FJ.JobError as e:
            raise HTTPException(422, str(e)) from None

    @app.post("/api/fits")
    async def fit_submit(request: Request):
        body = await read_json(request, cfg.max_data_body_bytes)
        if not isinstance(body, dict) or "model" not in body:
            raise HTTPException(422, "A fit needs a model, the data and a fit specification.")
        m = build_model(body["model"], cfg)
        if True:
            body = dict(body, model=repro.model_to_doc(m))     # what is fitted is the validated, normalised model, never the raw request
        try:
            FJ.parse_job(body, cfg.max_fit_budget_s)
            budget = FJ.clean_options(body.get("options"), cfg.max_fit_budget_s)["time_budget_s"]
        except FJ.JobError as e:
            raise HTTPException(422, str(e)) from None
        try:
            jid, _ = store.submit(body, None, m.name, m.hash, client_ip(request, cfg), kind="fit", budget_s=budget)
        except Full as e:
            return err(429, str(e))
        return JSONResponse(status_code=202, content=dict(id=jid, status="queued", budget_s=budget, hash=m.hash))

    @app.post("/api/fits/restore")
    async def fit_restore(request: Request):
        """Rebuild the figure, report and downloads of a fit from its saved record, without fitting again (the record is checked on the server)."""
        body = await read_json(request, cfg.max_data_body_bytes)
        if not isinstance(body, dict) or "model" not in body or not isinstance(body.get("record"), dict):
            raise HTTPException(422, "Rebuilding a fit needs the model and the saved fit record.")
        m = build_model(body["model"], cfg)
        doc = dict(model=repro.model_to_doc(m), restore=body["record"])
        try:
            jid, _ = store.submit(doc, None, m.name, m.hash, client_ip(request, cfg), kind="fit", budget_s=600.0)
        except Full as e:
            return err(429, str(e))
        return JSONResponse(status_code=202, content=dict(id=jid, status="queued", budget_s=600.0, hash=m.hash))

    def _fit(jid):
        pub = _job(jid)
        if pub.get("kind") != "fit":
            raise HTTPException(404, "No such fit.")
        return pub

    @app.get("/api/fits/{jid}")
    def fit_status(jid: str):
        return _fit(jid)

    @app.api_route("/api/fits/{jid}/files/{name}", methods=["GET", "HEAD"])
    def fit_file(jid: str, name: str):
        _fit(jid)
        return analysis_file(jid, name)

    @app.delete("/api/fits/{jid}")
    def fit_delete(jid: str):
        _fit(jid)
        store.delete(jid)
        return dict(deleted=True)

    # ------------------------------------------------------------------ analyses
    @app.post("/api/analyses")
    async def submit(request: Request):
        m = build_model(await read_json(request, cfg.max_body_bytes), cfg)
        doc = repro.model_to_doc(m)                   # what is analysed is the validated, normalised model, never the raw request
        key = hashlib.sha256((repro._canonical(doc["model"]) + "|" + ENGINE_VERSION + "|r" + str(E.settings.REPORT_REVISION)).encode()).hexdigest()
        ip = client_ip(request, cfg)
        try:
            jid, cached = store.submit(doc, key, m.name, m.hash, ip)
        except Full as e:
            return err(429, str(e))
        return JSONResponse(status_code=200 if cached else 202, content=dict(id=jid, status="done" if cached else "queued", cached=cached, hash=m.hash))

    def _job(jid):
        if not ID_RE.match(jid):
            raise HTTPException(404, "No such analysis.")
        try:
            return store.get(jid)
        except KeyError:
            raise HTTPException(404, "No such analysis (it may have expired).") from None

    @app.get("/api/analyses/{jid}")
    def analysis(jid: str):
        return _job(jid)

    @app.api_route("/api/analyses/{jid}/files/{name}", methods=["GET", "HEAD"])
    def analysis_file(jid: str, name: str):
        _job(jid)
        try:
            path = store.file_path(jid, name)
        except KeyError:
            raise HTTPException(404, "No such file.") from None
        resp = FileResponse(path, media_type=PUBLIC_FILES[name])
        if name == "report.html":
            resp.headers["Content-Security-Policy"] = REPORT_CSP
        elif name.endswith(".md") or name.endswith(".txt") or name.endswith(".tex") or name.endswith(".json"):
            resp.headers["Content-Security-Policy"] = "default-src 'none'; sandbox"
        return resp

    @app.delete("/api/analyses/{jid}")
    def delete(jid: str):
        _job(jid)
        store.delete(jid)
        return dict(deleted=True)

    if cfg.web_dir and os.path.isfile(os.path.join(cfg.web_dir, "index.html")):
        app.mount("/", StaticFiles(directory=cfg.web_dir, html=True), name="web")      # last, so it never shadows an /api route

    return app
