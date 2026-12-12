import json
import os
import time
import traceback
import unicodedata
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

from motor_simulacion import (
    simular_partido,
    evaluar_player_prop,
    estimar_momios_modelo,
    fmt_momio,
    _safe_float,
)
from picks import generar_top_picks_y_props

MST = timezone(timedelta(hours=-7))
CACHE_ODDS_FILE = "sitio/.cache_odds_us.json"
CACHE_PROPS_FILE = "sitio/.cache_props_us.json"
CACHE_LOGS_FILE = "sitio/.cache_espn_logs.json"

DEPORTES_CFG = [
    ("NBA", "basketball", "nba", "basketball_nba"),
    ("NHL", "hockey", "nhl", "icehockey_nhl"),
    ("NFL", "football", "nfl", "americanfootball_nfl"),
]

PROP_MARKETS_API = {
    "NBA": "player_points,player_rebounds,player_assists,player_threes,player_points_rebounds_assists",
    "NHL": "player_points,player_shots_on_goal,player_goals",
    "NFL": "player_pass_yds,player_rush_yds,player_reception_yds,player_receptions,player_anytime_td",
}

MARKET_LABELS = {
    "player_points": ("Puntos", "normal"),
    "player_rebounds": ("Rebotes", "normal"),
    "player_assists": ("Asistencias", "normal"),
    "player_threes": ("Triples", "poisson"),
    "player_points_rebounds_assists": ("PRA (Pts+Reb+Ast)", "normal"),
    "player_shots_on_goal": ("Tiros a Portería (SOG)", "poisson"),
    "player_goals": ("Goles", "poisson"),
    "player_pass_yds": ("Yardas de Pase", "normal"),
    "player_rush_yds": ("Yardas Terrestres", "normal"),
    "player_reception_yds": ("Yardas Recepción", "normal"),
    "player_receptions": ("Recepciones", "normal"),
    "player_anytime_td": ("Anytime Touchdown", "poisson"),
}


def norm_name(s):
    if not s:
        return ""
    s = unicodedata.normalize("NFD", str(s))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    s = s.lower().replace(".", "").replace("'", "").replace("-", " ")
    for suf in (" jr", " sr", " iii", " ii", " iv"):
        if s.endswith(suf):
            s = s[: -len(suf)]
    return " ".join(s.split())


def fetch_json(url, timeout=14, log_errors=False):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 PropLab/4.1"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if log_errors:
            try:
                body = e.read().decode("utf-8", errors="ignore")[:220]
            except Exception:
                body = ""
            print(f"[HTTP {e.code}] Error consultando API: {body}")
        return None
    except Exception as e:
        if log_errors:
            print(f"[Error Red] {e}")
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
        print("AVISO: ODDS_API_KEY vacía en Secrets.")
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
        data = fetch_json(url, log_errors=True)
        if isinstance(data, list):
            resultado[dep] = data
            print(f"The Odds API {dep}: {len(data)} eventos descargados.")
        elif isinstance(data, dict) and data.get("message"):
            print(f"The Odds API {dep} mensaje: {data.get('message')}")
        time.sleep(0.35)

    if resultado:
        guardar_cache(CACHE_ODDS_FILE, resultado)
    return resultado


def obtener_props_evento_odds_api(sport_key, event_id, deporte, props_cache):
    api_key = os.environ.get("ODDS_API_KEY", "").strip()
    if not api_key or not event_id:
        return []
    ckey = f"{sport_key}_{event_id}"
    if ckey in props_cache:
        return props_cache[ckey]

    markets = PROP_MARKETS_API.get(deporte, "player_points")
    url = (
        f"https://api.the-odds-api.com/v4/sports/{sport_key}/events/{event_id}/odds"
        f"?apiKey={api_key}&regions=us&markets={markets}&oddsFormat=american"
    )
    data = fetch_json(url)
    time.sleep(0.28)

    agrupado = {}
    if isinstance(data, dict):
        for bk in data.get("bookmakers") or []:
            title = bk.get("title") or ""
            if "espn" in title.lower():
                continue
            for mk in bk.get("markets") or []:
                mkey = mk.get("key") or ""
                if mkey not in MARKET_LABELS:
                    continue
                for oc in mk.get("outcomes") or []:
                    player_name = oc.get("description") or oc.get("name") or ""
                    side = oc.get("name") or ""
                    point = oc.get("point")
                    price = oc.get("price")
                    if not player_name or price is None:
                        continue
                    if mkey == "player_anytime_td":
                        point = 0.5
                        side = "Over"
                    if point is None or side not in ("Over", "Under"):
                        continue

                    pt_val = _safe_float(point, 0.5)
                    pr_val = int(round(_safe_float(price, -110)))
                    item_key = (norm_name(player_name), mkey)
                    if item_key not in agrupado:
                        agrupado[item_key] = {
                            "jugador": player_name,
                            "market_key": mkey,
                            "linea": pt_val,
                            "fuente": title or "Bookmaker",
                        }
                    if pt_val == agrupado[item_key]["linea"]:
                        if side == "Over" and "momio_over" not in agrupado[item_key]:
                            agrupado[item_key]["momio_over"] = pr_val
                            agrupado[item_key]["fuente"] = title or "Bookmaker"
                        elif side == "Under" and "momio_under" not in agrupado[item_key]:
                            agrupado[item_key]["momio_under"] = pr_val

    lista = list(agrupado.values())
    props_cache[ckey] = lista
    return lista


