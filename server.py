import os
import re
import subprocess
import threading
from fastapi import FastAPI

ENGINE_BIN = os.getenv("ENGINE_BIN", "stockfish")
ENGINE_THREADS = int(os.getenv("ENGINE_THREADS", str(os.cpu_count() or 4)))
ENGINE_HASH = int(os.getenv("ENGINE_HASH", "4096"))

app = FastAPI(title="Chess UCI HTTP Bridge")


class UCIManager:
    def __init__(self):
        self.lock = threading.Lock()
        self.search_id = 0
        self.worker = None
        self.proc = None
        self.state = {
            "id": 0, "depth": 0, "seldepth": 0, "nps": 0,
            "nodes": 0, "cp": 0, "mate": None, "pv": "", "best": None, "done": True,
        }
        self._start_proc()

    def _start_proc(self):
        self.proc = subprocess.Popen(
            [ENGINE_BIN],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        self._send("uci")
        self._wait_for("uciok")
        self._send(f"setoption name Threads value {ENGINE_THREADS}")
        if "lc0" not in ENGINE_BIN.lower():
            self._send(f"setoption name Hash value {ENGINE_HASH}")
        self._send("isready")
        self._wait_for("readyok")

    def _ensure_alive(self):
        if self.proc is None or self.proc.poll() is not None:
            self._start_proc()

    def _send(self, cmd: str):
        self.proc.stdin.write(cmd + "\n")
        self.proc.stdin.flush()

    def _wait_for(self, prefix: str):
        while True:
            line = self.proc.stdout.readline()
            if not line:
                return ""
            s = line.strip()
            if s.startswith(prefix):
                return s

    def new_game(self):
        with self.lock:
            self._ensure_alive()
            if self.worker and self.worker.is_alive():
                self._send("stop")
                self.worker.join(timeout=2.0)
            self._send("ucinewgame")
            self._send("isready")
            self._wait_for("readyok")

    def stop(self):
        try:
            if self.proc and self.proc.poll() is None:
                self._send("stop")
        except Exception:
            pass

    def start_search(self, pos: str, ms: int):
        with self.lock:
            self._ensure_alive()
            self.search_id += 1
            my_id = self.search_id
            if self.worker and self.worker.is_alive():
                self._send("stop")
                self.worker.join(timeout=2.0)

            self.state = {
                "id": my_id, "depth": 0, "seldepth": 0, "nps": 0,
                "nodes": 0, "cp": 0, "mate": None, "pv": "", "best": None, "done": False,
            }

            def run():
                try:
                    self._ensure_alive()
                    self._send("stop")
                    self._send("isready")
                    self._wait_for("readyok")
                    self._send(pos)
                    self._send(f"go movetime {max(100, int(ms))}")
                    depth = seldepth = cp = nps = nodes = 0
                    mate = None
                    pv = ""
                    while True:
                        line = self.proc.stdout.readline()
                        if not line:
                            break
                        line = line.strip()
                        if line.startswith("info ") and " pv " in line and " score " in line:
                            if "lowerbound" in line or "upperbound" in line:
                                continue
                            md = re.search(r" depth (\d+)", line)
                            msd = re.search(r" seldepth (\d+)", line)
                            mn = re.search(r" nps (\d+)", line)
                            mnd = re.search(r" nodes (\d+)", line)
                            mp = re.search(r" pv ([a-h][1-8][a-h][1-8][qrbn]?)", line)
                            mm = re.search(r"score mate (-?\d+)", line)
                            mc = re.search(r"score cp (-?\d+)", line)
                            if md: depth = int(md.group(1))
                            if msd: seldepth = int(msd.group(1))
                            if mn: nps = int(mn.group(1))
                            if mnd: nodes = int(mnd.group(1))
                            if mp: pv = mp.group(1)
                            if mm:
                                mate = int(mm.group(1))
                                cp = (30000 - mate) if mate > 0 else (-30000 - mate)
                            elif mc:
                                mate = None
                                cp = int(mc.group(1))
                            if my_id == self.search_id:
                                self.state = {
                                    "id": my_id, "depth": depth, "seldepth": seldepth, "nps": nps,
                                    "nodes": nodes, "cp": cp, "mate": mate, "pv": pv, "best": None, "done": False,
                                }
                        elif line.startswith("bestmove "):
                            parts = line.split()
                            best = parts[1] if (len(parts) >= 2 and parts[1] != "(none)") else None
                            if my_id == self.search_id:
                                self.state = {
                                    "id": my_id, "depth": depth, "seldepth": seldepth, "nps": nps,
                                    "nodes": nodes, "cp": cp, "mate": mate, "pv": pv or best or "", "best": best, "done": True,
                                }
                            break
                except Exception:
                    if my_id == self.search_id:
                        self.state["done"] = True

            self.worker = threading.Thread(target=run, daemon=True)
            self.worker.start()
            return {"id": my_id, "status": "started"}


engine = UCIManager()


@app.get("/ping")
def ping():
    return {"status": "ok", "engine": os.path.basename(ENGINE_BIN), "threads": ENGINE_THREADS}


@app.get("/status")
def status():
    return engine.state


@app.get("/newgame")
def newgame():
    engine.new_game()
    return {"status": "ok"}


@app.get("/stop")
def stop():
    engine.stop()
    return {"status": "ok"}


@app.get("/start")
def start(pos: str = "position startpos", ms: int = 4000):
    return engine.start_search(pos, ms)
