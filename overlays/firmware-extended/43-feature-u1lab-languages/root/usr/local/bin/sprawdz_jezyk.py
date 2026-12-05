#!/usr/bin/env python3
# U1LAB · Snapmaker U1 screen languages from a USB stick · (c) 2026 U1LAB
"""U1LAB: checks a translation against the English reference. A bad language = no .bin file is made.
  sprawdz_jezyk.py <kod> <katalog z <kod>.json i exception_<kod>.json>
Reference: the firmware `resource` directory (locales/, text/, font/) given in U1_WZORZEC."""
import json, math, os, re, struct, sys, unicodedata
from pathlib import Path
DOMYSLNY = Path(__file__).resolve().parents[1] / "paxx-dodatkowe-jezyki/paxx-258e4ac-linux2/rootfs/home/lava/resource"
# Placeholders must match the English ones exactly (same ones, same count, same order).
ZNACZNIKI = re.compile(r"%[-+#0]*\d*(?:\.\d+)?[sdifuxXlc%]|\{[^{}]*\}|\$\{?\w+\}?|[_\[\]<>]")
ADRESY = re.compile(r"(?i)(?:https?://|www\.)\S+|[\w.+-]+@[\w-]+\.[\w.]+[\w]|\b[\w-]+\.(?:com|net|org|pl|io|ru|cn)\b")

def limit(angielski): return math.ceil(len(angielski) * 1.5) + 15     # some extra room for a translation, but no essays

def odstepy(s):
    """(leading, trailing, longest run) - spaces and other whitespace except line breaks."""
    return (len(re.match(r"[^\S\n]*", s)[0]), len(re.search(r"[^\S\n]*$", s)[0]), max(map(len, re.findall(r"[^\S\n]+", s)), default=0))

def znaki_czcionki(plik):
    b = plik.read_bytes(); n = struct.unpack_from(">H", b, 4)[0]
    off = next(struct.unpack_from(">I", b, 12 + 16*i + 8)[0] for i in range(n) if b[12+16*i:16+16*i] == b"cmap")
    z = set()
    for i in range(struct.unpack_from(">H", b, off+2)[0]):
        pid, eid, so = struct.unpack_from(">HHI", b, off+4+8*i); s = off+so; fmt = struct.unpack_from(">H", b, s)[0]
        if not (pid == 0 or (pid == 3 and eid in (1, 10))): continue
        if fmt == 4:
            sc = struct.unpack_from(">H", b, s+6)[0]//2; ends = s+14; starts = ends+2*sc+2; deltas = starts+2*sc; ro = deltas+2*sc
            for k in range(sc):
                e, st = struct.unpack_from(">H", b, ends+2*k)[0], struct.unpack_from(">H", b, starts+2*k)[0]
                d, r = struct.unpack_from(">H", b, deltas+2*k)[0], struct.unpack_from(">H", b, ro+2*k)[0]
                for c in range(st, e+1):
                    if c == 0xFFFF: continue
                    if r == 0: g = (c+d) & 0xFFFF
                    else:
                        g = struct.unpack_from(">H", b, ro+2*k+r+2*(c-st))[0]
                        if g: g = (g+d) & 0xFFFF
                    if g: z.add(c)
        elif fmt == 12:
            for k in range(struct.unpack_from(">I", b, s+12)[0]):
                st, e, _ = struct.unpack_from(">III", b, s+16+12*k); z.update(range(st, e+1))
    return z

def wczytaj(plik):
    def bez_powtorzen(pary):
        klucze = [k for k, _ in pary]
        podwojne = sorted({k for k in klucze if klucze.count(k) > 1}) if len(set(klucze)) != len(klucze) else []
        if podwojne: raise ValueError("powtórzony klucz: " + ", ".join(podwojne[:5]))
        return dict(pary)
    return json.loads(plik.read_text(encoding="utf-8"), object_pairs_hook=bez_powtorzen)

