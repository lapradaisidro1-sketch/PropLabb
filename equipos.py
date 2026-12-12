import datetime as dt
import json
import time
import urllib.error
import urllib.request

from momios import norm_text

ZONA_MST = dt.timezone(dt.timedelta(hours=-7))  # Hermosillo, Sonora (MST fijo)

LEAGUE_PATHS = {
    "NBA": "basketball/nba",
    "NHL": "hockey/nhl",
    "NFL": "football/nfl",
}

DAY_NAMES = {
    0: "Hoy",
    1: "Mañana",
    2: "Pasado",
}


def get_json(url, timeout=14):
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (PropLab/2.0; Hermosillo MST)",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None


def get_hermosillo_dates(days_ahead=2):
    now_mst = dt.datetime.now(ZONA_MST)
    today = now_mst.date()
    dates = []
    for offset in range(days_ahead + 1):
        d = today + dt.timedelta(days=offset)
        dates.append((offset, d, d.strftime("%Y%m%d")))
    return now_mst, dates


def parse_espn_utc_to_mst(iso_str):
    if not iso_str:
        return None
    try:
        clean = iso_str.replace("Z", "+00:00")
        utc_dt = dt.datetime.fromisoformat(clean)
        return utc_dt.astimezone(ZONA_MST)
    except Exception:
        return None


def _extract_pickcenter(summary_json):
    picks = summary_json.get("pickcenter", []) if summary_json else []
    if not picks:
        return {}
    p = picks[0]
    provider = (p.get("provider") or {}).get("name", "ESPN BET")
    out = {"bookmaker": provider, "real": True, "h2h": {}, "spreads": {}, "totals": {}}

    home_ml = ((p.get("homeTeamOdds") or {}).get("moneyLine"))
    away_ml = ((p.get("awayTeamOdds") or {}).get("moneyLine"))
    if home_ml is not None:
        out["h2h"]["home"] = int(home_ml)
    if away_ml is not None:
        out["h2h"]["away"] = int(away_ml)

    spread = p.get("spread")
    home_sp_odds = ((p.get("homeTeamOdds") or {}).get("spreadOdds")) or -110
    away_sp_odds = ((p.get("awayTeamOdds") or {}).get("spreadOdds")) or -110
    if spread is not None:
        sp = float(spread)
        out["spreads"]["home"] = {"point": sp, "price": int(home_sp_odds)}
        out["spreads"]["away"] = {"point": -sp, "price": int(away_sp_odds)}

    ou = p.get("overUnder")
    over_odds = p.get("overOdds") or -110
    under_odds = p.get("underOdds") or -110
    if ou is not None:
        out["totals"]["over"] = {"point": float(ou), "price": int(over_odds)}
        out["totals"]["under"] = {"point": float(ou), "price": int(under_odds)}

    if not out["h2h"] and not out["spreads"] and not out["totals"]:
        return {}
    return out


def _extract_injuries(summary_json):
    injuries_by_team = {}
    if not summary_json:
        return injuries_by_team
    for team_block in summary_json.get("injuries", []):
        team_info = team_block.get("team") or {}
        abbr = team_info.get("abbreviation", "")
        lst = []
        for item in team_block.get("injuries", []):
            athlete = item.get("athlete") or {}
            status = item.get("status", "Questionable")
            lst.append({
                "id": str(athlete.get("id", "")),
                "name": athlete.get("displayName", "Jugador"),
                "position": (athlete.get("position") or {}).get("abbreviation", ""),
                "status": status,
                "detail": item.get("shortComment") or item.get("longComment") or status,
            })
        if abbr:
            injuries_by_team[abbr] = lst
    return injuries_by_team


