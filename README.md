# Chrysalis NetDiagram

Local-first 2D vector network topology diagram generator built by **Chrysalis Network Solutions**. It converts natural-language site and infrastructure descriptions into validated JSON topology contracts and branded SVG diagrams using Ollama (`qwen2.5-coder:7b`), deterministic firewall rules, and an orthogonal single-floor layout engine.

Rather than asking an LLM to draw SVG coordinates directly, Chrysalis NetDiagram separates semantic extraction from deterministic geometry and rendering—keeping v1 practical for local workstations, Windows installer distribution, and Linux `venv` + CLI execution.

## Key Features

- **Schema-first extraction:** Uses Ollama (`qwen2.5-coder:7b`) with `topology_kb` prompt filtering and Pydantic validation (`models.py`), including optional spatial anchors (`top_left`, `top_right`, `bottom_left`, `bottom_right`, `center`, `near_stack`, `top`, `bottom`, `left`, `right`).
- **Deterministic topology firewall:** Normalizes device and link types (`utp`, `fiber`, `coax`, `wifi`), infers or validates device stacks (`stack_group`), hydrates explicitly requested missing nodes, and deduplicates uplinks (`rules_engine.py`).
- **Orthogonal single-floor layout:** Computes device coordinates, orthogonal link polylines, and collision-aware label placement (`layout.py`).
- **Branded SVG rendering:** Outputs 2D vector diagrams with Chrysalis headers, footers, and media legends (`renderer.py`, `brand_template.py`).
- **Cross-platform v1 delivery:** Windows installer packaging via Inno Setup (`ChrysalisNetDiagram.iss`) alongside a Linux `venv` + CLI workflow (`git pull`).

## Architecture

| Module / File | Responsibility |
| --- | --- |
| `src/netdiagram/cli.py` | CLI entry point for generating `.svg` and `.json` outputs |
| `src/netdiagram/llm_client.py` | Ollama chat client, JSON repair/extraction, and spatial position normalization |
| `src/netdiagram/topology_kb.py` | Topic selection and system prompt construction |
| `src/netdiagram/rules_engine.py` | Multi-stage deterministic topology firewall (chains 10–50) |
| `src/netdiagram/models.py` | Pydantic models (`SiteSpec`, `ZoneSpec`, `DeviceSpec`, `LinkSpec`, `NetworkDiagram`) |
| `src/netdiagram/layout.py` | Single-floor grouping, spatial anchors, orthogonal routing, and label anti-collision |
| `src/netdiagram/renderer.py` | SVG device icons and diagram renderer |
| `src/netdiagram/brand_template.py` | Canvas metrics, Chrysalis branding, and link styles |
| `schemas/` | Topology schema definitions |
| `ChrysalisNetDiagram.iss` | Inno Setup script for Windows v1 packaging |
| `chrysalis-netdiagram.spec` | PyInstaller build specification |

## Prerequisites

- **Python** virtual environment (`.venv` / `venv`) with project dependencies (`pydantic`, `httpx`).
- **Ollama** running locally (default `http://localhost:11434`) with `qwen2.5-coder:7b` available:

```bash
ollama pull qwen2.5-coder:7b
ollama list
```

## Usage (`venv` CLI on Linux & Windows)

Run from a writable working directory (avoiding `C:\Program Files` for output files):

```bash
python -u -m src.netdiagram.cli \
  "Industrial warehouse 60x60m (3600 m2) with a stack_core of Modem and NVR, 6 perimeter cameras over UTP to the NVR." \
  -o netdiagram_out/warehouse_60x60.svg \
  -j netdiagram_out/warehouse_60x60.json
```

## Windows Packaging (v1 Baseline)

- Build the installer locally using Inno Setup Compiler with `ChrysalisNetDiagram.iss`.
- Keep compiled artifacts and local outputs out of Git via `.gitignore` (`.venv/`, `build/`, `dist/`, `output_installer/`, `*.exe`, `last_ollama_raw.txt`, `netdiagram_out/`).
- Write generated diagrams to user-owned directories to avoid filesystem permission errors (`[WinError 5]`).

## Linux Synchronization (v1 Baseline)

- Pull updates directly with `git fetch --tags && git pull origin main` into your active `venv`, then run the CLI without requiring a GUI installer.

## Known v1 Limitations & Deferred Tuning

- **Stack placement with `center` / `near_stack`:** Coexisting `stack_core` nodes and `center`/`near_stack` anchors can still crowd dense layouts.
- **Label boxes:** Device and link pills can still collide in complex topologies; deeper layout tuning is deferred to v2.
- **Windows Ollama setup automation:** Automated silent chaining of `OllamaSetup.exe` and model downloads is deferred to v2.