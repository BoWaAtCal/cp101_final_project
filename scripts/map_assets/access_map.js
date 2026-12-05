// Behaviour for the access map (scripts/make_access_map.py). The Python script fills in
// __MAP__ (the Leaflet map variable) and __DATA__ (all layers and numbers).
// Layout and icons match the rising-water map (flood_explorer.js).
window.addEventListener("load", function () {
  const map = __MAP__;
  const D = __DATA__;
  const keys = D.keys;  // ["base", "en"]: King Tide alone, King Tide + El Nino

  // ------------------------------------------------------------ state
  const state = {
    i: 0,                 // 0 = base level, 1 = El Nino level
    mode: "fire",         // color homes by fire-station or hospital access
    worseOnly: false,     // show only homes whose access gets worse with El Nino
    show: { flood: true, homes: true, olu: true, facilities: true },
  };
  const key = () => keys[state.i];
  const ft = () => D.levels[state.i];

  [["floodPane", 420], ["homesPane", 430], ["olusPane", 440]]
    .forEach(([name, z]) => { map.createPane(name).style.zIndex = z; });
  const fmt = (x) => Math.round(x).toLocaleString();

  // ------------------------------------------------------------ colors
  const FIRE = [
    { color: "#9e9e9e", label: `Within ${D.bench} min` },
    { color: "#f57c00", label: `More than ${D.bench} min` },
    { color: "#c62828", label: "Cut off (no road route)" },
  ];
  const HOSP = [
    { color: "#bdbdbd", label: `Under ${D.hosp_bins[0]} min` },
    { color: "#fdae6b", label: `${D.hosp_bins[0]}–${D.hosp_bins[1]} min` },
    { color: "#e6550d", label: `${D.hosp_bins[1]}–${D.hosp_bins[2]} min` },
    { color: "#7f2704", label: `${D.hosp_bins[2]}+ min` },
    { color: "#c62828", label: "Cut off (no road route)" },
  ];
  const minutes = (p, k) => (state.mode === "fire" ? (k === "base" ? p.f0 : p.f1) : (k === "base" ? p.h0 : p.h1));
  function classOf(p, k) {
    const t = minutes(p, k);
    if (state.mode === "fire") return t === null ? 2 : t > D.bench ? 1 : 0;
    if (t === null) return 4;
    return D.hosp_bins.filter((b) => t >= b).length;
  }
  const scale = () => (state.mode === "fire" ? FIRE : HOSP);
  // "worse" = the class goes up (e.g. within 4 min -> beyond, or anything -> cut off)
  const getsWorse = (p) => classOf(p, "en") > classOf(p, "base") ||
    (state.mode === "hosp" && p.h0 !== null && p.h1 !== null && p.h1 - p.h0 >= 1);

  // ------------------------------------------------------------ layers
  const flood = {};
  keys.forEach((k) => {
    flood[k] = L.geoJSON(D.flood[k], {
      pane: "floodPane", interactive: false,
      style: { color: "#1f5fa8", weight: 0.6, fillColor: "#3b8bd9", fillOpacity: 0.35 },
    });
  });

  const homes = L.geoJSON(D.blocks, {
    pane: "homesPane",
    pointToLayer: (f, latlng) => L.circleMarker(latlng, {
      pane: "homesPane",  // above the flood fill (pointToLayer doesn't inherit the pane)
      radius: Math.min(7, 2 + Math.sqrt(f.properties.p) / 3), weight: 0, fillOpacity: 0.85,
    }),
    onEachFeature: (f, lyr) => lyr.bindTooltip(() => homeTip(f.properties), { sticky: true }),
  });
  function homeStyle(f) {
    const p = f.properties;
    const hide = state.worseOnly && !getsWorse(p);
    return { fillColor: scale()[classOf(p, key())].color, fillOpacity: hide ? 0 : 0.85 };
  }
  function homeTip(p) {
    const t = (v) => (v === null ? '<span style="color:#c62828">no route</span>' : `${v.toFixed(1)} min`);
    return `<b>Census block ${p.id}</b> (${p.z})<br>About ${fmt(p.p)} residents<br>
      <table class="fe-tip">
        <tr><td></td><td>${D.levels[0]} ft</td><td>${D.levels[1]} ft</td></tr>
        <tr><td>Nearest fire station</td><td>${t(p.f0)}</td><td>${t(p.f1)}</td></tr>
        <tr><td>Nearest hospital ER</td><td>${t(p.h0)}</td><td>${t(p.h1)}</td></tr>
      </table>`;
  }

  const olu = L.geoJSON(D.olu, {
    pane: "olusPane",
    style: { color: "#333", weight: 1.2, fill: true, fillOpacity: 0, dashArray: "4 3" },
    onEachFeature: (f, lyr) => lyr.bindPopup(() => oluPopup(f.properties)),
  });
  function oluPopup(p) {
    const k = key();
    return `<div class="fe-panel" style="box-shadow:none;padding:0">
      <h3>${p.olu_name}</h3><div>At <b>${ft()} ft</b>, residents near the flood:</div>
      <table>
        <tr><td>Near the flood (study area)</td><td>${fmt(p.people)}</td></tr>
        <tr><td>Fire station &gt; ${D.bench} min</td><td>${fmt(p["beyond@" + k])}</td></tr>
        <tr><td>Cut off from fire stations</td><td>${fmt(p["noroute@" + k])}</td></tr>
        <tr><td><b>Lose fire access with El Niño</b></td><td><b>${fmt(p.lose)}</b></td></tr>
      </table></div>`;
  }

  // Hospitals and fire stations: same icons as the rising-water map.
  const ICON = {
    hospital: '<svg viewBox="0 0 20 20"><rect x="1" y="1" width="18" height="18" rx="4" fill="#fff" stroke="#b71c1c" stroke-width="1.5"/>' +
      '<path d="M8 4h4v4h4v4h-4v4H8v-4H4V8h4z" fill="#d32f2f"/></svg>',
    fire: '<svg viewBox="0 0 20 20"><rect x="1" y="1" width="18" height="18" rx="4" fill="#e65100" stroke="#7f2704" stroke-width="1"/>' +
      '<path d="M10 3.5c.6 2.6 3.8 4 3.8 7.4A3.8 3.8 0 0 1 6.2 11c0-1.6.8-2.6 1.6-3.4.1 1.2.6 2 1.4 2.3C9 8 8.9 5.8 10 3.5z" fill="#fff"/></svg>',
    cross: '<svg viewBox="0 0 20 20"><path d="M3 3L17 17M17 3L3 17" stroke="#fff" stroke-width="5" stroke-linecap="round"/>' +
      '<path d="M3 3L17 17M17 3L3 17" stroke="#c62828" stroke-width="2.6" stroke-linecap="round"/></svg>',
  };
  // flood_from: 0 = flooded at the base level already, 1 = only with El Nino, null = dry
  const isFlooded = (p) => p.flood_from !== null && p.flood_from <= state.i;
  const kindOf = (p) => (p.kind === "Fire station" ? "fire" : "hospital");
  function facilityIcon(p, wet) {
    const size = wet ? 26 : 15;
    return L.divIcon({ className: "fe-fac" + (wet ? " fe-fac-wet" : ""), iconSize: [size, size],
      html: ICON[kindOf(p)] + (wet ? ICON.cross : "") });
  }
  const facilities = L.geoJSON(D.facilities, {
    pointToLayer: (f, latlng) => L.marker(latlng, { icon: facilityIcon(f.properties, false), keyboard: false }),
    onEachFeature: (f, lyr) => lyr.bindTooltip(() => {
      const p = f.properties;
      return `<b>${p.name}</b><br>${p.kind}${p.city ? ", " + p.city : ""}<br>` +
        (isFlooded(p) ? `<span style="color:#c62828"><b>Under water at ${ft()} ft</b> (not used in the routing)</span>`
          : "Dry at this water level");
    }),
  });
  function updateFacilities() {
    facilities.eachLayer((lyr) => {
      const wet = isFlooded(lyr.feature.properties);
      if (lyr._wet === wet) return;
      lyr._wet = wet;
      lyr.setIcon(facilityIcon(lyr.feature.properties, wet));
      lyr.setZIndexOffset(wet ? 1000 : 0);
    });
  }

  const notes = D.annotations.map((a) => ({
    minFt: Number(a.min_ft),
    marker: L.circleMarker([a.lat, a.lon], { radius: 4, color: "#222", fillOpacity: 1 })
      .bindTooltip(`<div class="fe-annotation"><b>${a.title}</b>${a.text}</div>`,
        { permanent: true, direction: "right", offset: [8, 0] }),
  }));

  // ------------------------------------------------------------ controls
  L.control.zoom({ position: "bottomright" }).addTo(map);

  const menu = L.control({ position: "topleft" });
  menu.onAdd = function () {
    const div = L.DomUtil.create("div", "fe-panel");
    div.innerHTML = `
      <h3>Layers</h3>
      <label><input type="checkbox" data-layer="flood" checked>
        <span class="fe-swatch" style="background:#3b8bd9;opacity:.6"></span>Flood zone</label>
      <label><input type="checkbox" data-layer="homes" checked>Homes near the flood, colored by</label>
      <select id="fe-mode">
        <option value="fire">drive time to the nearest fire station</option>
        <option value="hosp">drive time to the nearest hospital ER</option>
      </select>
      <div class="fe-legend" id="fe-legend"></div>
      <label style="margin-left:20px"><input type="checkbox" id="fe-worse">Only homes El Niño makes worse</label>
      <label><input type="checkbox" data-layer="olu" checked>Shoreline zones (click for numbers)</label>
      <label><input type="checkbox" data-layer="facilities" checked>Hospitals and fire stations</label>
      <div class="fe-legend fe-fac-legend">
        <div><i class="fe-fac">${ICON.hospital}</i>Hospital with an ER</div>
        <div><i class="fe-fac">${ICON.fire}</i>Fire station</div>
        <div class="fe-fac-row"><i class="fe-fac fe-fac-wet">${ICON.fire + ICON.cross}</i><div class="fe-fac-text">Red X: under water at the
          current level, so routes skip it</div></div>
      </div>`;
    L.DomEvent.disableClickPropagation(div);
    L.DomEvent.disableScrollPropagation(div);
    div.querySelectorAll("input[data-layer]").forEach((box) =>
      box.addEventListener("change", () => { state.show[box.dataset.layer] = box.checked; render(); }));
    div.querySelector("#fe-mode").addEventListener("change", (e) => { state.mode = e.target.value; render(); });
    div.querySelector("#fe-worse").addEventListener("change", (e) => { state.worseOnly = e.target.checked; render(); });
    return div;
  };
  menu.addTo(map);

  function drawLegend() {
    document.getElementById("fe-legend").innerHTML = scale()
      .map((c) => `<div><span style="background:${c.color};border-radius:50%"></span>${c.label}</div>`).join("");
  }

  const stats = L.control({ position: "topright" });
  stats.onAdd = function () {
    this._div = L.DomUtil.create("div", "fe-panel fe-stats");
    L.DomEvent.disableClickPropagation(this._div);
    return this._div;
  };
  stats.update = function () {
    const k = key(), t = D.totals[k], c = D.totals.change, f = t.fire;
    const pct = (x) => (c.study_people ? ` (${Math.round(100 * x / c.study_people)}%)` : "");
    const loseRows = Object.entries(D.groups).filter(([g]) => g !== "people")
      .map(([g, name]) => `<tr><td>&nbsp;&nbsp;${name}</td><td>${fmt(c.lose_fire[g])}</td></tr>`).join("");
    this._div.innerHTML = `
      <div class="fe-level">${ft()} ft</div>
      <div class="fe-level-label">${D.labels[k]}</div>
      <table>
        <tr><td>Residents near the flood</td><td>${fmt(c.study_people)}</td></tr>
        <tr><td colspan="2"><b>Nearest fire station</b></td></tr>
        <tr><td>&nbsp;&nbsp;Within ${D.bench} min</td><td>${fmt(f.within.people)}${pct(f.within.people)}</td></tr>
        <tr><td>&nbsp;&nbsp;More than ${D.bench} min</td><td>${fmt(f.beyond.people)}${pct(f.beyond.people)}</td></tr>
        <tr><td>&nbsp;&nbsp;Cut off</td><td>${fmt(f.no_route.people)}${pct(f.no_route.people)}</td></tr>
        <tr><td colspan="2"><b>Nearest hospital ER</b></td></tr>
        <tr><td>&nbsp;&nbsp;More than 30 min</td><td>${fmt(t.hosp_over_30)}</td></tr>
        <tr><td>&nbsp;&nbsp;Cut off</td><td>${fmt(t.hosp_no_route)}</td></tr>
      </table>
      <div class="fe-change">
        <b>El Niño (${D.levels[0]} → ${D.levels[1]} ft)</b>
        <table>
          <tr><td>Lose fire-station access*</td><td>${fmt(c.lose_fire.people)}</td></tr>${loseRows}
          <tr><td>Extra minutes to a hospital (90% of people)</td><td>≤ ${c.hosp_p90_added}</td></tr>
        </table>
      </div>
      <div class="fe-note">*Pushed past ${D.bench} min or cut off. Free-flow drive times, no traffic;
        groups overlap. Ambulances may not start at the nearest station.</div>`;
  };
  stats.addTo(map);

  // Bottom center: two-step water slider + play (toggles between the levels)
  const slider = L.DomUtil.create("div", "fe-panel fe-slider", map.getContainer());
  slider.innerHTML = `
    <div class="fe-slider-row">
      <button class="fe-play" title="Play">&#9654;</button>
      <input type="range" min="0" max="1" step="1" value="0">
    </div>
    <div class="fe-ticks">${keys.map((k, j) => `<span>${D.levels[j]} ft<em>${D.labels[k]}</em></span>`).join("")}</div>`;
  L.DomEvent.disableClickPropagation(slider);
  L.DomEvent.disableScrollPropagation(slider);
  const range = slider.querySelector("input");
  const play = slider.querySelector(".fe-play");
  range.addEventListener("input", () => { stop(); state.i = Number(range.value); render(); });
  let timer = null;
  function stop() { clearInterval(timer); timer = null; play.innerHTML = "&#9654;"; }
  play.addEventListener("click", () => {
    if (timer) return stop();
    play.innerHTML = "&#10074;&#10074;";
    state.i = 1 - state.i; render();
    timer = setInterval(() => { state.i = 1 - state.i; render(); }, 1600);  // flip back and forth
  });

  // ------------------------------------------------------------ draw
  function toggle(lyr, on) {
    if (on && !map.hasLayer(lyr)) lyr.addTo(map);
    if (!on && map.hasLayer(lyr)) map.removeLayer(lyr);
  }
  function render() {
    range.value = state.i;
    keys.forEach((k) => toggle(flood[k], state.show.flood && k === key()));
    toggle(homes, state.show.homes);
    homes.setStyle(homeStyle);
    toggle(olu, state.show.olu);
    toggle(facilities, state.show.facilities);
    updateFacilities();
    notes.forEach((n) => toggle(n.marker, Number(ft()) >= n.minFt));
    drawLegend();
    stats.update();
  }
  render();
});
