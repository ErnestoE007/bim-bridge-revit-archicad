import base64, ctypes, io, os, subprocess, sys, time
from pathlib import Path
from PIL import ImageGrab
u = ctypes.windll.user32
pf = Path(os.environ["ProgramFiles"])
t = pf / "Graphisoft/Archicad 29/Add-Ons/TapirAddOn_AC29_Win.apx"; t.parent.mkdir(parents=True); t.write_bytes(b"MZ\x001.5.0\x00")
d = Path(os.environ["APPDATA"]) / "Autodesk/Revit/Addins/2026/BimBridge.addin"; d.parent.mkdir(parents=True); d.write_text("x")
for v in ("2026", "2027"):
    r = pf / f"Autodesk/Revit {v}/Revit.exe"; r.parent.mkdir(parents=True); r.touch()
p = subprocess.Popen([sys.argv[1]]); time.sleep(6)
def ventana():
    return u.FindWindowW("#32770", None) if not (h := u.FindWindowW(None, "Instalación de BIM Bridge")) else h
def foto(n):
    h = ventana(); u.SetForegroundWindow(h); time.sleep(1)
    r = (ctypes.c_long * 4)(); u.GetWindowRect(h, r)
    im = ImageGrab.grab(tuple(r)) if r[2] > r[0] else ImageGrab.grab()
    b = io.BytesIO(); im.convert("P", palette=1, colors=48).save(b, "PNG", optimize=True)
    s = base64.b64encode(b.getvalue()).decode()
    for i in range(0, len(s), 3000): print(f"IMG{n} {s[i:i+3000]}", flush=True)
    return h
for n in (1, 2):
    h = foto(n); u.PostMessageW(h, 0x111, 1, 0); time.sleep(3)
foto(3)
for _ in range(60):
    if (pf / "BIM Bridge/resumen.txt").exists(): break
    time.sleep(1)
time.sleep(5); foto(4); p.kill()
