from html import escape
from pathlib import Path
from typing import Optional, Union

from .brand_template import (
    LINK_STYLES,
    render_brand_defs,
    render_footer,
    render_header_and_card,
    render_svg_open,
)
from .layout import DiagramLayout, build_single_floor_layout
from .models import NetworkDiagram


def _render_device_icon(dtype: str, cx: float, cy: float, scale: float = 1.0) -> str:
    s = scale
    if dtype == "camera":
        return (
            f'<g transform="translate({cx:.1f},{cy:.1f}) scale({s:.3f})">'
            f'<rect x="-13" y="-8" width="20" height="15" rx="3" fill="#1e293b" stroke="#0f172a" stroke-width="1.5"/>'
            f'<polygon points="7,-4 15,-8 15,7 7,3" fill="#334155" stroke="#0f172a" stroke-width="1.5"/>'
            f'<circle cx="-4" cy="-0.5" r="3.5" fill="#38bdf8"/>'
            f"</g>"
        )
    if dtype == "ap":
        return (
            f'<g transform="translate({cx:.1f},{cy:.1f}) scale({s:.3f})">'
            f'<circle cx="0" cy="0" r="13" fill="#0f766e" stroke="#115e59" stroke-width="1.5"/>'
            f'<path d="M -7,-2 A 9,9 0 0 1 7,-2" fill="none" stroke="#ffffff" stroke-width="1.8" stroke-linecap="round"/>'
            f'<circle cx="0" cy="4" r="2.2" fill="#ffffff"/>'
            f"</g>"
        )
    if dtype == "router":
        return (
            f'<g transform="translate({cx:.1f},{cy:.1f}) scale({s:.3f})">'
            f'<rect x="-15" y="-9" width="30" height="18" rx="4" fill="#1d4ed8" stroke="#1e3a8a" stroke-width="1.5"/>'
            f'<circle cx="-7" cy="0" r="2.2" fill="#93c5fd"/>'
            f'<circle cx="0" cy="0" r="2.2" fill="#93c5fd"/>'
            f'<circle cx="7" cy="0" r="2.2" fill="#93c5fd"/>'
            f"</g>"
        )
    if dtype == "switch":
        return (
            f'<g transform="translate({cx:.1f},{cy:.1f}) scale({s:.3f})">'
            f'<rect x="-16" y="-8" width="32" height="16" rx="3" fill="#0369a1" stroke="#0c4a6e" stroke-width="1.5"/>'
            f'<rect x="-11" y="-3" width="4" height="6" fill="#bae6fd"/>'
            f'<rect x="-4" y="-3" width="4" height="6" fill="#bae6fd"/>'
            f'<rect x="3" y="-3" width="4" height="6" fill="#bae6fd"/>'
            f'<rect x="10" y="-3" width="4" height="6" fill="#bae6fd"/>'
            f"</g>"
        )
    if dtype == "server":
        return (
            f'<g transform="translate({cx:.1f},{cy:.1f}) scale({s:.3f})">'
            f'<rect x="-12" y="-13" width="24" height="26" rx="3" fill="#312e81" stroke="#1e1b4b" stroke-width="1.5"/>'
            f'<line x1="-7" y1="-6" x2="7" y2="-6" stroke="#a5b4fc" stroke-width="2"/>'
            f'<line x1="-7" y1="1" x2="7" y2="1" stroke="#a5b4fc" stroke-width="2"/>'
            f'<circle cx="6" cy="8" r="2" fill="#34d399"/>'
            f"</g>"
        )
    if dtype == "satellite":
        return (
            f'<g transform="translate({cx:.1f},{cy:.1f}) scale({s:.3f})">'
            f'<path d="M -12,6 A 14,14 0 0 1 12,6 Z" fill="#0284c7" stroke="#0369a1" stroke-width="1.5"/>'
            f'<line x1="0" y1="-8" x2="7" y2="-16" stroke="#0f172a" stroke-width="1.8"/>'
            f'<circle cx="7" cy="-16" r="2.5" fill="#f59e0b"/>'
            f"</g>"
        )
    if dtype == "fiber_link":
        return (
            f'<g transform="translate({cx:.1f},{cy:.1f}) scale({s:.3f})">'
            f'<rect x="-14" y="-8" width="28" height="16" rx="4" fill="#92400e" stroke="#78350f" stroke-width="1.5"/>'
            f'<circle cx="-5" cy="0" r="2.5" fill="#fde68a"/>'
            f'<circle cx="5" cy="0" r="2.5" fill="#fde68a"/>'
            f"</g>"
        )
    return (
        f'<g transform="translate({cx:.1f},{cy:.1f}) scale({s:.3f})">'
        f'<rect x="-13" y="-10" width="26" height="20" rx="4" fill="#334155" stroke="#0f172a" stroke-width="1.5"/>'
        f'<circle cx="0" cy="0" r="3" fill="#e2e8f0"/>'
        f"</g>"
    )


