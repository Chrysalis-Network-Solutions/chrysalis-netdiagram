import base64
from dataclasses import dataclass
import html
import math
import os
from pathlib import Path
from typing import Optional

try:
    from .device_catalog import LINK_STYLES  # type: ignore[attr-defined]
except ImportError:
    @dataclass(frozen=True)
    class _FallbackLinkStyle:
        label: str
        color: str
        dash: str = ""

    LINK_STYLES = {
        "fiber": _FallbackLinkStyle(label="Fibra", color="#D97706", dash=""),
        "utp": _FallbackLinkStyle(label="UTP", color="#2563EB", dash=""),
        "coax": _FallbackLinkStyle(label="Coax", color="#059669", dash=""),
        "wifi": _FallbackLinkStyle(label="Conexión Wi-Fi", color="#475569", dash="6,4"),
    }


VIEWPORT_WIDTH_PX = 1366.0
VIEWPORT_HEIGHT_PX = 768.0
LOGO_ENV_VAR = "CHRYSALIS_LOGO_PATH"


def _resolve_logo_data_uri() -> Optional[str]:
    candidates: list[Path] = []
    env_path = os.environ.get(LOGO_ENV_VAR)
    if env_path:
        candidates.append(Path(env_path))

    repo_root = Path(__file__).resolve().parents[2]
    candidates.extend([
        repo_root / "assets" / "chrysalis_logo.jpg",
        repo_root / "assets" / "chrysalis_logo.png",
        repo_root / "LOGO 3.jpg",
        Path("LOGO 3.jpg"),
        Path("assets/chrysalis_logo.jpg"),
    ])

    for path in candidates:
        if path.exists() and path.is_file():
            mime = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
            encoded = base64.b64encode(path.read_bytes()).decode("ascii")
            return f"data:{mime};base64,{encoded}"
    return None


@dataclass(frozen=True)
class CanvasMetrics:
    total_w: float
    total_h: float
    plan_x: float
    plan_y: float
    plan_w: float
    plan_h: float
    header_h: float
    footer_h: float
    ui_scale: float
    obj_scale: float
    badge_scale: float
    title_fs: int
    subtitle_fs: int
    dim_fs: int
    axis_fs: int
    legend_fs: int


def compute_canvas_metrics(
    w_m: float,
    l_m: float,
    area_sqm: float,
    num_devs: int,
    zones_count: int,
    floors_count: int = 1,
) -> CanvasMetrics:
    """Calcula un lienzo limpio encuadrado a pantalla sin ejes numéricos ni scroll."""
    safe_devs = max(1, num_devs)
    safe_zones = max(1, zones_count)
    safe_floors = max(1, floors_count)

    total_w = VIEWPORT_WIDTH_PX
    total_h = VIEWPORT_HEIGHT_PX
    ui_scale = 1.0

    density_penalty = (
        max(0, safe_devs - 5) * 0.032
        + max(0, safe_zones - 2) * 0.035
        + max(0, safe_floors - 1) * 0.03
    )
    area_boost = min(0.10, max(-0.06, (math.sqrt(max(100.0, area_sqm)) - 24.0) * 0.004))
    raw_scale = (1.02 + area_boost) / (1.0 + density_penalty)

    obj_scale = round(max(0.72, min(1.16, raw_scale)), 2)
    badge_scale = round(max(0.78, min(1.06, 0.80 + obj_scale * 0.22)), 2)

    title_fs = 20
    subtitle_fs = 13
    dim_fs = 13
    axis_fs = 12
    legend_fs = 13

    header_h = 88.0
    footer_h = 62.0

    card_margin_x = 22.0
    card_top = header_h + 6.0
    card_bottom = total_h - footer_h - 6.0

    # Al no tener ejes de metros, el área útil del plano aprovecha mejor la tarjeta
    plan_x = card_margin_x + 22.0
    plan_y = card_top + 18.0
    plan_w = max(560.0, (total_w - card_margin_x) - plan_x - 22.0)
    plan_h = max(380.0, card_bottom - plan_y - 18.0)

    return CanvasMetrics(
        total_w=total_w,
        total_h=total_h,
        plan_x=plan_x,
        plan_y=plan_y,
        plan_w=plan_w,
        plan_h=plan_h,
        header_h=header_h,
        footer_h=footer_h,
        ui_scale=ui_scale,
        obj_scale=obj_scale,
        badge_scale=badge_scale,
        title_fs=title_fs,
        subtitle_fs=subtitle_fs,
        dim_fs=dim_fs,
        axis_fs=axis_fs,
        legend_fs=legend_fs,
    )


