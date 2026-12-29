from __future__ import annotations

import base64
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from image_fixtures import FIXTURES, write_rgb_png, write_solid_png
from PySide6.QtGui import QImage

from videobatch_fast.plugin_signing import quarantine_plugin, sign_plugin_directory, verify_plugin_signature
from videobatch_fast.plugins import validate_plugin
from videobatch_fast.registry import PROJECT_ROOT, load_json
from videobatch_fast.visual_regression import compare_visual, validate_reference_palette, validate_semantic_colors


ORACLE_DIR = FIXTURES / "legacy_visual_oracle"


def _rgb(image: QImage) -> bytes:
    rgb = image.convertToFormat(QImage.Format.Format_RGB888)
    width, height, stride = rgb.width(), rgb.height(), rgb.bytesPerLine()
    raw = bytes(rgb.constBits())
    return b"".join(raw[y*stride:y*stride+width*3] for y in range(height))


def _oracle():
    return json.loads((ORACLE_DIR / "oracle.json").read_text())


def trust_for(private: Ed25519PrivateKey) -> dict:
    public_raw = private.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return {
        "schema_version": 1,
        "policy": {"algorithm": "ed25519", "maximum_files": 128, "maximum_total_size": 5242880},
        "trusted_keys": {
            "test-key": {
                "algorithm": "ed25519",
                "public_key_base64": base64.b64encode(public_raw).decode("ascii"),
                "status": "active",
            }
        },
        "revoked_keys": [],
    }


