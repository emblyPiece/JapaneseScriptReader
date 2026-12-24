// 번역 오버레이 창. 화면 전체를 덮는 투명한 창 안에서 글 상자만 보임 (클릭은 게임으로 통과).
// 일반 창 대신 layer-shell의 최상위 레이어를 써서 전체 화면 게임보다 위에 표시됨
import QtQuick
import org.kde.layershell as LayerShell

Window {
    id: root

    property bool moving: false   // 위치 옮기기: 이때만 마우스를 받음
    property var content: ({ text: "", stale: false, status: "", error: false, original: "" })
    property var options: ({})
    property real posX: options.x ?? 0.5    // 상자 가운데의 가로 위치 (화면 너비 대비 비율)
    property real posY: options.y ?? 0.92   // 상자 아래쪽의 세로 위치 (글이 길어지면 위로 늘어남)
    readonly property int fontSize: options.fontSize ?? 28
    signal finished(real x, real y)

    visible: false  // 파이썬에서 화면을 정한 뒤 띄움
    width: Screen.width
    height: Screen.height
    color: moving ? "#66000000" : "transparent"
    flags: moving ? Qt.FramelessWindowHint : (Qt.FramelessWindowHint | Qt.WindowTransparentForInput)

    LayerShell.Window.scope: "script-reader-overlay"
    LayerShell.Window.layer: LayerShell.Window.LayerOverlay
    LayerShell.Window.anchors: LayerShell.Window.AnchorTop | LayerShell.Window.AnchorBottom
                               | LayerShell.Window.AnchorLeft | LayerShell.Window.AnchorRight
    LayerShell.Window.exclusionZone: -1
    LayerShell.Window.activateOnShow: moving
    LayerShell.Window.keyboardInteractivity: moving ? LayerShell.Window.KeyboardInteractivityExclusive
                                                    : LayerShell.Window.KeyboardInteractivityNone

    function finish() { if (moving) finished(posX, posY) }

    Item {
        focus: true
        Keys.onEscapePressed: root.finish()
        Keys.onReturnPressed: root.finish()
    }
    // 옮기는 동안은 화면 전체가 마우스를 막으므로, 그냥 두더라도 저절로 끝나게 함
    Timer { interval: 60000; running: root.moving; onTriggered: root.finish() }
    MouseArea { anchors.fill: parent; enabled: root.moving; onClicked: root.finish() }

    Rectangle {
        id: box
        readonly property real maxTextWidth: root.width * (root.options.width ?? 60) / 100 - 32
        visible: root.moving || !!(root.content.text || root.content.status || root.content.original)
        width: lines.width + 32
        height: lines.height + 20
        x: Math.max(0, Math.min(root.width - width, root.posX * root.width - width / 2))
        y: Math.max(0, Math.min(root.height - height, root.posY * root.height - height))
        radius: 10
        color: Qt.rgba(0.07, 0.07, 0.08, (root.options.opacity ?? 70) / 100)
        border.width: root.moving ? 2 : 0
        border.color: "#7aa7f0"

        Column {
            id: lines
            anchors.centerIn: parent
            spacing: 4

            component Line: Text {
                width: Math.min(implicitWidth, box.maxTextWidth)
                anchors.horizontalCenter: parent.horizontalCenter
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.Wrap
                textFormat: Text.PlainText
                style: Text.Outline
                styleColor: "#c0000000"
                visible: text !== ""
            }
            Line {
                text: root.content.original
                color: "#d5d2ca"
                font.family: "Noto Sans CJK JP"
                font.pixelSize: Math.round(root.fontSize * 0.7)
            }
            Line {
                text: root.content.text || (root.moving ? "번역문이 여기에 표시됩니다" : "")
                color: root.options.color ?? "#ffffff"
                opacity: root.content.stale ? 0.5 : 1
                font.pixelSize: root.fontSize
            }
            Line {
                text: root.moving ? "드래그해서 옮기세요. 바깥을 클릭하거나 Esc를 누르면 저장됩니다." : root.content.status
                color: !root.moving && root.content.error ? "#f2867d" : "#b8b5ad"
                font.pixelSize: Math.max(12, Math.round(root.fontSize * 0.5))
            }
        }

        MouseArea {
            anchors.fill: parent
            enabled: root.moving
            cursorShape: Qt.SizeAllCursor
            property point grab
            onPressed: (mouse) => grab = Qt.point(mouse.x, mouse.y)
            onPositionChanged: (mouse) => {
                const p = mapToItem(null, mouse.x, mouse.y)
                const left = Math.max(0, Math.min(root.width - box.width, p.x - grab.x))
                const top = Math.max(0, Math.min(root.height - box.height, p.y - grab.y))
                root.posX = (left + box.width / 2) / root.width
                root.posY = (top + box.height) / root.height
            }
        }
    }
}
