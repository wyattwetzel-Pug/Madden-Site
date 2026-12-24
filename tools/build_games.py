"""Builds public/nfl/g/Y.json (points by quarter, stadium and drives for every real game) and prints the 2026 home stadiums.

Usage: python3 tools/build_games.py DATA_FOLDER
The data folder is the one build_nfl.py uses: games.csv and x/play_by_play_Y.parquet, from nflverse (CC BY 4.0).

Each file maps "type-week-HOME" to {q: [away by quarter, home by quarter], s: stadium, d: drives}.
A drive is [1 for the home team, quarter, clock, start, plays, yards, time, result, away score, home score, scoring play].
"""
import json, os, re, sys
import pandas as pd

SRC, OUT = sys.argv[1], os.path.join(os.path.dirname(__file__), '../public/nfl/g')
FIX = {'LA': 'LAR', 'STL': 'LAR', 'OAK': 'LV', 'SD': 'LAC'}
KIND = {'REG': ('reg', 0), 'WC': ('post', 1), 'DIV': ('post', 2), 'CON': ('post', 3), 'SB': ('post', 4)}
COLS = ['game_id', 'home_team', 'posteam', 'qtr', 'fixed_drive', 'fixed_drive_result', 'drive_play_count', 'drive_time_of_possession', 'drive_start_yard_line',
        'drive_game_clock_start', 'drive_quarter_start', 'ydsnet', 'total_home_score', 'total_away_score', 'sp', 'desc', 'play_type', 'touchdown', 'field_goal_result', 'safety']
# Stadium names the source was slow to change: team, first season, name.
NAMES = [('BUF', 2020, 'Bills Stadium'), ('BUF', 2021, 'Highmark Stadium'), ('CLE', 2023, 'Cleveland Browns Stadium'), ('CLE', 2024, 'Huntington Bank Field'), ('JAX', 2023, 'EverBank Stadium'), ('NO', 2021, 'Caesars Superdome'), ('WAS', 2024, 'Northwest Stadium')]
G = pd.read_csv(f'{SRC}/games.csv')
team = lambda t: FIX.get(t, t)
num = lambda x: 0 if pd.isna(x) else int(x)
txt = lambda x: '' if pd.isna(x) else str(x)


def tidy(s):
    s = re.sub(r'^\([\d:]+\)\s*', '', s)
    s = re.sub(r'\((Shotgun|No Huddle|No Huddle, Shotgun|Punt formation|Field Goal formation)[^)]*\)\s*', '', s)
    s = re.sub(r'\s*(The Replay Official|.{0,40}challenged|PENALTY).*$', '', s)
    s = re.sub(r', Center-.*$', '.', s)
    s = re.sub(r'\b\d+-(?=[A-Z])', '', s)
    return s.strip()


def place(g, y):
    new = [n for t, a, n in NAMES if t == team(g.home_team) and y >= a]
    return new[-1] if new and g.location != 'Neutral' else txt(g.stadium)


def build(y):
    p = pd.read_parquet(f'{SRC}/x/play_by_play_{y}.parquet', columns=COLS); by = dict(list(p.groupby('game_id'))); out, bad = {}, []
    for g in G[(G.season == y) & G.home_score.notna()].itertuples():
        ty, po = KIND[g.game_type]; r = {'s': place(g, y)}; out[f'{ty}-{po or int(g.week)}-{team(g.home_team)}'] = r
        x = by.get(g.game_id)
        if x is None: bad.append(g.game_id); continue
        qs, last = [[], []], [0, 0]
        for q in range(1, max(4, num(x.qtr.max())) + 1):
            z = x[x.qtr == q]
            for i, c in enumerate(('total_away_score', 'total_home_score')):
                v = max(last[i], num(z[c].max())) if len(z) else last[i]
                qs[i].append(v - last[i]); last[i] = v
        if last != [int(g.away_score), int(g.home_score)]: bad.append(g.game_id); continue
        r['q'] = qs; D = r['d'] = []
        for _, z in x[x.fixed_drive.notna()].groupby('fixed_drive'):
            w = z[z.posteam.notna() & z.drive_play_count.notna()]
            if not len(w): continue
            f, res = w.iloc[0], txt(z.fixed_drive_result.iloc[-1])
            if not num(f.drive_play_count): continue
            sc = z[(z.sp == 1) & ((z.touchdown == 1) | (z.field_goal_result == 'made') | (z.safety == 1))]
            yl = re.sub(r'^([A-Z]+)', lambda m: team(m[1]), txt(f.drive_start_yard_line)); e = z.iloc[-1]
            D.append([int(f.posteam == f.home_team), num(f.drive_quarter_start), re.sub(r'^0(?=\d)', '', txt(f.drive_game_clock_start)) or '0:00', yl, num(f.drive_play_count), num(f.ydsnet), txt(f.drive_time_of_possession), res,
                      num(z.total_away_score.max()), num(z.total_home_score.max())] + ([tidy(txt(sc.iloc[-1].desc))] if len(sc) else []))
    return out, bad


if __name__ == '__main__':
    os.makedirs(OUT, exist_ok=True)
    for y in range(2011, 2026):
        o, bad = build(y); f = f'{OUT}/{y}.json'
        json.dump(o, open(f, 'w'), separators=(',', ':'), ensure_ascii=False); print(y, len(o), 'games', os.path.getsize(f) // 1024, 'KB', 'left out', bad)
    n = G[(G.season == 2026) & (G.game_type == 'REG')]
    print('|'.join(f'{team(t)}:{s}' for t, s in n[n.location != 'Neutral'].groupby('home_team').stadium.agg(lambda s: s.mode()[0]).items()))
    print([(team(g.home_team), int(g.week), g.stadium) for g in n[n.location == 'Neutral'].itertuples()])