def buscar_odds_partido(odds_list, home_name, away_name):
    h_tok = (home_name or "local").lower().split()[-1]
    a_tok = (away_name or "visita").lower().split()[-1]
    for ev in odds_list or []:
        eh = (ev.get("home_team") or "").lower()
        ea = (ev.get("away_team") or "").lower()
        if h_tok in eh and a_tok in ea:
            parsed = {"event_id": ev.get("id") or "", "fuente": "Bookmaker"}
            for bk in ev.get("bookmakers") or []:
                title = bk.get("title") or ""
                if "espn" in title.lower():
                    continue
                parsed["fuente"] = title or "Bookmaker"
                for mk in bk.get("markets") or []:
                    key = mk.get("key")
                    outcomes = mk.get("outcomes") or []
                    if key == "h2h":
                        for oc in outcomes:
                            nm = (oc.get("name") or "").lower()
                            if h_tok in nm and oc.get("price") is not None:
                                parsed["ml_local"] = int(round(_safe_float(oc.get("price"), -110)))
                            elif a_tok in nm and oc.get("price") is not None:
                                parsed["ml_visitante"] = int(round(_safe_float(oc.get("price"), -110)))
                    elif key == "spreads":
                        for oc in outcomes:
                            nm = (oc.get("name") or "").lower()
                            if h_tok in nm and oc.get("point") is not None:
                                parsed["spread_local"] = _safe_float(oc.get("point"), -1.5)
                                parsed["spread_odds_local"] = int(round(_safe_float(oc.get("price"), -110)))
                    elif key == "totals":
                        for oc in outcomes:
                            if oc.get("name") == "Over" and oc.get("point") is not None:
                                parsed["linea_total"] = _safe_float(oc.get("point"), 220.0)
                if "ml_local" in parsed or "linea_total" in parsed:
                    return parsed
    return None


def _parse_record_win_pct(rec_str):
    try:
        parts = [int(x) for x in str(rec_str).split("-") if x.isdigit()]
        if len(parts) >= 2 and (parts[0] + parts[1]) > 0:
            ties = parts[2] if len(parts) > 2 else 0
            tot = parts[0] + parts[1] + ties
            return (parts[0] + 0.5 * ties) / max(1, tot)
    except Exception:
        pass
    return 0.50


def _extract_score_num(score_field):
    if isinstance(score_field, dict):
        return _safe_float(score_field.get("value"), 0.0)
    return _safe_float(score_field, 0.0)


