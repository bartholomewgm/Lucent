// Улучшение картинки: увеличение AMD FidelityFX Super Resolution 1 (EASU, MIT), резкость
// (AMD FidelityFX CAS, MIT), дебандинг и цвет (яркость, контраст, насыщенность, гамма).
// При режиме для аниме читает не снимок видео, а результат Anime4K (ui/Anime4K.qml).
// Исходник; в программу идёт скомпилированный enhance.frag.qsb:
//   qsb --glsl "100es,120,150" --hlsl 50 --msl 12 -o enhance.frag.qsb enhance.frag
#version 440

layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;

layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec2 texel;       // размер пикселя текстуры в uv
    vec4 bounds;      // видимая картинка в uv (x0, y0, x1, y1): за её краем — прозрачные поля
    float sharpness;  // < 0 — без резкости; 0…1 — сила
    float smoothing;  // 0 — выкл, 1 — вкл
    float anime;      // 0 — картинка как есть; 1 — после Anime4K; 2 — после Anime4K с увеличением ×2
    vec4 picture;     // картинка в uv (x, y, ширина, высота) — текстуры Anime4K покрывают только её
    float fsr;        // 1 — увеличивать FSR (снимок source тогда в размере самого видео)
    vec4 grade;       // цвет: яркость, контраст, насыщенность, гамма; 0 — как есть, −1…1
    vec2 sourceSize;  // размер снимка source в пикселях (для FSR — размер самого видео)
};
layout(binding = 1) uniform sampler2D source;
layout(binding = 2) uniform sampler2D animeRestored;
layout(binding = 3) uniform sampler2D animeUpscaled;

vec3 tap(vec2 offset)
{
    // Не выходим за картинку: прозрачные поля дали бы тёмную кайму по краю
    vec2 uv = clamp(qt_TexCoord0 + offset * texel, bounds.xy, bounds.zw);
    if (anime > 0.5) {
        vec2 a = (uv - picture.xy) / picture.zw;
        return anime > 1.5 ? texture(animeUpscaled, a).rgb : texture(animeRestored, a).rgb;
    }
    return texture(source, uv).rgb;
}

// ----- AMD FSR 1, EASU: увеличение вдоль направления границ (по ffx_fsr1.h, MIT) -----

float luma(vec3 c) { return c.g + 0.5 * (c.r + c.b); }

vec3 fsrTap(vec2 texelPos, vec2 size)
{
    // Только внутри картинки: поля вокруг неё прозрачные
    vec2 uv = clamp((texelPos + 0.5) / size, picture.xy + 0.5 / size, picture.xy + picture.zw - 0.5 / size);
    return texture(source, uv).rgb;
}

void easuSet(inout vec2 dir, inout float len, float w, float lA, float lB, float lC, float lD, float lE)
{
    float dc = lD - lC, cb = lC - lB;
    float lenX = max(abs(dc), abs(cb));
    lenX = lenX > 0.0 ? 1.0 / lenX : 0.0;
    float dirX = lD - lB;
    dir.x += dirX * w;
    lenX = clamp(abs(dirX) * lenX, 0.0, 1.0);
    len += lenX * lenX * w;
    float ec = lE - lC, ca = lC - lA;
    float lenY = max(abs(ec), abs(ca));
    lenY = lenY > 0.0 ? 1.0 / lenY : 0.0;
    float dirY = lE - lA;
    dir.y += dirY * w;
    lenY = clamp(abs(dirY) * lenY, 0.0, 1.0);
    len += lenY * lenY * w;
}

void easuTap(inout vec3 aC, inout float aW, vec2 off, vec2 dir, vec2 len2, float lob, float clp, vec3 c)
{
    vec2 v = vec2(off.x * dir.x + off.y * dir.y, off.x * -dir.y + off.y * dir.x) * len2;
    float d2 = min(v.x * v.x + v.y * v.y, clp);
    float wB = 0.4 * d2 - 1.0;
    float wA = lob * d2 - 1.0;
    wB *= wB;
    wA *= wA;
    wB = 1.5625 * wB - 0.5625;
    float w = wB * wA;
    aC += c * w;
    aW += w;
}

