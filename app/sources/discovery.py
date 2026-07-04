"""Scoperta delle fotocamere collegate, con nome reale del dispositivo.

Su macOS i nomi arrivano da AVFoundation (stesso ordine usato dal backend
AVFoundation di OpenCV, quindi l'indice combacia). Se AVFoundation non e'
disponibile si usa un fallback generico.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class DeviceInfo:
    kind: str    # 'webcam' | 'synthetic'
    index: int   # indice OpenCV (per le webcam)
    name: str    # nome reale del dispositivo
    key: str     # chiave stabile per i soprannomi (uniqueID, 'webcam:N' o 'synthetic')


def _list_macos_avfoundation() -> list[DeviceInfo] | None:
    try:
        import AVFoundation  # type: ignore
    except Exception:
        return None
    try:
        devices = AVFoundation.AVCaptureDevice.devicesWithMediaType_(
            AVFoundation.AVMediaTypeVideo
        )
    except Exception:
        return None
    if devices is None:
        return None

    result: list[DeviceInfo] = []
    for i, dev in enumerate(devices):
        try:
            name = str(dev.localizedName())
            uid = str(dev.uniqueID())
        except Exception:
            name, uid = f"Fotocamera {i}", f"webcam:{i}"
        result.append(DeviceInfo(kind="webcam", index=i, name=name, key=uid))
    return result


def _list_fallback() -> list[DeviceInfo]:
    # Senza enumerazione nativa proponiamo alcuni indici generici (non apriamo le
    # fotocamere, per non far scattare la richiesta di permesso).
    return [
        DeviceInfo(kind="webcam", index=i, name=f"Fotocamera {i}", key=f"webcam:{i}")
        for i in range(3)
    ]


def list_camera_devices() -> list[DeviceInfo]:
    """Solo le fotocamere reali (senza la sorgente di test)."""
    return _list_macos_avfoundation() or _list_fallback()


def list_sources() -> list[DeviceInfo]:
    """Elenco completo mostrato all'utente: fotocamere reali + telefono + test."""
    devices = list_camera_devices()
    devices.append(DeviceInfo(kind="phone", index=0, name="Telefono (browser)", key="phone"))
    devices.append(DeviceInfo(kind="synthetic", index=0, name="Sorgente di test", key="synthetic"))
    return devices
