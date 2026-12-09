import json
import os
import re
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from . import APP_NAME


@dataclass
class BandSettings:
    enabled: bool = True
    threshold_db: float = -24.0
    ratio: float = 3.0
    attack_ms: float = 10.0
    release_ms: float = 200.0
    gain_db: float = 0.0
    gate_db: float = -55.0


def default_bands():
    return [
        BandSettings(threshold_db=-24, ratio=3.0, attack_ms=30, release_ms=300, gain_db=1.0),
        BandSettings(threshold_db=-24, ratio=2.5, attack_ms=20, release_ms=250, gain_db=0.0),
        BandSettings(threshold_db=-24, ratio=2.5, attack_ms=12, release_ms=200, gain_db=0.0),
        BandSettings(threshold_db=-26, ratio=3.0, attack_ms=6, release_ms=150, gain_db=0.5),
        BandSettings(threshold_db=-28, ratio=3.0, attack_ms=3, release_ms=100, gain_db=1.0),
    ]


@dataclass
class ProcessingSettings:
    input_gain_db: float = 0.0
    hpf_hz: float = 30.0
    eq_low_db: float = 0.0
    eq_mid_db: float = 0.0
    eq_high_db: float = 0.0

    agc_enabled: bool = True
    agc_target_db: float = -20.0
    agc_max_gain_db: float = 12.0
    agc_max_atten_db: float = -12.0
    agc_speed_s: float = 3.0
    agc_gate_db: float = -45.0
    agc_window_db: float = 1.0

    mb_enabled: bool = True
    xover_hz: list = field(default_factory=lambda: [150.0, 420.0, 1400.0, 5500.0])
    bands: list = field(default_factory=default_bands)

    loud_enabled: bool = True
    loud_target_lufs: float = -16.0
    loud_max_gain_db: float = 6.0
    loud_max_atten_db: float = -12.0
    loud_speed_s: float = 4.0

    tp_ceiling_db: float = -1.0
    lim_release_ms: float = 80.0


@dataclass
class AppConfig:
    sample_rate: int = 48000
    blocksize: int = 1024
    hostapi: str = "Windows WASAPI"
    input_device: str = ""
    output_device: str = ""
    monitor_device: str = ""
    auto_start_processing: bool = True
    start_minimized: bool = False
    minimize_to_tray: bool = True
    last_preset: str = "Streaming -16 LUFS"
    processing: ProcessingSettings = field(default_factory=ProcessingSettings)


def apply_processing(target: ProcessingSettings, data: dict):
    """Update settings in place (keeps UI bindings and live processor references valid)."""
    for f in fields(ProcessingSettings):
        if f.name not in data:
            continue
        if f.name == "bands":
            for band, bd in zip(target.bands, data["bands"]):
                for bf in fields(BandSettings):
                    if bf.name in bd:
                        setattr(band, bf.name, type(getattr(band, bf.name))(bd[bf.name]))
        elif f.name == "xover_hz":
            target.xover_hz[:] = [float(v) for v in data["xover_hz"]][:4]
        else:
            setattr(target, f.name, type(getattr(target, f.name))(data[f.name]))


def config_dir() -> Path:
    base = os.environ.get("APPDATA") or os.path.join(Path.home(), ".config")
    p = Path(base) / APP_NAME
    (p / "presets").mkdir(parents=True, exist_ok=True)
    return p


def load_config() -> AppConfig:
    cfg = AppConfig()
    path = config_dir() / "config.json"
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            for f in fields(AppConfig):
                if f.name in data and f.name != "processing":
                    setattr(cfg, f.name, type(getattr(cfg, f.name))(data[f.name]))
            apply_processing(cfg.processing, data.get("processing", {}))
        except (ValueError, TypeError, KeyError):
            pass
    return cfg


def save_config(cfg: AppConfig):
    (config_dir() / "config.json").write_text(json.dumps(asdict(cfg), indent=2), encoding="utf-8")


def _preset(target, **over):
    d = asdict(ProcessingSettings())
    d["loud_target_lufs"] = target
    d.update(over)
    return d


def _bands(thr_shift=0.0, ratio=None, gains=None):
    out = []
    for i, b in enumerate(default_bands()):
        b.threshold_db += thr_shift
        if ratio:
            b.ratio = ratio[i]
        if gains:
            b.gain_db = gains[i]
        out.append(asdict(b))
    return out


BUILTIN_PRESETS = {
    "Streaming -16 LUFS": _preset(-16.0),
    "Loud -14 LUFS (Hit/Dance)": _preset(
        -14.0, agc_target_db=-18.0, agc_speed_s=2.0, loud_max_gain_db=8.0,
        bands=_bands(-3, [4, 3.5, 3, 3.5, 4], [2.0, 0.5, 0.0, 1.0, 1.5])),
    "EBU R128 -23 LUFS": _preset(
        -23.0, agc_target_db=-24.0, loud_max_gain_db=4.0,
        bands=_bands(2, [2, 1.8, 1.8, 2, 2], [0, 0, 0, 0, 0])),
    "Parlato / Talk -16 LUFS": _preset(
        -16.0, hpf_hz=70.0, eq_mid_db=1.5, agc_speed_s=1.5,
        bands=_bands(-2, [2, 3, 3, 3, 2.5], [-2.0, 0.0, 1.0, 1.5, 0.0])),
}


def _safe(name):
    return re.sub(r"[^A-Za-z0-9 _\-\.\(\)]", "_", name).strip() or "preset"


def user_presets() -> dict:
    out = {}
    for p in sorted((config_dir() / "presets").glob("*.json")):
        try:
            out[p.stem] = json.loads(p.read_text(encoding="utf-8"))
        except ValueError:
            continue
    return out


def all_presets() -> dict:
    return {**BUILTIN_PRESETS, **user_presets()}


def save_preset(name: str, proc: ProcessingSettings) -> str:
    name = _safe(name)
    (config_dir() / "presets" / f"{name}.json").write_text(json.dumps(asdict(proc), indent=2), encoding="utf-8")
    return name


def delete_preset(name: str) -> bool:
    p = config_dir() / "presets" / f"{_safe(name)}.json"
    if name in BUILTIN_PRESETS or not p.exists():
        return False
    p.unlink()
    return True
