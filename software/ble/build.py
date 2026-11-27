"""Builds control.html (works as a local file) with both languages inside."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent

texts = {lang: json.loads((ROOT / "i18n" / f"{lang}.json").read_text())["ble"]
         for lang in ("en", "es")}
data = json.dumps(texts, ensure_ascii=False).replace("</", "<\\/")
page = (HERE / "control.template.html").read_text().replace("/*I18N*/", data)
(HERE / "control.html").write_text(page)
print("software/ble/control.html written")
