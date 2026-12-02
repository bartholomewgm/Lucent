/* Новогодний снег на сайте: холст поверх страницы (клики проходят насквозь) и кнопка-снежинка в шапке.
   По умолчанию — с 1 декабря по 14 января; выбор посетителя запоминается. */
(function () {
  const button = document.getElementById("snow-toggle");
  const canvas = document.createElement("canvas");
  canvas.className = "snow";
  canvas.setAttribute("aria-hidden", "true");
  document.body.appendChild(canvas);
  const ctx = canvas.getContext("2d");

  const now = new Date();
  const season = now.getMonth() === 11 || (now.getMonth() === 0 && now.getDate() <= 14);
  const calm = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
  let saved = null;
  try { saved = localStorage.getItem("snow"); } catch (e) {}
  let on = saved === null ? season && !calm : saved === "on";

  let flakes = [], w = 0, h = 0, dpr = 1, frame = 0, last = 0;

  function resize() {
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    const oldW = w, oldH = h;
    w = innerWidth; h = innerHeight;
    // Окно поменяло размер — снежинки растягиваем на новую ширину; если раньше размера
    // не было (страница грузилась в скрытой вкладке), раскидываем заново, а не у края
    for (const f of flakes) {
      f.x = oldW > 0 ? f.x * (w / oldW) : Math.random() * w;
      if (oldH <= 0) f.y = Math.random() * h;
    }
    canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.fillStyle = "#fff";   // смена размера холста сбрасывает и цвет — снежинки становились чёрными
    // Плотность — от площади экрана: на телефоне снежинок меньше
    const count = Math.round(Math.min(160, Math.max(45, (w * h) / 11000)));
    while (flakes.length < count) flakes.push(makeFlake(true));
    flakes.length = count;
  }

  function makeFlake(anywhere) {
    const r = Math.random() * 2.4 + 0.8;                   // радиус: ближе — крупнее и быстрее
    return {
      x: Math.random() * w,
      y: anywhere ? Math.random() * h : -10,
      r,
      speed: 18 + r * 16 + Math.random() * 10,             // пикселей в секунду
      sway: Math.random() * 0.9 + 0.3,                     // размах покачивания
      phase: Math.random() * Math.PI * 2,
      alpha: 0.35 + Math.random() * 0.5,
    };
  }

  function tick(time) {
    frame = requestAnimationFrame(tick);
    const dt = Math.min(0.05, (time - (last || time)) / 1000);
    last = time;
    ctx.clearRect(0, 0, w, h);
    const wind = Math.sin(time / 7000) * 12;               // медленный общий ветер
    for (const f of flakes) {
      f.phase += dt * f.sway;
      f.y += f.speed * dt;
      f.x += (Math.sin(f.phase) * 14 * f.sway + wind) * dt;
      if (f.y > h + 10) Object.assign(f, makeFlake(false));
      if (f.x < -10) f.x = w + 10; else if (f.x > w + 10) f.x = -10;
      ctx.globalAlpha = f.alpha;
      ctx.beginPath();
      ctx.arc(f.x, f.y, f.r, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  function start() {
    if (frame) return;
    resize();
    ctx.fillStyle = "#fff";
    last = 0;
    frame = requestAnimationFrame(tick);
  }
  function stop() {
    cancelAnimationFrame(frame);
    frame = 0;
    ctx.clearRect(0, 0, w, h);
  }

  function apply() {
    canvas.style.display = on ? "" : "none";
    button.setAttribute("aria-pressed", on);
    if (on && !document.hidden) start(); else stop();
  }

  button.addEventListener("click", () => {
    on = !on;
    try { localStorage.setItem("snow", on ? "on" : "off"); } catch (e) {}
    apply();
  });
  addEventListener("resize", () => { if (frame) resize(); });
  // Вкладка в фоне — снег замирает, не тратит процессор
  document.addEventListener("visibilitychange", () => { if (on) { document.hidden ? stop() : start(); } });
  apply();
})();
