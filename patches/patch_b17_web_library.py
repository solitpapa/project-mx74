#!/usr/bin/env python3
"""Add a user-operated official Qobuz web view, not an API or downloader.

The native macOS WebKit view opens only on an explicit click. It does not read
cookies, inspect web content, inject scripts, or share account tokens with Waves.
"""
import ast
import sys
from pathlib import Path
root = Path(sys.argv[1])
def edit(path, old, new):
    p = root / path
    s = p.read_text(encoding="utf-8")
    assert s.count(old) == 1, (path, old[:100], s.count(old))
    s = s.replace(old, new, 1)
    if p.suffix == ".py":
        ast.parse(s, filename=str(p))
    p.write_text(s, encoding="utf-8")
# Lazy initialization happens only in the actual app, not all existing offline
# test harnesses that construct their own application objects.
edit("waves/waves_ui/app.py", "    existing = QGuiApplication.instance()\n    app = existing if existing is not None else _WavesApp(sys.argv)",
     """    existing = QGuiApplication.instance()
    if existing is None and sys.platform == "darwin":
        from PySide6.QtWebView import QtWebView
        QtWebView.initialize()
    app = existing if existing is not None else _WavesApp(sys.argv)""")
edit("waves.py", "# nuitka-project: --include-qt-plugins=qml,multimedia", "# nuitka-project: --include-qt-plugins=qml,multimedia,webview")
edit("waves.py", "# nuitka-project: --noinclude-dlls=*QtWebView*\n", "# QtWebView is retained for the native macOS Qobuz browser.\n")
edit("tools/trim_qt_bundle.sh", "QtSensors QtWebView QtRemoteObjects", "QtSensors QtRemoteObjects")
edit("tools/trim_qt_bundle.sh", "SpatialAudio Pdf Sensors Sql Test WebSockets WebChannel WebView", "SpatialAudio Pdf Sensors Sql Test WebSockets WebChannel")
browser = root / "waves/waves_ui/qml/QobuzWebLibrary.qml"
assert not browser.exists()
browser.write_text('''import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtWebView

Window {
    id: libraryWindow
    objectName: "qobuzWebLibrary"
    title: "Waves — Qobuz web library (preview)"
    width: 1100
    height: 760
    minimumWidth: 640
    minimumHeight: 450
    visible: false
    color: "#171717"
    property bool openedBefore: false

    // No implicit requests at application startup or on QML creation.
    function showLibrary() {
        libraryWindow.show()
        libraryWindow.raise()
        libraryWindow.requestActivate()
        if (!libraryWindow.openedBefore) {
            libraryWindow.openedBefore = true
            web.url = "https://play.qobuz.com/"
        }
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0
        RowLayout {
            Layout.fillWidth: true
            Layout.margins: 8
            Button { text: "Back"; enabled: web.canGoBack; onClicked: web.goBack() }
            Button { text: "Forward"; enabled: web.canGoForward; onClicked: web.goForward() }
            Button { text: "Home"; onClicked: web.url = "https://play.qobuz.com/" }
            Button { text: "Reload"; onClicked: web.reload() }
            Label {
                Layout.fillWidth: true
                elide: Text.ElideRight
                textFormat: Text.PlainText
                text: "Official Qobuz webplayer — sign in on the website; use its Library tab."
            }
            Button { text: "Close"; onClicked: libraryWindow.close() }
        }
        ProgressBar {
            Layout.fillWidth: true
            from: 0; to: 100; value: web.loadProgress
            visible: web.loading
        }
        WebView {
            id: web
            objectName: "qobuzNativeWebView"
            Layout.fillWidth: true
            Layout.fillHeight: true
            // No custom user agent, JS injection, token/cookie extraction,
            // downloader bridge, or navigation to a local streaming proxy.
        }
    }
}
''', encoding="utf-8")
edit("waves/waves_ui/qml/Main.qml", "    id: root\n", """    id: root
    Loader {
        id: qobuzWebLibraryLoader
        objectName: "qobuzWebLibraryLoader"
        active: false
        source: "QobuzWebLibrary.qml"
        onLoaded: item.showLibrary()
    }
    function openQobuzWebLibrary() {
        if (qobuzWebLibraryLoader.item)
            qobuzWebLibraryLoader.item.showLibrary()
        else
            qobuzWebLibraryLoader.active = true
    }
""")
edit("waves/waves_ui/qml/Main.qml", '''                    text: "Open official Qobuz website"
                    onClicked: Qt.openUrlExternally("https://play.qobuz.com/")''',
     '''                    objectName: "qobuzBrowseLibrary"
                    text: "Browse Qobuz library"
                    onClicked: root.openQobuzWebLibrary()''')
print("B17 native WebKit official library window; no provider API, scripts or download integration")
