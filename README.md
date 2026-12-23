# Chess GPU/CPU UCI HTTP Bridge

Lightweight FastAPI + UCI bridge designed to run high-throughput chess engines (**Leela Chess Zero / Lc0** on GPU via CUDA/ROCm HIP, and **Stockfish** on multi-core CPUs) over stateless HTTP endpoints for mobile/remote clients.

## Features
- Persistent UCI subprocess with thread-safe lock management
- Real-time search polling (`/status`) reporting `depth`, `seldepth`, `nps`, `nodes`, `cp`/`mate`, and principal variation
- Non-blocking search trigger (`/start`) optimized for high-latency mobile networks
- Supports both GPU neural-network engines (Lc0 `BT4` / ROCm HIP) and multi-core NNUE engines

## Usage

    pip install -r requirements.txt
    export ENGINE_BIN=/path/to/lc0_or_stockfish
    export ENGINE_THREADS=4
    uvicorn server:app --host 0.0.0.0 --port 8000

## Endpoints
- `GET /ping` — Health check & active engine info
- `GET /start?pos=position+startpos&ms=4000` — Start asynchronous search
- `GET /status` — Poll live depth, seldepth, NPS, total nodes, and eval
- `GET /stop` — Stop active search
- `GET /newgame` — Reset engine hash/tree (`ucinewgame`)
