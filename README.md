# RadioProc — Broadcast Processor per Web Radio (Windows)

Evoluzione dell'MVP `web_radio_processor.py` in una vera applicazione Windows (`RadioProcessor.exe`),
pensata per la catena **RadioDJ → RadioProc → Sound Empire Caster → Icecast/Shoutcast**.

## Catena di processing

```
Input trim → HPF subsonico → EQ (shelf 100 Hz / mid 1.2 kHz / shelf 8 kHz)
  → AGC wideband gated (finestra + freeze sul silenzio)
  → Crossover Linkwitz-Riley 24 dB/oct a 5 bande (150 / 420 / 1400 / 5500 Hz, regolabili, somma piatta)
  → Compressore per banda (soft-knee, attack/release, drive, gate-freeze) ×5
  → Loudness control LUFS (BS.1770-4, feedback sul short-term in uscita, target -14 / -16 / -23 …)
  → True-peak limiter look-ahead 1.5 ms con rilevamento 4× oversampled (ceiling in dBTP)
  → Output
```

Meter: peak IN/OUT, LUFS Momentary / Short-term / **Integrato con gating EBU R128**, True-Peak (live e max),
gain AGC, gain normalizzatore, GR del limiter e **GR per ciascuna delle 5 bande**.

Differenze rispetto all'MVP: il DSP è vettorizzato (scipy `sosfilt`, niente loop Python per campione);
il vecchio "denoise" FFT senza overlap-add è stato rimosso perché generava artefatti a blocchi —
il gate-freeze di AGC e bande evita già il pompaggio del rumore.

## Routing RadioDJ → RadioProc → SECaster

Servono **due cavi audio virtuali distinti** (es. *VB-Audio Virtual Cable A+B* oppure VoiceMeeter):

| Software            | Impostazione                                    | Dispositivo            |
|---------------------|-------------------------------------------------|------------------------|
| RadioDJ             | Options → Sound Card → Main/Cart/Assisted out   | `CABLE-A Input`        |
| RadioProc           | Ingresso                                        | `CABLE-A Output`       |
| RadioProc           | Uscita                                          | `CABLE-B Input`        |
| Sound Empire Caster | Dispositivo di cattura                          | `CABLE-B Output`       |
| RadioProc (opz.)    | Monitor regia                                   | cuffie / casse         |

- Host API consigliata: **Windows WASAPI**; tutti i dispositivi a **48000 Hz** (Pannello audio → Avanzate).
- Nella scheda **ROUTING** il pulsante *AUTO-RILEVA CAVI VIRTUALI* imposta da solo A→B;
  se ingresso e uscita sono lo stesso cavo l'avvio viene bloccato (loop di feedback).
- In SECaster disattiva eventuali AGC/normalizzazioni interne. Per MP3 ≤128 kbps usa ceiling -1.5 / -2 dBTP.

## Preset di fabbrica

| Preset                      | Target     | Uso                               |
|-----------------------------|------------|-----------------------------------|
| Streaming -16 LUFS          | -16 LUFS   | Default, standard piattaforme     |
| Loud -14 LUFS (Hit/Dance)   | -14 LUFS   | Musica, suono più denso e "forte" |
| EBU R128 -23 LUFS           | -23 LUFS   | Conformità broadcast EBU          |
| Parlato / Talk -16 LUFS     | -16 LUFS   | Talk, news, podcast in diretta    |

I preset utente si salvano in JSON in `%APPDATA%\RadioProcessor\presets\`.
La configurazione (dispositivi, ultimo preset, opzioni) in `%APPDATA%\RadioProcessor\config.json`.

## 24/7 e avvio automatico

- *Avvia il processore all'apertura*: riparte con gli ultimi dispositivi (salvati per nome, non per indice).
- *Avvia RadioProc con Windows*: scrive `HKCU\...\Run` → `RadioProcessor.exe --autostart --minimized`
  (lo stesso fa l'opzione dell'installer).
- Chiudendo la finestra l'app resta nella system tray e continua a processare (menu tray: Mostra / Bypass / Esci).
- Watchdog: se un dispositivo sparisce (driver, standby, USB) il processore riprova ogni 3 s.

## Ottenere il .exe

### Opzione A — build locale (Windows 10/11 64-bit)
1. Installa **Python 3.12 64-bit** da python.org (spunta *Add to PATH*).
2. (Opzionale) Installa **Inno Setup 6** per generare anche l'installer.
3. Doppio clic su `build.bat`. Risultati:
   - `dist\RadioProcessor\RadioProcessor.exe` (versione portabile, cartella intera)
   - `installer\Output\RadioProcessor-Setup.exe` (installer con opzione avvio con Windows)

### Opzione B — GitHub Actions (nessun Python sul PC)
Carica il progetto su GitHub (cartella `radio_processor/` + `.github/workflows/build-windows.yml`
nella root del repository). Ad ogni push il workflow esegue i test DSP, compila l'exe e l'installer
e li pubblica come *artifact*; creando un tag `v2.0.0` viene creata una Release con i file.

### Avvio da sorgente (prova)
`start_processor.bat` crea il venv e lancia l'app senza compilare.

## Test

```
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest -q tests
```
Coprono: somma piatta del crossover (±0.05 dB), LUFS di riferimento (sinusoide 997 Hz → -20.0 LUFS),
gating integrato, ceiling true-peak (verificato con oversampling 8×), catena completa su tutti i preset
(target LUFS ±1.5 LU, TP ≤ ceiling), budget realtime, routing A→B, rilevamento loop, preset/config.

Nota: PySide6 è fissato alla 6.9.2 (la 6.12.0 ha un bug di refcount che fa crashare QPainter su Python 3.11).
