"""
Режим для аниме: шейдеры Anime4K (MIT, github.com/bloc97/Anime4K) из формата mpv —
в шейдеры Qt Quick и компонент ui/Anime4K.qml.

  python tools/anime4k/generate.py <путь к qsb.exe>

qsb — той же версии Qt, что у PyQt6 (см. CLAUDE.md). Результат: ui/shaders/anime4k/*.qsb
и ui/Anime4K.qml — их и кладём в git; этот скрипт и исходники .glsl — чтобы пересобрать.

Как устроено. В mpv каждый проход (//!DESC) — отдельный шейдер: читает текстуры из
//!BIND, пишет в //!SAVE. Здесь проход — ShaderEffect, а его результат — ShaderEffectSource
с плавающей точкой (у нейросети бывают отрицательные значения). Макросы mpv (X_tex,
X_texOff, X_pos, X_pt, X_size) превращаются в обычные texture(). Все текстуры одной
стадии одного размера (размер видео), кроме последнего прохода увеличения — он вдвое больше.
"""

import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = ROOT / "ui" / "shaders" / "anime4k"
QML = ROOT / "ui" / "Anime4K.qml"

STAGES = [
    # (префикс, файл, что такое MAIN на входе)
    ("restore", "Anime4K_Restore_CNN_M.glsl"),
    ("upscale", "Anime4K_Upscale_CNN_x2_M.glsl"),
]

LICENSE_HEADER = """// Anime4K (c) 2019-2021 bloc97, MIT License — ui/shaders/anime4k/LICENSE.
// Создано tools/anime4k/generate.py из {source}, проход «{desc}»."""

def parse(path: Path):
    passes = []
    current = None
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("//!DESC"):
            current = {"desc": line[8:].strip(), "binds": [], "body": []}
            passes.append(current)
        elif current is None:
            continue
        elif line.startswith("//!"):
            key, _, value = line[3:].partition(" ")
            if key == "BIND":
                current["binds"].append(value.strip())
            elif key in ("SAVE", "WIDTH", "HEIGHT", "WHEN", "HOOK", "COMPONENTS"):
                current[key.lower()] = value.strip()
        else:
            current["body"].append(line)
    return passes

def fragment(source: str, p: dict) -> str:
    samplers = "\n".join(f"layout(binding = {i + 1}) uniform sampler2D s_{name};"
                         for i, name in enumerate(p["binds"]))
    macros = []
    for name in p["binds"] + ["HOOKED"]:
        sampler = "s_MAIN" if name == "HOOKED" else f"s_{name}"
        if name == "HOOKED" and "MAIN" not in p["binds"]:
            continue
        macros += [
            f"#define {name}_pos qt_TexCoord0",
            f"#define {name}_pt pt",
            f"#define {name}_size (1.0 / pt)",
            f"#define {name}_tex(p) texture({sampler}, p)",
            f"#define {name}_texOff(o) texture({sampler}, qt_TexCoord0 + (o) * pt)",
        ]
    body = "\n".join(p["body"]).strip()
    return f"""{LICENSE_HEADER.format(source=source, desc=p["desc"])}
#version 440

layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;

layout(std140, binding = 0) uniform buf {{
    mat4 qt_Matrix;
    float qt_Opacity;
    vec2 pt;          // размер пикселя входных текстур (размер видео)
}};
{samplers}

{chr(10).join(macros)}

{body}

void main()
{{
    fragColor = hook();
}}
"""

# Первый проход: видимая часть картинки из fullPicture — в текстуру размера видео
MAIN_COPY = """// Anime4K в Lucent: вход сети — видимая часть картинки в размере самого видео.
// Создано tools/anime4k/generate.py.
#version 440

layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;

layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec4 picture;     // картинка в uv снимка: x, y, ширина, высота
};
layout(binding = 1) uniform sampler2D s_source;

void main()
{
    vec4 c = texture(s_source, picture.xy + qt_TexCoord0 * picture.zw);
    fragColor = vec4(c.rgb / max(c.a, 1e-4), 1.0);
}
"""

