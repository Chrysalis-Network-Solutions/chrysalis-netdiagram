import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from typing import Optional
import httpx

from .llm_client import DEFAULT_MODEL, DEFAULT_OLLAMA_URL, generate_diagram_from_text
from .renderer import save_diagram_svg

STATE_FILE_ENV = "CHRYSALIS_NETDIAGRAM_STATE"


def _default_state_path() -> Path:
    custom = os.environ.get(STATE_FILE_ENV)
    if custom:
        return Path(custom)
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_STATE_HOME") or str(Path.home())
    return Path(base) / "ChrysalisNetDiagram" / "last_diagram.txt"


def _save_last_svg(svg_path: Path) -> None:
    try:
        state_file = _default_state_path()
        state_file.parent.mkdir(parents=True, exist_ok=True)
        state_file.write_text(str(svg_path.resolve()), encoding="utf-8")
    except Exception:
        pass


def _load_last_svg() -> Optional[Path]:
    state_file = _default_state_path()
    if not state_file.exists():
        return None
    raw = state_file.read_text(encoding="utf-8").strip()
    if not raw:
        return None
    p = Path(raw)
    return p if p.exists() else None


def _slugify_prompt(text: str, max_len: int = 36) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "_", (text or "").strip().lower()).strip("_")
    return (cleaned[:max_len].strip("_") or "diagrama_red")


def _resolve_auto_outputs(
    prompt: str,
    output_svg: Optional[str],
    output_json: Optional[str],
) -> tuple[Path, Path]:
    cwd = Path.cwd()
    if output_svg is None or output_json is None:
        out_dir = cwd / "netdiagram_out"
        out_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        base_name = f"{_slugify_prompt(prompt)}_{stamp}"
    else:
        out_dir = cwd / "netdiagram_out"
        base_name = ""

    if output_svg is not None:
        svg_path = Path(output_svg)
        if not svg_path.is_absolute():
            svg_path = cwd / svg_path
    else:
        svg_path = out_dir / f"{base_name}.svg"

    if output_json is not None:
        json_path = Path(output_json)
        if not json_path.is_absolute():
            json_path = cwd / json_path
    else:
        json_path = out_dir / f"{base_name}.json"

    svg_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    return svg_path, json_path


def _render_progress_bar(percent: int, stage: str, elapsed_s: float) -> str:
    pct = max(0, min(100, percent))
    bar_width = 24
    filled = int(round((pct / 100.0) * bar_width))
    bar = ("#" * filled) + ("-" * (bar_width - filled))
    return f"\r[{bar}] {pct:3d}% | {elapsed_s:5.1f}s | {stage:<44}"


def _write_progress(line: str, final: bool = False) -> None:
    sys.stdout.write(line)
    if final:
        sys.stdout.write("\n")
    sys.stdout.flush()


def _parse_timeout_arg(raw_val: Optional[str]) -> Optional[float]:
    if raw_val is None:
        return None
    val = raw_val.strip().lower()
    if val in ("none", "inf", "unlimited", "sin-limite", "0", "-1"):
        return None
    parsed = float(val)
    return None if parsed <= 0 else parsed


def _is_ollama_running(ollama_url: str) -> bool:
    try:
        with httpx.Client(timeout=2.0) as client:
            resp = client.get(f"{ollama_url.rstrip('/')}/api/tags")
            return resp.status_code == 200
    except Exception:
        return False


def _find_ollama_executable() -> Optional[str]:
    found = shutil.which("ollama")
    if found:
        return found
    if os.name == "nt":
        candidates = [
            Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe",
            Path("C:/Program Files/Ollama/ollama.exe"),
        ]
        for c in candidates:
            if c.exists():
                return str(c)
    return None


def _ensure_ollama_background(ollama_url: str, wait_s: float = 12.0) -> bool:
    if _is_ollama_running(ollama_url):
        return True
    exe = _find_ollama_executable()
    if not exe:
        return False

    kwargs: dict = {
        "args": [exe, "serve"],
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "stdin": subprocess.DEVNULL,
    }
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS
    else:
        kwargs["start_new_session"] = True

    try:
        subprocess.Popen(**kwargs)
    except Exception:
        return False

    deadline = time.monotonic() + wait_s
    while time.monotonic() < deadline:
        if _is_ollama_running(ollama_url):
            return True
        time.sleep(0.4)
    return _is_ollama_running(ollama_url)


