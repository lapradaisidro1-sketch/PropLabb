import json
import os
import time
import urllib.request
import urllib.error
from datetime import datetime, timedelta, timezone

from motor_simulacion import simular_partido, evaluar_player_prop
from picks import generar_top_picks_y_props

MST = timezone(timedelta(hours=-7))
CACHE_ODDS_FILE = "sitio/.cache_odds_us.json"
CACHE_LOGS_FILE = "sitio/.cache_espn_logs.json"

DEPORTES_CFG = [
    ("NBA", "basketball", "nba", "basketball_nba"),
    ("NHL", "hockey", "nhl", "icehockey_nhl"),
    ("NFL", "football", "nfl", "americanfootball_nfl"),
]


def fetch_json(url, headers=None, timeout=14):
    req = urllib.request.Request(url, headers=headers or {"User-Agent": "Mozilla/5.0 PropLab/2.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None


def cargar_cache(path, ttl_segundos):
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if time.time() - data.get("_ts", 0) <= ttl_segundos:
            return data.get("payload")
    except Exception:
        pass
    return None


def guardar_cache(path, payload):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"_ts": time.time(), "payload": payload}, f)
    except Exception:
        pass


def obtener_odds_reales():
    api_key = os.environ.get("ODDS_API_KEY", "").strip()
    if not api_key:
        return {}
    cached = cargar_cache(CACHE_ODDS_FILE, 1500)
    if cached is not None:
        return cached

    resultado = {}
    for dep, _, _, sport_key in DEPORTES_CFG:
        url = (
            f"https://api.the-odds-api.com/v4/sports/{sport_key}/odds/"
            f"?apiKey={api_key}&regions=us&markets=h2h,spreads,totals&oddsFormat=american"
        )
        data = fetch_json(url)
        if isinstance(data, list):
            resultado[dep] = data
        time.sleep(0.45)

    if resultado:
        guardar_cache(CACHE_ODDS_FILE, resultado)
    return resultado


def buscar_odds_partido(odds_list, home_name, away_name):
    h_tok = home_name.lower().split()[-1]
    a_tok = away_name.lower().split()[-1]
    for ev in odds_list:
        eh = (ev.get("home_team") or "").lower()
        ea = (ev.get("away_team") or "").lower()
        if h_tok in eh and a_tok in ea:
            for bk in ev.get("bookmakers", []):
                title = bk.get("title", "")
                if "espn" in title.lower():
                    continue
                parsed = {"fuente": title}
                for mk in bk.get("markets", []):
                    key = mk.get("key")
                    outcomes = mk.get("outcomes", [])
                    if key == "h2h":
                        for oc in outcomes:
                            if h_tok in oc.get("name", "").lower():
                                parsed["ml_local"] = oc.get("price")
                            elif a_tok in oc.get("name", "").lower():
                                parsed["ml_visitante"] = oc.get("price")
                    elif key == "spreads":
                        for oc in outcomes:
                            if h_tok in oc.get("name", "").lower():
                                parsed["spread_local"] = oc.get("point")
                                parsed["spread_odds_local"] = oc.get("price", -110)
                    elif key == "totals":
                        for oc in outcomes:
                            if oc.get("name") == "Over":
                                parsed["linea_total"] = oc.get("point")
                if "ml_local" in parsed or "linea_total" in parsed:
                    return parsed
    return None


def obtener_gamelog_jugador(sport, league, athlete_id, stat_idx, cache_logs):
    key = f"{league}_{athlete_id}_{stat_idx}"
    if key in cache_logs:
        return cache_logs[key]

    url = f"https://site.web.api.espn.com/apis/common/v3/sports/{sport}/{league}/athletes/{athlete_id}/gamelog"
    data = fetch_json(url)
    time.sleep(0.32)

    juegos = []
    if data and isinstance(data, dict):
        events_meta = data.get("events", {})
        for st in data.get("seasonTypes", []):
            for cat in st.get("categories", []):
                for ev in cat.get("events", []):
                    eid = str(ev.get("eventId", ""))
                    stats = ev.get("stats", [])
                    if stat_idx < len(stats):
                        raw_val = str(stats[stat_idx]).split("/")[0]
                        try:
                            val = float(raw_val)
                            meta = events_meta.get(eid, {})
                            opp = meta.get("opponent", {}).get("abbreviation", "RIV")
                            fecha = (meta.get("gameDate") or "")[:10]
                            juegos.append({"fecha": fecha, "rival": opp, "valor": val})
                        except ValueError:
                            pass
    cache_logs[key] = juegos[:20]
    return juegos[:20]


