"""Capture une image PNG par page de l'interface DocuAgent AI (1600x900).

Pré-requis : backend (port 8000) et frontend (port 5173) lancés, Chrome ou Edge installé.
Aucune dépendance à installer : pilote Chrome headless via le protocole DevTools (paquet `websockets`,
déjà présent avec uvicorn[standard]).

Usage (depuis la racine du dépôt) :
    .venv\\Scripts\\python rapport_latex\\scripts\\capture_screens.py --project <id du projet>
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
import shutil
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

import websockets

PAGES = [
    ("01_dashboard", "/"),
    ("02_projets", "/projects"),
    ("03_analyse", "/analysis"),
    ("04_documentation", "/documentation"),
    ("05_api_openapi", "/api-explorer"),
    ("06_architecture", "/architecture"),
    ("07_ecarts", "/drift"),
    ("08_dataset", "/dataset"),
    ("09_llm_ollama", "/llm"),
    ("10_fine_tuning", "/fine-tuning"),
    ("11_evaluation", "/evaluation"),
    ("12_historique", "/history"),
    ("13_parametres", "/settings"),
]
CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    "google-chrome", "chromium", "msedge",
]


def find_browser() -> str:
    for c in CANDIDATES:
        if Path(c).exists() or shutil.which(c):
            return c
    raise SystemExit("Chrome ou Edge introuvable.")


async def main(base: str, project: str, out: Path, port: int, wait: float) -> None:
    out.mkdir(parents=True, exist_ok=True)
    profile = tempfile.mkdtemp(prefix="docuagent_capture_")
    proc = subprocess.Popen([find_browser(), "--headless=new", f"--remote-debugging-port={port}",
                             f"--user-data-dir={profile}", "--window-size=1600,900", "--hide-scrollbars",
                             "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(50):
            try:
                targets = json.load(urllib.request.urlopen(f"http://127.0.0.1:{port}/json"))
                ws_url = next(t["webSocketDebuggerUrl"] for t in targets if t["type"] == "page")
                break
            except Exception:
                time.sleep(0.2)
        else:
            raise SystemExit("Le navigateur headless ne répond pas.")
        async with websockets.connect(ws_url, max_size=50_000_000) as ws:
            msg_id = 0

            async def call(method: str, **params):
                nonlocal msg_id
                msg_id += 1
                await ws.send(json.dumps({"id": msg_id, "method": method, "params": params}))
                while True:
                    data = json.loads(await ws.recv())
                    if data.get("id") == msg_id:
                        return data.get("result", {})

            await call("Emulation.setDeviceMetricsOverride", width=1600, height=900, deviceScaleFactor=1, mobile=False)
            await call("Page.navigate", url=base + "/")
            await asyncio.sleep(wait)
            # sélectionne le projet de démonstration (clé utilisée par frontend/src/lib/project-context.tsx)
            await call("Runtime.evaluate", expression=f"localStorage.setItem('docuagent.project', '{project}')")
            for name, path in PAGES:
                await call("Page.navigate", url=base + path)
                await asyncio.sleep(wait)
                shot = await call("Page.captureScreenshot", format="png")
                (out / f"{name}.png").write_bytes(base64.b64decode(shot["data"]))
                print("ok", name)
    finally:
        proc.terminate()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:5173")
    ap.add_argument("--project", required=True, help="identifiant du projet à afficher")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parents[1] / "figures" / "screens"))
    ap.add_argument("--port", type=int, default=9333)
    ap.add_argument("--wait", type=float, default=3.0, help="secondes d'attente après chaque navigation")
    a = ap.parse_args()
    asyncio.run(main(a.base, a.project, Path(a.out), a.port, a.wait))
