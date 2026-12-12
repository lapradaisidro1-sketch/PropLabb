const state = {
  data: null,
  tab: "picks",
  league: "ALL",
  day: "ALL",
  chip: "ALL",
  search: "",
  bankroll: Number(localStorage.getItem("proplab_bankroll") || 5000),
  slip: JSON.parse(localStorage.getItem("proplab_slip") || "[]"),
};

function fmtOdds(odds) {
  const n = Number(odds);
  if (Number.isNaN(n)) return "-110";
  return n > 0 ? `+${n}` : `${n}`;
}

function fmtMXN(val) {
  return `$${Number(val || 0).toLocaleString("es-MX", {
    minimumFractionDigits: 0,
    maximumFractionDigits: 0,
  })} MXN`;
}

function saveSlip() {
  localStorage.setItem("proplab_slip", JSON.stringify(state.slip));
  document.getElementById("slipCount").textContent = state.slip.length;
}

function toggleSlip(pickId) {
  const idx = state.slip.findIndex((p) => p.id === pickId);
  if (idx >= 0) {
    state.slip.splice(idx, 1);
  } else {
    const found = (state.data?.picks || []).find((p) => p.id === pickId);
    if (found) state.slip.push(found);
  }
  saveSlip();
  render();
}

function matchesCommonFilters(item) {
  if (state.league !== "ALL" && item.league !== state.league) return false;
  if (state.day !== "ALL" && String(item.day_offset) !== state.day) return false;
  if (state.search) {
    const q = state.search.toLowerCase();
    const hay = `${item.entity || ""} ${item.name || ""} ${item.matchup || ""} ${item.home_name || ""} ${item.away_name || ""} ${item.market || ""} ${item.selection || ""}`.toLowerCase();
    if (!hay.includes(q)) return false;
  }
  return true;
}

function filterPicks(list) {
  return list.filter((p) => {
    if (!matchesCommonFilters(p)) return false;
    if (state.chip === "REAL" && !p.real_odds) return false;
    if (state.chip === "PROP" && p.type !== "prop") return false;
    if (state.chip === "GAME" && p.type !== "game") return false;
    if (state.chip === "INJURY" && !p.has_injury_boost) return false;
    if (state.chip === "STREAK" && !p.is_streak_4) return false;
    return true;
  });
}

function renderPickCard(p) {
  const inSlip = state.slip.some((s) => s.id === p.id);
  const stakeMXN = Math.round((state.bankroll * (p.kelly_pct || 0)) / 100);
  const title = p.type === "prop" ? `${p.player_name} · ${p.selection}` : p.entity;

  let l5Html = "";
  if (p.type === "prop" && Array.isArray(p.l5_values)) {
    const bars = p.l5_values
      .map((v) => {
        const hit = p.side === "Over" ? v > p.line : v < p.line;
        return `<span class="l5-pill ${hit ? "l5-hit" : ""}">${v}</span>`;
      })
      .join("");
    l5Html = `
      <div style="display:flex;justify-content:space-between;align-items:center;font-size:0.76rem;color:var(--muted);">
        <span>Últimos 5 (${p.streak_hits}/${p.streak_sample}):</span>
        <div class="l5-bars">${bars}</div>
      </div>`;
  }

  return `
    <article class="card">
      <div class="card-top">
        <div style="display:flex;gap:5px;flex-wrap:wrap;">
          <span class="tag">${p.league} · ${p.day_label}</span>
          <span class="tag ${p.real_odds ? "tag-real" : ""}">${p.real_odds ? `✅ ${p.bookmaker}` : "📐 Modelo PropLab"}</span>
          ${p.has_injury_boost ? `<span class="tag tag-boost">🩹 Boost Lesión</span>` : ""}
          ${p.is_streak_4 ? `<span class="tag tag-streak">🔥 Racha ${p.streak_hits}/${p.streak_sample}</span>` : ""}
        </div>
        <strong style="font-size:0.95rem;color:var(--green);">${fmtOdds(p.odds)}</strong>
      </div>

      <div>
        <div class="pick-title">${title}</div>
        <div class="pick-sub">${p.matchup} · ${p.time_mst} · Proyección: <strong>${p.projection}</strong></div>
        ${p.injury_note ? `<div class="pick-sub" style="color:var(--amber);margin-top:3px;">${p.injury_note}</div>` : ""}
      </div>

      ${l5Html}

      <div class="metrics-grid">
        <div>
          <div class="metric-lbl">Prob. Real</div>
          <div class="metric-val">${p.model_prob}%</div>
        </div>
        <div>
          <div class="metric-lbl">Edge</div>
          <div class="metric-val ${p.edge > 0 ? "pos" : ""}">${p.edge > 0 ? `+${p.edge}%` : `${p.edge}%`}</div>
        </div>
        <div>
          <div class="metric-lbl">EV %</div>
          <div class="metric-val ${p.ev > 0 ? "pos" : ""}">${p.ev > 0 ? `+${p.ev}%` : `${p.ev}%`}</div>
        </div>
        <div>
          <div class="metric-lbl">1/4 Kelly</div>
          <div class="metric-val">${stakeMXN > 0 ? fmtMXN(stakeMXN) : "—"}</div>
        </div>
      </div>

      <div class="card-actions">
        <button class="btn ${inSlip ? "btn-primary" : ""}" onclick="toggleSlip('${p.id}')">
          ${inSlip ? "✓ En Boleto" : "+ Agregar al Boleto"}
        </button>
      </div>
    </article>
  `;
}

