import math
import random

N_SIMS = 10000


def american_to_decimal(odds):
    if odds is None or odds == 0:
        return 1.909
    o = float(odds)
    return 1.0 + (o / 100.0) if o > 0 else 1.0 + (100.0 / abs(o))


def decimal_to_american(dec):
    if dec <= 1.01:
        return -10000
    return int(round((dec - 1.0) * 100)) if dec >= 2.0 else int(round(-100.0 / (dec - 1.0)))


def estimar_momios_modelo(prob_local_pct, diff_marcador, deporte):
    p_loc = max(0.12, min(0.88, prob_local_pct / 100.0))
    p_vis = 1.0 - p_loc
    ml_l = decimal_to_american(1.0 / min(0.95, p_loc * 1.022))
    ml_v = decimal_to_american(1.0 / min(0.95, p_vis * 1.022))
    if deporte == "NHL":
        sp_l = -1.5 if diff_marcador >= 0 else 1.5
    else:
        sp_l = round(-diff_marcador * 2.0) / 2.0
        if sp_l == 0:
            sp_l = -1.5
    return ml_l, ml_v, sp_l


def implied_probability(odds):
    if odds is None or odds == 0:
        return 52.38
    o = float(odds)
    if o > 0:
        return round((100.0 / (o + 100.0)) * 100.0, 2)
    return round((abs(o) / (abs(o) + 100.0)) * 100.0, 2)


def no_vig_probabilities(odds_a, odds_b):
    pa = implied_probability(odds_a) / 100.0
    pb = implied_probability(odds_b) / 100.0
    total = pa + pb
    if total <= 0:
        return 50.0, 50.0
    return round((pa / total) * 100.0, 2), round((pb / total) * 100.0, 2)


def calcular_ev_y_kelly(prob_estimada_pct, momio_americano, prob_implicita_pct=None):
    p = max(0.01, min(0.99, prob_estimada_pct / 100.0))
    dec = american_to_decimal(momio_americano)
    b = dec - 1.0
    ev = (p * b - (1.0 - p)) * 100.0
    imp = prob_implicita_pct if prob_implicita_pct is not None else implied_probability(momio_americano)
    edge = prob_estimada_pct - imp

    kelly_full = ((b * p - (1.0 - p)) / b) if b > 0 else 0.0
    kelly_quarter = max(0.0, min(5.0, kelly_full * 0.25 * 100.0))
    return round(ev, 2), round(edge, 2), round(kelly_quarter, 2)


def normal_over_prob(media, std, linea):
    if std <= 0.05:
        return 99.0 if media > linea else 1.0
    z = (linea - media) / (std * math.sqrt(2.0))
    cdf = 0.5 * (1.0 + math.erf(z))
    return round(max(1.0, min(99.0, (1.0 - cdf) * 100.0)), 1)


def poisson_over_prob(lam, linea):
    if lam <= 0.05:
        return 1.0
    k_max = int(math.floor(linea))
    if k_max < 0:
        return 99.0
    cdf = 0.0
    term = math.exp(-lam)
    cdf += term
    for k in range(1, k_max + 1):
        term *= lam / k
        cdf += term
    return round(max(1.0, min(99.0, (1.0 - cdf) * 100.0)), 1)


def _sample_poisson(lam):
    if lam <= 0:
        return 0
    if lam > 30:
        return max(0, int(round(random.gauss(lam, math.sqrt(lam)))))
    L = math.exp(-lam)
    k = 0
    p = 1.0
    while p > L:
        k += 1
        p *= random.random()
    return k - 1


