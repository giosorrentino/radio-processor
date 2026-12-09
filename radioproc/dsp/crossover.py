import numpy as np

from .filters import SosFilter, biquad


def _lr4(kind, fs, f):
    row = biquad(kind, fs, f)
    return np.vstack([row, row])


class LinkwitzRileyCrossover:
    """Phase-coherent N-band LR4 crossover (tree + allpass compensation). Bands sum flat."""

    def __init__(self, fs, freqs, channels=2):
        self.fs = fs
        self.channels = channels
        self.freqs = None
        self.set_freqs(freqs)

    def set_freqs(self, freqs):
        freqs = sorted(float(f) for f in freqs)
        if self.freqs is not None and len(freqs) == len(self.freqs):
            for i, f in enumerate(freqs):
                self.lp[i].set_sos(_lr4("lowpass", self.fs, f))
                self.hp[i].set_sos(_lr4("highpass", self.fs, f))
            for i, ap in self.ap.items():
                ap.set_sos(self._ap_sos(freqs, i))
        else:
            self.lp = [SosFilter(_lr4("lowpass", self.fs, f), self.channels) for f in freqs]
            self.hp = [SosFilter(_lr4("highpass", self.fs, f), self.channels) for f in freqs]
            self.ap = {i: SosFilter(self._ap_sos(freqs, i), self.channels) for i in range(len(freqs) - 1)}
        self.freqs = freqs

    def _ap_sos(self, freqs, band):
        return np.vstack([biquad("allpass", self.fs, freqs[j]) for j in range(band + 1, len(freqs))])

    def split(self, x):
        bands, rest = [], x
        for lp, hp in zip(self.lp, self.hp):
            bands.append(lp.process(rest))
            rest = hp.process(rest)
        bands.append(rest)
        for i, ap in self.ap.items():
            bands[i] = ap.process(bands[i])
        return bands
