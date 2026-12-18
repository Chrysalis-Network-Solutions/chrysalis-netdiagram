from dataclasses import dataclass, field
import math
from typing import Dict, List, Literal, Optional, Tuple

from .brand_template import CanvasMetrics, compute_canvas_metrics
from .models import DeviceSpec, LinkSpec, NetworkDiagram, VerticalOrder

ResolvedDirection = Literal["horizontal", "vertical"]

CORNER_OR_ANCHOR_POSITIONS = {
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


@dataclass
class LayoutDevice:
    spec: DeviceSpec
    cx: float
    cy: float


@dataclass
class LayoutLink:
    spec: LinkSpec
    points: List[Tuple[float, float]]
    label: str
    label_pos: Optional[Tuple[float, float]] = None


@dataclass
class DiagramLayout:
    site_name: str
    width_m: float
    length_m: float
    area_sqm: float
    direction: ResolvedDirection
    vertical_order: VerticalOrder
    metrics: CanvasMetrics
    devices: Dict[str, LayoutDevice] = field(default_factory=dict)
    links: List[LayoutLink] = field(default_factory=list)

    @property
    def canvas_w(self) -> float:
        return self.metrics.total_w

    @property
    def canvas_h(self) -> float:
        return self.metrics.total_h


def _resolve_direction(diagram: NetworkDiagram, width_m: float, length_m: float) -> ResolvedDirection:
    req = diagram.layout_direction
    if req == "horizontal" or req == "vertical":
        return req
    return "horizontal" if width_m >= length_m else "vertical"


def _device_tier(dev: DeviceSpec) -> int:
    order = {
        "satellite": 0,
        "fiber_link": 0,
        "router": 1,
        "switch": 2,
        "server": 2,
        "ap": 3,
        "camera": 3,
        "terminal": 4,
    }
    return order.get(dev.type, 3)


def _group_devices_horizontal(devices: List[DeviceSpec]) -> List[List[DeviceSpec]]:
    if not devices:
        return []

    stacks: Dict[str, List[DeviceSpec]] = {}
    by_tier: Dict[int, List[DeviceSpec]] = {}

    for dev in devices:
        if dev.stack_group:
            stacks.setdefault(dev.stack_group, []).append(dev)
        else:
            t = _device_tier(dev)
            by_tier.setdefault(t, []).append(dev)

    columns: List[Tuple[int, str, List[DeviceSpec]]] = []
    for stack_name, members in stacks.items():
        members.sort(key=lambda d: (_device_tier(d), d.label.lower()))
        min_tier = min(_device_tier(d) for d in members)
        columns.append((min_tier, f"0_{stack_name.lower()}", members))

    for tier_num, members in by_tier.items():
        members.sort(key=lambda d: (d.zone.lower(), d.label.lower()))
        if tier_num >= 3 and len(members) >= 4:
            half = (len(members) + 1) // 2
            columns.append((tier_num, f"1_perim_a_{tier_num}", members[:half]))
            columns.append((tier_num, f"1_perim_b_{tier_num}", members[half:]))
        else:
            columns.append((tier_num, f"1_tier_{tier_num}", members))

    columns.sort(key=lambda item: (item[0], item[1]))
    return [grp for _, _, grp in columns]


def _group_devices_vertical(
    devices: List[DeviceSpec],
    links: List[LinkSpec],
    vertical_order: VerticalOrder,
) -> List[List[DeviceSpec]]:
    if not devices:
        return []

    stacks: Dict[str, List[DeviceSpec]] = {}
    non_stack: List[DeviceSpec] = []

    for dev in devices:
        if dev.stack_group:
            stacks.setdefault(dev.stack_group, []).append(dev)
        else:
            non_stack.append(dev)

    layers: List[Tuple[int, str, List[DeviceSpec]]] = []
    for stack_name, members in stacks.items():
        members.sort(key=lambda d: (_device_tier(d), d.label.lower()))
        min_tier = min(_device_tier(d) for d in members)
        layers.append((min_tier, f"0_{stack_name.lower()}", members))

    switches = [d for d in non_stack if d.type == "switch"]
    edge_devs = [d for d in non_stack if _device_tier(d) >= 3]
    other_devs = [d for d in non_stack if d.type != "switch" and _device_tier(d) < 3]

    if len(switches) >= 2 and edge_devs:
        sw_ids = {s.id for s in switches}
        edge_by_id = {e.id: e for e in edge_devs}
        children_by_sw: Dict[str, List[DeviceSpec]] = {s.id: [] for s in switches}
        assigned_edges: set[str] = set()

        for lk in links:
            if lk.source in sw_ids and lk.target in edge_by_id and lk.target not in assigned_edges:
                children_by_sw[lk.source].append(edge_by_id[lk.target])
                assigned_edges.add(lk.target)
            elif lk.target in sw_ids and lk.source in edge_by_id and lk.source not in assigned_edges:
                children_by_sw[lk.target].append(edge_by_id[lk.source])
                assigned_edges.add(lk.source)

        for idx_o, odev in enumerate(other_devs):
            layers.append((_device_tier(odev), f"0_other_{idx_o}", [odev]))

        switches_sorted = sorted(switches, key=lambda s: (s.zone.lower(), s.label.lower()))
        for s_idx, sw in enumerate(switches_sorted):
            row_members = [sw] + sorted(children_by_sw[sw.id], key=lambda e: e.label.lower())
            layers.append((2 + s_idx, f"1_mirror_{s_idx}", row_members))

        unassigned = [e for e in edge_devs if e.id not in assigned_edges]
        if unassigned:
            layers.append((2 + len(switches_sorted), "2_unassigned", unassigned))
    else:
        by_tier: Dict[int, List[DeviceSpec]] = {}
        for dev in non_stack:
            t = _device_tier(dev)
            by_tier.setdefault(t, []).append(dev)

        for tier_num, members in by_tier.items():
            members.sort(key=lambda d: (d.zone.lower(), d.label.lower()))
            if tier_num == 3:
                cams = [d for d in members if d.type == "camera"]
                aps = [d for d in members if d.type != "camera"]
                if cams and aps:
                    layers.append((tier_num, f"1_tier_{tier_num}_a_cam", cams))
                    layers.append((tier_num, f"1_tier_{tier_num}_b_ap", aps))
                    continue
            if tier_num >= 3 and len(members) >= 6:
                half = (len(members) + 1) // 2
                layers.append((tier_num, f"1_perim_top_{tier_num}", members[:half]))
                layers.append((tier_num, f"1_perim_bot_{tier_num}", members[half:]))
            else:
                layers.append((tier_num, f"1_tier_{tier_num}", members))

    layers.sort(key=lambda item: (item[0], item[1]))
    ordered_layers = [grp for _, _, grp in layers]

    if vertical_order == "bottom_up":
        ordered_layers.reverse()

    return ordered_layers


def _validate_orthogonal_order(
    ordered_groups: List[List[DeviceSpec]],
    layout_devices: Dict[str, LayoutDevice],
    direction: ResolvedDirection,
    vertical_order: VerticalOrder,
) -> None:
    if len(ordered_groups) <= 1:
        return

    for idx in range(len(ordered_groups) - 1):
        curr_grp = [d for d in ordered_groups[idx] if d.id in layout_devices]
        next_grp = [d for d in ordered_groups[idx + 1] if d.id in layout_devices]
        if not curr_grp or not next_grp:
            continue
        if direction == "horizontal":
            curr_x = sum(layout_devices[d.id].cx for d in curr_grp) / len(curr_grp)
            next_x = sum(layout_devices[d.id].cx for d in next_grp) / len(next_grp)
            if not (next_x > curr_x + 1.0):
                raise ValueError(
                    f"Validación ortogonal horizontal fallida entre nivel {idx} ({curr_x:.1f}) y {idx + 1} ({next_x:.1f})."
                )
        else:
            curr_y = sum(layout_devices[d.id].cy for d in curr_grp) / len(curr_grp)
            next_y = sum(layout_devices[d.id].cy for d in next_grp) / len(next_grp)
            if not (next_y > curr_y + 1.0):
                raise ValueError(
                    f"Validación ortogonal vertical ({vertical_order}) fallida entre fila {idx} ({curr_y:.1f}) y {idx + 1} ({next_y:.1f})."
                )


def _format_link_label(link: LinkSpec) -> str:
    kind_map = {
        "utp": "UTP",
        "fiber": "Fibra",
        "coax": "Coax",
        "wifi": "Wi-Fi",
    }
    kind_txt = kind_map.get(link.link_type, link.link_type.upper())
    if link.length_m is not None and link.length_m > 0:
        return f"{kind_txt} · {link.length_m:g}m"
    return kind_txt


def _build_orthogonal_points(
    p1: Tuple[float, float],
    p2: Tuple[float, float],
    direction: ResolvedDirection,
    lane_offset: float,
) -> List[Tuple[float, float]]:
    x1, y1 = p1
    x2, y2 = p2

    if abs(x1 - x2) < 1.0 or abs(y1 - y2) < 1.0:
        return [(x1, y1), (x2, y2)]

    if direction == "horizontal":
        mid_x = ((x1 + x2) * 0.5) + (lane_offset * 1.45)
        return [(x1, y1), (mid_x, y1), (mid_x, y2), (x2, y2)]

    mid_y = ((y1 + y2) * 0.5) + (lane_offset * 1.85)
    return [(x1, y1), (x1, mid_y), (x2, mid_y), (x2, y2)]


def _boxes_overlap(
    a: Tuple[float, float, float, float],
    b: Tuple[float, float, float, float],
) -> float:
    ax0, ay0, ax1, ay1 = a
    bx0, by0, bx1, by1 = b
    iw = max(0.0, min(ax1, bx1) - max(ax0, bx0))
    ih = max(0.0, min(ay1, by1) - max(ay0, by0))
    return iw * ih


def _point_to_segment_dist(
    px: float,
    py: float,
    a: Tuple[float, float],
    b: Tuple[float, float],
) -> float:
    ax, ay = a
    bx, by = b
    dx = bx - ax
    dy = by - ay
    len_sq = dx * dx + dy * dy
    if len_sq <= 1e-6:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / len_sq))
    proj_x = ax + t * dx
    proj_y = ay + t * dy
    return math.hypot(px - proj_x, py - proj_y)