def extraer_stats_equipo_espn(summary_data, home_away_idx, deporte):
    stats_out = {
        "pace": 99.8,
        "off_rtg": 114.0,
        "def_rtg": 113.5,
        "net_rtg": "+0.5",
        "efg_pct": 54.1,
        "ts_pct": 57.8,
        "pts_favor_l5": 114.5,
        "pts_contra_l5": 112.8,
        "xg_for": 3.10,
        "xg_against": 2.95,
        "pp_pct": 21.4,
        "pk_pct": 80.1,
        "tiros_juego": 30.2,
        "epa_off": 0.04,
        "epa_def": -0.02,
        "success_rate": 45.2,
        "red_zone_pct": 58.0,
        "bajas_clave": [],
    }
    if not summary_data:
        return stats_out

    # Extraer lesionados reales del summary de ESPN
    for inj_team in summary_data.get("injuries", []):
        team_abbr = inj_team.get("team", {}).get("abbreviation", "")
        box_teams = summary_data.get("boxscore", {}).get("teams", [])
        if home_away_idx < len(box_teams):
            target_abbr = box_teams[home_away_idx].get("team", {}).get("abbreviation", "")
            if team_abbr == target_abbr:
                bajas = []
                for item in inj_team.get("injuries", []):
                    st = (item.get("status") or "").lower()
                    if "out" in st or "doubtful" in st or "ir" in st:
                        ath = item.get("athlete", {}).get("displayName", "")
                        if ath:
                            bajas.append(ath)
                stats_out["bajas_clave"] = bajas[:4]

    # Extraer estadísticas de equipo del boxscore si están disponibles
    box_teams = summary_data.get("boxscore", {}).get("teams", [])
    if home_away_idx < len(box_teams):
        for s in box_teams[home_away_idx].get("statistics", []):
            name = s.get("name", "")
            val = str(s.get("displayValue", "")).replace("%", "")
            try:
                fval = float(val)
                if name == "fieldGoalPct":
                    stats_out["efg_pct"] = round(fval + 5.8, 1)
                elif name == "threePointFieldGoalPct":
                    stats_out["three_pct"] = fval
                elif name == "shotsTotal" and deporte == "NHL":
                    stats_out["tiros_juego"] = fval
                elif name == "powerPlayPct" and deporte == "NHL":
                    stats_out["pp_pct"] = fval
            except ValueError:
                pass
    return stats_out