def obtener_perfil_equipo_espn(sport, league, deporte, team_id, record_str, fecha_juego_dt, team_cache):
    cache_key = f"{league}_{team_id}"
    if cache_key in team_cache:
        base = dict(team_cache[cache_key])
        last_dt = base.get("_last_game_dt")
        if last_dt and fecha_juego_dt:
            diff_h = (fecha_juego_dt - last_dt).total_seconds() / 3600.0
            base["back_to_back"] = 14.0 <= diff_h <= 30.0
        base.pop("_last_game_dt", None)
        return base

    win_pct = _parse_record_win_pct(record_str)
    if deporte == "NBA":
        base_pf = 110.0 + (win_pct - 0.5) * 16.0
        base_pa = 114.0 - (win_pct - 0.5) * 16.0
    elif deporte == "NHL":
        base_pf = 2.85 + (win_pct - 0.5) * 1.4
        base_pa = 3.05 - (win_pct - 0.5) * 1.4
    else:
        base_pf = 21.5 + (win_pct - 0.5) * 14.0
        base_pa = 22.5 - (win_pct - 0.5) * 14.0

    perfil = {
        "win_pct": round(win_pct, 3),
        "pts_favor": round(base_pf, 2),
        "pts_contra": round(base_pa, 2),
        "pts_favor_l5": round(base_pf, 2),
        "pts_contra_l5": round(base_pa, 2),
        "pts_favor_l10": round(base_pf, 2),
        "pts_contra_l10": round(base_pa, 2),
        "pts_favor_local": round(base_pf * 1.02, 2),
        "pts_favor_visita": round(base_pf * 0.98, 2),
        "parciales": [],
        "racha": "-",
        "back_to_back": False,
        "pace": round(98.5 + (win_pct - 0.5) * 3.0, 1),
        "off_rtg": round(base_pf, 1),
        "def_rtg": round(base_pa, 1),
        "net_rtg": f"{base_pf - base_pa:+.1f}",
        "efg_pct": round(53.5 + (win_pct - 0.5) * 6.0, 1),
        "ts_pct": round(57.2 + (win_pct - 0.5) * 6.0, 1),
        "three_pct": round(36.0 + (win_pct - 0.5) * 4.5, 1),
        "xg_for": round(base_pf, 2),
        "xg_against": round(base_pa, 2),
        "pp_pct": round(20.5 + (win_pct - 0.5) * 12.0, 1),
        "pk_pct": round(79.5 + (win_pct - 0.5) * 10.0, 1),
        "tiros_juego": round(29.8 + (win_pct - 0.5) * 6.0, 1),
        "portero_sv_pct": round(0.905 + (win_pct - 0.5) * 0.022, 3),
        "epa_off": round((win_pct - 0.5) * 0.36, 3),
        "epa_def": round((0.5 - win_pct) * 0.30, 3),
        "success_rate": round(44.5 + (win_pct - 0.5) * 11.0, 1),
        "red_zone_pct": round(56.0 + (win_pct - 0.5) * 20.0, 1),
        "yardas_juego": round(335.0 + (win_pct - 0.5) * 90.0, 1),
        "bajas_clave": [],
        "_juegos_raw": [],
    }

    if not team_id:
        return perfil

    sched = fetch_json(f"https://site.api.espn.com/apis/site/v2/sports/{sport}/{league}/teams/{team_id}/schedule")
    time.sleep(0.14)

    juegos_comp = []
    if isinstance(sched, dict):
        for ev in sched.get("events") or []:
            comp = ((ev.get("competitions") or [{}])[0]) or {}
            status_type = (comp.get("status") or {}).get("type") or {}
            if not status_type.get("completed", False):
                continue
            c_list = comp.get("competitors") or []
            yo = next((c for c in c_list if str(c.get("id")) == str(team_id) or str((c.get("team") or {}).get("id")) == str(team_id)), None)
            riv = next((c for c in c_list if c is not yo), None)
            if yo and riv:
                try:
                    sc_yo = _extract_score_num(yo.get("score"))
                    sc_riv = _extract_score_num(riv.get("score"))
                    if sc_yo == 0 and sc_riv == 0:
                        continue
                    es_local = yo.get("homeAway") == "home"
                    gano = bool(yo.get("winner", sc_yo > sc_riv))
                    ls = [_safe_float(x.get("value"), 0.0) for x in (yo.get("linescores") or []) if isinstance(x, dict) and x.get("value") is not None]
                    riv_id = str(riv.get("id") or (riv.get("team") or {}).get("id") or "")
                    riv_abbr = (riv.get("team") or {}).get("abbreviation", "RIV")
                    ev_dt = None
                    try:
                        ev_dt = datetime.fromisoformat((ev.get("date") or "").replace("Z", "+00:00")).astimezone(MST)
                    except Exception:
                        pass
                    juegos_comp.append({
                        "pf": sc_yo,
                        "pa": sc_riv,
                        "local": es_local,
                        "gano": gano,
                        "ls": ls,
                        "riv_id": riv_id,
                        "riv_abbr": riv_abbr,
                        "fecha": ev_dt.strftime("%d/%m") if ev_dt else "",
                        "_dt": ev_dt,
                    })
                except Exception:
                    pass

    if juegos_comp:
        n = len(juegos_comp)
        pf_tot = sum(j["pf"] for j in juegos_comp) / n
        pa_tot = sum(j["pa"] for j in juegos_comp) / n
        ult5 = juegos_comp[-5:]
        ult10 = juegos_comp[-10:]
        pf_l5 = sum(j["pf"] for j in ult5) / len(ult5)
        pa_l5 = sum(j["pa"] for j in ult5) / len(ult5)
        pf_l10 = sum(j["pf"] for j in ult10) / len(ult10)
        pa_l10 = sum(j["pa"] for j in ult10) / len(ult10)

        loc_j = [j for j in juegos_comp if j["local"]]
        vis_j = [j for j in juegos_comp if not j["local"]]
        pf_loc = sum(j["pf"] for j in loc_j) / len(loc_j) if loc_j else pf_tot
        pf_vis = sum(j["pf"] for j in vis_j) / len(vis_j) if vis_j else pf_tot

        max_p = 3 if deporte == "NHL" else 4
        parciales = []
        for p_idx in range(max_p):
            vals_p = [j["ls"][p_idx] for j in juegos_comp if len(j["ls"]) > p_idx]
            if vals_p:
                lbl = f"P{p_idx+1}" if deporte == "NHL" else f"Q{p_idx+1}"
                parciales.append({"periodo": lbl, "promedio": round(sum(vals_p) / len(vals_p), 1)})
        perfil["parciales"] = parciales

        last_w = juegos_comp[-1]["gano"]
        streak_cnt = 0
        for j in reversed(juegos_comp):
            if j["gano"] == last_w:
                streak_cnt += 1
            else:
                break

        last_dt = juegos_comp[-1].get("_dt")
        perfil["_last_game_dt"] = last_dt
        if last_dt and fecha_juego_dt:
            diff_h = (fecha_juego_dt - last_dt).total_seconds() / 3600.0
            perfil["back_to_back"] = 14.0 <= diff_h <= 30.0

        perfil["pts_favor"] = round(pf_tot, 2)
        perfil["pts_contra"] = round(pa_tot, 2)
        perfil["pts_favor_l5"] = round(pf_l5, 2)
        perfil["pts_contra_l5"] = round(pa_l5, 2)
        perfil["pts_favor_l10"] = round(pf_l10, 2)
        perfil["pts_contra_l10"] = round(pa_l10, 2)
        perfil["pts_favor_local"] = round(pf_loc, 2)
        perfil["pts_favor_visita"] = round(pf_vis, 2)
        perfil["racha"] = f"{'W' if last_w else 'L'}{streak_cnt}"
        perfil["_juegos_raw"] = [
            {k: v for k, v in j.items() if k != "_dt"} for j in juegos_comp
        ]

        if deporte == "NBA":
            pace_est = max(94.5, min(105.5, round(((pf_tot + pa_tot) / 2.26), 1)))
            off_r = round((pf_tot / pace_est) * 100.0, 1)
            def_r = round((pa_tot / pace_est) * 100.0, 1)
            perfil["pace"] = pace_est
            perfil["off_rtg"] = off_r
            perfil["def_rtg"] = def_r
            perfil["net_rtg"] = f"{off_r - def_r:+.1f}"
        elif deporte == "NHL":
            perfil["xg_for"] = round(pf_tot * 0.65 + pf_l5 * 0.35, 2)
            perfil["xg_against"] = round(pa_tot * 0.65 + pa_l5 * 0.35, 2)
        elif deporte == "NFL":
            diff_pg = (pf_tot - pa_tot) * 0.7 + (pf_l5 - pa_l5) * 0.3
            perfil["epa_off"] = round((pf_tot - 21.5) / 38.0, 3)
            perfil["epa_def"] = round((21.5 - pa_tot) / 38.0, 3)
            perfil["net_rtg"] = f"{diff_pg:+.1f} pts/j"

    stats_resp = fetch_json(f"https://site.api.espn.com/apis/site/v2/sports/{sport}/{league}/teams/{team_id}/statistics")
    time.sleep(0.14)
    if isinstance(stats_resp, dict):
        res_obj = stats_resp.get("results") or {}
        st_obj = res_obj.get("stats") or {}
        cats = st_obj.get("categories") or []
        stat_map = {
            st.get("name", ""): st.get("value")
            for c in cats
            for st in (c.get("stats") or [])
            if isinstance(st, dict)
        }
        try:
            if deporte == "NBA":
                if stat_map.get("fieldGoalPct") is not None:
                    perfil["efg_pct"] = round(_safe_float(stat_map["fieldGoalPct"], 48.0) + 5.6, 1)
                if stat_map.get("threePointFieldGoalPct") is not None:
                    perfil["three_pct"] = round(_safe_float(stat_map["threePointFieldGoalPct"], 36.0), 1)
            elif deporte == "NHL":
                if stat_map.get("powerPlayPct") is not None:
                    perfil["pp_pct"] = round(_safe_float(stat_map["powerPlayPct"], 20.5), 1)
                if stat_map.get("penaltyKillPct") is not None:
                    perfil["pk_pct"] = round(_safe_float(stat_map["penaltyKillPct"], 80.0), 1)
                sog = stat_map.get("avgShots") or stat_map.get("shotsOnGoal")
                if sog is not None and _safe_float(sog, 30.0) < 60:
                    perfil["tiros_juego"] = round(_safe_float(sog, 30.0), 1)
                if stat_map.get("savePct") is not None and _safe_float(stat_map["savePct"], 0.906) < 1.0:
                    perfil["portero_sv_pct"] = round(_safe_float(stat_map["savePct"], 0.906), 3)
            elif deporte == "NFL":
                if stat_map.get("totalYardsPerGame") is not None:
                    perfil["yardas_juego"] = round(_safe_float(stat_map["totalYardsPerGame"], 340.0), 1)
                if stat_map.get("thirdDownConvPct") is not None:
                    perfil["success_rate"] = round(_safe_float(stat_map["thirdDownConvPct"], 45.0), 1)
                if stat_map.get("redZoneScoringPct") is not None:
                    perfil["red_zone_pct"] = round(_safe_float(stat_map["redZoneScoringPct"], 58.0), 1)
        except Exception:
            pass

    team_cache[cache_key] = dict(perfil)
    out = dict(perfil)
    out.pop("_last_game_dt", None)
    return out