vec3 easu()
{
    vec2 size = max(sourceSize, vec2(1.0));
    vec2 pp = qt_TexCoord0 * size - 0.5;
    vec2 fp = floor(pp);
    pp -= fp;
    // 12 точек вокруг: b c / e f g h / i j k l / n o
    vec3 b = fsrTap(fp + vec2(0.0, -1.0), size), c = fsrTap(fp + vec2(1.0, -1.0), size);
    vec3 e = fsrTap(fp + vec2(-1.0, 0.0), size), f = fsrTap(fp, size);
    vec3 g = fsrTap(fp + vec2(1.0, 0.0), size), h = fsrTap(fp + vec2(2.0, 0.0), size);
    vec3 i = fsrTap(fp + vec2(-1.0, 1.0), size), j = fsrTap(fp + vec2(0.0, 1.0), size);
    vec3 k = fsrTap(fp + vec2(1.0, 1.0), size), l = fsrTap(fp + vec2(2.0, 1.0), size);
    vec3 n = fsrTap(fp + vec2(0.0, 2.0), size), o = fsrTap(fp + vec2(1.0, 2.0), size);
    float bL = luma(b), cL = luma(c), eL = luma(e), fL = luma(f), gL = luma(g), hL = luma(h);
    float iL = luma(i), jL = luma(j), kL = luma(k), lL = luma(l), nL = luma(n), oL = luma(o);
    // Направление и «длина» границы — по четырём ближайшим точкам
    vec2 dir = vec2(0.0);
    float len = 0.0;
    easuSet(dir, len, (1.0 - pp.x) * (1.0 - pp.y), bL, eL, fL, gL, jL);
    easuSet(dir, len, pp.x * (1.0 - pp.y), cL, fL, gL, hL, kL);
    easuSet(dir, len, (1.0 - pp.x) * pp.y, fL, iL, jL, kL, nL);
    easuSet(dir, len, pp.x * pp.y, gL, jL, kL, lL, oL);
    float dirR = dir.x * dir.x + dir.y * dir.y;
    bool zro = dirR < 1.0 / 32768.0;
    dirR = zro ? 1.0 : inversesqrt(dirR);
    dir = zro ? vec2(1.0, 0.0) : dir * dirR;
    len = len * 0.5;
    len *= len;
    float stretch = (dir.x * dir.x + dir.y * dir.y) / max(abs(dir.x), abs(dir.y));
    vec2 len2 = vec2(1.0 + (stretch - 1.0) * len, 1.0 - 0.5 * len);
    float lob = 0.5 + (0.25 - 0.04 - 0.5) * len;
    float clp = 1.0 / lob;
    // Без звона: не выходим за пределы четырёх ближайших точек
    vec3 mn = min(min(f, g), min(j, k));
    vec3 mx = max(max(f, g), max(j, k));
    vec3 aC = vec3(0.0);
    float aW = 0.0;
    easuTap(aC, aW, vec2(0.0, -1.0) - pp, dir, len2, lob, clp, b);
    easuTap(aC, aW, vec2(1.0, -1.0) - pp, dir, len2, lob, clp, c);
    easuTap(aC, aW, vec2(-1.0, 1.0) - pp, dir, len2, lob, clp, i);
    easuTap(aC, aW, vec2(0.0, 1.0) - pp, dir, len2, lob, clp, j);
    easuTap(aC, aW, vec2(0.0, 0.0) - pp, dir, len2, lob, clp, f);
    easuTap(aC, aW, vec2(-1.0, 0.0) - pp, dir, len2, lob, clp, e);
    easuTap(aC, aW, vec2(1.0, 1.0) - pp, dir, len2, lob, clp, k);
    easuTap(aC, aW, vec2(2.0, 1.0) - pp, dir, len2, lob, clp, l);
    easuTap(aC, aW, vec2(2.0, 0.0) - pp, dir, len2, lob, clp, h);
    easuTap(aC, aW, vec2(1.0, 0.0) - pp, dir, len2, lob, clp, g);
    easuTap(aC, aW, vec2(1.0, 2.0) - pp, dir, len2, lob, clp, o);
    easuTap(aC, aW, vec2(0.0, 2.0) - pp, dir, len2, lob, clp, n);
    return min(mx, max(mn, aC / aW));
}

