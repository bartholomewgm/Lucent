// Anime4K (c) 2019-2021 bloc97, MIT License — ui/shaders/anime4k/LICENSE.
// Создано tools/anime4k/generate.py — не править руками.
// Нейросеть Anime4K в два этапа, как «Mode A» в mpv: восстановление линий (Restore CNN M)
// и увеличение ×2 (Upscale CNN x2 M). Вход — видимая часть картинки в размере видео,
// выход — текстуры restored (размер видео) и upscaled (вдвое больше).
import QtQuick

Item {
    id: root
    property bool active: false          // восстановление
    property bool upscale: false         // и увеличение (только вместе с active)
    property variant source              // снимок всего VideoOutput (fullPicture)
    property vector4d picture: Qt.vector4d(0, 0, 1, 1)   // картинка в uv снимка
    property size inputSize: Qt.size(1, 1)                 // размер видео в пикселях
    readonly property size texel: Qt.size(1 / Math.max(1, inputSize.width), 1 / Math.max(1, inputSize.height))
    readonly property variant restored: restore7Tex
    readonly property variant upscaled: upscale8Tex

    ShaderEffect {
        id: mainPass
        width: Math.max(1, root.inputSize.width)
        height: Math.max(1, root.inputSize.height)
        visible: root.active
        blending: false
        property variant s_source: root.source
        property vector4d picture: root.picture
        fragmentShader: "shaders/anime4k/main.frag.qsb"
    }
    ShaderEffectSource {
        id: mainTex
        sourceItem: mainPass
        hideSource: true
        live: root.active
        textureSize: root.inputSize
        format: ShaderEffectSource.RGBA16F
        visible: false
    }

    // Anime4K-v4.0-Restore-CNN-(M)-Conv-4x3x3x3
    ShaderEffect {
        id: restore0
        width: Math.max(1, root.inputSize.width)
        height: Math.max(1, root.inputSize.height)
        visible: root.active
        blending: false
        property size pt: root.texel
        property variant s_MAIN: mainTex
        fragmentShader: "shaders/anime4k/restore0.frag.qsb"
    }
    ShaderEffectSource {
        id: restore0Tex
        sourceItem: restore0
        hideSource: true
        live: root.active
        textureSize: root.inputSize
        format: ShaderEffectSource.RGBA16F
        visible: false
    }
    // Anime4K-v4.0-Restore-CNN-(M)-Conv-4x3x3x8
    ShaderEffect {
        id: restore1
        width: Math.max(1, root.inputSize.width)
        height: Math.max(1, root.inputSize.height)
        visible: root.active
        blending: false
        property size pt: root.texel
        property variant s_conv2d_tf: restore0Tex
        fragmentShader: "shaders/anime4k/restore1.frag.qsb"
    }
    ShaderEffectSource {
        id: restore1Tex
        sourceItem: restore1
        hideSource: true
        live: root.active
        textureSize: root.inputSize
        format: ShaderEffectSource.RGBA16F
        visible: false
    }
    // Anime4K-v4.0-Restore-CNN-(M)-Conv-4x3x3x8
    ShaderEffect {
        id: restore2
        width: Math.max(1, root.inputSize.width)
        height: Math.max(1, root.inputSize.height)
        visible: root.active
        blending: false
        property size pt: root.texel
        property variant s_conv2d_1_tf: restore1Tex
        fragmentShader: "shaders/anime4k/restore2.frag.qsb"
    }
    ShaderEffectSource {
        id: restore2Tex
        sourceItem: restore2
        hideSource: true
        live: root.active
        textureSize: root.inputSize
        format: ShaderEffectSource.RGBA16F
        visible: false
    }
    // Anime4K-v4.0-Restore-CNN-(M)-Conv-4x3x3x8
    ShaderEffect {
        id: restore3
        width: Math.max(1, root.inputSize.width)
        height: Math.max(1, root.inputSize.height)
        visible: root.active
        blending: false
        property size pt: root.texel
        property variant s_conv2d_2_tf: restore2Tex
        fragmentShader: "shaders/anime4k/restore3.frag.qsb"
    }
    ShaderEffectSource {
        id: restore3Tex
        sourceItem: restore3
        hideSource: true
        live: root.active
        textureSize: root.inputSize
        format: ShaderEffectSource.RGBA16F
        visible: false
    }
    // Anime4K-v4.0-Restore-CNN-(M)-Conv-4x3x3x8
    ShaderEffect {
        id: restore4
        width: Math.max(1, root.inputSize.width)
        height: Math.max(1, root.inputSize.height)
        visible: root.active
        blending: false
        property size pt: root.texel
        property variant s_conv2d_3_tf: restore3Tex
        fragmentShader: "shaders/anime4k/restore4.frag.qsb"
    }
    ShaderEffectSource {
        id: restore4Tex
        sourceItem: restore4
        hideSource: true
        live: root.active
        textureSize: root.inputSize
        format: ShaderEffectSource.RGBA16F
        visible: false
    }
    // Anime4K-v4.0-Restore-CNN-(M)-Conv-4x3x3x8
    ShaderEffect {
        id: restore5
        width: Math.max(1, root.inputSize.width)
        height: Math.max(1, root.inputSize.height)
        visible: root.active
        blending: false
        property size pt: root.texel
        property variant s_conv2d_4_tf: restore4Tex
        fragmentShader: "shaders/anime4k/restore5.frag.qsb"
    }
    ShaderEffectSource {
        id: restore5Tex
        sourceItem: restore5
        hideSource: true
        live: root.active
        textureSize: root.inputSize
        format: ShaderEffectSource.RGBA16F
        visible: false
    }
    // Anime4K-v4.0-Restore-CNN-(M)-Conv-4x3x3x8
    ShaderEffect {
        id: restore6
        width: Math.max(1, root.inputSize.width)
        height: Math.max(1, root.inputSize.height)
        visible: root.active
        blending: false
        property size pt: root.texel
        property variant s_conv2d_5_tf: restore5Tex
        fragmentShader: "shaders/anime4k/restore6.frag.qsb"
    }
    ShaderEffectSource {
        id: restore6Tex
        sourceItem: restore6
        hideSource: true
        live: root.active
        textureSize: root.inputSize
        format: ShaderEffectSource.RGBA16F
        visible: false
    }
    // Anime4K-v4.0-Restore-CNN-(M)-Conv-3x1x1x56
    ShaderEffect {
        id: restore7
        width: Math.max(1, root.inputSize.width)
        height: Math.max(1, root.inputSize.height)
        visible: root.active
        blending: false
        property size pt: root.texel
        property variant s_MAIN: mainTex
        property variant s_conv2d_tf: restore0Tex
        property variant s_conv2d_1_tf: restore1Tex
        property variant s_conv2d_2_tf: restore2Tex
        property variant s_conv2d_3_tf: restore3Tex
        property variant s_conv2d_4_tf: restore4Tex
        property variant s_conv2d_5_tf: restore5Tex
        property variant s_conv2d_6_tf: restore6Tex
        fragmentShader: "shaders/anime4k/restore7.frag.qsb"
    }
    ShaderEffectSource {
        id: restore7Tex
        sourceItem: restore7
        hideSource: true
        live: root.active
        textureSize: root.inputSize
        format: ShaderEffectSource.RGBA16F
        visible: false
    }
    // Anime4K-v3.2-Upscale-CNN-x2-(M)-Conv-4x3x3x3
    ShaderEffect {
        id: upscale0
        width: Math.max(1, root.inputSize.width)
        height: Math.max(1, root.inputSize.height)
        visible: root.upscale
        blending: false
        property size pt: root.texel
        property variant s_MAIN: restore7Tex
        fragmentShader: "shaders/anime4k/upscale0.frag.qsb"
    }
    ShaderEffectSource {
        id: upscale0Tex
        sourceItem: upscale0
        hideSource: true
        live: root.upscale
        textureSize: root.inputSize
        format: ShaderEffectSource.RGBA16F
        visible: false
    }
    // Anime4K-v3.2-Upscale-CNN-x2-(M)-Conv-4x3x3x8
    ShaderEffect {
        id: upscale1
        width: Math.max(1, root.inputSize.width)
        height: Math.max(1, root.inputSize.height)
        visible: root.upscale
        blending: false
        property size pt: root.texel
        property variant s_conv2d_tf: upscale0Tex
        fragmentShader: "shaders/anime4k/upscale1.frag.qsb"
    }
    ShaderEffectSource {
        id: upscale1Tex
        sourceItem: upscale1
        hideSource: true
        live: root.upscale
        textureSize: root.inputSize
        format: ShaderEffectSource.RGBA16F
        visible: false
    }
    // Anime4K-v3.2-Upscale-CNN-x2-(M)-Conv-4x3x3x8
    ShaderEffect {
        id: upscale2
        width: Math.max(1, root.inputSize.width)
        height: Math.max(1, root.inputSize.height)
        visible: root.upscale
        blending: false
        property size pt: root.texel
        property variant s_conv2d_1_tf: upscale1Tex
        fragmentShader: "shaders/anime4k/upscale2.frag.qsb"
    }
    ShaderEffectSource {
        id: upscale2Tex
        sourceItem: upscale2
        hideSource: true
        live: root.upscale
        textureSize: root.inputSize
        format: ShaderEffectSource.RGBA16F
        visible: false
    }
    // Anime4K-v3.2-Upscale-CNN-x2-(M)-Conv-4x3x3x8
    ShaderEffect {
        id: upscale3
        width: Math.max(1, root.inputSize.width)
        height: Math.max(1, root.inputSize.height)
        visible: root.upscale
        blending: false
        property size pt: root.texel
        property variant s_conv2d_2_tf: upscale2Tex
        fragmentShader: "shaders/anime4k/upscale3.frag.qsb"
    }
    ShaderEffectSource {
        id: upscale3Tex
        sourceItem: upscale3
        hideSource: true
        live: root.upscale
        textureSize: root.inputSize
        format: ShaderEffectSource.RGBA16F
        visible: false
    }
    // Anime4K-v3.2-Upscale-CNN-x2-(M)-Conv-4x3x3x8
    ShaderEffect {
        id: upscale4
        width: Math.max(1, root.inputSize.width)
        height: Math.max(1, root.inputSize.height)
        visible: root.upscale
        blending: false
        property size pt: root.texel
        property variant s_conv2d_3_tf: upscale3Tex
        fragmentShader: "shaders/anime4k/upscale4.frag.qsb"
    }
    ShaderEffectSource {
        id: upscale4Tex
        sourceItem: upscale4
        hideSource: true
        live: root.upscale
        textureSize: root.inputSize
        format: ShaderEffectSource.RGBA16F
        visible: false
    }
    // Anime4K-v3.2-Upscale-CNN-x2-(M)-Conv-4x3x3x8
    ShaderEffect {
        id: upscale5
        width: Math.max(1, root.inputSize.width)
        height: Math.max(1, root.inputSize.height)
        visible: root.upscale
        blending: false
        property size pt: root.texel
        property variant s_conv2d_4_tf: upscale4Tex
        fragmentShader: "shaders/anime4k/upscale5.frag.qsb"
    }
    ShaderEffectSource {
        id: upscale5Tex
        sourceItem: upscale5
        hideSource: true
        live: root.upscale
        textureSize: root.inputSize
        format: ShaderEffectSource.RGBA16F
        visible: false
    }
    // Anime4K-v3.2-Upscale-CNN-x2-(M)-Conv-4x3x3x8
    ShaderEffect {
        id: upscale6
        width: Math.max(1, root.inputSize.width)
        height: Math.max(1, root.inputSize.height)
        visible: root.upscale
        blending: false
        property size pt: root.texel
        property variant s_conv2d_5_tf: upscale5Tex
        fragmentShader: "shaders/anime4k/upscale6.frag.qsb"
    }
    ShaderEffectSource {
        id: upscale6Tex
        sourceItem: upscale6
        hideSource: true
        live: root.upscale
        textureSize: root.inputSize
        format: ShaderEffectSource.RGBA16F
        visible: false
    }
    // Anime4K-v3.2-Upscale-CNN-x2-(M)-Conv-4x1x1x56
    ShaderEffect {
        id: upscale7
        width: Math.max(1, root.inputSize.width)
        height: Math.max(1, root.inputSize.height)
        visible: root.upscale
        blending: false
        property size pt: root.texel
        property variant s_conv2d_tf: upscale0Tex
        property variant s_conv2d_1_tf: upscale1Tex
        property variant s_conv2d_2_tf: upscale2Tex
        property variant s_conv2d_3_tf: upscale3Tex
        property variant s_conv2d_4_tf: upscale4Tex
        property variant s_conv2d_5_tf: upscale5Tex
        property variant s_conv2d_6_tf: upscale6Tex
        fragmentShader: "shaders/anime4k/upscale7.frag.qsb"
    }
    ShaderEffectSource {
        id: upscale7Tex
        sourceItem: upscale7
        hideSource: true
        live: root.upscale
        textureSize: root.inputSize
        format: ShaderEffectSource.RGBA16F
        visible: false
    }
    // Anime4K-v3.2-Upscale-CNN-x2-(M)-Depth-to-Space
    ShaderEffect {
        id: upscale8
        width: Math.max(1, Qt.size(root.inputSize.width * 2, root.inputSize.height * 2).width)
        height: Math.max(1, Qt.size(root.inputSize.width * 2, root.inputSize.height * 2).height)
        visible: root.upscale
        blending: false
        property size pt: root.texel
        property variant s_MAIN: restore7Tex
        property variant s_conv2d_last_tf: upscale7Tex
        fragmentShader: "shaders/anime4k/upscale8.frag.qsb"
    }
    ShaderEffectSource {
        id: upscale8Tex
        sourceItem: upscale8
        hideSource: true
        live: root.upscale
        textureSize: Qt.size(root.inputSize.width * 2, root.inputSize.height * 2)
        format: ShaderEffectSource.RGBA16F
        visible: false
    }
}
