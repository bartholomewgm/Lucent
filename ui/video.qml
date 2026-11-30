// Видео со скруглёнными сглаженными углами и выбором формата картинки.
// Маска повторяет видимую картинку, а не всю область, — поэтому скругляются
// углы самого видео. В полях вокруг картинки виден фон окна.
import QtQuick
import QtQuick.Effects
import QtMultimedia

Item {
    id: root
    property real radius: 24
    property bool rounded: true          // false — полный экран: без маски, напрямую
    property color placeholderColor: "#8c000000"  // подложка, пока видео нет (из темы)
    // auto — как снято; stretch — растянуть;
    // при forcedAspect > 0 картинка показывается в заданных пропорциях (16:9, 4:3…)
    property string mode: "auto"
    property real forcedAspect: 0
    // Пропорции самого видео — из Python (videoSizeChanged), а не из sourceRect:
    // при обрезке sourceRect меняется, и решение «обрезать или нет» зациклилось бы
    property real videoAspect: 0
    readonly property bool hasVideo: video.sourceRect.width > 0
    // «Авто»: если пропорции области почти совпадают с видео (до 8%), чуть подрезаем
    // края вместо тонких полос; при большой разнице (4:3 на широком) оставляем поля
    readonly property real maxSmartCrop: 1.08
    readonly property bool smartFill: {
        if (mode !== "auto" || videoAspect <= 0 || frame.height <= 0)
            return false
        var areaAspect = frame.width / frame.height
        return Math.max(areaAspect / videoAspect, videoAspect / areaAspect) <= maxSmartCrop
    }
    // Видимая картинка внутри VideoOutput (его координаты)
    readonly property rect pictureInVideo: (mode === "auto" && !smartFill)
        ? video.contentRect
        : Qt.rect(0, 0, video.width, video.height)
    // Видимая картинка в координатах всей области — вокруг неё светится фон окна
    readonly property rect pictureRect: Qt.rect(frame.x + pictureInVideo.x, frame.y + pictureInVideo.y,
                                                pictureInVideo.width, pictureInVideo.height)

    // Подложка на месте будущей картинки, пока видео нет
    Rectangle {
        anchors.fill: parent
        radius: root.radius
        color: root.placeholderColor
        antialiasing: true
        visible: root.rounded && !root.hasVideo
    }

    // ----- Сама картинка -----

    // Область картинки: вся сцена или прямоугольник заданных пропорций по центру
    Item {
        id: frame
        objectName: "frame"
        anchors.centerIn: parent
        width: root.forcedAspect > 0 ? Math.min(root.width, root.height * root.forcedAspect) : root.width
        height: root.forcedAspect > 0 ? width / root.forcedAspect : root.height

        VideoOutput {
            id: video
            objectName: "video"
            anchors.fill: parent
            fillMode: root.mode !== "auto" ? VideoOutput.Stretch
                    : root.smartFill ? VideoOutput.PreserveAspectCrop
                    : VideoOutput.PreserveAspectFit
        }

        // Полноразмерный снимок для скругления; при скруглении прячет само видео
        ShaderEffectSource {
            id: fullPicture
            anchors.fill: video
            sourceItem: video
            hideSource: root.rounded
            live: true
            visible: false
        }

        Item {
            id: maskShape
            anchors.fill: video
            visible: false
            layer.enabled: true
            layer.smooth: true
            Rectangle {
                x: root.pictureInVideo.x
                y: root.pictureInVideo.y
                width: root.pictureInVideo.width
                height: root.pictureInVideo.height
                radius: root.radius
                antialiasing: true
            }
        }

        MultiEffect {
            id: picture
            anchors.fill: video
            source: fullPicture
            visible: root.rounded
            maskEnabled: true
            maskSource: maskShape
            maskThresholdMin: 0.5
            maskSpreadAtMin: 1.0          // мягкий край маски — без «лесенки»
        }
    }

    // ----- Субтитры: внизу видимой картинки, размер — от её высоты -----

    property string subtitleText: ""      // стилизованный текст (курсив, цвет…)
    property real subtitleScale: 1.0      // мелкий / средний / крупный
    property bool subtitleBackground: true
    property string fontFamily: "Inter"
    // Пусто, пока видео нет: субтитры не висят над подложкой
    readonly property real subtitleSize: Math.max(13, root.pictureRect.height * 0.048 * root.subtitleScale)

    Item {
        id: subtitleArea
        x: root.pictureRect.x
        y: root.pictureRect.y
        width: root.pictureRect.width
        height: root.pictureRect.height
        visible: root.subtitleText !== "" && root.hasVideo

        Rectangle {
            anchors.centerIn: subtitleLabel
            width: subtitleLabel.paintedWidth + root.subtitleSize * 0.9
            height: subtitleLabel.paintedHeight + root.subtitleSize * 0.35
            radius: root.subtitleSize * 0.3
            color: "#b3000000"
            visible: root.subtitleBackground
        }

        Text {
            id: subtitleLabel
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            anchors.bottomMargin: Math.max(8, parent.height * 0.06)
            width: Math.min(implicitWidth, parent.width * 0.9)
            wrapMode: Text.Wrap
            horizontalAlignment: Text.AlignHCenter
            textFormat: Text.StyledText
            text: root.subtitleText
            color: "white"
            font.family: root.fontFamily
            font.pixelSize: root.subtitleSize
            font.weight: Font.Medium
            // Без подложки — чёрная обводка, чтобы читалось на светлом кадре
            style: root.subtitleBackground ? Text.Normal : Text.Outline
            styleColor: "black"
        }
    }

    // ----- Короткие сообщения: «Субтитры: English», «Задержка: +50 мс» -----

    property string osdText: ""

    function showMessage(text) {
        root.osdText = text
        osd.opacity = 1
        osdTimer.restart()
    }

    Rectangle {
        id: osd
        x: root.pictureRect.x + Math.max(12, root.subtitleSize * 0.6)
        y: root.pictureRect.y + Math.max(12, root.subtitleSize * 0.6)
        width: osdLabel.paintedWidth + 28
        height: osdLabel.paintedHeight + 14
        radius: height / 2
        color: "#b3000000"
        opacity: 0
        visible: opacity > 0
        Behavior on opacity { NumberAnimation { duration: 220 } }

        Text {
            id: osdLabel
            anchors.centerIn: parent
            text: root.osdText
            color: "white"
            font.family: root.fontFamily
            font.pixelSize: Math.max(13, Math.min(22, root.subtitleSize * 0.7))
        }

        Timer {
            id: osdTimer
            interval: 1600
            onTriggered: osd.opacity = 0
        }
    }
}