function renderGameCard(g) {
  const injHome = (g.injuries?.[g.home_abbr] || []).slice(0, 3).map((i) => `${i.name} (${i.status})`).join(", ");
  const injAway = (g.injuries?.[g.away_abbr] || []).slice(0, 3).map((i) => `${i.name} (${i.status})`).join(", ");

  return `
    <article class="card">
      <div class="card-top">
        <span class="tag">${g.league} · ${g.day_label} · ${g.time_mst}</span>
        <span class="tag ${g.real_odds ? "tag-real" : ""}">${g.bookmaker}</span>
      </div>

      <div class="score-box">
        <div class="team-col">
          <strong>${g.away_name}</strong>
          <span class="pick-sub">Récord: ${g.away_record} · Win ${g.away_win_prob}%</span>
        </div>
        <div class="team-score">${g.proj_away}</div>
      </div>

      <div class="score-box">
        <div class="team-col">
          <strong>${g.home_name}</strong>
          <span class="pick-sub">Récord: ${g.home_record} · Win ${g.home_win_prob}%</span>
        </div>
        <div class="team-score">${g.proj_home}</div>
      </div>

      <div class="metrics-grid">
        <div>
          <div class="metric-lbl">Total Proy.</div>
          <div class="metric-val">${g.proj_total}</div>
        </div>
        <div>
          <div class="metric-lbl">Línea Total</div>
          <div class="metric-val">${g.market_total}</div>
        </div>
        <div>
          <div class="metric-lbl">Spread Loc</div>
          <div class="metric-val">${g.market_spread > 0 ? `+${g.market_spread}` : g.market_spread}</div>
        </div>
        <div>
          <div class="metric-lbl">Ritmo/Pace</div>
          <div class="metric-val">${g.pace_est}</div>
        </div>
      </div>

      ${injAway || injHome ? `
        <div class="pick-sub" style="font-size:0.75rem;">
          ${injAway ? `<div><strong>${g.away_abbr} Bajas:</strong> ${injAway}</div>` : ""}
          ${injHome ? `<div><strong>${g.home_abbr} Bajas:</strong> ${injHome}</div>` : ""}
        </div>` : ""}
    </article>
  `;
}

