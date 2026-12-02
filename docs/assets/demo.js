/* Демо Lucent на сайте: живой плеер в окне как у программы.
   Видео посетителя не уходит в интернет — играет прямо в браузере (blob-ссылка).
   Картинка рисуется WebGL-шейдером: те же FidelityFX CAS и дебандинг, что в Lucent. */
(function () {
  const app = document.getElementById("demo");
  if (!app) return;

  const DT = {
    ru: {
      hint: "Это живое демо: нажмите <b>▶</b>, перетащите в окно <b>своё видео</b> или откройте <b>⚙</b> — темы и улучшение картинки",
      sunset: "Закат над озером", aurora: "Северное сияние", dawn: "Рассвет в горах",
      settings: "Настройки", close: "Закрыть", theme: "Тема", theme_sub: "Фон под цвета видео — в «Градиенте»",
      gradient: "Градиент", dark: "Тёмная", light: "Светлая",
      cas_sub: "Резкость без ореолов вокруг краёв", deband_sub: "Сглаживает ступеньки на градиентах",
      off: "Выкл", note: "Anime4K, субтитры, сериалы и остальное — в Lucent для Windows.",
      add: "Добавить видео", queue: "Скрыть или показать очередь", prev: "Предыдущее", next: "Следующее",
      back: "Назад 10 с (←)", fwd: "Вперёд 10 с (→)", play: "Воспроизвести (Пробел)", pause: "Пауза (Пробел)",
      mute: "Звук (M)", full: "Полный экран (F)", exit_full: "Выйти из полного экрана (Esc)", drop: "Отпустите — видео откроется прямо здесь",
      unsupported: "Браузер не умеет показывать «{}». Lucent умеет: MKV, AVI, TS и ещё десятки форматов.",
      download: "Скачать Lucent", volume: "Громкость {}%", muted: "Без звука", yours: "Ваше видео — не загружается в интернет",
      gl: "Улучшение картинки недоступно: браузер не поддерживает WebGL"
    },
    uk: {
      hint: "Це живе демо: натисніть <b>▶</b>, перетягніть у вікно <b>своє відео</b> або відкрийте <b>⚙</b> — теми й покращення зображення",
      sunset: "Захід над озером", aurora: "Північне сяйво", dawn: "Світанок у горах",
      settings: "Налаштування", close: "Закрити", theme: "Тема", theme_sub: "Фон під кольори відео — у «Градієнті»",
      gradient: "Градієнт", dark: "Темна", light: "Світла",
      cas_sub: "Різкість без ореолів навколо країв", deband_sub: "Згладжує сходинки на градієнтах",
      off: "Вимк.", note: "Anime4K, субтитри, серіали та інше — у Lucent для Windows.",
      add: "Додати відео", queue: "Сховати або показати чергу", prev: "Попереднє", next: "Наступне",
      back: "Назад 10 с (←)", fwd: "Вперед 10 с (→)", play: "Відтворити (Пробіл)", pause: "Пауза (Пробіл)",
      mute: "Звук (M)", full: "Повний екран (F)", exit_full: "Вийти з повного екрана (Esc)", drop: "Відпустіть — відео відкриється просто тут",
      unsupported: "Браузер не вміє показувати «{}». Lucent уміє: MKV, AVI, TS і ще десятки форматів.",
      download: "Завантажити Lucent", volume: "Гучність {}%", muted: "Без звуку", yours: "Ваше відео — не завантажується в інтернет",
      gl: "Покращення зображення недоступне: браузер не підтримує WebGL"
    },
    en: {
      hint: "This is a live demo: press <b>▶</b>, drop <b>your own video</b> into the window or open <b>⚙</b> — themes and picture enhancement",
      sunset: "Sunset over the lake", aurora: "Northern lights", dawn: "Dawn in the mountains",
      settings: "Settings", close: "Close", theme: "Theme", theme_sub: "Background follows the video in “Gradient”",
      gradient: "Gradient", dark: "Dark", light: "Light",
      cas_sub: "Sharpening without halos around edges", deband_sub: "Smooths steps in gradients",
      off: "Off", note: "Anime4K, subtitles, series and the rest — in Lucent for Windows.",
      add: "Add video", queue: "Hide or show the queue", prev: "Previous", next: "Next",
      back: "Back 10 s (←)", fwd: "Forward 10 s (→)", play: "Play (Space)", pause: "Pause (Space)",
      mute: "Sound (M)", full: "Full screen (F)", exit_full: "Exit full screen (Esc)", drop: "Drop it — the video opens right here",
      unsupported: "Your browser can’t play “{}”. Lucent can: MKV, AVI, TS and dozens of other formats.",
      download: "Download Lucent", volume: "Volume {}%", muted: "Muted", yours: "Your video — never uploaded anywhere",
      gl: "Picture enhancement is unavailable: your browser has no WebGL"
    }
  };
  let lang = "ru";
  const t = (key) => (DT[lang] && DT[lang][key]) || DT.ru[key];

  const $ = (id) => document.getElementById(id);
  const video = $("d-video"), canvas = $("d-canvas"), stage = $("d-stage");
  const queueEl = $("d-queue"), fileInput = $("d-file"), seek = $("d-seek"), panel = $("d-panel");

  const queue = ["sunset", "aurora", "dawn"].map((key) => ({
    key, src: `assets/demo/${key}.mp4`, cover: `assets/demo/${key}.jpg`
  }));
  let current = -1;
  let userStarted = false;   // посетитель сам нажимал — не ставим на паузу при прокрутке
  let autoMuted = true;      // звук выключил автозапуск, а не посетитель
  let unsupportedFile = "";  // показана подсказка «браузер не умеет» — для смены языка
  let settings = { theme: "gradient", sharpness: 0, deband: false };
  try { Object.assign(settings, JSON.parse(localStorage.getItem("lucentDemo") || "{}")); } catch (e) {}
  const save = () => { try { localStorage.setItem("lucentDemo", JSON.stringify(settings)); } catch (e) {} };

  /* ---------- Картинка: WebGL с CAS и дебандингом ---------- */
  const VS = "attribute vec2 p; varying vec2 uv;" +
    "void main(){ uv = vec2(p.x * 0.5 + 0.5, 0.5 - p.y * 0.5); gl_Position = vec4(p, 0.0, 1.0); }";
  const FS = `
#ifdef GL_FRAGMENT_PRECISION_HIGH
precision highp float;
#else
precision mediump float;
#endif
varying vec2 uv;
uniform sampler2D tex;
uniform vec2 texel;
uniform float sharp;
uniform float deband;
vec3 tap(vec2 o) { return texture2D(tex, clamp(uv + o * texel, texel * 0.5, 1.0 - texel * 0.5)).rgb; }
float hash(vec2 q) { q = fract(q * vec2(443.897, 441.423)); q += dot(q, q.yx + 19.19); return fract((q.x + q.y) * q.x); }
void main() {
  vec3 e = tap(vec2(0.0));
  vec3 color = e;
  if (sharp >= 0.0) {
    vec3 a = tap(vec2(-1.0, -1.0)), b = tap(vec2(0.0, -1.0)), c = tap(vec2(1.0, -1.0));
    vec3 d = tap(vec2(-1.0, 0.0)), f = tap(vec2(1.0, 0.0));
    vec3 g = tap(vec2(-1.0, 1.0)), h = tap(vec2(0.0, 1.0)), i = tap(vec2(1.0, 1.0));
    vec3 mn = min(min(min(d, e), min(f, b)), h);
    mn += min(mn, min(min(a, c), min(g, i)));
    vec3 mx = max(max(max(d, e), max(f, b)), h);
    mx += max(mx, max(max(a, c), max(g, i)));
    vec3 amp = sqrt(clamp(min(mn, 2.0 - mx) / max(mx, vec3(1e-4)), 0.0, 1.0));
    vec3 w = amp * (-1.0 / mix(8.0, 5.0, sharp));
    vec3 s = clamp((b * w + d * w + f * w + h * w + e) / (1.0 + 4.0 * w), 0.0, 1.0);
    color = mix(e, s, min(1.0, sharp * 2.0));
  }
  if (deband > 0.5) {
    vec2 px = uv / texel;
    float ang = hash(px) * 6.2831853;
    float rad = 4.0 + hash(px + 17.0) * 12.0;
    vec2 o = vec2(cos(ang), sin(ang)) * rad;
    vec3 s1 = tap(o), s2 = tap(-o), s3 = tap(vec2(-o.y, o.x)), s4 = tap(vec2(o.y, -o.x));
    vec3 diff = max(max(abs(s1 - e), abs(s2 - e)), max(abs(s3 - e), abs(s4 - e)));
    float flatArea = step(max(max(diff.r, diff.g), diff.b), 3.0 / 255.0);
    color = mix(color, (s1 + s2 + s3 + s4) * 0.25, flatArea);
    color += (hash(px + 31.0) - 0.5) / 255.0 * 2.0;
  }
  gl_FragColor = vec4(color, 1.0);
}`;
  let gl = null, prog = null, uniforms = {};
  try {
    gl = canvas.getContext("webgl", { alpha: false, antialias: false, preserveDrawingBuffer: false });
    if (gl) {
      const shader = (type, src) => {
        const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s);
        if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
        return s;
      };
      prog = gl.createProgram();
      gl.attachShader(prog, shader(gl.VERTEX_SHADER, VS));
      gl.attachShader(prog, shader(gl.FRAGMENT_SHADER, FS));
      gl.linkProgram(prog);
      if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(prog));
      gl.useProgram(prog);
      const buf = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, buf);
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
      const loc = gl.getAttribLocation(prog, "p");
      gl.enableVertexAttribArray(loc);
      gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
      gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
      for (const [k, v] of [[gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE],
                            [gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR]]) {
        gl.texParameteri(gl.TEXTURE_2D, k, v);
      }
      for (const name of ["texel", "sharp", "deband"]) uniforms[name] = gl.getUniformLocation(prog, name);
    }
  } catch (e) {
    gl = null;
  }
  // Что показываем: сам <video> или холст WebGL. Холст — только пока включено улучшение:
  // телефонные браузеры не всегда отдают кадры видео в WebGL (холст оставался чёрным),
  // а без улучшения WebGL и не нужен.
  let picture = video;
  canvas.style.display = "none";
  video.classList.add("app-picture");
  let glChecked = false;   // проверили, что WebGL действительно рисует картинку
  const enhanceOn = () => !!gl && (settings.sharpness > 0 || settings.deband);
  function usePicture(el) {
    if (picture === el) return;
    picture.classList.remove("app-picture");
    picture.style.display = "none";
    picture = el;
    el.style.display = "";
    el.classList.add("app-picture");
    layout();
  }
  function updatePictureMode() {
    usePicture(enhanceOn() ? canvas : video);
    if (picture === canvas) draw();
  }
  function dropWebGL() {
    // WebGL не может читать кадры видео (страница с диска — file://, некоторые телефоны) — обычное видео
    gl = null;
    $("d-cas").disabled = true; $("d-deband").disabled = true;
    $("d-gl-note").hidden = false;
    usePicture(video);
  }
  // Кадр в WebGL вышел чёрным, а в самом видео картинка есть — значит, браузер кадры не отдаёт
  function glLooksBlack() {
    const px = new Uint8Array(4);
    gl.readPixels(Math.floor(canvas.width / 2), Math.floor(canvas.height / 2), 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
    if (px[0] + px[1] + px[2] > 6) return false;
    try {
      sctx.drawImage(video, 0, 0, 32, 18);
      const d = sctx.getImageData(15, 8, 2, 2).data;
      return d[0] + d[1] + d[2] > 30;
    } catch (e) {
      return false;
    }
  }

  function draw() {
    if (!gl || picture !== canvas || video.readyState < 2) return;
    try {
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, video);
    } catch (e) {
      if (e && e.name === "SecurityError") dropWebGL();
      return;
    }
    gl.viewport(0, 0, canvas.width, canvas.height);
    gl.uniform2f(uniforms.texel, 1 / canvas.width, 1 / canvas.height);
    gl.uniform1f(uniforms.sharp, settings.sharpness > 0 ? settings.sharpness / 100 : -1);
    gl.uniform1f(uniforms.deband, settings.deband ? 1 : 0);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    if (!glChecked && video.currentTime > 0.2) {
      glChecked = true;
      if (glLooksBlack()) dropWebGL();
    }
  }
  // Каждый новый кадр видео
  if ("requestVideoFrameCallback" in HTMLVideoElement.prototype) {
    const onFrame = () => { draw(); video.requestVideoFrameCallback(onFrame); };
    video.requestVideoFrameCallback(onFrame);
  } else {
    const loop = () => { if (!video.paused) draw(); requestAnimationFrame(loop); };
    requestAnimationFrame(loop);
  }

  // Картинка вписывается в область, скругление — по самой картинке, как в Lucent
  function layout() {
    const r = stage.getBoundingClientRect();
    const vw = video.videoWidth || 16, vh = video.videoHeight || 9;
    const scale = Math.min(r.width / vw, r.height / vh);
    const w = Math.max(1, Math.round(vw * scale)), h = Math.max(1, Math.round(vh * scale));
    Object.assign(picture.style, { width: w + "px", height: h + "px",
      left: Math.round((r.width - w) / 2) + "px", top: Math.round((r.height - h) / 2) + "px" });
    if (gl && picture === canvas) {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
      draw();
    }
  }
  new ResizeObserver(layout).observe(stage);

  /* ---------- Цвета фона из видео ---------- */
  const sampler = document.createElement("canvas");
  sampler.width = 32; sampler.height = 18;
  const sctx = sampler.getContext("2d", { willReadFrequently: true });
  function vivid(data, x0, x1) {
    let r = 0, g = 0, b = 0, wsum = 0;
    for (let y = 0; y < 18; y++) {
      for (let x = x0; x < x1; x++) {
        const i = (y * 32 + x) * 4;
        const R = data[i], G = data[i + 1], B = data[i + 2];
        const mx = Math.max(R, G, B), mn = Math.min(R, G, B);
        const w = Math.pow((mx - mn) / 255, 2) + 0.04;   // насыщенные — главнее, как в Lucent
        r += R * w; g += G * w; b += B * w; wsum += w;
      }
    }
    r /= wsum; g /= wsum; b /= wsum;
    const m = Math.max(r, g, b, 1), k = 190 / m;          // ярче, но не кислотно
    return [r * k * 0.8 + 20, g * k * 0.8 + 20, b * k * 0.8 + 20].map((v) => Math.round(Math.min(255, v)));
  }
  function sampleColors() {
    if (video.readyState < 2) return;
    try {
      sctx.drawImage(video, 0, 0, 32, 18);
      const d = sctx.getImageData(0, 0, 32, 18).data;
      const cols = [vivid(d, 0, 11), vivid(d, 11, 21), vivid(d, 21, 32)];
      cols.forEach((c, i) => app.style.setProperty(`--c${i + 1}`, `rgb(${c.join(",")})`));
      const avg = [0, 1, 2].map((ch) => Math.round((cols[0][ch] + cols[1][ch] + cols[2][ch]) / 3));
      app.style.setProperty("--halo", `rgba(${avg.join(",")}, ${settings.theme === "light" ? 0.5 : 0.6})`);
    } catch (e) {}
  }
  setInterval(() => { if (!video.paused) sampleColors(); }, 500);

  /* ---------- Очередь и загрузка ---------- */
  const fmt = (s) => {
    if (!isFinite(s)) s = 0;
    s = Math.floor(s);
    const h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60, sec = s % 60;
    return (h ? h + ":" + String(m).padStart(2, "0") : m) + ":" + String(sec).padStart(2, "0");
  };
  const nameOf = (item) => item.name || t(item.key);

  function renderQueue() {
    queueEl.innerHTML = "";
    queue.forEach((item, i) => {
      const li = document.createElement("li");
      li.textContent = nameOf(item);
      li.title = item.name ? t("yours") : nameOf(item);
      li.className = i === current ? "active" : "";
      li.addEventListener("click", () => { userStarted = true; load(i, true); });
      queueEl.appendChild(li);
    });
  }

  function load(i, play) {
    current = (i + queue.length) % queue.length;
    const item = queue[current];
    $("d-msg").classList.remove("show");
    unsupportedFile = "";
    video.poster = item.cover || "";
    video.src = item.src;
    glChecked = false;
    video.load();
    $("d-title").textContent = nameOf(item);
    $("d-meta").textContent = "";
    $("d-cover").src = item.cover || "assets/icon.png";
    renderQueue();
    if (play) start();
  }

  function addFiles(files) {
    const list = [...files].filter((f) => f.type.startsWith("video/") || /\.(mkv|avi|mov|wmv|flv|ts|m2ts|mpg|mpeg|3gp|ogv|webm|mp4|m4v)$/i.test(f.name));
    if (!list.length) return;
    const first = queue.length;
    for (const f of list) {
      queue.push({ name: f.name.replace(/\.[^.]+$/, ""), file: f.name, src: URL.createObjectURL(f), cover: null });
    }
    userStarted = true;
    autoMuted = false;
    video.muted = false;
    $("d-mute").innerHTML = volumeIcon();
    load(first, true);
    osd(t("yours"));
  }

  video.addEventListener("loadedmetadata", () => {
    layout();
    $("d-meta").textContent = `${fmt(video.duration)} · ${video.videoWidth}×${video.videoHeight}`;
  });
  video.addEventListener("loadeddata", () => {
    app.classList.add("ready");
    draw(); sampleColors();
    const item = queue[current];
    if (item && !item.cover) {   // обложка своего видео — из первого кадра
      try {
        const c = document.createElement("canvas"); c.width = 120; c.height = 120;
        const s = Math.max(120 / video.videoWidth, 120 / video.videoHeight);
        c.getContext("2d").drawImage(video, (120 - video.videoWidth * s) / 2, (120 - video.videoHeight * s) / 2,
                                     video.videoWidth * s, video.videoHeight * s);
        item.cover = c.toDataURL("image/jpeg", 0.8);
        $("d-cover").src = item.cover;
      } catch (e) {}
    }
  });
  video.addEventListener("seeked", () => { draw(); sampleColors(); });
  video.addEventListener("error", () => {
    const item = queue[current];
    if (!item || !item.file) return;
    unsupportedFile = item.file;
    $("d-msg-text").textContent = t("unsupported").replace("{}", item.file);
    $("d-msg").classList.add("show");
    setPlaying(false);
  });
  video.addEventListener("ended", () => load(current + 1, true));
  video.addEventListener("play", () => setPlaying(true));
  video.addEventListener("pause", () => setPlaying(false));
  video.addEventListener("timeupdate", updateTime);

  /* ---------- Управление ---------- */
  const ICON_PLAY = '<svg viewBox="0 0 24 24"><path class="solid" d="M8 5.6v12.8c0 .8.9 1.3 1.6.8l10-6.4c.6-.4.6-1.2 0-1.6l-10-6.4C8.9 4.3 8 4.8 8 5.6z"/></svg>';
  const ICON_PAUSE = '<svg viewBox="0 0 24 24"><rect class="solid" x="6.5" y="5" width="3.8" height="14" rx="1.2"/><rect class="solid" x="13.7" y="5" width="3.8" height="14" rx="1.2"/></svg>';
  function setPlaying(on) {
    app.classList.toggle("playing", on);
    $("d-play").innerHTML = on ? ICON_PAUSE : ICON_PLAY;
    $("d-play").title = on ? t("pause") : t("play");
  }
  function start() {
    const p = video.play();
    if (p && p.catch) {
      p.catch(() => {   // браузер не дал играть со звуком — без звука можно
        if (!video.muted) { video.muted = true; video.play().catch(() => {}); }
      });
    }
  }
  function toggle() {
    userStarted = true;
    if ($("d-msg").classList.contains("show")) return;
    if (video.paused) {
      if (autoMuted) { autoMuted = false; video.muted = false; $("d-mute").innerHTML = volumeIcon(); }
      start();
    } else video.pause();
  }
  function updateTime() {
    const d = video.duration || 0, c = video.currentTime || 0;
    $("d-time").textContent = `${fmt(c)} / ${fmt(d)}`;
    const k = d ? (c / d) * 100 : 0;
    seek.querySelector(".fill").style.width = k + "%";
    seek.querySelector(".knob").style.left = k + "%";
  }
  let osdTimer = 0;
  function osd(text) {
    const el = $("d-osd");
    el.textContent = text; el.classList.add("show");
    clearTimeout(osdTimer); osdTimer = setTimeout(() => el.classList.remove("show"), 1300);
  }
  function setVolume(v) {
    v = Math.max(0, Math.min(1, v));
    video.volume = v; video.muted = v === 0;
    $("d-volume").value = Math.round(v * 100);
    fillSlider($("d-volume"));
    $("d-mute").innerHTML = volumeIcon();
  }
  function volumeIcon() {
    const off = video.muted || video.volume === 0;
    return '<svg viewBox="0 0 24 24"><path class="solid" d="M4 9.5v5c0 .6.4 1 1 1h3l4.3 3.6c.6.5 1.7.1 1.7-.8V5.7c0-.9-1.1-1.3-1.7-.8L8 8.5H5c-.6 0-1 .4-1 1z"/>' +
      (off ? '<path d="M17 9.5l5 5M22 9.5l-5 5"/>' : '<path d="M17 9a4 4 0 010 6"/><path d="M19.5 6.5a7.5 7.5 0 010 11"/>') + "</svg>";
  }
  function fillSlider(input) {
    input.style.setProperty("--p", ((input.value - input.min) / (input.max - input.min)) * 100 + "%");
  }
  const skip = (s) => { video.currentTime = Math.max(0, Math.min((video.duration || 0) - 0.05, video.currentTime + s)); };
  const full = () => {
    if (document.fullscreenElement) document.exitFullscreen();
    else if (app.requestFullscreen) app.requestFullscreen().catch(() => {});
  };

  $("d-play").addEventListener("click", toggle);
  $("d-bigplay").addEventListener("click", (e) => { e.stopPropagation(); toggle(); });
  $("d-back").addEventListener("click", () => skip(-10));
  $("d-fwd").addEventListener("click", () => skip(10));
  $("d-prev").addEventListener("click", () => { userStarted = true; load(current - 1, true); });
  $("d-next").addEventListener("click", () => { userStarted = true; load(current + 1, true); });
  $("d-full").addEventListener("click", full);
  $("d-toggle").addEventListener("click", () => app.classList.toggle("side-hidden"));
  $("d-add").addEventListener("click", () => fileInput.click());
  fileInput.addEventListener("change", () => { addFiles(fileInput.files); fileInput.value = ""; });
  $("d-mute").addEventListener("click", () => {
    autoMuted = false;
    if (video.muted || video.volume === 0) { video.muted = false; if (video.volume === 0) setVolume(0.5); }
    else video.muted = true;
    $("d-mute").innerHTML = volumeIcon();
    osd(video.muted ? t("muted") : t("volume").replace("{}", Math.round(video.volume * 100)));
  });
  $("d-volume").addEventListener("input", (e) => { userStarted = true; autoMuted = false; setVolume(e.target.value / 100); });

  // Клик по видео — пауза, двойной — полный экран (одиночный ждёт двойного, как в Lucent)
  let clickTimer = 0;
  stage.addEventListener("click", () => {
    clearTimeout(clickTimer);
    clickTimer = setTimeout(toggle, 220);
  });
  stage.addEventListener("dblclick", () => { clearTimeout(clickTimer); full(); });

  // Полоса перемотки: клик — сразу туда, подсказка времени
  const posAt = (e) => {
    const r = seek.getBoundingClientRect();
    return Math.max(0, Math.min(1, (e.clientX - r.left) / r.width));
  };
  seek.addEventListener("pointermove", (e) => {
    const k = posAt(e), tip = seek.querySelector(".tip");
    tip.textContent = fmt(k * (video.duration || 0));
    tip.style.left = Math.max(24, Math.min(seek.clientWidth - 24, k * seek.clientWidth)) + "px";
    if (seek.classList.contains("drag")) video.currentTime = k * (video.duration || 0);
  });
  seek.addEventListener("pointerdown", (e) => {
    seek.setPointerCapture(e.pointerId); seek.classList.add("drag");
    video.currentTime = posAt(e) * (video.duration || 0); updateTime();
  });
  seek.addEventListener("pointerup", () => seek.classList.remove("drag"));

  // Своё видео — перетаскиванием в окно
  let dragDepth = 0;
  app.addEventListener("dragenter", (e) => { e.preventDefault(); dragDepth++; app.classList.add("dragging"); });
  app.addEventListener("dragover", (e) => e.preventDefault());
  app.addEventListener("dragleave", () => { if (--dragDepth <= 0) { dragDepth = 0; app.classList.remove("dragging"); } });
  app.addEventListener("drop", (e) => {
    e.preventDefault(); dragDepth = 0; app.classList.remove("dragging");
    addFiles(e.dataTransfer.files);
  });

  // Клавиши — когда мышь над окном или окно в фокусе
  let hovered = false;
  app.addEventListener("mouseenter", () => { hovered = true; });
  app.addEventListener("mouseleave", () => { hovered = false; });
  document.addEventListener("keydown", (e) => {
    if (!(hovered || document.activeElement === app || document.fullscreenElement === app)) return;
    if (e.target.matches && e.target.matches("input[type=range]") && (e.key.startsWith("Arrow"))) return;
    const k = e.key.toLowerCase();
    const actions = {
      " ": toggle, "k": toggle, "arrowleft": () => skip(-10), "arrowright": () => skip(10), "f": full, "а": full,
      "m": () => $("d-mute").click(), "ь": () => $("d-mute").click(),
      "arrowup": () => { setVolume(video.volume + 0.05); osd(t("volume").replace("{}", Math.round(video.volume * 100))); },
      "arrowdown": () => { setVolume(video.volume - 0.05); osd(t("volume").replace("{}", Math.round(video.volume * 100))); },
      "escape": () => panel.classList.remove("open"),
    };
    if (actions[k]) { e.preventDefault(); actions[k](); }
  });

  /* ---------- Полный экран: панель поверх видео, прячется вместе с курсором ---------- */
  const ICON_FULL = '<svg viewBox="0 0 24 24"><path d="M4 9V5a1 1 0 011-1h4M15 4h4a1 1 0 011 1v4M20 15v4a1 1 0 01-1 1h-4M9 20H5a1 1 0 01-1-1v-4"/></svg>';
  const ICON_EXIT = '<svg viewBox="0 0 24 24"><path d="M9 4v4a1 1 0 01-1 1H4M20 9h-4a1 1 0 01-1-1V4M15 20v-4a1 1 0 011-1h4M4 15h4a1 1 0 011 1v4"/></svg>';
  function updateFullButton() {
    const on = app.classList.contains("fs");
    const btn = $("d-full");
    btn.innerHTML = on ? ICON_EXIT : ICON_FULL;
    btn.dataset.dtTitle = on ? "exit_full" : "full";
    btn.title = t(btn.dataset.dtTitle);
    btn.setAttribute("aria-label", btn.title);
  }
  const HIDE_MS = 3000;
  let idleTimer = 0, overControls = false;
  const controls = app.querySelector(".app-controls");
  function wake() {
    app.classList.remove("idle");
    clearTimeout(idleTimer);
    if (!app.classList.contains("fs")) return;
    idleTimer = setTimeout(() => {
      // На паузе и пока мышь над панелью — не прячем
      if (!video.paused && !overControls) app.classList.add("idle");
    }, HIDE_MS);
  }
  document.addEventListener("fullscreenchange", () => {
    const on = document.fullscreenElement === app;
    app.classList.toggle("fs", on);
    if (on) panel.classList.remove("open");
    updateFullButton();
    wake();
    layout();
  });
  app.addEventListener("pointermove", wake);
  app.addEventListener("pointerdown", wake);
  controls.addEventListener("pointerenter", () => { overControls = true; wake(); });
  controls.addEventListener("pointerleave", () => { overControls = false; wake(); });
  video.addEventListener("pause", wake);
  video.addEventListener("play", wake);
  document.addEventListener("keydown", () => { if (app.classList.contains("fs")) wake(); });

  /* ---------- Настройки ---------- */
  function applySettings() {
    app.classList.remove("theme-gradient", "theme-dark", "theme-light");
    app.classList.add("theme-" + settings.theme);
    panel.querySelectorAll("[data-demo-theme]").forEach((b) => b.setAttribute("aria-pressed", b.dataset.demoTheme === settings.theme));
    $("d-cas").value = settings.sharpness;
    fillSlider($("d-cas"));
    $("d-cas-out").textContent = settings.sharpness ? settings.sharpness + "%" : t("off");
    $("d-deband").checked = settings.deband;
    updatePictureMode(); sampleColors(); save();
  }
  $("d-settings").addEventListener("click", (e) => { e.stopPropagation(); panel.classList.toggle("open"); });
  $("d-panel-close").addEventListener("click", () => panel.classList.remove("open"));
  panel.addEventListener("click", (e) => e.stopPropagation());
  app.addEventListener("click", () => panel.classList.remove("open"));
  panel.querySelectorAll("[data-demo-theme]").forEach((b) => b.addEventListener("click", () => {
    settings.theme = b.dataset.demoTheme; applySettings();
  }));
  $("d-cas").addEventListener("input", (e) => { settings.sharpness = +e.target.value; applySettings(); });
  $("d-deband").addEventListener("change", (e) => { settings.deband = e.target.checked; applySettings(); });
  if (!gl) {
    $("d-cas").disabled = true; $("d-deband").disabled = true;
    $("d-gl-note").hidden = false;
  }

  /* ---------- Язык ---------- */
  function setLang(l) {
    lang = DT[l] ? l : "ru";
    app.querySelectorAll("[data-dt]").forEach((el) => { el.textContent = t(el.dataset.dt); });
    app.querySelectorAll("[data-dt-title]").forEach((el) => { el.title = t(el.dataset.dtTitle); el.setAttribute("aria-label", t(el.dataset.dtTitle)); });
    const hint = document.getElementById("d-hint");
    if (hint) hint.innerHTML = t("hint");
    renderQueue();
    if (queue[current]) $("d-title").textContent = nameOf(queue[current]);
    if (unsupportedFile) $("d-msg-text").textContent = t("unsupported").replace("{}", unsupportedFile);
    setPlaying(!video.paused);
    applySettings();
  }
  window.lucentDemo = { setLang };

  /* ---------- Старт: первый ролик, сам играет без звука, когда окно видно ---------- */
  setVolume(0.7);
  video.muted = true;   // сам играть без звука браузер разрешает; звук — с первым нажатием
  $("d-mute").innerHTML = volumeIcon();
  load(0, false);
  setLang(document.documentElement.lang || "ru");
  if ("IntersectionObserver" in window) {
    new IntersectionObserver((entries) => {
      for (const en of entries) {
        if (en.isIntersecting) { if (video.paused && !userStarted) start(); }
        else if (!userStarted && !video.paused) video.pause();
      }
    }, { threshold: 0.4 }).observe(app);
  }
})();
