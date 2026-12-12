from motor_simulacion import (
    calcular_ev_y_kelly,
    implied_probability,
    no_vig_probabilities,
    decimal_to_american,
    fmt_momio,
    _safe_float,
)


def _construir_analisis_pick_partido(p, sim, tipo, seleccion, momio, prob_modelo, prob_imp, ev, edge, kelly):
    dep = p["deporte"]
    loc_abbr = p["local_abbr"]
    vis_abbr = p["visitante_abbr"]
    st_loc = p.get("stats_local") or {}
    st_vis = p.get("stats_visitante") or {}
    an = sim.get("analisis") or {}

    fair_odds = decimal_to_american(100.0 / max(2.0, prob_modelo))
    marcador_str = (
        f"{vis_abbr} {sim['marcador_visitante']:.1f} - {sim['marcador_local']:.1f} {loc_abbr}"
        if dep == "NHL"
        else f"{vis_abbr} {round(sim['marcador_visitante'])} - {round(sim['marcador_local'])} {loc_abbr}"
    )

    p1 = (
        f"Ventaja Matemática: {seleccion} paga {fmt_momio(momio)} (probabilidad implícita de casa: {prob_imp}%), "
        f"mientras nuestro modelo de 10,000 simulaciones otorga {prob_modelo}% (momio justo estimado: {fmt_momio(fair_odds)}). "
        f"Esto genera un Edge limpio de {edge:+.1f}% y un Valor Esperado (EV) de {ev:+.1f}% (Stake sugerido: {kelly}% del bankroll)."
    )

    if tipo == "Moneyline":
        p2 = (
            f"Respaldo de Forma y Eficiencia: {vis_abbr} ({p.get('record_visitante', '0-0')}, racha {st_vis.get('racha', '-')}, "
            f"L5: {st_vis.get('pts_favor_l5')} PF / {st_vis.get('pts_contra_l5')} PA) vs "
            f"{loc_abbr} ({p.get('record_local', '0-0')}, racha {st_loc.get('racha', '-')}, "
            f"L5: {st_loc.get('pts_favor_l5')} PF / {st_loc.get('pts_contra_l5')} PA)."
        )
    elif tipo == "Hándicap":
        sp_val = _safe_float(p.get("spread_local"), 0.0)
        p2 = (
            f"Respaldo de Margen: La simulación proyecta un marcador de {marcador_str} "
            f"(diferencial neto de {abs(sim['marcador_local'] - sim['marcador_visitante']):.1f} pts/goles) "
            f"frente a la línea ofrecida de {sp_val:+.1f}."
        )
    else:
        lt_val = _safe_float(p.get("linea_total"), sim.get("total_proyectado", 0.0))
        p2 = (
            f"Respaldo de Ritmo y Total: Total proyectado de {sim['total_proyectado']} frente a la línea {lt_val} "
            f"(margen de {sim['total_proyectado'] - lt_val:+.1f}; rango central 70%: {sim.get('rango_70', '-')})."
        )

    p3 = f"Contexto Clave y Riesgos: {an.get('bajas_fatiga_entorno', 'Rotaciones y condiciones estándar evaluadas.')}"
    return [p1, p2, p3]