function renderPlayerCard(pl) {
  if (!matchesCommonFilters(pl)) return "";
  if (state.chip === "INJURY" && !pl.has_injury_boost) return "";

  const propsRows = (pl.props || [])
    .map(
      (pr) => `
      <div style="display:flex;justify-content:space-between;align-items:center;padding:6px 8px;background:var(--surface-2);border-radius:8px;font-size:0.8rem;">
        <div>
          <strong>${pr.selection}</strong>
          <span class="pick-sub"> · Proy: ${pr.projection} · L5: ${pr.streak_hits}/${pr.streak_sample}</span>
        </div>
        <button class="tag ${pr.ev > 0 ? "tag-real" : ""}" style="border:none;cursor:pointer;" onclick="toggleSlip('${pr.id}')">
          ${fmtOdds(pr.odds)} (${pr.ev > 0 ? `+${pr.ev}%` : `${pr.ev}%`})
        </button>
      </div>`
    )
    .join("");

  return `
    <article class="card">
      <div class="card-top">
        <div>
          <div class="pick-title">${pl.name} <span class="tag">${pl.team} · ${pl.position || pl.league}</span></div>
          <div class="pick-sub">${pl.matchup} · ${pl.day_label}</div>
        </div>
        ${pl.has_injury_boost ? `<span class="tag tag-boost">🩹 Boost</span>` : ""}
      </div>
      ${pl.injury_note ? `<div class="pick-sub" style="color:var(--amber);">${pl.injury_note}</div>` : ""}
      <div style="display:flex;flex-direction:column;gap:6px;">${propsRows}</div>
    </article>
  `;
}

function renderTools() {
  return `
    <article class="card">
      <div class="pick-title">📐 Calculadora Criterio de Kelly</div>
      <div class="pick-sub">Calcula el monto óptimo en MXN según tu ventaja real.</div>
      <label class="pick-sub">Momio Americano (ej. -110 o +145)
        <input id="kOdds" class="tool-input" type="number" value="-110" />
      </label>
      <label class="pick-sub">Probabilidad Estimada (%)
        <input id="kProb" class="tool-input" type="number" value="58" />
      </label>
      <button class="btn btn-primary" onclick="calcKellyTool()">Calcular Apuesta</button>
      <div id="kResult" class="pick-sub" style="font-weight:700;color:var(--green);"></div>
    </article>

    <article class="card">
      <div class="pick-title">🔄 Conversor de Momios y Probabilidad</div>
      <div class="pick-sub">Convierte momios americanos a decimal y probabilidad implícita.</div>
      <label class="pick-sub">Momio Americano
        <input id="cOdds" class="tool-input" type="number" value="+120" />
      </label>
      <button class="btn btn-primary" onclick="calcOddsTool()">Convertir</button>
      <div id="cResult" class="pick-sub" style="font-weight:700;color:var(--green);"></div>
    </article>

    <article class="card">
      <div class="pick-title">⚖️ Calculadora de Cobertura (Hedge)</div>
      <div class="pick-sub">Asegura ganancia garantizada en vivo o antes del último pick de un parlay.</div>
      <label class="pick-sub">Monto Apostado Original (MXN)
        <input id="hStake" class="tool-input" type="number" value="500" />
      </label>
      <label class="pick-sub">Pago Potencial Original (MXN)
        <input id="hPayout" class="tool-input" type="number" value="2200" />
      </label>
      <label class="pick-sub">Momio Americano de Cobertura
        <input id="hOdds" class="tool-input" type="number" value="-115" />
      </label>
      <button class="btn btn-primary" onclick="calcHedgeTool()">Calcular Cobertura</button>
      <div id="hResult" class="pick-sub" style="font-weight:700;color:var(--green);"></div>
    </article>
  `;
}

window.calcKellyTool = function () {
  const odds = Number(document.getElementById("kOdds").value);
  const prob = Number(document.getElementById("kProb").value) / 100;
  const dec = odds > 0 ? 1 + odds / 100 : 1 + 100 / Math.abs(odds);
  const b = dec - 1;
  const full = b > 0 ? (b * prob - (1 - prob)) / b : 0;
  const quarter = Math.max(0, full * 0.25);
  const amount = Math.round(state.bankroll * quarter);
  document.getElementById("kResult").textContent =
    full <= 0
      ? "Sin ventaja matemática (+EV negativo). No apostar."
      : `1/4 Kelly: ${(quarter * 100).toFixed(2)}% del bankroll = ${fmtMXN(amount)}`;
};

window.calcOddsTool = function () {
  const odds = Number(document.getElementById("cOdds").value);
  const dec = odds > 0 ? 1 + odds / 100 : 1 + 100 / Math.abs(odds);
  const imp = odds > 0 ? 100 / (odds + 100) : Math.abs(odds) / (Math.abs(odds) + 100);
  document.getElementById("cResult").textContent =
    `Decimal: ${dec.toFixed(3)} · Probabilidad implícita: ${(imp * 100).toFixed(2)}%`;
};