def _build_device_obstacle_boxes(
    layout_devices: Dict[str, LayoutDevice],
    obj_scale: float,
    badge_scale: float,
) -> List[Tuple[float, float, float, float]]:
    boxes: List[Tuple[float, float, float, float]] = []
    icon_half = 20.0 * obj_scale + 6.0
    pill_h = 17.0 * badge_scale + 6.0

    for ld in layout_devices.values():
        boxes.append((
            ld.cx - icon_half,
            ld.cy - icon_half,
            ld.cx + icon_half,
            ld.cy + icon_half,
        ))
        d_w = max(58.0, len(ld.spec.label) * 6.2 + 12.0) * badge_scale + 8.0
        pill_y = ld.cy + 18.0 * obj_scale
        boxes.append((
            ld.cx - d_w * 0.5,
            pill_y - 3.0,
            ld.cx + d_w * 0.5,
            pill_y + pill_h,
        ))
    return boxes


def _label_anchor_and_pos(
    points: List[Tuple[float, float]],
    label: str,
    placed_boxes: List[Tuple[float, float, float, float]],
    bounds: Tuple[float, float, float, float],
    badge_scale: float = 1.0,
) -> Tuple[float, float]:
    if len(points) >= 4:
        ax, ay = points[1]
        bx, by = points[2]
        cx, cy = (ax + bx) * 0.5, (ay + by) * 0.5
    elif len(points) >= 2:
        ax, ay = points[0]
        bx, by = points[-1]
        cx, cy = (ax + bx) * 0.5, (ay + by) * 0.5
    else:
        cx, cy = 0.0, 0.0

    box_w = max(68.0, len(label) * 6.2 + 14.0) * badge_scale
    box_h = 18.0 * badge_scale
    pad_x = 7.0
    pad_y = 5.0

    b_min_x, b_min_y, b_max_x, b_max_y = bounds
    cx = max(b_min_x + box_w * 0.5 + 4.0, min(b_max_x - box_w * 0.5 - 4.0, cx))
    cy = max(b_min_y + box_h * 0.5 + 4.0, min(b_max_y - box_h * 0.5 - 4.0, cy))

    candidates: List[Tuple[float, float]] = [(cx, cy)]
    for ring in (1, 2, 3, 4, 5):
        dy = 22.0 * ring
        dx = 54.0 * ring
        candidates.extend([
            (cx, cy - dy),
            (cx, cy + dy),
            (cx - dx, cy),
            (cx + dx, cy),
            (cx - dx * 0.75, cy - dy * 0.8),
            (cx + dx * 0.75, cy - dy * 0.8),
            (cx - dx * 0.75, cy + dy * 0.8),
            (cx + dx * 0.75, cy + dy * 0.8),
        ])

    best_pos: Optional[Tuple[float, float]] = None
    best_score = float("inf")

    for cand_x, cand_y in candidates:
        clamped_x = max(b_min_x + box_w * 0.5 + 4.0, min(b_max_x - box_w * 0.5 - 4.0, cand_x))
        clamped_y = max(b_min_y + box_h * 0.5 + 4.0, min(b_max_y - box_h * 0.5 - 4.0, cand_y))

        rect = (
            clamped_x - box_w * 0.5 - pad_x,
            clamped_y - box_h * 0.5 - pad_y,
            clamped_x + box_w * 0.5 + pad_x,
            clamped_y + box_h * 0.5 + pad_y,
        )
        overlap_sum = sum(_boxes_overlap(rect, obs) for obs in placed_boxes)

        seg_penalty = 0.0
        for s_idx in range(len(points) - 1):
            d = _point_to_segment_dist(clamped_x, clamped_y, points[s_idx], points[s_idx + 1])
            if d < 12.0:
                seg_penalty += (12.0 - d) * 15.0

        move_dist = math.hypot(clamped_x - cx, clamped_y - cy) * 0.05
        score = overlap_sum * 100.0 + seg_penalty + move_dist

        if overlap_sum == 0.0 and seg_penalty == 0.0:
            placed_boxes.append(rect)
            return (clamped_x, clamped_y)

        if score < best_score:
            best_score = score
            best_pos = (clamped_x, clamped_y)

    final_x, final_y = best_pos if best_pos is not None else (cx, cy)
    placed_boxes.append((
        final_x - box_w * 0.5 - pad_x,
        final_y - box_h * 0.5 - pad_y,
        final_x + box_w * 0.5 + pad_x,
        final_y + box_h * 0.5 + pad_y,
    ))
    return (final_x, final_y)


