import calendar
import html as html_lib
import os
import re
import warnings
from datetime import datetime, timedelta
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

try:
    from zoneinfo import ZoneInfo
    LOCAL_TZ = ZoneInfo("Europe/Brussels")
except Exception:
    LOCAL_TZ = None

warnings.filterwarnings("ignore", category=UserWarning)

# --- CONFIGURATIE ---
PLOT_CONFIG = {
    'displayModeBar': False,
    'staticPlot': False,
    'scrollZoom': False,
    'responsive': True,
}

HR_ZONES = {
    'Z1 Herstel': 135,
    'Z2 Duur': 152,
    'Z3 Tempo': 168,
    'Z4 Drempel': 180,
    'Z5 Max': 220,
}

BICKY_KCAL = 550          # ~kcal in een Bicky Cheese
EVEREST_M = 8849          # hoogtemeters van zeeniveau tot top
SHOE_WEAR_KM = 700        # richtwaarde vervanging loopschoenen (km)

# Pad naar je aparte doelenbestand OF een gepubliceerde Google Sheets CSV-URL
GOALS_SOURCE = "doelen.csv"

GOAL_ICONS = {
    'fietsen': '🚴',
    'zwift': '👾',
    'lopen': '🏃',
    'hardlopen': '🏃',
    'wandelen': '🚶',
    'zwemmen': '🏊',
    'padel': '🎾',
    'kracht': '🏋️',
    'krachttraining': '🏋️',
}

YEAR_GOALS_KM = {}
GOALS_BY_YEAR = {}

# --- KLEURPALET: TROPISCHE ZONSONDERGANG (DONKER) ---
COLORS = {
    'primary': '#2de2e6',
    'pink': '#ff4d8d',
    'amber': '#ffb347',
    'coral': '#ff6b6b',
    'violet': '#b07cff',
    'mint': '#2ce69b',
    'blue': '#38bdf8',
    'bg': '#0e0819',
    'text': '#f7f3ff',
    'text_light': '#a9a0c7',
    'ref_gray': '#4a3f66',
    'bike_out': '#2de2e6',
    'zwift': '#ff4d8d',
    'run': '#ffb347',
    'swim': '#38bdf8',
    'padel': '#2ce69b',
    'walk': '#b07cff',
    'strength': '#ff6b6b',
    'default': '#a9a0c7',
    'z1': '#2ce69b',
    'z2': '#ffd166',
    'z3': '#ff9f43',
    'z4': '#ff6b6b',
    'z5': '#ff4d8d',
}

CAT_COLORS = {
    'Fiets': COLORS['bike_out'],
    'Zwift': COLORS['zwift'],
    'Hardlopen': COLORS['run'],
    'Wandelen': COLORS['walk'],
    'Padel': COLORS['padel'],
    'Zwemmen': COLORS['swim'],
    'Krachttraining': COLORS['strength'],
    'Overig': COLORS['default'],
}

YEAR_COLORS = ['#ff4d8d', '#2de2e6', '#ffb347', '#b07cff', '#2ce69b']
DISTANCE_CATEGORIES = ['Fiets', 'Zwift', 'Hardlopen', 'Wandelen']
NL_MONTHS = ['Jan', 'Feb', 'Mrt', 'Apr', 'Mei', 'Jun', 'Jul', 'Aug', 'Sep', 'Okt', 'Nov', 'Dec']
PLOTLY_FONT = dict(color=COLORS['text_light'], family='Poppins, sans-serif')
PLOTLY_GRID = 'rgba(255, 180, 220, 0.08)'


# --- DOELEN INLADEN UIT DOELEN.CSV (OF GOOGLE SHEETS CSV-URL) ---
def parse_goal_month_day(raw_date, fallback_year):
    """Accepteert DD-MM, DD/MM, DD-MM-YYYY of YYYY-MM-DD."""
    s = str(raw_date).strip().replace('/', '-')
    if not s or s.lower() == 'nan':
        return None
    parts = s.split('-')
    try:
        if len(parts) == 3 and len(parts[0]) == 4:
            y, m, d = int(parts[0]), int(parts[1]), int(parts[2])
        elif len(parts) == 3:
            d, m, y = int(parts[0]), int(parts[1]), int(parts[2])
        elif len(parts) == 2:
            d, m, y = int(parts[0]), int(parts[1]), int(fallback_year)
        else:
            return None
        datetime(y, m, d)  # controleert of de datum echt bestaat
        return (m, d)
    except ValueError:
        return None


def load_goals(source=GOALS_SOURCE):
    """Leest jaardoelen en evenementen uit doelen.csv of een CSV-URL."""
    year_goals_km = {}
    goals_by_year = {}

    is_url = str(source).startswith(("http://", "https://"))
    if not is_url and not os.path.exists(source):
        print(f"ℹ️ {source} niet gevonden — geen doelen geladen.")
        return year_goals_km, goals_by_year

    try:
        # sep=None herkent automatisch ';' en ','; utf-8-sig verwerkt Excel-BOM
        df_g = pd.read_csv(source, sep=None, engine='python', encoding='utf-8-sig', dtype=str)
        df_g.columns = [c.strip().lower() for c in df_g.columns]
    except Exception as e:
        print(f"⚠️ Kon doelen niet laden uit {source}: {e}")
        return year_goals_km, goals_by_year

    for idx, row in df_g.iterrows():
        raw_yr = str(row.get('jaar', '')).strip()
        if not raw_yr or raw_yr.lower() == 'nan':
            continue
        try:
            yr = int(float(raw_yr))
        except ValueError:
            print(f"⚠️ Rij {idx + 2} overgeslagen: ongeldig jaar '{raw_yr}'")
            continue

        g_type = str(row.get('type', '')).strip()
        g_type_low = '' if g_type.lower() == 'nan' else g_type.lower()
        name = str(row.get('naam', '')).strip()
        if name.lower() == 'nan':
            name = ''

        raw_km = str(row.get('km_doel', '')).strip().replace(',', '.')
        km_val = None
        if raw_km and raw_km.lower() != 'nan':
            try:
                km_val = float(raw_km)
            except ValueError:
                print(f"⚠️ Rij {idx + 2}: ongeldig km_doel '{raw_km}'")

        if g_type_low == 'jaardoel':
            if km_val and km_val > 0:
                year_goals_km[yr] = km_val
            continue

        md = parse_goal_month_day(row.get('datum', ''), yr)
        if not md:
            print(f"⚠️ Rij {idx + 2} overgeslagen: ongeldige datum '{row.get('datum', '')}'")
            continue

        m, d = md
        goals_by_year.setdefault(yr, []).append({
            "date": f"{m:02d}-{d:02d}",
            "type": g_type or "Overig",
            "name": name or "Doel",
            "km": km_val,
        })

    for yr in goals_by_year:
        goals_by_year[yr].sort(key=lambda g: g["date"])

    return year_goals_km, goals_by_year


def get_plotly_head_tags():
    """Haalt exact één keer de juiste Plotly CDN-tag op voor in <head>."""
    dummy = go.Figure().to_html(full_html=False, include_plotlyjs='cdn')
    config_m = re.search(r'<script[^>]*>window\.PlotlyConfig\s*=.*?</script>', dummy, re.S)
    cdn_m = re.search(r'<script[^>]*src="https://cdn\.plot\.ly/[^"]+"[^>]*></script>', dummy)
    if cdn_m:
        parts = [config_m.group(0)] if config_m else []
        parts.append(cdn_m.group(0))
        return "\n".join(parts)
    from plotly.offline import get_plotlyjs
    return f"<script>{get_plotlyjs()}</script>"


def chart_to_html(fig):
    """Rendert een Plotly-grafiek zonder extra CDN-script (Plotly staat al in <head>)."""
    return fig.to_html(full_html=False, include_plotlyjs=False, config=PLOT_CONFIG)


def get_now():
    return datetime.now(LOCAL_TZ).replace(tzinfo=None) if LOCAL_TZ else datetime.now()


# --- BELGISCHE NOTATIE & HELPERS ---
def fmt_int(val):
    return f"{int(round(val)):,}".replace(",", ".")


def fmt_dec(val, decimals=1):
    s = f"{float(val):,.{decimals}f}"
    return s.replace(",", "_").replace(".", ",").replace("_", ".")


def esc(text):
    return html_lib.escape(str(text)) if pd.notna(text) else ""


def solve_dates(date_str):
    if pd.isna(date_str) or str(date_str).strip() == "":
        return pd.NaT
    raw = str(date_str).strip()
    iso = pd.to_datetime(raw, errors='coerce')
    if pd.notna(iso) and re.match(r'^\d{4}-\d{2}-\d{2}', raw):
        return iso
    d_map = {
        'jan': 1, 'feb': 2, 'mrt': 3, 'apr': 4, 'mei': 5, 'jun': 6,
        'jul': 7, 'aug': 8, 'sep': 9, 'okt': 10, 'nov': 11, 'dec': 12,
    }
    try:
        clean = re.sub(r'[^a-zA-Z0-9\s:]', '', raw.lower())
        parts = clean.split()
        day, month_str, year = int(parts[0]), parts[1][:3], int(parts[2])
        hour, minute = 12, 0
        if len(parts) >= 4 and ':' in parts[3]:
            hm = parts[3].split(':')
            hour, minute = int(hm[0]), int(hm[1])
        return pd.Timestamp(year=year, month=d_map.get(month_str, 1), day=day, hour=hour, minute=minute)
    except Exception:
        return iso


def determine_category(row):
    t = str(row.get('Activiteitstype', '')).lower().strip()
    n = str(row.get('Naam', '')).lower().strip()
    if 'virtu' in t or 'zwift' in n or 'mywhoosh' in n or 'my woosh' in n:
        return 'Zwift'
    if any(x in t for x in ['kracht', 'weight', 'gym', 'fitness']) or any(x in n for x in ['kracht', 'gym', 'fitness']):
        return 'Krachttraining'
    if any(x in t for x in ['fiets', 'ride', 'gravel', 'mtb', 'cycle', 'wieler', 'velomobiel', 'e-bike', 'ebike']):
        return 'Fiets'
    if any(x in t for x in ['hardloop', 'run', 'jog', 'lopen', 'loop']):
        return 'Hardlopen'
    if 'zwem' in t or 'swim' in t:
        return 'Zwemmen'
    if any(x in t for x in ['wandel', 'hike', 'walk']):
        return 'Wandelen'
    if any(x in t for x in ['padel', 'tennis', 'squash']):
        return 'Padel'
    if t in ['training', 'workout']:
        return 'Padel'
    return 'Overig'


