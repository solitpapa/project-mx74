"""MacOS offline smoke check of the actual native browser, not the Qobuz service."""
import sys
import time
from pathlib import Path
from PySide6.QtCore import QEventLoop, QTimer, QUrl, QObject
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine, QQmlEngine, QQmlExpression
from PySide6.QtWebView import QtWebView

assert sys.platform == "darwin"
QtWebView.initialize()
app = QGuiApplication([])
app.setOrganizationName("WavesSmokeTest")
app.setApplicationName("QobuzWebLibrary")
engine = QQmlApplicationEngine()
warnings = []
engine.warnings.connect(lambda ws: warnings.extend(w.toString() for w in ws))
source = Path(sys.argv[1]).resolve()
engine.load(QUrl.fromLocalFile(str(source)))
assert engine.rootObjects(), warnings
window = engine.rootObjects()[0]
view = window.findChild(QObject, "qobuzNativeWebView")
assert view is not None
assert not window.property("openedBefore")
assert view.property("url").toString() in ("", "about:blank")
window.show()

def settle():
    loop = QEventLoop()
    QTimer.singleShot(100, loop.quit)
    loop.exec()

def evaluate(code):
    exp = QQmlExpression(QQmlEngine.contextForObject(window), window, code)
    exp.evaluate()
    assert not exp.hasError(), exp.error().toString()

# Only synthetic HTML, no network or private account data.
evaluate('web.loadHtml("<html><head><title>Waves offline browser probe</title></head><body>Offline test</body></html>", "about:blank")')
deadline = time.monotonic() + 20
while view.property("title") != "Waves offline browser probe" and time.monotonic() < deadline:
    settle()
assert view.property("title") == "Waves offline browser probe", warnings
assert not warnings, warnings
window.close()
settle()
print("PASS: actual Qt native browser renders synthetic local HTML; no Qobuz requests or sign-in.")
