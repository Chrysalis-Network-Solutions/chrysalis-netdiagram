import json
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Tuple
import httpx

from .models import NetworkDiagram
from .rules_engine import apply_topology_firewall
from .topology_kb import build_system_prompt

DEFAULT_OLLAMA_URL = "http://localhost:11434"
DEFAULT_MODEL = "qwen2.5-coder:7b"

VALID_POSITIONS = {
    "top_left",
    "top_right",
    "bottom_left",
    "bottom_right",
    "center",
    "near_stack",
    "top",
    "bottom",
    "left",
    "right",
}

SPATIAL_ANCHOR_RULES = """
REGLA DE UBICACION ESPACIAL (OPCIONAL):
Si el prompt especifica ubicacion fisica relativa para algun equipo, agrega en ese objeto de "devices" el campo opcional "position" usando EXCLUSIVAMENTE uno de estos valores:
- "top_left" (esquina superior izquierda)
- "top_right" (esquina superior derecha)
- "bottom_left" (esquina inferior izquierda)
- "bottom_right" (esquina inferior derecha)
- "center" (centro de la bodega/sitio)
- "near_stack" (junto a, al lado de, o vigilando el stack/NVR/modem)
- "top", "bottom", "left", "right" (bordes generales si no es esquina)
- null (si no se especifica ubicacion fisica)

No inventes coordenadas x/y en pixeles. Usa solo "position".
""".strip()


def _strip_code_fences(text: str) -> str:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        cleaned = cleaned[start : end + 1]
    return cleaned.strip()


def _repair_common_json_issues(text: str) -> str:
    repaired = text.replace("}{", "},{")
    repaired = repaired.replace("}\n{", "},\n{")
    repaired = repaired.replace("}\r\n{", "},\r\n{")
    repaired = repaired.replace("]\n{", "],\n{")
    repaired = repaired.replace("]\r\n{", "],\r\n{")
    repaired = repaired.replace("}\n[", "},\n[")
    repaired = repaired.replace("}\r\n[", "},\r\n[")
    repaired = re.sub(r",\s*([}\]])", r"\1", repaired)

    lines = repaired.splitlines()
    fixed_lines: list[str] = []
    end_tokens = ('"', "}", "]", "true", "false", "null")
    for i, line in enumerate(lines):
        curr = line.rstrip()
        if i + 1 < len(lines):
            nxt = lines[i + 1].lstrip()
            needs_comma = (
                bool(curr)
                and not curr.endswith((",", "{", "[", ":"))
                and (curr.endswith(end_tokens) or curr[-1].isdigit())
                and (nxt.startswith('"') or nxt.startswith("{") or nxt.startswith("["))
            )
            if needs_comma:
                curr = f"{curr},"
        fixed_lines.append(curr)

    joined = "\n".join(fixed_lines)
    return re.sub(r",\s*([}\]])", r"\1", joined)


def _extract_json_payload(raw_text: str, raw_dump_path: str = "last_ollama_raw.txt") -> Dict[str, Any]:
    cleaned = _strip_code_fences(raw_text)
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as first_err:
        repaired = _repair_common_json_issues(cleaned)
        try:
            parsed = json.loads(repaired)
        except json.JSONDecodeError as second_err:
            try:
                Path(raw_dump_path).write_text(raw_text, encoding="utf-8")
            except Exception:
                pass
            raise ValueError(
                f"JSON inválido de Ollama ({second_err}). Respuesta guardada en {raw_dump_path}"
            ) from first_err

    if not isinstance(parsed, dict):
        raise ValueError("La respuesta de Ollama no es un objeto JSON raíz.")
    return parsed


def _normalize_spatial_positions(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Normaliza el campo opcional 'position' en cada dispositivo sin romper esquemas previos."""
    devices = payload.get("devices")
    if not isinstance(devices, list):
        return payload

    for dev in devices:
        if not isinstance(dev, dict):
            continue
        pos = dev.get("position")
        if isinstance(pos, str):
            norm = pos.strip().lower().replace("-", "_").replace(" ", "_")
            dev["position"] = norm if norm in VALID_POSITIONS else None
        elif pos is not None:
            dev["position"] = None

    return payload


def generate_diagram_json_with_audit(
    prompt: str,
    model: str = DEFAULT_MODEL,
    ollama_url: str = DEFAULT_OLLAMA_URL,
    timeout_s: Optional[float] = None,
) -> Tuple[Dict[str, Any], List[str]]:
    """
    Consulta Ollama con el system prompt filtrado por topology_kb
    (enriquecido con reglas de ubicacion espacial) y pasa la salida
    por rules_engine, retornando (json_limpio, reglas_disparadas).
    """
    endpoint = f"{ollama_url.rstrip('/')}/api/chat"
    base_system_prompt = build_system_prompt(prompt)
    system_prompt = f"{base_system_prompt}\n\n{SPATIAL_ANCHOR_RULES}"

    body = {
        "model": model,
        "stream": False,
        "format": "json",
        "options": {"temperature": 0.1},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt},
        ],
    }

    timeout = httpx.Timeout(timeout=timeout_s, connect=15.0)
    with httpx.Client(timeout=timeout) as client:
        resp = client.post(endpoint, json=body)
        resp.raise_for_status()
        data = resp.json()

    content = ""
    if isinstance(data, dict):
        msg = data.get("message")
        if isinstance(msg, dict):
            content = str(msg.get("content") or "")
        elif "response" in data:
            content = str(data.get("response") or "")

    if not content.strip():
        raise ValueError("Ollama devolvió una respuesta vacía.")

    extracted = _extract_json_payload(content)
    extracted = _normalize_spatial_positions(extracted)
    return apply_topology_firewall(extracted, prompt)


def generate_diagram_json(
    prompt: str,
    model: str = DEFAULT_MODEL,
    ollama_url: str = DEFAULT_OLLAMA_URL,
    timeout_s: Optional[float] = None,
) -> Dict[str, Any]:
    normalized, _ = generate_diagram_json_with_audit(
        prompt=prompt,
        model=model,
        ollama_url=ollama_url,
        timeout_s=timeout_s,
    )
    return normalized


def generate_diagram_from_text(
    prompt: str,
    model: str = DEFAULT_MODEL,
    ollama_url: str = DEFAULT_OLLAMA_URL,
    timeout_s: Optional[float] = None,
) -> NetworkDiagram:
    sanitized = generate_diagram_json(
        prompt=prompt,
        model=model,
        ollama_url=ollama_url,
        timeout_s=timeout_s,
    )
    return NetworkDiagram.model_validate(sanitized)