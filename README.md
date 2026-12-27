# DOAXVV Blackjack Helper

Asistente en tiempo real por visión artificial (OpenCV + captura de pantalla) para el minijuego de Blackjack de **DEAD OR ALIVE Xtreme Venus Vacation**. Lee las cartas directamente desde la pantalla sin modificar los archivos del juego ni inyectar memoria, muestra la jugada óptima en consola y lleva un conteo **Hi-Lo** más un historial de resultados para analizar patrones reales.

## Características

- **Estrategia básica S17 (3:2):** recomendaciones instantáneas en consola (`HIT`, `STAND`, `DOUBLE DOWN`, `SPLIT` y `SURRENDER`), con manejo automático de Ases suaves (`A=11` / `A=1`) y alertas de desviación **Hi-Lo**.
- **Mesa de 3 jugadores (asiento 2):** las decisiones se calculan siempre para tu mano central (**P2**) contra el dealer, con zonas opcionales para **P1** (izquierda) y **P3** (derecha) para enriquecer el conteo Hi-Lo.
- **Modo Split dedicado:** separa la lectura en dos marcos independientes (**IZQ** y **DER**) sin volver a contar el par original en el Hi-Lo.
- **Detección tolerante al movimiento:** precalcula variantes de escala y rotación leve, recorta márgenes vacíos y usa **memoria de ronda** para no perder cartas cuando otra nueva las tapa.
- **Reinicio automático entre rondas:** distingue el tapete vacío (fase `BET`) ignorando las letras impresas de la mesa, y detecta saltos rápidos de ronda (ej. usando `SKIP`).
- **Botones clicables de feedback e historial (`historial_partidas.csv`):** permite marcar si ganaste, empataste, perdiste, te pasaste (`BUST`) o hubo mala lectura **sin añadir más atajos de teclado**, guardando métricas acumulables entre sesiones.
- **Ligero y en CPU:** solo usa `mss`, `opencv-python` y `numpy` (sin GPU, Tesseract ni PyTorch).

## Reglas asumidas (visibles en mesa)

- Blackjack paga **3 a 2** (`BLACKJACK PAYS 3 TO 2`).
- Dealer pide hasta 16 y se planta en todo 17 (**S17**).
- Seguro paga **2 a 1** (`INSURANCE PAYS 2 TO 1`).
- Opción de rendirse (`Surrender`) disponible en el menú de acciones.
- Variables configurables al inicio del script: `NUM_DECKS = 6`, `DAS_ALLOWED = True`, `RESPLIT_ALLOWED = True`, `SURRENDER_ALLOWED = True`.

## Requisitos e instalación

- Windows (Python **3.10–3.12** recomendado; también compatible con versiones más nuevas si cuentan con *wheels* de OpenCV y NumPy).
- Juego configurado en modo **Ventana** o **Sin bordes (*Borderless*)** (en pantalla completa exclusiva, `mss` puede capturar en negro).

```powershell
# Instalar dependencias
pip install mss opencv-python numpy

# Alternativa en Windows si 'pip' no está en el PATH
py -m pip install mss opencv-python numpy
```

> **Nota sobre monitores:** el script viene con `MONITOR_INDEX = 2` (monitor secundario). Si juegas en un solo monitor o en el principal, cámbialo a `MONITOR_INDEX = 1` en la parte superior de `blackjack_doaxvv.py`.

## Uso rápido (primera vez)

1. Ejecuta el script desde la terminal (por ejemplo, en VS Code):
   ```powershell
   python blackjack_doaxvv.py
   # o: py blackjack_doaxvv.py
   ```
2. Abre una mano en la **vista cenital** de la mesa y haz clic en la ventana `DOAXVV Blackjack Helper`.
3. Ajusta tus marcos de lectura con **`1`** (dealer) y **`2`** (tu mano P2), arrastrando con el mouse y confirmando con **`ENTER` o `ESPACIO`** (deja algo de margen para cartas adicionales y movimiento).
4. Captura **una sola vez** los 13 valores limpios (`A`, `2`–`10`, `J`, `Q`, `K`) usando **`D`** (dealer) y **`P`** (tu mano):
   - Recorta **únicamente el número o letra** de la esquina superior izquierda de una carta **sin tapar**.
   - Una sola plantilla por valor sirve para los 4 palos (la tinta roja y negra se convierten a máscara binaria).
   - En la mini ventana de confirmación pulsa la tecla correspondiente (`0` equivale a `10`, `ESC` cancela).
   - Si la carta no cae dentro del recuadro actual, pulsa **`F`** dentro del recorte para elegirla desde la mesa completa.
