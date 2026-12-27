import csv
import json
import re
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

import cv2
import mss
import numpy as np

# ==========================================================
# CONFIGURACIÓN PRINCIPAL
# ==========================================================
MONITOR_INDEX = 2            # Fijado en 2 según tu monitor del juego
NUM_DECKS = 6                # Mazos estimados en el zapato para True Count (Hi-Lo)
DAS_ALLOWED = True           # True si el juego permite doblar después de Split
RESPLIT_ALLOWED = True       # True si el juego permite volver a dividir un nuevo par
SURRENDER_ALLOWED = True     # True (en el video aparece el botón Surrender)

MATCH_THRESHOLD = 0.68       # Margen por defecto (0.45 - 0.95). Ajustable en vivo con + / -
INK_THRESHOLD = 135          # Umbral para separar tinta negra/roja del fondo de la carta
GREEN_FELT_MIN_RATIO = 0.25  # Mínimo de fieltro verde para validar vista cenital
STABILITY_FRAMES = 4         # Lecturas estables seguidas antes de bloquear una carta en la mano
EMPTY_CARD_WHITE_RATIO = 0.04  # Área mínima sólida de carta (ignora letras finas del tapete)
EMPTY_RESET_FRAMES = 6       # Cuadros vacíos seguidos para iniciar nueva ronda
NEW_ROUND_DISJOINT_FRAMES = 3  # < STABILITY_FRAMES: reinicia antes de mezclar si todo cambió
ROUND_TIMEOUT_SEC = 28.0     # >13s porque la animación de P1 y dealer dura ~12-13s
PREVIEW_MAX_WIDTH = 1020     # Ancho máximo de la ventana de vista previa

CAPTURE_PAD_X = 0.04         # Margen extra al abrir D / P / I / O / U para no cortar bordes
CAPTURE_PAD_Y = 0.04

# Variantes de tolerancia precalculadas al cargar cada plantilla (escala, ángulo en grados)
PLAYER_VARIANTS = (
    [(s, a) for s in (0.92, 1.00, 1.08) for a in (-7.0, 0.0, 7.0)]
    + [(0.86, 0.0), (1.15, 0.0)]
)
SMALL_CARD_VARIANTS = [(s, a) for s in (0.92, 1.00, 1.08) for a in (-5.0, 0.0, 5.0)]
SPLIT_FALLBACK_VARIANTS = [
    (0.72, 0.0),
    (0.80, -6.0), (0.80, 0.0), (0.80, 6.0),
    (0.90, -6.0), (0.90, 0.0), (0.90, 6.0),
    (1.00, 0.0), (1.08, 0.0),
]

ZONE_SPECS = {
    "dealer": {
        "roi_key": "dealer_roi",
        "dir_name": "dealer",
        "label_ascii": "DEALER",
        "color": (255, 160, 0),
        "box_color": (0, 255, 255),
        "top_ratio": 0.65,
        "blur_sigma": 0.50,
        "variants": SMALL_CARD_VARIANTS,
    },
    "player": {
        "roi_key": "player_roi",
        "dir_name": "player",
        "label_ascii": "TU MANO (P2)",
        "color": (255, 0, 255),
        "box_color": (0, 255, 0),
        "top_ratio": 0.65,
        "blur_sigma": 0.70,
        "variants": PLAYER_VARIANTS,
    },
    "split_l": {
        "roi_key": "split_l_roi",
        "dir_name": "split",
        "label_ascii": "SPLIT IZQ",
        "color": (255, 220, 0),
        "box_color": (255, 255, 0),
        "top_ratio": 0.65,
        "blur_sigma": 0.65,
        "variants": SMALL_CARD_VARIANTS,
    },
    "split_r": {
        "roi_key": "split_r_roi",
        "dir_name": "split",
        "label_ascii": "SPLIT DER",
        "color": (0, 210, 255),
        "box_color": (0, 255, 180),
        "top_ratio": 0.65,
        "blur_sigma": 0.65,
        "variants": SMALL_CARD_VARIANTS,
    },
    "p1": {
        "roi_key": "p1_roi",
        "dir_name": "p1",
        "label_ascii": "JUGADOR 1 (IZQ)",
        "color": (255, 120, 120),
        "box_color": (120, 200, 255),
        "top_ratio": 0.85,
        "blur_sigma": 0.50,
        "variants": SMALL_CARD_VARIANTS,
    },
    "p3": {
        "roi_key": "p3_roi",
        "dir_name": "p3",
        "label_ascii": "JUGADOR 3 (DER)",
        "color": (120, 255, 220),
        "box_color": (255, 220, 120),
        "top_ratio": 0.85,
        "blur_sigma": 0.50,
        "variants": SMALL_CARD_VARIANTS,
    },
}

BASE_DIR = Path(__file__).resolve().parent
CONFIG_FILE = BASE_DIR / "doaxvv_config.json"
HISTORY_FILE = BASE_DIR / "historial_partidas.csv"
TEMPLATES_DIR = BASE_DIR / "templates"

DEFAULT_CONFIG = {
    "game_area": [0.0, 0.0, 1.0, 1.0],
    "felt_roi": [0.22, 0.12, 0.78, 0.48],
    "dealer_roi": [0.4448, 0.2481, 0.6083, 0.4389],
    "player_roi": [0.3755, 0.5639, 0.6823, 0.9083],
    "split_l_roi": [0.300, 0.560, 0.495, 0.820],
    "split_r_roi": [0.505, 0.560, 0.700, 0.820],
    "p1_roi": [0.000, 0.360, 0.145, 0.590],
    "p3_roi": [0.855, 0.360, 1.000, 0.590],
}

ROI_INFO = {
    "dealer_roi": ("1: Marco CARTAS DEL DEALER", (255, 160, 0), "Dealer actual"),
    "player_roi": ("2: Marco TU MANO (P2 centro)", (255, 0, 255), "P2 actual"),
    "felt_roi": ("3: Marco FIELTRO VERDE", (0, 200, 0), "Fieltro actual"),
    "game_area": ("4: Marco VENTANA DEL JUEGO", (0, 255, 255), "Juego actual"),
    "p1_roi": ("5: Marco JUGADOR 1 (izq - opcional)", (255, 120, 120), "P1 actual"),
    "p3_roi": ("6: Marco JUGADOR 3 (der - opcional)", (120, 255, 220), "P3 actual"),
    "split_l_roi": ("7: Marco SPLIT MANO IZQ", (255, 220, 0), "Split IZQ actual"),
    "split_r_roi": ("8: Marco SPLIT MANO DER", (0, 210, 255), "Split DER actual"),
}

HISTORY_FIELDS = [
    "round_id", "timestamp", "outcome", "dealer_up", "dealer_final",
    "player_initial", "player_final", "hand_type", "initial_total",
    "recommended_action", "was_split", "rc", "tc", "cards_seen", "threshold",
]

OUTCOME_LABELS = {
    "WIN": "GANO",
    "PUSH": "EMPATE",
    "LOSE": "PERDIO",
    "BUST": "BUST",
    "MISREAD": "MAL LEIDO",
}

RANK_REGEX = re.compile(r"^(10|[2-9AJQK])(?:[_\-].*)?$")
HILO_VALUES = {
    "2": 1, "3": 1, "4": 1, "5": 1, "6": 1,
    "7": 0, "8": 0, "9": 0,
    "10": -1, "J": -1, "Q": -1, "K": -1, "A": -1,
}

# ==========================================================
# UTILIDADES DE ARCHIVOS (soporta rutas con tildes y eñes)
# ==========================================================
def ensure_dirs():
    for spec in ZONE_SPECS.values():
        (TEMPLATES_DIR / spec["dir_name"]).mkdir(parents=True, exist_ok=True)


def load_config():
    cfg = {k: list(v) for k, v in DEFAULT_CONFIG.items()}
    if CONFIG_FILE.exists():
        try:
            saved = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            for k in DEFAULT_CONFIG:
                if k in saved and isinstance(saved[k], list) and len(saved[k]) == 4:
                    cfg[k] = [float(x) for x in saved[k]]
        except Exception as e:
            print(f"[AVISO] No se pudo leer {CONFIG_FILE.name}: {e}. Usando defaults.")
    return cfg


def save_config(cfg):
    CONFIG_FILE.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    print(f"[OK] Configuración guardada en {CONFIG_FILE.name}")


def imread_unicode(path: Path):
    data = np.fromfile(str(path), dtype=np.uint8)
    if data.size == 0:
        return None
    return cv2.imdecode(data, cv2.IMREAD_GRAYSCALE)


def imwrite_unicode(path: Path, img):
    ok, buf = cv2.imencode(".png", img)
    if ok:
        buf.tofile(str(path))
    return ok


def parse_rank_from_stem(stem: str):
    m = RANK_REGEX.match(stem.strip().upper())
    return m.group(1) if m else None


