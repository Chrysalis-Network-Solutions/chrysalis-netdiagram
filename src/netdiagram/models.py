import json
from enum import Enum
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from pydantic import BaseModel, Field, model_validator


class DeviceType(str, Enum):
    ROUTER = "router"
    SWITCH = "switch"
    AP = "ap"
    FIREWALL = "firewall"
    SERVER = "server"
    TERMINAL = "terminal"
    CAMERA = "camera"


class CableType(str, Enum):
    FIBER = "fiber"
    UTP = "utp"
    COAX = "coax"
    WIRELESS = "wireless"


class CatalogEntry(BaseModel):
    id: str
    vendor: str
    model: str
    type: DeviceType
    default_label: str
    poe_in: bool = False
    poe_out: bool = False
    interfaces: List[str] = Field(default_factory=list)


class Catalog:
    def __init__(self, entries: List[CatalogEntry]):
        self.entries = entries
        self._by_vendor_model: Dict[Tuple[str, str], CatalogEntry] = {
            (e.vendor.strip().lower(), e.model.strip().lower()): e for e in entries
        }

    @classmethod
    def from_json(cls, path: Path) -> "Catalog":
        raw = json.loads(path.read_text(encoding="utf-8"))
        entries = [CatalogEntry(**item) for item in raw.get("devices", [])]
        return cls(entries)

    def get(self, vendor: str, model: str) -> Optional[CatalogEntry]:
        return self._by_vendor_model.get((vendor.strip().lower(), model.strip().lower()))


DEFAULT_CATALOG_PATH = Path(__file__).resolve().parents[2] / "catalog" / "devices_v0_2.json"


class SiteInfo(BaseModel):
    name: str = Field(..., min_length=1, description="Nombre del sitio o proyecto")
    area_sqm: Optional[float] = Field(
        None, gt=0, description="Área en m2 solo si el usuario la indicó explícitamente"
    )


class Device(BaseModel):
    id: str = Field(..., pattern=r"^[a-z0-9\-]+$", description="ID único en minúsculas, ej. sw-01")
    label: Optional[str] = Field(None, description="Etiqueta visible en el diagrama")
    type: DeviceType
    vendor: str = Field(..., description="Fabricante, ej. mikrotik, tp-link, starlink, ruckus, synology, generic")
    model: str = Field(..., description="Modelo exacto del catálogo")


class Link(BaseModel):
    source: str = Field(..., description="ID del dispositivo origen")
    target: str = Field(..., description="ID del dispositivo destino")
    cable_type: CableType
    length_m: Optional[float] = Field(
        None, gt=0, description="Longitud en metros solo si fue especificada; null si se desconoce"
    )
    speed: Optional[str] = Field(None, description="Ej. 100M, 1G, 10G")


class NetworkDiagram(BaseModel):
    site: SiteInfo
    devices: List[Device] = Field(..., min_length=1)
    links: List[Link] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_diagram(self) -> "NetworkDiagram":
        catalog = Catalog.from_json(DEFAULT_CATALOG_PATH) if DEFAULT_CATALOG_PATH.exists() else None
        device_map: Dict[str, Device] = {}

        for dev in self.devices:
            if dev.id in device_map:
                raise ValueError(f"ID de dispositivo duplicado: '{dev.id}'")

            if catalog is not None:
                entry = catalog.get(dev.vendor, dev.model)
                if entry is None:
                    raise ValueError(
                        f"Equipo fuera de catálogo: vendor='{dev.vendor}', model='{dev.model}'"
                    )
                if entry.type != dev.type:
                    raise ValueError(
                        f"Tipo incongruente para '{dev.vendor} {dev.model}': "
                        f"recibido '{dev.type.value}', esperado '{entry.type.value}'"
                    )
                if not dev.label:
                    dev.label = entry.default_label
            elif not dev.label:
                dev.label = f"{dev.vendor} {dev.model}"

            device_map[dev.id] = dev

        for link in self.links:
            if link.source not in device_map:
                raise ValueError(f"Enlace con origen inexistente: '{link.source}'")
            if link.target not in device_map:
                raise ValueError(f"Enlace con destino inexistente: '{link.target}'")
            if link.source == link.target:
                raise ValueError(f"Enlace circular inválido en '{link.source}'")

            src = device_map[link.source]
            dst = device_map[link.target]
            pair = {src.type, dst.type}

            # Regla 1: router no conecta directo a terminal
            if pair == {DeviceType.ROUTER, DeviceType.TERMINAL}:
                raise ValueError(
                    f"Topología inválida: '{src.id}' ({src.type.value}) conectado directo a "
                    f"'{dst.id}' ({dst.type.value})"
                )

            # Regla 2: límite físico estándar de 100m en UTP
            if link.cable_type == CableType.UTP and link.length_m is not None and link.length_m > 100:
                raise ValueError(
                    f"Enlace UTP entre '{src.id}' y '{dst.id}' mide {link.length_m}m "
                    f"(supera el límite estándar de 100m; evalúa fibra o enlace inalámbrico)"
                )

            # Regla 3: cámara IP no debe conectarse directo a terminal sin switch/router/ap
            if pair == {DeviceType.CAMERA, DeviceType.TERMINAL}:
                raise ValueError(
                    f"Topología inválida: cámara '{src.id}' conectada directo a terminal '{dst.id}'"
                )

        return self