def _construir_analisis_prop(pr, partido_obj):
    dep = pr["deporte"]
    linea = _safe_float(pr.get("linea"), 0.0)
    proy = _safe_float(pr.get("proyeccion"), 0.0)
    diff_linea = round(proy - linea, 1)
    signo_cushion = "+" if diff_linea >= 0 else ""
    dist_txt = "Poisson" if (pr.get("distribucion") == "poisson" or (dep == "NHL" and linea <= 6.5)) else f"Normal (σ={pr.get('std_dev', 2.5)})"

    p1 = (
        f"Consistencia Histórica Real: {pr.get('hits_texto', '')}. "
        f"Promedios reales: {pr.get('promedio_l5')} en L5, {pr.get('promedio_l10')} en L10 y {pr.get('promedio_l20')} en L20 "
        f"(tendencia {'alcista' if _safe_float(pr.get('promedio_l5'), 0) >= _safe_float(pr.get('promedio_l20'), 0) else 'a la baja'} "
        f"de {_safe_float(pr.get('promedio_l5'), 0) - _safe_float(pr.get('promedio_l20'), 0):+.1f} vs su media de 20 juegos)."
    )

    p2 = (
        f"Proyección vs Línea ({pr.get('fuente_momio', 'Casa')}): El modelo proyecta {proy} en {pr['mercado']} frente a la línea de {linea} "
        f"(colchón estadístico de {signo_cushion}{diff_linea} unidades bajo distribución {dist_txt})."
    )

    sim = (partido_obj or {}).get("simulacion") or {}
    st_loc = (partido_obj or {}).get("stats_local") or {}
    st_vis = (partido_obj or {}).get("stats_visitante") or {}
    bajas_eq = (st_loc.get("bajas_clave") or []) if pr.get("equipo") == (partido_obj or {}).get("local_abbr") else (st_vis.get("bajas_clave") or [])

    if dep == "NBA":
        ritmo = round((_safe_float(st_loc.get("pace"), 99.6) + _safe_float(st_vis.get("pace"), 99.6)) / 2.0, 1)
        blowout = sim.get("riesgo_blowout", 15.0)
        ctx_extra = f"Ritmo esperado de {ritmo} posesiones y total proyectado de {sim.get('total_proyectado', 225)} pts (riesgo de blowout: {blowout}%)."
    elif dep == "NHL":
        ctx_extra = f"Total esperado del juego: {sim.get('total_proyectado', 6.0)} goles; volumen ofensivo del equipo de {st_loc.get('tiros_juego', 30.0)} tiros/j."
    else:
        ctx_extra = f"Total proyectado de {sim.get('total_proyectado', 44.0)} pts ({((partido_obj or {}).get('clima') or {}).get('resumen', 'condiciones estándar')})."

    uso_txt = (
        f"Sube Usage Rate (+{pr.get('usage_boost_pct', 0)}%) por ausencia de {', '.join(bajas_eq[:2])}. "
        if bajas_eq else "Rol y minutos titulares estables sin bajas que alteren su volumen. "
    )
    p3 = f"Contexto de Partido y Rotación: {uso_txt}{ctx_extra}"

    p4 = (
        f"Valor Esperado (+EV): Probabilidad simulada de {pr.get('prob_modelo')}% frente a {pr.get('prob_implicita')}% implícita en el momio {fmt_momio(pr.get('momio'))} "
        f"(Edge {pr.get('edge_pct', 0):+.1f}% | EV {pr.get('ev_pct', 0):+.1f}% | Stake Kelly: {pr.get('kelly_pct', 0)}%)."
    )

    pr["analisis_detallado"] = [p1, p2, p3, p4]
    pr["razonamiento"] = " ".join([p1, p2, p3, p4])


