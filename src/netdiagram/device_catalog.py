from dataclasses import dataclass
from typing import Dict
from xml.sax.saxutils import escape


@dataclass(frozen=True)
class DeviceBox:
    """Dimensiones base (en px a escala 1.0) para reserva de espacio y dibujo."""
    icon_w: float
    icon_h: float
    box_w: float
    box_h: float
    label_offset_y: float


@dataclass(frozen=True)
class LinkStyle:
    """Estilo visual base para cada tipo de enlace."""
    color: str
    dash: str
    label: str


DEFAULT_DEVICE_BOX = DeviceBox(
    icon_w=44.0,
    icon_h=36.0,
    box_w=118.0,
    box_h=68.0,
    label_offset_y=28.0,
)

DEVICE_BOXES: Dict[str, DeviceBox] = {
    "router": DeviceBox(icon_w=48.0, icon_h=38.0, box_w=122.0, box_h=72.0, label_offset_y=30.0),
    "switch": DeviceBox(icon_w=54.0, icon_h=34.0, box_w=126.0, box_h=70.0, label_offset_y=28.0),
    "ap": DeviceBox(icon_w=46.0, icon_h=42.0, box_w=120.0, box_h=74.0, label_offset_y=31.0),
    "camera": DeviceBox(icon_w=48.0, icon_h=36.0, box_w=124.0, box_h=70.0, label_offset_y=29.0),
    "server": DeviceBox(icon_w=38.0, icon_h=48.0, box_w=120.0, box_h=78.0, label_offset_y=35.0),
    "terminal": DeviceBox(icon_w=44.0, icon_h=38.0, box_w=120.0, box_h=70.0, label_offset_y=29.0),
    "satellite": DeviceBox(icon_w=50.0, icon_h=46.0, box_w=128.0, box_h=76.0, label_offset_y=33.0),
    "fiber_link": DeviceBox(icon_w=46.0, icon_h=36.0, box_w=122.0, box_h=70.0, label_offset_y=29.0),
}

DEVICE_ACCENTS: Dict[str, str] = {
    "router": "#2563eb",
    "switch": "#0d9488",
    "ap": "#0284c7",
    "camera": "#334155",
    "server": "#475569",
    "terminal": "#0284c7",
    "satellite": "#4f46e5",
    "fiber_link": "#0369a1",
}

LINK_STYLES: Dict[str, LinkStyle] = {
    "fiber": LinkStyle(color="#eab308", dash="", label="Fibra"),
    "utp": LinkStyle(color="#2563eb", dash="", label="UTP"),
    "coax": LinkStyle(color="#16a34a", dash="", label="Coax"),
    "wifi": LinkStyle(color="#64748b", dash="5,4", label="Conexión Wi-Fi"),
}

DEFAULT_LINK_STYLE = LinkStyle(color="#2563eb", dash="", label="Enlace")


def get_link_style(link_type: str) -> LinkStyle:
    """Devuelve el estilo visual del enlace según su tipo."""
    key = (link_type or "utp").strip().lower()
    if key in ("fibra", "fiber", "fo"):
        return LINK_STYLES["fiber"]
    if key in ("utp", "ethernet", "cat5", "cat5e", "cat6", "cat6a"):
        return LINK_STYLES["utp"]
    if key in ("coax", "coaxial", "rg59", "rg6"):
        return LINK_STYLES["coax"]
    if key in ("wifi", "wi-fi", "wireless", "inalambrico", "inalámbrico"):
        return LINK_STYLES["wifi"]
    return LINK_STYLES.get(key, DEFAULT_LINK_STYLE)


def get_device_box(device_type: str, scale: float = 1.0) -> DeviceBox:
    """Devuelve las dimensiones escaladas del equipo."""
    s = max(0.5, float(scale))
    base = DEVICE_BOXES.get((device_type or "").lower(), DEFAULT_DEVICE_BOX)
    return DeviceBox(
        icon_w=round(base.icon_w * s, 2),
        icon_h=round(base.icon_h * s, 2),
        box_w=round(base.box_w * s, 2),
        box_h=round(base.box_h * s, 2),
        label_offset_y=round(base.label_offset_y * s, 2),
    )


