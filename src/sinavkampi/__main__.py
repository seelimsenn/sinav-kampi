"""Command line entry point: `uv run sinav-kampi`."""

import argparse
import socket
import sqlite3
import sys
import threading
import webbrowser
from pathlib import Path

import uvicorn

from sinavkampi.config import load_settings
from sinavkampi.server import create_app


class DataFolderInUse(Exception):
    pass


def hold_data_folder(folder: Path) -> sqlite3.Connection:
    """Keep other servers away from this data until the connection closes.

    An SQLite lock works on every system and disappears with the process, even after a crash.
    """
    folder.mkdir(parents=True, exist_ok=True)
    lock = sqlite3.connect(folder / "server.lock", timeout=0, isolation_level=None)
    try:
        lock.execute("BEGIN EXCLUSIVE")
    except sqlite3.OperationalError as error:
        lock.close()
        raise DataFolderInUse from error
    return lock


def main() -> None:
    parser = argparse.ArgumentParser(prog="sinav-kampi", description=__doc__)
    parser.add_argument("--port", type=int, help="port on 127.0.0.1 (default 8765)")
    parser.add_argument("--no-browser", action="store_true", help="do not open a browser tab")
    args = parser.parse_args()
    try:
        settings = load_settings()
    except ValueError as error:
        sys.exit(str(error))
    try:
        lock = hold_data_folder(settings.data_dir)
    except DataFolderInUse:
        sys.exit(
            f"Sınav kampı bu veri klasörüyle zaten çalışıyor: {settings.data_dir.resolve()}\n"
            "Açık olan sekmeyi kullanın ya da önce çalışan uygulamayı Ctrl+C ile kapatın."
        )
    port = args.port or settings.port
    with socket.socket() as probe:
        if probe.connect_ex(("127.0.0.1", port)) == 0:
            sys.exit(f"{port} numaralı port dolu. Deneyin: uv run sinav-kampi --port {port + 1}")
    address = f"http://127.0.0.1:{port}"
    print(f"Sınav kampı: {address}  (Ctrl+C ile kapanır)", flush=True)
    if not args.no_browser:
        threading.Timer(1.0, webbrowser.open, [address]).start()
    uvicorn.run(create_app(settings), host="127.0.0.1", port=port, log_level="warning")
    lock.close()


if __name__ == "__main__":
    main()