def render_diagram_svg_from_layout(layout: DiagramLayout) -> str:
    metrics = layout.metrics
    parts: list[str] = [
        render_svg_open(metrics),
        render_brand_defs(metrics),
    ]
    parts.extend(
        render_header_and_card(
            metrics=metrics,
            site_name=layout.site_name,
            w_m=layout.width_m,
            l_m=layout.length_m,
            area_sqm=layout.area_sqm,
        )
    )

    # Cableado y enlaces ortogonales (sin cajas de zona)
    for ll in layout.links:
        st = LINK_STYLES.get(ll.spec.link_type)
        color = st.color if st else "#2563eb"
        dash = f' stroke-dasharray="{st.dash}"' if (st and st.dash) else ""
        pts_str = " ".join(f"{x:.1f},{y:.1f}" for x, y in ll.points)
        parts.append(
            f'<polyline points="{pts_str}" fill="none" stroke="{color}" '
            f'stroke-width="{2.2 * metrics.badge_scale:.2f}" stroke-linejoin="round"{dash}/>'
        )

    # Etiquetas de enlaces con separación anti-colisión
    for ll in layout.links:
        if not ll.label_pos:
            continue
        lx, ly = ll.label_pos
        st = LINK_STYLES.get(ll.spec.link_type)
        color = st.color if st else "#2563eb"
        lbl_w = max(68.0, len(ll.label) * 6.2 + 14.0) * metrics.badge_scale
        lbl_h = 18.0 * metrics.badge_scale
        parts.append(
            f'<rect x="{lx - lbl_w * 0.5:.1f}" y="{ly - lbl_h * 0.5:.1f}" '
            f'width="{lbl_w:.1f}" height="{lbl_h:.1f}" '
            f'rx="8" fill="#ffffff" stroke="{color}" stroke-width="1.2"/>'
        )
        parts.append(
            f'<text x="{lx:.1f}" y="{ly + 3.8:.1f}" fill="#0f172a" '
            f'font-size="{10.2 * metrics.badge_scale:.1f}" font-weight="600" '
            f'text-anchor="middle">{escape(ll.label)}</text>'
        )

    # Dispositivos y etiquetas de nombre
    for ld in layout.devices.values():
        parts.append(_render_device_icon(ld.spec.type, ld.cx, ld.cy, scale=metrics.obj_scale))
        d_txt = escape(ld.spec.label)
        d_w = max(58.0, len(d_txt) * 6.2 + 12.0) * metrics.badge_scale
        pill_y = ld.cy + 18.0 * metrics.obj_scale
        parts.append(
            f'<rect x="{ld.cx - d_w * 0.5:.1f}" y="{pill_y:.1f}" '
            f'width="{d_w:.1f}" height="{17.0 * metrics.badge_scale:.1f}" '
            f'rx="5" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.1"/>'
        )
        parts.append(
            f'<text x="{ld.cx:.1f}" y="{pill_y + 12.0 * metrics.badge_scale:.1f}" fill="#0f172a" '
            f'font-size="{10.5 * metrics.badge_scale:.1f}" font-weight="600" text-anchor="middle">{d_txt}</text>'
        )

    parts.extend(render_footer(metrics))
    parts.append("</svg>")
    return "\n".join(parts)


def render_diagram_svg(diagram: NetworkDiagram) -> str:
    layout = build_single_floor_layout(diagram)
    return render_diagram_svg_from_layout(layout)


def save_diagram_svg(diagram: NetworkDiagram, output_path: Union[str, Path]) -> Path:
    svg_content = render_diagram_svg(diagram)
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(svg_content, encoding="utf-8")
    return out


def render_svgs_by_floor(
    diagram: NetworkDiagram,
    output_prefix: Optional[Union[str, Path]] = None,
) -> dict[int, str]:
    svg_content = render_diagram_svg(diagram)
    if output_prefix is not None:
        save_diagram_svg(diagram, output_prefix)
    return {1: svg_content}