def simular_nba(partido):
    st_loc = partido.get("stats_local", {})
    st_vis = partido.get("stats_visitante", {})

    pf_loc_temp = float(st_loc.get("pts_favor", 114.0))
    pa_loc_temp = float(st_loc.get("pts_contra", 113.5))
    pf_vis_temp = float(st_vis.get("pts_favor", 113.5))
    pa_vis_temp = float(st_vis.get("pts_contra", 114.0))

    pf_loc_l5 = float(st_loc.get("pts_favor_l5", pf_loc_temp))
    pa_loc_l5 = float(st_loc.get("pts_contra_l5", pa_loc_temp))
    pf_vis_l5 = float(st_vis.get("pts_favor_l5", pf_vis_temp))
    pa_vis_l5 = float(st_vis.get("pts_contra_l5", pa_vis_temp))

    pf_loc_casa = float(st_loc.get("pts_favor_local", pf_loc_temp))
    pf_vis_fuera = float(st_vis.get("pts_favor_visita", pf_vis_temp))

    ataque_loc = pf_loc_temp * 0.45 + pf_loc_l5 * 0.30 + pf_loc_casa * 0.25
    defensa_loc = pa_loc_temp * 0.65 + pa_loc_l5 * 0.35
    ataque_vis = pf_vis_temp * 0.45 + pf_vis_l5 * 0.30 + pf_vis_fuera * 0.25
    defensa_vis = pa_vis_temp * 0.65 + pa_vis_l5 * 0.35

    pace_loc = float(st_loc.get("pace", 99.6))
    pace_vis = float(st_vis.get("pace", 99.6))
    pace_base = (pace_loc + pace_vis) / 2.0

    b2b_loc = bool(st_loc.get("back_to_back", False))
    b2b_vis = bool(st_vis.get("back_to_back", False))

    bajas_loc = st_loc.get("bajas_clave", [])
    bajas_vis = st_vis.get("bajas_clave", [])
    penal_loc = min(6.5, len(bajas_loc) * 2.1) + (1.6 if b2b_loc else 0.0)
    penal_vis = min(6.5, len(bajas_vis) * 2.1) + (1.8 if b2b_vis else 0.0)

    ventaja_casa = 2.6 + (1.0 if partido.get("local_abbr") in ("DEN", "UTA") else 0.0)

    exp_loc = ((ataque_loc + defensa_vis) / 2.0) + (ventaja_casa / 2.0) - penal_loc
    exp_vis = ((ataque_vis + defensa_loc) / 2.0) - (ventaja_casa / 2.0) - penal_vis

    exp_loc = max(92.0, min(142.0, exp_loc))
    exp_vis = max(90.0, min(140.0, exp_vis))

    spread_loc = float(partido.get("spread_local", 0.0))
    linea_total = float(partido.get("linea_total", round(exp_loc + exp_vis, 1)))

    gana_loc = 0
    cubre_loc = 0
    overs = 0
    blowouts = 0
    totales = []

    random.seed(hash(partido.get("id", "nba")) & 0xFFFFFFFF)
    for _ in range(N_SIMS):
        pace_shock = random.gauss(0.0, 3.2)
        s_loc = random.gauss(exp_loc + pace_shock * 0.5, 10.8)
        s_vis = random.gauss(exp_vis + pace_shock * 0.5, 10.8)
        if round(s_loc) == round(s_vis):
            s_loc += 1.0 if random.random() < 0.54 else -1.0

        diff = s_loc - s_vis
        tot = s_loc + s_vis
        totales.append(tot)
        if s_loc > s_vis:
            gana_loc += 1
        if (s_loc + spread_loc) > s_vis:
            cubre_loc += 1
        if tot > linea_total:
            overs += 1
        if abs(diff) >= 15.0:
            blowouts += 1

    prob_loc = round((gana_loc / N_SIMS) * 100.0, 1)
    prob_vis = round(100.0 - prob_loc, 1)
    prob_spread_loc = round((cubre_loc / N_SIMS) * 100.0, 1)
    prob_over = round((overs / N_SIMS) * 100.0, 1)
    riesgo_blowout = round((blowouts / N_SIMS) * 100.0, 1)

    totales.sort()
    p15_tot = round(totales[int(N_SIMS * 0.15)], 1)
    p85_tot = round(totales[int(N_SIMS * 0.85)], 1)
    diff_med = round(exp_loc - exp_vis, 1)

    fav_nombre = partido["local"] if diff_med >= 0 else partido["visitante"]
    fav_prob = prob_loc if diff_med >= 0 else prob_vis

    notas = []
    if bajas_loc:
        notas.append(f"{partido['local_abbr']} sin {', '.join(bajas_loc[:3])}")
    if bajas_vis:
        notas.append(f"{partido['visitante_abbr']} sin {', '.join(bajas_vis[:3])}")
    if b2b_loc:
        notas.append(f"{partido['local_abbr']} en Back-to-Back")
    if b2b_vis:
        notas.append(f"{partido['visitante_abbr']} en Back-to-Back")
    bajas_txt = ("Alertas de rotación/descanso: " + " | ".join(notas) + ".") if notas else "Plantillas principales activas y descanso regular."

    return {
        "marcador_local": round(exp_loc, 1),
        "marcador_visitante": round(exp_vis, 1),
        "diferencia_proyectada": f"{fav_nombre} {abs(diff_med):+.1f}",
        "prob_local": prob_loc,
        "prob_visitante": prob_vis,
        "prob_spread_local": prob_spread_loc,
        "prob_spread_visitante": round(100.0 - prob_spread_loc, 1),
        "total_proyectado": round(exp_loc + exp_vis, 1),
        "prob_over": prob_over,
        "prob_under": round(100.0 - prob_over, 1),
        "riesgo_blowout": riesgo_blowout,
        "analisis": {
            "por_que_ganador": (
                f"{fav_nombre} gana en el {fav_prob}% de las 10,000 simulaciones (margen {abs(diff_med):+.1f} pts). "
                f"Promedios reales: {partido['visitante_abbr']} {pf_vis_temp:.1f} pts/j (L5: {pf_vis_l5:.1f}) vs "
                f"{partido['local_abbr']} {pf_loc_temp:.1f} pts/j (L5: {pf_loc_l5:.1f})."
            ),
            "por_que_marcador": (
                f"Ritmo de {pace_base:.1f} posesiones y defensas ({pa_vis_temp:.1f} vs {pa_loc_temp:.1f} pts permitidos) "
                f"proyectan {exp_loc + exp_vis:.1f} pts totales (rango 70%: {p15_tot}-{p85_tot}) vs línea {linea_total}."
            ),
            "impacto_bajas": bajas_txt + (f" Riesgo de blowout: {riesgo_blowout}%." if riesgo_blowout >= 28 else ""),
        },
    }


