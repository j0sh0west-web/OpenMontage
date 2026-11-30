"""Stream-aware 9:16 layout analysis for gameplay / streamer footage.

Used by ``auto_reframe`` when ``layout`` is ``"auto"`` or ``"stacked"``.
Pure analysis helpers: sample frames with OpenCV, locate a webcam overlay
(small, stable face near the frame edge), and track on-screen action via
frame-difference energy so the gameplay crop follows the action instead of
sitting dead centre. Rendering stays in ``auto_reframe`` (FFmpeg).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from statistics import median, pstdev

ANALYSIS_WIDTH = 320


@dataclass
class StreamAnalysis:
    src_w: int
    src_h: int
    timestamps: list[float] = field(default_factory=list)
    # Webcam overlay box in source pixels (x, y, w, h) or None.
    webcam_face: tuple[float, float, float, float] | None = None
    face_hit_rate: float = 0.0
    # Per-sample column/row motion energy (analysis resolution).
    col_energy: list[list[float]] = field(default_factory=list)
    row_energy: list[list[float]] = field(default_factory=list)
    scale: float = 1.0  # source px per analysis px

    @property
    def has_webcam_overlay(self) -> bool:
        return self.webcam_face is not None


def available() -> bool:
    try:
        import cv2  # noqa: F401
        import numpy  # noqa: F401
        return True
    except ImportError:
        return False


def analyze(path: Path, sample_fps: float = 4.0) -> StreamAnalysis | None:
    """Sample the clip once: faces (webcam detection) + motion energy."""
    if not available():
        return None
    import cv2
    import numpy as np

    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        return None
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    src_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    src_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    step = max(1, round(fps / sample_fps))
    scale = src_w / ANALYSIS_WIDTH
    aw, ah = ANALYSIS_WIDTH, max(2, round(src_h / scale))

    # Haar cascades were dropped in OpenCV 5; without them webcam detection is
    # skipped (pass ``webcam_box`` explicitly) and action tracking still works.
    cascade = None
    if hasattr(cv2, "CascadeClassifier") and hasattr(cv2, "data"):
        cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    res = StreamAnalysis(src_w=src_w, src_h=src_h, scale=scale)
    # All detections per sample; gameplay can produce sporadic false faces, so
    # the webcam is taken as the most persistent face *location* (grid cluster).
    dets_by_sample: list[list[tuple[float, float, float, float]]] = []
    prev = None
    idx = 0
    samples = 0
    while True:
        ok = cap.grab()
        if not ok:
            break
        if idx % step == 0:
            ok, frame = cap.retrieve()
            if not ok:
                break
            samples += 1
            small = cv2.resize(frame, (aw, ah), interpolation=cv2.INTER_AREA)
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            # Faces on a 640px-wide frame: enough to catch small webcam overlays.
            fw = 640
            fh = max(2, round(src_h * fw / src_w))
            face_gray = cv2.cvtColor(cv2.resize(frame, (fw, fh)), cv2.COLOR_BGR2GRAY)
            dets = cascade.detectMultiScale(face_gray, 1.1, 5, minSize=(18, 18)) if cascade is not None else ()
            k = src_w / fw
            dets_by_sample.append([(x * k, y * k, w * k, h * k) for x, y, w, h in dets])
            if prev is not None:
                diff = cv2.absdiff(gray, prev).astype(np.float32)
                diff[diff < 12] = 0  # ignore compression noise
                res.col_energy.append(diff.sum(axis=0).tolist())
                res.row_energy.append(diff.sum(axis=1).tolist())
                res.timestamps.append(idx / fps)
            prev = gray
        idx += 1
    cap.release()

    faces = _persistent_faces(dets_by_sample, src_w, src_h)
    res.face_hit_rate = len(faces) / samples if samples else 0.0
    if faces and res.face_hit_rate >= 0.35:
        cx = [f[0] + f[2] / 2 for f in faces]
        cy = [f[1] + f[3] / 2 for f in faces]
        fw_med = median(f[2] for f in faces)
        stable = pstdev(cx) < src_w * 0.05 and pstdev(cy) < src_h * 0.05
        small_face = fw_med < src_w * 0.15
        mx, my = median(cx) / src_w, median(cy) / src_h
        off_centre = mx < 0.33 or mx > 0.67 or my < 0.28 or my > 0.72
        if stable and small_face and off_centre:
            res.webcam_face = (median(cx), median(cy), fw_med, median(f[3] for f in faces))
    return res


def _persistent_faces(dets_by_sample, src_w: int, src_h: int):
    """Faces belonging to the most frequently occupied location (one per sample)."""
    cell_w, cell_h = src_w * 0.08, src_h * 0.08
    counts: dict[tuple[int, int], int] = {}
    for dets in dets_by_sample:
        for cell in {(int((x + w / 2) // cell_w), int((y + h / 2) // cell_h)) for x, y, w, h in dets}:
            counts[cell] = counts.get(cell, 0) + 1
    if not counts:
        return []
    bx, by = max(counts, key=counts.get)
    out = []
    for dets in dets_by_sample:
        near = [d for d in dets
                if abs((d[0] + d[2] / 2) // cell_w - bx) <= 1 and abs((d[1] + d[3] / 2) // cell_h - by) <= 1]
        if near:
            out.append(max(near, key=lambda d: d[2] * d[3]))
    return out


def webcam_box(a: StreamAnalysis, panel_aspect: float) -> tuple[int, int, int, int]:
    """Crop box around the webcam face matching ``panel_aspect`` (w/h)."""
    cx, cy, fw, _ = a.webcam_face  # type: ignore[misc]
    w = min(a.src_w, fw * 3.4)
    h = w / panel_aspect
    if h > a.src_h:
        h = a.src_h
        w = h * panel_aspect
    x = min(max(0, cx - w / 2), a.src_w - w)
    y = min(max(0, cy - h * 0.45), a.src_h - h)
    return _even(x), _even(y), _even(w), _even(h)


def action_track(
    a: StreamAnalysis,
    crop_w: int,
    crop_h: int,
    exclude: tuple[int, int, int, int] | None = None,
    centre_bias: float = 0.25,
    deadzone_frac: float = 0.06,
) -> tuple[list[float], list[int], list[int]]:
    """Return (timestamps, xs, ys) for a crop window following motion energy.

    For each sample the window position maximising enclosed motion energy is
    chosen (blended toward centre when the scene is calm), then smoothed with a
    dead-zone + EMA so the virtual camera pans calmly rather than jittering.
    """
    import numpy as np

    s = a.scale
    cw, ch = crop_w / s, crop_h / s
    raw_x: list[float] = []
    raw_y: list[float] = []
    for col, row in zip(a.col_energy, a.row_energy):
        col = np.asarray(col, dtype=np.float64)
        row = np.asarray(row, dtype=np.float64)
        if exclude is not None:
            ex, ey, ew, eh = (v / s for v in exclude)
            # Remove the webcam overlay's contribution so it can't steal focus.
            col[int(ex):int(ex + ew)] *= 0.0
            row[int(ey):int(ey + eh)] *= 0.3
        raw_x.append(_best_window(col, cw, centre_bias) * s)
        raw_y.append(_best_window(row, ch, centre_bias) * s)

    if not raw_x:
        return [0.0], [_even((a.src_w - crop_w) / 2)], [_even((a.src_h - crop_h) / 2)]

    xs = _calm(raw_x, a.src_w * deadzone_frac)
    ys = _calm(raw_y, a.src_h * deadzone_frac)
    max_x, max_y = a.src_w - crop_w, a.src_h - crop_h
    xs_i = [_even(min(max(0, v), max_x)) for v in xs]
    ys_i = [_even(min(max(0, v), max_y)) for v in ys]
    return list(a.timestamps), xs_i, ys_i


def _best_window(energy, win: float, centre_bias: float) -> float:
    import numpy as np

    n = len(energy)
    w = int(round(win))
    if w >= n:
        return 0.0
    csum = np.concatenate([[0.0], np.cumsum(energy)])
    sums = csum[w:] - csum[:-w]  # sum for window starting at i
    centre = (n - w) / 2
    total = sums.max()
    if total <= 0:
        return centre
    best = float(np.argmax(sums))
    # Confidence = how concentrated the motion is inside the best window
    # (0 = spread evenly / calm, 1 = all action in the window). Diffuse
    # scenes drift back toward centre instead of chasing noise.
    share = total / (energy.sum() + 1e-9)
    base = w / n
    confidence = min(1.0, max(0.0, (share - base) / (1 - base + 1e-9)))
    k = centre_bias * (1 - confidence)
    return best * (1 - k) + centre * k


def _calm(values: list[float], deadzone: float, alpha: float = 0.45) -> list[float]:
    """Dead-zone hold + EMA + centred moving average."""
    out: list[float] = []
    target = values[0]
    cur = values[0]
    for v in values:
        if abs(v - target) > deadzone:
            target = v
        cur = cur + alpha * (target - cur)
        out.append(cur)
    win = 3
    sm = []
    for i in range(len(out)):
        lo, hi = max(0, i - win // 2), min(len(out), i + win // 2 + 1)
        sm.append(sum(out[lo:hi]) / (hi - lo))
    return sm


def _even(v: float) -> int:
    i = int(round(v))
    return i - (i % 2)
