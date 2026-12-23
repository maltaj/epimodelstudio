import os
from dataclasses import dataclass, field


def _int(name, default):
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@dataclass
class Config:
    """Limits and locations. Every value can be set by an environment variable (EPIMODELSTUDIO_*), so a host can tune them without code changes."""
    data_dir: str = field(default_factory=lambda: os.environ.get("EPIMODELSTUDIO_DATA_DIR", "epimodelstudio_data"))
    max_body_bytes: int = field(default_factory=lambda: _int("EPIMODELSTUDIO_MAX_BODY_BYTES", 262144))      # a model file is a few KB; 256 KB is generous
    max_running: int = field(default_factory=lambda: _int("EPIMODELSTUDIO_MAX_RUNNING", 2))                  # analyses running at the same time
    max_queued: int = field(default_factory=lambda: _int("EPIMODELSTUDIO_MAX_QUEUED", 20))                   # waiting analyses before new ones get HTTP 429
    job_timeout_s: int = field(default_factory=lambda: _int("EPIMODELSTUDIO_JOB_TIMEOUT_S", 900))
    per_ip_per_hour: int = field(default_factory=lambda: _int("EPIMODELSTUDIO_JOBS_PER_IP_PER_HOUR", 30))
    max_compartments: int = field(default_factory=lambda: _int("EPIMODELSTUDIO_MAX_COMPARTMENTS", 25))
    max_flows: int = field(default_factory=lambda: _int("EPIMODELSTUDIO_MAX_FLOWS", 80))
    max_parameters: int = field(default_factory=lambda: _int("EPIMODELSTUDIO_MAX_PARAMETERS", 60))
    max_data_body_bytes: int = field(default_factory=lambda: _int("EPIMODELSTUDIO_MAX_DATA_BODY_BYTES", 3_000_000))     # a data file (up to 2 MB of CSV) or a data record sent for fitting
    max_fits: int = field(default_factory=lambda: _int("EPIMODELSTUDIO_MAX_FITS", 1))                        # fits running or waiting at the same time (a fit can take many minutes)
    max_fit_budget_s: int = field(default_factory=lambda: _int("EPIMODELSTUDIO_MAX_FIT_BUDGET_S", 7200))     # the longest time budget a fit may ask for
    keep_hours: int = field(default_factory=lambda: _int("EPIMODELSTUDIO_KEEP_HOURS", 72))                   # finished runs are deleted after this long
    web_dir: str = field(default_factory=lambda: os.environ.get("EPIMODELSTUDIO_WEB_DIR", os.path.join(_ROOT, "web", "dist")))   # the built web app, served at /
    cors_origins: list = field(default_factory=lambda: [o for o in os.environ.get("EPIMODELSTUDIO_CORS_ORIGINS", "").split(",") if o.strip()])
    trust_proxy: bool = field(default_factory=lambda: os.environ.get("EPIMODELSTUDIO_TRUST_PROXY", "") in ("1", "true", "yes"))   # behind a host's proxy (Cloud Run, Render): use the client address the proxy added