def simular_nhl(partido):
    st_loc = partido.get("stats_local", {})
    st_vis = partido.get("stats_visitante", {})

    gf_loc = float(st_loc.get("pts_favor", 3.05))
    ga_loc = float(st_loc.get("pts_contra", 2.95))
    gf_vis = float(st_vis.get("pts_favor", 2.95))
    ga_vis = float(st_vis.get("pts_contra", 3.05))

    gf_loc_l5 = float(st_loc.get("pts_favor_l5", gf_loc))
    gf_vis_l5 = float(st_vis.get("pts_favor_l5", gf_vis))

    pp_loc = float(st_loc.get("pp_pct", 21.0))
    pk_loc = float(st_loc.get("pk_pct", 80.0))
    pp_vis = float(st_vis.get("pp_pct", 20.5))
    pk_vis = float(st_vis.get("pk_pct", 79.5))

    sv_loc = float(st_loc.get("portero_sv_pct", 0.906))
    sv_vis = float(st_vis.get("portero_sv_pct", 0.905))

    ataque_loc = gf_loc * 0.65 + gf_loc_l5 * 0.35
    ataque_vis = gf_vis * 0.65 + gf_vis_l5 * 0.35

    st_edge_loc = ((pp_loc - (100.0 - pk_vis)) * 0.015) + ((0.906 - sv_vis) * 12.0)
    st_edge_vis = ((pp_vis - (100.0 - pk_loc)) * 0.015) + ((0.906 - sv_loc) * 12.0)

    b2b_pen_loc = 0.22 if st_loc.get("back_to_back") else 0.0
    b2b_pen_vis = 0.24 if st_vis.get("back_to_back") else 0.0

    lam_loc = max(1.65, min(4.95, ((ataque_loc + ga_vis) / 2.0) + 0.16 + st_edge_loc - b2b_pen_loc))
    lam_vis = max(1.55, min(4.85, ((ataque_vis + ga_loc) / 2.0) + st_edge_vis - b2b_pen_vis))

    spread_loc = float(partido.get("spread_local", -1.5))
    linea_total = float(partido.get("linea_total", 6.0))

    gana_reg_loc = 0
    gana_reg_vis = 0
    empates_60 = 0
    gana_ot_loc = 0
    cubre_puck_loc = 0
    overs = 0

    random.seed(hash(partido.get("id", "nhl")) & 0xFFFFFFFF)
    for _ in range(N_SIMS):
        g_loc = _sample_poisson(lam_loc)
        g_vis = _sample_poisson(lam_vis)

        if g_loc > g_vis:
            gana_reg_loc += 1
            gana_ot_loc += 1
            f_loc, f_vis = g_loc, g_vis
        elif g_vis > g_loc:
            gana_reg_vis += 1
            f_loc, f_vis = g_loc, g_vis
        else:
            empates_60 += 1
            if random.random() < 0.53:
                gana_ot_loc += 1
                f_loc, f_vis = g_loc + 1, g_vis
            else:
                f_loc, f_vis = g_loc, g_vis + 1

        if (f_loc + spread_loc) > f_vis:
            cubre_puck_loc += 1
        if (f_loc + f_vis) > linea_total:
            overs += 1

    prob_loc = round((gana_ot_loc / N_SIMS) * 100.0, 1)
    prob_vis = round(100.0 - prob_loc, 1)
    prob_reg_l = round((gana_reg_loc / N_SIMS) * 100.0, 1)
    prob_reg_v = round((gana_reg_vis / N_SIMS) * 100.0, 1)
    prob_emp = round((empates_60 / N_SIMS) * 100.0, 1)
    prob_over = round((overs / N_SIMS) * 100.0, 1)

    fav_nombre = partido["local"] if prob_loc >= prob_vis else partido["visitante"]
    fav_prob = max(prob_loc, prob_vis)

    return {
        "marcador_local": round(lam_loc, 2),
        "marcador_visitante": round(lam_vis, 2),
        "prob_local": prob_loc,
        "prob_visitante": prob_vis,
        "prob_reg_local": prob_reg_l,
        "prob_empate_60": prob_emp,
        "prob_reg_visitante": prob_reg_v,
        "prob_spread_local": round((cubre_puck_loc / N_SIMS) * 100.0, 1),
        "prob_spread_visitante": round(100.0 - (cubre_puck_loc / N_SIMS) * 100.0, 1),
        "total_proyectado": round(lam_loc + lam_vis, 2),
        "prob_over": prob_over,
        "prob_under": round(100.0 - prob_over, 1),
        "analisis": {
            "por_que_ganador": (
                f"{fav_nombre} gana en el {fav_prob}% de simulaciones (OT/SO incluido). "
                f"60 min reglamentarios: {partido['local_abbr']} {prob_reg_l}% · Empate {prob_emp}% · {partido['visitante_abbr']} {prob_reg_v}%."
            ),
            "por_que_marcador": (
                f"Proyección de {lam_loc + lam_vis:.2f} goles ({partido['visitante_abbr']} {gf_vis:.2f} GF/j vs "
                f"{partido['local_abbr']} {gf_loc:.2f} GF/j) y Power Play ({pp_vis:.1f}% vs {pp_loc:.1f}%)."
            ),
            "impacto_bajas": (
                f"Racha reciente: {partido['visitante_abbr']} ({st_vis.get('racha', '-')}, L5: {gf_vis_l5:.1f} GF) | "
                f"{partido['local_abbr']} ({st_loc.get('racha', '-')}, L5: {gf_loc_l5:.1f} GF)."
            ),
        },
    }


