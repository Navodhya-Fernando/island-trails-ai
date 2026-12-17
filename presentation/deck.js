// Island Trails AI deck: backdrop, slide keys and fullscreen, shared by every slide page.
// <body data-prev="..." data-next="..."> sets where ← and → go.
(function () {
  const slide = document.querySelector(".slide");
  const LAND = `<svg class="land" viewBox="0 0 800 150" preserveAspectRatio="xMidYMax slice" aria-hidden="true"><rect x="0" y="118" width="800" height="32" fill="#3f9a92" opacity=".55"/><path d="M0 132 q25 -6 50 0 t50 0 t50 0 t50 0 t50 0 t50 0 t50 0 t50 0 t50 0 t50 0 t50 0 t50 0 t50 0 t50 0 t50 0 t50 0" stroke="#0b3d40" stroke-width="2" fill="none" opacity=".7"/><path d="M120 120 C130 70 160 52 210 50 L270 52 C300 56 310 90 318 120Z" fill="#3f9a92"/><rect x="397.0" y="112" width="86" height="8" fill="#0b3d40"/><path d="M405.0 112 A35.0 33.25 0 0 1 475.0 112Z" fill="#0b3d40"/><rect x="431.6" y="68.75" width="16.8" height="11" fill="#0b3d40"/><path d="M434.4 68.75 L440 30.25 L445.6 68.75Z" fill="#0b3d40"/><path d="M700 150 Q692.8 96.0 676 60" stroke="#0b3d40" stroke-width="4" fill="none" stroke-linecap="round"/><path d="M676 60 q-13.0 0 -26 10" stroke="#0b3d40" stroke-width="3" fill="none" stroke-linecap="round"/><path d="M676 60 q-9.0 8 -18 18" stroke="#0b3d40" stroke-width="3" fill="none" stroke-linecap="round"/><path d="M676 60 q12.0 -2 24 8" stroke="#0b3d40" stroke-width="3" fill="none" stroke-linecap="round"/><path d="M676 60 q9.0 8 18 18" stroke="#0b3d40" stroke-width="3" fill="none" stroke-linecap="round"/><path d="M676 60 q-3.0 10 -6 20" stroke="#0b3d40" stroke-width="3" fill="none" stroke-linecap="round"/><path d="M676 60 q4.0 -16 8 -6" stroke="#0b3d40" stroke-width="3" fill="none" stroke-linecap="round"/><path d="M676 60 q-6.0 -14 -12 -4" stroke="#0b3d40" stroke-width="3" fill="none" stroke-linecap="round"/><path d="M750 150 Q746.4 108.0 738 80" stroke="#0b3d40" stroke-width="4" fill="none" stroke-linecap="round"/><path d="M738 80 q-13.0 0 -26 10" stroke="#0b3d40" stroke-width="3" fill="none" stroke-linecap="round"/><path d="M738 80 q-9.0 8 -18 18" stroke="#0b3d40" stroke-width="3" fill="none" stroke-linecap="round"/><path d="M738 80 q12.0 -2 24 8" stroke="#0b3d40" stroke-width="3" fill="none" stroke-linecap="round"/><path d="M738 80 q9.0 8 18 18" stroke="#0b3d40" stroke-width="3" fill="none" stroke-linecap="round"/><path d="M738 80 q-3.0 10 -6 20" stroke="#0b3d40" stroke-width="3" fill="none" stroke-linecap="round"/><path d="M738 80 q4.0 -16 8 -6" stroke="#0b3d40" stroke-width="3" fill="none" stroke-linecap="round"/><path d="M738 80 q-6.0 -14 -12 -4" stroke="#0b3d40" stroke-width="3" fill="none" stroke-linecap="round"/></svg>`;
  slide.insertAdjacentHTML("afterbegin",
    '<div class="wall"></div><div class="rays"></div><div class="sun"></div>' + LAND + '<div class="hint" id="hint"></div>');
  const { prev, next } = document.body.dataset;
  let t;
  function hint(text) {
    const h = document.getElementById("hint");
    h.textContent = text; h.classList.add("show");
    clearTimeout(t); t = setTimeout(() => h.classList.remove("show"), 2200);
  }
  function go(direction) {
    const target = direction === "next" ? next : prev;
    const edge = direction === "next" ? "This is the last slide" : "This is the first slide";
    if (window.deckStep && window.deckStep(direction)) return;   // a slide with steps uses the key first
    if (target) location.href = target; else hint(edge);
  }
  document.addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const k = e.key;
    if (k === "ArrowRight" || k === "PageDown" || k === " ") { e.preventDefault(); go("next"); }
    else if (k === "ArrowLeft" || k === "PageUp") { e.preventDefault(); go("prev"); }
    else if (k === "f" || k === "F") {
      if (document.fullscreenElement) document.exitFullscreen();
      else document.documentElement.requestFullscreen?.().catch(() => {});
    }
  });
  const foot = slide.querySelector(".foot");
  if (foot) {
    foot.insertAdjacentHTML("afterbegin",
      '<button type="button" class="pg" aria-label="Previous slide">‹</button><button type="button" class="pg" aria-label="Next slide">›</button>');
    const [b1, b2] = foot.querySelectorAll(".pg");
    b1.onclick = () => go("prev");
    b2.onclick = () => go("next");
  }
  slide.focus();
})();