def compile_shader(qsb: str, text: str, target: Path, tmp: Path):
    src = tmp / (target.stem + ".frag")
    src.write_text(text, encoding="utf-8")
    subprocess.run([qsb, "--glsl", "100es,120,150", "--hlsl", "50", "--msl", "12",
                    "-o", str(target), str(src)], check=True)

def main():
    qsb = sys.argv[1] if len(sys.argv) > 1 else "qsb"
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.qsb"):
        old.unlink()
    items = []          # QML-элементы проходов
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp = Path(tmp_dir)
        compile_shader(qsb, MAIN_COPY, OUT / "main.frag.qsb", tmp)
        main_tex = "mainTex"
        outputs = {}
        for prefix, filename in STAGES:
            textures = {"MAIN": main_tex}   # имя в mpv → id текстуры в QML
            active = "root.active" if prefix == "restore" else "root.upscale"
            for index, p in enumerate(parse(HERE / filename)):
                name = f"{prefix}{index}"
                compile_shader(qsb, fragment(filename, p), OUT / f"{name}.frag.qsb", tmp)
                double = p.get("width", "").endswith("2 *")
                size = "Qt.size(root.inputSize.width * 2, root.inputSize.height * 2)" if double else "root.inputSize"
                binds = "\n".join(f"        property variant s_{b}: {textures[b]}" for b in p["binds"])
                items.append(f"""
    // {p["desc"]}
    ShaderEffect {{
        id: {name}
        width: Math.max(1, {size}.width)
        height: Math.max(1, {size}.height)
        visible: {active}
        blending: false
        property size pt: root.texel
{binds}
        fragmentShader: "shaders/anime4k/{name}.frag.qsb"
    }}
    ShaderEffectSource {{
        id: {name}Tex
        sourceItem: {name}
        hideSource: true
        live: {active}
        textureSize: {size}
        format: ShaderEffectSource.RGBA16F
        visible: false
    }}""")
                textures[p["save"]] = f"{name}Tex"
            outputs[prefix] = textures["MAIN"]
            main_tex = textures["MAIN"]

    QML.write_text(f"""// Anime4K (c) 2019-2021 bloc97, MIT License — ui/shaders/anime4k/LICENSE.
// Создано tools/anime4k/generate.py — не править руками.
// Нейросеть Anime4K в два этапа, как «Mode A» в mpv: восстановление линий (Restore CNN M)
// и увеличение ×2 (Upscale CNN x2 M). Вход — видимая часть картинки в размере видео,
// выход — текстуры restored (размер видео) и upscaled (вдвое больше).
import QtQuick

Item {{
    id: root
    property bool active: false          // восстановление
    property bool upscale: false         // и увеличение (только вместе с active)
    property variant source              // снимок всего VideoOutput (fullPicture)
    property vector4d picture: Qt.vector4d(0, 0, 1, 1)   // картинка в uv снимка
    property size inputSize: Qt.size(1, 1)                 // размер видео в пикселях
    readonly property size texel: Qt.size(1 / Math.max(1, inputSize.width), 1 / Math.max(1, inputSize.height))
    readonly property variant restored: {outputs["restore"]}
    readonly property variant upscaled: {outputs["upscale"]}

    ShaderEffect {{
        id: mainPass
        width: Math.max(1, root.inputSize.width)
        height: Math.max(1, root.inputSize.height)
        visible: root.active
        blending: false
        property variant s_source: root.source
        property vector4d picture: root.picture
        fragmentShader: "shaders/anime4k/main.frag.qsb"
    }}
    ShaderEffectSource {{
        id: mainTex
        sourceItem: mainPass
        hideSource: true
        live: root.active
        textureSize: root.inputSize
        format: ShaderEffectSource.RGBA16F
        visible: false
    }}
{"".join(items)}
}}
""", encoding="utf-8")
    print(f"Готово: {len(list(OUT.glob('*.qsb')))} шейдеров в {OUT}, {QML}")

if __name__ == "__main__":
    main()