def _fetch_athlete_gamelog(sport_path, athlete_id, league):
    url = f"https://site.web.api.espn.com/apis/common/v3/sports/{sport_path}/athletes/{athlete_id}/gamelog"
    data = get_json(url, timeout=10)
    if not data:
        return {}

    labels = [lbl.upper() for lbl in data.get("labels", [])]
    if not labels:
        labels = [n.upper() for n in data.get("names", [])]

    events_map = data.get("events", {})
    raw_rows = []
    for st in data.get("seasonTypes", []):
        for cat in st.get("categories", []):
            for ev in cat.get("events", []):
                ev_id = str(ev.get("eventId", ""))
                stats = ev.get("stats", [])
                ev_meta = events_map.get(ev_id, {})
                game_date = ev_meta.get("gameDate", "")
                raw_rows.append((game_date, stats))

    raw_rows.sort(key=lambda x: x[0], reverse=True)
    recent = raw_rows[:10]
    if not recent or not labels:
        return {}

    def idx_of(candidates):
        for c in candidates:
            if c in labels:
                return labels.index(c)
        return -1

    parsed = {}
    if league == "NBA":
        mapping = {
            "player_points": ["PTS"],
            "player_rebounds": ["REB"],
            "player_assists": ["AST"],
            "player_threes": ["3PT", "3PM"],
            "minutes": ["MIN"],
            "fga": ["FG"],
        }
    elif league == "NHL":
        mapping = {
            "player_points": ["PTS", "P"],
            "player_goals": ["G"],
            "player_assists": ["A"],
            "player_shots_on_goal": ["S", "SOG"],
        }
    else:  # NFL
        mapping = {
            "player_pass_yds": ["YDS", "PYDS"],
            "player_rush_yds": ["CAR_YDS", "RYDS", "YDS"],
            "player_reception_yds": ["REC_YDS", "YDS"],
            "player_receptions": ["REC"],
            "player_anytime_td": ["TD", "PTD", "RTD"],
        }

    for stat_key, cands in mapping.items():
        idx = idx_of(cands)
        if idx == -1:
            continue
        vals = []
        for _, row in recent:
            if idx >= len(row):
                continue
            cell = str(row[idx]).strip()
            if "-" in cell and stat_key in ("player_threes", "fga"):
                parts = cell.split("-")
                try:
                    val = float(parts[0]) if stat_key == "player_threes" else float(parts[1])
                    vals.append(val)
                except ValueError:
                    pass
            else:
                try:
                    vals.append(float(cell))
                except ValueError:
                    pass
        if vals:
            parsed[stat_key] = vals

    if "player_points" in parsed and "player_rebounds" in parsed and "player_assists" in parsed:
        n = min(len(parsed["player_points"]), len(parsed["player_rebounds"]), len(parsed["player_assists"]))
        parsed["player_points_rebounds_assists"] = [
            round(parsed["player_points"][i] + parsed["player_rebounds"][i] + parsed["player_assists"][i], 1)
            for i in range(n)
        ]

    return parsed


def _extract_players_from_summary(summary_json, league, sport_path, home_abbr, away_abbr, injured_names_norm):
    players = []
    seen_ids = set()
    if not summary_json:
        return players

    # Extraer líderes y jugadores del boxscore/rosters
    leaders_blocks = summary_json.get("leaders", [])
    candidates = []

    for team_leader in leaders_blocks:
        t_info = team_leader.get("team") or {}
        t_abbr = t_info.get("abbreviation", "")
        is_home = t_abbr == home_abbr
        opp_abbr = away_abbr if is_home else home_abbr

        for cat in team_leader.get("leaders", []):
            cat_name = cat.get("name", "")
            for entry in cat.get("leaders", [])[:2]:
                ath = entry.get("athlete") or {}
                aid = str(ath.get("id", ""))
                aname = ath.get("displayName", "")
                if not aid or not aname or aid in seen_ids:
                    continue
                if norm_text(aname) in injured_names_norm:
                    continue
                seen_ids.add(aid)
                candidates.append({
                    "id": aid,
                    "name": aname,
                    "norm": norm_text(aname),
                    "team": t_abbr,
                    "opponent": opp_abbr,
                    "is_home": is_home,
                    "position": (ath.get("position") or {}).get("abbreviation", ""),
                    "headshot": (ath.get("headshot") or {}).get("href", ""),
                    "lead_cat": cat_name,
                    "lead_val": entry.get("value", 0),
                })

    # Limitar consultas detalladas de gamelog por partido para mantener ejecución rápida (<45s)
    for idx, p in enumerate(candidates[:8]):
        if idx > 0:
            time.sleep(0.12)
        logs = _fetch_athlete_gamelog(sport_path, p["id"], league)
        p["logs"] = logs
        players.append(p)

    return players