def render_svg_open(metrics: CanvasMetrics) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%" '
        f'viewBox="0 0 {metrics.total_w:.0f} {metrics.total_h:.0f}" '
        f'preserveAspectRatio="xMidYMid meet" '
        f'style="display:block; width:100%; height:100%; max-width:100vw; max-height:100vh; '
        f'font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif; background:#031B26;">'
    )


def render_brand_defs(metrics: CanvasMetrics) -> str:
    s = metrics.ui_scale
    return f"""
  <defs>
    <linearGradient id="chrysalis-bg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#042433"/>
      <stop offset="52%" stop-color="#07374A"/>
      <stop offset="100%" stop-color="#031A24"/>
    </linearGradient>
    <linearGradient id="chrysalis-accent" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#14B8A6"/>
      <stop offset="50%" stop-color="#2DD4BF"/>
      <stop offset="100%" stop-color="#0EA5E9"/>
    </linearGradient>
    <linearGradient id="chrysalis-wing" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#5EEAD4"/>
      <stop offset="55%" stop-color="#14B8A6"/>
      <stop offset="100%" stop-color="#0284C7"/>
    </linearGradient>
    <filter id="card-glow" x="-4%" y="-4%" width="108%" height="108%">
      <feDropShadow dx="0" dy="{2.0 * s:.1f}" stdDeviation="{4.0 * s:.1f}" flood-color="#0F766E" flood-opacity="0.32"/>
    </filter>
  </defs>
"""