def simular_nfl(partido):
    st_loc = partido.get("stats_local", {})
    st_vis = partido.get("stats_visitante", {})

    pf_loc = float(st_loc.get("pts_favor", 22.0))
    pa_loc = float(st_loc.get("pts_contra", 21.5))
    pf_vis = float(st_vis.get("pts_favor", 21.5))
    pa_vis = float(st_vis.get("pts_contra", 22.0))

    pf_loc_l5 = float(st_loc.get("pts_favor_l5", pf_loc))
    pf_vis_l5 = float(st_vis.get("pts_favor_l5", pf_vis))

    ataque_loc = pf_loc * 0.65 + pf_loc_l5 * 0.35
    ataque_vis = pf_vis * 0.65 + pf_vis_l5 * 0.35

    clima = partido.get("clima", {})
    penal_clima = float(clima.get("penalizacion_pts", 0.0))

    exp_loc = max(10.0, min(42.0, ((ataque_loc + pa_vis) / 2.0) + 1.4 - (penal_clima * 0.5)))
    exp_vis = max(10.0, min(42.0, ((ataque_vis + pa_loc) / 2.0) - 1.1 - (penal_clima * 0.5)))

    spread_loc = float(partido.get("spread_local", 0.0))
    linea_total = float(partido.get("linea_total", round(exp_loc + exp_vis, 1)))

    gana_loc = 0
    cubre_loc = 0
    overs = 0

    random.seed(hash(partido.get("id", "nfl")) & 0xFFFFFFFF)
    for _ in range(N_SIMS):
        s_loc = random.gauss(exp_loc, 9.4)
        s_vis = random.gauss(exp_vis, 9.4)
        if s_loc > s_vis:
            gana_loc += 1
        if (s_loc + spread_loc) > s_vis:
            cubre_loc += 1
        if (s_loc + s_vis) > linea_total:
            overs += 1

    prob_loc = round((gana_loc / N_SIMS) * 100.0, 1)
    prob_vis = round(100.0 - prob_loc, 1)
    prob_over = round((overs / N_SIMS) * 100.0, 1)
    fav_nombre = partido["local"] if exp_loc >= exp_vis else partido["visitante"]

    estadio_txt = clima.get("resumen", "Estadio estándar")

    return {
        "marcador_local": round(exp_loc, 1),
        "marcador_visitante": round(exp_vis, 1),
        "prob_local": prob_loc,
        "prob_visitante": prob_vis,
        "prob_spread_local": round((cubre_loc / N_SIMS) * 100.0, 1),
        "prob_spread_visitante": round(100.0 - (cubre_loc / N_SIMS) * 100.0, 1),
        "total_proyectado": round(exp_loc + exp_vis, 1),
        "prob_over": prob_over,
        "prob_under": round(100.0 - prob_over, 1),
        "analisis": {
            "por_que_ganador": (
                f"{fav_nombre} proyectado arriba por {abs(exp_loc - exp_vis):.1f} pts: "
                f"{partido['visitante_abbr']} anota {pf_vis:.1f} y permite {pa_vis:.1f} pts/j vs "
                f"{partido['local_abbr']} ({pf_loc:.1f} a favor, {pa_loc:.1f} en contra)."
            ),
            "por_que_marcador": (
                f"Total proyectado {exp_loc + exp_vis:.1f} pts frente a línea {linea_total} "
                f"(L5 ofensivo: {pf_vis_l5:.1f} vs {pf_loc_l5:.1f} pts/j)."
            ),
            "impacto_bajas": (
                f"Condiciones: {estadio_txt} | EPA est.: {partido['visitante_abbr']} {st_vis.get('epa_off', 0):+.2f} vs "
                f"{partido['local_abbr']} {st_loc.get('epa_off', 0):+.2f}."
            ),
        },
    }