def _anchor_base_coords(
    pos: str,
    plan_x: float,
    plan_y: float,
    plan_w: float,
    plan_h: float,
    pad_x: float,
    pad_y: float,
    stack_center: Optional[Tuple[float, float]],
) -> Tuple[float, float]:
    left_x = plan_x + pad_x + 24.0
    right_x = plan_x + plan_w - pad_x - 24.0
    top_y = plan_y + pad_y + 18.0
    bot_y = plan_y + plan_h - pad_y - 34.0
    mid_x = plan_x + plan_w * 0.5
    mid_y = plan_y + plan_h * 0.5

    if pos == "top_left":
        return (left_x, top_y)
    if pos == "top_right":
        return (right_x, top_y)
    if pos == "bottom_left":
        return (left_x, bot_y)
    if pos == "bottom_right":
        return (right_x, bot_y)
    if pos == "center":
        return (mid_x, mid_y)
    if pos == "top":
        return (mid_x, top_y)
    if pos == "bottom":
        return (mid_x, bot_y)
    if pos == "left":
        return (left_x, mid_y)
    if pos == "right":
        return (right_x, mid_y)
    if pos == "near_stack":
        if stack_center is not None:
            sx, sy = stack_center
            return (min(right_x, sx + 78.0), sy)
        return (mid_x * 0.65, mid_y)
    return (mid_x, mid_y)