def fetch_schedule_and_context(days_ahead=2):
    now_mst, date_list = get_hermosillo_dates(days_ahead)
    target_dates_map = {d_obj: offset for offset, d_obj, _ in date_list}
    query_strs = sorted({d_str for _, _, d_str in date_list})

    # También incluir día siguiente UTC por partidos nocturnos MST
    extra_utc_day = (date_list[-1][1] + dt.timedelta(days=1)).strftime("%Y%m%d")
    if extra_utc_day not in query_strs:
        query_strs.append(extra_utc_day)

    all_games = {"NBA": [], "NHL": [], "NFL": []}
    seen_event_ids = set()

    for league, sport_path in LEAGUE_PATHS.items():
        for d_str in query_strs:
            url = f"https://site.api.espn.com/apis/site/v2/sports/{sport_path}/scoreboard?dates={d_str}"
            sb = get_json(url)
            if not sb:
                continue

            for ev in sb.get("events", []):
                ev_id = str(ev.get("id", ""))
                if not ev_id or ev_id in seen_event_ids:
                    continue

                mst_dt = parse_espn_utc_to_mst(ev.get("date", ""))
                if not mst_dt:
                    continue

                mst_date = mst_dt.date()
                if mst_date not in target_dates_map:
                    continue

                seen_event_ids.add(ev_id)
                day_offset = target_dates_map[mst_date]
                comp = (ev.get("competitions") or [{}])[0]
                competitors = comp.get("competitors", [])
                home_c = next((c for c in competitors if c.get("homeAway") == "home"), {})
                away_c = next((c for c in competitors if c.get("homeAway") == "away"), {})

                home_team = home_c.get("team") or {}
                away_team = away_c.get("team") or {}
                home_abbr = home_team.get("abbreviation", "LOC")
                away_abbr = away_team.get("abbreviation", "VIS")

                home_rec = ((home_c.get("records") or [{}])[0]).get("summary", "0-0")
                away_rec = ((away_c.get("records") or [{}])[0]).get("summary", "0-0")

                status_obj = (ev.get("status") or {}).get("type") or {}
                state = status_obj.get("state", "pre")
                status_detail = status_obj.get("shortDetail", mst_dt.strftime("%I:%M %p MST"))

                # Descargar summary para lesiones, pickcenter y líderes/gamelogs
                time.sleep(0.12)
                summary = get_json(f"https://site.api.espn.com/apis/site/v2/sports/{sport_path}/summary?event={ev_id}")
                injuries = _extract_injuries(summary)
                espn_odds = _extract_pickcenter(summary)

                injured_out_norm = set()
                for t_abbr, inj_list in injuries.items():
                    for inj in inj_list:
                        st_low = inj.get("status", "").lower()
                        if "out" in st_low or "doubtful" in st_low or "ir" in st_low:
                            injured_out_norm.add(norm_text(inj.get("name", "")))

                players = _extract_players_from_summary(
                    summary, league, sport_path, home_abbr, away_abbr, injured_out_norm
                )

                game_obj = {
                    "id": f"{league}_{ev_id}",
                    "espn_id": ev_id,
                    "league": league,
                    "day_offset": day_offset,
                    "day_label": DAY_NAMES.get(day_offset, "Hoy"),
                    "date_mst": mst_date.isoformat(),
                    "time_mst": mst_dt.strftime("%I:%M %p MST"),
                    "state": state,
                    "status_detail": status_detail,
                    "home_abbr": home_abbr,
                    "away_abbr": away_abbr,
                    "home_name": home_team.get("displayName", home_abbr),
                    "away_name": away_team.get("displayName", away_abbr),
                    "home_logo": home_team.get("logo", ""),
                    "away_logo": away_team.get("logo", ""),
                    "home_record": home_rec,
                    "away_record": away_rec,
                    "injuries": injuries,
                    "espn_odds": espn_odds,
                    "players": players,
                }
                all_games[league].append(game_obj)

    return now_mst, all_games