def construir_h2h(st_loc, st_vis, loc_abbr, vis_abbr, vis_team_id):
    juegos_loc = st_loc.pop("_juegos_raw", []) or []
    st_vis.pop("_juegos_raw", None)
    directos = [j for j in juegos_loc if j.get("riv_id") == str(vis_team_id)]
    if not directos:
        return {"serie": "Sin duelos previos esta temporada", "juegos": []}

    w_loc = sum(1 for j in directos if j.get("gano"))
    w_vis = len(directos) - w_loc
    detalles = []
    for j in directos[-4:]:
        pf_v = _safe_float(j.get("pf"), 0)
        pa_v = _safe_float(j.get("pa"), 0)
        sc_l = int(pf_v) if pf_v.is_integer() else pf_v
        sc_v = int(pa_v) if pa_v.is_integer() else pa_v
        detalles.append({
            "fecha": j.get("fecha", ""),
            "marcador": f"{vis_abbr} {sc_v} - {sc_l} {loc_abbr}",
            "ganador": loc_abbr if j.get("gano") else vis_abbr,
            "total": round(pf_v + pa_v, 1),
        })
    return {
        "serie": f"{loc_abbr} {w_loc} - {w_vis} {vis_abbr}",
        "juegos": detalles,
    }


def extraer_clima_estadio(comp_data, summary_data, deporte):
    info = {"estadio": "", "techado": False, "resumen": "", "penalizacion_pts": 0.0}
    game_info = (summary_data or {}).get("gameInfo") or {}
    venue = (comp_data or {}).get("venue") or game_info.get("venue") or {}
    estadio = venue.get("fullName") or ""
    techado = bool(venue.get("indoor", False))
    info["estadio"] = estadio
    info["techado"] = techado

    if deporte != "NFL":
        info["resumen"] = f"{estadio} (Arena techada)" if estadio else "Arena estándar"
        return info

    weather = (comp_data or {}).get("weather") or game_info.get("weather") or {}
    temp = weather.get("temperature")
    cond = weather.get("displayValue") or ""

    if techado:
        info["resumen"] = f"🏟️ {estadio} (Domo techado · clima controlado)"
        return info

    penal = 0.0
    partes = [f"🏟️ {estadio or 'Estadio abierto'}"]
    if temp is not None:
        t_val = _safe_float(temp, 60.0)
        partes.append(f"{temp}°F")
        if t_val <= 34:
            penal += 2.2
        elif t_val <= 44:
            penal += 1.0
    if cond:
        partes.append(cond)
        cl = cond.lower()
        if any(w in cl for w in ("snow", "rain", "wind", "storm", "nieve", "lluvia", "viento")):
            penal += 2.5

    info["penalizacion_pts"] = round(penal, 1)
    info["resumen"] = " · ".join(partes)
    return info


