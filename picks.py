from motor_simulacion import (
    calcular_ev_y_kelly,
    no_vig_probabilities,
    implied_probability,
)


def clasificar_confianza(ev, edge):
    if ev >= 8.0 and edge >= 4.5:
        return "ELITE"
    if ev >= 4.5 and edge >= 2.5:
        return "ALTA"
    if ev >= 1.8 and edge >= 1.2:
        return "MEDIA-ALTA"
    if ev > 0:
        return "ESPECULATIVA"
    return "SIN VALOR"


def generar_top_picks_y_props(partidos):
    top_picks = []
    top_props = []
    apuestas_evitar = []

    for m in partidos:
        sim = m.get("simulacion", {})
        dep = m.get("deporte", "NBA")
        partido_str = f"{m['visitante']} @ {m['local']}"
        fuente = m.get("fuente_momio", "Bookmaker")

        # 1. Evaluar Moneyline (sin vig cuando ambos momios existen)
        ml_l = m.get("ml_local")
        ml_v = m.get("ml_visitante")
        if ml_l is not None and ml_v is not None:
            imp_l, imp_v = no_vig_probabilities(ml_l, ml_v)
            for lado, abbr, nombre, prob_mod, momio, imp in [
                ("local", m["local_abbr"], m["local"], sim.get("prob_local", 50.0), ml_l, imp_l),
                ("visitante", m["visitante_abbr"], m["visitante"], sim.get("prob_visitante", 50.0), ml_v, imp_v),
            ]:
                ev, edge, kelly = calcular_ev_y_kelly(prob_mod, momio, imp)
                item = {
                    "id": f"pk_ml_{m['id']}_{abbr}",
                    "deporte": dep,
                    "dia_label": m.get("dia_label", "Hoy"),
                    "partido": partido_str,
                    "hora_hermosillo": m.get("hora_hermosillo", ""),
                    "tipo": "Moneyline",
                    "seleccion": f"{nombre} ML",
                    "momio": momio,
                    "prob_modelo": prob_mod,
                    "prob_implicita": imp,
                    "edge_pct": edge,
                    "ev_pct": ev,
                    "kelly_pct": kelly,
                    "confianza": clasificar_confianza(ev, edge),
                    "fuente_momio": fuente,
                    "razonamiento": sim.get("analisis", {}).get("por_que_ganador", ""),
                }
                if ev >= 1.8 and edge >= 1.2:
                    top_picks.append(item)
                elif ev <= -4.5:
                    apuestas_evitar.append(item)

        # 2. Evaluar Spread / Puck Line
        sp_l = m.get("spread_local")
        sp_odds = m.get("spread_odds_local", -110)
        if sp_l is not None:
            prob_sp_l = sim.get("prob_spread_local", 50.0)
            prob_sp_v = sim.get("prob_spread_visitante", 50.0)
            for nombre, linea_sp, prob_mod in [
                (m["local"], sp_l, prob_sp_l),
                (m["visitante"], -sp_l, prob_sp_v),
            ]:
                ev, edge, kelly = calcular_ev_y_kelly(prob_mod, sp_odds)
                if ev >= 2.0 and edge >= 1.5:
                    top_picks.append({
                        "id": f"pk_sp_{m['id']}_{nombre[:4]}",
                        "deporte": dep,
                        "dia_label": m.get("dia_label", "Hoy"),
                        "partido": partido_str,
                        "hora_hermosillo": m.get("hora_hermosillo", ""),
                        "tipo": "Puck Line" if dep == "NHL" else "Hándicap (Spread)",
                        "seleccion": f"{nombre} {linea_sp:+.1f}",
                        "momio": sp_odds,
                        "prob_modelo": prob_mod,
                        "prob_implicita": implied_probability(sp_odds),
                        "edge_pct": edge,
                        "ev_pct": ev,
                        "kelly_pct": kelly,
                        "confianza": clasificar_confianza(ev, edge),
                        "fuente_momio": fuente,
                        "razonamiento": sim.get("analisis", {}).get("por_que_ganador", ""),
                    })

        # 3. Evaluar Total Over / Under
        tot_linea = m.get("linea_total")
        if tot_linea is not None:
            p_over = sim.get("prob_over", 50.0)
            p_under = sim.get("prob_under", 50.0)
            for lado_tot, prob_mod in [("Over", p_over), ("Under", p_under)]:
                ev, edge, kelly = calcular_ev_y_kelly(prob_mod, -110)
                if ev >= 2.0 and edge >= 1.5:
                    top_picks.append({
                        "id": f"pk_tot_{m['id']}_{lado_tot.lower()}",
                        "deporte": dep,
                        "dia_label": m.get("dia_label", "Hoy"),
                        "partido": partido_str,
                        "hora_hermosillo": m.get("hora_hermosillo", ""),
                        "tipo": "Total Goles" if dep == "NHL" else "Total Puntos",
                        "seleccion": f"{lado_tot} {tot_linea}",
                        "momio": -110,
                        "prob_modelo": prob_mod,
                        "prob_implicita": implied_probability(-110),
                        "edge_pct": edge,
                        "ev_pct": ev,
                        "kelly_pct": kelly,
                        "confianza": clasificar_confianza(ev, edge),
                        "fuente_momio": fuente,
                        "razonamiento": sim.get("analisis", {}).get("por_que_marcador", ""),
                    })

        # 4. Recopilar Player Props evaluados
        for pr in m.get("player_props", []):
            top_props.append(pr)

    top_picks.sort(key=lambda x: x.get("ev_pct", 0), reverse=True)
    top_props.sort(key=lambda x: x.get("ev_pct", 0), reverse=True)
    apuestas_evitar.sort(key=lambda x: x.get("ev_pct", 0))

    return top_picks[:35], top_props[:60], apuestas_evitar[:10]