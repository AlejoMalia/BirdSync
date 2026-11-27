"""Prints and saves the energy table (EN/ES). Run: python3 hardware/energy.py"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "software"))
from birdsync import energy_model as em  # noqa: E402

NAMES = {
    "default": ("Default (10 min sensors, 10 min camera)", "Por defecto (sensores 10 min, cámara 10 min)"),
    "sensors_only": ("Sensors only", "Solo sensores"),
    "sensors_5min": ("Sensors every 5 min", "Sensores cada 5 min"),
    "breeding": ("Breeding: 5 min sensors, 2 identification photos",
                 "Cría: sensores 5 min, 2 fotos de identificación"),
    "one_hour_camera": ("Camera 1 h a day", "Cámara 1 h al día"),
    "with_counter": ("Entrance counter on", "Contador de entrada activo"),
    "fixed_4h": ("Camera fixed 4 h", "Cámara fija 4 h"),
    "fixed_24h": ("Camera fixed 24 h", "Cámara fija 24 h"),
}


def days(x, lang):
    if x == float("inf"):
        return "sun covers it" if lang == "en" else "lo cubre el sol"
    return f"{x:.0f}" if x >= 10 else f"{x:.1f}"


def table(lang):
    head = (["Scenario", "Wh/day", "Days without sun", "Winter", "Summer"] if lang == "en"
            else ["Escenario", "Wh/día", "Días sin sol", "Invierno", "Verano"])
    rows = [head]
    for key, prof in em.SCENARIOS.items():
        wh = em.daily_wh(prof)["total"]
        rows.append([NAMES[key][lang == "es"], f"{wh:.2f}", days(em.autonomy_days(wh), lang),
                     days(em.autonomy_days(wh, "winter"), lang),
                     days(em.autonomy_days(wh, "summer"), lang)])
    return rows


def markdown(lang):
    rows = table(lang)
    if lang == "en":
        title = "Energy estimate"
        intro = (f"Estimates, not measurements. Battery: {em.BANKS} × {em.BANK_WH:.1f} Wh, "
                 f"{em.USABLE:.0%} usable. Sun harvest per day with a {em.PANEL_W:.0f} W panel: "
                 f"winter {em.solar_wh('winter'):.1f} Wh, summer {em.solar_wh('summer'):.1f} Wh, "
                 f"overcast {em.solar_wh('overcast'):.1f} Wh (assumed for Spain).")
    else:
        title = "Estimación de energía"
        intro = (f"Estimaciones, no mediciones. Batería: {em.BANKS} × {em.BANK_WH:.1f} Wh, "
                 f"{em.USABLE:.0%} utilizable. Captación diaria con panel de {em.PANEL_W:.0f} W: "
                 f"invierno {em.solar_wh('winter'):.1f} Wh, verano {em.solar_wh('summer'):.1f} Wh, "
                 f"cubierto {em.solar_wh('overcast'):.1f} Wh (supuesto para España).")
    lines = [f"# {title}", "", intro, "", "| " + " | ".join(rows[0]) + " |",
             "|---|" + "---:|" * 4]
    lines += ["| " + " | ".join(r) + " |" for r in rows[1:]]
    return "\n".join(lines) + "\n"


def main():
    for lang, name in (("en", "energy.md"), ("es", "energy.es.md")):
        (HERE / name).write_text(markdown(lang))
    print(markdown("en"))


if __name__ == "__main__":
    main()