def _render_icon_art(dtype: str, stroke_w: float, accent: str) -> str:
    """Dibuja el ícono centrado en (0, 0) con estética 2D técnica limpia."""
    sw = max(1.5, stroke_w * 0.85)
    thin = max(1.1, sw * 0.65)

    if dtype == "router":
        return (
            f'<line x1="-12" y1="-8" x2="-16" y2="-21" stroke="#334155" stroke-width="{sw}" stroke-linecap="round"/>'
            f'<circle cx="-16.5" cy="-22" r="1.8" fill="{accent}"/>'
            f'<line x1="12" y1="-8" x2="16" y2="-21" stroke="#334155" stroke-width="{sw}" stroke-linecap="round"/>'
            f'<circle cx="16.5" cy="-22" r="1.8" fill="{accent}"/>'
            f'<rect x="-23" y="-8" width="46" height="18" rx="4.5" fill="#1e293b" stroke="{accent}" stroke-width="{sw}"/>'
            f'<line x1="-19" y1="-5.5" x2="19" y2="-5.5" stroke="#94a3b8" stroke-opacity="0.35" stroke-width="{thin}" stroke-linecap="round"/>'
            f'<circle cx="-13" cy="1" r="2.2" fill="#22c55e"/>'
            f'<circle cx="-6" cy="1" r="2.2" fill="#38bdf8"/>'
            f'<circle cx="1" cy="1" r="2.2" fill="#f59e0b"/>'
            f'<rect x="10" y="-1.5" width="8" height="5" rx="1.2" fill="#0f172a" stroke="#64748b" stroke-width="{thin}"/>'
        )
    if dtype == "switch":
        ports = "".join(
            f'<rect x="{-19 + i * 5.8:.1f}" y="-2.5" width="3.8" height="4.5" rx="0.8" fill="#0f172a" stroke="#38bdf8" stroke-width="{thin}"/>'
            for i in range(6)
        )
        sfp = (
            f'<rect x="17.5" y="-3" width="4.5" height="5.5" rx="0.9" fill="#134e4a" stroke="#2dd4bf" stroke-width="{thin}"/>'
        )
        return (
            f'<rect x="-25" y="-9" width="50" height="18" rx="3.5" fill="#0f172a" stroke="{accent}" stroke-width="{sw}"/>'
            f'<line x1="-21" y1="-6.5" x2="21" y2="-6.5" stroke="#cbd5e1" stroke-opacity="0.25" stroke-width="{thin}" stroke-linecap="round"/>'
            f"{ports}{sfp}"
        )
    if dtype == "ap":
        return (
            f'<path d="M -13 -12 A 17 17 0 0 1 13 -12" fill="none" stroke="{accent}" stroke-width="{sw}" stroke-linecap="round"/>'
            f'<path d="M -8 -8 A 11 11 0 0 1 8 -8" fill="none" stroke="#38bdf8" stroke-width="{sw}" stroke-linecap="round"/>'
            f'<rect x="-19" y="-2.5" width="38" height="13" rx="6.5" fill="#f8fafc" stroke="{accent}" stroke-width="{sw}"/>'
            f'<line x1="-12" y1="0" x2="12" y2="0" stroke="#e2e8f0" stroke-width="{thin}" stroke-linecap="round"/>'
            f'<circle cx="0" cy="4" r="2.3" fill="#22c55e"/>'
        )
    if dtype == "camera":
        return (
            f'<line x1="-3" y1="7" x2="-3" y2="14" stroke="#334155" stroke-width="{sw}" stroke-linecap="round"/>'
            f'<line x1="-9" y1="14" x2="4" y2="14" stroke="#334155" stroke-width="{sw}" stroke-linecap="round"/>'
            f'<rect x="-17" y="-9" width="27" height="16" rx="3.5" fill="#1e293b" stroke="{accent}" stroke-width="{sw}"/>'
            f'<line x1="-13" y1="-6.5" x2="6" y2="-6.5" stroke="#94a3b8" stroke-opacity="0.3" stroke-width="{thin}" stroke-linecap="round"/>'
            f'<polygon points="10,-5 20,-10 20,6 10,1" fill="#334155" stroke="{accent}" stroke-width="{sw}" stroke-linejoin="round"/>'
            f'<circle cx="-5" cy="-1" r="4.2" fill="#0f172a" stroke="#38bdf8" stroke-width="{thin}"/>'
            f'<circle cx="-6.3" cy="-2.3" r="1.3" fill="#e0f2fe"/>'
        )
    if dtype == "server":
        return (
            f'<rect x="-14" y="-19" width="28" height="38" rx="4" fill="#1e293b" stroke="{accent}" stroke-width="{sw}"/>'
            f'<line x1="-10" y1="-16.5" x2="10" y2="-16.5" stroke="#cbd5e1" stroke-opacity="0.28" stroke-width="{thin}" stroke-linecap="round"/>'
            f'<rect x="-9" y="-12" width="18" height="5" rx="1.2" fill="#0f172a" stroke="#64748b" stroke-width="{thin}"/>'
            f'<rect x="-9" y="-4" width="18" height="5" rx="1.2" fill="#0f172a" stroke="#64748b" stroke-width="{thin}"/>'
            f'<circle cx="-7" cy="9.5" r="2.3" fill="#22c55e"/>'
            f'<circle cx="0" cy="9.5" r="2.3" fill="#38bdf8"/>'
            f'<circle cx="7" cy="9.5" r="2.2" fill="#94a3b8"/>'
        )
    if dtype == "satellite":
        return (
            f'<line x1="-6" y1="3" x2="-12" y2="14" stroke="#334155" stroke-width="{sw}" stroke-linecap="round"/>'
            f'<line x1="-17" y1="14" x2="-6" y2="14" stroke="#334155" stroke-width="{sw}" stroke-linecap="round"/>'
            f'<path d="M -16 8 A 18 18 0 0 1 8 -16 Z" fill="#eef2ff" stroke="{accent}" stroke-width="{sw}" stroke-linejoin="round"/>'
            f'<line x1="-4" y1="-4" x2="10" y2="-18" stroke="{accent}" stroke-width="{sw}" stroke-linecap="round"/>'
            f'<circle cx="12" cy="-20" r="2.5" fill="#4f46e5"/>'
            f'<path d="M 10 -12 A 7 7 0 0 1 16 -6" fill="none" stroke="#6366f1" stroke-width="{thin}" stroke-linecap="round"/>'
        )
    if dtype == "fiber_link":
        return (
            f'<circle cx="-11" cy="0" r="9.5" fill="#f0f9ff" stroke="{accent}" stroke-width="{sw}"/>'
            f'<circle cx="11" cy="0" r="9.5" fill="#f0f9ff" stroke="#0284c7" stroke-width="{sw}"/>'
            f'<line x1="-3.5" y1="-3.5" x2="3.5" y2="3.5" stroke="#0f172a" stroke-width="{sw}" stroke-linecap="round"/>'
        )
    return (
        f'<line x1="-6" y1="9" x2="-6" y2="15" stroke="#475569" stroke-width="{sw}" stroke-linecap="round"/>'
        f'<line x1="6" y1="9" x2="6" y2="15" stroke="#475569" stroke-width="{sw}" stroke-linecap="round"/>'
        f'<line x1="-12" y1="15" x2="12" y2="15" stroke="#475569" stroke-width="{sw}" stroke-linecap="round"/>'
        f'<rect x="-18" y="-13" width="36" height="22" rx="3" fill="#f8fafc" stroke="{accent}" stroke-width="{sw}"/>'
        f'<rect x="-14" y="-9.5" width="28" height="14.5" rx="1.5" fill="#e0f2fe" stroke="#94a3b8" stroke-width="{thin}"/>'
    )


