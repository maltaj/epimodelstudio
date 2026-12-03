"""HTTP API for the epidemic model tool (FastAPI). The engine stays in the `epimodelstudio` package; this package only validates input,
runs analyses as isolated child processes with a time limit, and serves the results."""
from .app import create_app
from .config import Config

__all__ = ["create_app", "Config"]