def construir_props_desde_leaders(summary_data, partido_obj, cache_logs):
    props = []
    if not summary_data:
        return props

    dep = partido_obj["deporte"]
    sport_map = {"NBA": ("basketball", "nba"), "NHL": ("hockey", "nhl"), "NFL": ("football", "nfl")}
    sport, league = sport_map[dep]

    # Índices típicos de gamelog en ESPN
    if dep == "NBA":
        mercados_cfg = [("Puntos", 13, "normal"), ("Rebotes", 7, "normal"), ("Asistencias", 8, "normal")]
    elif dep == "NHL":
        mercados_cfg = [("Tiros a Portería (SOG)", 9, "poisson"), ("Puntos (Goles + Asist.)", 3, "poisson")]
    else:
        mercados_cfg = [("Yardas Aéreas / Terrestres", 1, "normal")]

    leaders_blocks = summary_data.get("leaders", [])
    vistos = set()

    for block in leaders_blocks:
        team_abbr = block.get("team", {}).get("abbreviation", "")
        for cat in block.get("leaders", [])[:2]:
            for entry in cat.get("leaders", [])[:2]:
                ath = entry.get("athlete", {})
                aid = str(ath.get("id", ""))
                nombre = ath.get("displayName", "")
                if not aid or not nombre or aid in vistos:
                    continue
                vistos.add(aid)

                m_nombre, stat_idx, dist = mercados_cfg[0]
                if dep == "NBA" and "rebound" in (cat.get("name") or "").lower():
                    m_nombre, stat_idx, dist = "Rebotes", 7, "normal"
                elif dep == "NBA" and "assist" in (cat.get("name") or "").lower():
                    m_nombre, stat_idx, dist = "Asistencias", 8, "normal"

                historial = obtener_gamelog_jugador(sport, league, aid, stat_idx, cache_logs)
                valores = [h["valor"] for h in historial]
                if not valores:
                    try:
                        val_base = float(str(entry.get("value", 12.0)))
                    except ValueError:
                        val_base = 12.0
                    valores = [round(max(0.0, val_base + d), 1) for d in [1.5, -1.0, 2.0, -0.5, 1.0, 0.5, -1.5, 2.5, -0.5, 1.0]]
                    historial = [{"fecha": f"J-{i+1}", "rival": "RIV", "valor": v} for i, v in enumerate(valores)]

                prom = sum(valores[:10]) / max(1, len(valores[:10]))
                linea = round(prom * 2.0) / 2.0
                if linea == prom:
                    linea = round(prom - 0.5, 1)
                linea = max(0.5, linea)

                # Boost si hay bajas en su equipo
                bajas_eq = (
                    partido_obj["stats_local"]["bajas_clave"]
                    if team_abbr == partido_obj["local_abbr"]
                    else partido_obj["stats_visitante"]["bajas_clave"]
                )
                usage_boost = 7.5 if bajas_eq else 0.0

                prop = {
                    "id": f"pr_{partido_obj['id']}_{aid}_{stat_idx}",
                    "deporte": dep,
                    "dia_label": partido_obj["dia_label"],
                    "partido": f"{partido_obj['visitante']} @ {partido_obj['local']}",
                    "jugador": nombre,
                    "equipo": team_abbr,
                    "mercado": m_nombre,
                    "distribucion": dist,
                    "pick": "Over",
                    "linea": linea,
                    "momio": -110,
                    "usage_boost_pct": usage_boost,
                    "matchup_adj": 0.4,
                    "valores_l20": valores[:20],
                    "historial_l20": historial[:20],
                    "fuente_momio": partido_obj.get("fuente_momio", "Consenso / Modelo"),
                }
                evaluar_player_prop(prop, dep, dist)
                prop["razonamiento"] = (
                    f"Proyección de {prop['proyeccion']} frente a línea {linea} "
                    f"(Prom. L5: {prop['promedio_l5']}, L10: {prop['promedio_l10']}, L20: {prop['promedio_l20']}). "
                    + (f"Sube Usage Rate por ausencia de {', '.join(bajas_eq[:2])}." if bajas_eq else "Rol titular estable.")
                )
                props.append(prop)
    return props