def open_file_in_viewer(file_path: Path) -> bool:
    target = str(file_path.resolve())
    try:
        if os.name == "nt":
            os.startfile(target)  # type: ignore[attr-defined]
            return True
        if sys.platform == "darwin":
            subprocess.Popen(["open", target], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        opener = shutil.which("xdg-open")
        if opener:
            subprocess.Popen([opener, target], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
    except Exception:
        return False
    return False


def _execute_single_prompt(
    prompt: str,
    output_svg: Optional[str],
    output_json: Optional[str],
    model: str,
    ollama_url: str,
    timeout_raw: Optional[str],
    no_open: bool,
) -> None:
    timeout_s = _parse_timeout_arg(timeout_raw)
    t0 = time.monotonic()

    _write_progress(_render_progress_bar(5, "Verificando servicio Ollama", 0.0))
    ollama_ok = _ensure_ollama_background(ollama_url)
    _write_progress(
        _render_progress_bar(
            12,
            "Ollama listo · Enviando prompt" if ollama_ok else "Enviando prompt a Ollama",
            time.monotonic() - t0,
        )
    )

    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(
            generate_diagram_from_text,
            prompt=prompt,
            model=model,
            ollama_url=ollama_url,
            timeout_s=timeout_s,
        )

        while not future.done():
            elapsed = time.monotonic() - t0
            if elapsed < 5.0:
                stage = "Modelo cargando contexto y prompt"
                pct = 18
            elif elapsed < 30.0:
                stage = "Extrayendo topología y orientación"
                pct = min(48, 20 + int(elapsed * 1.0))
            else:
                stage = "Generando estructura de red en curso"
                pct = min(70, 48 + int((elapsed - 30.0) / 8.0))

            _write_progress(_render_progress_bar(pct, stage, elapsed))
            time.sleep(0.4)

        diagram = future.result()

    _write_progress(
        _render_progress_bar(78, "Validando modelo y normalizando enlaces", time.monotonic() - t0)
    )
    time.sleep(0.1)

    _write_progress(
        _render_progress_bar(88, "Calculando layout ortogonal sin cajas", time.monotonic() - t0)
    )
    svg_target, json_target = _resolve_auto_outputs(prompt, output_svg, output_json)
    out_svg = save_diagram_svg(diagram, str(svg_target))
    if not out_svg.exists() or out_svg.stat().st_size == 0:
        raise RuntimeError(f"No se pudo escribir el archivo SVG en {out_svg}")

    _save_last_svg(out_svg)

    json_target.write_text(diagram.model_dump_json(indent=2), encoding="utf-8")

    opened = False if no_open else open_file_in_viewer(out_svg)
    total_elapsed = time.monotonic() - t0
    _write_progress(
        _render_progress_bar(100, "Completado · SVG listo", total_elapsed),
        final=True,
    )
    print(f"Tiempo total: {total_elapsed:.1f}s")
    print(f"SVG generado: {out_svg.resolve()} ({out_svg.stat().st_size} bytes) | Auto-abierto: {opened}")
    print(f"JSON generado: {json_target.resolve()}")


def _interactive_prompt_loop(args: argparse.Namespace) -> None:
    print("Chrysalis NetDiagram CLI — Modo interactivo (escribe tu prompt o 'salir'):")
    while True:
        try:
            line = input("\nPrompt> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nSaliendo de Chrysalis NetDiagram.")
            return

        if not line:
            continue
        if line.lower() in ("salir", "exit", "quit", "q"):
            return

        try:
            _execute_single_prompt(
                prompt=line,
                output_svg=None,
                output_json=None,
                model=args.model,
                ollama_url=args.ollama_url,
                timeout_raw=args.timeout,
                no_open=args.no_open,
            )
        except Exception as exc:
            print(f"\nError al generar diagrama: {exc}", file=sys.stderr)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="netdiagram",
        description="Chrysalis NetDiagram CLI — Topología ortogonal de red en planta única.",
    )
    parser.add_argument(
        "prompt",
        nargs="?",
        default=None,
        help="Descripción del sitio, dimensiones, equipos y enlaces en una sola planta.",
    )
    parser.add_argument(
        "-o",
        "--output",
        default=None,
        help="Ruta opcional del archivo SVG de salida (por defecto se autogenera en ./netdiagram_out/).",
    )
    parser.add_argument(
        "-j",
        "--json-output",
        default=None,
        help="Ruta opcional del archivo JSON de salida (por defecto se autogenera en ./netdiagram_out/).",
    )
    parser.add_argument(
        "--model",
        default=DEFAULT_MODEL,
        help=f"Modelo en Ollama (por defecto: {DEFAULT_MODEL}).",
    )
    parser.add_argument(
        "--ollama-url",
        default=DEFAULT_OLLAMA_URL,
        help=f"URL de Ollama (por defecto: {DEFAULT_OLLAMA_URL}).",
    )
    parser.add_argument(
        "--timeout",
        default=None,
        help="Tiempo máximo en segundos (omite o usa 'none'/'0' para esperar sin límite).",
    )
    parser.add_argument(
        "--no-open",
        action="store_true",
        help="No abre el SVG automáticamente al terminar.",
    )
    parser.add_argument(
        "--open-last",
        action="store_true",
        help="Abre manualmente el último SVG generado y sale.",
    )
    return parser


def main(argv: Optional[list[str]] = None) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    parser = build_parser()
    args = parser.parse_args(argv)

    if args.open_last:
        last_svg = _load_last_svg()
        if not last_svg:
            print("No hay un diagrama SVG previo registrado para abrir.")
            sys.exit(1)
        opened = open_file_in_viewer(last_svg)
        print(f"Último SVG: {last_svg} | Abierto: {opened}")
        return

    if args.prompt and args.prompt.strip():
        _execute_single_prompt(
            prompt=args.prompt.strip(),
            output_svg=args.output,
            output_json=args.json_output,
            model=args.model,
            ollama_url=args.ollama_url,
            timeout_raw=args.timeout,
            no_open=args.no_open,
        )
        return

    _interactive_prompt_loop(args)


if __name__ == "__main__":
    main()