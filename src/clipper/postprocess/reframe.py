"""Enquadramento que acompanha o rosto (spec 002, US10, FR-021/022, research R20/R21, T202).

1. Detecta rostos a ~5 quadros/s com YuNet (modelo em `models/`, MIT); sem ele, Haar do OpenCV.
2. Escolhe, quadro a quadro, o rosto mais próximo do anterior (não pula para outra pessoa à toa).
3. Suaviza o caminho: preenche buracos, mediana (tira tremida da detecção), zona morta (não se mexe por pouco)
   e média móvel exponencial (movimento de câmera, não de robô).
4. Gera um arquivo `sendcmd` que move o filtro `crop` do ffmpeg a cada 0,1 s.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
YUNET = ROOT / "models" / "face_detection_yunet_2023mar.onnx"
DET_W = 640

Detection = tuple[float, float, float, float, float]  # x, y, w, h, confiança (pixels da imagem reduzida)


@dataclass(frozen=True)
class FaceTrack:
    times: list[float]            # segundos desde o início do trecho
    cx: list[float | None]        # centro do rosto (pixels do vídeo de origem); None = não achou
    cy: list[float | None]
    size: list[float | None]
    width: int
    height: int

    @property
    def found_ratio(self) -> float:
        return sum(c is not None for c in self.cx) / len(self.cx) if self.cx else 0.0


def make_detector(width: int, height: int) -> Callable[[object], list[Detection]] | None:
    """Detector para quadros já reduzidos a `width`×`height`. YuNet se disponível, senão Haar."""
    try:
        import cv2  # type: ignore[import-not-found]
    except ImportError:
        return None
    if YUNET.is_file() and hasattr(cv2, "FaceDetectorYN"):
        try:
            yn = cv2.FaceDetectorYN.create(str(YUNET), "", (width, height), 0.7, 0.3, 50)

            def detect_yunet(frame: object) -> list[Detection]:
                _, faces = yn.detect(frame)
                return [(float(f[0]), float(f[1]), float(f[2]), float(f[3]), float(f[14]))
                        for f in (faces if faces is not None else [])]

            return detect_yunet
        except cv2.error:
            pass
    casc = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    if casc.empty():
        return None

    def detect_haar(frame: object) -> list[Detection]:
        g = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        return [(float(x), float(y), float(w), float(h), 0.8)
                for x, y, w, h in casc.detectMultiScale(g, 1.1, 5, minSize=(18, 18))]

    return detect_haar


def pick(dets: list[Detection], prev: tuple[float, float] | None, region: tuple[float, float, float, float] | None,
         min_size: float) -> Detection | None:
    """Rosto do quadro: dentro da região (se houver), grande o bastante, o mais perto do anterior."""
    ok = [d for d in dets if d[3] >= min_size]
    if region is not None:
        rx, ry, rw, rh = region
        ok = [d for d in ok if rx <= d[0] + d[2] / 2 <= rx + rw and ry <= d[1] + d[3] / 2 <= ry + rh]
    if not ok:
        return None
    if prev is None:
        return max(ok, key=lambda d: d[2] * d[3] * d[4])
    px, py = prev
    return min(ok, key=lambda d: (d[0] + d[2] / 2 - px) ** 2 + (d[1] + d[3] / 2 - py) ** 2 - d[2] * d[3])


def track_faces(src: Path, start: float = 0.0, end: float | None = None, fps: float = 5.0,
                region: tuple[int, int, int, int] | None = None, min_face_frac: float = 0.025) -> FaceTrack | None:
    """Caminho do rosto entre `start` e `end` (segundos do arquivo). `region` em pixels da origem."""
    try:
        import cv2  # type: ignore[import-not-found]
    except ImportError:
        return None
    cap = cv2.VideoCapture(str(src))
    fw, fh = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    vfps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    if not fw or not fh:
        cap.release()
        return None
    scale = DET_W / fw
    dh = int(round(fh * scale))
    detect = make_detector(DET_W, dh)
    if detect is None:
        cap.release()
        return None
    reg = tuple(v * scale for v in region) if region else None
    if start > 0:
        cap.set(cv2.CAP_PROP_POS_MSEC, start * 1000)
    step = max(1, int(round(vfps / fps)))
    times: list[float] = []
    cx: list[float | None] = []
    cy: list[float | None] = []
    sz: list[float | None] = []
    prev: tuple[float, float] | None = None
    i = 0
    while True:
        if not cap.grab():
            break
        t = (cap.get(cv2.CAP_PROP_POS_MSEC) or (start * 1000 + i * 1000 / vfps)) / 1000
        if end is not None and t > end:
            break
        if i % step == 0:
            ok, frame = cap.retrieve()
            if not ok:
                break
            d = pick(detect(cv2.resize(frame, (DET_W, dh))), prev, reg, dh * min_face_frac)  # type: ignore[arg-type]
            times.append(max(0.0, t - start))
            if d is None:
                cx.append(None), cy.append(None), sz.append(None)
            else:
                prev = (d[0] + d[2] / 2, d[1] + d[3] / 2)
                cx.append(prev[0] / scale), cy.append(prev[1] / scale), sz.append(d[3] / scale)
        i += 1
    cap.release()
    if not times:
        return None
    return FaceTrack(times, cx, cy, sz, fw, fh)


def fill_gaps(values: list[float | None]) -> list[float] | None:
    """Buracos curtos repetem o último valor visto (ou o primeiro, no começo)."""
    known = [v for v in values if v is not None]
    if not known:
        return None
    out: list[float] = []
    last = known[0]
    for v in values:
        last = v if v is not None else last
        out.append(last)
    return out


def median_filter(values: list[float], k: int = 5) -> list[float]:
    h = k // 2
    out = []
    for i in range(len(values)):
        win = sorted(values[max(0, i - h): i + h + 1])
        out.append(win[len(win) // 2])
    return out


def smooth(values: list[float], deadzone: float, alpha: float = 0.25) -> list[float]:
    """Zona morta + média exponencial: a câmera só anda quando o rosto sai da zona, e anda devagar."""
    if not values:
        return []
    target = values[0]
    pos = values[0]
    out = []
    for v in values:
        if abs(v - target) > deadzone:
            target = v
        pos += alpha * (target - pos)
        out.append(pos)
    return out


def crop_path(track: FaceTrack, axis: str, crop_size: float, lo: float, hi: float, scale: float = 1.0,
              deadzone_frac: float = 0.06) -> list[tuple[float, int]] | None:
    """Posição do canto do recorte (x ou y) ao longo do tempo, já limitada a [lo, hi] e em pixels pares.

    `scale` converte pixels da origem para os pixels onde o crop roda (ex.: depois de um scale).
    """
    raw = fill_gaps(track.cx if axis == "x" else track.cy)
    if raw is None:
        return None
    centers = [c * scale for c in median_filter(raw)]
    tl = smooth([c - crop_size / 2 for c in centers], deadzone=crop_size * deadzone_frac)
    return [(t, int(min(max(lo, v), hi)) // 2 * 2) for t, v in zip(track.times, tl, strict=True)]


def resample(path: list[tuple[float, int]], step: float = 0.1) -> list[tuple[float, int]]:
    """Interpola para um passo fixo (sendcmd a cada 0,1 s → movimento contínuo)."""
    if not path:
        return []
    out = []
    t, j = 0.0, 0
    end = path[-1][0]
    while t <= end + 1e-9:
        while j + 1 < len(path) and path[j + 1][0] < t:
            j += 1
        if j + 1 < len(path) and path[j + 1][0] > path[j][0]:
            (t0, v0), (t1, v1) = path[j], path[j + 1]
            a = min(max((t - t0) / (t1 - t0), 0.0), 1.0)
            v = v0 + a * (v1 - v0)
        else:
            v = path[j][1]
        out.append((round(t, 2), int(v) // 2 * 2))
        t += step
    return out


def sendcmd_text(path: list[tuple[float, int]], target: str = "crop@cam", param: str = "x",
                 remap: Callable[[float], float | None] | None = None) -> str:
    """Arquivo do filtro `sendcmd`: só emite comando quando a posição muda.

    `remap` converte o tempo do trecho para o tempo do vídeo final (quando pausas são removidas);
    tempos que caem numa pausa cortada (None) são pulados.
    """
    lines: list[str] = []
    last: int | None = None
    for t, v in resample(path):
        tt = remap(t) if remap else t
        if tt is None or v == last:
            continue
        lines.append(f"{tt:.2f} {target} {param} {v};")
        last = v
    return "\n".join(lines) + ("\n" if lines else "")


def is_static(path: list[tuple[float, int]], tolerance: int = 6) -> bool:
    vals = [v for _, v in path]
    return not vals or max(vals) - min(vals) <= tolerance
