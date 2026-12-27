# DOAXVV Blackjack Helper

<p align="center"> <b>Idioma / Language:</b> &nbsp; <a href="#es">🇪🇸 Español</a> &nbsp;|&nbsp; <a href="#en">🇬🇧 English</a> </p>

---

<a id="es"></a>

## 🇪🇸 Español

Asistente en tiempo real por visión artificial (OpenCV + captura de pantalla) para el minijuego de Blackjack de **DEAD OR ALIVE Xtreme Venus Vacation**. Lee las cartas directamente desde la pantalla sin modificar archivos ni inyectar memoria, muestra la jugada óptima en consola y lleva un conteo **Hi-Lo** más un historial de resultados para analizar patrones reales.

### Índice

* [Características](#caracter%C3%ADsticas)
* [Reglas asumidas](#reglas-asumidas-visibles-en-mesa)
* [Requisitos e instalación](#requisitos-e-instalaci%C3%B3n)
* [Uso rápido](#uso-r%C3%A1pido-primera-vez)
* [Botones clicables e historial](#botones-clicables-feedback-e-historial-de-patrones)
* [Atajos de teclado](#atajos-de-teclado)
* [Estructura del proyecto](#estructura-del-proyecto)
* [Solución de problemas y límites conocidos](#soluci%C3%B3n-de-problemas-y-l%C3%ADmites-conocidos)
* [`.gitignore` sugerido](#gitignore-sugerido-para-github)
* [Hoja de ruta](#hoja-de-ruta-posibles-mejoras)
* [Aviso](#aviso)

### Características

* **Estrategia básica S17 (3:2):** recomendaciones instantáneas en consola (`HIT`, `STAND`, `DOUBLE DOWN`, `SPLIT` y `SURRENDER`), con manejo automático de Ases suaves (`A=11` / `A=1`) y alertas de desviación **Hi-Lo**.
* **Mesa de 3 jugadores (asiento 2):** las decisiones se calculan siempre para tu mano central (**P2**) contra el dealer, con zonas opcionales para **P1** (izquierda) y **P3** (derecha) para enriquecer el conteo Hi-Lo.
* **Modo Split dedicado:** separa la lectura en dos marcos independientes (**IZQ** y **DER**) sin volver a contar el par original en el Hi-Lo.
* **Detección tolerante al movimiento:** precalcula variantes de escala y rotación leve, recorta márgenes vacíos y usa **memoria de ronda** para no perder cartas cuando otra nueva las tapa.
* **Reinicio automático entre rondas:** distingue el tapete vacío (fase `BET`) ignorando las letras impresas de la mesa, y detecta saltos rápidos de ronda (ej. usando `SKIP`).
* **Botones clicables de feedback e historial (`historial_partidas.csv`):** permite marcar si ganaste, empataste, perdiste, te pasaste (`BUST`) o hubo mala lectura **sin añadir más atajos de teclado**, guardando métricas acumulables entre sesiones.
* **Ligero y en CPU:** solo usa `mss`, `opencv-python` y `numpy` (sin GPU, Tesseract ni PyTorch).

[↑ Volver al índice](#es)

### Reglas asumidas (visibles en mesa)

* Blackjack paga **3 a 2** (`BLACKJACK PAYS 3 TO 2`).
* Dealer pide hasta 16 y se planta en todo 17 (**S17**).
* Seguro paga **2 a 1** (`INSURANCE PAYS 2 TO 1`).
* Opción de rendirse (`Surrender`) disponible en el menú de acciones.
* Variables configurables al inicio del script: `NUM_DECKS = 6`, `DAS_ALLOWED = True`, `RESPLIT_ALLOWED = True`, `SURRENDER_ALLOWED = True`.

[↑ Volver al índice](#es)

### Requisitos e instalación

* Windows (Python **3.10–3.12** recomendado; también compatible con versiones más nuevas si cuentan con *wheels* de OpenCV y NumPy).
* Juego configurado en modo **Ventana** o **Sin bordes (*Borderless*)** (en pantalla completa exclusiva, `mss` puede capturar en negro).

```powershell
# Instalar dependencias desde requirements.txt
pip install -r requirements.txt

# Alternativa directa
pip install mss opencv-python numpy

# Alternativa en Windows si 'pip' no está en el PATH
py -m pip install -r requirements.txt
```

> **Nota sobre monitores:** el script viene con `MONITOR_INDEX = 2` (monitor secundario). Si juegas en un solo monitor o en el principal, cámbialo a `MONITOR_INDEX = 1` en la parte superior de `blackjack_doaxvv.py`.

[↑ Volver al índice](#es)

### Uso rápido (primera vez)

1. Ejecuta el script desde la terminal (por ejemplo, en VS Code):

   ```powershell
   python blackjack_doaxvv.py
   # o: py blackjack_doaxvv.py
   ```
2. Abre una mano en la **vista cenital** de la mesa y haz clic en la ventana `DOAXVV Blackjack Helper`.
3. Ajusta tus marcos de lectura con **`1`** (dealer) y **`2`** (tu mano P2), arrastrando con el mouse y confirmando con **`ENTER` o `ESPACIO`** (deja algo de margen para cartas adicionales y movimiento).
4. Captura **una sola vez** los 13 valores limpios (`A`, `2`–`10`, `J`, `Q`, `K`) usando **`D`** (dealer) y **`P`** (tu mano):
   * Recorta **únicamente el número o letra** de la esquina superior izquierda de una carta **sin tapar**.
   * Una sola plantilla por valor sirve para los 4 palos (la tinta roja y negra se convierten a máscara binaria).
   * En la mini ventana de confirmación pulsa la tecla correspondiente (`0` equivale a `10`, `ESC` cancela).
   * Si la carta no cae dentro del recuadro actual, pulsa **`F`** dentro del recorte para elegirla desde la mesa completa.
5. Desde ahí, cada mano se evalúa automáticamente en consola en milisegundos.

> **Importante:** no guardes plantillas de cartas cortadas ni tapadas por otras. La memoria de ronda ya conserva las cartas anteriores cuando se superponen; las plantillas incompletas solo generan confusiones.

[↑ Volver al índice](#es)

### Botones clicables (feedback e historial de patrones)

En la parte inferior de la ventana de vista previa aparece una barra clicable (sin necesitar teclas extra):

| Botón | Función |
| :--- | :--- |
| **`GANO`** | Registra la mano actual (o la recién terminada) como victoria. |
| **`EMPATE`** | Registra la mano como *push*/empate. |
| **`PERDIO`** | Registra derrota normal (sin pasarse). |
| **`BUST`** | Registra que te pasaste de 21. |
| **`MAL LEIDO`** | Marca error de visión artificial (no ensucia el *win rate* y ayuda a monitorear si conviene ajustar el umbral o recapturar plantillas). |
| **`SPLIT` / `FIN SPLIT`** | Activa o desactiva el modo de 2 manos (misma función que la tecla `S`). |
| **`LIMPIAR`** | Limpia la mano actual y sale de Split conservando el conteo Hi-Lo (misma función que `C`). |

Si haces clic por error en el resultado equivocado para la misma ronda, simplemente haz clic en el correcto y el archivo **`historial_partidas.csv`** se corrige automáticamente.

#### ¿Qué patrones aprende / analiza?

El asistente **no altera la estrategia matemática básica S17** basándose en muestras pequeñas de victorias o derrotas (evita sobreajustarse a la varianza normal del Blackjack). En cambio, acumula datos en `historial_partidas.csv` (compatible con Excel y pandas) para mostrarte en consola:

* **Tasas acumuladas:** porcentaje de victorias (sin empates) y porcentaje de *bust*.
* **Rendimiento según `True Count`:** compara tus resultados con `TC >= +1` frente a `TC <= 0` para comprobar empíricamente si el juego mantiene un zapato continuo o baraja en cada mano.
* **Historial por situación:** muestra tus resultados previos para la misma acción recomendada (`HIT`, `DOUBLE`, `STAND`, `SPLIT`) y el mismo enfrentamiento `(tu mano vs. carta visible del dealer)`.
* **Salud de detección:** cuenta los clics en `MAL LEIDO` y sugiere ajustar el umbral si se acumulan fallos.

[↑ Volver al índice](#es)

### Atajos de teclado

| Tecla | Acción |
| :--- | :--- |
| `1` / `2` / `3` / `4` | Ajustar marco: Dealer / Tu mano (P2) / Fieltro verde / Ventana del juego |
| `5` / `6` | Ajustar marcos opcionales de otros asientos: P1 (izq.) / P3 (der.) |
| `7` / `8` | Ajustar marcos de **Split IZQ** y **Split DER** |
| `R` | Calibrar los 4 marcos principales seguidos |
| `D` / `P` | Capturar plantilla limpia: Dealer / Tu mano (P2) |
| `I` / `O` / `U` | Capturar plantillas opcionales: P1 / P3 / Split exclusivo |
| `S` | Activar / desactivar modo Split |
| `+` / `-` | Subir (más estricto) o bajar (más margen) el umbral de similitud en vivo |
| `Z` / `V` / `X` | Deshacer última carta: P2 (o Split IZQ) / Split DER / Dealer |
| `C` | Limpiar memoria de la mano actual (mantiene Hi-Lo) |
| `N` | Reiniciar todo (mano actual + conteo Hi-Lo a 0) |
| `M` | Consulta manual (`dealer \| tus cartas`, ej. `7 \| 2 9`) o suma Hi-Lo (`+ K 10`) |
| `Q` | Salir |

[↑ Volver al índice](#es)

### Estructura del proyecto

```text
.
├── blackjack_doaxvv.py      # Script principal
├── doaxvv_config.json       # Coordenadas base normalizadas (editables al calibrar)
├── requirements.txt         # Dependencias de Python
├── README.md                # Esta guía (ES / EN)
├── .gitignore               # Exclusiones locales de Git
├── historial_partidas.csv   # Generado localmente (ignorado por Git)
└── templates/
    ├── dealer/              # Plantillas de cartas del dealer
    ├── player/              # Plantillas de tus cartas (P2)
    ├── split/               # Opcional: si está vacía reutiliza player/ en multi-escala
    ├── p1/                  # Opcional: Jugador 1 (izquierda)
    └── p3/                  # Opcional: Jugador 3 (derecha)
```

[↑ Volver al índice](#es)

### Solución de problemas y límites conocidos

* **La ventana captura en negro:** cambia el juego de pantalla completa exclusiva a *Borderless* / Ventana o revisa `MONITOR_INDEX`.
* **Confunde cartas o no detecta al moverse la mano:** usa `-` para bajar el umbral (ej. `0.62`) o `+` para subirlo (ej. `0.74`). Revisa el puntaje que aparece junto a cada carta en la vista previa.
* **No detecta la carta acostada del `Double Down`:** las cartas giradas 90° se omiten para evitar falsos positivos; puedes sumarla al Hi-Lo con `M` → `+ K`.
* **Dos cartas iguales que se tapan por completo:** si tienes un `3` y cae otro `3` tapándolo sin que se vean ambos a la vez, corrige la jugada con `M`.
* **Carpeta en OneDrive:** si aparecen errores de permisos al guardar plantillas o el CSV, mueve la carpeta fuera de OneDrive (por ejemplo a `C:\blackjack_doaxvv`).

[↑ Volver al índice](#es)

### `.gitignore` sugerido para GitHub

El repositorio conserva `doaxvv_config.json` como coordenadas base e ignora caché, historial personal, plantillas locales y archivos temporales de empaquetado:

```gitignore
__pycache__/
*.pyc
*.pyo
.venv/
venv/

# Historial personal de partidas
historial_partidas.csv

# Plantillas capturadas localmente
templates/*/*.png
!templates/*/.gitkeep

build/
dist/
*.spec
```

[↑ Volver al índice](#es)

### Hoja de ruta (posibles mejoras)

* Interfaz gráfica en `CustomTkinter` con modo *overlay* compacto (para un solo monitor), calibración con imagen de prueba y soporte multilenguaje (`ES / EN`, con `JA / ZH` planeados).
* Empaquetado a ejecutable (`.exe`) para Windows.
* Detección automática de fin de ronda por variación de fichas en la esquina superior derecha (`+200`, etc.) y etiqueta `BUST`.
* Reconocimiento opcional de cartas acostadas (90°) al doblar apuesta.
* Script de análisis (`analizar_historial.py`) con gráficos de rendimiento por `TC` y tipo de mano.

[↑ Volver al índice](#es)

### Aviso

Proyecto educativo y de experimentación con visión artificial. No interactúa con la memoria ni los archivos del juego. Revisa siempre los términos de servicio de cualquier plataforma o juego antes de usar herramientas externas.

[↑ Volver al inicio / Back to top](#doaxvv-blackjack-helper)

---

<a id="en"></a>

## 🇬🇧 English

Real-time computer vision assistant (OpenCV + screen capture) for the **DEAD OR ALIVE Xtreme Venus Vacation** Blackjack minigame. Reads cards directly from the screen without modifying files or injecting memory, displays the optimal play in the console, and tracks a **Hi-Lo** count plus a results history to analyze real patterns.

### Table of Contents

* [Features](#features)
* [Assumed Rules (visible on table)](#assumed-rules-visible-on-table)
* [Requirements & Installation](#requirements--installation)
* [Quick Start (first time)](#quick-start-first-time)
* [Clickable Buttons & Pattern History](#clickable-buttons--pattern-history)
* [Keyboard Shortcuts](#keyboard-shortcuts)
* [Project Structure](#project-structure)
* [Troubleshooting & Known Limits](#troubleshooting--known-limits)
* [Suggested `.gitignore`](#suggested-gitignore-for-github)
* [Roadmap](#roadmap-possible-improvements)
* [Disclaimer](#disclaimer)

### Features

* **Basic Strategy S17 (3:2):** instant console recommendations (`HIT`, `STAND`, `DOUBLE DOWN`, `SPLIT`, and `SURRENDER`), with automatic soft Ace handling (`A=11` / `A=1`) and **Hi-Lo** deviation alerts.
* **3-player table (seat 2):** decisions are always calculated for your center hand (**P2**) against the dealer, with optional zones for **P1** (left) and **P3** (right) to enrich the Hi-Lo count.
* **Dedicated Split mode:** splits detection into two independent boxes (**IZQ / Left** and **DER / Right**) without double-counting the original pair in Hi-Lo.
* **Motion-tolerant detection:** precomputes scale and slight rotation variants, trims empty margins, and uses **round memory** so cards aren't lost when a new card overlaps them.
* **Automatic round reset:** detects an empty felt (`BET` phase) while ignoring printed table lettering, and handles quick round skips (e.g., using `SKIP`).
* **Clickable feedback buttons & history (`historial_partidas.csv`):** lets you log wins, pushes, losses, busts, or misreads **without adding more hotkeys**, saving cumulative metrics across sessions.
* **Lightweight & CPU-only:** uses only `mss`, `opencv-python`, and `numpy` (no GPU, Tesseract, or PyTorch).

[↑ Back to Table of Contents](#en)

### Assumed Rules (visible on table)

* Blackjack pays **3 to 2** (`BLACKJACK PAYS 3 TO 2`).
* Dealer hits until 16 and stands on all 17 (**S17**).
* Insurance pays **2 to 1** (`INSURANCE PAYS 2 TO 1`).
* `Surrender` option available in the action menu.
* Configurable constants at the top of the script: `NUM_DECKS = 6`, `DAS_ALLOWED = True`, `RESPLIT_ALLOWED = True`, `SURRENDER_ALLOWED = True`.

[↑ Back to Table of Contents](#en)

### Requirements & Installation

* Windows (Python **3.10–3.12** recommended; newer versions also work if OpenCV and NumPy wheels are available).
* Game set to **Windowed** or **Borderless** mode (in exclusive fullscreen, `mss` may capture a black frame).

```powershell
# Install dependencies from requirements.txt
pip install -r requirements.txt

# Direct alternative
pip install mss opencv-python numpy

# Alternative on Windows if 'pip' is not in PATH
py -m pip install -r requirements.txt
```

> **Note about monitors:** the script defaults to `MONITOR_INDEX = 2` (secondary monitor). If you play on a single or primary monitor, change it to `MONITOR_INDEX = 1` at the top of `blackjack_doaxvv.py`.

[↑ Back to Table of Contents](#en)

### Quick Start (first time)

1. Run the script from your terminal (e.g., in VS Code):

   ```powershell
   python blackjack_doaxvv.py
   # or: py blackjack_doaxvv.py
   ```
2. Open a hand in the table's **top-down view** and click the `DOAXVV Blackjack Helper` window.
3. Adjust your detection boxes with **`1`** (dealer) and **`2`** (your hand P2) by dragging with the mouse and confirming with **`ENTER` or `SPACE`** (leave some margin for extra cards and movement).
4. Capture the 13 clean ranks (`A`, `2`–`10`, `J`, `Q`, `K`) **once** using **`D`** (dealer) and **`P`** (your hand):
   * Crop **only the number or letter** in the top-left corner of an **unobstructed** card.
   * A single template per rank works for all 4 suits (red and black ink are converted to a binary mask).
   * In the confirmation popup, press the matching key (`0` = `10`, `ESC` cancels).
   * If a card falls outside the current box, press **`F`** during cropping to pick it from the full table view.
5. From then on, each hand is evaluated automatically in the console within milliseconds.

> **Important:** do not save templates of cropped or overlapped cards. Round memory already keeps previous cards when they get covered; incomplete templates only cause misreads.

[↑ Back to Table of Contents](#en)

### Clickable Buttons & Pattern History

A clickable control bar sits at the bottom of the preview window (no extra hotkeys needed):

| Button | Function |
| :--- | :--- |
| **`GANO`** | Logs the current (or just-finished) hand as a **WIN**. |
| **`EMPATE`** | Logs the hand as a **PUSH / tie**. |
| **`PERDIO`** | Logs a regular **LOSS** (without busting). |
| **`BUST`** | Logs that you **BUSTED** over 21. |
| **`MAL LEIDO`** | Marks a computer vision **MISREAD** (excluded from win rate; helps track if threshold or templates need tuning). |
| **`SPLIT` / `FIN SPLIT`** | Toggles 2-hand Split mode (same as pressing `S`). |
| **`LIMPIAR`** | Clears the current hand and exits Split while keeping the Hi-Lo count (same as pressing `C`). |

If you accidentally click the wrong outcome for the same round, just click the right one and **`historial_partidas.csv`** updates automatically.

#### What patterns does it analyze?

The assistant **does not alter mathematically optimal S17 basic strategy** based on small win/loss samples (avoiding overfitting to normal Blackjack variance). Instead, it logs data to `historial_partidas.csv` (Excel & pandas ready) to show in the console:

* **Cumulative rates:** win percentage (excluding pushes) and bust percentage.
* **Performance by `True Count`:** compares your results at `TC >= +1` vs. `TC <= 0` to empirically check whether the game uses a continuous shoe or shuffles every hand.
* **Situation history:** displays past results for the same recommended action (`HIT`, `DOUBLE`, `STAND`, `SPLIT`) and matchup `(your hand vs. dealer upcard)`.
* **Detection health:** tracks `MAL LEIDO` clicks and suggests tuning the threshold if errors accumulate.

[↑ Back to Table of Contents](#en)

### Keyboard Shortcuts

| Key | Action |
| :--- | :--- |
| `1` / `2` / `3` / `4` | Adjust box: Dealer / Your hand (P2) / Green felt / Game window |
| `5` / `6` | Adjust optional side-seat boxes: P1 (left) / P3 (right) |
| `7` / `8` | Adjust **Split IZQ (Left)** and **Split DER (Right)** boxes |
| `R` | Calibrate all 4 main boxes in sequence |
| `D` / `P` | Capture clean template: Dealer / Your hand (P2) |
| `I` / `O` / `U` | Capture optional templates: P1 / P3 / Split-only |
| `S` | Toggle Split mode |
| `+` / `-` | Raise (stricter) or lower (more lenient) matching threshold live |
| `Z` / `V` / `X` | Undo last card: P2 (or Split Left) / Split Right / Dealer |
| `C` | Clear current hand memory (keeps Hi-Lo) |
| `N` | Reset everything (current hand + Hi-Lo count to 0) |
| `M` | Manual query (`dealer \| your cards`, e.g. `7 \| 2 9`) or Hi-Lo add (`+ K 10`) |
| `Q` | Quit |

[↑ Back to Table of Contents](#en)

### Project Structure

```text
.
├── blackjack_doaxvv.py      # Main script
├── doaxvv_config.json       # Base normalized coordinates (updated on calibration)
├── requirements.txt         # Python dependencies
├── README.md                # This guide (ES / EN)
├── .gitignore               # Local Git exclusions
├── historial_partidas.csv   # Generated locally (ignored by Git)
└── templates/
    ├── dealer/              # Dealer card templates
    ├── player/              # Your card templates (P2)
    ├── split/               # Optional: falls back to player/ (multi-scale) if empty
    ├── p1/                  # Optional: Player 1 (left)
    └── p3/                  # Optional: Player 3 (right)
```

[↑ Back to Table of Contents](#en)

### Troubleshooting & Known Limits

* **Black capture window:** switch the game from exclusive fullscreen to *Borderless* / Windowed mode, or check `MONITOR_INDEX`.
* **Card confusion or missed cards when moving:** use `-` to lower the threshold (e.g. `0.62`) or `+` to raise it (e.g. `0.74`). Check the confidence score shown next to each detected card in the preview.
* **Rotated `Double Down` card not detected:** cards rotated 90° are skipped to prevent false positives; add it to Hi-Lo via `M` → `+ K`.
* **Two identical cards completely overlapping:** if you hold a `3` and another `3` fully covers it without both being visible at once, correct the play with `M`.
* **OneDrive folder:** if you get permission errors saving templates or the CSV, move the project outside OneDrive (e.g., `C:\blackjack_doaxvv`).

[↑ Back to Table of Contents](#en)

### Suggested `.gitignore` for GitHub

This repository keeps `doaxvv_config.json` as baseline coordinates and ignores cache, personal history, local templates, and temporary packaging files:

```gitignore
__pycache__/
*.pyc
*.pyo
.venv/
venv/

# Historial personal de partidas
historial_partidas.csv

# Plantillas capturadas localmente
templates/*/*.png
!templates/*/.gitkeep

build/
dist/
*.spec
```

[↑ Back to Table of Contents](#en)

### Roadmap (possible improvements)

* `CustomTkinter` GUI with compact *overlay* mode (single-monitor friendly), test-image calibration, and multi-language support (`ES / EN`, with `JA / ZH` planned).
* Packaged Windows executable (`.exe`).
* Automatic end-of-round detection via chip delta in the top-right corner (`+200`, etc.) and `BUST` label.
* Optional recognition of 90° rotated cards on `Double Down`.
* Analysis script (`analizar_historial.py`) with charts of performance by `TC` and hand type.

[↑ Back to Table of Contents](#en)

### Disclaimer

Educational computer vision experiment. It does not interact with game memory or files. Always review the terms of service of any platform or game before using external tools.

[↑ Back to top / Volver al inicio](#doaxvv-blackjack-helper)