def render_header_and_card(
    metrics: CanvasMetrics,
    site_name: str,
    w_m: float,
    l_m: float,
    area_sqm: float,
) -> list[str]:
    s = metrics.ui_scale
    tw = metrics.total_w
    th = metrics.total_h
    card_x = round(22.0 * s, 1)
    card_y = round(metrics.header_h + 6.0 * s, 1)
    card_w = round(tw - 2.0 * card_x, 1)
    card_h = round((th - metrics.footer_h - 6.0 * s) - card_y, 1)

    logo_x = round(28.0 * s, 1)
    logo_y = round(10.0 * s, 1)
    sep_x = round(385.0 * s, 1)
    text_x = round(408.0 * s, 1)

    title_txt = html.escape(
        f"{site_name} — Dimensionamiento de obra: {w_m:g}m × {l_m:g}m ({area_sqm:g} m²)"
    )

    logo_uri = _resolve_logo_data_uri()
    if logo_uri:
        logo_block = (
            f'<clipPath id="chrysalis-logo-clip">'
            f'<rect x="{logo_x}" y="{logo_y}" width="{round(68.0 * s, 1)}" height="{round(68.0 * s, 1)}" rx="{round(12.0 * s, 1)}"/>'
            f"</clipPath>",
            f'<image href="{logo_uri}" x="{logo_x}" y="{logo_y}" '
            f'width="{round(68.0 * s, 1)}" height="{round(68.0 * s, 1)}" '
            f'preserveAspectRatio="xMidYMid slice" clip-path="url(#chrysalis-logo-clip)"/>',
            f'<rect x="{logo_x}" y="{logo_y}" width="{round(68.0 * s, 1)}" height="{round(68.0 * s, 1)}" '
            f'rx="{round(12.0 * s, 1)}" fill="none" stroke="#5EEAD4" stroke-width="{1.5 * s:.1f}"/>',
            f'<text x="{round(logo_x + 78.0 * s, 1)}" y="{round(44.0 * s, 1)}" '
            f'font-size="{round(27.0 * s, 0):.0f}" font-weight="700" letter-spacing="1.8" fill="#F8FAFC">CHRYSALIS</text>',
            f'<text x="{round(logo_x + 79.0 * s, 1)}" y="{round(63.0 * s, 1)}" '
            f'font-size="{round(11.0 * s, 0):.0f}" font-weight="600" letter-spacing="2.6" fill="#99F6E4">NETWORK SOLUTIONS</text>',
        )
    else:
        logo_block = (
            f'<g transform="translate({logo_x},{logo_y}) scale({0.86 * s:.3f})">',
            '  <ellipse cx="52" cy="48" rx="44" ry="26" fill="#14B8A6" fill-opacity="0.09"/>',
            # Alas superiores e inferiores (2D técnico con nervaduras y nodos)
            '  <path d="M 48 36 C 24 8, 4 14, 8 36 C 11 49, 27 51, 46 44 Z" fill="url(#chrysalis-wing)" fill-opacity="0.90" stroke="#99F6E4" stroke-width="1.4"/>',
            '  <path d="M 44 38 C 28 22, 15 24, 15 35" fill="none" stroke="#ECFEFF" stroke-opacity="0.55" stroke-width="1.0" stroke-linecap="round"/>',
            '  <circle cx="21" cy="27" r="1.7" fill="#ECFEFF" fill-opacity="0.8"/>',
            '  <path d="M 46 46 C 24 50, 12 63, 21 73 C 29 81, 43 70, 48 53 Z" fill="url(#chrysalis-wing)" fill-opacity="0.80" stroke="#99F6E4" stroke-width="1.25"/>',
            '  <path d="M 44 50 C 31 55, 24 62, 27 68" fill="none" stroke="#ECFEFF" stroke-opacity="0.45" stroke-width="0.95" stroke-linecap="round"/>',
            '  <path d="M 56 36 C 80 8, 100 14, 96 36 C 93 49, 77 51, 58 44 Z" fill="url(#chrysalis-wing)" fill-opacity="0.90" stroke="#99F6E4" stroke-width="1.4"/>',
            '  <path d="M 60 38 C 76 22, 89 24, 89 35" fill="none" stroke="#ECFEFF" stroke-opacity="0.55" stroke-width="1.0" stroke-linecap="round"/>',
            '  <circle cx="83" cy="27" r="1.7" fill="#ECFEFF" fill-opacity="0.8"/>',
            '  <path d="M 58 46 C 80 50, 92 63, 83 73 C 75 81, 61 70, 56 53 Z" fill="url(#chrysalis-wing)" fill-opacity="0.80" stroke="#99F6E4" stroke-width="1.25"/>',
            '  <path d="M 60 50 C 73 55, 80 62, 77 68" fill="none" stroke="#ECFEFF" stroke-opacity="0.45" stroke-width="0.95" stroke-linecap="round"/>',
            # Mástil de antena central y aros de señal
            '  <polygon points="52,20 45,74 59,74" fill="#042433" stroke="#CCFBF1" stroke-width="1.6"/>',
            '  <line x1="47" y1="42" x2="57" y2="42" stroke="#5EEAD4" stroke-width="1.4"/>',
            '  <line x1="46" y1="56" x2="58" y2="56" stroke="#5EEAD4" stroke-width="1.4"/>',
            '  <circle cx="52" cy="18" r="3.4" fill="#5EEAD4"/>',
            '  <path d="M 43 13 Q 52 5 61 13" fill="none" stroke="#99F6E4" stroke-width="1.5" stroke-linecap="round"/>',
            '  <path d="M 38 8 Q 52 -2 66 8" fill="none" stroke="#38BDF8" stroke-opacity="0.75" stroke-width="1.2" stroke-linecap="round"/>',
            # Marca tipográfica
            '  <text x="112" y="45" font-size="32" font-weight="700" letter-spacing="2.1" fill="#F8FAFC">CHRYSALIS</text>',
            '  <text x="114" y="66" font-size="13" font-weight="600" letter-spacing="3.3" fill="#99F6E4">NETWORK SOLUTIONS</text>',
            "</g>",
        )

    parts: list[str] = [
        f'<rect x="0" y="0" width="{tw:.0f}" height="{th:.0f}" fill="url(#chrysalis-bg)"/>',
        f'<path d="M {tw * 0.74:.1f} 0 Q {tw * 0.86:.1f} {metrics.header_h * 0.72:.1f} {tw:.1f} {metrics.header_h * 0.32:.1f}" '
        f'fill="none" stroke="#14B8A6" stroke-opacity="0.22" stroke-width="{2.0 * s:.1f}"/>',
        *logo_block,
        f'<line x1="{sep_x}" y1="{round(18.0 * s, 1)}" x2="{sep_x}" y2="{round(74.0 * s, 1)}" '
        f'stroke="#38BDF8" stroke-opacity="0.45" stroke-width="{1.5 * s:.1f}"/>',
        f'<text x="{text_x}" y="{round(42.0 * s, 1)}" font-size="{metrics.title_fs}" font-weight="800" fill="#FFFFFF">{title_txt}</text>',
        f'<text x="{text_x}" y="{round(65.0 * s, 1)}" font-size="{metrics.subtitle_fs}" font-weight="500" fill="#7DD3FC">'
        f'Chrysalis NetDiagram v1 · Arquitectura funcional de red y topología lógica</text>',
        f'<rect x="{card_x}" y="{card_y}" width="{card_w}" height="{card_h}" rx="{round(16.0 * s, 1)}" '
        f'fill="#F8FAFC" stroke="#2DD4BF" stroke-width="{2.2 * s:.1f}" filter="url(#card-glow)"/>',
        f'<rect x="{metrics.plan_x:.1f}" y="{metrics.plan_y:.1f}" width="{metrics.plan_w:.1f}" height="{metrics.plan_h:.1f}" '
        f'rx="10" fill="#FFFFFF" stroke="#0F4C5C" stroke-width="1.6"/>',
    ]

    return parts


