import json
import os
import time
import pandas as pd
import requests

# --- CONFIGURATIE ---
CLIENT_ID = os.environ.get('STRAVA_CLIENT_ID')
CLIENT_SECRET = os.environ.get('STRAVA_CLIENT_SECRET')
REFRESH_TOKEN = os.environ.get('STRAVA_REFRESH_TOKEN')

AUTH_URL = "https://www.strava.com/oauth/token"
ACTIVITIES_URL = "https://www.strava.com/api/v3/athlete/activities"
ACTIVITY_DETAIL_URL = "https://www.strava.com/api/v3/activities"
CSV_FILE = "activities.csv"
CACHE_FILE = "calories_cache.json"
MAX_DETAIL_CALLS = 80
REQUEST_TIMEOUT = 15

# --- ZELF GEDEFINIEERDE UITRUSTING (FIETSEN & SCHOENEN) ---
MANUAL_GEAR_MAP = {
    'g20191215': 'Adidas Adistar',
    'g28340688': 'New Balance Hierro V9',
    'g20403195': 'Meindl',
    'g13828248': 'New Balance Hierro V7',
    # Vul hier de juiste naam in voor het onbekende ID uit dashboard.html:
    # 'b16021840': 'Vul hier fietsnaam in',
}

# Fallback enkel wanneer Strava GEEN gear_id meestuurt op een fietsrit
FORCE_BIKE_FALLBACK = True

TYPE_MAP = {
    'Run': 'Hardlopen',
    'TrailRun': 'Hardlopen',
    'VirtualRun': 'Hardlopen',
    'Ride': 'Fietsrit',
    'GravelRide': 'Fietsrit',
    'MountainBikeRide': 'Fietsrit',
    'EBikeRide': 'Fietsrit',
    'EMountainBikeRide': 'Fietsrit',
    'Velomobile': 'Fietsrit',
    'VirtualRide': 'Virtuele fietsrit',
    'Walk': 'Wandelen',
    'Hike': 'Wandelen',
    'Swim': 'Zwemmen',
    'WeightTraining': 'Krachttraining',
    'Workout': 'Training',
    'Padel': 'Padel',
    'Tennis': 'Tennis',
    'IceSkate': 'Schaatsen',
}


def get_access_token():
    payload = {
        'client_id': CLIENT_ID,
        'client_secret': CLIENT_SECRET,
        'refresh_token': REFRESH_TOKEN,
        'grant_type': 'refresh_token',
        'f': 'json',
    }
    try:
        res = requests.post(AUTH_URL, data=payload, timeout=REQUEST_TIMEOUT)
        res.raise_for_status()
        return res.json()['access_token']
    except requests.RequestException as e:
        print(f"❌ Fout bij ophalen access token: {e}")
        raise SystemExit(1)


def translate_type(strava_type):
    return TYPE_MAP.get(strava_type, strava_type or 'Overig')


def load_calorie_cache():
    cache = {}
    if os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, 'r', encoding='utf-8') as f:
                cache = json.load(f)
        except (OSError, ValueError) as e:
            print(f"⚠️ Kon {CACHE_FILE} niet lezen: {e}")
    legacy_by_date = {}
    if os.path.exists(CSV_FILE):
        try:
            df_old = pd.read_csv(CSV_FILE)
            has_id = 'Activiteits-ID' in df_old.columns
            if 'Calorieën' in df_old.columns and 'Datum van activiteit' in df_old.columns:
                for _, row in df_old.iterrows():
                    val = pd.to_numeric(row['Calorieën'], errors='coerce')
                    if pd.notna(val) and val > 0:
                        if has_id and pd.notna(row['Activiteits-ID']):
                            cache.setdefault(str(int(row['Activiteits-ID'])), float(val))
                        legacy_by_date[str(row['Datum van activiteit'])] = float(val)
        except (OSError, ValueError) as e:
            print(f"⚠️ Kon oude CSV-cache niet laden: {e}")
    return cache, legacy_by_date


def save_calorie_cache(cache):
    try:
        with open(CACHE_FILE, 'w', encoding='utf-8') as f:
            json.dump(cache, f, indent=2)
    except OSError as e:
        print(f"⚠️ Kon {CACHE_FILE} niet opslaan: {e}")


