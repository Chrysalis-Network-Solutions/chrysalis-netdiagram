from dataclasses import dataclass, field
import math
import re
from typing import Any, Dict, List, Optional, Tuple

from .models import LayoutDirection, VerticalOrder
from .topology_kb import select_relevant_topics

ALLOWED_DEVICE_TYPES = {
    "router",
    "switch",
    "ap",
    "camera",
    "server",
    "terminal",
    "satellite",
    "fiber_link",
}

ALLOWED_LINK_TYPES = {"utp", "fiber", "coax", "wifi"}

ALLOWED_POSITIONS = {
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

POSITION_ALIASES = {
    "top_left": "top_left",
    "top-left": "top_left",
    "upper_left": "top_left",
    "esquina_superior_izquierda": "top_left",
    "top_right": "top_right",
    "top-right": "top_right",
    "upper_right": "top_right",
    "esquina_superior_derecha": "top_right",
    "bottom_left": "bottom_left",
    "bottom-left": "bottom_left",
    "lower_left": "bottom_left",
    "esquina_inferior_izquierda": "bottom_left",
    "bottom_right": "bottom_right",
    "bottom-right": "bottom_right",
    "lower_right": "bottom_right",
    "esquina_inferior_derecha": "bottom_right",
    "center": "center",
    "centre": "center",
    "centro": "center",
    "near_stack": "near_stack",
    "near-stack": "near_stack",
    "at_stack": "near_stack",
    "stack": "near_stack",
    "top": "top",
    "arriba": "top",
    "bottom": "bottom",
    "abajo": "bottom",
    "left": "left",
    "izquierda": "left",
    "right": "right",
    "derecha": "right",
}


def _normalize_position(raw_pos: Any) -> Optional[str]:
    if not isinstance(raw_pos, str):
        return None
    key = raw_pos.strip().lower().replace(" ", "_")
    mapped = POSITION_ALIASES.get(key, key)
    return mapped if mapped in ALLOWED_POSITIONS else None


@dataclass
class FirewallContext:
    prompt: str
    active_topics: List[str] = field(default_factory=list)
    applied_rules: List[str] = field(default_factory=list)

    def hit(self, rule_code: str) -> None:
        if rule_code not in self.applied_rules:
            self.applied_rules.append(rule_code)


def _infer_orientation_hints(prompt: str) -> Tuple[Optional[LayoutDirection], Optional[VerticalOrder]]:
    p = prompt.lower()
    bottom_up_terms = (
        "abajo hacia arriba",
        "abajo a arriba",
        "de abajo hacia arriba",
        "de abajo a arriba",
        "bottom up",
        "bottom-up",
        "ascendente",
        "hacia arriba",
        "en la base",
    )
    top_down_terms = (
        "arriba hacia abajo",
        "arriba a abajo",
        "de arriba hacia abajo",
        "de arriba a abajo",
        "top down",
        "top-down",
        "descendente",
    )
    horizontal_terms = (
        "horizontal",
        "izquierda a derecha",
        "izq a der",
        "left to right",
    )
    vertical_terms = (
        "vertical",
        "jerarquico",
        "jerárquico",
        "espejo",
    )

    v_order: Optional[VerticalOrder] = None
    if any(t in p for t in bottom_up_terms):
        v_order = "bottom_up"
    elif any(t in p for t in top_down_terms):
        v_order = "top_down"

    if v_order is not None or any(t in p for t in vertical_terms):
        return "vertical", v_order
    if any(t in p for t in horizontal_terms):
        return "horizontal", None
    return None, None


def _normalize_device_type(raw_type: Any, dev_id: str, label: str, ctx: FirewallContext) -> str:
    hint = f"{dev_id} {label}".lower()
    raw_clean = str(raw_type or "terminal").strip().lower()

    if any(k in hint for k in ("nvr", "grabador", "dvr")):
        if raw_clean != "server":
            ctx.hit("R10_NVR_AS_SERVER")
        return "server"

    if any(k in hint for k in ("modem", "módem", "ont", "gateway")) and raw_clean in ("terminal", ""):
        ctx.hit("R10_MODEM_AS_ROUTER")
        return "router"

    aliases = {
        "access_point": "ap",
        "access point": "ap",
        "wifi_ap": "ap",
        "camara": "camera",
        "cámara": "camera",
        "cctv": "camera",
        "ip_camera": "camera",
        "servidor": "server",
        "modem": "router",
        "módem": "router",
        "pc": "terminal",
        "workstation": "terminal",
        "satelite": "satellite",
        "satélite": "satellite",
        "starlink": "satellite",
        "fibra": "fiber_link",
        "olt": "fiber_link",
    }
    mapped = aliases.get(raw_clean, raw_clean)
    return mapped if mapped in ALLOWED_DEVICE_TYPES else "terminal"


def _normalize_link_type(raw_type: Any) -> str:
    val = str(raw_type or "utp").strip().lower()
    aliases = {
        "ethernet": "utp",
        "cat5e": "utp",
        "cat6": "utp",
        "cat6a": "utp",
        "fiber_optic": "fiber",
        "optical": "fiber",
        "fibra": "fiber",
        "coaxial": "coax",
        "wireless": "wifi",
        "wi-fi": "wifi",
    }
    mapped = aliases.get(val, val)
    return mapped if mapped in ALLOWED_LINK_TYPES else "utp"


def _extract_requested_counts(prompt: str) -> Dict[str, List[Tuple[int, str]]]:
    """Detecta conteos explícitos como '5 camaras por UTP', '2 camaras coaxil', '4 APs'."""
    p = prompt.lower()
    results: Dict[str, List[Tuple[int, str]]] = {"camera": [], "ap": [], "terminal": []}

    for match in re.finditer(r"\b(\d+)\s+(camaras?|cámaras?)\b([^\n.;]*)", p):
        qty = int(match.group(1))
        tail = match.group(3)
        ltype = (
            "coax"
            if any(k in tail for k in ("coax", "coaxil"))
            else ("wifi" if "wifi" in tail or "inalamb" in tail else "utp")
        )
        if 1 <= qty <= 24:
            results["camera"].append((qty, ltype))

    for match in re.finditer(r"\b(\d+)\s+(aps?|access\s*points?)\b([^\n.;]*)", p):
        qty = int(match.group(1))
        tail = match.group(3)
        ltype = "wifi" if any(k in tail for k in ("mesh", "wifi", "wi-fi", "inalamb")) else "utp"
        if 1 <= qty <= 24:
            results["ap"].append((qty, ltype))

    for match in re.finditer(r"\b(\d+)\s+(terminales?|pcs?|equipos?)\b([^\n.;]*)", p):
        qty = int(match.group(1))
        if 1 <= qty <= 24:
            results["terminal"].append((qty, "utp"))

    return results


# --- CADENA 10: Sanitización dura de entidades ---
def _chain_10_sanitize_entities(
    raw_devices: List[Any],
    raw_links: List[Any],
    ctx: FirewallContext,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    devices: List[Dict[str, Any]] = []
    seen_ids: set[str] = set()

    for idx, item in enumerate(raw_devices):
        if not isinstance(item, dict):
            continue
        base_id = str(item.get("id") or f"dev_{idx + 1}").strip()
        dev_id = base_id
        suffix = 2
        while dev_id in seen_ids:
            dev_id = f"{base_id}_{suffix}"
            suffix += 1
        seen_ids.add(dev_id)

        label = str(item.get("label") or item.get("name") or dev_id).strip()
        zone = str(item.get("zone") or "General").strip() or "General"
        stack_raw = item.get("stack_group")
        stack_group = (
            str(stack_raw).strip()
            if stack_raw not in (None, "", "null", "None")
            else None
        )
        dtype = _normalize_device_type(item.get("type"), dev_id, label, ctx)
        position = _normalize_position(item.get("position"))

        devices.append(
            {
                "id": dev_id,
                "label": label,
                "type": dtype,
                "zone": zone,
                "floor_level": 1,
                "stack_group": stack_group,
                "position": position,
            }
        )

    links: List[Dict[str, Any]] = []
    for item in raw_links:
        if not isinstance(item, dict):
            continue
        src = str(item.get("source") or item.get("from") or "").strip()
        dst = str(item.get("target") or item.get("to") or "").strip()
        if not src or not dst or src not in seen_ids or dst not in seen_ids or src == dst:
            ctx.hit("R10_DROP_INVALID_LINK")
            continue

        ltype = _normalize_link_type(item.get("link_type") or item.get("type"))
        clean_len: Optional[float] = None
        if item.get("length_m") is not None:
            try:
                num = float(item["length_m"])
                if num > 0:
                    clean_len = round(num, 2)
            except (TypeError, ValueError):
                clean_len = None

        links.append(
            {
                "source": src,
                "target": dst,
                "link_type": ltype,
                "length_m": clean_len,
            }
        )

    return devices, links


# --- CADENA 20: Control de dimensiones y orientación ---
def _chain_20_dimensions_and_orientation(
    site_in: Dict[str, Any],
    payload: Dict[str, Any],
    ctx: FirewallContext,
) -> Tuple[Dict[str, Any], LayoutDirection, VerticalOrder]:
    p_low = ctx.prompt.lower()
    inferred_dir, inferred_vo = _infer_orientation_hints(ctx.prompt)

    raw_dir = str(payload.get("layout_direction") or site_in.get("layout_direction") or "auto").strip().lower()
    direction: LayoutDirection = raw_dir if raw_dir in ("auto", "horizontal", "vertical") else "auto"
    if inferred_dir is not None:
        direction = inferred_dir

    raw_vo = str(payload.get("vertical_order") or site_in.get("vertical_order") or "top_down").strip().lower()
    v_order: VerticalOrder = raw_vo if raw_vo in ("top_down", "bottom_up") else "top_down"
    if inferred_vo is not None:
        v_order = inferred_vo

    w_val = float(site_in.get("width_m") or 30.0)
    l_val = float(site_in.get("length_m") or 20.0)
    area_val = float(site_in["area_sqm"]) if site_in.get("area_sqm") is not None else None

    has_pair = bool(re.search(r"\b\d+(?:\.\d+)?\s*[x×]\s*\d+(?:\.\d+)?\b", p_low))
    if not has_pair and w_val == l_val and w_val >= 250.0:
        sqm = w_val
        w_val = round(math.sqrt(sqm * 1.3333), 1)
        l_val = round(sqm / w_val, 1)
        area_val = round(sqm, 1)
        ctx.hit("R20_FIX_SQM_AS_LINEAR_SCALE")

    w_val = max(3.0, min(500.0, w_val))
    l_val = max(3.0, min(500.0, l_val))

    site_out: Dict[str, Any] = {
        "name": str(site_in.get("name") or "Sitio de Red").strip() or "Sitio de Red",
        "width_m": w_val,
        "length_m": l_val,
        "area_sqm": area_val,
        "layout_direction": direction,
        "vertical_order": v_order,
    }
    if site_in.get("scale_px_per_m") is not None:
        site_out["scale_px_per_m"] = site_in["scale_px_per_m"]

    return site_out, direction, v_order


# --- CADENA 30: Conceptos de montaje (Stack explícito y coherencia) ---
def _chain_30_mounting_concepts(
    devices: List[Dict[str, Any]],
    links: List[Dict[str, Any]],
    ctx: FirewallContext,
) -> None:
    p_low = ctx.prompt.lower()
    explicit_stack = any(
        k in p_low for k in ("apilados", "apilado", "uno sobre otro", "en torre", "stack")
    )

    has_any_stack = any(bool(d.get("stack_group")) for d in devices)
    if explicit_stack and not has_any_stack:
        core_candidates = [d for d in devices if d["type"] in ("router", "server", "switch")]
        if len(core_candidates) >= 2:
            base_zone = core_candidates[0]["zone"].lower()
            same_zone_core = [d for d in core_candidates if d["zone"].lower() == base_zone]
            target_stack = same_zone_core if len(same_zone_core) >= 2 else core_candidates[:2]
            for d in target_stack:
                d["stack_group"] = "stack_core"
            ctx.hit("R30_INFER_EXPLICIT_CORE_STACK")

    counts: Dict[str, int] = {}
    for d in devices:
        sg = d.get("stack_group")
        if sg:
            counts[sg] = counts.get(sg, 0) + 1

    for d in devices:
        sg = d.get("stack_group")
        if sg and counts.get(sg, 0) < 2:
            d["stack_group"] = None
            ctx.hit("R30_DROP_ORPHAN_STACK")

    stack_by_id = {d["id"]: d.get("stack_group") for d in devices}
    for lk in links:
        sg_s = stack_by_id.get(lk["source"])
        sg_t = stack_by_id.get(lk["target"])
        if sg_s and sg_s == sg_t and lk["length_m"] is None:
            lk["length_m"] = 0.2
            ctx.hit("R30_STACK_SHORT_PATCH")


# --- CADENA 35: Hidratación de nodos omitidos por el LLM ---
def _chain_35_hydrate_missing_nodes(
    devices: List[Dict[str, Any]],
    links: List[Dict[str, Any]],
    ctx: FirewallContext,
) -> None:
    """Si el LLM omitió por completo nodos solicitados explícitamente en el prompt, los completa."""
    requested = _extract_requested_counts(ctx.prompt)
    existing_ids = {d["id"] for d in devices}

    servers = [d["id"] for d in devices if d["type"] == "server"]
    switches = [d["id"] for d in devices if d["type"] == "switch"]
    routers = [d["id"] for d in devices if d["type"] == "router"]

    default_cam_hub = servers[0] if servers else (switches[0] if switches else (routers[0] if routers else None))
    default_ap_hub = switches[0] if switches else (routers[0] if routers else None)

    for dtype, specs in requested.items():
        if not specs:
            continue
        current_of_type = [d for d in devices if d["type"] == dtype]
        if current_of_type:
            continue

        hub = default_cam_hub if dtype == "camera" else default_ap_hub
        if not hub:
            continue

        seq = 1
        for qty, ltype in specs:
            for _ in range(qty):
                while f"{dtype}{seq}" in existing_ids:
                    seq += 1
                new_id = f"{dtype}{seq}"
                existing_ids.add(new_id)
                label_prefix = {"camera": "Camera", "ap": "AP", "terminal": "Terminal"}[dtype]
                zone_name = "perimetro" if dtype == "camera" else "cobertura"
                devices.append(
                    {
                        "id": new_id,
                        "label": f"{label_prefix} {seq}",
                        "type": dtype,
                        "zone": zone_name,
                        "floor_level": 1,
                        "stack_group": None,
                        "position": None,
                    }
                )
                links.append(
                    {
                        "source": hub,
                        "target": new_id,
                        "link_type": ltype,
                        "length_m": None,
                    }
                )
                seq += 1
        ctx.hit(f"R35_HYDRATE_MISSING_{dtype.upper()}")


# --- CADENA 40: Scope topológico (Estrella, AP central, Mesh, NVR vs Switch) ---
def _chain_40_topology_scope(
    devices: List[Dict[str, Any]],
    links: List[Dict[str, Any]],
    ctx: FirewallContext,
) -> List[Dict[str, Any]]:
    p_low = ctx.prompt.lower()
    type_by_id = {d["id"]: d["type"] for d in devices}
    label_by_id = {d["id"]: f"{d['id']} {d['label']}".lower() for d in devices}
    servers = [d["id"] for d in devices if d["type"] == "server"]
    switches = [d["id"] for d in devices if d["type"] == "switch"]
    routers = [d["id"] for d in devices if d["type"] == "router"]
    primary_nvr = servers[0] if servers else None
    primary_switch = switches[0] if switches else None
    primary_router = routers[0] if routers else None

    has_camera_mention = any(k in p_low for k in ("camara", "cámara", "cctv"))
    has_nvr_mention = any(k in p_low for k in ("nvr", "grabador", "dvr"))
    explicit_cams_to_nvr = (
        any(
            k in p_low
            for k in (
                "camaras hacia el nvr",
                "cámaras hacia el nvr",
                "camaras al nvr",
                "cámaras al nvr",
                "hacia el nvr",
                "al nvr",
                "hacia nvr",
                "al grabador",
                "hacia el grabador",
            )
        )
        or (has_camera_mention and has_nvr_mention)
    )
    explicit_aps_to_switch = any(
        k in p_low for k in ("aps hacia el switch", "ap hacia el switch", "aps al switch", "ap al switch")
    )

    mentions_ap_cable = any(
        k in p_low
        for k in (
            "cable al ap",
            "utp al ap",
            "poe al ap",
            "ap al nvr",
            "ap hacia el nvr",
            "ap conectado al nvr",
            "ap conectado al server",
        )
    )
    is_mesh = "mesh" in ctx.active_topics

    filtered: List[Dict[str, Any]] = []
    for lk in links:
        src = lk["source"]
        dst = lk["target"]
        ltype = lk["link_type"]
        ts = type_by_id.get(src)
        tt = type_by_id.get(dst)

        if primary_nvr and ltype != "wifi":
            bad_cam_sources = ("ap", "router", "switch") if explicit_cams_to_nvr else ("ap", "router")
            if ts in bad_cam_sources and tt == "camera":
                lk["source"] = primary_nvr
                src = primary_nvr
                ts = "server"
                ctx.hit("R40_STAR_CAMERA_TO_NVR")
            elif ts == "camera" and tt in bad_cam_sources:
                lk["target"] = primary_nvr
                dst = primary_nvr
                tt = "server"
                ctx.hit("R40_STAR_CAMERA_TO_NVR")

        if primary_switch and explicit_aps_to_switch and ts == "ap" and tt != "switch":
            lk["target"] = primary_switch
            dst = primary_switch
            tt = "switch"
            ctx.hit("R40_AP_TO_SWITCH")
        elif primary_switch and explicit_aps_to_switch and tt == "ap" and ts != "switch":
            lk["source"] = primary_switch
            src = primary_switch
            ts = "switch"
            ctx.hit("R40_AP_TO_SWITCH")

        if not mentions_ap_cable and (
            (ts == "ap" and tt == "server") or (ts == "server" and tt == "ap")
        ):
            ap_id = src if ts == "ap" else dst
            ap_hint = label_by_id.get(ap_id, "")
            if lk["length_m"] == 0.2 or "central" in ap_hint:
                ctx.hit("R40_DROP_SPURIOUS_AP_SERVER_LINK")
                continue

        if is_mesh and ts == "ap" and tt == "ap" and ltype == "utp":
            lk["link_type"] = "wifi"
            ctx.hit("R40_MESH_AP_LINK_WIFI")

        filtered.append(lk)

    uplink_hub = primary_switch or primary_router
    stack_by_id = {d["id"]: d.get("stack_group") for d in devices}
    if primary_nvr and uplink_hub and uplink_hub != primary_nvr:
        nvr_links = [lk for lk in filtered if lk["source"] == primary_nvr or lk["target"] == primary_nvr]
        has_network_uplink = any(
            type_by_id.get(lk["target"] if lk["source"] == primary_nvr else lk["source"])
            in ("switch", "router", "satellite", "fiber_link")
            for lk in nvr_links
        )
        if not has_network_uplink:
            same_stack = bool(stack_by_id.get(primary_nvr) and stack_by_id.get(primary_nvr) == stack_by_id.get(uplink_hub))
            filtered.append(
                {
                    "source": primary_nvr,
                    "target": uplink_hub,
                    "link_type": "utp",
                    "length_m": 0.2 if same_stack else None,
                }
            )
            ctx.hit("R40_ATTACH_ISOLATED_NVR")

    return filtered


# --- CADENA 50: Deduplicación, control de troncales en espejo, anillo y longitudes ---
def _chain_50_dedup_and_mirror(
    devices: List[Dict[str, Any]],
    links: List[Dict[str, Any]],
    ctx: FirewallContext,
) -> List[Dict[str, Any]]:
    p_low = ctx.prompt.lower()
    allows_parallel_uplinks = any(
        k in p_low for k in ("doble enlace", "enlaces redundantes", "lacp", "bonding", "etherchannel")
    )
    mentions_patch_len = any(k in p_low for k in ("patch", "0.2", "20 cm", "20cm"))
    type_by_id = {d["id"]: d["type"] for d in devices}
    stack_by_id = {d["id"]: d.get("stack_group") for d in devices}

    clean: List[Dict[str, Any]] = []
    seen_exact: set[Tuple[str, str, str]] = set()
    seen_switch_uplinks: set[Tuple[str, str]] = set()

    for lk in links:
        s, t, lt = lk["source"], lk["target"], lk["link_type"]

        if lk["length_m"] == 0.2 and not mentions_patch_len:
            sg_s = stack_by_id.get(s)
            sg_t = stack_by_id.get(t)
            if not (sg_s and sg_s == sg_t):
                lk["length_m"] = None
                ctx.hit("R50_DROP_SPURIOUS_SHORT_LEN")

        pair_unordered = (min(s, t), max(s, t), lt)
        if pair_unordered in seen_exact:
            ctx.hit("R50_DROP_EXACT_DUPLICATE_LINK")
            continue

        if not allows_parallel_uplinks:
            ts, tt = type_by_id.get(s), type_by_id.get(t)
            if (ts in ("router", "server") and tt == "switch") or (tt in ("router", "server") and ts == "switch"):
                uplink_pair = (min(s, t), max(s, t))
                if uplink_pair in seen_switch_uplinks:
                    ctx.hit("R50_DROP_DUPLICATE_SWITCH_TRUNK")
                    continue
                seen_switch_uplinks.add(uplink_pair)

        seen_exact.add(pair_unordered)
        clean.append(lk)

    if "anillo" in p_low:
        sw_ids = [d["id"] for d in devices if d["type"] == "switch"]
        if len(sw_ids) >= 2:
            for i in range(len(sw_ids)):
                a = sw_ids[i]
                b = sw_ids[(i + 1) % len(sw_ids)]
                if a == b:
                    continue
                pair_ord = (min(a, b), max(a, b), "fiber")
                if pair_ord not in seen_exact:
                    seen_exact.add(pair_ord)
                    clean.append(
                        {
                            "source": a,
                            "target": b,
                            "link_type": "fiber",
                            "length_m": None,
                        }
                    )
                    ctx.hit("R50_CLOSE_FIBER_RING")

    return clean


def apply_topology_firewall(
    payload: Dict[str, Any],
    prompt: str,
) -> Tuple[Dict[str, Any], List[str]]:
    """
    Ejecuta las cadenas de reglas deterministas en orden estricto (10 -> 20 -> 30 -> 35 -> 40 -> 50).
    Retorna el diccionario normalizado listo para NetworkDiagram y la lista de reglas disparadas.
    """
    ctx = FirewallContext(prompt=prompt, active_topics=select_relevant_topics(prompt))
    site_in = payload.get("site") if isinstance(payload.get("site"), dict) else {}
    raw_devices = payload.get("devices") if isinstance(payload.get("devices"), list) else []
    raw_links = payload.get("links") if isinstance(payload.get("links"), list) else []

    devices, links = _chain_10_sanitize_entities(raw_devices, raw_links, ctx)
    site_out, direction, v_order = _chain_20_dimensions_and_orientation(site_in, payload, ctx)
    _chain_30_mounting_concepts(devices, links, ctx)
    _chain_35_hydrate_missing_nodes(devices, links, ctx)
    links = _chain_40_topology_scope(devices, links, ctx)
    links = _chain_50_dedup_and_mirror(devices, links, ctx)

    normalized = {
        "site": site_out,
        "zones": [],
        "devices": devices,
        "links": links,
        "layout_direction": direction,
        "vertical_order": v_order,
    }
    return normalized, ctx.applied_rules