def generar_top_picks_y_props(partidos):
    candidatos_picks = []
    todos_props = []
    apuestas_evitar = []

    for p in partidos:
        sim = p.get("simulacion") or {}
        dep = p["deporte"]
        partido_str = f"{p['visitante']} @ {p['local']}"
        fuente = p.get("fuente_momio", "Bookmaker")

        for pr in p.get("player_props") or []:
            _construir_analisis_prop(pr, p)
            todos_props.append(pr)

        ml_l = int(round(_safe_float(p.get("ml_local"), -110)))
        ml_v = int(round(_safe_float(p.get("ml_visitante"), -110)))
        nv_loc, nv_vis = no_vig_probabilities(ml_l, ml_v)

        for lado, equipo, momio, prob_m, prob_nv in [
            ("local", p["local"], ml_l, sim.get("prob_local", 50.0), nv_loc),
            ("visitante", p["visitante"], ml_v, sim.get("prob_visitante", 50.0), nv_vis),
        ]:
            ev, edge, kelly = calcular_ev_y_kelly(prob_m, momio, prob_nv)
            seleccion = f"{equipo} Moneyline"
            analisis_lista = _construir_analisis_pick_partido(
                p, sim, "Moneyline", seleccion, momio, prob_m, prob_nv, ev, edge, kelly
            )
            item = {
                "id": f"pk_{p['id']}_ml_{lado}",
                "deporte": dep,
                "dia_label": p["dia_label"],
                "hora_hermosillo": p["hora_hermosillo"],
                "partido": partido_str,
                "tipo": "Moneyline",
                "seleccion": seleccion,
                "momio": momio,
                "prob_modelo": prob_m,
                "prob_implicita": prob_nv,
                "ev_pct": ev,
                "edge_pct": edge,
                "kelly_pct": kelly,
                "fuente_momio": fuente,
                "confianza": (
                    "ELITE" if ev >= 7.5 and edge >= 4.0 else
                    "ALTA" if ev >= 4.0 and edge >= 2.2 else
                    "MEDIA-ALTA" if ev >= 1.2 else "ESPECULATIVA"
                ),
                "analisis_detallado": analisis_lista,
                "razonamiento": " ".join(analisis_lista),
            }
            if ev > 0.5:
                candidatos_picks.append(item)
            elif ev <= -4.5:
                apuestas_evitar.append(item)

        sp_l = _safe_float(p.get("spread_local"), -1.5)
        sp_odds = int(round(_safe_float(p.get("spread_odds_local"), -110)))
        prob_sp = sim.get("prob_spread_local", 50.0)
        imp_sp = implied_probability(sp_odds)
        ev_sp, edge_sp, kelly_sp = calcular_ev_y_kelly(prob_sp, sp_odds, imp_sp)
        sel_sp = f"{p['local']} {sp_l:+.1f}"
        analisis_sp = _construir_analisis_pick_partido(
            p, sim, "Hándicap", sel_sp, sp_odds, prob_sp, imp_sp, ev_sp, edge_sp, kelly_sp
        )
        item_sp = {
            "id": f"pk_{p['id']}_sp_loc",
            "deporte": dep,
            "dia_label": p["dia_label"],
            "hora_hermosillo": p["hora_hermosillo"],
            "partido": partido_str,
            "tipo": "Hándicap",
            "seleccion": sel_sp,
            "momio": sp_odds,
            "prob_modelo": prob_sp,
            "prob_implicita": imp_sp,
            "ev_pct": ev_sp,
            "edge_pct": edge_sp,
            "kelly_pct": kelly_sp,
            "fuente_momio": fuente,
            "confianza": "ELITE" if ev_sp >= 7.5 else ("ALTA" if ev_sp >= 4.0 else "MEDIA-ALTA"),
            "analisis_detallado": analisis_sp,
            "razonamiento": " ".join(analisis_sp),
        }
        if ev_sp > 1.0:
            candidatos_picks.append(item_sp)
        elif ev_sp <= -4.5:
            apuestas_evitar.append(item_sp)

        linea_tot = _safe_float(p.get("linea_total"), 220.0)
        for lado_tot, prob_t in [("Over", sim.get("prob_over", 50.0)), ("Under", sim.get("prob_under", 50.0))]:
            imp_t = implied_probability(-110)
            ev_t, edge_t, kelly_t = calcular_ev_y_kelly(prob_t, -110, imp_t)
            sel_t = f"{lado_tot} {linea_tot} Puntos/Goles"
            analisis_t = _construir_analisis_pick_partido(
                p, sim, "Total", sel_t, -110, prob_t, imp_t, ev_t, edge_t, kelly_t
            )
            item_t = {
                "id": f"pk_{p['id']}_tot_{lado_tot.lower()}",
                "deporte": dep,
                "dia_label": p["dia_label"],
                "hora_hermosillo": p["hora_hermosillo"],
                "partido": partido_str,
                "tipo": "Total",
                "seleccion": sel_t,
                "momio": -110,
                "prob_modelo": prob_t,
                "prob_implicita": imp_t,
                "ev_pct": ev_t,
                "edge_pct": edge_t,
                "kelly_pct": kelly_t,
                "fuente_momio": fuente,
                "confianza": "ELITE" if ev_t >= 7.5 else ("ALTA" if ev_t >= 4.0 else "MEDIA-ALTA"),
                "analisis_detallado": analisis_t,
                "razonamiento": " ".join(analisis_t),
            }
            if ev_t > 1.0:
                candidatos_picks.append(item_t)
            elif ev_t <= -4.5:
                apuestas_evitar.append(item_t)

    candidatos_picks.sort(key=lambda x: (x.get("ev_pct", 0), x.get("edge_pct", 0)), reverse=True)
    todos_props.sort(key=lambda x: (x.get("ev_pct", 0), x.get("hit_rate_l10", 0)), reverse=True)
    apuestas_evitar.sort(key=lambda x: x.get("ev_pct", 0))

    return candidatos_picks[:35], todos_props[:60], apuestas_evitar[:15]