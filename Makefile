# BirdSync: `make all` regenerates models, drawings, documents and runs the tests.
BLENDER ?= blender
PY ?= python3
PIO ?= $(shell command -v pio || echo $(HOME)/.platformio-venv/bin/pio)
UV ?= uv run -q --python 3.12

.PHONY: poster media all model validate plans hardware ble pdf test test-core test-software demo firmware clean

all: model validate plans hardware ble pdf poster test

model:
	$(BLENDER) -b --factory-startup --python-exit-code 1 -P blender/build.py

validate:
	$(BLENDER) -b output/blend/birdsync.blend --python-exit-code 1 -P blender/validate.py

plans:
	$(PY) plans/generate.py

hardware:
	$(PY) hardware/generate.py
	$(PY) hardware/energy.py

ble:
	$(PY) software/ble/build.py

pdf:
	$(UV) --with reportlab --with pymupdf --with pillow python docs/build_pdf.py

# A3 toy-manual assembly plan.
poster:
	$(BLENDER) -b output/blend/birdsync.blend --python-exit-code 1 -P blender/poster.py -- output/poster
	$(UV) --with reportlab --with pymupdf --with pillow python docs/build_poster.py output/poster

test: test-core test-software

test-core:
	mkdir -p firmware/test_host/build
	c++ -std=c++17 -Wall -Wextra -Werror firmware/test_host/test_core.cpp firmware/lib/core/core.cpp firmware/lib/core/smart.cpp firmware/lib/core/trace.cpp -o firmware/test_host/build/test_core
	./firmware/test_host/build/test_core

test-software:
	$(UV) --with pytest --with pillow pytest -q -p no:cacheprovider software/tests

demo:
	$(UV) --directory software --with pillow python -m birdsync --simulate

# Needs PlatformIO (downloads the ESP32 toolchain the first time).
firmware:
	cd firmware && $(PIO) run

# 360 degree animations and still pictures used by the README files.
media:
	$(BLENDER) -b output/blend/birdsync.blend --python-exit-code 1 -P blender/turntable.py -- output/frames
	$(UV) --with pillow python blender/make_gifs.py output/frames
	rm -rf output/frames

clean:
	rm -rf firmware/test_host/build software/data
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
