"""Picture-based species guesses, sent to the ESP32 as votes.

No model ships with BirdSync. `install.sh --with-bird-model` downloads Google's
iNaturalist bird classifier (Coral test data); any TensorFlow Lite image model
with "Scientific name (Common name)" labels works. Untested on hardware, and the
model learnt from daylight photographs: expect poor results on infrared images.
"""
import importlib.util
import io
from pathlib import Path

from .config import REPO

MIN_CONFIDENCE = 50   # percent; weaker guesses are not counted


def species_table() -> list:
    spec = importlib.util.spec_from_file_location("birdsync_species",
                                                  REPO / "hardware" / "species.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.SPECIES


def match_labels(labels: list, species: list) -> dict:
    """Model output index -> species code, matched by scientific name."""
    wanted = {s["latin"]: s["code"] for s in species}
    out = {}
    for i, label in enumerate(labels):
        latin = label.split("(")[0].strip()
        if latin in wanted:
            out[i] = wanted[latin]
    return out


class SimClassifier:
    """Reports a great tit now and then, so the simulator shows the whole path."""

    def __init__(self):
        self._n = 0

    def classify(self, jpeg: bytes):
        self._n += 1
        return ("great_tit", 82) if self._n % 3 else None


class TfliteClassifier:
    def __init__(self, model: Path, labels: Path):
        try:
            from tflite_runtime.interpreter import Interpreter
        except ImportError:
            from ai_edge_litert.interpreter import Interpreter
        self._net = Interpreter(model_path=str(model), num_threads=2)
        self._net.allocate_tensors()
        self._in = self._net.get_input_details()[0]
        self._out = self._net.get_output_details()[0]
        self._codes = match_labels(Path(labels).read_text().splitlines(), species_table())
        if not self._codes:
            raise RuntimeError("the labels name none of the known species")

    def classify(self, jpeg: bytes):
        """Returns (species code, confidence %) or None when unsure."""
        import numpy as np
        from PIL import Image
        _, height, width, _ = self._in["shape"]
        image = Image.open(io.BytesIO(jpeg)).convert("RGB")
        side = min(image.size)
        left, top = (image.width - side) // 2, (image.height - side) // 2
        image = image.crop((left, top, left + side, top + side)).resize((width, height))
        data = np.asarray(image)[None]
        if self._in["dtype"] != np.uint8:
            data = data.astype(self._in["dtype"]) / 127.5 - 1
        self._net.set_tensor(self._in["index"], data)
        self._net.invoke()
        scores = self._net.get_tensor(self._out["index"])[0].astype(float)
        scale, zero = self._out.get("quantization", (0, 0))
        if scale:
            scores = (scores - zero) * scale
        best = int(scores.argmax())     # the winner over all classes, not only ours
        confidence = int(round(float(scores[best]) * 100))
        if best not in self._codes or confidence < MIN_CONFIDENCE:
            return None
        return self._codes[best], min(confidence, 100)


def load(settings):
    """The classifier for these settings, or None when there is no model."""
    if settings.simulate:
        return SimClassifier()
    if not settings.species_model or not settings.species_labels:
        return None
    return TfliteClassifier(Path(settings.species_model), Path(settings.species_labels))