# ==========================================================
# REGISTRO DE RESULTADOS Y ANÁLISIS DE PATRONES (CSV)
# ==========================================================
class PatternTracker:
    """
    Persiste cada mano etiquetada con los botones clicables en historial_partidas.csv
    y calcula estadísticas reales (win rate, bust rate, rendimiento por TC y mala lectura).
    No altera la estrategia matemática básica S17 por muestras pequeñas.
    """
    def __init__(self, csv_path: Path):
        self.csv_path = csv_path
        self.records = []
        self.next_round_id = 1
        self._load()

    def _load(self):
        if not self.csv_path.exists():
            return
        max_id = 0
        try:
            with self.csv_path.open("r", encoding="utf-8-sig", newline="") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    try:
                        rid = int(row.get("round_id", 0) or 0)
                        max_id = max(max_id, rid)
                        row["round_id"] = str(rid)
                        self.records.append(row)
                    except ValueError:
                        continue
        except Exception as e:
            print(f"[AVISO] No se pudo leer {self.csv_path.name}: {e}")
        self.next_round_id = max_id + 1

    def new_round_id(self) -> int:
        rid = self.next_round_id
        self.next_round_id += 1
        return rid

    def _rewrite_csv(self):
        with self.csv_path.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=HISTORY_FIELDS)
            writer.writeheader()
            for row in self.records:
                writer.writerow({k: row.get(k, "") for k in HISTORY_FIELDS})

    def _append_csv(self, row: dict):
        file_exists = self.csv_path.exists() and self.csv_path.stat().st_size > 0
        with self.csv_path.open("a", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=HISTORY_FIELDS)
            if not file_exists:
                writer.writeheader()
            writer.writerow({k: row.get(k, "") for k in HISTORY_FIELDS})

    def _safe_float(self, val, default=0.0):
        try:
            return float(val)
        except (TypeError, ValueError):
            return default

    def counts(self):
        c = Counter(r.get("outcome", "") for r in self.records)
        return c["WIN"], c["PUSH"], c["LOSE"], c["BUST"], c["MISREAD"]

    def short_hud_stats(self):
        w, p, l, b, m = self.counts()
        resolved = w + l + b
        wr_txt = f"{(w / resolved) * 100:.0f}%" if resolved > 0 else "--"
        return f"G:{w} E:{p} P:{l} B:{b} ML:{m} | WR:{wr_txt}"

    def record_outcome(self, outcome: str, snapshot: dict):
        if snapshot is None:
            return False, "No hay mano reciente para registrar"

        rid_str = str(snapshot["round_id"])
        row = {
            "round_id": rid_str,
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "outcome": outcome,
            "dealer_up": snapshot.get("dealer_up", ""),
            "dealer_final": snapshot.get("dealer_final", ""),
            "player_initial": snapshot.get("player_initial", ""),
            "player_final": snapshot.get("player_final", ""),
            "hand_type": snapshot.get("hand_type", ""),
            "initial_total": snapshot.get("initial_total", ""),
            "recommended_action": snapshot.get("recommended_action", ""),
            "was_split": str(bool(snapshot.get("was_split", False))),
            "rc": snapshot.get("rc", 0),
            "tc": f"{self._safe_float(snapshot.get('tc', 0.0)):+.2f}",
            "cards_seen": snapshot.get("cards_seen", 0),
            "threshold": f"{self._safe_float(snapshot.get('threshold', 0.0)):.2f}",
        }

        corrected = False
        if self.records and self.records[-1].get("round_id") == rid_str:
            if self.records[-1].get("outcome") == outcome:
                return False, f"Ronda #{rid_str} ya marcada como {OUTCOME_LABELS[outcome]}"
            prev = self.records[-1].get("outcome", "")
            self.records[-1] = row
            self._rewrite_csv()
            corrected = True
            header = f"[HISTORIAL] Corregida ronda #{rid_str}: {OUTCOME_LABELS.get(prev, prev)} -> {OUTCOME_LABELS[outcome]}"
        else:
            self.records.append(row)
            self._append_csv(row)
            header = f"[HISTORIAL] Guardada ronda #{rid_str}: {OUTCOME_LABELS[outcome]}"

        print("\n" + "-" * 62)
        print(f"{header} | D:{row['dealer_final']} vs P2:{row['player_final']} (rec: {row['recommended_action']})")
        self.print_insights(row)
        print("-" * 62)

        tag = "Corregido" if corrected else "Guardado"
        return True, f"{tag}: {OUTCOME_LABELS[outcome]} (D:{row['dealer_up']} vs P2:{row['player_initial']})"

    def print_insights(self, latest_row=None):
        w, p, l, b, m = self.counts()
        decided = w + p + l + b
        resolved = w + l + b

        if decided > 0:
            wr = (w / resolved) * 100.0 if resolved > 0 else 0.0
            br = (b / decided) * 100.0
            print(f"  Resumen ({decided} rondas válidas | {m} mal leídas): G:{w} E:{p} P:{l} B:{b} | WR:{wr:.1f}% | Bust:{br:.1f}%")

        # Comparación por True Count (ayuda a verificar si el zapato es real o se baraja cada mano)
        tc_pos = [r for r in self.records if r.get("outcome") in ("WIN", "LOSE", "BUST") and self._safe_float(r.get("tc")) >= 1.0]
        tc_low = [r for r in self.records if r.get("outcome") in ("WIN", "LOSE", "BUST") and self._safe_float(r.get("tc")) <= 0.0]
        if len(tc_pos) >= 5 and len(tc_low) >= 5:
            wr_pos = (sum(1 for r in tc_pos if r["outcome"] == "WIN") / len(tc_pos)) * 100.0
            wr_low = (sum(1 for r in tc_low if r["outcome"] == "WIN") / len(tc_low)) * 100.0
            print(f"  Patrón Hi-Lo -> TC>=+1: {wr_pos:.0f}% ({len(tc_pos)}m) | TC<=0: {wr_low:.0f}% ({len(tc_low)}m)")

        if latest_row is not None:
            if latest_row["outcome"] == "MISREAD":
                recent_mis = sum(1 for r in self.records[-10:] if r.get("outcome") == "MISREAD")
                if recent_mis >= 2:
                    print(f"  * Alerta lectura: {recent_mis} errores en las últimas 10 rondas. Ajusta +/- o revisa plantillas.")
            else:
                act = latest_row.get("recommended_action", "")
                act_rows = [r for r in self.records if r.get("outcome") in ("WIN", "LOSE", "BUST") and r.get("recommended_action") == act]
                if len(act_rows) >= 3:
                    aw = sum(1 for r in act_rows if r["outcome"] == "WIN")
                    ab = sum(1 for r in act_rows if r["outcome"] == "BUST")
                    print(f"  Acción '{act}' ({len(act_rows)}m): G:{aw} ({(aw/len(act_rows))*100:.0f}%) | Bust:{ab}")

                key_rows = [
                    r for r in self.records
                    if r.get("outcome") in ("WIN", "LOSE", "BUST")
                    and r.get("dealer_up") == latest_row.get("dealer_up")
                    and r.get("initial_total") == latest_row.get("initial_total")
                    and r.get("hand_type") == latest_row.get("hand_type")
                ]
                if len(key_rows) >= 3:
                    kw = sum(1 for r in key_rows if r["outcome"] == "WIN")
                    kb = sum(1 for r in key_rows if r["outcome"] == "BUST")
                    print(
                        f"  Misma mano ({latest_row.get('hand_type')} {latest_row.get('initial_total')} "
                        f"vs {latest_row.get('dealer_up')}, {len(key_rows)}m): G:{kw} | Bust:{kb}"
                    )


# ==========================================================
# PREPROCESAMIENTO Y BANCO DE PLANTILLAS TOLERANTE
# ==========================================================
def trim_binary_template(bin_img, pad=1):
    pts = cv2.findNonZero(bin_img)
    if pts is None:
        return bin_img
    x, y, w, h = cv2.boundingRect(pts)
    x1 = max(0, x - pad)
    y1 = max(0, y - pad)
    x2 = min(bin_img.shape[1], x + w + pad)
    y2 = min(bin_img.shape[0], y + h + pad)
    return bin_img[y1:y2, x1:x2]


def soft_blur(img, sigma: float):
    if sigma <= 0.0:
        return img
    return cv2.GaussianBlur(img, (3, 3), sigma)


def _rotate_and_scale(bin_img, scale: float, angle: float):
    h, w = bin_img.shape[:2]
    nw_s = max(4, int(round(w * scale)))
    nh_s = max(4, int(round(h * scale)))
    interp = cv2.INTER_CUBIC if scale > 1.0 else cv2.INTER_AREA
    scaled = cv2.resize(bin_img, (nw_s, nh_s), interpolation=interp)

    if abs(angle) < 0.1:
        return scaled

    sh, sw = scaled.shape[:2]
    cx, cy = sw / 2.0, sh / 2.0
    mat = cv2.getRotationMatrix2D((cx, cy), angle, 1.0)
    cos = abs(mat[0, 0])
    sin = abs(mat[0, 1])
    out_w = max(4, int(round(sh * sin + sw * cos)))
    out_h = max(4, int(round(sh * cos + sw * sin)))
    mat[0, 2] += (out_w / 2.0) - cx
    mat[1, 2] += (out_h / 2.0) - cy
    return cv2.warpAffine(
        scaled, mat, (out_w, out_h),
        flags=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=0,
    )


def _load_bank_from_folder(folder: Path, variants, blur_sigma: float):
    bank = []
    file_count = 0
    for p in sorted(folder.glob("*.png")):
        rank = parse_rank_from_stem(p.stem)
        if not rank:
            continue
        raw = imread_unicode(p)
        if raw is None or raw.size == 0:
            continue
        _, bin_img = cv2.threshold(raw, 127, 255, cv2.THRESH_BINARY)
        trimmed = trim_binary_template(bin_img, pad=1)
        if cv2.countNonZero(trimmed) == 0:
            continue
        file_count += 1
        for scale, angle in variants:
            v_img = _rotate_and_scale(trimmed, scale, angle)
            v_img = trim_binary_template(v_img, pad=1)
            v_soft = soft_blur(v_img, blur_sigma)
            if v_soft.size == 0 or float(v_soft.std()) < 1.0:
                continue
            bank.append((rank, v_soft, p.name))
    return bank, file_count


def load_zone_templates(zone_name: str):
    spec = ZONE_SPECS[zone_name]
    folder = TEMPLATES_DIR / spec["dir_name"]
    return _load_bank_from_folder(folder, spec["variants"], spec["blur_sigma"])


def load_split_bank():
    split_dir = TEMPLATES_DIR / "split"
    bank, count = _load_bank_from_folder(split_dir, SMALL_CARD_VARIANTS, ZONE_SPECS["split_l"]["blur_sigma"])
    if count > 0:
        return bank, count, "templates/split"
    player_dir = TEMPLATES_DIR / "player"
    bank, count = _load_bank_from_folder(player_dir, SPLIT_FALLBACK_VARIANTS, ZONE_SPECS["split_l"]["blur_sigma"])
    return bank, count, "templates/player (multi-escala)"


def preprocess_card_roi(bgr):
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    green_mask = cv2.inRange(hsv, np.array([35, 35, 25]), np.array([95, 255, 220]))
    cleaned = bgr.copy()
    cleaned[green_mask > 0] = (255, 255, 255)
    min_channel = np.min(cleaned, axis=2)
    _, binary = cv2.threshold(min_channel, INK_THRESHOLD, 255, cv2.THRESH_BINARY_INV)
    return binary


