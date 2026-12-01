// Улучшение картинки: резкость (AMD FidelityFX CAS, MIT) и дебандинг; при режиме для
// аниме читает не снимок видео, а результат Anime4K (ui/Anime4K.qml).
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

float hash(vec2 p)
{
    p = fract(p * vec2(443.897, 441.423));
    p += dot(p, p.yx + 19.19);
    return fract((p.x + p.y) * p.x);
}

void main()
{
    vec4 center = texture(source, qt_TexCoord0);
    vec3 e = tap(vec2(0.0));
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

    // Поля вокруг картинки прозрачные — сохраняем прозрачность (цвет премножен на альфу)
    fragColor = vec4(color * center.a, center.a) * qt_Opacity;
}