5. Desde ahí, cada mano se evalúa automáticamente en consola en milisegundos.

> **Importante:** no guardes plantillas de cartas cortadas ni tapadas por otras. La memoria de ronda ya conserva las cartas anteriores cuando se superponen; las plantillas incompletas solo generan confusiones.

## Botones clicables (feedback e historial de patrones)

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

### ¿Qué patrones aprende / analiza?

El asistente **no altera la estrategia matemática básica S17** basándose en muestras pequeñas de victorias o derrotas (evita sobreajustarse a la varianza normal del Blackjack). En cambio, acumula datos en `historial_partidas.csv` (compatible con Excel y pandas) para mostrarte en consola:

- **Tasas acumuladas:** porcentaje de victorias (sin empates) y porcentaje de *bust*.
- **Rendimiento según `True Count`:** compara tus resultados con `TC >= +1` frente a `TC <= 0` para comprobar empíricamente si el juego mantiene un zapato continuo o baraja en cada mano.
- **Historial por situación:** muestra tus resultados previos para la misma acción recomendada (`HIT`, `DOUBLE`, `STAND`, `SPLIT`) y el mismo enfrentamiento `(tu mano vs. carta visible del dealer)`.
- **Salud de detección:** cuenta los clics en `MAL LEIDO` y sugiere ajustar el umbral si se acumulan fallos.

## Atajos de teclado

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

## Estructura del proyecto

```text
.
├── blackjack_doaxvv.py      # Script principal
├── README.md                # Esta guía
├── doaxvv_config.json       # Coordenadas normalizadas (se genera al calibrar)
├── historial_partidas.csv   # Registro persistente de rondas y resultados
└── templates/
    ├── dealer/              # Plantillas de cartas del dealer
    ├── player/              # Plantillas de tus cartas (P2)
    ├── split/               # Opcional: si está vacía reutiliza player/ en multi-escala
    ├── p1/                  # Opcional: Jugador 1 (izquierda)
    └── p3/                  # Opcional: Jugador 3 (derecha)
```

## Solución de problemas y límites conocidos

- **La ventana captura en negro:** cambia el juego de pantalla completa exclusiva a *Borderless* / Ventana o revisa `MONITOR_INDEX`.
- **Confunde cartas o no detecta al moverse la mano:** usa `-` para bajar el umbral (ej. `0.62`) o `+` para subirlo (ej. `0.74`). Revisa el puntaje que aparece junto a cada carta en la vista previa.
- **No detecta la carta acostada del `Double Down`:** las cartas giradas 90° se omiten para evitar falsos positivos; puedes sumarla al Hi-Lo con `M` → `+ K`.
- **Dos cartas iguales que se tapan por completo:** si tienes un `3` y cae otro `3` tapándolo sin que se vean ambos a la vez, corrige la jugada con `M`.
- **Carpeta en OneDrive:** si aparecen errores de permisos al guardar plantillas o el CSV, mueve la carpeta fuera de OneDrive (por ejemplo a `C:\blackjack_doaxvv`).

## `.gitignore` sugerido para GitHub

Si subes el proyecto a GitHub y no quieres incluir tu calibración local, plantillas capturadas ni tu historial personal:

```gitignore
__pycache__/
*.pyc
doaxvv_config.json
historial_partidas.csv
templates/*/*.png
!templates/*/.gitkeep
```

## Hoja de ruta (posibles mejoras)

- Detección automática de fin de ronda por variación de fichas en la esquina superior derecha (`+200`, etc.) y etiqueta `BUST`.
- Reconocimiento opcional de cartas acostadas (90°) al doblar apuesta.
- Script de análisis (`analizar_historial.py`) con gráficos de rendimiento por `TC` y tipo de mano.

## Aviso

Proyecto educativo y de experimentación con visión artificial. No interactúa con la memoria ni los archivos del juego. Revisa siempre los términos de servicio de cualquier plataforma o juego antes de usar herramientas externas.
"# DOAXVV-Blackjack-Helper" 
