from typing import Dict, List, Tuple

BASE_SYSTEM_PROMPT = """Extrae una topologia de red en planta unica (floor_level = 1).
Responde EXCLUSIVAMENTE con un objeto JSON valido y compacto, sin Markdown, sin comentarios ni texto extra.

Esquema:
{"site":{"name":str,"width_m":num,"length_m":num,"layout_direction":"auto"|"horizontal"|"vertical","vertical_order":"top_down"|"bottom_up"},"layout_direction":"auto"|"horizontal"|"vertical","vertical_order":"top_down"|"bottom_up","devices":[{"id":str,"label":str,"type":"router"|"switch"|"ap"|"camera"|"server"|"terminal"|"satellite"|"fiber_link","zone":str,"stack_group":str|null}],"links":[{"source":str,"target":str,"link_type":"utp"|"fiber"|"coax"|"wifi","length_m":num|null}]}

Reglas base (sin cajas de piso ni rack):
- NUNCA omitas ni resumas listas de equipos: si piden N camaras, M APs o K terminales, crea cada nodo individualmente en "devices" y su enlace correspondiente en "links".
- NVR / grabador / DVR: siempre usa "type": "server".
- Longitudes ("length_m"): usa solo los metros indicados por el usuario (o 0.2 en enlaces internos de stack); si no hay dato, usa null.
- No inventes pisos extra ni enlaces no solicitados.
"""

CANONICAL_SYNONYMS: Dict[str, Tuple[str, ...]] = {
    "estrella": (
        "estrella",
        "cuelga del switch",
        "cuelgan del switch",
        "cuelga del nvr",
        "cuelgan del nvr",
        "centralizada",
    ),
    "perimetral": (
        "perimetral",
        "perimetro",
        "perímetro",
        "esquinas",
        "andenes",
        "fachada",
        "borde",
    ),
    "espejo": (
        "espejo",
        "mirror",
        "mirroring",
        "niveles",
        "por piso",
        "pisos",
        "redundancia",
        "failover",
        "respaldo automatico",
        "respaldo automático",
    ),
    "mesh": (
        "mesh",
        "malla",
        "red tejida",
        "todos contra todos",
        "wifi mesh",
        "wi-fi mesh",
        "inalambrico",
        "inalámbrico",
        "p2p",
        "punto a punto",
        "pmp",
        "punto a multipunto",
    ),
    "stack": (
        "stack",
        "apilados",
        "apilado",
        "uno sobre otro",
        "en torre",
        "patch corto",
    ),
    "troncal": (
        "troncal",
        "backbone",
        "backhaul",
        "acarreo",
        "anillo",
        "arbol",
        "árbol",
        "hibrida",
        "híbrida",
    ),
}

TOPIC_RULES: Dict[str, str] = {
    "estrella": "- ESTRELLA: 1 enlace dedicado por cada dispositivo final (camera/ap/terminal) hacia su concentrador (server/nvr o switch/router); no encadenes nodos finales ni cables camaras a APs salvo enlace inalambrico.",
    "perimetral": "- PERIMETRAL: ubica nodos de borde en zonas perimetrales (esquinas, andenes, accesos, fachada) alrededor del nucleo fisico (no confundir con DMZ logica).",
    "espejo": "- ESPEJO/NIVELES: replica grupos o APs por nivel vertical con su switch por nivel; cada switch recibe UN solo enlace troncal desde el nucleo (sin duplicar enlaces al mismo destino).",
    "mesh": "- MESH/RF: usa \"link_type\": \"wifi\" para interconexiones inalambricas entre nodos/APs o enlaces P2P/PMP wireless; no inventes cable \"UTP · 0.2m\" hacia un AP central sin pedirlo.",
    "stack": "- STACK: asigna el mismo \"stack_group\" (ej. \"stack_core\") a los equipos apilados con \"length_m\": 0.2 entre ellos; el layout aplica separacion minima sin caja de rack.",
    "troncal": "- TRONCAL/JERARQUIA/ANILLO: usa \"fiber\" para troncales/backhaul/anillos, cierra el circuito si se pide \"anillo\" entre switches/nodos, y respeta \"vertical_order\" (\"bottom_up\" o \"top_down\").",
}


def select_relevant_topics(prompt: str, max_topics: int = 3) -> List[str]:
    """Selecciona solo las fichas más relevantes para mantener ligero el prompt del LLM."""
    text = (prompt or "").lower()
    matched: List[str] = []
    for topic_key, terms in CANONICAL_SYNONYMS.items():
        if topic_key in TOPIC_RULES and any(term in text for term in terms):
            matched.append(topic_key)
    return matched[:max_topics]


def build_system_prompt(prompt: str = "") -> str:
    """Construye el system prompt con la KB base y solo las reglas activadas por el prompt."""
    selected = select_relevant_topics(prompt)
    if not selected:
        return BASE_SYSTEM_PROMPT.strip()
    extra_rules = "\n".join(TOPIC_RULES[k] for k in selected)
    return f"{BASE_SYSTEM_PROMPT.strip()}\n\nReglas activas para este levantamiento:\n{extra_rules}"


SYSTEM_PROMPT = build_system_prompt()