def build_single_floor_layout(diagram: NetworkDiagram) -> DiagramLayout:
    width_m = float(diagram.site.width_m or 30.0)
    length_m = float(diagram.site.length_m or 20.0)
    area_sqm = float(diagram.site.area_sqm or round(width_m * length_m, 1))
    direction = _resolve_direction(diagram, width_m, length_m)
    vertical_order: VerticalOrder = diagram.vertical_order

    metrics = compute_canvas_metrics(
        w_m=width_m,
        l_m=length_m,
        area_sqm=area_sqm,
        num_devs=len(diagram.devices),
        zones_count=len({d.zone for d in diagram.devices}) or 1,
        floors_count=1,
    )

    plan_x = metrics.plan_x
    plan_y = metrics.plan_y
    plan_w = metrics.plan_w
    plan_h = metrics.plan_h

    anchored_devs = [
        d for d in diagram.devices if d.position in CORNER_OR_ANCHOR_POSITIONS
    ]
    unanchored_devs = [
        d for d in diagram.devices if d.position not in CORNER_OR_ANCHOR_POSITIONS
    ]

    groups = (
        _group_devices_horizontal(unanchored_devs)
        if direction == "horizontal"
        else _group_devices_vertical(unanchored_devs, diagram.links, vertical_order)
    )
    layout_devices: Dict[str, LayoutDevice] = {}

    inner_pad_x = 56.0 * metrics.badge_scale
    inner_pad_y = 48.0 * metrics.badge_scale
    usable_w = max(120.0, plan_w - 2.0 * inner_pad_x)
    usable_h = max(120.0, plan_h - 2.0 * inner_pad_y)

    if groups:
        num_groups = len(groups)
        if direction == "horizontal":
            step_x = usable_w / num_groups
            for g_idx, grp in enumerate(groups):
                gx = plan_x + inner_pad_x + (g_idx + 0.5) * step_x
                count = len(grp)
                is_stack = count > 1 and all(
                    d.stack_group and d.stack_group == grp[0].stack_group for d in grp
                )
                if is_stack:
                    stack_gap = 46.0 * metrics.obj_scale
                    total_stack_h = stack_gap * (count - 1)
                    start_y = (plan_y + plan_h * 0.5) - (total_stack_h * 0.5)
                    for d_idx, dev in enumerate(grp):
                        layout_devices[dev.id] = LayoutDevice(
                            spec=dev, cx=gx, cy=start_y + d_idx * stack_gap
                        )
                else:
                    step_y = usable_h / max(1, count)
                    for d_idx, dev in enumerate(grp):
                        gy = (
                            plan_y + plan_h * 0.5
                            if count == 1
                            else plan_y + inner_pad_y + (d_idx + 0.5) * step_y
                        )
                        layout_devices[dev.id] = LayoutDevice(spec=dev, cx=gx, cy=gy)
        else:
            step_y = usable_h / num_groups
            for g_idx, grp in enumerate(groups):
                gy = plan_y + inner_pad_y + (g_idx + 0.5) * step_y
                count = len(grp)
                is_stack = count > 1 and all(
                    d.stack_group and d.stack_group == grp[0].stack_group for d in grp
                )
                if is_stack:
                    gx = plan_x + plan_w * 0.5
                    stack_gap = 46.0 * metrics.obj_scale
                    total_stack_h = stack_gap * (count - 1)
                    max_allowed_start = (
                        plan_y + plan_h - 28.0 * metrics.obj_scale - total_stack_h
                    )
                    min_allowed_start = plan_y + 24.0 * metrics.obj_scale
                    start_y = max(
                        min_allowed_start, min(max_allowed_start, gy - total_stack_h * 0.5)
                    )
                    for d_idx, dev in enumerate(grp):
                        layout_devices[dev.id] = LayoutDevice(
                            spec=dev, cx=gx, cy=start_y + d_idx * stack_gap
                        )
                else:
                    step_x = usable_w / max(1, count)
                    for d_idx, dev in enumerate(grp):
                        gx = (
                            plan_x + plan_w * 0.5
                            if count == 1
                            else plan_x + inner_pad_x + (d_idx + 0.5) * step_x
                        )
                        layout_devices[dev.id] = LayoutDevice(spec=dev, cx=gx, cy=gy)

        _validate_orthogonal_order(groups, layout_devices, direction, vertical_order)

    # Colocar dispositivos con ancla espacial explícita (esquinas, centro, near_stack, etc.)
    stack_devs = [ld for ld in layout_devices.values() if ld.spec.stack_group]
    if not stack_devs:
        stack_devs = [
            ld for ld in layout_devices.values() if ld.spec.type in {"router", "server", "switch"}
        ]
    stack_center: Optional[Tuple[float, float]] = None
    if stack_devs:
        stack_center = (
            sum(ld.cx for ld in stack_devs) / len(stack_devs),
            sum(ld.cy for ld in stack_devs) / len(stack_devs),
        )

    anchor_counts: Dict[str, int] = {}
    for dev in anchored_devs:
        pos = str(dev.position)
        bx, by = _anchor_base_coords(
            pos=pos,
            plan_x=plan_x,
            plan_y=plan_y,
            plan_w=plan_w,
            plan_h=plan_h,
            pad_x=inner_pad_x,
            pad_y=inner_pad_y,
            stack_center=stack_center,
        )
        seen_a = anchor_counts.get(pos, 0)
        anchor_counts[pos] = seen_a + 1
        offset_step = seen_a * 42.0 * metrics.badge_scale
        cx = max(plan_x + 36.0, min(plan_x + plan_w - 36.0, bx + offset_step * 0.6))
        cy = max(plan_y + 32.0, min(plan_y + plan_h - 42.0, by + offset_step))
        layout_devices[dev.id] = LayoutDevice(spec=dev, cx=cx, cy=cy)

    layout_links: List[LayoutLink] = []
    placed_boxes: List[Tuple[float, float, float, float]] = _build_device_obstacle_boxes(
        layout_devices,
        obj_scale=metrics.obj_scale,
        badge_scale=metrics.badge_scale,
    )
    plan_bounds = (plan_x, plan_y, plan_x + plan_w, plan_y + plan_h)

    label_counts: Dict[str, int] = {}

    for idx, link in enumerate(diagram.links):
        src_dev = layout_devices.get(link.source)
        dst_dev = layout_devices.get(link.target)
        if not src_dev or not dst_dev:
            continue

        lane_step = ((idx % 7) - 3) * 14.0
        pts = _build_orthogonal_points(
            (src_dev.cx, src_dev.cy),
            (dst_dev.cx, dst_dev.cy),
            direction=direction,
            lane_offset=lane_step,
        )
        lbl = _format_link_label(link)
        has_explicit_len = link.length_m is not None and link.length_m > 0
        seen_lbl = label_counts.get(lbl, 0)
        label_counts[lbl] = seen_lbl + 1

        if not has_explicit_len and seen_lbl >= 3:
            l_pos = None
        else:
            l_pos = _label_anchor_and_pos(
                pts,
                lbl,
                placed_boxes,
                bounds=plan_bounds,
                badge_scale=metrics.badge_scale,
            )

        layout_links.append(
            LayoutLink(
                spec=link,
                points=pts,
                label=lbl,
                label_pos=l_pos,
            )
        )

    return DiagramLayout(
        site_name=diagram.site.name,
        width_m=width_m,
        length_m=length_m,
        area_sqm=area_sqm,
        direction=direction,
        vertical_order=vertical_order,
        metrics=metrics,
        devices=layout_devices,
        links=layout_links,
    )