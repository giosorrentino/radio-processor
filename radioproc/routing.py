import re

import sounddevice as sd

PREFERRED_HOSTAPIS = ["Windows WASAPI", "MME", "Windows DirectSound", "ASIO"]


def hostapi_names():
    return [h["name"] for h in sd.query_hostapis()]


def default_hostapi():
    names = hostapi_names()
    for p in PREFERRED_HOSTAPIS:
        if p in names:
            return p
    return names[0] if names else ""


def list_devices(hostapi, kind):
    """kind: 'input' or 'output'. Returns [(index, name)] of stereo-capable devices for the host API."""
    apis = sd.query_hostapis()
    out = []
    for i, d in enumerate(sd.query_devices()):
        if apis[d["hostapi"]]["name"] != hostapi:
            continue
        if d[f"max_{kind}_channels"] >= 2:
            out.append((i, d["name"]))
    return out


def find_device(name, hostapi, kind):
    for i, n in list_devices(hostapi, kind):
        if n == name:
            return i
    return None


def _cable_key(name):
    """Normalise a virtual cable name so 'CABLE-A Input' and 'CABLE-A Output' compare equal."""
    n = name.lower()
    n = re.sub(r"\b(input|output|in|out)\b", "", n)
    return re.sub(r"[^a-z0-9]", "", n)


def is_virtual(name):
    n = name.lower()
    return any(k in n for k in ("cable", "vb-audio", "voicemeeter", "virtual", "vac"))


def same_cable(input_name, output_name):
    return bool(input_name and output_name and is_virtual(input_name)
                and _cable_key(input_name) == _cable_key(output_name))


def suggest_routing(hostapi):
    """Pick processor input = a cable 'Output' (recording side), processor output = a different cable 'Input'."""
    ins = [n for _, n in list_devices(hostapi, "input") if is_virtual(n)]
    outs = [n for _, n in list_devices(hostapi, "output") if is_virtual(n)]
    ins.sort(key=lambda n: (("-a" not in n.lower() and " a" not in n.lower()), n))
    outs.sort(key=lambda n: (("-b" not in n.lower() and " b" not in n.lower()), n))
    for i in ins:
        for o in outs:
            if not same_cable(i, o):
                return i, o
    return (ins[0] if ins else None), None


def routing_warnings(input_name, output_name):
    w = []
    if not input_name or not output_name:
        w.append("Seleziona sia l'ingresso che l'uscita del processore.")
        return w
    if same_cable(input_name, output_name):
        w.append("ATTENZIONE: ingresso e uscita usano lo STESSO cavo virtuale → loop di feedback. "
                 "Servono due cavi separati (es. VB-Cable A per RadioDJ, VB-Cable B per SECaster).")
    if not is_virtual(input_name):
        w.append("L'ingresso non sembra un cavo virtuale: verifica che RadioDJ esca su quel dispositivo.")
    if not is_virtual(output_name):
        w.append("L'uscita non sembra un cavo virtuale: SECaster non potrà catturarla se è una scheda fisica.")
    return w