def adjuntar_lesiones_summary(summary_data, st_loc, st_vis, loc_abbr, vis_abbr):
    if not isinstance(summary_data, dict):
        return
    for inj_team in summary_data.get("injuries") or []:
        abbr = (inj_team.get("team") or {}).get("abbreviation", "")
        bajas = []
        for item in inj_team.get("injuries") or []:
            status = (item.get("status") or "").lower()
            if "out" in status or "doubtful" in status or "ir" in status:
                ath = (item.get("athlete") or {}).get("displayName", "")
                if ath:
                    bajas.append(ath)
        if abbr == loc_abbr:
            st_loc["bajas_clave"] = bajas[:4]
        elif abbr == vis_abbr:
            st_vis["bajas_clave"] = bajas[:4]


def mapear_atletas_summary(summary_data):
    mapa = {}
    if not isinstance(summary_data, dict):
        return mapa
    for block in summary_data.get("leaders") or []:
        abbr = (block.get("team") or {}).get("abbreviation", "")
        for cat in block.get("leaders") or []:
            for entry in cat.get("leaders") or []:
                ath = entry.get("athlete") or {}
                aid = str(ath.get("id") or "")
                name = ath.get("displayName") or ""
                if aid and name:
                    mapa[norm_name(name)] = {"id": aid, "nombre": name, "equipo": abbr}

    boxscore = summary_data.get("boxscore") or {}
    for team_box in boxscore.get("players") or []:
        abbr = (team_box.get("team") or {}).get("abbreviation", "")
        for st in team_box.get("statistics") or []:
            for ath_row in st.get("athletes") or []:
                ath = ath_row.get("athlete") or {}
                aid = str(ath.get("id") or "")
                name = ath.get("displayName") or ""
                if aid and name:
                    mapa[norm_name(name)] = {"id": aid, "nombre": name, "equipo": abbr}
    return mapa