def card_surface_ratio(bgr):
    if bgr.size == 0:
        return 0.0
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, np.array([0, 0, 165]), np.array([179, 80, 255]))
    k = 5 if min(bgr.shape[:2]) < 120 else 7
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (k, k))
    solid = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
    return float(np.count_nonzero(solid)) / float(solid.size)


def io_min(box_a, box_b):
    ax1, ay1, ax2, ay2 = box_a
    bx1, by1, bx2, by2 = box_b
    iw = max(0, min(ax2, bx2) - max(ax1, bx1))
    ih = max(0, min(ay2, by2) - max(ay1, by1))
    inter = iw * ih
    if inter <= 0:
        return 0.0
    area_a = max(1, (ax2 - ax1) * (ay2 - ay1))
    area_b = max(1, (bx2 - bx1) * (by2 - by1))
    return inter / float(min(area_a, area_b))


def detect_ranks(bgr_roi, variant_bank, threshold, top_ratio, blur_sigma):
    if bgr_roi.size == 0 or not variant_bank:
        return [], []

    bin_full = preprocess_card_roi(bgr_roi)
    search_h = max(1, int(bin_full.shape[0] * top_ratio))
    search_img = soft_blur(bin_full[:search_h, :], blur_sigma)
    if float(search_img.std()) < 1.0:
        return [], []

    candidates = []
    for rank, tpl, _ in variant_bank:
        th, tw = tpl.shape[:2]
        if th > search_img.shape[0] or tw > search_img.shape[1]:
            continue
        res = cv2.matchTemplate(search_img, tpl, cv2.TM_CCOEFF_NORMED)
        ys, xs = np.where(np.isfinite(res) & (res >= threshold))
        for y, x in zip(ys, xs):
            candidates.append((float(res[y, x]), int(x), int(y), tw, th, rank))

    candidates.sort(key=lambda item: item[0], reverse=True)
    kept = []
    for score, x, y, tw, th, rank in candidates:
        cur_box = (x, y, x + tw, y + th)
        duplicate = False
        for _, kx, ky, ktw, kth, _ in kept:
            if io_min(cur_box, (kx, ky, kx + ktw, ky + kth)) >= 0.35:
                duplicate = True
                break
        if not duplicate:
            kept.append((score, x, y, tw, th, rank))

    kept.sort(key=lambda item: item[1])
    ranks = [item[5] for item in kept]
    boxes = [(item[1], item[2], item[3], item[4], item[5], item[0]) for item in kept]
    return ranks, boxes


# ==========================================================
# MEMORIA DE RONDA INDEPENDIENTE POR ZONA
# ==========================================================
class ZoneTracker:
    def __init__(self):
        self.locked_ranks = []
        self.counted = Counter()
        self.last_candidate = None
        self.streak = 0
        self.last_visible = []

    def seed_card(self, rank: str):
        self.clear()
        self.locked_ranks.append(rank)
        self.counted[rank] = 1

    def update(self, visible_ranks, stability_needed: int):
        self.last_visible = list(visible_ranks)
        sig = tuple(visible_ranks)
        if sig == self.last_candidate:
            self.streak += 1
        else:
            self.last_candidate = sig
            self.streak = 1

        newly_added = []
        if self.streak >= stability_needed and visible_ranks:
            avail = Counter(self.locked_ranks)
            for r in visible_ranks:
                if avail[r] > 0:
                    avail[r] -= 1
                else:
                    self.locked_ranks.append(r)
                    self.counted[r] += 1
                    newly_added.append(r)
        return newly_added

    def pop_last(self):
        if not self.locked_ranks:
            return None, 0
        removed = self.locked_ranks.pop()
        if self.counted[removed] > 0:
            self.counted[removed] -= 1
        return removed, HILO_VALUES.get(removed, 0)

    def clear(self):
        self.locked_ranks.clear()
        self.counted.clear()
        self.last_candidate = None
        self.streak = 0
        self.last_visible.clear()


def format_hand_memory(locked, visible):
    if not locked:
        return "-"
    vis_c = Counter(visible)
    out = []
    for r in locked:
        if vis_c[r] > 0:
            out.append(r)
            vis_c[r] -= 1
        else:
            out.append(f"{r}*")
    return " ".join(out)


# ==========================================================
# UTILIDADES DE VENTANA Y PANEL CLICABLE (sin teclas extra)
# ==========================================================
def flush_gui(times=5):
    for _ in range(times):
        cv2.waitKey(1)


def safe_destroy(win_name: str):
    try:
        cv2.destroyWindow(win_name)
    except cv2.error:
        pass
    flush_gui()


def set_topmost(win_name: str):
    try:
        cv2.setWindowProperty(win_name, cv2.WND_PROP_TOPMOST, 1)
    except cv2.error:
        pass


def build_control_panel(preview_bgr, stats_text: str, toast_text: str, split_mode: bool, active_btn: str):
    """
    Agrega debajo de la vista previa una barra de estado y botones clicables
    (solo texto ASCII para que OpenCV no muestre '??').
    Retorna (frame_compuesto, lista_de_hitboxes).
    """
    ph, pw = preview_bgr.shape[:2]
    info_h = 30
    btn_h = 46
    panel_w = max(pw, 820)
    x_off = (panel_w - pw) // 2

    canvas = np.full((ph + info_h + btn_h, panel_w, 3), 26, dtype=np.uint8)
    canvas[:ph, x_off:x_off + pw] = preview_bgr

    # Franja de resumen/toast
    y_info = ph
    cv2.line(canvas, (0, y_info), (panel_w, y_info), (65, 65, 75), 1)
    left_msg = toast_text if toast_text else "Clic en un boton para registrar la ronda (sin teclas extra)"
    cv2.putText(canvas, left_msg, (12, y_info + 20), cv2.FONT_HERSHEY_SIMPLEX, 0.46, (215, 225, 235), 1)

    (tw, _), _ = cv2.getTextSize(stats_text, cv2.FONT_HERSHEY_SIMPLEX, 0.46, 1)
    cv2.putText(canvas, stats_text, (max(430, panel_w - tw - 12), y_info + 20), cv2.FONT_HERSHEY_SIMPLEX, 0.46, (140, 235, 190), 1)

    # Franja de botones clicables (BGR)
    y_btn = ph + info_h
    specs = [
        ("WIN", "GANO", 92, (46, 130, 52)),
        ("PUSH", "EMPATE", 104, (130, 108, 52)),
        ("LOSE", "PERDIO", 104, (40, 102, 185)),
        ("BUST", "BUST", 88, (46, 52, 185)),
        ("MISREAD", "MAL LEIDO", 122, (112, 68, 128)),
        ("GAP", "", 24, None),
        ("SPLIT", "FIN SPLIT" if split_mode else "SPLIT", 104, (0, 145, 200) if split_mode else (80, 92, 105)),
        ("CLEAR", "LIMPIAR", 106, (90, 90, 98)),
    ]

    hitboxes = []
    cx = 12
    for action, label, bw, base_col in specs:
        if action == "GAP":
            cv2.line(canvas, (cx + 10, y_btn + 8), (cx + 10, y_btn + btn_h - 8), (75, 75, 85), 1)
            cx += bw
            continue

        x1, y1 = cx, y_btn + 6
        x2, y2 = cx + bw, y_btn + btn_h - 6
        fill = tuple(min(255, c + 45) for c in base_col) if action == active_btn else base_col
        cv2.rectangle(canvas, (x1, y1), (x2, y2), fill, -1)
        cv2.rectangle(canvas, (x1, y1), (x2, y2), (225, 225, 225), 1 if action != active_btn else 2)

        (lw, lh), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.50, 2)
        tx = x1 + (bw - lw) // 2
        ty = y1 + ((y2 - y1) + lh) // 2
        cv2.putText(canvas, label, (tx, ty), cv2.FONT_HERSHEY_SIMPLEX, 0.50, (255, 255, 255), 2)
        hitboxes.append((action, (x1, y1, x2, y2)))
        cx += bw + 8

    return canvas, hitboxes


def make_work_view(img, min_w=640, min_h=360, max_w=1180, max_h=700, max_zoom=5.0):
    h, w = img.shape[:2]
    if w > max_w or h > max_h:
        scale = min(max_w / max(1, w), max_h / max(1, h))
    elif w < min_w or h < min_h:
        scale = min(max_w / max(1, w), max_h / max(1, h), max_zoom)
    else:
        scale = 1.0
    scale = max(0.1, scale)
    nw = max(1, int(round(w * scale)))
    nh = max(1, int(round(h * scale)))
    interp = cv2.INTER_CUBIC if scale > 1.0 else cv2.INTER_AREA
    return cv2.resize(img, (nw, nh), interpolation=interp), scale