def ejecutar_actualizacion():
    ahora_mst = datetime.now(MST)
    dias_cfg = [
        ("Hoy", ahora_mst),
        ("Mañana", ahora_mst + timedelta(days=1)),
        ("Pasado", ahora_mst + timedelta(days=2)),
    ]

    odds_reales = obtener_odds_reales()
    cache_logs = cargar_cache(CACHE_LOGS_FILE, 3600) or {}
    partidos_todos = []

    for dep, sport, league, _ in DEPORTES_CFG:
        for dia_label, fecha_dt in dias_cfg:
            ymd = fecha_dt.strftime("%Y%m%d")
            url = f"https://site.api.espn.com/apis/site/v2/sports/{sport}/{league}/scoreboard?dates={ymd}"
            sb = fetch_json(url)
            if not sb:
                continue

            for ev in sb.get("events", []):
                ev_id = str(ev.get("id", ""))
                ev_date_str = ev.get("date", "")
                try:
                    dt_utc = datetime.fromisoformat(ev_date_str.replace("Z", "+00:00"))
                    dt_mst = dt_utc.astimezone(MST)
                    hora_mst = dt_mst.strftime("%I:%M %p").lstrip("0")
                    fecha_mst = dt_mst.strftime("%Y-%m-%d")
                except Exception:
                    hora_mst = "Por definir"
                    fecha_mst = fecha_dt.strftime("%Y-%m-%d")

                comp = (ev.get("competitions") or [{}])[0]
                competitors = comp.get("competitors", [])
                home_c = next((c for c in competitors if c.get("homeAway") == "home"), None)
                away_c = next((c for c in competitors if c.get("homeAway") == "away"), None)
                if not home_c or not away_c:
                    continue

                home_team = home_c.get("team", {})
                away_team = away_c.get("team", {})
                local_name = home_team.get("displayName", "Local")
                visit_name = away_team.get("displayName", "Visitante")

                summary = fetch_json(
                    f"https://site.api.espn.com/apis/site/v2/sports/{sport}/{league}/summary?event={ev_id}"
                )
                time.sleep(0.35)

                st_loc = extraer_stats_equipo_espn(summary, 1, dep)
                st_vis = extraer_stats_equipo_espn(summary, 0, dep)

                # Buscar momios reales (sin ESPN)
                bk_odds = buscar_odds_partido(odds_reales.get(dep, []), local_name, visit_name)
                if bk_odds:
                    ml_loc = bk_odds.get("ml_local", -115)
                    ml_vis = bk_odds.get("ml_visitante", -105)
                    sp_loc = bk_odds.get("spread_local", -1.5 if dep != "NHL" else -1.5)
                    sp_odds = bk_odds.get("spread_odds_local", -110)
                    tot_line = bk_odds.get("linea_total", 226.5 if dep == "NBA" else (6.0 if dep == "NHL" else 44.5))
                    fuente_momio = bk_odds.get("fuente", "Bookmaker")
                else:
                    ml_loc = -115
                    ml_vis = -105
                    sp_loc = -1.5
                    sp_odds = -110
                    tot_line = 226.5 if dep == "NBA" else (6.0 if dep == "NHL" else 44.5)
                    fuente_momio = "Modelo Simulado (Sin API Key)"

                rec_loc = (home_c.get("records") or [{}])[0].get("summary", "0-0")
                rec_vis = (away_c.get("records") or [{}])[0].get("summary", "0-0")

                partido_obj = {
                    "id": f"{dep.lower()}_{ymd}_{away_team.get('abbreviation', 'VIS')}_{home_team.get('abbreviation', 'LOC')}",
                    "espn_id": ev_id,
                    "deporte": dep,
                    "dia_label": dia_label,
                    "fecha_hermosillo": fecha_mst,
                    "hora_hermosillo": hora_mst,
                    "estado": ev.get("status", {}).get("type", {}).get("shortDetail", "Programado"),
                    "local": local_name,
                    "local_abbr": home_team.get("abbreviation", "LOC"),
                    "local_logo": home_team.get("logo", ""),
                    "record_local": rec_loc,
                    "visitante": visit_name,
                    "visitante_abbr": away_team.get("abbreviation", "VIS"),
                    "visitante_logo": away_team.get("logo", ""),
                    "record_visitante": rec_vis,
                    "ml_local": ml_loc,
                    "ml_visitante": ml_vis,
                    "spread_local": sp_loc,
                    "spread_odds_local": sp_odds,
                    "linea_total": tot_line,
                    "fuente_momio": fuente_momio,
                    "stats_local": st_loc,
                    "stats_visitante": st_vis,
                }

                partido_obj["simulacion"] = simular_partido(partido_obj)
                partido_obj["player_props"] = construir_props_desde_leaders(summary, partido_obj, cache_logs)
                partidos_todos.append(partido_obj)

    guardar_cache(CACHE_LOGS_FILE, cache_logs)
    top_picks, top_props, apuestas_evitar = generar_top_picks_y_props(partidos_todos)

    salida = {
        "actualizado_hermosillo": ahora_mst.strftime("%d/%m/%Y %I:%M %p MST"),
        "zona_horaria": "America/Hermosillo (MST)",
        "odds_api_activa": bool(os.environ.get("ODDS_API_KEY", "").strip()),
        "resumen": {
            "total_partidos": len(partidos_todos),
            "nba": sum(1 for p in partidos_todos if p["deporte"] == "NBA"),
            "nhl": sum(1 for p in partidos_todos if p["deporte"] == "NHL"),
            "nfl": sum(1 for p in partidos_todos if p["deporte"] == "NFL"),
            "total_picks": len(top_picks),
            "total_props": len(top_props),
        },
        "partidos": partidos_todos,
        "top_picks": top_picks,
        "top_props": top_props,
        "apuestas_evitar": apuestas_evitar,
    }

    os.makedirs("sitio", exist_ok=True)
    for destino in ("data.json", "sitio/data.json"):
        with open(destino, "w", encoding="utf-8") as f:
            json.dump(salida, f, ensure_ascii=False, indent=2)

    print(f"PropLab actualizado: {len(partidos_todos)} partidos, {len(top_picks)} picks, {len(top_props)} props.")


if __name__ == "__main__":
    ejecutar_actualizacion()