float hash(vec2 p)
{
    p = fract(p * vec2(443.897, 441.423));
    p += dot(p, p.yx + 19.19);
    return fract((p.x + p.y) * p.x);
}

void main()
{
    vec4 center = texture(source, qt_TexCoord0);
    vec3 e = fsr > 0.5 ? easu() : tap(vec2(0.0));
    vec3 color = e;

    if (sharpness >= 0.0) {
        // CAS: усиление тем слабее, чем контрастнее место, — без ореолов у краёв
        vec3 a = tap(vec2(-1.0, -1.0)), b = tap(vec2(0.0, -1.0)), c = tap(vec2(1.0, -1.0));
        vec3 d = tap(vec2(-1.0, 0.0)),                            f = tap(vec2(1.0, 0.0));
        vec3 g = tap(vec2(-1.0, 1.0)), h = tap(vec2(0.0, 1.0)),  i = tap(vec2(1.0, 1.0));
        vec3 mn = min(min(min(d, e), min(f, b)), h);
        mn += min(mn, min(min(a, c), min(g, i)));
        vec3 mx = max(max(max(d, e), max(f, b)), h);
        mx += max(mx, max(max(a, c), max(g, i)));
        vec3 amp = sqrt(clamp(min(mn, 2.0 - mx) / max(mx, vec3(1e-4)), 0.0, 1.0));
        vec3 w = amp * (-1.0 / mix(8.0, 5.0, sharpness));
        vec3 sharp = clamp((b * w + d * w + f * w + h * w + e) / (1.0 + 4.0 * w), 0.0, 1.0);
        // Ползунок от нуля: сам CAS даже на минимуме уже заметен, поэтому до половины
        // шкалы подмешиваем его к исходной картинке, дальше — растёт его собственная сила
        color = mix(e, sharp, min(1.0, sharpness * 2.0));
    }

    if (smoothing > 0.5) {
        // Полосы на плавных переходах: среднее четырёх точек вокруг, если все они почти
        // того же цвета (настоящие детали и зерно отличаются сильнее — их не трогаем)
        float angle = hash(qt_TexCoord0 / texel) * 6.2831853;
        float radius = 4.0 + hash(qt_TexCoord0 / texel + 17.0) * 12.0;
        vec2 o = vec2(cos(angle), sin(angle)) * radius;
        vec3 s1 = tap(o), s2 = tap(-o), s3 = tap(vec2(-o.y, o.x)), s4 = tap(vec2(o.y, -o.x));
        vec3 avg = (s1 + s2 + s3 + s4) * 0.25;
        vec3 diff = max(max(abs(s1 - e), abs(s2 - e)), max(abs(s3 - e), abs(s4 - e)));
        float flat_ = step(max(max(diff.r, diff.g), diff.b), 3.0 / 255.0);
        color = mix(color, avg, flat_);
        // Шум ±1/255, чтобы новые плавные переходы не легли обратно ступеньками
        color += (hash(qt_TexCoord0 / texel + 31.0) - 0.5) / 255.0 * 2.0;
    }

    // Цвет — в самом конце: яркость, контраст, насыщенность, гамма
    if (any(notEqual(grade, vec4(0.0)))) {
        color = clamp(color + grade.x * 0.3, 0.0, 1.0);
        color = (color - 0.5) * (1.0 + grade.y) + 0.5;
        float y = dot(color, vec3(0.2126, 0.7152, 0.0722));
        color = mix(vec3(y), color, 1.0 + grade.z);
        color = pow(clamp(color, 0.0, 1.0), vec3(exp(-0.7 * grade.w)));
    }

    // Поля вокруг картинки прозрачные — сохраняем прозрачность (цвет премножен на альфу)
    fragColor = vec4(color * center.a, center.a) * qt_Opacity;
}