def select_box(
    title: str,
    img,
    reference_box=None,
    ref_color=(255, 160, 0),
    ref_label="Marco actual",
    hint_text="Arrastra | ENTER/ESPACIO: Confirmar | ESC: Cancelar",
    allow_key_f=False,
    max_w=1180,
    max_h=700,
    max_zoom=5.0,
):
    shown, scale = make_work_view(img, max_w=max_w, max_h=max_h, max_zoom=max_zoom)
    nh, nw = shown.shape[:2]
    bar_h = 32
    canvas_w = max(nw, 680)
    x_off = (canvas_w - nw) // 2
    state = {"dragging": False, "start": None, "end": None}

    def on_mouse(event, x, y, flags, param):
        ix = max(0, min(nw - 1, x - x_off))
        iy = max(0, min(nh - 1, y - bar_h))
        if event == cv2.EVENT_LBUTTONDOWN:
            state["dragging"] = True
            state["start"] = (ix, iy)
            state["end"] = (ix, iy)
        elif event == cv2.EVENT_MOUSEMOVE and state["dragging"]:
            state["end"] = (ix, iy)
        elif event == cv2.EVENT_LBUTTONUP and state["dragging"]:
            state["dragging"] = False
            state["end"] = (ix, iy)

    cv2.namedWindow(title, cv2.WINDOW_AUTOSIZE)
    set_topmost(title)
    cv2.setMouseCallback(title, on_mouse)

    result_box = None
    result_action = "CANCEL"

    while True:
        canvas = np.full((nh + bar_h, canvas_w, 3), 24, dtype=np.uint8)
        canvas[bar_h:bar_h + nh, x_off:x_off + nw] = shown
        cv2.putText(canvas, hint_text, (10, 21), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (255, 255, 255), 1)

        if reference_box is not None:
            rx1, ry1, rx2, ry2 = reference_box
            sx1 = x_off + max(0, min(nw - 1, int(round(rx1 * scale))))
            sy1 = bar_h + max(0, min(nh - 1, int(round(ry1 * scale))))
            sx2 = x_off + max(0, min(nw - 1, int(round(rx2 * scale))))
            sy2 = bar_h + max(0, min(nh - 1, int(round(ry2 * scale))))
            cv2.rectangle(canvas, (sx1, sy1), (sx2, sy2), ref_color, 1)
            cv2.putText(canvas, ref_label, (sx1, max(bar_h + 14, sy1 - 5)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, ref_color, 1)

        if state["start"] and state["end"]:
            sx, sy = state["start"]
            ex, ey = state["end"]
            cv2.rectangle(canvas, (x_off + sx, bar_h + sy), (x_off + ex, bar_h + ey), (0, 255, 0), 2)

        cv2.imshow(title, canvas)
        key = cv2.waitKey(20) & 0xFF

        try:
            if cv2.getWindowProperty(title, cv2.WND_PROP_VISIBLE) < 1:
                break
        except cv2.error:
            break

        if key == 27:
            break
        if allow_key_f and key in (ord("f"), ord("F")):
            result_box, result_action = None, "FULL"
            break
        if key in (13, 10, 32) and state["start"] and state["end"]:
            sx, sy = state["start"]
            ex, ey = state["end"]
            rx1, rx2 = min(sx, ex), max(sx, ex)
            ry1, ry2 = min(sy, ey), max(sy, ey)
            if (rx2 - rx1) >= 4 and (ry2 - ry1) >= 4:
                h, w = img.shape[:2]
                x1 = max(0, min(w - 1, int(round(rx1 / scale))))
                y1 = max(0, min(h - 1, int(round(ry1 / scale))))
                x2 = max(x1 + 1, min(w, int(round((rx2 + 1) / scale))))
                y2 = max(y1 + 1, min(h, int(round((ry2 + 1) / scale))))
                result_box, result_action = (x1, y1, x2, y2), "OK"
                break

    safe_destroy(title)
    return result_box, result_action


def _fit_into_box(img, box_w, box_h, is_binary=False):
    h, w = img.shape[:2]
    s = min(box_w / max(1, w), box_h / max(1, h))
    nw = max(1, int(round(w * s)))
    nh = max(1, int(round(h * s)))
    interp = cv2.INTER_NEAREST if is_binary else cv2.INTER_CUBIC
    return cv2.resize(img, (nw, nh), interpolation=interp)


def ask_rank_gui(patch_bgr, trimmed_binary, label_ascii: str):
    cw, ch = 540, 300
    canvas = np.full((ch, cw, 3), 32, dtype=np.uint8)

    cv2.putText(canvas, f"Carta recortada [{label_ascii}]", (18, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 255), 2)
    cv2.putText(canvas, "Color", (105, 62), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (200, 200, 200), 1)
    cv2.putText(canvas, "Plantilla limpia B/N", (305, 62), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (200, 200, 200), 1)

    cv2.rectangle(canvas, (30, 72), (230, 212), (70, 70, 70), 1)
    cv2.rectangle(canvas, (295, 72), (495, 212), (70, 70, 70), 1)

    c_fit = _fit_into_box(patch_bgr, 190, 130, is_binary=False)
    cy = 72 + (140 - c_fit.shape[0]) // 2
    cx = 30 + (200 - c_fit.shape[1]) // 2
    canvas[cy:cy + c_fit.shape[0], cx:cx + c_fit.shape[1]] = c_fit

    b_fit = _fit_into_box(trimmed_binary, 190, 130, is_binary=True)
    b_bgr = cv2.cvtColor(b_fit, cv2.COLOR_GRAY2BGR)
    by = 72 + (140 - b_bgr.shape[0]) // 2
    bx = 295 + (200 - b_bgr.shape[1]) // 2
    canvas[by:by + b_bgr.shape[0], bx:bx + b_bgr.shape[1]] = b_bgr

    cv2.putText(canvas, "Tecla: A | 2-9 | 0 (=10) | J | Q | K", (18, 246), cv2.FONT_HERSHEY_SIMPLEX, 0.62, (0, 255, 160), 2)
    cv2.putText(canvas, "Guarda solo cartas COMPLETAS (sin tapar) | ESC = Cancelar", (18, 276), cv2.FONT_HERSHEY_SIMPLEX, 0.46, (195, 195, 195), 1)

    win = "Asignar valor de carta"
    cv2.namedWindow(win, cv2.WINDOW_AUTOSIZE)
    set_topmost(win)

    key_map = {
        ord("a"): "A", ord("A"): "A",
        ord("2"): "2", ord("3"): "3", ord("4"): "4", ord("5"): "5",
        ord("6"): "6", ord("7"): "7", ord("8"): "8", ord("9"): "9",
        ord("0"): "10",
        ord("j"): "J", ord("J"): "J",
        ord("q"): "Q", ord("Q"): "Q",
        ord("k"): "K", ord("K"): "K",
    }

    chosen = None
    while True:
        cv2.imshow(win, canvas)
        key = cv2.waitKey(30) & 0xFF
        try:
            if cv2.getWindowProperty(win, cv2.WND_PROP_VISIBLE) < 1:
                break
        except cv2.error:
            break
        if key == 27:
            break
        if key in key_map:
            chosen = key_map[key]
            break

    safe_destroy(win)
    return chosen


# ==========================================================
# IMAGEN Y VISTA CENITAL
# ==========================================================
def extract_subimage(img, norm_roi):
    h, w = img.shape[:2]
    x1, y1, x2, y2 = norm_roi
    px1 = max(0, min(w - 1, int(round(x1 * w))))
    py1 = max(0, min(h - 1, int(round(y1 * h))))
    px2 = max(px1 + 1, min(w, int(round(x2 * w))))
    py2 = max(py1 + 1, min(h, int(round(y2 * h))))
    return img[py1:py2, px1:px2], (px1, py1, px2, py2)


def is_decision_view(game_bgr, felt_roi):
    felt_crop, _ = extract_subimage(game_bgr, felt_roi)
    if felt_crop.size == 0:
        return False, 0.0
    hsv = cv2.cvtColor(felt_crop, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, np.array([35, 35, 25]), np.array([95, 255, 220]))
    ratio = float(np.count_nonzero(mask)) / float(mask.size)
    return ratio >= GREEN_FELT_MIN_RATIO, ratio


# ==========================================================
# MOTOR DE BLACKJACK (S17, 3:2, Estrategia Básica + Hi-Lo)
# ==========================================================
def card_value(rank: str) -> int:
    if rank == "A":
        return 11
    if rank in ("10", "J", "Q", "K"):
        return 10
    return int(rank)


def ace_breakdown(ranks):
    total = sum(card_value(r) for r in ranks)
    aces_total = ranks.count("A")
    aces_as_11 = aces_total
    while total > 21 and aces_as_11 > 0:
        total -= 10
        aces_as_11 -= 1
    aces_as_1 = aces_total - aces_as_11
    is_soft = aces_as_11 > 0
    is_pair = len(ranks) == 2 and ranks[0] == ranks[1]
    return total, is_soft, is_pair, aces_as_11, aces_as_1


def evaluate_hand(ranks):
    total, is_soft, is_pair, _, _ = ace_breakdown(ranks)
    return total, is_soft, is_pair


def describe_hand(ranks):
    total, is_soft, is_pair, a11, a1 = ace_breakdown(ranks)
    base = "Par" if is_pair else ("Suave" if is_soft else "Duro")
    if a11 == 0 and a1 == 0:
        return f"{base} {total}"
    if a11 > 0 and a1 == 0:
        return f"{base} {total} | A=11, o {total - 10}"
    if a11 == 0 and a1 > 0:
        etq = "A=1" if a1 == 1 else f"{a1} As=1"
        return f"{base} {total} | {etq}"
    return f"{base} {total} | {a11} As=11, {a1} As=1"


def _resolve_code(code: str, num_cards: int, after_split: bool = False):
    can_double = num_cards == 2 and (DAS_ALLOWED or not after_split)
    can_surrender = SURRENDER_ALLOWED and num_cards == 2 and not after_split

    if code == "H":
        return "HIT", "PEDIR (HIT)"
    if code == "S":
        return "STAND", "PLANTARSE (STAND)"
    if code == "P":
        return "SPLIT", "SEPARAR (SPLIT)"
    if code == "D":
        return ("DOUBLE", "DOBLAR (DOUBLE DOWN)") if can_double else ("HIT", "PEDIR (HIT - no puedes doblar)")
    if code == "Ds":
        return ("DOUBLE", "DOBLAR (DOUBLE DOWN)") if can_double else ("STAND", "PLANTARSE (STAND - no puedes doblar)")
    if code == "R":
        return ("SURRENDER", "RENDIRSE (SURRENDER)") if can_surrender else ("HIT", "PEDIR (HIT)")
    if code == "Rs":
        return ("SURRENDER", "RENDIRSE (SURRENDER)") if can_surrender else ("STAND", "PLANTARSE (STAND)")
    return "STAND", "PLANTARSE (STAND)"


def basic_strategy_s17(player_ranks, dealer_up_rank: str, after_split: bool = False):
    total, is_soft, is_pair = evaluate_hand(player_ranks)
    up = card_value(dealer_up_rank)
    n = len(player_ranks)

    if total > 21:
        return "BUST", "TE PASASTE (BUST)", f"Total {total}"
    if total == 21:
        if n == 2 and not after_split:
            return "STAND", "BLACKJACK!", "Tienes 21 natural"
        if n == 2 and after_split:
            return "STAND", "PLANTARSE (STAND - 21 tras Split)", "21 tras dividir no suele contar como Blackjack natural"
        return "STAND", "PLANTARSE (STAND)", "Tienes 21"

    if is_pair and (not after_split or RESPLIT_ALLOWED):
        suffix = " (si el juego permite volver a dividir)" if after_split else ""
        val = card_value(player_ranks[0])
        if val == 11:
            return "SPLIT", "SEPARAR (SPLIT)", f"Par de Ases siempre se separa{suffix}"
        if val == 8:
            return "SPLIT", "SEPARAR (SPLIT)", f"Par de 8 siempre se separa (S17){suffix}"
        if val == 9 and up in (2, 3, 4, 5, 6, 8, 9):
            return "SPLIT", "SEPARAR (SPLIT)", f"Par de 9 contra {dealer_up_rank}{suffix}"
        if val == 7 and up in (2, 3, 4, 5, 6, 7):
            return "SPLIT", "SEPARAR (SPLIT)", f"Par de 7 contra {dealer_up_rank}{suffix}"
        if val == 6:
            valid_up = (2, 3, 4, 5, 6) if DAS_ALLOWED else (3, 4, 5, 6)
            if up in valid_up:
                return "SPLIT", "SEPARAR (SPLIT)", f"Par de 6 contra {dealer_up_rank}{suffix}"
        if val == 4 and DAS_ALLOWED and up in (5, 6):
            return "SPLIT", "SEPARAR (SPLIT)", f"Par de 4 contra {dealer_up_rank} (con DAS){suffix}"
        if val in (2, 3):
            valid_up = (2, 3, 4, 5, 6, 7) if DAS_ALLOWED else (4, 5, 6, 7)
            if up in valid_up:
                return "SPLIT", "SEPARAR (SPLIT)", f"Par de {val} contra {dealer_up_rank}{suffix}"

    if is_soft:
        if total >= 19:
            return "STAND", "PLANTARSE (STAND)", f"Suave {total} (en S17 siempre te plantas)"
        if total == 18:
            if up in (3, 4, 5, 6):
                code = "Ds"
            elif up in (2, 7, 8):
                code = "S"
            else:
                code = "H"
        elif total == 17:
            code = "D" if up in (3, 4, 5, 6) else "H"
        elif total in (15, 16):
            code = "D" if up in (4, 5, 6) else "H"
        else:
            code = "D" if up in (5, 6) else "H"

        act, lbl = _resolve_code(code, n, after_split=after_split)
        return act, lbl, f"Suave {total} contra {dealer_up_rank}"

    if total >= 17:
        code = "S"
    elif total == 16:
        if up <= 6:
            code = "S"
        elif up in (9, 10, 11):
            code = "R"
        else:
            code = "H"
    elif total == 15:
        if up <= 6:
            code = "S"
        elif up == 10:
            code = "R"
        else:
            code = "H"
    elif total in (13, 14):
        code = "S" if up <= 6 else "H"
    elif total == 12:
        code = "S" if up in (4, 5, 6) else "H"
    elif total == 11:
        code = "D" if up <= 10 else "H"
    elif total == 10:
        code = "D" if up <= 9 else "H"
    elif total == 9:
        code = "D" if up in (3, 4, 5, 6) else "H"
    else:
        code = "H"

    act, lbl = _resolve_code(code, n, after_split=after_split)
    return act, lbl, f"Duro {total} contra {dealer_up_rank}"


def check_hilo_deviation(player_ranks, dealer_up_rank: str, true_count: float, after_split: bool = False):
    total, is_soft, is_pair = evaluate_hand(player_ranks)
    up = card_value(dealer_up_rank)
    n = len(player_ranks)
    can_double = n == 2 and (DAS_ALLOWED or not after_split)
    hints = []

    if up == 11 and not after_split and true_count >= 3.0:
        hints.append("TC >= +3 contra As: considerar SEGURO (Insurance).")
    if not is_soft and not is_pair:
        if total == 16 and up == 10 and true_count >= 0.0:
            hints.append("TC >= 0 en 16 duro vs 10: desviación Hi-Lo -> PLANTARSE.")
        elif total == 15 and up == 10 and true_count >= 4.0:
            hints.append("TC >= +4 en 15 duro vs 10: desviación Hi-Lo -> PLANTARSE.")
        elif total == 12 and up == 3 and true_count >= 2.0:
            hints.append("TC >= +2 en 12 vs 3: desviación Hi-Lo -> PLANTARSE.")
        elif total == 12 and up == 2 and true_count >= 3.0:
            hints.append("TC >= +3 en 12 vs 2: desviación Hi-Lo -> PLANTARSE.")
        elif can_double and total == 11 and up == 11 and true_count >= 1.0:
            hints.append("TC >= +1 en 11 vs As: desviación Hi-Lo -> DOBLAR.")
        elif can_double and total == 10 and up in (10, 11) and true_count >= 4.0:
            hints.append(f"TC >= +4 en 10 vs {dealer_up_rank}: desviación Hi-Lo -> DOBLAR.")
        elif can_double and total == 9 and up == 2 and true_count >= 1.0:
            hints.append("TC >= +1 en 9 vs 2: desviación Hi-Lo -> DOBLAR.")
        elif can_double and total == 9 and up == 7 and true_count >= 3.0:
            hints.append("TC >= +3 en 9 vs 7: desviación Hi-Lo -> DOBLAR.")
    return hints


# ==========================================================
# CALIBRACIÓN DE MARCOS Y CAPTURA DE PLANTILLAS
# ==========================================================
def _resize_for_preview(img, max_w=PREVIEW_MAX_WIDTH):
    h, w = img.shape[:2]
    if w <= max_w:
        return img, 1.0
    scale = max_w / float(w)
    return cv2.resize(img, (int(w * scale), int(h * scale))), scale


def _norm_from_box(box, img):
    x1, y1, x2, y2 = box
    h, w = img.shape[:2]
    return [round(x1 / w, 4), round(y1 / h, 4), round(x2 / w, 4), round(y2 / h, 4)]


def calibrate_single_roi(monitor_bgr, cfg, roi_key: str):
    title, ref_color, ref_label = ROI_INFO[roi_key]
    base_img = monitor_bgr if roi_key == "game_area" else extract_subimage(monitor_bgr, cfg["game_area"])[0]
    _, ref_box = extract_subimage(base_img, cfg[roi_key])
    hint = "Arrastra tu marco (deja aire para el movimiento/cartas nuevas) | ENTER: Guardar | ESC: Mantener"
    box, action = select_box(title, base_img, reference_box=ref_box, ref_color=ref_color, ref_label=ref_label, hint_text=hint)
    if action == "OK" and box:
        cfg[roi_key] = _norm_from_box(box, base_img)
        save_config(cfg)
        return True
    print(f"[INFO] Se mantuvo el marco actual de {roi_key}.")
    return False


def calibrate_rois(monitor_bgr, cfg):
    print("\n=== CALIBRACIÓN DE MARCOS PRINCIPALES ===")
    for key in ("game_area", "felt_roi", "dealer_roi", "player_roi"):
        calibrate_single_roi(monitor_bgr, cfg, key)


def capture_template(game_bgr, cfg, zone_name: str):
    spec = ZONE_SPECS[zone_name]
    roi_key = spec["roi_key"]
    target_dir = TEMPLATES_DIR / spec["dir_name"]
    label_ascii = spec["label_ascii"]
    ref_color = spec["color"]
    top_ratio = spec["top_ratio"]

    norm_roi = cfg[roi_key]
    padded_roi = [
        max(0.0, norm_roi[0] - CAPTURE_PAD_X),
        max(0.0, norm_roi[1] - CAPTURE_PAD_Y),
        min(1.0, norm_roi[2] + CAPTURE_PAD_X),
        min(1.0, norm_roi[3] + CAPTURE_PAD_Y),
    ]
    crop, (cx1, cy1, _, _) = extract_subimage(game_bgr, padded_roi)
    _, (rx1, ry1, rx2, ry2) = extract_subimage(game_bgr, norm_roi)
    ref_in_crop = (rx1 - cx1, ry1 - cy1, rx2 - cx1, ry2 - cy1)

    if crop.size == 0:
        print("[ERROR] La zona está vacía. Ajusta el marco primero.")
        return False

    box, action = select_box(
        f"Recorta solo el valor COMPLETO [{label_ascii}]",
        crop,
        reference_box=ref_in_crop,
        ref_color=ref_color,
        ref_label="Marco deteccion",
        hint_text="Recorta valor limpio | ENTER: OK | F: Mesa completa | ESC: Cancelar",
        allow_key_f=True,
    )

    if action == "FULL":
        zoom_box, z_action = select_box(
            f"Paso 1/2: Encierra la carta [{label_ascii}] en la mesa",
            game_bgr,
            reference_box=(rx1, ry1, rx2, ry2),
            ref_color=ref_color,
            ref_label="Marco actual",
            hint_text="Paso 1/2: Zoom a la carta | ENTER: OK | ESC: Cancelar",
        )
        if z_action != "OK" or not zoom_box:
            print("[CANCELADO] Recorte cancelado.")
            return False
        zx1, zy1, zx2, zy2 = zoom_box
        crop = game_bgr[zy1:zy2, zx1:zx2]
        cx1, cy1 = zx1, zy1
        box, action = select_box(
            f"Paso 2/2: Recorta SOLO el valor [{label_ascii}]",
            crop,
            hint_text="Paso 2/2: Solo el numero/letra limpio | ENTER: OK | ESC: Cancelar",
        )

    if action != "OK" or not box:
        print("[CANCELADO] Recorte cancelado.")
        return False

    x1, y1, x2, y2 = box
    patch = crop[y1:y2, x1:x2]
    if patch.size == 0:
        print("[ERROR] Recorte inválido.")
        return False

    binary = preprocess_card_roi(patch)
    trimmed = trim_binary_template(binary, pad=1)
    if cv2.countNonZero(trimmed) == 0:
        print("[AVISO] El recorte quedó vacío en B/N. Encierra mejor la tinta o revisa INK_THRESHOLD.")
        return False

    rank = ask_rank_gui(patch, trimmed, label_ascii)
    if not rank:
        print("[CANCELADO] Captura cancelada.")
        return False

    out_path = target_dir / f"{rank}.png"
    idx = 2
    while out_path.exists():
        out_path = target_dir / f"{rank}_{idx}.png"
        idx += 1

    if imwrite_unicode(out_path, trimmed):
        print(f"[OK] Plantilla limpia guardada: {out_path.relative_to(BASE_DIR)} ({trimmed.shape[1]}x{trimmed.shape[0]} px)")

        gh, gw = game_bgr.shape[:2]
        gx1, gy1, gx2, gy2 = cx1 + x1, cy1 + y1, cx1 + x2, cy1 + y2
        pad = 12
        nx1, ny1, nx2, ny2 = rx1, ry1, rx2, ry2
        if gx1 < rx1:
            nx1 = max(0, gx1 - pad)
        if gy1 < ry1:
            ny1 = max(0, gy1 - pad)
        if gx2 > rx2:
            nx2 = min(gw, gx2 + pad)
        if gy2 > ry2:
            ny2 = min(gh, gy2 + pad)
        if gy2 > ny1 + int((ny2 - ny1) * top_ratio):
            needed_h = int(np.ceil((gy2 - ny1) / top_ratio)) + pad
            ny2 = min(gh, ny1 + needed_h)

        if (nx1, ny1, nx2, ny2) != (rx1, ry1, rx2, ry2):
            cfg[roi_key] = _norm_from_box((nx1, ny1, nx2, ny2), game_bgr)
            save_config(cfg)
            print(f"[INFO] Se amplió {roi_key} automáticamente para dar más margen.")
        return True

    print("[ERROR] No se pudo guardar el archivo.")
    return False


def parse_cards_text(text: str):
    return [tok.upper() for tok in re.findall(r"10|[2-9AJQKajqk]", text)]


def print_decision(dealer_ranks, player_ranks, p1_ranks, p3_ranks, running_count, cards_seen, elapsed_ms=None, source="AUTO"):
    if not dealer_ranks or not player_ranks:
        return
    decks_rem = max(0.5, NUM_DECKS - (cards_seen / 52.0))
    true_count = running_count / decks_rem
    act_code, action_label, reason = basic_strategy_s17(player_ranks, dealer_ranks[0])
    hints = check_hilo_deviation(player_ranks, dealer_ranks[0], true_count)

    tag = f"{elapsed_ms:.0f} ms" if elapsed_ms is not None else source
    hand_desc = describe_hand(player_ranks)
    print("\n" + "=" * 62)
    print(f"[{source} | {tag}]  Dealer: {' '.join(dealer_ranks)}   |   Tú (P2): {' '.join(player_ranks)} ({hand_desc})")
    print(f"  >>> RECOMENDACIÓN: {action_label}")
    print(f"      Motivo: {reason}")
    if act_code == "SPLIT":
        print("      * Al dividir, haz clic en el botón SPLIT de abajo (o pulsa S).")
    if p1_ranks or p3_ranks:
        p1_str = " ".join(p1_ranks) if p1_ranks else "-"
        p3_str = " ".join(p3_ranks) if p3_ranks else "-"
        print(f"      Otros asientos -> P1 (izq): {p1_str} | P3 (der): {p3_str}")
    print(f"      Hi-Lo -> RC: {running_count:+d} | Cartas vistas: {cards_seen} | TC: {true_count:+.2f}")
    if hints:
        for h in hints:
            print(f"      * {h}")
    print("=" * 62)


def print_split_decision(
    dealer_ranks,
    left_ranks,
    right_ranks,
    p1_ranks,
    p3_ranks,
    running_count,
    cards_seen,
    elapsed_ms=None,
    split_from_aces=False,
):
    if not dealer_ranks:
        return
    decks_rem = max(0.5, NUM_DECKS - (cards_seen / 52.0))
    true_count = running_count / decks_rem
    tag = f"{elapsed_ms:.0f} ms" if elapsed_ms is not None else "SPLIT"

    print("\n" + "=" * 62)
    print(f"[SPLIT | {tag}]  Dealer: {' '.join(dealer_ranks)}")
    for title, ranks in (("MANO IZQ", left_ranks), ("MANO DER", right_ranks)):
        if len(ranks) >= 2:
            _, action_label, reason = basic_strategy_s17(ranks, dealer_ranks[0], after_split=True)
            print(f"  {title}: {' '.join(ranks)} ({describe_hand(ranks)})")
            print(f"    >>> {action_label}  ({reason})")
            for h in check_hilo_deviation(ranks, dealer_ranks[0], true_count, after_split=True):
                print(f"        * {h}")
        elif len(ranks) == 1:
            print(f"  {title}: {ranks[0]}  (esperando 2.ª carta...)")
        else:
            print(f"  {title}: -  (sin cartas detectadas)")

    if split_from_aces:
        print("  * Split de Ases: si el juego solo reparte 1 carta por As, plántate.")
    if p1_ranks or p3_ranks:
        p1_str = " ".join(p1_ranks) if p1_ranks else "-"
        p3_str = " ".join(p3_ranks) if p3_ranks else "-"
        print(f"  Otros asientos -> P1 (izq): {p1_str} | P3 (der): {p3_str}")
    print(f"  Hi-Lo -> RC: {running_count:+d} | Cartas vistas: {cards_seen} | TC: {true_count:+.2f}")
    print("=" * 62)


# ==========================================================
# BUCLE PRINCIPAL
# ==========================================================
def main():
    ensure_dirs()
    cfg = load_config()
    threshold = MATCH_THRESHOLD
    history = PatternTracker(HISTORY_FILE)

    banks = {}
    counts = {}
    for zn in ("dealer", "player", "p1", "p3"):
        banks[zn], counts[zn] = load_zone_templates(zn)

    split_bank, split_count, split_src = load_split_bank()
    banks["split_l"] = split_bank
    banks["split_r"] = split_bank

    trackers = {zn: ZoneTracker() for zn in ZONE_SPECS}

    print("=== DOAXVV Blackjack Helper (P2 | S17 + SPLIT + Hi-Lo + Historial) ===")
    print(f"Monitor activo: MONITOR_INDEX={MONITOR_INDEX} | Umbral inicial: {threshold:.2f}")
    print(
        f"Plantillas -> P2 (tú): {counts['player']} | Dealer: {counts['dealer']} | "
        f"Split: {split_count} ({split_src}) | P1: {counts['p1']} | P3: {counts['p3']}"
    )
    if history.records:
        print(f"Historial cargado desde {HISTORY_FILE.name}:")
        history.print_insights()

    print("\nBotones clicables abajo en la ventana (sin teclas extra):")
    print("  GANO | EMPATE | PERDIO | BUST | MAL LEIDO   +   SPLIT | LIMPIAR")
    print("\nTeclas rápidas:")
    print("  1=Dealer  2=Tú(P2)  3=Fieltro  4=Juego  5=P1  6=P3  7=SplitIZQ  8=SplitDER  R=Main4")
    print("  D/P/I/O/U=Capturar plantillas | +/-=Umbral | Z/V/X=Deshacer | N=Reset Hi-Lo | M=Manual | Q=Salir\n")

    running_count = 0
    cards_seen = 0
    split_mode = False
    split_from_aces = False
    last_decision_sig = None
    last_split_sig = None
    last_felt_time = 0.0
    empty_streak = 0
    disjoint_streak = 0
    disjoint_sig = None
    last_status_text = "Esperando vista cenital..."

    current_snapshot = None
    last_finished_snapshot = None
    toast_text = ""
    toast_until = 0.0
    active_btn = ""
    active_btn_until = 0.0

    win_name = "DOAXVV Blackjack Helper"
    ui_state = {"buttons": [], "pending": None}

    def on_main_mouse(event, x, y, flags, param):
        if event == cv2.EVENT_LBUTTONDOWN:
            for action, (bx1, by1, bx2, by2) in ui_state["buttons"]:
                if bx1 <= x <= bx2 and by1 <= y <= by2:
                    ui_state["pending"] = action
                    break

    def open_main_window():
        cv2.namedWindow(win_name, cv2.WINDOW_NORMAL)
        cv2.setMouseCallback(win_name, on_main_mouse)

    def show_toast(msg: str, btn: str = "", duration: float = 3.0):
        nonlocal toast_text, toast_until, active_btn, active_btn_until
        toast_text = msg
        toast_until = time.time() + duration
        active_btn = btn
        active_btn_until = time.time() + 1.2 if btn else 0.0

    def reset_round(reason_msg: str = ""):
        nonlocal split_mode, split_from_aces, last_decision_sig, last_split_sig
        nonlocal empty_streak, disjoint_streak, disjoint_sig
        nonlocal current_snapshot, last_finished_snapshot
        if current_snapshot is not None:
            last_finished_snapshot = dict(current_snapshot)
            current_snapshot = None
        for tr in trackers.values():
            tr.clear()
        split_mode = False
        split_from_aces = False
        last_decision_sig = None
        last_split_sig = None
        empty_streak = 0
        disjoint_streak = 0
        disjoint_sig = None
        if reason_msg:
            print(reason_msg)

    def toggle_split_mode():
        nonlocal split_mode, split_from_aces, last_decision_sig, last_split_sig
        nonlocal empty_streak, disjoint_streak, disjoint_sig, current_snapshot
        if not split_mode:
            p_locked = list(trackers["player"].locked_ranks)
            trackers["split_l"].clear()
            trackers["split_r"].clear()
            last_split_sig = None
            empty_streak = 0
            disjoint_streak = 0
            disjoint_sig = None

            if current_snapshot is not None:
                current_snapshot["was_split"] = True

            if len(p_locked) == 2 and p_locked[0] == p_locked[1]:
                pair_rank = p_locked[0]
                trackers["split_l"].seed_card(pair_rank)
                trackers["split_r"].seed_card(pair_rank)
                split_from_aces = pair_rank == "A"
                trackers["player"].clear()
                print(f"\n[MODO SPLIT ON] Par de '{pair_rank}' movido a IZQ y DER (sin volver a contarlo en Hi-Lo).")
                show_toast(f"SPLIT ON: par {pair_rank} {pair_rank}", "SPLIT", 2.5)
            else:
                split_from_aces = False
                trackers["player"].clear()
                print("\n[MODO SPLIT ON] Leyendo IZQ y DER desde cero.")
                show_toast("SPLIT ON: leyendo IZQ y DER", "SPLIT", 2.5)
            split_mode = True
            print("  Si hace falta ajustar marcos: 7 = SPLIT IZQ | 8 = SPLIT DER | U = plantilla opcional.")
        else:
            split_mode = False
            split_from_aces = False
            trackers["split_l"].clear()
            trackers["split_r"].clear()
            last_split_sig = None
            last_decision_sig = None
            print("\n[MODO SPLIT OFF] Regresando a mano normal (P2).")
            show_toast("SPLIT OFF: modo normal", "", 2.0)

    open_main_window()

    with mss.mss() as sct:
        if MONITOR_INDEX >= len(sct.monitors):
            print(f"[ERROR] MONITOR_INDEX={MONITOR_INDEX} no existe. Hay {len(sct.monitors)-1} monitor(es).")
            return
        mon = sct.monitors[MONITOR_INDEX]

        while True:
            t0 = time.perf_counter()
            raw = np.array(sct.grab(mon))
            monitor_bgr = cv2.cvtColor(raw, cv2.COLOR_BGRA2BGR)
            game_bgr, _ = extract_subimage(monitor_bgr, cfg["game_area"])

            in_view, felt_ratio = is_decision_view(game_bgr, cfg["felt_roi"])
            now = time.time()

            detected_boxes = {zn: [] for zn in ZONE_SPECS}
            detected_ranks = {zn: [] for zn in ZONE_SPECS}
            active_zones = ("dealer", "split_l", "split_r", "p1", "p3") if split_mode else ("dealer", "player", "p1", "p3")

            if in_view:
                last_felt_time = now
                dealer_crop, _ = extract_subimage(game_bgr, cfg["dealer_roi"])

                if split_mode:
                    sl_crop, _ = extract_subimage(game_bgr, cfg["split_l_roi"])
                    sr_crop, _ = extract_subimage(game_bgr, cfg["split_r_roi"])
                    cards_empty = (
                        card_surface_ratio(dealer_crop) < EMPTY_CARD_WHITE_RATIO
                        and card_surface_ratio(sl_crop) < EMPTY_CARD_WHITE_RATIO
                        and card_surface_ratio(sr_crop) < EMPTY_CARD_WHITE_RATIO
                    )
                else:
                    player_crop, _ = extract_subimage(game_bgr, cfg["player_roi"])
                    cards_empty = (
                        card_surface_ratio(dealer_crop) < EMPTY_CARD_WHITE_RATIO
                        and card_surface_ratio(player_crop) < EMPTY_CARD_WHITE_RATIO
                    )

                has_any_locked = any(trackers[zn].locked_ranks for zn in ZONE_SPECS)
                if has_any_locked and cards_empty:
                    empty_streak += 1
                    if empty_streak >= EMPTY_RESET_FRAMES:
                        reset_round("\n[NUEVA RONDA] Mesa vacía detectada — mano limpia (Hi-Lo se mantiene).")
                        active_zones = ("dealer", "player", "p1", "p3")
                else:
                    empty_streak = 0

                for zn in active_zones:
                    if not banks[zn]:
                        continue
                    spec = ZONE_SPECS[zn]
                    crop, _ = extract_subimage(game_bgr, cfg[spec["roi_key"]])
                    rks, bxs = detect_ranks(crop, banks[zn], threshold, spec["top_ratio"], spec["blur_sigma"])
                    detected_ranks[zn] = rks
                    detected_boxes[zn] = bxs

                if not split_mode:
                    d_locked_prev = trackers["dealer"].locked_ranks
                    p_locked_prev = trackers["player"].locked_ranks
                    d_vis = detected_ranks["dealer"]
                    p_vis = detected_ranks["player"]
                    if (
                        d_locked_prev and len(p_locked_prev) >= 2
                        and d_vis and len(p_vis) >= 2
                        and not (Counter(d_locked_prev) & Counter(d_vis))
                        and not (Counter(p_locked_prev) & Counter(p_vis))
                    ):
                        cur_ds = (tuple(d_vis), tuple(p_vis))
                        if cur_ds == disjoint_sig:
                            disjoint_streak += 1
                        else:
                            disjoint_sig = cur_ds
                            disjoint_streak = 1

                        if disjoint_streak >= NEW_ROUND_DISJOINT_FRAMES:
                            reset_round("\n[NUEVA RONDA] Cartas completamente distintas — mano anterior limpia.")
                    else:
                        disjoint_streak = 0
                        disjoint_sig = None
                else:
                    disjoint_streak = 0
                    disjoint_sig = None

                for zn in active_zones:
                    if not banks[zn]:
                        continue
                    added = trackers[zn].update(detected_ranks[zn], STABILITY_FRAMES)
                    if added:
                        for r in added:
                            running_count += HILO_VALUES.get(r, 0)
                            cards_seen += 1
                        if zn in ("p1", "p3"):
                            print(f"[Hi-Lo | {ZONE_SPECS[zn]['label_ascii']}] Nueva(s): {' '.join(added)} | RC:{running_count:+d}")

                d_locked = trackers["dealer"].locked_ranks
                p1_locked = trackers["p1"].locked_ranks
                p3_locked = trackers["p3"].locked_ranks
                d_txt = format_hand_memory(d_locked, detected_ranks["dealer"])
                decks_rem_cur = max(0.5, NUM_DECKS - (cards_seen / 52.0))
                tc_cur = running_count / decks_rem_cur

                if split_mode:
                    l_locked = trackers["split_l"].locked_ranks
                    r_locked = trackers["split_r"].locked_ranks
                    if d_locked and (len(l_locked) >= 2 or len(r_locked) >= 2):
                        s_sig = (tuple(d_locked), tuple(l_locked), tuple(r_locked))
                        if current_snapshot is None:
                            base_cards = l_locked if len(l_locked) >= 2 else r_locked
                            tot, is_soft, is_pair = evaluate_hand(base_cards)
                            current_snapshot = {
                                "round_id": history.new_round_id(),
                                "dealer_up": d_locked[0],
                                "dealer_final": " ".join(d_locked),
                                "player_initial": " ".join(base_cards),
                                "player_final": "",
                                "hand_type": "Par" if is_pair else ("Suave" if is_soft else "Duro"),
                                "initial_total": str(tot),
                                "recommended_action": "SPLIT",
                                "was_split": True,
                                "rc": running_count,
                                "tc": tc_cur,
                                "cards_seen": cards_seen,
                                "threshold": threshold,
                            }
                        current_snapshot["dealer_final"] = " ".join(d_locked)
                        current_snapshot["player_final"] = f"IZQ:{' '.join(l_locked) or '-'} | DER:{' '.join(r_locked) or '-'}"
                        current_snapshot["was_split"] = True
                        current_snapshot["threshold"] = threshold

                        if s_sig != last_split_sig:
                            elapsed_ms = (time.perf_counter() - t0) * 1000.0
                            print_split_decision(
                                d_locked, l_locked, r_locked, p1_locked, p3_locked,
                                running_count, cards_seen, elapsed_ms, split_from_aces,
                            )
                            last_split_sig = s_sig

                    l_txt = format_hand_memory(l_locked, detected_ranks["split_l"])
                    r_txt = format_hand_memory(r_locked, detected_ranks["split_r"])
                    l_act = basic_strategy_s17(l_locked, d_locked[0], after_split=True)[0] if (d_locked and len(l_locked) >= 2) else "..."
                    r_act = basic_strategy_s17(r_locked, d_locked[0], after_split=True)[0] if (d_locked and len(r_locked) >= 2) else "..."
                    last_status_text = f"SPLIT | D:{d_txt} | IZQ:{l_txt}({l_act}) | DER:{r_txt}({r_act})"
                else:
                    p_locked = trackers["player"].locked_ranks
                    if d_locked and len(p_locked) >= 2:
                        sig = (tuple(d_locked), tuple(p_locked))
                        act_code, _, _ = basic_strategy_s17(p_locked, d_locked[0])
                        if current_snapshot is None:
                            tot, is_soft, is_pair = evaluate_hand(p_locked)
                            current_snapshot = {
                                "round_id": history.new_round_id(),
                                "dealer_up": d_locked[0],
                                "dealer_final": " ".join(d_locked),
                                "player_initial": " ".join(p_locked),
                                "player_final": " ".join(p_locked),
                                "hand_type": "Par" if is_pair else ("Suave" if is_soft else "Duro"),
                                "initial_total": str(tot),
                                "recommended_action": act_code,
                                "was_split": False,
                                "rc": running_count,
                                "tc": tc_cur,
                                "cards_seen": cards_seen,
                                "threshold": threshold,
                            }
                        else:
                            current_snapshot["dealer_final"] = " ".join(d_locked)
                            current_snapshot["player_final"] = " ".join(p_locked)
                            current_snapshot["threshold"] = threshold

                        if sig != last_decision_sig:
                            elapsed_ms = (time.perf_counter() - t0) * 1000.0
                            print_decision(d_locked, p_locked, p1_locked, p3_locked, running_count, cards_seen, elapsed_ms, "AUTO")
                            last_decision_sig = sig

                        p_txt = format_hand_memory(p_locked, detected_ranks["player"])
                        last_status_text = f"D:{d_txt} | P2:{p_txt} -> {act_code}"
                    elif not banks["player"] or not banks["dealer"]:
                        last_status_text = "Faltan plantillas (D: Dealer | P: Tu mano P2)"
                    else:
                        p_txt = format_hand_memory(p_locked, detected_ranks["player"])
                        last_status_text = f"Esperando mano... D:{d_txt} | P2:{p_txt}"
            else:
                empty_streak = 0
                disjoint_streak = 0
                disjoint_sig = None
                if last_felt_time > 0 and (now - last_felt_time) > ROUND_TIMEOUT_SEC:
                    if any(tr.locked_ranks for tr in trackers.values()) or split_mode:
                        reset_round("\n[NUEVA RONDA] Tiempo fuera de mesa agotado — mano limpia.")
                last_status_text = f"Fuera de vista cenital (verde: {felt_ratio*100:.0f}%)"

            # Dibujo de vista previa + barra inferior clicable
            vis = game_bgr.copy()
            _, f_rect = extract_subimage(vis, cfg["felt_roi"])
            cv2.rectangle(vis, (f_rect[0], f_rect[1]), (f_rect[2], f_rect[3]), (0, 200, 0), 1)

            for zn in active_zones:
                spec = ZONE_SPECS[zn]
                if zn in ("p1", "p3") and not banks[zn]:
                    continue
                _, rect = extract_subimage(vis, cfg[spec["roi_key"]])
                cv2.rectangle(vis, (rect[0], rect[1]), (rect[2], rect[3]), spec["color"], 2)
                if zn in ("split_l", "split_r"):
                    lbl = "IZQ (7)" if zn == "split_l" else "DER (8)"
                    cv2.putText(vis, lbl, (rect[0] + 4, max(48, rect[1] - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, spec["color"], 1)
                for x, y, tw, th, rk, sc in detected_boxes[zn]:
                    cv2.rectangle(vis, (rect[0] + x, rect[1] + y), (rect[0] + x + tw, rect[1] + y + th), spec["box_color"], 2)
                    cv2.putText(
                        vis,
                        f"{rk} {sc:.2f}",
                        (rect[0] + x, max(16, rect[1] + y - 4)),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.5,
                        spec["box_color"],
                        1,
                    )

            decks_rem = max(0.5, NUM_DECKS - (cards_seen / 52.0))
            tc = running_count / decks_rem
            hud = f"{last_status_text}  |  Thr:{threshold:.2f}  RC:{running_count:+d}  TC:{tc:+.2f}"
            cv2.rectangle(vis, (0, 0), (vis.shape[1], 34), (0, 0, 0), -1)
            font_scale = 0.50 if split_mode else 0.58
            cv2.putText(vis, hud, (10, 23), cv2.FONT_HERSHEY_SIMPLEX, font_scale, (255, 255, 255), 2)

            preview, _ = _resize_for_preview(vis)
            cur_toast = toast_text if now < toast_until else ""
            cur_btn = active_btn if now < active_btn_until else ""
            composite, hitboxes = build_control_panel(preview, history.short_hud_stats(), cur_toast, split_mode, cur_btn)
            ui_state["buttons"] = hitboxes
            cv2.imshow(win_name, composite)

            # Procesar clic en botones inferiores (si hubo)
            if ui_state["pending"] is not None:
                btn_act = ui_state["pending"]
                ui_state["pending"] = None
                if btn_act in OUTCOME_LABELS:
                    target_snap = current_snapshot if current_snapshot is not None else last_finished_snapshot
                    ok, msg = history.record_outcome(btn_act, target_snap)
                    show_toast(msg, btn_act if ok else "", 3.2)
                elif btn_act == "SPLIT":
                    toggle_split_mode()
                elif btn_act == "CLEAR":
                    reset_round("[OK] Memoria de mano limpiada y modo SPLIT desactivado (Hi-Lo se conserva).")
                    show_toast("Mano limpia (Hi-Lo intacto)", "CLEAR", 2.0)

            key = cv2.waitKey(30) & 0xFF
            if key in (ord("q"), ord("Q")):
                break
            elif key == ord("1"):
                calibrate_single_roi(monitor_bgr, cfg, "dealer_roi")
                trackers["dealer"].clear()
                last_decision_sig = None
                last_split_sig = None
            elif key == ord("2"):
                calibrate_single_roi(monitor_bgr, cfg, "player_roi")
                trackers["player"].clear()
                last_decision_sig = None
            elif key == ord("3"):
                calibrate_single_roi(monitor_bgr, cfg, "felt_roi")
            elif key == ord("4"):
                calibrate_single_roi(monitor_bgr, cfg, "game_area")
            elif key == ord("5"):
                calibrate_single_roi(monitor_bgr, cfg, "p1_roi")
                trackers["p1"].clear()
            elif key == ord("6"):
                calibrate_single_roi(monitor_bgr, cfg, "p3_roi")
                trackers["p3"].clear()
            elif key == ord("7"):
                calibrate_single_roi(monitor_bgr, cfg, "split_l_roi")
                trackers["split_l"].clear()
                last_split_sig = None
            elif key == ord("8"):
                calibrate_single_roi(monitor_bgr, cfg, "split_r_roi")
                trackers["split_r"].clear()
                last_split_sig = None
            elif key in (ord("r"), ord("R")):
                calibrate_rois(monitor_bgr, cfg)
                reset_round("[OK] Marcos recalibrados.")
            elif key in (ord("s"), ord("S")):
                toggle_split_mode()
            elif key in (ord("d"), ord("D")):
                if capture_template(game_bgr, cfg, "dealer"):
                    banks["dealer"], counts["dealer"] = load_zone_templates("dealer")
                    print(f"[INFO] Dealer plantillas: {counts['dealer']}")
            elif key in (ord("p"), ord("P")):
                if capture_template(game_bgr, cfg, "player"):
                    banks["player"], counts["player"] = load_zone_templates("player")
                    if split_src != "templates/split":
                        split_bank, split_count, split_src = load_split_bank()
                        banks["split_l"] = split_bank
                        banks["split_r"] = split_bank
                    print(f"[INFO] Tu mano (P2) plantillas: {counts['player']}")
            elif key in (ord("u"), ord("U")):
                if capture_template(game_bgr, cfg, "split_l"):
                    split_bank, split_count, split_src = load_split_bank()
                    banks["split_l"] = split_bank
                    banks["split_r"] = split_bank
                    print(f"[INFO] Split plantillas: {split_count} ({split_src})")
            elif key in (ord("i"), ord("I")):
                if capture_template(game_bgr, cfg, "p1"):
                    banks["p1"], counts["p1"] = load_zone_templates("p1")
                    print(f"[INFO] P1 (izq) plantillas: {counts['p1']}")
            elif key in (ord("o"), ord("O")):
                if capture_template(game_bgr, cfg, "p3"):
                    banks["p3"], counts["p3"] = load_zone_templates("p3")
                    print(f"[INFO] P3 (der) plantillas: {counts['p3']}")
            elif key in (ord("+"), ord("=")):
                threshold = min(0.95, round(threshold + 0.02, 2))
                print(f"[AJUSTE] Umbral subido a {threshold:.2f} (más estricto)")
                show_toast(f"Umbral: {threshold:.2f} (+ estricto)", "", 1.5)
            elif key in (ord("-"), ord("_")):
                threshold = max(0.45, round(threshold - 0.02, 2))
                print(f"[AJUSTE] Umbral bajado a {threshold:.2f} (más margen)")
                show_toast(f"Umbral: {threshold:.2f} (+ margen)", "", 1.5)
            elif key in (ord("z"), ord("Z")):
                zn_target = "split_l" if split_mode else "player"
                rm, delta = trackers[zn_target].pop_last()
                if rm:
                    running_count -= delta
                    cards_seen = max(0, cards_seen - 1)
                    if split_mode:
                        last_split_sig = None
                        print(f"[DESHACER SPLIT IZQ] Quitada '{rm}'. Mano IZQ: {trackers['split_l'].locked_ranks} | RC:{running_count:+d}")
                    else:
                        last_decision_sig = None
                        print(f"[DESHACER P2] Quitada '{rm}'. Mano: {trackers['player'].locked_ranks} | RC:{running_count:+d}")
            elif key in (ord("v"), ord("V")):
                rm, delta = trackers["split_r"].pop_last()
                if rm:
                    running_count -= delta
                    cards_seen = max(0, cards_seen - 1)
                    last_split_sig = None
                    print(f"[DESHACER SPLIT DER] Quitada '{rm}'. Mano DER: {trackers['split_r'].locked_ranks} | RC:{running_count:+d}")
            elif key in (ord("x"), ord("X")):
                rm, delta = trackers["dealer"].pop_last()
                if rm:
                    running_count -= delta
                    cards_seen = max(0, cards_seen - 1)
                    last_decision_sig = None
                    last_split_sig = None
                    print(f"[DESHACER DEALER] Quitada '{rm}'. Dealer: {trackers['dealer'].locked_ranks} | RC:{running_count:+d}")
            elif key in (ord("c"), ord("C")):
                reset_round("[OK] Memoria de mano limpiada y modo SPLIT desactivado (Hi-Lo se conserva).")
                show_toast("Mano limpia (Hi-Lo intacto)", "CLEAR", 2.0)
            elif key in (ord("n"), ord("N")):
                running_count = 0
                cards_seen = 0
                reset_round("[OK] Conteo Hi-Lo, mano actual y modo SPLIT reiniciados.")
                show_toast("Hi-Lo y mano reiniciados a 0", "", 2.0)
            elif key in (ord("m"), ord("M")):
                safe_destroy(win_name)
                print("\n[MANUAL] Formatos:")
                print("  Consulta de jugada:  dealer | tus cartas       (ej: 7 | 2 9)")
                print("  Sumar cartas Hi-Lo:  + cartas                  (ej: + 10 9 8 10)")
                raw_in = input("> ").strip()
                if raw_in.startswith("+"):
                    extra = parse_cards_text(raw_in[1:])
                    for rk in extra:
                        running_count += HILO_VALUES.get(rk, 0)
                        cards_seen += 1
                    print(f"[Hi-Lo] Sumadas {extra} | RC:{running_count:+d} | Cartas vistas:{cards_seen}")
                elif "|" in raw_in:
                    d_part, p_part = raw_in.split("|", 1)
                    d_cards = parse_cards_text(d_part)
                    p_cards = parse_cards_text(p_part)
                    if d_cards and p_cards:
                        for rk in d_cards + p_cards:
                            running_count += HILO_VALUES.get(rk, 0)
                            cards_seen += 1
                        act_code, _, _ = basic_strategy_s17(p_cards, d_cards[0])
                        tot, is_soft, is_pair = evaluate_hand(p_cards)
                        decks_rem_m = max(0.5, NUM_DECKS - (cards_seen / 52.0))
                        current_snapshot = {
                            "round_id": history.new_round_id(),
                            "dealer_up": d_cards[0],
                            "dealer_final": " ".join(d_cards),
                            "player_initial": " ".join(p_cards),
                            "player_final": " ".join(p_cards),
                            "hand_type": "Par" if is_pair else ("Suave" if is_soft else "Duro"),
                            "initial_total": str(tot),
                            "recommended_action": act_code,
                            "was_split": False,
                            "rc": running_count,
                            "tc": running_count / decks_rem_m,
                            "cards_seen": cards_seen,
                            "threshold": threshold,
                        }
                        print_decision(d_cards, p_cards, [], [], running_count, cards_seen, None, "MANUAL")
                    else:
                        print("[AVISO] No se entendieron las cartas.")
                else:
                    print("[AVISO] Usa 'dealer | tus cartas' o '+ cartas'.")
                open_main_window()

    safe_destroy(win_name)


if __name__ == "__main__":
    main()
