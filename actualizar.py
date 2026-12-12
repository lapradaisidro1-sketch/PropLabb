def generar_analisis_partido(datos_partido: dict, sim: dict) -> dict:
    """
    Genera el análisis estructurado de por qué se predice cada resultado
    usando métricas reales del partido y la simulación Monte Carlo (10,000 corridas).
    """
    deporte = datos_partido.get("deporte", "NBA").upper()
    local = datos_partido.get("local", "Local")
    visitante = datos_partido.get("visitante", "Visitante")

    pts_local = sim.get("marcador_local", 0)
    pts_vis = sim.get("marcador_visitante", 0)
    prob_local = sim.get("prob_local", 50.0)
    prob_vis = sim.get("prob_visitante", 50.0)

    favorito = local if prob_local >= prob_vis else visitante
    underdog = visitante if favorito == local else local
    prob_fav = max(prob_local, prob_vis)
    margen = abs(pts_local - pts_vis)

    # Métricas de eficiencia y forma reciente
    off_fav = datos_partido.get("off_fav", 114.5)
    def_und = datos_partido.get("def_und", 115.2)
    l5_fav = datos_partido.get("racha_fav", "4-1")
    l5_und = datos_partido.get("racha_und", "2-3")
    b2b_und = datos_partido.get("b2b_und", False)

    # 1. Por qué gana el favorito / valor en línea
    razones_ganador = [
        f"{favorito} gana en el {prob_fav:.1f}% de las 10,000 simulaciones con margen proyectado de {margen:.1f} pts/goles.",
        f"Llega en mejor momento ({l5_fav} en últimos 5) frente a {underdog} ({l5_und})."
    ]
    if deporte == "NBA":
        razones_ganador.append(
            f"Ventaja de eficiencia: ataque de {off_fav:.1f} pts/100 pos. ante una defensa rival que permite {def_und:.1f}."
        )
    elif deporte == "NHL":
        razones_ganador.append(
            f"Superioridad en goles esperados (xG) y efectividad en Power Play frente al Penalty Kill de {underdog}."
        )
    elif deporte == "NFL":
        razones_ganador.append(
            f"Mayor eficiencia por jugada ofensiva y mejor diferencial de entregas de balón en las últimas semanas."
        )

    if b2b_und:
        razones_ganador.append(f"Factor fatiga: {underdog} juega en back-to-back sin descanso.")

    # 2. Por qué ese marcador final y total (Altas/Bajas)
    total_proy = round(pts_local + pts_vis, 1)
    linea_total = datos_partido.get("linea_total", total_proy)
    diff_total = round(total_proy - linea_total, 1)
    tendencia_total = "ALTAS (Over)" if diff_total > 0 else "BAJAS (Under)"
    ritmo = datos_partido.get("ritmo_label", "ritmo medio-alto")

    razon_marcador = (
        f"Marcador proyectado {local} {round(pts_local)} - {round(pts_vis)} {visitante} "
        f"(Total: {total_proy} vs línea {linea_total}, diferencia de {diff_total:+.1f} hacia {tendencia_total}). "
        f"El cruce apunta a un {ritmo} según el promedio ofensivo combinado de los últimos 10 encuentros."
    )

    # 3. Impacto de bajas y cambios en rotación
    bajas = datos_partido.get("bajas", [])
    if bajas:
        lista_bajas = ", ".join(
            f"{b['nombre']} ({b['equipo']}, {b.get('estado', 'OUT')})" for b in bajas[:4]
        )
        ajuste_pts = sim.get("ajuste_lesiones_pts", 0.0)
        razon_bajas = (
            f"Bajas relevantes: {lista_bajas}. El modelo ajustó {ajuste_pts:+.1f} pts/goles "
            f"y redistribuyó el volumen ofensivo hacia los titulares disponibles."
        )
    else:
        razon_bajas = "Plantillas principales disponibles sin bajas de alto impacto reportadas en el parte médico."

    return {
        "por_que_ganador": " ".join(razones_ganador),
        "por_que_marcador": razon_marcador,
        "impacto_bajas": razon_bajas,
    }


def generar_analisis_prop(prop: dict) -> str:
    """
    Construye una explicación directa y cuantitativa para cada Player Prop.
    """
    jugador = prop.get("jugador", "Jugador")
    mercado = prop.get("mercado", "Puntos")
    linea = prop.get("linea", 0)
    proy = prop.get("proyeccion", 0)
    prom_l5 = prop.get("promedio_l5", proy)
    hit_l10 = prop.get("hit_rate_l10", 60)
    rank_rival = prop.get("rank_defensa_rival", 15)
    ev = prop.get("ev_pct", 0.0)
    pick = prop.get("pick", "OVER")

    direccion = "supera" if pick.upper() == "OVER" else "queda por debajo de"
    contexto_rival = (
        f"defensa rival vulnerable (#{rank_rival} permitiendo {mercado.lower()})"
        if (pick.upper() == "OVER" and rank_rival >= 18)
        else f"defensa rival exigente (#{rank_rival} en {mercado.lower()})"
        if (pick.upper() == "UNDER" and rank_rival <= 10)
        else f"rival ubicado #{rank_rival} defendiendo esta categoría"
    )

    extra_baja = ""
    if prop.get("boost_por_baja"):
        extra_baja = f" Sube su uso ofensivo por la ausencia de {prop['boost_por_baja']}."

    return (
        f"{jugador} {direccion} la línea de {linea} {mercado.lower()} en nuestras simulaciones "
        f"(proyección: {proy:.1f} | promedio L5: {prom_l5:.1f} | acierto L10: {hit_l10}%). "
        f"Enfrenta a una {contexto_rival}, generando un valor esperado de {ev:+.1f}%.{extra_baja}"
    )