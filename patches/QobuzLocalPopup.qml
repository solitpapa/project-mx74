import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Dialogs

Popup {
    id: workspace
    objectName: "qobuzLocalWorkspace"
    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(640, parent ? parent.width - 40 : 640)
    modal: true
    closePolicy: Popup.NoAutoClose
    padding: 18
    property var controller: waves.qobuzLocal
    property var selected: []
    property int done: 0
    property int total: 0
    property string current: ""
    property string lastResult: ""
    FileDialog {
        id: picker
        title: "Select purchased or otherwise authorized FLAC files"
        fileMode: FileDialog.OpenFiles
        nameFilters: ["FLAC audio (*.flac *.FLAC)"]
        onAccepted: {
            workspace.selected = selectedFiles
            workspace.done = 0
            workspace.total = selectedFiles.length
            workspace.current = ""
            workspace.lastResult = ""
            permitted.checked = false
        }
    }
    Connections {
        target: workspace.controller
        function onProgress(count, size, name, status) {
            workspace.done = count
            workspace.total = size
            workspace.current = name
            workspace.lastResult = status
        }
    }
    contentItem: ColumnLayout {
        spacing: 10
        Label {
            text: "Qobuz — local FLAC library"
            font.bold: true
            font.pixelSize: 20
        }
        Label {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            textFormat: Text.PlainText
            text: "Import authorized local FLAC files without changing audio, tags or lyrics. Online account and playlist synchronization are not available in this build."
        }
        RowLayout {
            Button {
                text: "Open official Qobuz"
                onClicked: Qt.openUrlExternally("https://play.qobuz.com/")
            }
            Button {
                objectName: "qobuzSelectFiles"
                text: "Select FLAC files"
                enabled: !workspace.controller.busy
                onClicked: picker.open()
            }
            Label { text: workspace.selected.length + " selected" }
        }
        TextField {
            id: playlist
            objectName: "qobuzPlaylistName"
            Layout.fillWidth: true
            placeholderText: "Destination playlist folder name"
            enabled: !workspace.controller.busy
        }
        CheckBox {
            id: permitted
            objectName: "qobuzAuthorizedFiles"
            text: "I am authorized to export these files."
            enabled: !workspace.controller.busy
        }
        RowLayout {
            Button {
                objectName: "qobuzImportMissing"
                text: "Import missing"
                enabled: !workspace.controller.busy && permitted.checked && workspace.selected.length > 0 && playlist.text.trim() !== ""
                onClicked: {
                    workspace.done = 0
                    workspace.controller.startImport(workspace.selected, playlist.text, false)
                }
            }
            Button {
                text: "Re-verify / import"
                enabled: !workspace.controller.busy && permitted.checked && workspace.selected.length > 0 && playlist.text.trim() !== ""
                onClicked: {
                    workspace.done = 0
                    workspace.controller.startImport(workspace.selected, playlist.text, true)
                }
            }
            Button {
                text: "Cancel"
                enabled: workspace.controller.busy
                onClicked: workspace.controller.cancel()
            }
        }
        ProgressBar {
            Layout.fillWidth: true
            from: 0
            to: Math.max(1, workspace.total)
            value: workspace.done
        }
        Label {
            Layout.fillWidth: true
            elide: Text.ElideRight
            textFormat: Text.PlainText
            text: workspace.current ? workspace.current + " — " + workspace.lastResult : ""
        }
        Label {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            textFormat: Text.PlainText
            text: workspace.controller.status
        }
        Button {
            Layout.alignment: Qt.AlignRight
            text: "Close"
            enabled: !workspace.controller.busy
            onClicked: workspace.close()
        }
    }
}