def get_sport_style(cat):
    styles = {
        'Fiets': ('🚴', COLORS['bike_out']),
        'Zwift': ('👾', COLORS['zwift']),
        'Hardlopen': ('🏃', COLORS['run']),
        'Wandelen': ('🚶', COLORS['walk']),
        'Padel': ('🎾', COLORS['padel']),
        'Zwemmen': ('🏊', COLORS['swim']),
        'Krachttraining': ('🏋️', COLORS['strength']),
    }
    return styles.get(cat, ('🏅', COLORS['default']))


def determine_zone(hr):
    if pd.isna(hr) or hr <= 0:
        return 'Onbekend'
    if hr < HR_ZONES['Z1 Herstel']:
        return 'Z1 Herstel'
    if hr < HR_ZONES['Z2 Duur']:
        return 'Z2 Duur'
    if hr < HR_ZONES['Z3 Tempo']:
        return 'Z3 Tempo'
    if hr < HR_ZONES['Z4 Drempel']:
        return 'Z4 Drempel'
    return 'Z5 Max'


def weighted_mean_hr(df_sub):
    valid = df_sub[(df_sub['Hartslag'].notna()) & (df_sub['Hartslag'] > 0) & (df_sub['Beweegtijd_sec'] > 0)]
    if valid.empty:
        return np.nan
    return float(np.average(valid['Hartslag'], weights=valid['Beweegtijd_sec']))


def format_time(seconds):
    if pd.isna(seconds) or seconds <= 0:
        return '-'
    h, r = divmod(int(seconds), 3600)
    m, _ = divmod(r, 60)
    return f'{h}u {m:02d}m'


def format_diff_html(cur, prev, unit="", decimals=1):
    if pd.isna(prev) and cur == 0:
        return '<span class="diff diff-flat">-</span>'
    diff = cur - (prev if pd.notna(prev) else 0)
    if abs(diff) < (0.05 if decimals > 0 else 0.5):
        return f'<span class="diff diff-flat">= 0{(" " + unit) if unit else ""}</span>'
    cls = 'diff-up' if diff > 0 else 'diff-down'
    arrow = "▲" if diff > 0 else "▼"
    val_str = fmt_int(abs(diff)) if decimals == 0 else fmt_dec(abs(diff), decimals)
    suffix = f" {unit}" if unit else ""
    return f'<span class="diff {cls}">{arrow} {val_str}{suffix}</span>'


def base_layout(title, height=310, margin=None):
    return dict(
        title=dict(text=title, font=dict(color=COLORS['text'], size=14, family='Barlow Condensed, Poppins, sans-serif')),
        template='plotly_dark',
        margin=margin or dict(t=52, b=52, l=10, r=10),
        height=height,
        paper_bgcolor='rgba(0,0,0,0)',
        plot_bgcolor='rgba(0,0,0,0)',
        font=PLOTLY_FONT,
    )


# --- GRAFIEKEN ---
def create_ytd_chart(df, focus_year, now):
    fig = go.Figure()
    years_to_plot = sorted(df['Jaar'].unique(), reverse=True)[:5]

    for i, y in enumerate(years_to_plot):
        df_y = df[df['Jaar'] == y].groupby('Day')['Afstand_km'].sum().reset_index()
        if df_y.empty:
            continue
        max_days = 366 if calendar.isleap(int(y)) else 365
        all_days = pd.DataFrame({'Day': range(1, max_days + 1)})
        df_y = pd.merge(all_days, df_y, on='Day', how='left').fillna(0)
        df_y['Cum_Afstand'] = df_y['Afstand_km'].cumsum()

        if y == now.year:
            current_day = now.timetuple().tm_yday
            df_y.loc[df_y['Day'] > current_day, 'Cum_Afstand'] = np.nan

        color = YEAR_COLORS[i % len(YEAR_COLORS)]
        width = 4 if y == focus_year else 2
        fig.add_trace(go.Scatter(
            x=df_y['Day'].tolist(),
            y=[None if pd.isna(v) else float(v) for v in df_y['Cum_Afstand']],
            mode='lines', name=str(y),
            line=dict(color=color, width=width),
            opacity=1.0 if y == focus_year else 0.7,
            hovertemplate=f"<b>{y}</b><br>Dag %{{x}}<br>%{{y:,.0f}} km<extra></extra>",
        ))

    goal_km = YEAR_GOALS_KM.get(int(focus_year))
    if goal_km:
        max_d = 366 if calendar.isleap(int(focus_year)) else 365
        fig.add_trace(go.Scatter(
            x=[1, max_d], y=[0, float(goal_km)],
            mode='lines', name=f"Doel {fmt_int(goal_km)} km",
            line=dict(color='rgba(255, 179, 71, 0.55)', width=2, dash='dash'),
            hovertemplate="Doeltempo<br>Dag %{x}: %{y:,.0f} km<extra></extra>",
        ))

    layout = base_layout("Cumulatieve Afstand (km)", height=360, margin=dict(t=52, b=52, l=6, r=6))
    layout.update(
        xaxis=dict(title="", showgrid=False, fixedrange=True),
        yaxis=dict(title="", showgrid=True, gridcolor=PLOTLY_GRID, fixedrange=True, side="right", ticklabelposition="inside"),
        legend=dict(orientation="h", y=-0.16, x=0.5, xanchor="center"),
    )
    fig.update_layout(**layout)
    return f'<div class="chart-box full-width">{chart_to_html(fig)}</div>'