def porownaj(wz, t, sciezka, czcionka, bledy):
    gdzie = sciezka or "(plik)"
    if type(wz) is not type(t): bledy.append(f"{gdzie}: inna budowa niż w angielskim"); return
    if isinstance(wz, dict):
        for k in sorted(set(wz) - set(t)): bledy.append(f"{sciezka}{k}: brakuje pola")
        for k in sorted(set(t) - set(wz)): bledy.append(f"{sciezka}{k}: pole, którego nie ma w angielskim")
        for k in wz:
            if k in t: porownaj(wz[k], t[k], sciezka + k if k != "_meta" else sciezka + "_meta.", czcionka, bledy)
    elif isinstance(wz, str):
        if len(t) > limit(wz): bledy.append(f"{gdzie}: za długi napis ({len(t)} znaków, wolno {limit(wz)})"); return
        if wz.strip() and not t.strip(): bledy.append(f"{gdzie}: pusty napis, a angielski nie jest pusty"); return
        poz, kon, ciag = odstepy(t); wpoz, wkon, wciag = odstepy(wz)    # spaces must not push text out of a button
        if poz > wpoz or kon > wkon: bledy.append(f"{gdzie}: spacje na początku lub końcu, których nie ma w angielskim")
        elif ciag > max(1, wciag): bledy.append(f"{gdzie}: za dużo spacji obok siebie ({ciag})")
        if ZNACZNIKI.findall(t) != ZNACZNIKI.findall(wz): bledy.append(f"{gdzie}: znaczniki inne niż w angielskim {ZNACZNIKI.findall(wz)} -> {ZNACZNIKI.findall(t)}")
        if sorted(ADRESY.findall(t)) != sorted(ADRESY.findall(wz)): bledy.append(f"{gdzie}: adresy e-mail lub stron inne niż w angielskim")
        if any(unicodedata.category(c)[0] == "C" and c != "\n" for c in t): bledy.append(f"{gdzie}: znak sterujący")
        # factory languages use up to about 27% more lines than English in long texts
        if t.count("\n") > wz.count("\n") + max(1, math.ceil(wz.count("\n") * 0.3)): bledy.append(f"{gdzie}: za dużo łamań linii")
        brak = sorted({c for c in t if c != "\n" and unicodedata.category(c)[0] != "C" and ord(c) not in czcionka and c not in wz})
        if brak: bledy.append(f"{gdzie}: czcionka ekranu nie ma znaków: {' '.join(brak[:8])}")
    elif wz != t: bledy.append(f"{gdzie}: wartość inna niż we wzorcu")

def sprawdz(kod, katalog, wzorzec=None):
    w = Path(wzorzec or os.environ.get("U1_WZORZEC") or DOMYSLNY); k = Path(katalog); bledy = []
    try: czcionka = znaki_czcionki(w/"font/Roboto-Medium.ttf") & znaki_czcionki(w/"font/Roboto-Bold.ttf")
    except (OSError, StopIteration, struct.error) as e: return [f"brak wzorca lub czcionek w {w}: nie da się sprawdzić ({type(e).__name__})"]
    for en, nazwa in (("locales/en-GB.json", f"{kod}.json"), ("text/exception_en-GB.json", f"exception_{kod}.json")):
        try:
            wz = wczytaj(w/en); plik = k/nazwa
            if plik.stat().st_size > 3 * (w/en).stat().st_size: bledy.append(f"{nazwa}: plik za duży względem angielskiego"); continue
            porownaj(wz, wczytaj(plik), "", czcionka, bledy)
        except (OSError, ValueError) as e: bledy.append(f"{nazwa}: {e}")
    return bledy

if __name__ == "__main__":
    if len(sys.argv) != 3: print(__doc__); sys.exit(64)
    b = sprawdz(*sys.argv[1:])
    for x in b[:40]: print("ERROR:", x)
    if len(b) > 40: print(f"ERROR: ... i jeszcze {len(b)-40}")
    if not b: print("OK:", sys.argv[1])
    sys.exit(bool(b))