def render_footer(metrics: CanvasMetrics) -> list[str]:
    s = metrics.ui_scale
    tw = metrics.total_w
    th = metrics.total_h
    footer_top = th - metrics.footer_h
    leg_y = footer_top + round(36.0 * s, 1)
    leg_x = round(120.0 * s, 1)

    parts: list[str] = [
        f'<path d="M 0 {footer_top + 10.0 * s:.1f} L {tw * 0.62:.1f} {footer_top + 10.0 * s:.1f} '
        f'Q {tw * 0.67:.1f} {footer_top + 10.0 * s:.1f} {tw * 0.70:.1f} {footer_top + 2.0 * s:.1f} '
        f'L {tw:.1f} {footer_top + 2.0 * s:.1f}" '
        f'fill="none" stroke="url(#chrysalis-accent)" stroke-width="{1.8 * s:.1f}" stroke-opacity="0.75"/>',
    ]

    for lkey, st in LINK_STYLES.items():
        dash = f' stroke-dasharray="{st.dash}"' if st.dash else ""
        opacity = "0.75" if lkey == "wifi" else "1.0"
        line_len = 36.0 * s
        parts.append(
            f'<line x1="{leg_x:.1f}" y1="{leg_y - 4.0 * s:.1f}" x2="{leg_x + line_len:.1f}" y2="{leg_y - 4.0 * s:.1f}" '
            f'stroke="{st.color}" stroke-opacity="{opacity}" stroke-width="{3.2 * s:.1f}" stroke-linecap="round"{dash}/>'
        )
        parts.append(
            f'<text x="{leg_x + line_len + 10.0 * s:.1f}" y="{leg_y:.1f}" font-size="{metrics.legend_fs}" '
            f'font-weight="600" fill="#F1F5F9">{html.escape(st.label)}</text>'
        )
        step_x = (195.0 if lkey == "wifi" else 135.0) * s
        leg_x += step_x

    parts.append(
        f'<text x="{tw - 32.0 * s:.1f}" y="{leg_y:.1f}" font-size="12.5" font-weight="700" '
        f'letter-spacing="2.2" text-anchor="end" fill="#5EEAD4">CONECTIVIDAD  ·  SEGURIDAD  ·  INNOVACIÓN</text>'
    )

    return parts