def create_activity_calendar(df_yr, year):
    start = pd.Timestamp(year=year, month=1, day=1)
    end = pd.Timestamp(year=year, month=12, day=31)
    all_dates = pd.date_range(start, end, freq='D')

    daily = df_yr.groupby(df_yr['Datum'].dt.normalize())['Afstand_km'].sum()
    daily_cnt = df_yr.groupby(df_yr['Datum'].dt.normalize()).size()

    weeks, weekdays, vals, texts = [], [], [], []
    for d in all_dates:
        week_idx = int((d - start + timedelta(days=start.weekday())).days // 7)
        wd = d.weekday()
        cnt = int(daily_cnt.get(d, 0))
        km = float(daily.get(d, 0.0))
        weeks.append(week_idx)
        weekdays.append(wd)
        if cnt == 0:
            vals.append(0)
        elif km == 0:
            vals.append(1)
        elif km < 15:
            vals.append(2)
        elif km < 45:
            vals.append(3)
        else:
            vals.append(4)
        detail = f"{cnt} sessie(s)" + (f" • {fmt_dec(km, 1)} km" if km > 0 else "")
        texts.append(f"<b>{d.strftime('%d-%m-%Y')}</b><br>{detail if cnt > 0 else 'Rustdag'}")

    fig = go.Figure(data=go.Heatmap(
        x=weeks, y=weekdays, z=vals,
        text=texts, hoverinfo='text',
        showscale=False, xgap=2, ygap=2,
        zmin=0, zmax=4,
        colorscale=[
            [0.0, 'rgba(255,255,255,0.04)'],
            [0.25, '#5b2b6e'],
            [0.5, '#a855f7'],
            [0.75, '#ff4d8d'],
            [1.0, '#2de2e6'],
        ],
    ))
    month_starts = [int((pd.Timestamp(year, m, 1) - start + timedelta(days=start.weekday())).days // 7) for m in range(1, 13)]
    layout = base_layout(f"Actieve Dagen Kalender {year}", height=205, margin=dict(t=46, b=26, l=30, r=10))
    layout.update(
        xaxis=dict(tickmode='array', tickvals=month_starts, ticktext=NL_MONTHS, showgrid=False, fixedrange=True),
        yaxis=dict(tickmode='array', tickvals=[0, 2, 4, 6], ticktext=['Ma', 'Wo', 'Vr', 'Zo'], autorange='reversed', showgrid=False, fixedrange=True),
    )
    fig.update_layout(**layout)
    return f'<div class="chart-box full-width">{chart_to_html(fig)}</div>'


def create_monthly_charts(df_cur, df_prev, year):
    def get_m(d, cats):
        return d[d['Categorie'].isin(cats)].groupby(d['Datum'].dt.month)['Afstand_km'].sum().reindex(range(1, 13), fill_value=0).tolist()

    pt = get_m(df_prev, ['Fiets', 'Zwift'])
    cz = get_m(df_cur, ['Zwift'])
    co = get_m(df_cur, ['Fiets'])

    fb = go.Figure()
    fb.add_trace(go.Bar(x=NL_MONTHS, y=pt, name=f"{year-1}", marker_color=COLORS['ref_gray'], offsetgroup=1,
                        hovertemplate="%{x}: %{y:.1f} km<extra>" + str(year-1) + "</extra>"))
    fb.add_trace(go.Bar(x=NL_MONTHS, y=cz, name=f"{year} Zwift", marker_color=COLORS['zwift'], offsetgroup=2,
                        hovertemplate="%{x}: %{y:.1f} km<extra>Zwift</extra>"))
    fb.add_trace(go.Bar(x=NL_MONTHS, y=co, name=f"{year} Buiten", marker_color=COLORS['bike_out'], base=cz, offsetgroup=2,
                        hovertemplate="%{x}: %{y:.1f} km<extra>Buiten</extra>"))
    lb = base_layout('Fietsen per Maand (km)', height=300, margin=dict(t=50, b=62, l=10, r=10))
    lb.update(barmode='group', legend=dict(orientation="h", y=-0.28, x=0.5, xanchor="center"),
              xaxis=dict(fixedrange=True), yaxis=dict(fixedrange=True, gridcolor=PLOTLY_GRID))
    fb.update_layout(**lb)

    pr = get_m(df_prev, ['Hardlopen'])
    cr = get_m(df_cur, ['Hardlopen'])
    fr = go.Figure()
    fr.add_trace(go.Bar(x=NL_MONTHS, y=pr, name=f"{year-1}", marker_color=COLORS['ref_gray'],
                        hovertemplate="%{x}: %{y:.1f} km<extra>" + str(year-1) + "</extra>"))
    fr.add_trace(go.Bar(x=NL_MONTHS, y=cr, name=f"{year}", marker_color=COLORS['run'],
                        hovertemplate="%{x}: %{y:.1f} km<extra>" + str(year) + "</extra>"))
    lr = base_layout('Hardlopen per Maand (km)', height=300, margin=dict(t=50, b=62, l=10, r=10))
    lr.update(barmode='group', legend=dict(orientation="h", y=-0.28, x=0.5, xanchor="center"),
              xaxis=dict(fixedrange=True), yaxis=dict(fixedrange=True, gridcolor=PLOTLY_GRID))
    fr.update_layout(**lr)

    return (
        f'<div class="chart-grid">'
        f'<div class="chart-box">{chart_to_html(fb)}</div>'
        f'<div class="chart-box">{chart_to_html(fr)}</div>'
        f'</div>'
    )


def create_all_time_charts(df):
    df_trend = df.groupby(['Jaar', 'Categorie']).agg(
        Afstand=('Afstand_km', 'sum'),
        Uren=('Beweegtijd_sec', lambda x: x.sum() / 3600),
        Sessies=('Datum', 'count'),
    ).reset_index().sort_values('Jaar')
    if df_trend.empty:
        return ""

    df_dist = df_trend[df_trend['Categorie'].isin(DISTANCE_CATEGORIES)]
    fig_dist = px.bar(df_dist, x='Jaar', y='Afstand', color='Categorie', color_discrete_map=CAT_COLORS, barmode='stack')
    ld = base_layout('Evolutie: Kilometers', height=310, margin=dict(t=50, b=64, l=6, r=6))
    ld.update(xaxis=dict(title="", tickmode='linear'), yaxis=dict(title="", gridcolor=PLOTLY_GRID),
              legend=dict(orientation="h", y=-0.25, x=0.5, xanchor="center"))
    fig_dist.update_layout(**ld)

    fig_sess = px.bar(df_trend, x='Jaar', y='Sessies', color='Categorie', color_discrete_map=CAT_COLORS, barmode='stack')
    ls = base_layout('Evolutie: Sessies', height=320, margin=dict(t=50, b=68, l=6, r=6))
    ls.update(xaxis=dict(title="", tickmode='linear'), yaxis=dict(title="", gridcolor=PLOTLY_GRID),
              legend=dict(orientation="h", y=-0.28, x=0.5, xanchor="center"))
    fig_sess.update_layout(**ls)

    fig_hrs = px.bar(df_trend, x='Jaar', y='Uren', color='Categorie', color_discrete_map=CAT_COLORS, barmode='stack')
    lh = base_layout('Evolutie: Uren', height=320, margin=dict(t=50, b=68, l=6, r=6))
    lh.update(xaxis=dict(title="", tickmode='linear'), yaxis=dict(title="", gridcolor=PLOTLY_GRID),
              legend=dict(orientation="h", y=-0.28, x=0.5, xanchor="center"))
    fig_hrs.update_layout(**lh)

    return (
        f'<div class="chart-box full-width">{chart_to_html(fig_dist)}</div>'
        f'<div class="chart-grid">'
        f'<div class="chart-box">{chart_to_html(fig_sess)}</div>'
        f'<div class="chart-box">{chart_to_html(fig_hrs)}</div>'
        f'</div>'
    )


def create_heatmap(df_yr):
    df_hm = df_yr.copy()
    df_hm['Uur'] = df_hm['Datum'].dt.hour
    df_hm['Weekdag'] = df_hm['Datum'].dt.dayofweek
    nl_days = ['Ma', 'Di', 'Wo', 'Do', 'Vr', 'Za', 'Zo']
    grouped = df_hm.groupby(['Weekdag', 'Uur']).size().reset_index(name='Aantal')
    if grouped.empty:
        return ""
    min_h = min(6, int(grouped['Uur'].min()))
    max_h = max(23, int(grouped['Uur'].max()))
    pivot = grouped.pivot(index='Uur', columns='Weekdag', values='Aantal').reindex(
        index=range(min_h, max_h + 1), columns=range(7), fill_value=0
    ).fillna(0)
    fig = go.Figure(data=go.Heatmap(
        z=pivot.values.tolist(),
        x=nl_days,
        y=[f"{h:02d}:00" for h in pivot.index],
        colorscale=[
            [0.0, 'rgba(255,255,255,0.03)'],
            [0.4, '#a855f7'],
            [0.75, '#ff4d8d'],
            [1.0, '#2de2e6'],
        ],
        showscale=False,
        hovertemplate="%{x} om %{y}<br>%{z:.0f} activiteit(en)<extra></extra>",
    ))
    layout = base_layout('Uur-Hittekaart', height=300, margin=dict(t=50, b=40, l=44, r=10))
    layout.update(xaxis=dict(fixedrange=True), yaxis=dict(title='', fixedrange=True))
    fig.update_layout(**layout)
    return f'<div class="chart-box">{chart_to_html(fig)}</div>'


def create_strength_freq_chart(df_yr):
    df_s = df_yr[df_yr['Categorie'] == 'Krachttraining']
    if df_s.empty:
        return ""
    counts = df_s.groupby(df_s['Datum'].dt.month).size().reindex(range(1, 13), fill_value=0).tolist()
    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=NL_MONTHS, y=counts, marker_color=COLORS['strength'],
        text=counts, textposition='auto',
        hovertemplate="%{x}: %{y} sessie(s)<extra></extra>",
    ))
    fig.add_shape(type="line", x0=-0.5, y0=8, x1=11.5, y1=8,
                  line=dict(color="rgba(255,179,71,0.45)", width=1.5, dash="dot"))
    layout = base_layout('Krachttraining per Maand', height=300, margin=dict(t=50, b=40, l=16, r=10))
    layout.update(xaxis=dict(fixedrange=True), yaxis=dict(title='', fixedrange=True, gridcolor=PLOTLY_GRID))
    fig.update_layout(**layout)
    return f'<div class="chart-box">{chart_to_html(fig)}</div>'


def create_scatter_plot(df_yr):
    fig = go.Figure()
    for cat, lbl in [('Fiets', 'Fiets'), ('Zwift', 'Zwift'), ('Hardlopen', 'Hardlopen')]:
        sub = df_yr[(df_yr['Categorie'] == cat) & (df_yr['Afstand_km'] > 0) & (df_yr['Gem_Snelheid'] > 0)]
        if sub.empty:
            continue
        fig.add_trace(go.Scatter(
            x=sub['Afstand_km'].tolist(), y=sub['Gem_Snelheid'].tolist(), mode='markers', name=lbl,
            marker=dict(color=CAT_COLORS[cat], size=8, opacity=0.9),
            text=sub['Naam'].astype(str).tolist(),
            hovertemplate="<b>%{text}</b><br>%{x:.1f} km • %{y:.1f} km/u<extra>" + lbl + "</extra>",
        ))
    if not fig.data:
        return ""
    layout = base_layout('Snelheid vs Afstand', height=300, margin=dict(t=50, b=62, l=10, r=10))
    layout.update(
        legend=dict(orientation="h", y=-0.3, x=0.5, xanchor="center"),
        xaxis=dict(title='', gridcolor=PLOTLY_GRID),
        yaxis=dict(title='', gridcolor=PLOTLY_GRID),
    )
    fig.update_layout(**layout)
    return f'<div class="chart-box">{chart_to_html(fig)}</div>'


def create_zone_pie(df_yr):
    df_hr = df_yr[(df_yr['Hartslag'].notna()) & (df_yr['Hartslag'] > 0) & (df_yr['Beweegtijd_sec'] > 0)].copy()
    if df_hr.empty:
        return ""
    df_hr['Zone'] = df_hr['Hartslag'].apply(determine_zone)
    order = ['Z1 Herstel', 'Z2 Duur', 'Z3 Tempo', 'Z4 Drempel', 'Z5 Max']
    color_map = {
        'Z1 Herstel': COLORS['z1'], 'Z2 Duur': COLORS['z2'],
        'Z3 Tempo': COLORS['z3'], 'Z4 Drempel': COLORS['z4'], 'Z5 Max': COLORS['z5'],
    }
    grouped = df_hr.groupby('Zone')['Beweegtijd_sec'].sum().div(3600).reindex(order).dropna()
    grouped = grouped[grouped > 0]
    if grouped.empty:
        return ""
    fig = go.Figure(data=[go.Pie(
        labels=grouped.index.tolist(),
        values=grouped.values.tolist(),
        hole=0.62,
        marker=dict(colors=[color_map[z] for z in grouped.index], line=dict(color=COLORS['bg'], width=2)),
        hovertemplate="<b>%{label}</b><br>%{value:.1f} uur (%{percent})<extra></extra>",
        sort=False,
    )])
    layout = base_layout('Hartslagzones (uren, o.b.v. sessiegem.)', height=300, margin=dict(t=50, b=40, l=6, r=10))
    fig.update_layout(**layout)
    return f'<div class="chart-box">{chart_to_html(fig)}</div>'


def create_season_radar(df_yr):
    df_s = df_yr.copy()
    if df_s.empty:
        return ""

    def get_season(month):
        if month in [3, 4, 5]: return 'Lente'
        if month in [6, 7, 8]: return 'Zomer'
        if month in [9, 10, 11]: return 'Herfst'
        return 'Winter'

    df_s['Seizoen'] = df_s['Datum'].dt.month.apply(get_season)
    seasons = ['Lente', 'Zomer', 'Herfst', 'Winter']
    stats = df_s.groupby('Seizoen').agg(
        Afstand_km=('Afstand_km', 'sum'),
        Beweegtijd_sec=('Beweegtijd_sec', 'sum'),
        Hoogte=('Hoogte', 'sum'),
        Sessies=('Datum', 'count'),
    ).reindex(seasons).fillna(0)

    max_dist = stats['Afstand_km'].max() or 1
    max_tijd = stats['Beweegtijd_sec'].max() or 1
    max_hoogte = stats['Hoogte'].max() or 1
    max_sessies = stats['Sessies'].max() or 1

    fig = go.Figure()
    s_colors = {'Lente': COLORS['mint'], 'Zomer': COLORS['amber'], 'Herfst': COLORS['coral'], 'Winter': COLORS['primary']}

    for s in seasons:
        if stats.loc[s, 'Sessies'] == 0:
            continue
        r_vals = [
            float((stats.loc[s, 'Afstand_km'] / max_dist) * 100),
            float((stats.loc[s, 'Beweegtijd_sec'] / max_tijd) * 100),
            float((stats.loc[s, 'Hoogte'] / max_hoogte) * 100),
            float((stats.loc[s, 'Sessies'] / max_sessies) * 100),
        ]
        r_vals.append(r_vals[0])
        real_vals = [
            f"{fmt_int(stats.loc[s, 'Afstand_km'])} km",
            f"{fmt_dec(stats.loc[s, 'Beweegtijd_sec'] / 3600, 1)} u",
            f"{fmt_int(stats.loc[s, 'Hoogte'])} m+",
            f"{int(stats.loc[s, 'Sessies'])} sessies",
        ]
        real_vals.append(real_vals[0])
        theta = ['Afstand', 'Tijd', 'Hoogtemeters', 'Sessies', 'Afstand']
        fig.add_trace(go.Scatterpolar(
            r=r_vals, theta=theta, mode='lines+markers', name=s,
            line=dict(color=s_colors[s], width=3),
            marker=dict(size=6, color=s_colors[s]),
            opacity=0.9, hoverinfo='text', text=real_vals,
        ))

    layout = base_layout('Seizoensprofiel', height=320, margin=dict(t=52, b=62, l=30, r=30))
    layout.update(
        polar=dict(
            radialaxis=dict(visible=False, range=[0, 100]),
            bgcolor='rgba(0,0,0,0)',
            angularaxis=dict(linecolor=PLOTLY_GRID, gridcolor=PLOTLY_GRID),
        ),
        legend=dict(orientation="h", y=-0.24, x=0.5, xanchor="center"),
    )
    fig.update_layout(**layout)
    return f'<div class="chart-box full-width" style="margin-top:12px;">{chart_to_html(fig)}</div>'


# --- STREAKS, DOELEN, REIS & BADGES ---
def calculate_streaks(df, now):
    valid = df.dropna(subset=['Datum']).sort_values('Datum').copy()
    if valid.empty:
        return {'cur_week': 0, 'max_week': 0, 'max_week_dates': '-', 'cur_day': 0, 'max_day': 0, 'max_day_dates': '-'}

    valid['WeekStart'] = valid['Datum'].dt.to_period('W-SUN').dt.start_time
    weeks = sorted(valid['WeekStart'].unique())
    days = sorted(valid['Datum'].dt.date.unique())

    cur_wk, max_wk, max_wk_dates = 0, 0, "-"
    if weeks:
        this_week = pd.Timestamp(now.date()).to_period('W-SUN').start_time
        if (this_week - weeks[-1]).days <= 7:
            cur_wk = 1
            for i in range(len(weeks) - 2, -1, -1):
                if (weeks[i + 1] - weeks[i]).days == 7:
                    cur_wk += 1
                else:
                    break
        temp, start = 1, weeks[0]
        max_wk, max_wk_dates = 1, f"({weeks[0].strftime('%d %b %y')})"
        for i in range(1, len(weeks)):
            if (weeks[i] - weeks[i - 1]).days == 7:
                temp += 1
            else:
                if temp > max_wk:
                    max_wk = temp
                    max_wk_dates = f"({start.strftime('%d %b %y')} - {(weeks[i-1] + timedelta(days=6)).strftime('%d %b %y')})"
                temp, start = 1, weeks[i]
        if temp > max_wk:
            max_wk = temp
            max_wk_dates = f"({start.strftime('%d %b %y')} - {(weeks[-1] + timedelta(days=6)).strftime('%d %b %y')})"

    cur_d, max_d, max_d_dates = 0, 0, "-"
    if days:
        if (now.date() - days[-1]).days <= 1:
            cur_d = 1
            for i in range(len(days) - 2, -1, -1):
                if (days[i + 1] - days[i]).days == 1:
                    cur_d += 1
                else:
                    break
        temp, start = 1, days[0]
        max_d, max_d_dates = 1, f"({days[0].strftime('%d %b')})"
        for i in range(1, len(days)):
            if (days[i] - days[i - 1]).days == 1:
                temp += 1
            else:
                if temp > max_d:
                    max_d = temp
                    max_d_dates = f"({start.strftime('%d %b')} - {days[i-1].strftime('%d %b %y')})"
                temp, start = 1, days[i]
        if temp > max_d:
            max_d = temp
            max_d_dates = f"({start.strftime('%d %b')} - {days[-1].strftime('%d %b %y')})"

    return {
        'cur_week': cur_wk, 'max_week': max_wk, 'max_week_dates': max_wk_dates,
        'cur_day': cur_d, 'max_day': max_d, 'max_day_dates': max_d_dates,
    }


def generate_streaks_box(df, now):
    s = calculate_streaks(df, now)
    return f"""<div class="panel">
        <h3 class="box-title">Motivatiereeksen</h3>
        <div class="streaks-container">
            <div class="streak-block">
                <div class="streak-row"><span>Huidig wekelijks</span><strong class="accent-cyan">{s['cur_week']} weken</strong></div>
                <div class="streak-row"><span>Record wekelijks</span><strong>{s['max_week']} weken</strong></div>
                <div class="streak-sub">{s['max_week_dates']}</div>
            </div>
            <div class="streak-block">
                <div class="streak-row"><span>Huidig dagelijks</span><strong class="accent-pink">{s['cur_day']} dagen</strong></div>
                <div class="streak-row"><span>Record dagelijks</span><strong>{s['max_day']} dagen</strong></div>
                <div class="streak-sub">{s['max_day_dates']}</div>
            </div>
        </div>
    </div>"""


def generate_badges(df_yr):
    rides_100 = int(((df_yr['Categorie'].isin(['Fiets', 'Zwift'])) & (df_yr['Afstand_km'] >= 100)).sum())
    climbs_1k = int((df_yr['Hoogte'] >= 1000).sum())
    doubles = int((df_yr.groupby(df_yr['Datum'].dt.date).size() >= 2).sum())
    early = int((df_yr['Datum'].dt.hour < 8).sum())
    late = int((df_yr['Datum'].dt.hour >= 20).sum())
    if not df_yr.empty:
        top_m = df_yr.groupby(df_yr['Datum'].dt.month)['Afstand_km'].sum()
        best_m_idx = int(top_m.idxmax())
        best_m_val = f"{NL_MONTHS[best_m_idx - 1]} ({fmt_int(top_m.max())} km)"
    else:
        best_m_val = "-"

    badges = [
        ("💯", "100+ km ritten", f"{rides_100}×"),
        ("⛰️", "1.000+ m+ sessies", f"{climbs_1k}×"),
        ("⚡", "Dubbele dagen", f"{doubles} dagen"),
        ("🌅", "Vroege sessies (<08:00)", f"{early}×"),
        ("🌙", "Avondsessies (≥20:00)", f"{late}×"),
        ("📆", "Sterkste maand", best_m_val),
    ]
    items = "".join(
        f'<div class="badge-pill"><span>{ico}</span><div><div class="badge-lbl">{lbl}</div><strong>{val}</strong></div></div>'
        for ico, lbl, val in badges
    )
    return f'<div class="panel"><h3 class="box-title">Prestatieoverzicht</h3><div class="badge-grid">{items}</div></div>'


def generate_goal_countdowns(year, now):
    if year != now.year:
        return ""
    goals = GOALS_BY_YEAR.get(year, [])
    if not goals:
        return f"""<div class="panel">
            <h3 class="box-title accent-amber">Doelen &amp; Evenementen {year}</h3>
            <p class="muted-note">Nog geen evenementen ingesteld voor {year}. Voeg een rij toe in <code>doelen.csv</code>.</p>
        </div>"""

    today = now.date()
    start_of_year = datetime(year, 1, 1).date()
    cards = ""
    for g in goals:
        month, day = map(int, g['date'].split('-'))
        target_date = datetime(year, month, day).date()
        days_left = (target_date - today).days
        icon = GOAL_ICONS.get(g['type'].lower(), '🎯')

        meta = f"{day:02d}-{month:02d}"
        if g.get('km'):
            km_txt = fmt_int(g['km']) if float(g['km']).is_integer() else fmt_dec(g['km'], 1)
            meta += f" • {km_txt} km"

        if days_left > 0:
            total_dur = max(1, (target_date - start_of_year).days)
            pct = max(0, min(100, ((today - start_of_year).days / total_dur) * 100))
            status = f'<span class="accent-cyan fw-700">Nog {days_left} d</span>'
            bar = f'<div class="goal-track"><div class="goal-fill" style="width:{pct:.1f}%;"></div></div>'
        elif days_left == 0:
            status = '<span class="accent-amber fw-800 blink">VANDAAG!</span>'
            bar = '<div class="goal-track"><div class="goal-fill" style="width:100%;"></div></div>'
        else:
            status = '<span class="accent-mint fw-700">✅ Voltooid</span>'
            bar = ""
        cards += f"""<div class="goal-item">
            <div class="goal-top">
                <div class="goal-left">
                    <span class="goal-icon">{icon}</span>
                    <div><strong>{esc(g['name'])}</strong><div class="goal-date">{meta}</div></div>
                </div>
                <div>{status}</div>
            </div>
            {bar}
        </div>"""
    return f'<div class="panel"><h3 class="box-title accent-amber">Doelen &amp; Evenementen {year}</h3><div class="goal-list">{cards}</div></div>'


def generate_virtual_journey(df_yr):
    dist = df_yr[df_yr['Categorie'].isin(DISTANCE_CATEGORIES)]['Afstand_km'].sum()
    milestones = [
        ("🇧🇪 Gooik", 0), ("🇧🇪 Atomium", 25), ("🇧🇪 Lotto Park", 50),
        ("🇫🇷 Roubaix Velodrome", 100), ("🇫🇷 Stade de France", 200), ("🇫🇷 Eiffeltoren", 250),
        ("🇳🇱 Johan Cruijff ArenA", 400), ("🇩🇪 Signal Iduna Park", 600), ("🇨🇭 Meer van Genève", 800),
        ("🇫🇷 Mont Ventoux", 1000), ("🇩🇪 Allianz Arena", 1200), ("🇮🇹 San Siro", 1350),
        ("🇮🇹 Colosseum", 1500), ("🇪🇸 Camp Nou", 1800), ("🇪🇸 Santiago Bernabéu", 2000),
        ("🇵🇹 Torre de Belém", 2200), ("🇬🇷 Akropolis", 2500), ("🇬🇧 Wembley", 2800),
        ("🇮🇨 El Teide", 3000), ("🇪🇬 Piramides", 3500), ("🇳🇴 Noordkaap", 4000),
        ("🇦🇪 Burj Khalifa", 4500), ("🇮🇳 Taj Mahal", 5000), ("🇺🇸 Vrijheidsbeeld", 5500),
        ("🇺🇸 Central Park", 6000),
    ]
    passed = [m[0] for m in milestones if dist >= m[1]]
    passed_str = ", ".join(passed) if passed else "Nog niet vertrokken"

    current_m, next_m = milestones[-1], milestones[-1]
    for i in range(len(milestones) - 1):
        if milestones[i][1] <= dist < milestones[i + 1][1]:
            current_m, next_m = milestones[i], milestones[i + 1]
            break

    if current_m == next_m:
        pct = 100.0
        sub_txt = f"Eindbestemming bereikt met <strong>{fmt_int(dist)} km</strong>!"
    else:
        pct = min(100.0, max(0.0, ((dist - current_m[1]) / (next_m[1] - current_m[1])) * 100))
        sub_txt = f"Huidige stand: <strong>{fmt_int(dist)} km</strong> • Nog <strong>{fmt_int(next_m[1] - dist)} km</strong> tot {next_m[0]}"

    return f"""<div class="panel journey-panel">
        <div class="journey-head">
            <h3 class="box-title" style="margin:0;">De Virtuele Reis</h3>
            <span class="journey-note">Fiets, Zwift, Hardlopen &amp; Wandelen</span>
        </div>
        <div class="journey-passed"><strong>Gepasseerd:</strong> <span class="accent-cyan">{passed_str}</span></div>
        <div class="journey-labels">
            <span>{current_m[0]}</span>
            <span class="muted">{next_m[0]}</span>
        </div>
        <div class="journey-track">
            <div class="journey-fill" style="width:{pct:.2f}%;"></div>
            <div class="journey-dot" style="left:{pct:.2f}%;"></div>
        </div>
        <div class="journey-sub">{sub_txt}</div>
    </div>"""


# --- KAARTEN & TABELLEN ---
def generate_kpi(lbl, val, icon, diff_html, unit="", extra_html=""):
    val_html = f'{val}' + (f' <span class="kpi-unit">{unit}</span>' if unit else '')
    return f"""<div class="kpi-card">
        <div class="kpi-top"><span class="kpi-lbl">{lbl}</span><span class="kpi-icon">{icon}</span></div>
        <div class="kpi-val">{val_html}</div>
        <div class="kpi-diff">{diff_html}</div>
        {extra_html}
    </div>"""


def generate_sport_cards(df_yr, df_prev_comp):
    html = '<div class="sport-grid">'
    cp = df_yr['Categorie'].unique()
    order = ['Fiets', 'Zwift', 'Hardlopen', 'Krachttraining', 'Padel', 'Wandelen', 'Zwemmen', 'Overig']
    cats = [c for c in order if c in cp] + [c for c in cp if c not in order]

    for cat in cats:
        df_s = df_yr[df_yr['Categorie'] == cat]
        df_p = df_prev_comp[df_prev_comp['Categorie'] == cat] if df_prev_comp is not None else pd.DataFrame()
        if df_s.empty:
            continue
        icon, color = get_sport_style(cat)
        n, np_cnt = len(df_s), len(df_p)
        d, dp = df_s['Afstand_km'].sum(), (df_p['Afstand_km'].sum() if not df_p.empty else 0)
        t, tp = df_s['Beweegtijd_sec'].sum(), (df_p['Beweegtijd_sec'].sum() if not df_p.empty else 0)
        elev, elevp = df_s['Hoogte'].sum(), (df_p['Hoogte'].sum() if not df_p.empty else 0)
        hr = weighted_mean_hr(df_s)
        wt = df_s['Wattage'].mean() if 'Wattage' in df_s.columns else np.nan
        cal = df_s['Calorieën'].sum() if 'Calorieën' in df_s.columns else 0

        spd = f"{fmt_dec(d / (t / 3600), 1)} km/u" if t > 0 and cat not in ['Padel', 'Krachttraining'] else "-"
        if cat == 'Hardlopen' and d > 0:
            sec_km = t / d
            spd = f"{int(sec_km // 60)}:{int(sec_km % 60):02d} /km"

        rows = (
            f'<div class="stat-row"><span>Sessies</span><div class="val-group"><strong>{n}</strong>'
            f'{format_diff_html(n, np_cnt, "", 0) if df_prev_comp is not None else ""}</div></div>'
            f'<div class="stat-row"><span>Tijd</span><div class="val-group"><strong>{format_time(t)}</strong>'
            f'{format_diff_html(t / 3600, tp / 3600, "u", 1) if df_prev_comp is not None else ""}</div></div>'
        )
        if cat not in ['Padel', 'Krachttraining']:
            rows += (
                f'<div class="stat-row"><span>Afstand</span><div class="val-group"><strong>{fmt_int(d)} km</strong>'
                f'{format_diff_html(d, dp, "km", 1) if df_prev_comp is not None else ""}</div></div>'
                f'<div class="stat-row"><span>Snelheid</span><strong>{spd}</strong></div>'
            )
            if elev > 0:
                rows += (
                    f'<div class="stat-row"><span>Hoogte</span><div class="val-group"><strong>{fmt_int(elev)} m+</strong>'
                    f'{format_diff_html(elev, elevp, "m", 0) if df_prev_comp is not None else ""}</div></div>'
                )
        if pd.notna(wt) and wt > 0:
            rows += f'<div class="stat-row"><span>Gem. vermogen</span><strong>⚡ {fmt_int(wt)} W</strong></div>'
        if pd.notna(hr) and hr > 0:
            rows += f'<div class="stat-row"><span>Gem. hartslag</span><strong>❤️ {fmt_int(hr)} bpm</strong></div>'
        if cal > 0:
            rows += f'<div class="stat-row"><span>Energie</span><strong>🔥 {fmt_int(cal)} kcal</strong></div>'

        html += f"""<div class="sport-card" style="--card-accent:{color};">
            <div class="sport-header">
                <div class="icon-circle" style="border-color:{color}66; background:{color}1a;">{icon}</div>
                <h3 style="color:{color}; margin:0;">{cat}</h3>
            </div>
            <div class="sport-body">{rows}</div>
        </div>"""
    return html + '</div>'


def generate_yearly_gear(df_yr, df_all, all_time_mode=False):
    df_g = (df_all if all_time_mode else df_yr).dropna(subset=['Gear']).copy()
    df_g = df_g[df_g['Gear'].astype(str).str.strip() != '']
    if df_g.empty:
        return '<p class="muted-note">Geen materiaalgegevens bekend.</p>'

    html = '<div class="kpi-grid gear-grid">'
    for g in df_g['Gear'].unique():
        dy = df_g[df_g['Gear'] == g]
        ky, sy = dy['Afstand_km'].sum(), dy['Beweegtijd_sec'].sum()
        act_mode = dy['Categorie'].mode().iloc[0] if not dy.empty else 'Fiets'
        is_shoe = act_mode in ['Hardlopen', 'Wandelen']
        icon, verb = ('👟', 'Gelopen') if is_shoe else ('🚲', 'Gereden')

        da = df_all[df_all['Gear'] == g]
        ka, sa = da['Afstand_km'].sum(), da['Beweegtijd_sec'].sum()

        wear_html = ""
        if is_shoe and act_mode == 'Hardlopen':
            wp = min(100.0, (ka / SHOE_WEAR_KM) * 100)
            w_col = COLORS['coral'] if wp >= 85 else (COLORS['amber'] if wp >= 65 else COLORS['mint'])
            wear_html = (
                f'<div class="wear-wrap"><div class="wear-top"><span>Slijtage-indicatie</span>'
                f'<span>{fmt_int(ka)} / {SHOE_WEAR_KM} km</span></div>'
                f'<div class="wear-track"><div class="wear-fill" style="width:{wp:.1f}%; background:{w_col};"></div></div></div>'
            )

        all_time_html = ""
        if not all_time_mode:
            all_time_html = f"""<div class="gear-sub">
                <span>All-time totaal</span>
                <strong>{fmt_int(ka)} km • {fmt_dec(sa / 3600, 1)} u</strong>
            </div>"""

        html += f"""<div class="kpi-card gear-card">
            <div class="gear-head"><span>{icon}</span><strong>{esc(g)}</strong></div>
            <div class="gear-main">
                <div class="gear-lbl">{verb} {"Totaal" if all_time_mode else "Dit Jaar"}</div>
                <div class="gear-vals">
                    <span class="gear-km">{fmt_int(ky)} km</span>
                    <span class="gear-hr">⏱️ {fmt_dec(sy / 3600, 1)} u</span>
                </div>
            </div>
            {all_time_html}
            {wear_html}
        </div>"""
    return html + '</div>'


def generate_hall_of_fame(df):
    html = '<div class="hof-grid">'
    df_h = df.dropna(subset=['Datum']).copy()
    has_id = 'Activiteits-ID' in df_h.columns

    for cat in ['Fiets', 'Zwift', 'Hardlopen']:
        df_s = df_h[df_h['Categorie'] == cat]
        if df_s.empty:
            continue
        icon, color = get_sport_style(cat)

        def t3(col, u, pace=False):
            sub = df_s[(df_s[col].notna()) & (df_s[col] > 0)]
            if sub.empty:
                return '<div class="muted-note" style="font-size:12px;">Geen gegevens</div>'
            ds = sub.sort_values(col, ascending=False).head(3)
            r = ""
            for i, (_, row) in enumerate(ds.iterrows()):
                v = float(row[col])
                if pace:
                    sec = 3600 / v
                    val = f"{int(sec // 60)}:{int(sec % 60):02d} /km"
                elif u == 'W':
                    val = f"{fmt_int(v)} W"
                elif u == 'm+':
                    val = f"{fmt_int(v)} {u}"
                else:
                    val = f"{fmt_dec(v, 1)} {u}"
                name_raw = str(row.get('Naam', ''))
                short_name = esc(name_raw[:34] + '…' if len(name_raw) > 34 else name_raw)
                if has_id and pd.notna(row.get('Activiteits-ID')) and str(row['Activiteits-ID']).strip():
                    aid = esc(str(row['Activiteits-ID']).split('.')[0])
                    name_html = f'<a href="https://www.strava.com/activities/{aid}" target="_blank" rel="noopener">{short_name}</a>'
                else:
                    name_html = short_name
                r += f"""<div class="top3-item">
                    <div>
                        <div class="top3-val">{"🥇🥈🥉"[i]} {val}</div>
                        <div class="top3-name">{name_html}</div>
                    </div>
                    <span class="date-pill">{row["Datum"].strftime("%d-%m-%y")}</span>
                </div>"""
            return r

        secs = f'<div class="hof-sec"><div class="sec-lbl">Langste afstand</div>{t3("Afstand_km", "km")}</div>'
        if df_s['Hoogte'].sum() > 0:
            secs += f'<div class="hof-sec"><div class="sec-lbl">Meeste hoogtemeters</div>{t3("Hoogte", "m+")}</div>'
        if cat == 'Zwift' and 'Wattage' in df_s.columns and df_s['Wattage'].fillna(0).sum() > 0:
            secs += f'<div class="hof-sec"><div class="sec-lbl">Hoogste gem. vermogen</div>{t3("Wattage", "W")}</div>'
        else:
            secs += f'<div class="hof-sec"><div class="sec-lbl">Snelste gemiddelde</div>{t3("Gem_Snelheid", "km/u", cat == "Hardlopen")}</div>'

        html += f"""<div class="hof-card" style="--card-accent:{color};">
            <div class="hof-header" style="color:{color};"><span>{icon}</span> {cat}</div>
            {secs}
        </div>"""
    return html + '</div>'


def generate_logbook(df, yr):
    has_id = 'Activiteits-ID' in df.columns
    cats = sorted(df['Categorie'].unique())
    pills = f'<button class="filter-pill active" onclick="filterLog(\'{yr}\', \'ALL\', this)">Alle</button>'
    for c in cats:
        pills += f'<button class="filter-pill" onclick="filterLog(\'{yr}\', \'{c}\', this)">{get_sport_style(c)[0]} {c}</button>'

    rows = ""
    for _, r in df.sort_values('Datum', ascending=False).iterrows():
        km_val = float(r['Afstand_km'])
        km_str = fmt_dec(km_val, 1) if km_val > 0 else "-"
        t_str = format_time(r['Beweegtijd_sec'])
        hr_str = f"{fmt_int(r['Hartslag'])}" if pd.notna(r['Hartslag']) and r['Hartslag'] > 0 else "-"
        nm_esc = esc(r['Naam'])
        if has_id and pd.notna(r.get('Activiteits-ID')) and str(r['Activiteits-ID']).strip():
            aid = esc(str(r['Activiteits-ID']).split('.')[0])
            nm_html = f'<a href="https://www.strava.com/activities/{aid}" target="_blank" rel="noopener">{nm_esc}</a>'
        else:
            nm_html = nm_esc
        rows += (
            f'<tr data-cat="{r["Categorie"]}" data-name="{nm_esc.lower()}" data-km="{km_val:.2f}">'
            f'<td class="col-date">{r["Datum"].strftime("%d-%m")}</td>'
            f'<td class="col-type">{get_sport_style(r["Categorie"])[0]}</td>'
            f'<td class="col-name">{nm_html}</td>'
            f'<td class="col-num hide-sm">{t_str}</td>'
            f'<td class="col-num hide-sm">{hr_str}</td>'
            f'<td class="col-num"><strong>{km_str}</strong></td>'
            f'</tr>'
        )
    return f"""<div class="panel log-panel">
        <div class="log-controls">
            <input type="search" class="log-search" placeholder="Zoek op naam (bv. Duvel, Zwift, spurtbommen)..." oninput="searchLog('{yr}', this.value)">
            <div class="filter-row" id="filters-{yr}">{pills}</div>
        </div>
        <div class="table-wrap">
            <table class="log-table" id="log-{yr}">
                <thead><tr>
                    <th>Datum</th><th>Type</th><th>Activiteit</th>
                    <th class="col-num hide-sm">Tijd</th><th class="col-num hide-sm">HR</th><th class="col-num">km</th>
                </tr></thead>
                <tbody>{rows}</tbody>
            </table>
        </div>
    </div>"""


# --- MAIN ---
def genereer_dashboard():
    global YEAR_GOALS_KM, GOALS_BY_YEAR
    YEAR_GOALS_KM, GOALS_BY_YEAR = load_goals(GOALS_SOURCE)
    now = get_now()
    print(f"🚀 Genereren dashboard (datum: {now.strftime('%d-%m-%Y %H:%M')})...")
    try:
        plotly_head_tags = get_plotly_head_tags()
        df = pd.read_csv('activities.csv')
        nm = {
            'Datum van activiteit': 'Datum',
            'Naam activiteit': 'Naam',
            'Activiteitstype': 'Activiteitstype',
            'Beweegtijd': 'Beweegtijd_sec',
            'Afstand': 'Afstand_km',
            'Gemiddelde hartslag': 'Hartslag',
            'Gemiddelde snelheid': 'Gem_Snelheid',
            'Gemiddeld wattage': 'Wattage',
            'Uitrusting voor activiteit': 'Gear',
            'Calorieën': 'Calorieën',
            'Hoogtemeters': 'Hoogte',
        }
        df = df.rename(columns={k: v for k, v in nm.items() if k in df.columns})

        for c in ['Afstand_km', 'Beweegtijd_sec', 'Gem_Snelheid', 'Calorieën', 'Hoogte']:
            if c in df.columns:
                df[c] = pd.to_numeric(df[c].astype(str).str.replace(',', '.'), errors='coerce').fillna(0)
            else:
                df[c] = 0.0
        df['Hartslag'] = pd.to_numeric(df['Hartslag'], errors='coerce') if 'Hartslag' in df.columns else np.nan
        if 'Wattage' in df.columns:
            df['Wattage'] = pd.to_numeric(df['Wattage'], errors='coerce')
        if 'Gear' not in df.columns:
            df['Gear'] = ''

        df['Datum'] = df['Datum'].apply(solve_dates)
        df = df.dropna(subset=['Datum'])
        if df.empty:
            raise ValueError("Geen geldige activiteiten met datum gevonden in activities.csv.")

        df['Categorie'] = df.apply(determine_category, axis=1)
        df['Jaar'] = df['Datum'].dt.year.astype(int)
        df['Day'] = df['Datum'].dt.dayofyear.astype(int)

        years = sorted(df['Jaar'].unique(), reverse=True)
        # Op 1 jan 2027 vóór je eerste rit valt de actieve tab netjes terug op 2026
        default_year = now.year if now.year in years else years[0]

        nav = '<button class="nav-btn" onclick="openTab(event, \'v-Tot\')">TOTAAL</button>'
        sects = ""

        for yr in years:
            df_yr = df[df['Jaar'] == yr]
            df_prev = df[df['Jaar'] == yr - 1]
            ytd = now.timetuple().tm_yday
            is_cur_yr = (yr == now.year)
            df_prev_comp = df_prev[df_prev['Day'] <= ytd] if is_cur_yr else df_prev

            cal_yr = df_yr['Calorieën'].sum()
            cal_prev = df_prev_comp['Calorieën'].sum() if not df_prev_comp.empty else 0
            bickys = int(cal_yr // BICKY_KCAL) if cal_yr > 0 else 0
            bicky_html = f"<div class='kpi-extra gold'>🍔 ± {fmt_int(bickys)} Bicky's</div>"

            elev_yr = df_yr['Hoogte'].sum()
            everests = elev_yr / EVEREST_M
            elev_extra = f'<div class="kpi-extra cyan">🏔️ {fmt_dec(everests, 1)}× Mount Everest</div>' if elev_yr > 0 else ""

            dist_yr = df_yr['Afstand_km'].sum()
            days_in_yr = 366 if calendar.isleap(yr) else 365
            dist_extra = ""
            if is_cur_yr and ytd > 0:
                proj = (dist_yr / ytd) * days_in_yr
                dist_extra = f'<div class="kpi-extra pink">📈 Tempo: ~{fmt_int(proj)} km/jaar</div>'

            act_d_yr = len(df_yr['Datum'].dt.date.unique())
            act_d_prev = len(df_prev_comp['Datum'].dt.date.unique()) if not df_prev_comp.empty else 0
            if is_cur_yr:
                pct_yr = (act_d_yr / ytd) * 100 if ytd > 0 else 0
                extra_act = f'<div class="kpi-extra cyan">{fmt_dec(pct_yr, 1)}% van {yr} tot nu actief</div>'
            else:
                pct_yr = (act_d_yr / days_in_yr) * 100
                extra_act = f'<div class="kpi-extra cyan">{fmt_dec(pct_yr, 1)}% van {yr} actief</div>'

            streaks_html = generate_streaks_box(df, now) if yr == default_year else ""
            goals_html = generate_goal_countdowns(yr, now)
            scatter_html = create_scatter_plot(df_yr)
            zone_html = create_zone_pie(df_yr)
            analysis_row1 = f'<div class="chart-grid">{scatter_html}{zone_html}</div>' if (scatter_html or zone_html) else ""
            strength_html = create_strength_freq_chart(df_yr)
            hm_html = create_heatmap(df_yr)
            analysis_row2 = f'<div class="chart-grid">{hm_html}{strength_html}</div>' if (hm_html or strength_html) else ""

            sects += f"""<div id="v-{yr}" class="tab-content" style="display:{"block" if yr == default_year else "none"}">
                {generate_virtual_journey(df_yr)}
                <div class="kpi-grid">
                    {generate_kpi("Sessies", fmt_int(len(df_yr)), "👟", format_diff_html(len(df_yr), len(df_prev_comp), "", 0))}
                    {generate_kpi("Afstand", fmt_int(dist_yr), "📏", format_diff_html(dist_yr, df_prev_comp['Afstand_km'].sum(), "km", 1), unit="km", extra_html=dist_extra)}
                    {generate_kpi("Hoogte", fmt_int(elev_yr), "⛰️", format_diff_html(elev_yr, df_prev_comp['Hoogte'].sum(), "m", 0), unit="m+", extra_html=elev_extra)}
                    {generate_kpi("Tijd", format_time(df_yr['Beweegtijd_sec'].sum()), "⏱️", format_diff_html(df_yr['Beweegtijd_sec'].sum()/3600, df_prev_comp['Beweegtijd_sec'].sum()/3600, "u", 1))}
                    {generate_kpi("Energie", fmt_int(cal_yr), "🔥", format_diff_html(cal_yr, cal_prev, "kcal", 0), unit="kcal", extra_html=bicky_html)}
                    {generate_kpi("Actieve Dagen", fmt_int(act_d_yr), "📅", format_diff_html(act_d_yr, act_d_prev, "", 0), extra_html=extra_act)}
                </div>
                {streaks_html}
                {goals_html}
                {generate_badges(df_yr)}
                {create_ytd_chart(df, yr, now)}
                {create_activity_calendar(df_yr, yr)}
                <h3 class="sec-sub">Per Sport</h3>{generate_sport_cards(df_yr, df_prev_comp)}
                <h3 class="sec-sub">Materiaal {yr}</h3>{generate_yearly_gear(df_yr, df)}
                <h3 class="sec-sub">Maandelijkse Voortgang</h3>{create_monthly_charts(df_yr, df_prev, yr)}
                <h3 class="sec-sub">Diepte-analyse</h3>
                {analysis_row1}
                {analysis_row2}
                {create_season_radar(df_yr)}
                <h3 class="sec-sub">Records {yr}</h3>{generate_hall_of_fame(df_yr)}
                <h3 class="sec-sub">Logboek</h3>{generate_logbook(df_yr, yr)}
            </div>"""
            nav += f'<button class="nav-btn {"active" if yr == default_year else ""}" onclick="openTab(event, \'v-{yr}\')">{yr}</button>'

        # --- TOTAAL TAB ---
        cal_tot = df['Calorieën'].sum()
        bickys_tot = int(cal_tot // BICKY_KCAL) if cal_tot > 0 else 0
        elev_tot = df['Hoogte'].sum()
        act_d_tot = len(df['Datum'].dt.date.unique())
        bicky_html_tot = f"<div class='kpi-extra gold'>🍔 ± {fmt_int(bickys_tot)} Bicky's</div>"
        elev_html_tot = f"<div class='kpi-extra cyan'>🏔️ {fmt_dec(elev_tot / EVEREST_M, 1)}× Mount Everest</div>" if elev_tot > 0 else ""

        sects += f"""<div id="v-Tot" class="tab-content" style="display:none">
            <h2 class="sec-title">All-Time Overzicht</h2>
            <div class="kpi-grid">
                {generate_kpi("Totaal Sessies", fmt_int(len(df)), "👟", "")}
                {generate_kpi("Totaal Afstand", fmt_int(df['Afstand_km'].sum()), "📏", "", unit="km")}
                {generate_kpi("Totaal Hoogte", fmt_int(elev_tot), "⛰️", "", unit="m+", extra_html=elev_html_tot)}
                {generate_kpi("Totaal Tijd", format_time(df['Beweegtijd_sec'].sum()), "⏱️", "")}
                {generate_kpi("Totaal Energie", fmt_int(cal_tot), "🔥", "", unit="kcal", extra_html=bicky_html_tot)}
                {generate_kpi("Actieve Dagen", fmt_int(act_d_tot), "📅", "")}
            </div>
            <h3 class="sec-sub">All-Time Per Sport</h3>{generate_sport_cards(df, None)}
            <h3 class="sec-sub">Lange Termijn Evolutie</h3>{create_all_time_charts(df)}
            <h3 class="sec-sub">All-Time Materiaal</h3>{generate_yearly_gear(df, df, True)}
            <h3 class="sec-sub">All-Time Records</h3>{generate_hall_of_fame(df)}
        </div>"""

        updated_lbl = now.strftime("%d-%m-%Y %H:%M")
        html = f"""<!DOCTYPE html>
<html lang="nl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta name="description" content="Persoonlijk sportoverzicht per jaar en all-time">
<title>Sportoverzicht</title>
<link rel="manifest" href="manifest.json">
<link rel="icon" type="image/jpeg" href="1768922516256~2.jpg">
<link rel="apple-touch-icon" href="1768922516256~2.jpg">
<meta name="theme-color" content="#0e0819">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Barlow+Condensed:wght@700;800&family=Poppins:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<style>
:root {{
  --primary: {COLORS['primary']};
  --pink: {COLORS['pink']};
  --amber: {COLORS['amber']};
  --mint: {COLORS['mint']};
  --violet: {COLORS['violet']};
  --coral: {COLORS['coral']};
  --bg: {COLORS['bg']};
  --surface: rgba(24, 15, 42, 0.74);
  --surface-strong: rgba(31, 18, 54, 0.90);
  --border: rgba(255, 130, 198, 0.16);
  --text: {COLORS['text']};
  --text-light: {COLORS['text_light']};
  --sunset-grad: linear-gradient(135deg, #ff9f43 0%, #ff4d8d 52%, #a855f7 100%);
  --horizon-grad: linear-gradient(90deg, #ff9f43 0%, #ff4d8d 38%, #a855f7 70%, #2de2e6 100%);
}}
* {{ box-sizing: border-box; }}
html, body {{ margin: 0; padding: 0; }}
body {{
  font-family: 'Poppins', system-ui, sans-serif;
  background-color: var(--bg);
  background-image:
    radial-gradient(ellipse 80% 55% at 8% -5%, rgba(255, 77, 141, 0.24), transparent 58%),
    radial-gradient(ellipse 65% 45% at 96% 4%, rgba(255, 159, 67, 0.20), transparent 55%),
    radial-gradient(ellipse 70% 50% at 50% 100%, rgba(45, 226, 230, 0.11), transparent 60%),
    linear-gradient(180deg, #140a24 0%, #0e0819 42%, #0a0613 100%);
  background-attachment: fixed;
  color: var(--text);
  padding: 18px 0 48px;
  min-height: 100vh;
}}
.container {{ width: 95%; max-width: 1400px; margin: 0 auto; }}
.hero-header {{
  display: flex; justify-content: space-between; align-items: flex-end; gap: 14px; flex-wrap: wrap;
  padding: 18px 20px 16px; border-radius: 20px;
  background: linear-gradient(135deg, rgba(255, 77, 141, 0.14), rgba(255, 159, 67, 0.08) 45%, rgba(45, 226, 230, 0.08));
  border: 1px solid var(--border);
  box-shadow: 0 12px 36px rgba(0, 0, 0, 0.35), inset 0 1px 0 rgba(255, 255, 255, 0.08);
  position: relative; overflow: hidden; margin-bottom: 14px;
}}
.hero-header::after {{
  content: ""; position: absolute; left: 0; right: 0; bottom: 0; height: 3px;
  background: var(--horizon-grad);
}}
.hero-title {{
  font-family: 'Barlow Condensed', 'Poppins', sans-serif;
  font-size: clamp(32px, 5vw, 46px); font-weight: 800; letter-spacing: 0.5px; margin: 0; line-height: 1;
  background: linear-gradient(95deg, #ffb347 0%, #ff4d8d 52%, #2de2e6 100%);
  -webkit-background-clip: text; -webkit-text-fill-color: transparent;
}}
.hero-sub {{ margin: 6px 0 0; font-size: 12px; color: var(--text-light); }}
.hero-meta {{ font-size: 11px; color: var(--text-light); padding: 5px 12px; border-radius: 999px; background: rgba(14,8,25,0.55); border: 1px solid rgba(255,255,255,0.08); }}
.nav {{
  display: flex; gap: 8px; overflow-x: auto; padding: 10px 4px; margin-bottom: 18px;
  scrollbar-width: none; position: sticky; top: 0; z-index: 100;
  background: rgba(14, 8, 25, 0.80); backdrop-filter: blur(14px);
  border-bottom: 1px solid rgba(255, 130, 198, 0.12);
}}
.nav::-webkit-scrollbar {{ display: none; }}
.nav-btn {{
  font-family: inherit; background: rgba(255, 255, 255, 0.05);
  border: 1px solid rgba(255, 255, 255, 0.10); padding: 8px 18px; border-radius: 999px;
  font-size: 13px; font-weight: 600; cursor: pointer; color: var(--text-light);
  transition: transform 0.18s ease, box-shadow 0.2s ease, background 0.2s ease; flex-shrink: 0;
}}
.nav-btn:hover {{ color: var(--text); border-color: rgba(255, 77, 141, 0.45); }}
.nav-btn.active {{
  background: var(--sunset-grad); color: #fff; border-color: transparent;
  box-shadow: 0 6px 20px rgba(255, 77, 141, 0.38);
}}
.tab-content {{ animation: fadeIn 0.25s ease; }}
@keyframes fadeIn {{ from {{ opacity: 0; transform: translateY(4px); }} to {{ opacity: 1; transform: translateY(0); }} }}
@keyframes blink {{ 0%, 100% {{ opacity: 1; }} 50% {{ opacity: 0.35; }} }}
.blink {{ animation: blink 1.1s infinite; }}

.kpi-grid, .sport-grid, .hof-grid, .chart-grid {{ display: grid; gap: 14px; margin-bottom: 18px; width: 100%; }}
.kpi-grid {{ grid-template-columns: repeat(2, 1fr); }}
@media(min-width: 768px) {{ .kpi-grid {{ grid-template-columns: repeat(3, 1fr); }} }}
@media(min-width: 1180px) {{ .kpi-grid {{ grid-template-columns: repeat(6, 1fr); }} }}
.gear-grid {{ grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)) !important; }}
.sport-grid, .hof-grid {{ grid-template-columns: repeat(auto-fit, minmax(270px, 1fr)); }}
.chart-grid {{ grid-template-columns: repeat(auto-fit, minmax(290px, 1fr)); }}

.kpi-card, .sport-card, .hof-card, .chart-box, .panel {{
  background: var(--surface); backdrop-filter: blur(14px);
  padding: 16px; border-radius: 18px; border: 1px solid var(--border);
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.32), inset 0 1px 0 rgba(255, 255, 255, 0.06);
  width: 100%; min-width: 0; position: relative;
  transition: transform 0.18s ease, border-color 0.2s ease;
}}
.kpi-card, .sport-card, .hof-card {{ overflow: hidden; }}
.kpi-card:hover, .sport-card:hover, .hof-card:hover {{ transform: translateY(-2px); border-color: rgba(255, 130, 198, 0.36); }}
.kpi-card::before {{
  content: ""; position: absolute; top: 0; left: 0; right: 0; height: 2px;
  background: var(--horizon-grad); opacity: 0.72;
}}
.sport-card::before, .hof-card::before {{
  content: ""; position: absolute; top: 0; left: 0; right: 0; height: 2px;
  background: var(--card-accent, var(--primary)); opacity: 0.9;
}}
.chart-box, .chart-grid {{ max-width: 100%; }}
.chart-box.full-width, .panel {{ margin-bottom: 18px; }}

.kpi-top {{ display: flex; justify-content: space-between; align-items: center; }}
.kpi-lbl {{ font-size: 11px; color: var(--text-light); font-weight: 700; text-transform: uppercase; letter-spacing: 0.6px; }}
.kpi-icon {{ font-size: 18px; }}
.kpi-val {{
  font-family: 'Barlow Condensed', 'Poppins', sans-serif;
  font-size: 32px; font-weight: 800; color: var(--text); margin: 8px 0 4px;
  line-height: 1.05; font-variant-numeric: tabular-nums;
}}
.kpi-unit {{ font-family: 'Poppins', sans-serif; font-size: 13px; color: var(--text-light); font-weight: 600; }}
.kpi-extra {{ font-size: 11px; margin-top: 6px; font-weight: 600; }}
.kpi-extra.gold {{ color: var(--amber); }}
.kpi-extra.cyan {{ color: var(--primary); }}
.kpi-extra.pink {{ color: #ff8fb8; }}
.diff {{ font-size: 11.5px; font-weight: 700; font-family: ui-monospace, monospace; }}
.diff-up {{ color: var(--mint); }}
.diff-down {{ color: var(--coral); }}
.diff-flat {{ color: #8c82a8; }}

.sec-title {{
  font-family: 'Barlow Condensed', 'Poppins', sans-serif;
  font-size: 36px; font-weight: 800; text-align: center; margin: 4px 0 18px;
  background: var(--horizon-grad); -webkit-background-clip: text; -webkit-text-fill-color: transparent;
}}
.sec-sub {{
  font-family: 'Barlow Condensed', 'Poppins', sans-serif;
  font-size: 20px; text-transform: uppercase; letter-spacing: 1px; margin: 28px 0 12px;
  color: var(--text); font-weight: 800; display: inline-flex; align-items: center; gap: 8px;
  border-bottom: 2px solid rgba(255, 77, 141, 0.55); padding-bottom: 4px;
}}
.sec-lbl {{ font-size: 10px; text-transform: uppercase; color: var(--text-light); font-weight: 700; margin: 10px 0 6px; letter-spacing: 0.6px; }}
.box-title {{ font-size: 11px; color: var(--text-light); text-transform: uppercase; letter-spacing: 0.9px; font-weight: 700; margin: 0 0 12px; }}
.accent-cyan {{ color: var(--primary); }} .accent-pink {{ color: var(--pink); }}
.accent-amber {{ color: var(--amber); }} .accent-mint {{ color: var(--mint); }}
.muted {{ color: var(--text-light); }} .fw-700 {{ font-weight: 700; }} .fw-800 {{ font-weight: 800; }}
.muted-note {{ font-size: 12px; color: var(--text-light); margin: 0; }}

.journey-panel {{ background: linear-gradient(145deg, rgba(38, 19, 64, 0.85), rgba(17, 10, 32, 0.88)); }}
.journey-head {{ display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px; margin-bottom: 8px; }}
.journey-note {{ font-size: 10.5px; color: var(--text-light); }}
.journey-passed {{ font-size: 11.5px; color: var(--text-light); margin-bottom: 12px; line-height: 1.55; }}
.journey-labels {{ display: flex; justify-content: space-between; font-size: 13px; font-weight: 700; margin-bottom: 8px; }}
.journey-track {{ height: 12px; background: rgba(255,255,255,0.07); border-radius: 999px; position: relative; }}
.journey-fill {{ position: absolute; left: 0; top: 0; height: 100%; background: var(--horizon-grad); border-radius: 999px; box-shadow: 0 0 14px rgba(255, 77, 141, 0.45); }}
.journey-dot {{ position: absolute; top: 50%; width: 16px; height: 16px; transform: translate(-50%, -50%); border-radius: 50%; background: #fff; box-shadow: 0 0 0 3px var(--pink), 0 0 16px var(--primary); }}
.journey-sub {{ text-align: center; font-size: 11.5px; color: var(--text-light); margin-top: 10px; }}

.streaks-container {{ display: flex; gap: 24px; flex-wrap: wrap; }}
.streak-block {{ flex: 1; min-width: 220px; padding: 12px 14px; border-radius: 12px; background: rgba(255,255,255,0.03); border: 1px solid rgba(255,255,255,0.06); }}
.streak-row {{ display: flex; justify-content: space-between; font-size: 13.5px; margin-bottom: 4px; color: var(--text-light); }}
.streak-row strong {{ color: var(--text); }}
.streak-sub {{ font-size: 11px; color: var(--text-light); margin-top: 4px; }}

.badge-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(175px, 1fr)); gap: 10px; }}
.badge-pill {{ display: flex; align-items: center; gap: 10px; padding: 10px 12px; border-radius: 12px; background: rgba(255,255,255,0.035); border: 1px solid rgba(255,255,255,0.07); }}
.badge-pill > span {{ font-size: 20px; }}
.badge-lbl {{ font-size: 10.5px; color: var(--text-light); }}
.badge-pill strong {{ font-size: 13.5px; color: var(--text); }}

.goal-list {{ display: flex; flex-direction: column; gap: 10px; }}
.goal-item {{ background: rgba(255,255,255,0.035); border: 1px solid rgba(255,255,255,0.06); padding: 12px 14px; border-radius: 12px; }}
.goal-top {{ display: flex; justify-content: space-between; align-items: center; gap: 10px; }}
.goal-left {{ display: flex; align-items: center; gap: 10px; }}
.goal-icon {{ font-size: 20px; }}
.goal-date {{ font-size: 11px; color: var(--text-light); }}
.goal-track {{ margin-top: 10px; height: 6px; background: rgba(255,255,255,0.07); border-radius: 999px; overflow: hidden; }}
.goal-fill {{ height: 100%; background: var(--sunset-grad); border-radius: 999px; }}

.sport-header {{ display: flex; align-items: center; gap: 10px; margin-bottom: 12px; }}
.icon-circle {{ width: 34px; height: 34px; border-radius: 10px; display: flex; align-items: center; justify-content: center; border: 1px solid; font-size: 17px; }}
.stat-row {{ display: flex; justify-content: space-between; align-items: center; font-size: 12.5px; margin-bottom: 6px; color: var(--text-light); }}
.stat-row strong {{ color: var(--text); }}
.val-group {{ display: flex; gap: 8px; align-items: center; }}

.gear-card {{ display: flex; flex-direction: column; gap: 10px; }}
.gear-head {{ display: flex; align-items: center; gap: 8px; font-size: 14px; }}
.gear-main {{ background: rgba(0,0,0,0.22); border: 1px solid rgba(255,255,255,0.06); padding: 10px 12px; border-radius: 10px; }}
.gear-lbl {{ font-size: 10px; text-transform: uppercase; color: var(--text-light); font-weight: 700; margin-bottom: 4px; letter-spacing: 0.5px; }}
.gear-vals {{ display: flex; justify-content: space-between; align-items: baseline; }}
.gear-km {{ font-family: 'Barlow Condensed', 'Poppins', sans-serif; font-size: 24px; font-weight: 800; font-variant-numeric: tabular-nums; }}
.gear-hr {{ font-size: 12px; color: var(--text-light); font-weight: 600; }}
.gear-sub {{ display: flex; justify-content: space-between; font-size: 11px; color: var(--text-light); }}
.wear-wrap {{ margin-top: 2px; }}
.wear-top {{ display: flex; justify-content: space-between; font-size: 10px; color: var(--text-light); margin-bottom: 4px; }}
.wear-track {{ height: 5px; background: rgba(255,255,255,0.08); border-radius: 999px; overflow: hidden; }}
.wear-fill {{ height: 100%; border-radius: 999px; }}

.hof-header {{ font-family: 'Barlow Condensed', 'Poppins', sans-serif; font-size: 22px; font-weight: 800; display: flex; align-items: center; gap: 8px; margin-bottom: 6px; }}
.top3-item {{ display: flex; justify-content: space-between; align-items: center; gap: 8px; padding: 6px 0; border-bottom: 1px solid rgba(255,255,255,0.05); }}
.top3-item:last-child {{ border-bottom: none; }}
.top3-val {{ font-weight: 700; font-size: 13px; color: var(--text); }}
.top3-name {{ font-size: 11px; color: var(--text-light); }}
.top3-name a, .col-name a {{ color: inherit; text-decoration: none; border-bottom: 1px dotted rgba(45,226,230,0.45); }}
.top3-name a:hover, .col-name a:hover {{ color: var(--primary); }}
.date-pill {{ font-size: 10.5px; color: var(--text-light); background: rgba(255,255,255,0.06); padding: 2px 8px; border-radius: 999px; white-space: nowrap; }}

.log-controls {{ display: flex; flex-direction: column; gap: 10px; margin-bottom: 12px; }}
.log-search {{
  width: 100%; padding: 10px 14px; border-radius: 12px; font-family: inherit; font-size: 13px;
  color: var(--text); background: rgba(0,0,0,0.28); border: 1px solid rgba(255,130,198,0.22); outline: none;
}}
.log-search:focus {{ border-color: var(--primary); box-shadow: 0 0 0 2px rgba(45,226,230,0.2); }}
.filter-row {{ display: flex; flex-wrap: wrap; gap: 6px; }}
.filter-pill {{
  font-family: inherit; font-size: 11.5px; font-weight: 600; cursor: pointer;
  padding: 5px 12px; border-radius: 999px; color: var(--text-light);
  background: rgba(255,255,255,0.05); border: 1px solid rgba(255,255,255,0.09);
}}
.filter-pill.active {{ background: rgba(45,226,230,0.18); color: var(--primary); border-color: rgba(45,226,230,0.5); }}
.table-wrap {{ overflow-x: auto; }}
.log-table {{ width: 100%; border-collapse: collapse; font-size: 12.5px; }}
.log-table th {{ text-align: left; padding: 10px 8px; border-bottom: 1px solid rgba(255,130,198,0.18); color: var(--text-light); font-weight: 700; font-size: 11px; text-transform: uppercase; }}
.log-table td {{ padding: 9px 8px; border-bottom: 1px solid rgba(255,255,255,0.04); color: var(--text); }}
.log-table tbody tr:hover {{ background: rgba(255,77,141,0.06); }}
.col-date {{ white-space: nowrap; color: var(--text-light); }}
.col-type {{ width: 40px; text-align: center; }}
.col-num {{ text-align: right !important; font-variant-numeric: tabular-nums; white-space: nowrap; }}
@media(max-width: 600px) {{ .hide-sm {{ display: none; }} }}
</style>
{plotly_head_tags}
</head>
<body>
<div class="container">
  <header class="hero-header">
    <div>
      <h1 class="hero-title">Sportoverzicht</h1>
      <p class="hero-sub">Jaaroverzicht en all-time statistieken van alle activiteiten</p>
    </div>
    <span class="hero-meta">Bijgewerkt: {updated_lbl}</span>
  </header>
  <nav class="nav">{nav}</nav>
  {sects}
</div>
<script>
const logState = {{}};
function openTab(e, id) {{
  document.querySelectorAll('.tab-content').forEach(el => el.style.display = 'none');
  document.querySelectorAll('.nav-btn').forEach(el => el.classList.remove('active'));
  const target = document.getElementById(id);
  target.style.display = 'block';
  e.currentTarget.classList.add('active');
  window.scrollTo({{ top: 0, behavior: 'smooth' }});
  setTimeout(() => {{
    if (window.Plotly) {{
      target.querySelectorAll('.plotly-graph-div').forEach(plot => Plotly.Plots.resize(plot));
    }}
  }}, 60);
}}
window.addEventListener('load', () => {{
  if (window.Plotly) {{
    document.querySelectorAll('.tab-content[style*="display:block"] .plotly-graph-div').forEach(plot => Plotly.Plots.resize(plot));
  }}
}});
function applyLogFilter(yr) {{
  const st = logState[yr] || {{ cat: 'ALL', q: '' }};
  document.querySelectorAll('#log-' + yr + ' tbody tr').forEach(tr => {{
    const matchCat = st.cat === 'ALL' || tr.dataset.cat === st.cat;
    const matchQ = !st.q || tr.dataset.name.includes(st.q);
    tr.style.display = (matchCat && matchQ) ? '' : 'none';
  }});
}}
function filterLog(yr, cat, btn) {{
  logState[yr] = Object.assign({{ q: '' }}, logState[yr], {{ cat }});
  document.querySelectorAll('#filters-' + yr + ' .filter-pill').forEach(p => p.classList.remove('active'));
  btn.classList.add('active');
  applyLogFilter(yr);
}}
function searchLog(yr, val) {{
  logState[yr] = Object.assign({{ cat: 'ALL' }}, logState[yr], {{ q: val.trim().toLowerCase() }});
  applyLogFilter(yr);
}}
</script>
</body>
</html>"""

        with open('dashboard.html', 'w', encoding='utf-8') as f:
            f.write(html)
        print(f"✅ Dashboard klaar! Actieve tab: {default_year}")
    except Exception as e:
        print(f"❌ Fout: {e}")
        raise


if __name__ == "__main__":
    genereer_dashboard()
