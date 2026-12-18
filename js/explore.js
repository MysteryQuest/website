(() => {
  const $ = id => document.getElementById(id);
  const isMap = document.body.dataset.view === "map";
  const params = new URLSearchParams(location.search);
  const search = $("search");
  search.value = params.get("q") || "";
  let rows = [], matches = [], position = 0, map, layer;
  const coord = r => [r.latitude, r.longitude].every(v => v != null && String(v).trim() && Number.isFinite(Number(v))) &&
    Math.abs(r.latitude) <= 90 && Math.abs(r.longitude) <= 180;
  const detail = r => "detail.html?id=" + encodeURIComponent(r.d1_id);
  const add = (host, tag, text, style = "") => {
    const el = document.createElement(tag);
    el.className = style;
    el.textContent = text;
    host.append(el);
    return el;
  };
  function controls() {
    $("previous").disabled = position === 0;
    $("next").disabled = position + 1 >= matches.length;
    $("count").textContent = matches.length ? (position + 1) + " of " + matches.length : "No matches. Try another name or place.";
  }
  function select(index, focus = false) {
    position = index;
    controls();
    const card = $("record");
    card.replaceChildren();
    const row = matches[index];
    if (!row) return;
    add(card, "p", [row.event_type, row.location, row.date].filter(Boolean).join(" · "), "meta");
    add(card, "h2", row.name);
    add(card, "p", String(row.description || "").slice(0, 450));
    const links = add(card, "div", "", "actions");
    add(links, "a", "Read the record →", "action").href = detail(row);
    if (!isMap && coord(row)) add(links, "a", "Locate on map", "action action-secondary").href =
      "map.html?id=" + encodeURIComponent(row.d1_id);
    const request = add(links, "button", "Request more research", "action action-secondary");
    request.onclick = async () => {
      request.disabled = true;
      try {
        const response = await fetch(UnverifiedData.eventsUrl + "/" + encodeURIComponent(row.d1_id) + "/deep-dive-vote",
          {method:"POST", headers:{"Content-Type":"application/json"}, body:"{}"});
        if (!response.ok) throw Error();
        const result = await response.json();
        request.textContent = "Requested · " + result.deep_dive_count;
      } catch {
        request.textContent = "Request failed. Retry";
        request.disabled = false;
      }
    };
    UnverifiedCommunity.mount({host:add(card, "div", ""), type:"event", id:row.d1_id});
    if (focus && map) map.setView([row.latitude, row.longitude], 8);
  }
  function filter(initial = false) {
    const q = search.value.trim().toLowerCase();
    matches = rows.filter(r => [r.name,r.location,r.event_type,r.date].join(" ").toLowerCase().includes(q) &&
      (!$("type").value || r.event_type === $("type").value));
    $("list").href = "archive.html?q=" + encodeURIComponent(search.value);
    if (map) {
      layer.clearLayers();
      matches.forEach((r,i) => {
        const label = document.createElement("span");
        label.textContent = r.name;
        L.circleMarker([r.latitude,r.longitude], {radius:6,color:"#073d34",weight:1,fillColor:"#22d899",fillOpacity:.8})
          .addTo(layer).bindTooltip(label).on("click", () => select(i));
      });
      if (matches.length) map.fitBounds(layer.getBounds(), {padding:[16,16], maxZoom:9});
    }
    const requested = initial ? matches.findIndex(r => r.d1_id === params.get("id")) : -1;
    select(Math.max(requested,0), requested >= 0);
  }
  $("filters").onsubmit = e => {e.preventDefault();filter();};
  $("type").onchange = () => filter();
  $("previous").onclick = () => select(position - 1,true);
  $("next").onclick = () => select(position + 1,true);
  $("shuffle").onclick = () => {
    if (matches.length > 1) select((position + 1 + Math.floor(Math.random() * (matches.length - 1))) % matches.length,true);
  };
  async function load() {
    try {
      rows = (await UnverifiedData.loadEvents()).filter(r => r.d1_id && (!isMap || coord(r)));
      $("type").length = 1;
      for (const t of [...new Set(rows.map(r => r.event_type).filter(Boolean))].sort()) $("type").add(new Option(t,t));
      if (isMap && window.L && !map) {
        map = L.map("map",{preferCanvas:true,scrollWheelZoom:false}).setView([20,0],2);
        L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
          attribution:'© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
        }).addTo(map);
        layer = L.featureGroup().addTo(map);
      } else if (isMap && !window.L) $("map").textContent = "Map unavailable. Use the records below.";
      filter(true);
    } catch {
      $("count").textContent = "Could not load evidence.";
      add($("count"),"button","Retry","action").onclick = load;
    }
  }
  load();
})();