window.calcHedgeTool = function () {
  const stake = Number(document.getElementById("hStake").value);
  const payout = Number(document.getElementById("hPayout").value);
  const odds = Number(document.getElementById("hOdds").value);
  const dec = odds > 0 ? 1 + odds / 100 : 1 + 100 / Math.abs(odds);
  const hedgeStake = payout / dec;
  const guaranteedProfit = payout - stake - hedgeStake;
  document.getElementById("hResult").textContent =
    `Apostar ${fmtMXN(hedgeStake)} en cobertura → Ganancia neta garantizada: ${fmtMXN(guaranteedProfit)}`;
};

function renderSlipDrawer() {
  const itemsEl = document.getElementById("slipItems");
  const sumEl = document.getElementById("slipSummary");

  if (!state.slip.length) {
    itemsEl.innerHTML = `<p class="pick-sub">Tu boleto está vacío. Agrega picks desde las tarjetas para simular un Parlay +EV.</p>`;
    sumEl.innerHTML = "";
    return;
  }

  let combDec = 1.0;
  let combProb = 1.0;

  itemsEl.innerHTML = state.slip
    .map((p) => {
      combDec *= p.decimal_odds || 1.91;
      combProb *= (p.model_prob || 50) / 100;
      return `
        <div style="display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid var(--border);">
          <div>
            <strong style="font-size:0.86rem;">${p.type === "prop" ? `${p.player_name} · ${p.selection}` : p.entity}</strong>
            <div class="pick-sub">${p.matchup} · Prob: ${p.model_prob}%</div>
          </div>
          <div style="display:flex;align-items:center;gap:8px;">
            <strong>${fmtOdds(p.odds)}</strong>
            <button class="icon-btn" onclick="toggleSlip('${p.id}')">✕</button>
          </div>
        </div>`;
    })
    .join("");

  const combAm = combDec >= 2 ? `+${Math.round((combDec - 1) * 100)}` : `${Math.round(-100 / (combDec - 1))}`;
  const evParlay = (combProb * combDec - 1) * 100;
  const sampleStake = Math.round(state.bankroll * 0.02);

  sumEl.innerHTML = `
    <div style="margin-top:12px;display:flex;flex-direction:column;gap:6px;">
      <div style="display:flex;justify-content:space-between;"><span>Momio Parlay (${state.slip.length} legs):</span><strong>${combAm} (${combDec.toFixed(2)}x)</strong></div>
      <div style="display:flex;justify-content:space-between;"><span>Probabilidad Real Combinada:</span><strong>${(combProb * 100).toFixed(1)}%</strong></div>
      <div style="display:flex;justify-content:space-between;"><span>EV del Parlay:</span><strong class="${evParlay > 0 ? "pos" : ""}">${evParlay > 0 ? `+${evParlay.toFixed(1)}%` : `${evParlay.toFixed(1)}%`}</strong></div>
      <div style="display:flex;justify-content:space-between;"><span>Pago con 2% Bankroll (${fmtMXN(sampleStake)}):</span><strong class="pos">${fmtMXN(sampleStake * combDec)}</strong></div>
      <button class="btn" style="margin-top:6px;" onclick="state.slip=[];saveSlip();renderSlipDrawer();render();">Vaciar Boleto</button>
    </div>
  `;
}