def render_device_symbol(
    device_type: str,
    cx: float,
    cy: float,
    label: str,
    zone_or_floor: str = "",
    scale: float = 1.0,
) -> str:
    """Genera el bloque SVG de un equipo escalado con estética 2D técnica y etiqueta."""
    dtype = (device_type or "terminal").lower()
    s = max(0.5, float(scale))
    box = get_device_box(dtype, scale=s)
    accent = DEVICE_ACCENTS.get(dtype, "#334155")
    stroke_w = round(2.2 * s, 2)
    icon_scale = round(s * 1.15, 3)

    label_fs = max(10.0, round(11.5 * s, 1))
    badge_fs = max(8.5, round(9.5 * s, 1))
    pill_w = max(box.box_w * 0.92, len(label) * label_fs * 0.62 + 18.0 * s)
    pill_h = round(20.5 * s, 1)
    pill_y = round(box.label_offset_y - pill_h * 0.65, 1)

    safe_label = escape(label)
    safe_sub = escape(zone_or_floor.strip())

    parts = [
        f'<g class="device device-{escape(dtype)}" transform="translate({cx:.1f},{cy:.1f})">',
        f'  <ellipse cx="0" cy="{round(12.0 * s, 1)}" rx="{round(18.0 * s, 1)}" ry="{round(4.5 * s, 1)}" fill="#0f172a" fill-opacity="0.10"/>',
        f'  <g transform="translate(0,{-8.0 * s:.1f}) scale({icon_scale})">',
        f"    {_render_icon_art(dtype, stroke_w, accent)}",
        "  </g>",
        f'  <rect x="{-pill_w / 2:.1f}" y="{pill_y:.1f}" width="{pill_w:.1f}" height="{pill_h:.1f}" '
        f'rx="{round(5.5 * s, 1)}" fill="#ffffff" fill-opacity="0.97" stroke="#94a3b8" stroke-width="{max(1.0, round(1.15 * s, 1))}"/>',
        f'  <text x="0" y="{box.label_offset_y + label_fs * 0.28:.1f}" text-anchor="middle" '
        f'font-family="Segoe UI, Arial, sans-serif" font-size="{label_fs}" font-weight="600" fill="#0f172a">{safe_label}</text>',
    ]

    if safe_sub:
        sub_y = round(pill_y + pill_h + badge_fs + 2.0 * s, 1)
        parts.append(
            f'  <text x="0" y="{sub_y:.1f}" text-anchor="middle" '
            f'font-family="Segoe UI, Arial, sans-serif" font-size="{badge_fs}" fill="#475569">{safe_sub}</text>'
        )

    parts.append("</g>")
    return "\n".join(parts)