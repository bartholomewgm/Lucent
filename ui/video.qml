// Видео со скруглёнными сглаженными углами и выбором формата картинки.
// Маска повторяет видимую картинку, а не всю область, — поэтому скругляются
// углы самого видео. В полях вокруг картинки виден фон окна.
import QtQuick
import QtQuick.Effects
import QtMultimedia

Item {
    id: root
    property real radius: 24
    property bool rounded: true
    // Отступ карточки «Следующая серия» и кнопки «Пропустить вступление» от низа картинки:
    // в окне — небольшой, на весь экран и в мини-плеере — над панелью управления
    property real bottomInset: rounded ? 20 : 200          // false — полный экран: без маски, напрямую
    property color placeholderColor: "#8c000000"  // подложка, пока видео нет (из темы)
    // auto — как снято; stretch — растянуть;
    // при forcedAspect > 0 картинка показывается в заданных пропорциях (16:9, 4:3…)
    property string mode: "auto"
    property real forcedAspect: 0
    // Пропорции самого видео — из Python (videoSizeChanged), а не из sourceRect:
    // при обрезке sourceRect меняется, и решение «обрезать или нет» зациклилось бы
    property real videoAspect: 0
    readonly property bool hasVideo: video.sourceRect.width > 0
    // Улучшение картинки: резкость (< 0 — выкл, 0…1 — сила) и дебандинг (полосы на градиентах).
    // Шейдер не загрузился — показываем видео как есть
    property real sharpness: -1
    property bool deband: false
    readonly property bool shaderReady: enhanced.status !== ShaderEffect.Error
    // Режим для аниме (Anime4K, ui/Anime4K.qml): нейросеть работает в размере самого видео.
    // Видео больше 1080p — не трогаем (слишком тяжело). Увеличение ×2 — только если
    // картинка на экране больше видео хотя бы в 1,2 раза, как в mpv
    property bool anime: false
    readonly property real dpr: Screen.devicePixelRatio
    readonly property real nativeScaleX: video.contentRect.width > 0 ? video.sourceRect.width / video.contentRect.width : 1
    readonly property real nativeScaleY: video.contentRect.height > 0 ? video.sourceRect.height / video.contentRect.height : 1
    readonly property size animeSize: Qt.size(Math.round(pictureInVideo.width * nativeScaleX),
                                              Math.round(pictureInVideo.height * nativeScaleY))
    readonly property bool animeActive: anime && shaderReady && hasVideo && animeSize.width > 0
                                        && animeSize.height > 0 && video.sourceRect.height <= 1088
    readonly property bool animeUpscale: animeActive && pictureInVideo.width * dpr > animeSize.width * 1.2
                                         && pictureInVideo.height * dpr > animeSize.height * 1.2
    // AMD FSR: увеличение видео меньше экрана (не вместе с Anime4K — тот увеличивает сам)
    property bool fsr: false
    readonly property bool fsrActive: fsr && !animeActive && shaderReady && hasVideo && animeSize.width > 0
                                      && video.sourceRect.height <= 2160
                                      && pictureInVideo.width * dpr > animeSize.width * 1.1
    // Цвет: яркость, контраст, насыщенность, гамма (−1…1, 0 — как есть)
    property vector4d grade: Qt.vector4d(0, 0, 0, 0)
    readonly property bool gradeOn: grade.x !== 0 || grade.y !== 0 || grade.z !== 0 || grade.w !== 0
    readonly property bool enhance: (sharpness >= 0 || deband || animeActive || fsrActive || gradeOn) && shaderReady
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

        // Полноразмерный снимок для скругления и улучшения; тогда само видео спрятано
        ShaderEffectSource {
            id: fullPicture
            anchors.fill: video
            sourceItem: video
            hideSource: root.rounded || root.enhance
            live: true
            visible: false
            // Для Anime4K — в размере самого видео (картинка пиксель в пиксель), иначе — экрана
            textureSize: root.animeActive || root.fsrActive ? Qt.size(Math.round(video.width * root.nativeScaleX),
                                                    Math.round(video.height * root.nativeScaleY))
                                          : Qt.size(0, 0)
        }

        // Видимая часть картинки в uv снимка — для Anime4K и чтения его результата
        readonly property vector4d pictureUv: video.width > 0 && video.height > 0
            ? Qt.vector4d(root.pictureInVideo.x / video.width, root.pictureInVideo.y / video.height,
                          root.pictureInVideo.width / video.width, root.pictureInVideo.height / video.height)
            : Qt.vector4d(0, 0, 1, 1)

        Anime4K {
            id: anime4k
            active: root.animeActive
            upscale: root.animeUpscale
            source: fullPicture
            picture: frame.pictureUv
            inputSize: root.animeSize
        }

        // Улучшение картинки (shaders/enhance.frag). В окне — всегда источник для скругления
        // через enhancedPicture (выключено — шейдер пропускает картинку как есть); на весь
        // экран — рисуется само вместо видео, только когда включено. Не переключать
        // layer.enabled и источник MultiEffect на ходу: выкл+вкл в одном такте (или выход из
        // полного экрана) оставляли маску с пустой текстурой — картинка пропадала
        ShaderEffect {
            id: enhanced
            objectName: "enhanced"
            anchors.fill: video
            visible: root.shaderReady && (root.rounded || root.enhance)
            property variant source: fullPicture
            property size texel: Qt.size(1 / Math.max(1, width * root.dpr), 1 / Math.max(1, height * root.dpr))
            // Картинка без полей, на полпикселя внутрь — чтобы не цеплять прозрачные поля
            property vector4d bounds: width > 0 && height > 0
                ? Qt.vector4d(root.pictureInVideo.x / width + texel.width / 2,
                              root.pictureInVideo.y / height + texel.height / 2,
                              (root.pictureInVideo.x + root.pictureInVideo.width) / width - texel.width / 2,
                              (root.pictureInVideo.y + root.pictureInVideo.height) / height - texel.height / 2)
                : Qt.vector4d(0, 0, 1, 1)
            property real sharpness: root.sharpness
            property real smoothing: root.deband ? 1 : 0
            property real anime: root.animeUpscale ? 2 : root.animeActive ? 1 : 0
            property vector4d picture: frame.pictureUv
            property real fsr: root.fsrActive ? 1 : 0
            property vector4d grade: root.grade
            property size sourceSize: Qt.size(Math.round(video.width * root.nativeScaleX),
                                              Math.round(video.height * root.nativeScaleY))
            property variant animeRestored: anime4k.restored
            property variant animeUpscaled: anime4k.upscaled
            fragmentShader: "shaders/enhance.frag.qsb"
        }

        // Снимок улучшенной картинки для скругления; в окне прячет сам эффект
        ShaderEffectSource {
            id: enhancedPicture
            anchors.fill: video
            sourceItem: enhanced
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
            source: root.shaderReady ? enhancedPicture : fullPicture
            visible: root.rounded
            maskEnabled: true
            maskSource: maskShape
            maskThresholdMin: 0.5
            maskSpreadAtMin: 1.0          // мягкий край маски — без «лесенки»
        }
    }

    // ----- Субтитры: внизу видимой картинки, размер — от её высоты -----

    // Субтитры ASS/SSA через libass (core/libass.py): готовая картинка размера видимой картинки
    property string assSource: ""
    Image {
        id: assLayer
        x: root.pictureRect.x
        y: root.pictureRect.y
        width: root.pictureRect.width
        height: root.pictureRect.height
        source: root.assSource
        visible: root.assSource !== "" && root.hasVideo
        cache: false
        smooth: true
        z: 2
    }

    property string subtitleText: ""      // стилизованный текст (курсив, цвет…)
    property real subtitleScale: 1.0      // размер: 0.5…2 от обычного
    property color subtitleColor: "white"
    property bool subtitleBold: false
    property real subtitleBackgroundOpacity: 0.7  // 0 — без подложки
    property bool subtitleOutline: false  // без подложки обводка есть всегда
    property real subtitlePosition: 0.06  // высота над нижним краем кадра (доля)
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
            color: Qt.rgba(0, 0, 0, root.subtitleBackgroundOpacity)
            visible: root.subtitleBackgroundOpacity > 0
        }

        Text {
            id: subtitleLabel
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            anchors.bottomMargin: Math.max(8, parent.height * root.subtitlePosition)
            width: Math.min(implicitWidth, parent.width * 0.9)
            wrapMode: Text.Wrap
            horizontalAlignment: Text.AlignHCenter
            textFormat: Text.StyledText
            text: root.subtitleText
            color: root.subtitleColor
            font.family: root.fontFamily
            font.pixelSize: root.subtitleSize
            font.weight: root.subtitleBold ? Font.Bold : Font.Medium
            // Без подложки — чёрная обводка, чтобы читалось на светлом кадре
            style: root.subtitleOutline || root.subtitleBackgroundOpacity <= 0 ? Text.Outline : Text.Normal
            styleColor: "black"
        }
    }

    // ----- «Следующая серия»: карточка с обратным отсчётом, как на Netflix -----

    property string nextTitle: ""          // пусто — карточки нет
    property real nextProgress: 0          // 0…1: сколько отсчёта прошло
    property string nextHeading: ""        // подписи — из Python (перевод)
    property string nextWatchText: ""
    property string nextCancelText: ""
    // Где карточка — Python не считает клик по ней кликом по видео (пауза)
    readonly property rect nextCardRect: nextCard.visible
        ? Qt.rect(nextCard.x, nextCard.y, nextCard.width, nextCard.height) : Qt.rect(0, 0, 0, 0)
    signal nextAccepted()
    signal nextCancelled()
    // В конце видео Qt убирает последний кадр — картинки нет; тогда карточка в углу всей области
    readonly property rect cardArea: root.pictureRect.width > 0 ? root.pictureRect : Qt.rect(0, 0, root.width, root.height)

    Rectangle {
        id: nextCard
        visible: root.nextTitle !== ""
        width: Math.min(340, root.cardArea.width - 32)
        height: nextColumn.implicitHeight + 32
        x: root.cardArea.x + root.cardArea.width - width - 20
        // В полном экране — выше: внизу появляется панель управления
        y: root.cardArea.y + root.cardArea.height - height - root.bottomInset
        radius: 16
        color: "#eb141418"
        border.color: "#33ffffff"
        border.width: 1

        Column {
            id: nextColumn
            anchors.fill: parent
            anchors.margins: 16
            spacing: 4

            Text {
                text: root.nextHeading
                color: "#b3ffffff"
                font.family: root.fontFamily
                font.pixelSize: 12
            }
            Text {
                width: parent.width
                text: root.nextTitle
                color: "white"
                elide: Text.ElideRight
                font.family: root.fontFamily
                font.pixelSize: 16
                font.weight: Font.DemiBold
            }
            Item { width: 1; height: 8 }
            Row {
                spacing: 8
                // «Смотреть сейчас»: светлая кнопка, отсчёт заполняет её слева направо
                Rectangle {
                    id: watchButton
                    width: watchLabel.implicitWidth + 32
                    height: 36
                    radius: 18
                    color: "#d9ffffff"
                    // Заполнение отсчёта — той же скруглённой формы, что кнопка;
                    // обрезается только справа (clip у прямоугольника углы не скругляет)
                    Item {
                        width: parent.width * root.nextProgress
                        height: parent.height
                        clip: true
                        Rectangle {
                            width: watchButton.width
                            height: watchButton.height
                            radius: watchButton.radius
                            color: "white"
                        }
                    }
                    Text {
                        id: watchLabel
                        anchors.centerIn: parent
                        text: root.nextWatchText
                        color: "#0a0c14"
                        font.family: root.fontFamily
                        font.pixelSize: 13
                        font.weight: Font.DemiBold
                    }
                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: root.nextAccepted()
                    }
                }
                Rectangle {
                    width: cancelLabel.implicitWidth + 32
                    height: 36
                    radius: 18
                    color: cancelArea.containsMouse ? "#33ffffff" : "#1fffffff"
                    Text {
                        id: cancelLabel
                        anchors.centerIn: parent
                        text: root.nextCancelText
                        color: "white"
                        font.family: root.fontFamily
                        font.pixelSize: 13
                    }
                    MouseArea {
                        id: cancelArea
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: root.nextCancelled()
                    }
                }
            }
        }
    }

    // ----- «Пропустить вступление»: пока идёт глава вступления -----

    property string skipText: ""           // пусто — кнопки нет
    readonly property rect skipRect: skipButton.visible
        ? Qt.rect(skipButton.x, skipButton.y, skipButton.width, skipButton.height) : Qt.rect(0, 0, 0, 0)
    signal skipRequested()

    Rectangle {
        id: skipButton
        visible: root.skipText !== "" && root.nextTitle === ""
        width: skipLabel.implicitWidth + 40
        height: 40
        radius: 20
        x: root.cardArea.x + root.cardArea.width - width - 20
        y: root.cardArea.y + root.cardArea.height - height - root.bottomInset
        color: skipArea.containsMouse ? "white" : "#e6ffffff"
        Text {
            id: skipLabel
            anchors.centerIn: parent
            text: root.skipText
            color: "#0a0c14"
            font.family: root.fontFamily
            font.pixelSize: 14
            font.weight: Font.DemiBold
        }
        MouseArea {
            id: skipArea
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: root.skipRequested()
        }
    }

    // ----- Загрузка: вращающаяся дуга, только если ждать дольше трети секунды -----

    property bool loading: false
    onLoadingChanged: {
        if (loading) {
            spinnerDelay.restart()
        } else {
            spinnerDelay.stop()
            spinner.opacity = 0
        }
    }

    Timer {
        id: spinnerDelay
        interval: 350          // быстрое открытие — без мелькания
        onTriggered: spinner.opacity = 1
    }

    Item {
        id: spinner
        width: 46
        height: 46
        x: root.cardArea.x + (root.cardArea.width - width) / 2
        y: root.cardArea.y + (root.cardArea.height - height) / 2
        opacity: 0
        visible: opacity > 0
        Behavior on opacity { NumberAnimation { duration: 200 } }

        Rectangle {  // мягкая тёмная подложка: дугу видно на любом кадре
            anchors.centerIn: parent
            width: 64
            height: 64
            radius: 32
            color: "#66000000"
        }
        Canvas {
            id: arc
            anchors.fill: parent
            onPaint: {
                var ctx = getContext("2d")
                ctx.reset()
                ctx.lineWidth = 4
                ctx.lineCap = "round"
                ctx.strokeStyle = "#33ffffff"
                ctx.beginPath()
                ctx.arc(width / 2, height / 2, width / 2 - 3, 0, 2 * Math.PI)
                ctx.stroke()
                ctx.strokeStyle = "white"
                ctx.beginPath()
                ctx.arc(width / 2, height / 2, width / 2 - 3, 0, Math.PI * 0.6)
                ctx.stroke()
            }
            RotationAnimator on rotation {
                from: 0
                to: 360
                duration: 900
                loops: Animation.Infinite
                running: spinner.visible
            }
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