function render() {
  const main = document.getElementById("mainContent");
  if (!state.data) {
    main.innerHTML = `<div class="empty-box"><h3>Cargando proyecciones...</h3><p>Sincronizando datos de ESPN y líneas en horario de Hermosillo (MST).</p></div>`;
    return;
  }

  if (state.tab === "tools") {
    main.innerHTML = renderTools();
    return;
  }

  if (state.tab === "games") {
    const games = (state.data.games || []).filter(matchesCommonFilters);
    main.innerHTML = games.length
      ? games.map(renderGameCard).join("")
      : `<div class="empty-box"><h3>No hay partidos en este rango</h3><p>Cambia a «3 Días» o selecciona «Todas» en las ligas.</p></div>`;
    return;
  }

  if (state.tab === "players") {
    const cards = (state.data.players || []).map(renderPlayerCard).filter(Boolean);
    main.innerHTML = cards.length
      ? cards.join("")
      : `<div class="empty-box"><h3>Sin jugadores para este filtro</h3><p>Prueba seleccionando «Todas» o «3 Días».</p></div>`;
    return;
  }

  if (state.tab === "streaks") {
    const streaks = filterPicks(state.data.streaks || []);
    main.innerHTML = streaks.length
      ? streaks.map(renderPickCard).join("")
      : `<div class="empty-box"><h3>Sin rachas 4+ en este filtro</h3><p>Cambia a «3 Días» o «Todas» las ligas para ver jugadores encendidos.</p></div>`;
    return;
  }

  // Tab principal: Picks +EV
  const filtered = filterPicks(state.data.picks || []);
  if (!filtered.length) {
    main.innerHTML = `
      <div class="empty-box">
        <h3>No hay picks con estos filtros</h3>
        <p>${
          state.chip === "REAL"
            ? "Aún no hay momios reales abiertos para esta selección (o falta configurar ODDS_API_KEY en Secrets). Toca «Todos los Picks» para ver las proyecciones del modelo."
            : "Prueba cambiando el filtro de días a «3 Días» o revisa otra liga (NBA, NHL, NFL)."
        }</p>
      </div>`;
    return;
  }

  main.innerHTML = filtered.map(renderPickCard).join("");
}

async function init() {
  saveSlip();
  const bankrollInput = document.getElementById("bankrollInput");
  bankrollInput.value = state.bankroll;
  bankrollInput.addEventListener("change", () => {
    state.bankroll = Math.max(100, Number(bankrollInput.value) || 5000);
    localStorage.setItem("proplab_bankroll", String(state.bankroll));
    render();
  });

  document.getElementById("themeToggle").addEventListener("click", () => {
    const html = document.documentElement;
    const next = html.getAttribute("data-theme") === "dark" ? "light" : "dark";
    html.setAttribute("data-theme", next);
  });

  document.querySelectorAll("#leagueFilters .pill").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#leagueFilters .pill").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.league = btn.dataset.league;
      render();
    });
  });

  document.querySelectorAll("#dayFilters .pill").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#dayFilters .pill").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.day = btn.dataset.day;
      render();
    });
  });

  document.querySelectorAll("#smartFilters .chip").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#smartFilters .chip").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.chip = btn.dataset.filter;
      render();
    });
  });

  document.getElementById("searchInput").addEventListener("input", (e) => {
    state.search = e.target.value.trim();
    render();
  });

  document.querySelectorAll("#bottomNav .nav-item").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#bottomNav .nav-item").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.tab = btn.dataset.tab;
      render();
    });
  });

  document.getElementById("slipFab").addEventListener("click", () => {
    renderSlipDrawer();
    document.getElementById("slipDrawer").classList.remove("hidden");
  });

  document.getElementById("closeSlipBtn").addEventListener("click", () => {
    document.getElementById("slipDrawer").classList.add("hidden");
  });

  document.getElementById("closeModalBtn").addEventListener("click", () => {
    document.getElementById("detailModal").classList.add("hidden");
  });

  try {
    const resp = await fetch(`./data.json?t=${Date.now()}`);
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    state.data = await resp.json();

    const meta = state.data.meta || {};
    document.getElementById("lastUpdated").textContent = `Actualizado: ${meta.updated_label || "Hoy"}`;
    document.getElementById("oddsStatusBadge").textContent = meta.api_configured
      ? `API Conectada · ${meta.real_picks_count || 0} momios reales`
      : "Modo ESPN + Modelo PropLab (agrega ODDS_API_KEY en Secrets)";

    const counts = meta.counts || {};
    document.getElementById("count-NBA").textContent = counts.NBA ?? 0;
    document.getElementById("count-NHL").textContent = counts.NHL ?? 0;
    document.getElementById("count-NFL").textContent = counts.NFL ?? 0;
  } catch (err) {
    document.getElementById("lastUpdated").textContent = "Sin data.json aún";
    document.getElementById("mainContent").innerHTML = `
      <div class="empty-box">
        <h3>Esperando primera ejecución de GitHub Actions</h3>
        <p>Entra a la pestaña Actions de tu repositorio PropLabb y verifica que el flujo haya terminado en verde.</p>
      </div>`;
    return;
  }

  render();
}

if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("./sw.js").catch(() => {});
}

init();