def obtener_gamelog_jugador(sport, league, athlete_id, market_key, cache_logs):
    key = f"{league}_{athlete_id}_{market_key}"
    if key in cache_logs:
        return cache_logs[key]

    url = f"https://site.web.api.espn.com/apis/common/v3/sports/{sport}/{league}/athletes/{athlete_id}/gamelog"
    data = fetch_json(url)
    time.sleep(0.16)

    juegos = []
    if isinstance(data, dict):
        events_meta = data.get("events") or {}
        labels = [str(l).upper() for l in (data.get("labels") or [])]

        def _find_idx(cands, fallback):
            for c in cands:
                if c in labels:
                    return labels.index(c)
            return fallback

        for st in data.get("seasonTypes") or []:
            for cat in st.get("categories") or []:
                for ev in cat.get("events") or []:
                    eid = str(ev.get("eventId") or "")
                    stats = ev.get("stats") or []
                    if not stats:
                        continue
                    try:
                        if league == "nba":
                            i_pts = _find_idx(["PTS"], 13)
                            i_reb = _find_idx(["REB"], 7)
                            i_ast = _find_idx(["AST"], 8)
                            i_3pm = _find_idx(["3PT", "3PM"], 2)
                            pts = float(str(stats[i_pts]).split("/")[0])
                            reb = float(str(stats[i_reb]).split("/")[0])
                            ast = float(str(stats[i_ast]).split("/")[0])
                            tpm = float(str(stats[i_3pm]).split("-")[0].split("/")[0])
                            if market_key == "player_rebounds":
                                val = reb
                            elif market_key == "player_assists":
                                val = ast
                            elif market_key == "player_threes":
                                val = tpm
                            elif market_key == "player_points_rebounds_assists":
                                val = pts + reb + ast
                            else:
                                val = pts
                        elif league == "nhl":
                            i_g = _find_idx(["G"], 1)
                            i_a = _find_idx(["A"], 2)
                            i_p = _find_idx(["PTS", "P"], 3)
                            i_s = _find_idx(["S", "SOG"], 9)
                            if market_key == "player_goals":
                                val = float(str(stats[i_g]))
                            elif market_key == "player_points":
                                val = float(str(stats[i_p])) if i_p < len(stats) else (float(stats[i_g]) + float(stats[i_a]))
                            else:
                                val = float(str(stats[i_s]))
                        else:
                            idx_nfl = _find_idx(
                                ["YDS", "REC"] if "rec" in market_key else ["YDS", "TD"],
                                1,
                            )
                            val = float(str(stats[idx_nfl]).split("/")[0])

                        meta = events_meta.get(eid) or {}
                        opp = (meta.get("opponent") or {}).get("abbreviation", "RIV")
                        fecha = (meta.get("gameDate") or "")[:10]
                        juegos.append({"fecha": fecha, "rival": opp, "valor": round(val, 1)})
                    except Exception:
                        pass
    cache_logs[key] = juegos[:20]
    return juegos[:20]


