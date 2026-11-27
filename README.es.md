# BirdSync

<p align="center"><img src="docs/images/banner-v2.jpg" alt="BirdSync — Intelligent Nest Monitoring" width="100%"></p>

<p align="left">🇬🇧 <a href="README.md">English version · Versión en inglés</a></p>

**Una casita nido inteligente y solar para pájaros pequeños: dos cámaras, sensores, nido con báscula, WiFi y Bluetooth — y ahorra energía por defecto.**

[360°](#vista-360) · [Funciones](#funciones) · [Comportamiento inteligente](#comportamiento-inteligente) · [Plano de montaje](#plano-de-montaje-a3) · [Voltaje](#voltaje-durante-las-sesiones-de-cámara) · [Arquitectura](#arquitectura) · [Energía](#energía) · [Panel](#panel-web) · [Constrúyela](#constrúyela) · [Pruébalo](#pruébalo-sin-hardware) · [Estado](#estado-del-proyecto)

> **Versión de diseño 0.1.** El modelo, los planos, la lógica de control y el panel web están comprobados en un ordenador y el firmware del ESP32 compila. No se ha impreso, cableado ni probado nada en exterior.

## Vista 360

<p align="center"><img src="docs/images/turntable.gif" alt="Montada, dando la vuelta completa" width="520"><br><sub>Montada, dando la vuelta completa</sub></p>

<p align="center"><img src="docs/images/explode_360.gif" alt="Todas las piezas salen a la vez, repartidas alrededor del centro, y vuelven" width="720"><br><sub>Todas las piezas salen a la vez, repartidas alrededor del centro, y vuelven</sub></p>

<details open>
<summary><b>Ocho ángulos fijos</b></summary>
<p align="center"><img src="docs/images/angles.jpg" alt="Ocho ángulos fijos" width="100%"></p>
</details>

<table>
<tr>
<td align="center" width="33%"><img src="docs/images/exploded.jpg" alt="Vista 360" width="100%"></td>
<td align="center" width="33%"><img src="output/renders/section.png" alt="Vista seccionada" width="100%"><br><sub>Vista seccionada</sub></td>
<td align="center" width="33%"><img src="output/renders/door_open.png" alt="Puerta abierta para limpiar" width="100%"><br><sub>Puerta abierta para limpiar</sub></td>
</tr>
</table>

## Funciones

<table>
<tr>
<td width="33%" valign="top"><b>🔋 Ahorro por defecto</b><br>De fábrica solo funcionan los sensores, cada 10 minutos. Cámaras, infrarrojos, sonido y contador empiezan apagados.</td>
<td width="33%" valign="top"><b>📷 Dos cámaras</b><br>Cámara gran angular con visión nocturna sobre el nido y una pequeña vigilando la entrada.</td>
<td width="33%" valign="top"><b>⚖️ Detección de actividad</b><br>La bandeja del nido descansa sobre una célula de carga: llegadas, tiempo en casa y peso del visitante.</td>
</tr>
<tr>
<td width="33%" valign="top"><b>🌡️ Sensores</b><br>Temperatura y humedad del nido y del exterior, presión, luz y contador de entradas opcional.</td>
<td width="33%" valign="top"><b>☀️ Tejado solar</b><br>Panel de 6 W; el altillo gira en pasos de 90° para que mire al sur esté donde esté la entrada.</td>
<td width="33%" valign="top"><b>🪫 Dos bancos de batería</b><br>Uno trabaja y otro descansa y se carga primero. Nunca se conectan entre sí.</td>
</tr>
<tr>
<td width="33%" valign="top"><b>📶 Bluetooth + WiFi</b><br>Enciende la cámara desde el móvil por Bluetooth y mírala en un panel web por WiFi.</td>
<td width="33%" valign="top"><b>🛠️ Impresa o de madera</b><br>24 piezas STL para impresora de 220 × 220 × 250 mm, o planos 1:1 en pino de 15 mm.</td>
<td width="33%" valign="top"><b>🌍 Inglés y español</b><br>Guía, planos, panel y página Bluetooth.</td>
</tr>
<tr>
<td width="33%" valign="top"><b>🚨 Inteligencia ambiental</b><br>Calor, frío, humedad, caída de presión, lecturas anómalas, sensores averiados e intrusos generan avisos.</td>
<td width="33%" valign="top"><b>🐦 Conoce a su inquilino</b><br>Estima la especie por el peso y, con un modelo opcional, por imágenes.</td>
<td width="33%" valign="top"><b>📅 Sigue la temporada</b><br>El ritmo de los sensores y los avisos cambian según especie y fase de cría.</td>
</tr>
</table>

## Comportamiento inteligente

Todo funciona en el ESP32 de bajo consumo, con la Raspberry Pi apagada (salvo las estimaciones por imagen).

```mermaid
flowchart LR
    SCALE["Báscula del nido, cada 30 s"] --> ACT["Visitas · peso · tiempo en casa"]
    ACT --> SP["Estimación de especie"]
    PIC["Imágenes (modelo opcional)"] --> SP
    ACT --> PH["Fase de cría"]
    CAL["Calendario"] --> PH
    SP --> REG["Autorregulación: ritmo de sensores, límite de calor"]
    PH --> REG
    ENV["Temperatura · humedad · presión"] --> AL["Avisos"]
    ACT --> AL
    REG --> AL
```

**Actividad.** Un salto de 5 g o más sobre el nido vacío es un ave. El peso del nido vacío se sigue despacio a medida que se suman material y pollos. Las visitas de menos de 30 s pueden perderse; el contador de barrera opcional capta cada paso.

| Fase | Se reconoce por | Qué hace la casa |
|---|---|---|
| Observando todavía | primer día | tus ajustes |
| Vacía | días sin visitas | sensores cada 30 min o más |
| Refugio nocturno | duerme allí, fuera de día | sensores cada 20 min o más |
| Visitas y construcción | visitas en temporada | tus ajustes |
| Incubando | dos días y noches casi siempre sentada | sensores cada 5 min, límite de calor de la especie |
| Pollos en el nido | dos días de muchas visitas cortas | igual, más aviso de nido frío |
| Los pollos han volado | dos días sin visitas | tus ajustes y después vacía |

**Avisos:** nido demasiado caliente · nido frío con pollos · temperatura subiendo deprisa · nido húmedo · presión cayendo · helada · ola de calor · anómalo para esa hora (aprendido) · sensor averiado · horas sin adultos · visitante pesado. Se ven en el panel web y por Bluetooth; no hay notificaciones push.

**Especies:** herrerillos común y capuchino, carboneros común y garrapinos, papamoscas cerrojillo, gorriones molinero y común, trepador azul ([valores y fuentes](hardware/species.es.md)). Decide a partir de 8 visitas y solo con un 70 % de confianza; los páridos pequeños pesan demasiado parecido para distinguirlos por peso: elige la especie en el panel o añade imágenes.

**Imágenes (opcional):** `bash software/install.sh --with-bird-model` descarga el clasificador de aves iNaturalist de Google (no conoce el herrerillo capuchino). Aprendió con fotos de día, así que de noche cabe esperar malos resultados. Las fotos de identificación empiezan en 0 al día.

## Arquitectura

Dos controladores se reparten el trabajo: uno de bajo consumo que nunca deja de vigilar y otro potente que duerme hasta que hace falta.

```mermaid
flowchart LR
    SUN["Panel solar 6 W"] --> BAT["Dos bancos LiFePO4"]
    SENS["Sensores · báscula · reloj"] --> ESP["ESP32 — siempre vigilando"]
    ESP -- "reparte solar y consumo" --> BAT
    PHONE["Móvil"] <-- "Bluetooth" --> ESP
    ESP -- "enciende a demanda" --> PI["Raspberry Pi Zero 2 W — apagada por defecto"]
    ESP <-- "datos por serie" --> PI
    PI --> CAM["Cámaras · micrófono · luz IR"]
    PI -- "WiFi" --> WEB["Panel web"]
```

### De abajo arriba

| Capa | Qué hay dentro |
|---|---|
| Tejado solar y altillo | Panel de 6 W, altillo orientable |
| Techo con cámara | Cámara NoIR gran angular, LED 940 nm, micrófono |
| Cámara de nido | Forro de contrachapado, puerta abatible, anillos 28/32/35 mm |
| Báscula | Bandeja extraíble sobre célula de carga |
| Cámara térmica | Hueco de aire con correderas verano/invierno |
| Bahía de electrónica | Bandeja extraíble: Pi, ESP32, baterías, cargadores |

## Energía

| Nivel | Carga | Qué ocurre |
|---|---|---|
| Pleno | más del 70 % | Todo lo que configures |
| Normal | 40–70 % | Cámara a demanda; modo fijo limitado a 4 h al día |
| Ahorro | 20–40 % | Solo cámara manual, 3 minutos; sensores cada 15 min o más |
| Supervivencia | menos del 20 % | Sensores cada 30 min; la reserva es intocable |

**Modos de cámara:** a demanda (por defecto) · programada · fija.

### Autonomía estimada

Cifras de diseño, no mediciones: 38,4 Wh de batería y unos 11,7 Wh de captación diaria en invierno.

| Uso | Wh/día | Días sin sol | Lo sostiene el sol de invierno |
|---|---:|---:|:--:|
| Solo sensores | 0,65 | 47 | ✅ |
| **Por defecto** (+10 min de cámara) | **1,09** | **28** | ✅ |
| Cría: sensores 5 min + 2 fotos de identificación | 1,31 | 24 | ✅ |
| Cámara 1 h al día | 3,11 | 10 | ✅ |
| Cámara fija 4 h | 10,13 | 3 | ⚠️ justo |
| Cámara fija 24 h | 57,41 | 0,5 | ❌ |

Detalle: [hardware/energy.es.md](hardware/energy.es.md)

## Voltaje durante las sesiones de cámara

Una ráfaga de wifi o el arranque de la Pi pueden reiniciar la casa aunque la batería parezca bien en reposo, así que la media diaria no basta.

- El ESP32 lee la batería durante un segundo **justo antes** de encender la Pi y después muestrea cada 4 ms aproximadamente hasta que se apaga.
- Cada caída queda etiquetada con lo que hacía la Pi: arranque, espera, directo, grabación o sonido.
- El panel muestra la curva, el voltaje mínimo por actividad, la tendencia entre sesiones y la pausa desde la anterior, para ajustar cuánto y cada cuánto usar la cámara. Con descarga en CSV.
- Marca las lecturas bajo el nivel de aviso (2900 mV, ajustable) y los reinicios en mitad de una sesión.

Viene activado porque solo funciona con la Pi ya encendida; se apaga en los ajustes. Mide **solo el lado de la batería**: revisa la línea de 5 V de la Pi con un osciloscopio en el primer prototipo. La pantalla de abajo es del simulador, así que sus cifras son inventadas.

<p align="center"><img src="docs/images/power_es.jpg" alt="Voltaje de la batería antes y durante una sesión de cámara" width="70%"></p>

## Panel web

Vista en directo, gráficas, galería, baterías y previsión de autonomía antes de cambiar un ajuste. Capturas del simulador.

<table>
<tr>
<td valign="top" width="50%"><img src="docs/images/panel_es.jpg" alt="Panel web" width="100%"></td>
<td valign="top" width="50%"><img src="docs/images/panel_en.jpg" alt="Panel web" width="100%"></td>
</tr>
</table>

## Constrúyela

| Quieres | Ve a |
|---|---|
| 🧩 Plano ilustrado en 3 hojas A3 (EN/ES) | [BirdSync_assembly_plan_A3_en_es.pdf](docs/BirdSync_assembly_plan_A3_en_es.pdf) |
| 📘 Guía de montaje, 26 páginas | [PDF en español](docs/es/BirdSync_guia_de_montaje.pdf) · [English PDF](docs/en/BirdSync_assembly_guide.pdf) |
| 🧊 Escena de Blender | [birdsync.blend](output/blend/birdsync.blend) |
| 🖨️ Piezas para imprimir | [output/stl/](output/stl) |
| 🪵 Versión en madera y forro | [plans/output/](plans/output): SVG 1:1, DXF, lista de corte |
| 🛒 Lista de la compra | [hardware/bom.csv](hardware/bom.csv) |
| 🔌 Pines y cableado | [pines](hardware/pinout.es.md) · [circuito de energía](hardware/power_circuit.es.md) |
| 📡 Página de control Bluetooth | [control.html](software/ble/control.html) |

| Especificación | Valor |
|---|---|
| Cuerpo | 150 × 150 mm, unos 43 cm de alto con tejado |
| Interior del nido | 135,6 × 135,6 mm con forro |
| Entrada | 28, 32 o 35 mm, centro a 128 mm del suelo del nido |
| Material | ASA o PETG, unos 1,7 kg si fuera macizo |

Recomendado: boquilla 0,4 mm, capas de 0,2 mm, 4 paredes, giroide 20–30 %. No PLA.

### Plano de montaje (A3)

Estilo manual de juguete, en inglés y español en las mismas hojas: piezas numeradas, dónde va cada una, cómo se apilan los módulos y lista de piezas. Imprime en A3 apaisado.

<p align="center"><a href="docs/BirdSync_assembly_plan_A3_en_es.pdf"><img src="docs/images/assembly_plan.jpg" alt="Primera hoja del plano de montaje A3" width="100%"></a></p>

### El montaje de un vistazo

<table>
<tr>
<td align="center" width="25%"><img src="output/renders/step_01_sled.png" alt="Bandeja de electrónica" width="100%"><br><sub><b>1.</b> Bandeja de electrónica</sub></td>
<td align="center" width="25%"><img src="output/renders/step_02_deck.png" alt="Plataforma superior" width="100%"><br><sub><b>2.</b> Plataforma superior</sub></td>
<td align="center" width="25%"><img src="output/renders/step_03_bay.png" alt="Bahía de electrónica" width="100%"><br><sub><b>3.</b> Bahía de electrónica</sub></td>
<td align="center" width="25%"><img src="output/renders/step_04_thermal.png" alt="Módulo térmico" width="100%"><br><sub><b>4.</b> Módulo térmico</sub></td>
</tr>
<tr>
<td align="center" width="25%"><img src="output/renders/step_05_scale.png" alt="Báscula y bandeja" width="100%"><br><sub><b>5.</b> Báscula y bandeja</sub></td>
<td align="center" width="25%"><img src="output/renders/step_06_nest.png" alt="Cámara de nido" width="100%"><br><sub><b>6.</b> Cámara de nido</sub></td>
<td align="center" width="25%"><img src="output/renders/step_07_door.png" alt="Puerta y entrada" width="100%"><br><sub><b>7.</b> Puerta y entrada</sub></td>
<td align="center" width="25%"><img src="output/renders/step_08_outdoor_camera.png" alt="Cámara exterior" width="100%"><br><sub><b>8.</b> Cámara exterior</sub></td>
</tr>
<tr>
<td align="center" width="25%"><img src="output/renders/step_09_ceiling.png" alt="Techo con cámara" width="100%"><br><sub><b>9.</b> Techo con cámara</sub></td>
<td align="center" width="25%"><img src="output/renders/step_10_roof.png" alt="Altillo y tejado solar" width="100%"><br><sub><b>10.</b> Altillo y tejado solar</sub></td>
<td align="center" width="25%"><img src="output/renders/step_11_mounting.png" alt="Canal trasero y soportes" width="100%"><br><sub><b>11.</b> Canal trasero y soportes</sub></td>
<td></td>
</tr>
</table>

## Pruébalo sin hardware

Necesita [uv](https://docs.astral.sh/uv/) y un compilador de C++. El simulador ejecuta la **misma lógica de control** que el ESP32.

```bash
make demo
```

Abre <http://127.0.0.1:8080>. La contraseña se escribe en `software/data/first-password.txt`. El panel arranca en inglés; el español se elige arriba.

### Firmware

Necesita [PlatformIO](https://platformio.org/). Tamaño compilado: 70,8 % de la flash y 10,0 % de la RAM.

```bash
make firmware
```

### Regenerar todo

Necesita Blender 5.2, `uv` y un compilador de C++. Todas las medidas están en [design/params.py](design/params.py) y todos los textos en [i18n/](i18n).

```bash
make all
```

Solo el plano A3:

```bash
make poster
```

Las imágenes y animaciones de esta página:

```bash
make media
```

```text
design/      medidas (fuente única)
blender/     modelo paramétrico, comprobaciones, animaciones
output/      .blend, STL, renders
plans/       versión en madera y forro
hardware/    componentes, pines, cableado, energía
firmware/    ESP32 (lógica comprobable en un ordenador)
software/    servicio de la Raspberry Pi, panel web, página Bluetooth
docs/        guías PDF (en, es)
i18n/        textos en inglés y español
```

## Estado del proyecto

| Área | Estado |
|---|---|
| Modelo 3D: estanco, cabe en la cama, parejas comprobadas y puerta sin colisiones | ✅ comprobado por software |
| Lógica de control, inteligente y de voltaje (1336 comprobaciones con datos inventados) y software de la Pi (16 pruebas) | ✅ superadas |
| Panel web en simulación | ✅ probado en navegador |
| Firmware del ESP32 | ✅ compila · ⬜ sin probar en la placa |
| Actividad, especie, fases y avisos con aves reales | ⬜ ajustados solo con datos inventados |
| Modelo de imagen | ⬜ nunca ejecutado con el modelo real |
| Captura de voltaje en hardware real, línea de 5 V | ⬜ requiere prototipo y osciloscopio |
| Medidas reales de componentes | ⬜ varias sin verificar |
| Circuito de conmutación de baterías | ⬜ solo diseño — probar antes en mesa |
| Impresión, estanqueidad, calor, Bluetooth, cámaras, consumo | ⬜ requiere prototipo |

## Aves y seguridad

- Instala o modifica la caja solo fuera de la época de cría y nunca abras un nido ocupado.
- Madera sin tratar dentro, sin vapores, sin percha bajo la entrada; evita el sol de tarde.
- Celdas LiFePO4 con protección y fusibles; nunca cargar bajo 0 °C.
- Apunta la cámara exterior solo a tu propiedad. Mantén el panel web en tu red doméstica.
