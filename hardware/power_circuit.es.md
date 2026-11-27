# Circuito de energía

[English](power_circuit.md) · Esquema: [wiring_power_es.svg](wiring_power_es.svg)

**Estado: diseñado, aún no construido.** Pruébalo en la mesa, en el orden de
abajo, antes de montarlo en la casa.

## Principio: los dos bancos nunca se tocan

| Camino | Cómo se mantienen separados |
|---|---|
| Carga | Cada celda tiene su propio cargador, cableado fijo. Solo se conmuta la **entrada solar** entre cargadores, nunca un borne de batería. |
| Consumo | Cada celda alimenta el bus por su propio diodo ideal con bloqueo inverso: el banco más lleno no puede meter corriente en el otro. |
| Estado por defecto | Con el ESP32 en reinicio, los dos caminos de consumo están **conectados** (no hay apagón mientras quede carga) y el solar va al cargador A. |

## Por cada banco

`celda + placa de protección → fusible 3 A → shunt INA228 → nodo → BAT del cargador y entrada del diodo ideal`

El shunt va junto a la celda para contar carga y descarga.

## Control de los interruptores

- **Pin CE del LM66100.** Se compara con la tensión de entrada, no con un umbral
  lógico: una señal de 3,3 V no desactiva con seguridad una entrada de 3,4 V.
  Lleva CE a la tensión de ese banco con la etapa N-MOSFET de la ficha de TI y
  comprueba en la mesa que `PIN_LOAD_x_OFF = alto` desconecta de verdad.
- **Interruptores solares.** P-MOSFET en el lado alto, gobernados por N-MOSFET.
  Las resistencias deben dar A = conectado y B = desconectado con los pines flotantes.
- El firmware retiene los niveles durante el reposo profundo (`gpio_hold_en`).

## Frío y calor

- LiFePO4 no se debe cargar bajo 0 °C. Dos barreras independientes: la NTC de
  10 kΩ de cada cargador (revisa el puente TH y los umbrales en la guía del
  cargador) y el firmware, que quita el solar bajo 1 °C y lo devuelve sobre 4 °C.
- El firmware también detiene la carga por encima de 45 °C.

## Límites de corriente a comprobar

- El LM66100 admite 1,5 A. Los picos estimados de la Pi desde 3,0 V rondan 1 A.
  Mídelos; si pasan de 1,2 A usa un diodo ideal o multiplexor mayor.
- Confirma que el elevador de 5 V arranca la Pi con 3,0 V de entrada.

## Orden de pruebas en la mesa

1. Cargadores solos: puente en 3,65 V, medido sin celda.
2. Un banco, con fusible y carga ficticia.
3. Dos bancos a distinta tensión: la corriente entre ellos debe ser ≈ 0 mA.
4. Conmutar la carga 100 veces registrando el bus: el ESP32 no se reinicia.
5. Enfriar una sonda bajo 0 °C: la corriente de carga debe caer a cero.
6. Arranque y apagado limpio de la Pi a 3,0 V, 3,2 V y 3,4 V.
