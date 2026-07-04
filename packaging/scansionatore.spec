# PyInstaller spec — bundle portable .app per macOS
import os

from PyInstaller.utils.hooks import collect_all, collect_submodules

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))

datas, binaries, hiddenimports = [], [], []

# Pacchetti con librerie native / dati da raccogliere interamente.
for pkg in [
    "av", "aiortc", "aioice", "pylibsrtp", "google_crc32c",
    "cryptography", "cffi", "segno", "fitz", "cv2", "PIL", "aiohttp",
]:
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h

# Framework PyObjC usati per i nomi delle fotocamere (macOS).
for pkg in ["objc", "Foundation", "AVFoundation", "CoreMedia", "Quartz", "CoreFoundation"]:
    try:
        d, b, h = collect_all(pkg)
        datas += d
        binaries += b
        hiddenimports += h
    except Exception:
        pass

hiddenimports += collect_submodules("app")

a = Analysis(
    [os.path.join(ROOT, "app", "main.py")],
    pathex=[ROOT],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["tkinter", "PySide6.QtWebEngineCore", "PySide6.Qt3DCore", "matplotlib"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz, a.scripts, [], exclude_binaries=True,
    name="Scansionatore", console=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="Scansionatore")

app = BUNDLE(
    coll,
    name="Scansionatore.app",
    bundle_identifier="com.federicogiurdanella.scansionatore",
    info_plist={
        "NSCameraUsageDescription": "Serve per scansionare documenti e libri dalla fotocamera.",
        "NSLocalNetworkUsageDescription": "Serve per ricevere il video dal telefono sulla rete Wi-Fi locale.",
        "NSBonjourServices": ["_http._tcp"],
        "NSHighResolutionCapable": True,
        "LSMinimumSystemVersion": "12.0",
    },
)
