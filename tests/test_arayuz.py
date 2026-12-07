"""Streamlit giriş noktasının ağsız testleri."""

import os
import subprocess
import sys
from pathlib import Path

MAIN = Path(__file__).resolve().parent.parent / "app" / "main.py"

# `streamlit run` gibi yalnızca app/ klasörünü yola ekler; proje kökü yolda değildir.
_BETIK = """
import os, sys
main = sys.argv[1]
sys.path.insert(0, os.path.dirname(main))
from importlib.util import find_spec
assert find_spec("core") is None, "Test ortamı proje kökünü zaten içeriyor"
from streamlit.testing.v1 import AppTest
at = AppTest.from_file(main, default_timeout=60).run()
assert not at.exception, [h.value for h in at.exception]
assert any("CV’nizi Analiz Edin" in h.proto.body for h in at.get("html"))
kok = os.path.dirname(os.path.dirname(main))
at.run()
assert sys.path.count(kok) == 1
for ad in ("app", "core"):
    assert os.path.dirname(sys.modules[ad].__file__) == os.path.join(kok, ad)
"""


def test_giris_noktasi_proje_koku_yolda_olmadan_calisir(tmp_path):
    ortam = {ad: deger for ad, deger in os.environ.items() if ad != "PYTHONPATH"}
    sonuc = subprocess.run(
        [sys.executable, "-c", _BETIK, str(MAIN)],
        cwd=tmp_path, env=ortam, capture_output=True, text=True, timeout=120,
    )  # fmt: skip
    assert sonuc.returncode == 0, sonuc.stderr[-2000:]
