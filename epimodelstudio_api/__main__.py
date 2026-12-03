"""python -m epimodelstudio_api [--host 127.0.0.1] [--port 8000]   (settings through EPIMODELSTUDIO_* environment variables, see config.py)"""
import argparse
import os
import uvicorn
from .app import create_app


def synced_folder_warning(path):
    """Analyses start a fresh Python process that loads thousands of small files; in a cloud-synced folder (OneDrive, Dropbox, ...) that is very slow."""
    low = os.path.abspath(path).lower()
    for tag in ("onedrive", "dropbox", "google drive", "icloud"):
        if tag in low:
            return (f"Warning: this folder looks like a cloud-synced folder ({tag}). Analyses can be very slow here. "
                    "Copy the program to a local folder such as C:\\epimodelstudio and run it from there.")
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--host", "-host", default="127.0.0.1")
    ap.add_argument("--port", "-port", type=int, default=8000)    # the one-dash spellings are accepted because they are a common typing slip
    a = ap.parse_args()
    w = synced_folder_warning(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    if w: print(w, flush=True)
    uvicorn.run(create_app(), host=a.host, port=a.port)


if __name__ == "__main__":
    main()