def simular_partido(partido):
    dep = partido.get("deporte", "NBA")
    if dep == "NBA":
        return simular_nba(partido)
    if dep == "NHL":
        return simular_nhl(partido)
    return simular_nfl(partido)


def evaluar_player_prop(prop, deporte, distribucion="normal"):
    vals = [float(x) for x in prop.get("valores_l20", []) if x is not None]
    if not vals:
        base = float(prop.get("proyeccion", prop.get("linea", 10.0)))
        vals = [round(max(0.0, base + d), 1) for d in [1.2, -0.8, 2.1, -1.5, 0.5, 1.8, -0.4, 0.9, -1.1, 1.4]]

    l5 = vals[:5]
    l10 = vals[:10]
    l15 = vals[:15]
    l20 = vals[:20]

    prom_l5 = round(sum(l5) / len(l5), 1) if l5 else 0.0
    prom_l10 = round(sum(l10) / len(l10), 1) if l10 else prom_l5
    prom_l20 = round(sum(l20) / len(l20), 1) if l20 else prom_l10

    mean_sample = sum(l20) / len(l20)
    var = sum((x - mean_sample) ** 2 for x in l20) / max(1, len(l20) - 1)
    std = max(0.85, math.sqrt(var))

    usage_boost = float(prop.get("usage_boost_pct", 0.0)) / 100.0
    matchup_adj = float(prop.get("matchup_adj", 0.0))
    proy = round((prom_l5 * 0.38 + prom_l10 * 0.34 + prom_l20 * 0.28) * (1.0 + usage_boost) + matchup_adj, 1)

    linea = float(prop.get("linea", prom_l10))
    p_over_raw = (
        poisson_over_prob(max(0.2, proy), linea)
        if (distribucion == "poisson" or (deporte == "NHL" and linea <= 6.5))
        else normal_over_prob(proy, std, linea)
    )
    p_under_raw = round(100.0 - p_over_raw, 1)

    # Si vienen momios reales para Over y Under, elegir el lado con mayor EV real
    momio_over = prop.get("momio_over")
    momio_under = prop.get("momio_under")

    if momio_over is not None and momio_under is not None:
        ev_o, edge_o, kelly_o = calcular_ev_y_kelly(p_over_raw, momio_over)
        ev_u, edge_u, kelly_u = calcular_ev_y_kelly(p_under_raw, momio_under)
        if ev_u > ev_o and ev_u > 0:
            pick, momio, prob_pick, ev, edge, kelly = "Under", momio_under, p_under_raw, ev_u, edge_u, kelly_u
        else:
            pick, momio, prob_pick, ev, edge, kelly = "Over", momio_over, p_over_raw, ev_o, edge_o, kelly_o
    else:
        pick = prop.get("pick", "Over" if proy >= linea else "Under")
        momio = prop.get("momio", -110)
        prob_pick = p_over_raw if pick == "Over" else p_under_raw
        ev, edge, kelly = calcular_ev_y_kelly(prob_pick, momio)

    def _hit(arr):
        if not arr:
            return 0
        hits = sum(1 for v in arr if (v > linea if pick == "Over" else v < linea))
        return int(round((hits / len(arr)) * 100))

    prop["pick"] = pick
    prop["momio"] = momio
    prop["proyeccion"] = proy
    prop["std_dev"] = round(std, 2)
    prop["promedio_l5"] = prom_l5
    prop["promedio_l10"] = prom_l10
    prop["promedio_l20"] = prom_l20
    prop["hit_rate_l5"] = _hit(l5)
    prop["hit_rate_l10"] = _hit(l10)
    prop["hit_rate_l15"] = _hit(l15)
    prop["hit_rate_l20"] = _hit(l20)
    prop["prob_modelo"] = prob_pick
    prop["ev_pct"] = ev
    prop["edge_pct"] = edge
    prop["kelly_pct"] = kelly
    prop["confianza"] = (
        "ELITE" if ev >= 8.0 and edge >= 4.5 else
        "ALTA" if ev >= 4.5 and edge >= 2.5 else
        "MEDIA-ALTA" if ev >= 1.5 else "ESPECULATIVA"
    )
    return prop