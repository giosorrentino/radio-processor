import json

from radioproc import settings as S


def test_preset_roundtrip_and_inplace_apply(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    ps = S.ProcessingSettings()
    band0 = ps.bands[0]
    S.apply_processing(ps, S.BUILTIN_PRESETS["Loud -14 LUFS (Hit/Dance)"])
    assert ps.loud_target_lufs == -14.0 and ps.bands[0] is band0
    ps.bands[2].ratio = 7.5
    name = S.save_preset("Mio/Preset*", ps)
    assert name in S.all_presets()
    fresh = S.ProcessingSettings()
    S.apply_processing(fresh, S.all_presets()[name])
    assert fresh.bands[2].ratio == 7.5
    assert S.delete_preset(name) and name not in S.all_presets()
    assert not S.delete_preset("Streaming -16 LUFS")


def test_config_persists_devices(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    cfg = S.AppConfig(input_device="CABLE-A Output", output_device="CABLE-B Input", sample_rate=44100)
    cfg.processing.tp_ceiling_db = -1.5
    S.save_config(cfg)
    back = S.load_config()
    assert back.input_device == "CABLE-A Output" and back.sample_rate == 44100
    assert back.processing.tp_ceiling_db == -1.5
    (tmp_path / "RadioProcessor" / "config.json").write_text("{corrupt", encoding="utf-8")
    assert S.load_config().sample_rate == 48000
    assert json.loads(json.dumps(S.BUILTIN_PRESETS))