class PluginSigningTests(unittest.TestCase):
    def _plugin(self, root: Path) -> None:
        (root / "plugin.json").write_text(json.dumps({"id": "signed", "api_version": 1, "capability": "validator"}), encoding="utf-8")
        (root / "plugin.py").write_text("def validate(payload):\n    return True\n", encoding="utf-8")

    def test_unsigned_plugin_is_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._plugin(root)
            self.assertFalse(validate_plugin(root).valid)

    def test_signed_plugin_is_accepted(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._plugin(root)
            private = Ed25519PrivateKey.generate()
            trust = trust_for(private)
            with patch("videobatch_fast.plugin_signing.load_json", return_value=trust):
                sign_plugin_directory(root, private, "test-key")
                check = verify_plugin_signature(root, trust)
                self.assertTrue(check.valid, check.message)
                self.assertTrue(validate_plugin(root).valid)

    def test_modified_plugin_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._plugin(root)
            private = Ed25519PrivateKey.generate()
            trust = trust_for(private)
            with patch("videobatch_fast.plugin_signing.load_json", return_value=trust):
                sign_plugin_directory(root, private, "test-key")
                (root / "plugin.py").write_text("def validate(payload):\n    return False\n", encoding="utf-8")
                check = verify_plugin_signature(root, trust)
                self.assertFalse(check.valid)
                self.assertIn("verändert", check.message)

    def test_quarantine_preserves_invalid_plugin_and_reason(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            plugin = base / "bad"
            plugin.mkdir()
            self._plugin(plugin)
            target = quarantine_plugin(plugin, "Signatur ungültig", base / "quarantine")
            self.assertFalse(plugin.exists())
            self.assertTrue((target / "plugin.py").is_file())
            self.assertIn("Signatur ungültig", (target / "QUARANTINE_REASON.txt").read_text())


class VisualRegressionTests(unittest.TestCase):
    def test_reference_palette_contract(self):
        self.assertEqual(validate_reference_palette(), [])

    def test_all_visual_baselines_exist(self):
        registry = load_json("registries/VISUAL_REGRESSION_REGISTRY.json")
        for scenario in registry["scenarios"]:
            baseline = PROJECT_ROOT / "tests" / "baselines" / f"{scenario['id']}.png"
            self.assertTrue(baseline.is_file(), baseline)
            required = scenario.get("required_semantic_colors", [])
            if required:
                self.assertEqual(validate_semantic_colors(baseline, expected_colors=required), [])

    def test_identical_image_comparison_passes(self):
        baseline = PROJECT_ROOT / "tests" / "baselines" / "dashboard_1280x720_100.png"
        result = compare_visual("same", baseline, baseline)
        self.assertTrue(result.passed)
        self.assertEqual(result.dhash_distance, 0)

    def test_clear_visual_change_is_detected(self):
        baseline = PROJECT_ROOT / "tests" / "baselines" / "dashboard_1280x720_100.png"
        with tempfile.TemporaryDirectory() as tmp:
            changed = Path(tmp) / "changed.png"
            image=QImage(str(baseline))
            write_solid_png(changed,(image.width(),image.height()),"white")
            result = compare_visual("changed", baseline, changed)
            self.assertFalse(result.passed)


if __name__ == "__main__":
    unittest.main()


class QtVisualParityTests(unittest.TestCase):
    def test_registered_thresholds(self):
        from videobatch_fast.visual_regression import compare_visual
        with tempfile.TemporaryDirectory() as tmp:
            base, actual = Path(tmp)/"base.png", Path(tmp)/"actual.png"
            write_solid_png(base,(101,80),(0,0,0))
            for delta, expected in [(19, True), (20, False)]:
                write_solid_png(actual,(101,80),(delta,)*3)
                result = compare_visual("threshold", base, actual)
                self.assertAlmostEqual(result.mean_difference, delta/255)
                self.assertEqual(result.passed, expected)

    def test_difference_pixels_and_padding(self):
        from videobatch_fast.visual_regression import create_difference_image
        with tempfile.TemporaryDirectory() as tmp:
            base, actual, target = [Path(tmp)/name for name in ("base.png","actual.png","diff.png")]
            write_solid_png(base,(101,80),(10,30,90))
            write_solid_png(actual,(101,80),(30,20,180))
            original = base.read_bytes(), actual.read_bytes()
            create_difference_image(base, actual, target)
            self.assertEqual(_rgb(QImage(str(target))),bytes((80,40,255))*(101*80))
            self.assertEqual((base.read_bytes(),actual.read_bytes()),original)
            with self.assertRaises(ValueError):
                create_difference_image(base, actual, base)
            self.assertEqual(base.read_bytes(),original[0])

    def test_corrupt_image_fails_closed(self):
        from videobatch_fast.visual_regression import create_difference_image
        with tempfile.TemporaryDirectory() as tmp:
            base, actual, target = [Path(tmp)/name for name in ("base.png","actual.png","diff.png")]
            write_solid_png(base,(100,80))
            actual.write_bytes(b"not an image")
            self.assertFalse(compare_visual("corrupt",base,actual).passed)
            self.assertTrue(validate_semantic_colors(actual))
            self.assertTrue(validate_reference_palette(actual))
            with self.assertRaises(ValueError):
                create_difference_image(base,actual,target)
            self.assertFalse(target.exists())

    def test_baseline_metric_parity(self):
        import hashlib
        from videobatch_fast.visual_regression import compare_visual
        registry=load_json("registries/VISUAL_REGRESSION_REGISTRY.json")
        oracle=_oracle()["scenarios"]
        table=bytes(min(255,v+10) for v in range(256))
        with tempfile.TemporaryDirectory() as tmp:
            actual=Path(tmp)/"actual.png"
            for scenario in registry["scenarios"]:
                name=scenario["id"]
                baseline=PROJECT_ROOT/"tests"/"baselines"/(name+".png")
                with self.subTest(scenario=name):
                    reference=oracle[name]
                    self.assertEqual(hashlib.sha256(baseline.read_bytes()).hexdigest(),reference["baseline_sha256"])
                    source=QImage(str(baseline))
                    write_rgb_png(actual,(source.width(),source.height()),_rgb(source).translate(table))
                    result=compare_visual(name,baseline,actual)
                    self.assertAlmostEqual(result.mean_difference,reference["plus10_mean"],places=7)
                    self.assertTrue(result.passed)

    def test_visual_module_without_pillow(self):
        import subprocess
        import sys
        worker = """
import importlib.abc, sys
from pathlib import Path
class Block(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname == 'PIL' or fullname.startswith('PIL.'):
            raise ImportError('Pillow blocked')
sys.meta_path.insert(0,Block())
from videobatch_fast.visual_regression import compare_visual
path = Path(sys.argv[1])
assert compare_visual('same',path,path).passed
assert not any(k == 'PIL' or k.startswith('PIL.') for k in sys.modules)
"""
        baseline = PROJECT_ROOT/"tests"/"baselines"/"dashboard_1280x720_100.png"
        result = subprocess.run([sys.executable,"-c",worker,str(baseline)],
                                capture_output=True,text=True,timeout=60)
        self.assertEqual(result.returncode,0,result.stderr)


    def test_hash_boundary_exact_grid(self):
        from videobatch_fast.visual_regression import compare_visual
        with tempfile.TemporaryDirectory() as tmp:
            base,actual=Path(tmp)/"base.png",Path(tmp)/"actual.png"
            write_solid_png(base,(9,8),(128,128,128))
            for distance in (23,24,25):
                pixels=bytearray()
                for y in range(8):
                    value=128
                    for x in range(9):
                        pixels.extend((value,)*3)
                        value-=int(y*8+x<distance)
                write_rgb_png(actual,(9,8),bytes(pixels))
                result=compare_visual("hash-boundary",base,actual)
                self.assertEqual(result.dhash_distance,distance)
                self.assertEqual(result.passed,distance<=24)

    def test_resampled_decision_parity(self):
        import hashlib
        from videobatch_fast.visual_regression import compare_visual
        registry=load_json("registries/VISUAL_REGRESSION_REGISTRY.json")
        oracle=_oracle()["scenarios"]
        table=bytes(min(255,v+19) for v in range(256))
        with tempfile.TemporaryDirectory() as tmp:
            actual=Path(tmp)/"actual.png"
            for scenario in registry["scenarios"]:
                name=scenario["id"]
                baseline=PROJECT_ROOT/"tests"/"baselines"/(name+".png")
                row=oracle[name]
                self.assertEqual(hashlib.sha256(baseline.read_bytes()).hexdigest(),row["baseline_sha256"])
                source=QImage(str(baseline))
                for mode in ("resize","mirror","contrast"):
                    with self.subTest(scenario=name,mode=mode):
                        if mode=="resize":
                            candidate=ORACLE_DIR/(name+".png")
                        else:
                            pixels=_rgb(source.mirrored(True,False)) if mode=="mirror" else _rgb(source).translate(table)
                            write_rgb_png(actual,(source.width(),source.height()),pixels)
                            candidate=actual
                        expected=row["modes"][mode]
                        self.assertEqual(hashlib.sha256(_rgb(QImage(str(candidate)))).hexdigest(),expected["rgb_sha256"])
                        result=compare_visual(name,baseline,candidate)
                        print("VISUAL_PARITY",name,mode,expected["mean"],expected["dhash_distance"],result.mean_difference,result.dhash_distance,expected["passed"],result.passed)
                        self.assertEqual(result.dhash_distance,expected["dhash_distance"])
                        self.assertEqual(result.passed,expected["passed"])

    def test_hash_luminance_and_lanczos_reference(self):
        import random
        from videobatch_fast.visual_regression import _legacy_hash_pixels
        rng=random.Random(345)
        references=_oracle()["luminance"]
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"fixture.png"
            for width,height in ((9,8),(3,5),(101,79),(640,360),(9,53),(41,8)):
                with self.subTest(width=width,height=height):
                    write_rgb_png(path,(width,height),rng.randbytes(width*height*3))
                    expected=bytes.fromhex(references[f"{width}x{height}"])
                    self.assertEqual(_legacy_hash_pixels(QImage(str(path)),9,8),expected)

    def test_hash_cache_content_identity(self):
        from videobatch_fast import visual_regression as visual
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"source.png"
            pixels=bytes(v for _ in range(79) for x in range(101) for v in (x*2,)*3)
            write_rgb_png(path,(101,79),pixels)
            original=QImage(str(path))
            visual._HASH_CACHE.clear()
            with patch.object(visual,"_hash_pixels_rgb",wraps=visual._hash_pixels_rgb) as compute:
                first=visual._dhash(QImage(str(path)))
                self.assertEqual(visual._dhash(QImage(str(path))),first)
                self.assertEqual(compute.call_count,1)
                self.assertTrue(original.mirrored(True,False).save(str(path)))
                self.assertNotEqual(visual._dhash(QImage(str(path))),first)
                self.assertEqual(compute.call_count,2)

    def test_hash_integer_dot_fallback(self):
        from videobatch_fast import visual_regression as visual
        values = bytes([0,17,255,128])
        coeff = (-123456,789012,-345678,987654)
        expected = sum(a*b for a,b in zip(values,coeff))
        self.assertEqual(visual._dot(values,coeff),expected)
        with patch.object(visual.math,"sumprod",None,create=True):
            self.assertEqual(visual._dot(values,coeff),expected)

    def test_hash_performance_isolated(self):
        import statistics
        import time
        from PySide6.QtGui import QImage
        from videobatch_fast import visual_regression as visual
        path = PROJECT_ROOT/"tests"/"baselines"/"dashboard_1920x1080_100.png"
        image = QImage(str(path))
        self.assertFalse(image.isNull())
        cold, warm = [], []
        for _ in range(3):
            visual._HASH_CACHE.clear()
            start = time.perf_counter()
            expected = visual._dhash(image)
            cold.append((time.perf_counter()-start)*1000)
            for _ in range(5):
                start = time.perf_counter()
                self.assertEqual(visual._dhash(image),expected)
                warm.append((time.perf_counter()-start)*1000)
        print("DHASH_PERF",json.dumps({"cold_ms":cold,"warm_ms":warm,
            "cold_median_ms":statistics.median(cold),
            "warm_median_ms":statistics.median(warm)}))
        self.assertEqual(len(visual._HASH_CACHE),1)


class ScreenshotCaptureTests(unittest.TestCase):
    def test_screenshot_rejects_missing_display(self):
        from videobatch_fast.screenshot_capture import capture_tk_window
        with tempfile.TemporaryDirectory() as tmp, patch.dict("os.environ", {"DISPLAY":""}):
            target = Path(tmp)/"capture.png"
            with self.assertRaises(RuntimeError):
                capture_tk_window(None,target)
            self.assertFalse(target.exists())

    def test_screenshot_rejects_uniform_and_wrong_dimensions(self):
        from PySide6.QtGui import QImage
        from videobatch_fast.screenshot_capture import _validate
        image = QImage(100,80,QImage.Format.Format_RGB32)
        image.fill(0xff000000)
        with self.assertRaises(ValueError):
            _validate(image,100,80)
        with self.assertRaises(ValueError):
            _validate(image,101,80)

    def test_screenshot_native_wayland(self):
        import os
        import subprocess
        import sys
        if not os.environ.get("WAYLAND_DISPLAY"):
            self.skipTest("Native Wayland session required")
        worker = """
import importlib.abc,sys
from pathlib import Path
class Block(importlib.abc.MetaPathFinder):
    def find_spec(self,fullname,path=None,target=None):
        if fullname == 'PIL' or fullname.startswith('PIL.'):
            raise ImportError('Pillow blocked')
sys.meta_path.insert(0,Block())
from PySide6.QtWidgets import QApplication,QWidget,QHBoxLayout,QLabel
from PySide6.QtGui import QImage
from videobatch_fast.screenshot_capture import capture_qt_widget
app=QApplication([])
assert app.platformName().startswith('wayland')
window=QWidget()
layout=QHBoxLayout(window)
for color in ('#ff0000','#0000ff'):
    label=QLabel()
    label.setStyleSheet('background:'+color)
    layout.addWidget(label)
window.resize(320,180)
window.show()
app.processEvents()
target=Path(sys.argv[1])
capture_qt_widget(window,target)
image=QImage(str(target))
assert image.pixelColor(image.width()//4,image.height()//2).red()>240
assert image.pixelColor(3*image.width()//4,image.height()//2).blue()>240
window.hide()
try:
    capture_qt_widget(window,target)
except ValueError:
    pass
else:
    raise AssertionError('Hidden window accepted')
assert not any(k=='PIL' or k.startswith('PIL.') for k in sys.modules)
window.close()
"""
        with tempfile.TemporaryDirectory() as tmp:
            result = subprocess.run([sys.executable,"-c",worker,str(Path(tmp)/"native.png")],
                env={**os.environ,"QT_QPA_PLATFORM":"wayland"},
                capture_output=True,text=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)

    def test_xcomposite_cleanup_on_read_failure(self):
        import ctypes as c
        from types import SimpleNamespace
        from unittest.mock import Mock
        from videobatch_fast import screenshot_capture as capture
        x11, composite = Mock(), Mock()
        def version(_display, major, minor):
            c.cast(major, c.POINTER(c.c_int)).contents.value = 0
            c.cast(minor, c.POINTER(c.c_int)).contents.value = 4
            return 1
        composite.XCompositeQueryVersion.side_effect = version
        composite.XCompositeNameWindowPixmap.return_value = 23
        attributes = SimpleNamespace(visual=SimpleNamespace(contents=object()))
        with patch.object(capture, "_window_attributes", return_value=attributes), \
                patch.object(capture, "_await_tk_repaint"), \
                patch.object(capture, "_pixmap_image", side_effect=RuntimeError("read failed")):
            with self.assertRaisesRegex(RuntimeError, "read failed"):
                capture._capture_composite(x11, composite, 1, 2, 320, 180, Path("unused"), [])
        x11.XFreePixmap.assert_called_once_with(1, 23)
        composite.XCompositeUnredirectWindow.assert_called_once_with(1, 2, 0)

    def test_xcomposite_rejects_bad_pixel_format_and_destroys_image(self):
        import ctypes as c
        from types import SimpleNamespace
        from unittest.mock import Mock
        from videobatch_fast import screenshot_capture as capture
        native = c.pointer(capture._XImage())
        x11 = Mock()
        x11.XGetImage.return_value = native
        visual = SimpleNamespace(red_mask=0xff0000, green_mask=0xff00, blue_mask=0xff)
        with self.assertRaisesRegex(RuntimeError, "Pixelformat"):
            capture._pixmap_image(x11, 1, 2, 320, 180, visual)
        x11.XDestroyImage.assert_called_once_with(native)

    def test_screenshot_real_tk_xwayland(self):
        import os
        import subprocess
        import sys
        if not os.environ.get("DISPLAY"):
            self.skipTest("X11/XWayland display required")
        worker = """
import importlib.abc,sys,time
from pathlib import Path
class Block(importlib.abc.MetaPathFinder):
    def find_spec(self,fullname,path=None,target=None):
        if fullname == 'PIL' or fullname.startswith('PIL.'):
            raise ImportError('Pillow blocked')
sys.meta_path.insert(0,Block())
import tkinter as tk
from PySide6.QtGui import QImage
from videobatch_fast.screenshot_capture import capture_tk_window
root=tk.Tk()
try:
    root.geometry('320x180+10+10')
    photo = tk.PhotoImage(width=320,height=180)
    photo.put('#ff0000',to=(0,0,160,180))
    photo.put('#0000ff',to=(160,0,320,180))
    label = tk.Label(root,image=photo,borderwidth=0,highlightthickness=0)
    label.pack(fill='both',expand=True)
    root.update()
    time.sleep(.2)
    root.update()
    target=Path(sys.argv[1])
    capture_tk_window(root,target)
    image=QImage(str(target))
    assert (image.width(),image.height())==(root.winfo_width(),root.winfo_height())
    assert image.pixelColor(80,90).red()>240
    assert image.pixelColor(240,90).blue()>240
    photo.put('#00ff00',to=(0,0,160,180))
    root.update()
    capture_tk_window(root,target)
    image=QImage(str(target))
    assert image.pixelColor(80,90).green()>240
    assert image.pixelColor(240,90).blue()>240
    original=target.read_bytes()
    root.withdraw()
    root.update()
    try:
        capture_tk_window(root,target)
    except ValueError:
        pass
    else:
        raise AssertionError('Hidden Tk window accepted')
    assert target.read_bytes()==original
    assert not any(k=='PIL' or k.startswith('PIL.') for k in sys.modules)
finally:
    root.destroy()
"""
        with tempfile.TemporaryDirectory() as tmp:
            result = subprocess.run([sys.executable,"-c",worker,str(Path(tmp)/"legacy.png")],
                capture_output=True,text=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