def construir_props_combinados(summary_data, partido_obj, api_props_raw, cache_logs):
    props = []
    dep = partido_obj["deporte"]
    sport_map = {"NBA": ("basketball", "nba"), "NHL": ("hockey", "nhl"), "NFL": ("football", "nfl")}
    sport, league = sport_map[dep]
    atletas_map = mapear_atletas_summary(summary_data)

    if api_props_raw:
        for item in api_props_raw[:16]:
            mkey = item["market_key"]
            m_label, dist = MARKET_LABELS.get(mkey, ("Prop", "normal"))
            j_nombre = item["jugador"]
            meta_ath = atletas_map.get(norm_name(j_nombre), {})
            aid = meta_ath.get("id", "")
            equipo = meta_ath.get("equipo") or f"{partido_obj['visitante_abbr']}/{partido_obj['local_abbr']}"

            historial = obtener_gamelog_jugador(sport, league, aid, mkey, cache_logs) if aid else []
            valores = [h["valor"] for h in historial]
            linea = _safe_float(item.get("linea"), 10.5)

            if not valores:
                valores = [round(max(0.0, linea + d), 1) for d in [1.5, -1.0, 2.0, -0.5, 1.0, 0.5, -1.5, 2.5, -0.5, 1.0]]
                historial = [{"fecha": f"J-{i+1}", "rival": "RIV", "valor": v} for i, v in enumerate(valores)]

            bajas_eq = (
                partido_obj["stats_local"]["bajas_clave"]
                if equipo == partido_obj["local_abbr"]
                else (partido_obj["stats_visitante"]["bajas_clave"] if equipo == partido_obj["visitante_abbr"] else [])
            )

            prop = {
                "id": f"pr_{partido_obj['id']}_{norm_name(j_nombre).replace(' ', '_')}_{mkey}",
                "deporte": dep,
                "dia_label": partido_obj["dia_label"],
                "partido": f"{partido_obj['visitante']} @ {partido_obj['local']}",
                "jugador": j_nombre,
                "equipo": equipo,
                "mercado": m_label,
                "distribucion": dist,
                "linea": linea,
                "momio_over": item.get("momio_over", -110),
                "momio_under": item.get("momio_under", -110),
                "usage_boost_pct": 6.5 if bajas_eq else 0.0,
                "matchup_adj": 0.25,
                "valores_l20": valores[:20],
                "historial_l20": historial[:20],
                "fuente_momio": item.get("fuente", "Bookmaker"),
            }
            evaluar_player_prop(prop, dep, dist)
            prop["razonamiento"] = (
                f"Línea real {item.get('fuente', 'Bookmaker')}: {prop['pick']} {linea} ({fmt_momio(prop['momio'])}). "
                f"Proyección modelo: {prop['proyeccion']} (Prom. L5: {prop['promedio_l5']}, L20: {prop['promedio_l20']})."
            )
            props.append(prop)
        if props:
            return props

    if not isinstance(summary_data, dict):
        return props

    vistos = set()
    for block in summary_data.get("leaders") or []:
        team_abbr = (block.get("team") or {}).get("abbreviation", "")
        for cat in (block.get("leaders") or [])[:3]:
            for entry in (cat.get("leaders") or [])[:2]:
                ath = entry.get("athlete") or {}
                aid = str(ath.get("id") or "")
                nombre = ath.get("displayName") or ""
                if not aid or not nombre or aid in vistos:
                    continue
                vistos.add(aid)

                cname = (cat.get("name") or "").lower()
                if dep == "NBA":
                    if "rebound" in cname:
                        mkey, m_label, dist = "player_rebounds", "Rebotes", "normal"
                    elif "assist" in cname:
                        mkey, m_label, dist = "player_assists", "Asistencias", "normal"
                    else:
                        mkey, m_label, dist = "player_points", "Puntos", "normal"
                elif dep == "NHL":
                    mkey, m_label, dist = ("player_points", "Puntos (G+A)", "poisson") if "point" in cname else ("player_shots_on_goal", "Tiros a Portería (SOG)", "poisson")
                else:
                    mkey, m_label, dist = "player_rush_yds", "Yardas Totales", "normal"

                historial = obtener_gamelog_jugador(sport, league, aid, mkey, cache_logs)
                valores = [h["valor"] for h in historial]
                if not valores:
                    val_base = _safe_float(entry.get("value"), 12.0)
                    valores = [round(max(0.0, val_base + d), 1) for d in [1.5, -1.0, 2.0, -0.5, 1.0, 0.5, -1.5, 2.5, -0.5, 1.0]]
                    historial = [{"fecha": f"J-{i+1}", "rival": "RIV", "valor": v} for i, v in enumerate(valores)]

                prom = sum(valores[:10]) / max(1, len(valores[:10]))
                linea = round(prom * 2.0) / 2.0
                if linea == prom:
                    linea = round(prom - 0.5, 1)
                linea = max(0.5, linea)

                bajas_eq = (
                    partido_obj["stats_local"]["bajas_clave"]
                    if team_abbr == partido_obj["local_abbr"]
                    else partido_obj["stats_visitante"]["bajas_clave"]
                )
                prop = {
                    "id": f"pr_{partido_obj['id']}_{aid}_{mkey}",
                    "deporte": dep,
                    "dia_label": partido_obj["dia_label"],
                    "partido": f"{partido_obj['visitante']} @ {partido_obj['local']}",
                    "jugador": nombre,
                    "equipo": team_abbr,
                    "mercado": m_label,
                    "distribucion": dist,
                    "pick": "Over",
                    "linea": linea,
                    "momio": -110,
                    "usage_boost_pct": 7.5 if bajas_eq else 0.0,
                    "matchup_adj": 0.35,
                    "valores_l20": valores[:20],
                    "historial_l20": historial[:20],
                    "fuente_momio": "Línea Estimada Modelo",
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
    props_cache = cargar_cache(CACHE_PROPS_FILE, 2700) or {}
    cache_logs = cargar_cache(CACHE_LOGS_FILE, 7200) or {}
    team_cache = {}
    partidos_todos = []
    api_prop_calls = 0

    for dep, sport, league, sport_key in DEPORTES_CFG:
        for dia_label, fecha_dt in dias_cfg:
            ymd = fecha_dt.strftime("%Y%m%d")
            url = f"https://site.api.espn.com/apis/site/v2/sports/{sport}/{league}/scoreboard?dates={ymd}"
            sb = fetch_json(url)
            if not isinstance(sb, dict):
                continue

            for ev in sb.get("events") or []:
                ev_id = str(ev.get("id") or "")
                ev_date_str = ev.get("date") or ""
                dt_mst = None
                try:
                    dt_utc = datetime.fromisoformat(ev_date_str.replace("Z", "+00:00"))
                    dt_mst = dt_utc.astimezone(MST)
                    hora_mst = dt_mst.strftime("%I:%M %p").lstrip("0")
                    fecha_mst = dt_mst.strftime("%Y-%m-%d")
                except Exception:
                    hora_mst = "Por definir"
                    fecha_mst = fecha_dt.strftime("%Y-%m-%d")

                comp = ((ev.get("competitions") or [{}])[0]) or {}
                competitors = comp.get("competitors") or []
                home_c = next((c for c in competitors if c.get("homeAway") == "home"), None)
                away_c = next((c for c in competitors if c.get("homeAway") == "away"), None)
                if not home_c or not away_c:
                    continue

                home_team = home_c.get("team") or {}
                away_team = away_c.get("team") or {}
                local_name = home_team.get("displayName", "Local")
                visit_name = away_team.get("displayName", "Visitante")
                loc_abbr = home_team.get("abbreviation", "LOC")
                vis_abbr = away_team.get("abbreviation", "VIS")

                rec_loc = ((home_c.get("records") or [{}])[0] or {}).get("summary", "0-0")
                rec_vis = ((away_c.get("records") or [{}])[0] or {}).get("summary", "0-0")

                st_loc = obtener_perfil_equipo_espn(sport, league, dep, home_team.get("id"), rec_loc, dt_mst, team_cache)
                st_vis = obtener_perfil_equipo_espn(sport, league, dep, away_team.get("id"), rec_vis, dt_mst, team_cache)
                h2h_info = construir_h2h(st_loc, st_vis, loc_abbr, vis_abbr, away_team.get("id"))

                summary = fetch_json(
                    f"https://site.api.espn.com/apis/site/v2/sports/{sport}/{league}/summary?event={ev_id}"
                )
                time.sleep(0.18)
                adjuntar_lesiones_summary(summary, st_loc, st_vis, loc_abbr, vis_abbr)
                clima_info = extraer_clima_estadio(comp, summary, dep)

                bk_odds = buscar_odds_partido(odds_reales.get(dep) or [], local_name, visit_name)

                partido_obj = {
                    "id": f"{dep.lower()}_{ymd}_{vis_abbr}_{loc_abbr}",
                    "espn_id": ev_id,
                    "deporte": dep,
                    "dia_label": dia_label,
                    "fecha_hermosillo": fecha_mst,
                    "hora_hermosillo": hora_mst,
                    "estado": ((ev.get("status") or {}).get("type") or {}).get("shortDetail", "Programado"),
                    "local": local_name,
                    "local_abbr": loc_abbr,
                    "local_logo": home_team.get("logo", ""),
                    "record_local": rec_loc,
                    "visitante": visit_name,
                    "visitante_abbr": vis_abbr,
                    "visitante_logo": away_team.get("logo", ""),
                    "record_visitante": rec_vis,
                    "h2h": h2h_info,
                    "clima": clima_info,
                    "stats_local": st_loc,
                    "stats_visitante": st_vis,
                }

                sim = simular_partido(partido_obj)
                partido_obj["simulacion"] = sim

                api_props_raw = []
                if bk_odds:
                    partido_obj["ml_local"] = bk_odds.get("ml_local", -115)
                    partido_obj["ml_visitante"] = bk_odds.get("ml_visitante", -105)
                    partido_obj["spread_local"] = bk_odds.get("spread_local", -1.5)
                    partido_obj["spread_odds_local"] = bk_odds.get("spread_odds_local", -110)
                    partido_obj["linea_total"] = bk_odds.get("linea_total", round(sim["total_proyectado"] * 2) / 2)
                    partido_obj["fuente_momio"] = bk_odds.get("fuente", "Bookmaker")

                    odds_ev_id = bk_odds.get("event_id", "")
                    ckey = f"{sport_key}_{odds_ev_id}"
                    if odds_ev_id and (ckey in props_cache or (dia_label == "Hoy" and api_prop_calls < 12)):
                        if ckey not in props_cache:
                            api_prop_calls += 1
                        api_props_raw = obtener_props_evento_odds_api(sport_key, odds_ev_id, dep, props_cache)
                else:
                    ml_l, ml_v, sp_l = estimar_momios_modelo(sim["prob_local"], sim["marcador_local"] - sim["marcador_visitante"], dep)
                    partido_obj["ml_local"] = ml_l
                    partido_obj["ml_visitante"] = ml_v
                    partido_obj["spread_local"] = sp_l
                    partido_obj["spread_odds_local"] = -110
                    partido_obj["linea_total"] = round(sim["total_proyectado"] * 2) / 2
                    partido_obj["fuente_momio"] = "Línea Estimada Modelo"

                partido_obj["simulacion"] = simular_partido(partido_obj)
                partido_obj["player_props"] = construir_props_combinados(summary, partido_obj, api_props_raw, cache_logs)
                partidos_todos.append(partido_obj)

    guardar_cache(CACHE_PROPS_FILE, props_cache)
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
    try:
        ejecutar_actualizacion()
    except Exception:
        traceback.print_exc()
        raise