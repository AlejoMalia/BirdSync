# BirdSync

<p align="center"><img src="docs/images/banner-v2.jpg" alt="BirdSync — Intelligent Nest Monitoring" width="100%"></p>

<p align="center"><a href="README.md">English</a></p>

**Una casita nido inteligente y solar para pájaros pequeños: dos cámaras, sensores, nido con báscula, WiFi y Bluetooth — y ahorra energía por defecto.**

[360°](#vista-360) · [Funciones](#funciones) · [Arquitectura](#arquitectura) · [Energía](#energía) · [Panel](#panel-web) · [Constrúyela](#constrúyela) · [Pruébalo](#pruébalo-sin-hardware) · [Estado](#estado-del-proyecto)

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
<td width="33%" valign="top"><b>⚖️ Nido con báscula</b><br>La bandeja del nido descansa sobre una célula de carga.</td>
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
</table>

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
| Solo sensores | 0,65 | 48 | ✅ |
| **Por defecto** (+10 min de cámara) | **1,08** | **28** | ✅ |
| Cámara 1 h al día | 3,10 | 10 | ✅ |
| Cámara fija 4 h | 10,13 | 3 | ⚠️ justo |
| Cámara fija 24 h | 57,40 | 0,5 | ❌ |

Detalle: [hardware/energy.es.md](hardware/energy.es.md)

## Panel web

Vista en directo, gráficas, galería, baterías y previsión de autonomía antes de cambiar un ajuste. Capturas del simulador.

<table>
<tr>
<td valign="top" width="68%"><img src="docs/images/panel_en.jpg" alt="Panel web" width="100%"></td>
<td valign="top" width="32%"><img src="docs/images/panel_es.jpg" alt="Panel web" width="100%"></td>
</tr>
</table>

## Constrúyela

| Quieres | Ve a |
|---|---|
| 📘 Guía de montaje, 24 páginas | [PDF en español](docs/es/BirdSync_guia_de_montaje.pdf) · [English PDF](docs/en/BirdSync_assembly_guide.pdf) |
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

Necesita [PlatformIO](https://platformio.org/). Tamaño compilado: 68,9 % de la flash y 8,3 % de la RAM.

```bash
make firmware
```

### Regenerar todo

Necesita Blender 5.2, `uv` y un compilador de C++. Todas las medidas están en [design/params.py](design/params.py) y todos los textos en [i18n/](i18n).

```bash
make all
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
| Lógica de control (84 comprobaciones) y software de la Pi (11 pruebas) | ✅ superadas |
| Panel web en simulación | ✅ probado en navegador |
| Firmware del ESP32 | ✅ compila · ⬜ sin probar en la placa |
| Medidas reales de componentes | ⬜ varias sin verificar |
| Circuito de conmutación de baterías | ⬜ solo diseño — probar antes en mesa |
| Impresión, estanqueidad, calor, Bluetooth, cámaras, consumo | ⬜ requiere prototipo |

## Aves y seguridad

- Instala o modifica la caja solo fuera de la época de cría y nunca abras un nido ocupado.
- Madera sin tratar dentro, sin vapores, sin percha bajo la entrada; evita el sol de tarde.
- Celdas LiFePO4 con protección y fusibles; nunca cargar bajo 0 °C.
- Apunta la cámara exterior solo a tu propiedad. Mantén el panel web en tu red doméstica.
