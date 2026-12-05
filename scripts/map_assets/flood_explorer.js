// Behaviour for the rising-water map. make_flood_explorer.py fills in
// __MAP__ (the Leaflet map variable) and __DATA__ (all layers and numbers).
// Runs on page load, after folium has created the map.
window.addEventListener("load", function () {
  const map = __MAP__;
  const D = __DATA__;
  const levels = D.levels.map((lv) => String(lv));  // "0", "0.5", ... "2.5"

  // ------------------------------------------------------------ state
  const state = {
    i: 0,                       // index into levels
    colorBy: "people",
    show: { flood: true, residents: true, roads: false, trail: false, olu: true, facilities: true },
  };
  const level = () => levels[state.i];

  // Draw order: block groups at the bottom, then water, then lines, then points.
  [["bgPane", 410], ["floodPane", 420], ["linePane", 430], ["olusPane", 440], ["pointPane", 450]]
    .forEach(([name, z]) => { map.createPane(name).style.zIndex = z; });

  const fmt = (x) => Math.round(x).toLocaleString();
  const ORANGES = ["#fdd0a2", "#fdae6b", "#fd8d3c", "#e6550d", "#a63603"];
  function colorFor(v, breaks) {
    let c = 0;
    while (c < breaks.length && v >= breaks[c]) c++;
    return ORANGES[c];
  }

  // ------------------------------------------------------------ layers, one per water level
  const layers = { flood: {}, residents: {}, roads: {}, trail: {} };
  levels.forEach((k) => {
    layers.flood[k] = L.geoJSON(D.flood[k], {
      pane: "floodPane", interactive: false,
      style: { color: "#1f5fa8", weight: 0.6, fillColor: "#3b8bd9", fillOpacity: 0.45 },
    });
    layers.residents[k] = L.geoJSON(D.block_groups[k], {
      pane: "bgPane",
      style: residentStyle,
      onEachFeature: (f, lyr) => lyr.bindTooltip(() => residentTip(f.properties), { sticky: true }),
    });
    layers.roads[k] = L.geoJSON(D.roads[k], {
      pane: "linePane", interactive: false, style: { color: "#c62828", weight: 2 },
    });
    layers.trail[k] = L.geoJSON(D.trail[k], {
      pane: "linePane", interactive: false, style: { color: "#1b7f3b", weight: 3 },
    });
  });

  function residentStyle(f) {
    return {
      color: "#7a4a1f", weight: 0.3, fillOpacity: 0.75,
      fillColor: colorFor(f.properties[state.colorBy], D.breaks[state.colorBy]),
    };
  }
  function residentTip(p) {
    const lines = Object.entries(D.groups)
      .map(([key, name]) => `${name}: <b>${fmt(p[key])}</b>`).join("<br>");
    return `<b>Block group ${p.GEOID}</b><br>${lines}<br>` +
      `<span style="color:#666">${Math.round(p.pct_flooded_people)}% of its ${fmt(p.pop)} residents</span>`;
  }

  // Shoreline zones: outline + popup with numbers at the current level.
  const olu = L.geoJSON(D.olu, {
    pane: "olusPane",
    style: { color: "#333", weight: 1.2, fill: true, fillOpacity: 0, dashArray: "4 3" },
    onEachFeature: (f, lyr) => lyr.bindPopup(() => oluPopup(f.properties)),
  });
  function oluPopup(p) {
    const k = level(), v = (name) => p[`${name}@${k}`] || 0;
    const rows = Object.entries(D.groups)
      .map(([key, name]) => `<tr><td>${name}</td><td>${fmt(v(key))}</td></tr>`).join("");
    return `<div class="fe-panel" style="box-shadow:none;padding:0">
      <h3>${p.olu_name}</h3><div>At <b>${k} ft</b> above normal high tide:</div>
      <table>${rows}
        <tr><td>Flooded land</td><td>${fmt(v("acres"))} acres</td></tr>
        <tr><td>Flooded roads</td><td>${v("road_mi").toFixed(1)} mi</td></tr>
        <tr><td>Flooded Bay Trail</td><td>${v("trail_mi").toFixed(1)} mi</td></tr>
      </table><div class="fe-note">Groups overlap, so they don't add up.</div></div>`;
  }

  // Hospitals and fire stations: small icons. Once the water reaches one, its icon is
  // crossed out and ringed, meaning "inside the flood at this level, likely out of service".
  const ICON = {
    hospital: '<svg viewBox="0 0 20 20"><rect x="1" y="1" width="18" height="18" rx="4" fill="#fff" stroke="#b71c1c" stroke-width="1.5"/>' +
      '<path d="M8 4h4v4h4v4h-4v4H8v-4H4V8h4z" fill="#d32f2f"/></svg>',
    fire: '<svg viewBox="0 0 20 20"><rect x="1" y="1" width="18" height="18" rx="4" fill="#e65100" stroke="#7f2704" stroke-width="1"/>' +
      '<path d="M10 3.5c.6 2.6 3.8 4 3.8 7.4A3.8 3.8 0 0 1 6.2 11c0-1.6.8-2.6 1.6-3.4.1 1.2.6 2 1.4 2.3C9 8 8.9 5.8 10 3.5z" fill="#fff"/></svg>',
    cross: '<svg viewBox="0 0 20 20"><path d="M3 3L17 17M17 3L3 17" stroke="#fff" stroke-width="5" stroke-linecap="round"/>' +
      '<path d="M3 3L17 17M17 3L3 17" stroke="#c62828" stroke-width="2.6" stroke-linecap="round"/></svg>',
  };
  const isFlooded = (p) => p.flood_from !== null && p.flood_from <= Number(level());
  const kindOf = (p) => (p.kind === "Fire station" ? "fire" : "hospital");
  function facilityIcon(p, wet) {
    const size = wet ? 26 : 15;
    return L.divIcon({
      className: "fe-fac" + (wet ? " fe-fac-wet" : ""),
      iconSize: [size, size],
      html: ICON[kindOf(p)] + (wet ? ICON.cross : ""),
    });
  }
  const facilities = L.geoJSON(D.facilities, {
    pointToLayer: (f, latlng) => L.marker(latlng, { icon: facilityIcon(f.properties, false), keyboard: false }),
    onEachFeature: (f, lyr) => lyr.bindTooltip(() => {
      const p = f.properties;
      return `<b>${p.name}</b><br>${p.kind}${p.city ? ", " + p.city : ""}<br>` +
        (isFlooded(p)
          ? `<span style="color:#c62828"><b>Inside the flood zone at ${level()} ft</b> (likely out of service)</span>`
          : "Dry at this water level");
    }),
  });
  function updateFacilities() {
    facilities.eachLayer((lyr) => {
      const wet = isFlooded(lyr.feature.properties);
      if (lyr._wet === wet) return;  // only redraw icons that changed
      lyr._wet = wet;
      lyr.setIcon(facilityIcon(lyr.feature.properties, wet));
      lyr.setZIndexOffset(wet ? 1000 : 0);
    });
  }

  // Explanatory labels from data/map_annotations.csv (empty until examples are picked).
  const notes = D.annotations.map((a) => ({
    minFt: Number(a.min_ft),
    marker: L.circleMarker([a.lat, a.lon], { radius: 4, color: "#222", fillOpacity: 1, pane: "pointPane" })
      .bindTooltip(`<div class="fe-annotation"><b>${a.title}</b>${a.text}</div>`,
        { permanent: true, direction: "right", offset: [8, 0] }),
  }));

  // ------------------------------------------------------------ controls
  L.control.zoom({ position: "bottomright" }).addTo(map);

  // Top left: overlay menu
  const menu = L.control({ position: "topleft" });
  menu.onAdd = function () {
    const div = L.DomUtil.create("div", "fe-panel");
    const opts = Object.entries(D.groups).map(([k, n]) => `<option value="${k}">${n}</option>`).join("");
    div.innerHTML = `
      <h3>Layers</h3>
      <label><input type="checkbox" data-layer="flood" checked>
        <span class="fe-swatch" style="background:#3b8bd9;opacity:.6"></span>Flood zone</label>
      <label><input type="checkbox" data-layer="residents" checked>
        Residents in the flood zone</label>
      <select id="fe-colorby">${opts}</select>
      <div class="fe-legend" id="fe-legend"></div>
      <label><input type="checkbox" data-layer="roads">
        <span class="fe-swatch" style="background:#c62828"></span>Flooded roads</label>
      <label><input type="checkbox" data-layer="trail">
        <span class="fe-swatch" style="background:#1b7f3b"></span>Flooded Bay Trail</label>
      <label><input type="checkbox" data-layer="olu" checked>
        Shoreline zones (click for numbers)</label>
      <label><input type="checkbox" data-layer="facilities" checked>
        Hospitals and fire stations</label>
      <div class="fe-legend fe-fac-legend">
        <div><i class="fe-fac">${ICON.hospital}</i>Hospital with an ER</div>
        <div><i class="fe-fac">${ICON.fire}</i>Fire station</div>
        <div class="fe-fac-row"><i class="fe-fac fe-fac-wet">${ICON.fire + ICON.cross}</i><div class="fe-fac-text">Red X: this site is under water
          at the current level (likely out of service)</div></div>
      </div>`;
    L.DomEvent.disableClickPropagation(div);
    L.DomEvent.disableScrollPropagation(div);
    div.querySelectorAll("input[data-layer]").forEach((box) =>
      box.addEventListener("change", () => { state.show[box.dataset.layer] = box.checked; render(); }));
    div.querySelector("#fe-colorby").addEventListener("change", (e) => {
      state.colorBy = e.target.value;
      Object.values(layers.residents).forEach((lyr) => lyr.setStyle(residentStyle));
      drawLegend();
    });
    return div;
  };
  menu.addTo(map);

  function drawLegend() {
    const b = D.breaks[state.colorBy];
    const edges = [0, ...b];
    document.getElementById("fe-legend").innerHTML = ORANGES.slice(0, b.length + 1).map((c, j) => {
      const label = j < b.length ? `${fmt(edges[j])}–${fmt(b[j])}` : `${fmt(b[b.length - 1])}+`;
      return `<div><span style="background:${c}"></span>${label} people</div>`;
    }).join("");
  }

  // Top right: Bay-wide numbers for the current level
  const stats = L.control({ position: "topright" });
  stats.onAdd = function () {
    this._div = L.DomUtil.create("div", "fe-panel fe-stats");
    L.DomEvent.disableClickPropagation(this._div);
    return this._div;
  };
  stats.update = function () {
    const k = level(), t = D.totals[k];
    const groupRows = Object.entries(D.groups).filter(([key]) => key !== "people")
      .map(([key, name]) => `<tr><td>&nbsp;&nbsp;${name}</td><td>${fmt(t[key])}</td></tr>`).join("");
    this._div.innerHTML = `
      <div class="fe-level">${k} ft</div>
      <div class="fe-level-label">${D.labels[k] || "above normal high tide (MHHW)"}</div>
      <table>
        <tr><td>Residents in flood zone</td><td>${fmt(t.people)}</td></tr>${groupRows}
        <tr><td>Flooded land</td><td>${fmt(t.acres)} acres</td></tr>
        <tr><td>Flooded roads</td><td>${t.road_mi.toFixed(1)} mi</td></tr>
        <tr><td>Flooded Bay Trail</td><td>${t.trail_mi.toFixed(1)} mi</td></tr>
        <tr><td>Fire stations flooded</td><td>${t.fire_flooded}</td></tr>
        <tr><td>Hospitals (ER) flooded</td><td>${t.hosp_flooded}</td></tr>
      </table>
      <div class="fe-note">Bay-wide totals. People are estimated by spreading each
        ${D.pop_unit}'s population evenly over its area; groups overlap.</div>`;
  };
  stats.addTo(map);

  // Bottom center: water-level slider + play button
  const slider = L.DomUtil.create("div", "fe-panel fe-slider", map.getContainer());
  const ticks = levels.map((k) =>
    `<span>${k} ft${D.labels[k] ? `<em>${D.labels[k]}</em>` : ""}</span>`).join("");
  slider.innerHTML = `
    <div class="fe-slider-row">
      <button class="fe-play" title="Play">&#9654;</button>
      <input type="range" min="0" max="${levels.length - 1}" step="1" value="0">
    </div>
    <div class="fe-ticks">${ticks}</div>`;
  L.DomEvent.disableClickPropagation(slider);
  L.DomEvent.disableScrollPropagation(slider);
  const range = slider.querySelector("input");
  const play = slider.querySelector(".fe-play");
  range.addEventListener("input", () => { stop(); state.i = Number(range.value); render(); });

  let timer = null;
  function stop() { clearInterval(timer); timer = null; play.innerHTML = "&#9654;"; }
  play.addEventListener("click", () => {
    if (timer) return stop();
    if (state.i === levels.length - 1) state.i = 0;  // replay from the start
    play.innerHTML = "&#10074;&#10074;";
    render();
    timer = setInterval(() => {
      if (state.i >= levels.length - 1) return stop();
      state.i += 1;
      render();
    }, 1400);
  });

  // ------------------------------------------------------------ draw
  function toggle(lyr, on) {
    if (on && !map.hasLayer(lyr)) lyr.addTo(map);
    if (!on && map.hasLayer(lyr)) map.removeLayer(lyr);
  }
  function render() {
    const k = level();
    range.value = state.i;
    ["flood", "residents", "roads", "trail"].forEach((name) =>
      levels.forEach((lv) => toggle(layers[name][lv], state.show[name] && lv === k)));
    toggle(olu, state.show.olu);
    toggle(facilities, state.show.facilities);
    updateFacilities();
    notes.forEach((n) => toggle(n.marker, Number(k) >= n.minFt));
    stats.update();
  }

  drawLegend();
  render();
});