def process_data():
    token = get_access_token()
    headers = {'Authorization': f"Bearer {token}"}
    cal_cache, legacy_by_date = load_calorie_cache()

    all_activities = []
    unmapped_gear = set()
    page = 1
    max_pages = 50  # Veiligheidslimiet: 10.000 activiteiten
    print("📥 Bezig met ophalen historie...")

    while page <= max_pages:
        try:
            r = requests.get(
                ACTIVITIES_URL,
                params={'per_page': 200, 'page': page},
                headers=headers,
                timeout=REQUEST_TIMEOUT,
            )
        except requests.RequestException as e:
            print(f"❌ Netwerkfout bij pagina {page}: {e}")
            raise SystemExit(1)

        if r.status_code != 200:
            print(f"❌ Strava weigert dienst (HTTP {r.status_code}). Waarschijnlijk API-limiet bereikt.")
            raise SystemExit(1)

        data = r.json()
        if isinstance(data, dict) and 'message' in data:
            print(f"❌ Foutmelding van Strava: {data['message']}")
            raise SystemExit(1)

        if not data:
            break

        all_activities.extend(data)
        if len(data) < 200:
            break
        page += 1

    if not all_activities:
        print("❌ Geen activiteiten gevonden.")
        raise SystemExit(1)

    clean_data = []
    api_calls = 0

    for a in all_activities:
        act_id = str(a['id'])
        dt = a['start_date_local'].replace('T', ' ').replace('Z', '')
        raw_type = a.get('sport_type') or a.get('type') or ''
        sport_type = translate_type(raw_type)

        gear_id = a.get('gear_id')
        if gear_id:
            if gear_id not in MANUAL_GEAR_MAP:
                unmapped_gear.add(gear_id)
            gear_name = MANUAL_GEAR_MAP.get(gear_id, gear_id)
        else:
            gear_name = ""

        if FORCE_BIKE_FALLBACK and not gear_name and sport_type in ['Fietsrit', 'Virtuele fietsrit']:
            gear_name = "Proracer" if dt < "2025-05-09" else "Merida Scultura 5000"

        if act_id in cal_cache:
            cal = cal_cache[act_id]
        elif dt in legacy_by_date:
            cal = legacy_by_date[dt]
            cal_cache[act_id] = cal
        elif api_calls < MAX_DETAIL_CALLS:
            cal = 0
            try:
                res = requests.get(
                    f"{ACTIVITY_DETAIL_URL}/{act_id}",
                    headers=headers,
                    timeout=REQUEST_TIMEOUT,
                )
                if res.status_code == 200:
                    detail = res.json()
                    cal = float(detail.get('calories') or 0)
                    cal_cache[act_id] = cal
                    api_calls += 1
                    time.sleep(0.5)
                elif res.status_code == 429:
                    print("⚠️ API-limiet bereikt tijdens ophalen calorieën. Rest bewaren we voor volgende run.")
                    api_calls = 999
                else:
                    print(f"⚠️ Detail ophalen mislukt voor {act_id} (HTTP {res.status_code}).")
            except requests.RequestException as e:
                print(f"⚠️ Timeout/netwerkfout bij activiteit {act_id}: {e}")
        else:
            cal = 0

        clean_data.append({
            'Activiteits-ID': act_id,
            'Datum van activiteit': dt,
            'Naam activiteit': a.get('name', ''),
            'Activiteitstype': sport_type,
            'Afstand': a.get('distance', 0) / 1000,
            'Hoogtemeters': a.get('total_elevation_gain', 0),
            'Beweegtijd': a.get('moving_time', 0),
            'Gemiddelde snelheid': a.get('average_speed', 0) * 3.6,
            'Gemiddelde hartslag': a.get('average_heartrate', ''),
            'Gemiddeld wattage': a.get('average_watts', ''),
            'Uitrusting voor activiteit': gear_name,
            'Calorieën': cal,
        })

    df = pd.DataFrame(clean_data)
    df.to_csv(CSV_FILE, index=False)
    save_calorie_cache(cal_cache)
    if unmapped_gear:
        print(f"ℹ️ Onbekende gear_id's gevonden (voeg toe aan MANUAL_GEAR_MAP): {sorted(unmapped_gear)}")
    print(f"💾 Klaar! {len(df)} activiteiten opgeslagen.")


if __name__ == "__main__":
    if not CLIENT_ID or not CLIENT_SECRET or not REFRESH_TOKEN:
        print("❌ Ontbrekende Strava API secrets (CLIENT_ID, CLIENT_SECRET of REFRESH_TOKEN).")
        raise SystemExit(1)
    process_data()
