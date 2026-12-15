import html
from collections import defaultdict
from typing import Dict, List, Tuple
from .models import CableType, Device, DeviceType, NetworkDiagram

CABLE_STYLES = {
    CableType.FIBER: {"stroke": "#0066CC", "dasharray": "none", "label": "Fibra"},
    CableType.UTP: {"stroke": "#1E8E3E", "dasharray": "none", "label": "UTP"},
    CableType.COAX: {"stroke": "#E37400", "dasharray": "8,4", "label": "Coax"},
    CableType.WIRELESS: {"stroke": "#7B1FA2", "dasharray": "3,3", "label": "RF"},
}

TIER_ORDER = {
    DeviceType.ROUTER: 0,
    DeviceType.FIREWALL: 0,
    DeviceType.SWITCH: 1,
    DeviceType.AP: 2,
    DeviceType.SERVER: 2,
    DeviceType.CAMERA: 2,
    DeviceType.TERMINAL: 2,
}


def render_svg(diagram: NetworkDiagram) -> str:
    node_w, node_h = 176, 74
    gap_x = 48
    gap_y = 110
    margin_x, margin_y = 36, 70

    tiers: Dict[int, List[Device]] = defaultdict(list)
    for dev in diagram.devices:
        tier = TIER_ORDER.get(dev.type, 1)
        tiers[tier].append(dev)

    active_tiers = [tiers[t] for t in sorted(tiers.keys()) if tiers[t]]
    max_cols = max((len(row) for row in active_tiers), default=1)
    num_rows = max(1, len(active_tiers))

    content_w = max_cols * node_w + max(0, max_cols - 1) * gap_x
    width = max(760, margin_x * 2 + content_w)
    height = margin_y + num_rows * node_h + max(0, num_rows - 1) * gap_y + 70

    coords: Dict[str, Tuple[float, float]] = {}
    for row_idx, row_devs in enumerate(active_tiers):
        row_w = len(row_devs) * node_w + max(0, len(row_devs) - 1) * gap_x
        start_x = (width - row_w) / 2.0
        y = margin_y + row_idx * (node_h + gap_y)
        for col_idx, dev in enumerate(row_devs):
            x = start_x + col_idx * (node_w + gap_x)
            coords[dev.id] = (x, y)

    area_txt = f" | Área: {diagram.site.area_sqm:g} m²" if diagram.site.area_sqm else ""
    title = html.escape(f"{diagram.site.name}{area_txt}")

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:.0f}" height="{height:.0f}" '
        f'viewBox="0 0 {width:.0f} {height:.0f}" '
        f'style="font-family: system-ui, -apple-system, sans-serif; background:#FAFAFA;">',
        f'<text x="24" y="34" font-size="16" font-weight="700" fill="#1F2937">{title}</text>',
    ]

    # 1. Enlaces
    for link in diagram.links:
        x1, y1 = coords[link.source]
        x2, y2 = coords[link.target]
        sx, sy = x1 + node_w / 2.0, y1 + node_h / 2.0
        tx, ty = x2 + node_w / 2.0, y2 + node_h / 2.0

        style = CABLE_STYLES[link.cable_type]
        dash = f' stroke-dasharray="{style["dasharray"]}"' if style["dasharray"] != "none" else ""
        parts.append(
            f'<line x1="{sx:.1f}" y1="{sy:.1f}" x2="{tx:.1f}" y2="{ty:.1f}" '
            f'stroke="{style["stroke"]}" stroke-width="3"{dash} />'
        )

        mx, my = (sx + tx) / 2.0, (sy + ty) / 2.0 - 8
        meta = [style["label"]]
        if link.speed:
            meta.append(link.speed)
        if link.length_m is not None:
            meta.append(f"{link.length_m:g}m")
        else:
            meta.append("metraje TBD")
        label_txt = html.escape(" · ".join(meta))

        box_w = max(112, len(label_txt) * 6.6 + 16)
        parts.append(
            f'<rect x="{mx - box_w / 2:.1f}" y="{my - 13:.1f}" width="{box_w:.1f}" height="18" rx="4" '
            f'fill="#FFFFFF" stroke="{style["stroke"]}" stroke-width="1" />'
        )
        parts.append(
            f'<text x="{mx:.1f}" y="{my:.1f}" font-size="11" font-weight="600" '
            f'text-anchor="middle" fill="{style["stroke"]}">{label_txt}</text>'
        )

    # 2. Dispositivos
    for dev in diagram.devices:
        x, y = coords[dev.id]
        label_str = dev.label or f"{dev.vendor} {dev.model}"
        parts.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{node_w}" height="{node_h}" rx="8" '
            f'fill="#FFFFFF" stroke="#374151" stroke-width="2" />'
        )
        parts.append(
            f'<text x="{x + node_w / 2:.1f}" y="{y + 24:.1f}" font-size="12" font-weight="700" '
            f'text-anchor="middle" fill="#111827">{html.escape(label_str)}</text>'
        )
        parts.append(
            f'<text x="{x + node_w / 2:.1f}" y="{y + 42:.1f}" font-size="11" '
            f'text-anchor="middle" fill="#4B5563">{html.escape(dev.vendor)} · {html.escape(dev.model)}</text>'
        )
        parts.append(
            f'<text x="{x + node_w / 2:.1f}" y="{y + 58:.1f}" font-size="10" '
            f'text-anchor="middle" fill="#6B7280">[{html.escape(dev.type.value)}]</text>'
        )

    # 3. Leyenda
    lx = 24.0
    ly = height - 22.0
    for _, st in CABLE_STYLES.items():
        dash = f' stroke-dasharray="{st["dasharray"]}"' if st["dasharray"] != "none" else ""
        parts.append(
            f'<line x1="{lx:.1f}" y1="{ly - 4:.1f}" x2="{lx + 24:.1f}" y2="{ly - 4:.1f}" '
            f'stroke="{st["stroke"]}" stroke-width="3"{dash} />'
        )
        parts.append(
            f'<text x="{lx + 30:.1f}" y="{ly:.1f}" font-size="11" fill="#374151">{st["label"]}</text>'
        )
        lx += 92.0

    parts.append("</svg>")
    return "\n".join(parts)