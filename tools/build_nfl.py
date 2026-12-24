#!/usr/bin/env python3
"""Builds public/nfl/<year>.json and public/nfl/history.json from nflverse data (CC BY 4.0, github.com/nflverse).

Usage: build_nfl.py <data folder> <output folder>
The data folder holds nflverse release files: games.csv, stats_player_week_Y.csv, stats_team_week_Y.csv, roster_Y.csv,
and in x/: depth_charts_Y.csv, snap_counts_Y.csv (from 2013), play_by_play_Y.parquet.
"""
import json, sys, os
from collections import defaultdict
import pandas as pd

SRC, OUT = sys.argv[1], sys.argv[2]
YEARS = range(2011, 2026)
FIX = {'LA': 'LAR', 'STL': 'LAR', 'SL': 'LAR', 'RAM': 'LAR', 'OAK': 'LV', 'SD': 'LAC', 'BLT': 'BAL', 'CLV': 'CLE', 'ARZ': 'ARI', 'HST': 'HOU', 'JAC': 'JAX', 'WSH': 'WAS'}
DIV = {'AFC East': 'BUF MIA NE NYJ', 'AFC North': 'BAL CIN CLE PIT', 'AFC South': 'HOU IND JAX TEN', 'AFC West': 'DEN KC LV LAC',
       'NFC East': 'DAL NYG PHI WAS', 'NFC North': 'CHI DET GB MIN', 'NFC South': 'ATL CAR NO TB', 'NFC West': 'ARI LAR SF SEA'}
DIVOF = {t: d for d, l in DIV.items() for t in l.split()}
tm = lambda c: FIX.get(c, c)
num = lambda x: 0 if pd.isna(x) else (int(x) if float(x).is_integer() else round(float(x), 1))
txt = lambda x: '' if pd.isna(x) else str(x).strip()
NAME = {'Robert Griffin': 'Robert Griffin III'}

# How each group's numbers line up with the site: the usual ones first, then the extras the Stats page shows.
GROUPS = {
    'pass': ['completions', 'attempts', 'passing_yards', 'passing_tds', 'passing_interceptions', 'sacks_suffered', '_lng_pass'],
    'rush': ['carries', 'rushing_yards', 'rushing_tds', 'rushing_fumbles', '_lng_rush', 'rushing_20', None, None],
    'rec': ['receptions', 'receiving_yards', 'receiving_tds', '_lng_rec', 'receiving_yards_after_catch', None],
    'def': ['_tkl', 'def_tackles_for_loss', 'def_sacks', 'def_interceptions', 'def_pass_defended', 'def_fumbles_forced', '_dtd', 'fumble_recovery_opp', 'def_interception_yards', 'def_safeties', None],
    'kick': ['fg_made', 'fg_att', 'pat_made', 'pat_att', 'fg_long', '_f50', None],
    'punt': ['pt_att', 'pt_yards', 'pt_inside_20', 'pt_touchback', 'pt_long', 'pt_net_yards', 'pt_blocked'],
}
SIDE = {  # depth chart names to the site's lineup spots; None means the side isn't given
    'LT': 'LT', 'LOT': 'LT', 'LG': 'LG', 'C': 'C', 'OC': 'C', 'RG': 'RG', 'RT': 'RT', 'ROT': 'RT',
    'QB': 'QB', 'RB': 'HB', 'HB': 'HB', 'RBC': 'HB', 'FB': 'FB', 'H-B': 'FB', 'WR': 'WR', 'TE': 'TE',
    'LDE': 'LE', 'LE': 'LE', 'RDE': 'RE', 'RE': 'RE', 'DE': 'DE', 'END': 'DE', 'DL': 'DE', 'DT': 'DT', 'LDT': 'DT', 'RDT': 'DT', 'NT': 'DT', 'UT': 'DT',
    'LOLB': 'LOLB', 'ROLB': 'ROLB', 'OLB': 'OLB', 'RUSH': 'EDGE', 'LEO': 'EDGE', 'JLB': 'ILB', '$LB': 'CB', 'BLB': 'OLB',
    'MLB': 'MLB', 'MIKE': 'MLB', 'ILB': 'ILB', 'LILB': 'ILB', 'RILB': 'ILB', 'MO': 'ILB', 'LB': 'LB', 'WLB': 'WLB', 'WILL': 'WLB', 'SLB': 'SLB', 'SAM': 'SLB', 'LSB': 'SLB',
    'CB': 'CB', 'LCB': 'CB', 'RCB': 'CB', 'NCB': 'CB', 'NB': 'CB', 'NICK': 'CB', 'FS': 'FS', 'SS': 'SS', 'S': 'S', 'DB': 'S'}
FAMILY = {'LT': 'OL', 'LG': 'OL', 'C': 'OL', 'RG': 'OL', 'RT': 'OL', 'QB': 'QB', 'HB': 'RB', 'FB': 'RB', 'WR': 'WR', 'TE': 'TE'}
fam = lambda s: FAMILY.get(s) or ('DB' if s in ('CB', 'FS', 'SS', 'S') else 'F7')
BASE = {'QB': 'QB', 'RB': 'HB', 'HB': 'HB', 'FB': 'FB', 'WR': 'WR', 'TE': 'TE', 'T': 'OT', 'OT': 'OT', 'G': 'OG', 'OG': 'OG', 'C': 'C', 'OL': 'OG', 'K': 'K', 'PK': 'K', 'P': 'P', 'LS': 'LS',
        'DE': 'DE', 'DT': 'DT', 'NT': 'DT', 'DL': 'DE', 'OLB': 'OLB', 'ILB': 'ILB', 'MLB': 'MLB', 'LB': 'LB', 'CB': 'CB', 'DB': 'CB', 'S': 'S', 'FS': 'FS', 'SS': 'SS', 'SAF': 'S'}

GAMES = pd.read_csv(f'{SRC}/games.csv')
for c in ('home_team', 'away_team'): GAMES[c] = GAMES[c].map(tm)
KIND = {'REG': ('reg', 0), 'WC': ('post', 1), 'DIV': ('post', 2), 'CON': ('post', 3), 'SB': ('post', 4)}

# A bio that is blank in one year's roster is filled from another year.
ROS = {y: pd.read_csv(f'{SRC}/roster_{y}.csv', dtype=str) for y in YEARS}
BIO = defaultdict(dict)
for y in YEARS:
    for r in ROS[y].itertuples():
        for k in ('college', 'headshot_url', 'height', 'weight', 'birth_date', 'pfr_id'):
            if txt(getattr(r, k)) and txt(r.gsis_id): BIO[r.gsis_id][k] = txt(getattr(r, k))


def ranks(gs):
    """Division order by the NFL's own tiebreakers, down to strength of schedule."""
    res = [(a, b, 1 if x > y else 0 if x < y else .5) for g in gs for a, b, x, y in ((g['h'], g['a'], g['hs'], g['as']), (g['a'], g['h'], g['as'], g['hs']))]
    by = defaultdict(list)
    for a, b, w in res: by[a].append((b, w))
    pct = lambda l: sum(w for _, w in l) / len(l) if l else 0
    P = {t: pct(by[t]) for t in DIVOF}
    def key_steps(t, grp):
        opp = lambda s: [x for x in by[t] if x[0] in s]
        common = set.intersection(*[{o for o, _ in by[q]} for q in grp])
        beaten = [P[o] for o, w in by[t] if w == 1]
        conf = {o for o in DIVOF if DIVOF[o][:3] == DIVOF[t][:3]}
        return [pct(opp(set(grp) - {t})), pct(opp({o for o in DIVOF if DIVOF[o] == DIVOF[t]})), pct(opp(common)), pct(opp(conf)),
                sum(beaten) / len(beaten) if beaten else 0, sum(P[o] for o, _ in by[t]) / len(by[t])]
    def order(grp):
        if len(grp) < 2: return list(grp)
        ks = {t: key_steps(t, grp) for t in grp}
        for i in range(6):
            top = max(ks[t][i] for t in grp); best = [t for t in grp if abs(ks[t][i] - top) < 1e-9]
            if len(best) < len(grp):
                first = order(best)[0]
                return [first] + order([t for t in grp if t != first])
        return sorted(grp)
    out = {}
    for d, l in DIV.items():
        l = l.split(); seq = []
        for p in sorted({P[t] for t in l}, reverse=True): seq += order([t for t in l if P[t] == p])
        for i, t in enumerate(seq): out[t] = i + 1
    return out


def build(y):
    gm = GAMES[(GAMES.season == y) & GAMES.home_score.notna()]
    weeks, wk_of, games = {}, {}, []
    for g in gm.itertuples():
        ty, po = KIND[g.game_type]; k = (ty, po or int(g.week)); wk_of[g.game_id] = k
        d = {'h': g.home_team, 'a': g.away_team, 'hs': int(g.home_score), 'as': int(g.away_score), 'd': g.gameday}
        if g.location == 'Neutral': d['nt'] = 1
        if num(g.overtime): d['ot'] = 1
        weeks.setdefault(k, {'type': k[0], 'week': k[1], 'games': [], 'ts': {}, 'ln': {q: [] for q in GROUPS}})['games'].append(d)
        if ty == 'reg': games.append(d)

    # play by play: longest plays, 3rd downs, first downs by penalty, time of possession
    pb = pd.read_parquet(f'{SRC}/x/play_by_play_{y}.parquet', columns=['game_id', 'posteam', 'play_type', 'complete_pass', 'passer_player_id', 'receiver_player_id', 'rusher_player_id', 'passing_yards', 'receiving_yards',
                         'rushing_yards', 'third_down_converted', 'third_down_failed', 'first_down_penalty', 'fixed_drive', 'drive_time_of_possession', 'two_point_attempt', 'rush_attempt'])
    pb['posteam'] = pb.posteam.map(lambda c: tm(c) if isinstance(c, str) else c)
    real = pb[pb.two_point_attempt != 1]
    lng = {'pass': real.groupby(['game_id', 'passer_player_id']).passing_yards.max(), 'rec': real.groupby(['game_id', 'receiver_player_id']).receiving_yards.max(), 'rush': real.groupby(['game_id', 'rusher_player_id']).rushing_yards.max()}
    lng = {k: v.to_dict() for k, v in lng.items()}
    third = real.groupby(['game_id', 'posteam'])[['third_down_converted', 'third_down_failed', 'first_down_penalty']].sum()
    dr = pb.dropna(subset=['drive_time_of_possession', 'posteam']).groupby(['game_id', 'fixed_drive']).agg(t=('posteam', 'first'), p=('drive_time_of_possession', 'first')).reset_index()
    dr['s'] = dr.p.map(lambda v: int(str(v).split(':')[0]) * 60 + int(str(v).split(':')[1]))
    top = dr.groupby(['game_id', 't']).s.sum().to_dict()

    ts = pd.read_csv(f'{SRC}/stats_team_week_{y}.csv')
    for r in ts.itertuples():
        if r.game_id not in wk_of: continue
        t, w = tm(r.team), weeks[wk_of[r.game_id]]
        q = third.loc[(r.game_id, t)] if (r.game_id, t) in third.index else None
        o = {'pass': num(r.passing_yards) - abs(num(r.sack_yards_lost)), 'rush': num(r.rushing_yards), 'fd': num(r.passing_first_downs) + num(r.rushing_first_downs) + (num(q.first_down_penalty) if q is not None else 0),
             'to': num(r.passing_interceptions) + num(r.fumbles_lost_total), 'sck': num(r.def_sacks), 'pen': num(r.penalty_yards)}
        if q is not None: o['tm'] = num(q.third_down_converted); o['ta'] = o['tm'] + num(q.third_down_failed)
        w['ts'][t] = o
    for gid, k in wk_of.items():  # possession only when the two sides add up to the length of the game
        g = gm[gm.game_id == gid].iloc[0]; a, b = top.get((gid, g.away_team), 0), top.get((gid, g.home_team), 0)
        if 3560 <= a + b <= (3640 if not num(g.overtime) else 4540):
            for t, s in ((g.away_team, a), (g.home_team, b)):
                if t in weeks[k]['ts']: weeks[k]['ts'][t]['top'] = f'{s // 60}:{s % 60:02d}'

    # players
    P, idx = [], {}
    ro = ROS[y].copy(); ro['team'] = ro.team.map(tm)
    seen = {r.gsis_id: r for r in ro.itertuples() if txt(r.gsis_id)}
    st = pd.read_csv(f'{SRC}/stats_player_week_{y}.csv', low_memory=False)
    st = st[st.game_id.isin(wk_of) & st.player_id.notna()].copy(); st['team'] = st.team.map(tm)
    st['_tkl'] = st.def_tackles_solo.fillna(0) + st.def_tackles_with_assist.fillna(0) + st.def_tackle_assists.fillna(0)
    st['_dtd'] = st.def_tds.fillna(0) + st.fumble_recovery_tds.fillna(0)
    st['_f50'] = st.fg_made_50_59.fillna(0) + st.fg_made_60_.fillna(0)
    for g in lng: st['_lng_' + g] = [lng[g].get((a, b), 0) for a, b in zip(st.game_id, st.player_id)]
    stint = defaultdict(lambda: {'gp': set(), 'sn': 0, 'one': 0, 'on': 0, 'side': defaultdict(float), 'lg': set()})
    kr, pr, lostf = defaultdict(int), defaultdict(int), {}
    names = {}
    for r in st.to_dict('records'):
        pid, t, k = r['player_id'], r['team'], wk_of[r['game_id']]; names[pid] = (r['player_display_name'], r['position'], r.get('headshot_url'))
        if k[0] == 'reg':
            stint[pid, t]['lg'].add(r['game_id']); kr[pid, t] += num(r['kickoff_returns']); pr[pid, t] += num(r['punt_returns'])
        i = idx.setdefault(pid, len(idx)); w = weeks[k]
        for g, cols in GROUPS.items():
            v = [num(r[c]) if c else 0 for c in cols]; core = {'pass': 5, 'rush': 4, 'rec': 3, 'def': 7, 'kick': 4, 'punt': 4}[g]
            if any(v[:core]):
                while v and not v[-1]: v.pop()
                w['ln'][g].append([t, i, *v])
        fl = num(r['rushing_fumbles_lost']) + num(r['receiving_fumbles_lost']) + num(r['sack_fumbles_lost'])
        if fl: w.setdefault('fl', []).append([i, fl])
    pfr = {v.get('pfr_id'): g for g, v in BIO.items() if v.get('pfr_id')}
    if y >= 2013:
        sn = pd.read_csv(f'{SRC}/x/snap_counts_{y}.csv'); sn = sn[sn.game_type == 'REG']
        full = {(txt(r.full_name).lower(), r.team): r.gsis_id for r in ro.itertuples() if txt(r.gsis_id)}
        for r in sn.itertuples():
            t = tm(r.team); pid = pfr.get(r.pfr_player_id) or full.get((str(r.player).lower(), t))
            if not pid: continue
            q = stint[pid, t]; s = num(r.offense_snaps) + num(r.defense_snaps); q['sn'] += s
            if s or num(r.st_snaps): q['gp'].add(r.game_id)
            names.setdefault(pid, (r.player, r.position, ''))
    inner = defaultdict(lambda: defaultdict(int))
    if y < 2025:
        dc = pd.read_csv(f'{SRC}/x/depth_charts_{y}.csv', dtype=str); dc = dc[(dc.game_type == 'REG') & (dc.formation != 'Special Teams')]
        rows = [(tm(r.club_code), r.week, txt(r.gsis_id), txt(r.depth_position), txt(r.depth_team)) for r in dc.itertuples()]
    else:
        dc = pd.read_csv(f'{SRC}/x/depth_charts_{y}.csv', dtype=str); dc = dc[(dc.dt >= '2025-09-04') & (dc.dt < '2026-01-06') & (dc.pos_grp != 'Special Teams')].copy()
        dc['w'] = pd.to_datetime(dc.dt).dt.strftime('%G-%V'); dc = dc[dc.dt == dc.groupby(['team', 'w']).dt.transform('min')]
        rows = [(tm(r.team), r.w, txt(r.gsis_id), txt(r.pos_abb), txt(r.pos_rank)) for r in dc.itertuples()]
    for t, w, pid, pos, rk in rows:
        s = SIDE.get(pos)
        if not s or not pid: continue
        q = stint[pid, t]; q['side'][s] += 3 if rk == '1' else 1; q['on'] += 1; q['one'] += rk == '1'
        if rk == '1' and s in ('ILB', 'MLB'): inner[t][w] += 1
    three4 = {t for t in DIVOF if sum(v >= 2 for v in inner[t].values()) >= 6}

    keep = {}
    for pid, r in seen.items():
        if txt(r.status) in ('ACT', 'RES', 'INA', 'PUP', 'NON', 'SUS', 'RSN', 'RSR', 'EXE'): keep[pid] = r.team
    teams = defaultdict(set)
    for (pid, t), q in stint.items():
        if q['lg'] or q['gp']: teams[pid].add(t)
    for pid, t in keep.items(): teams[pid].add(t)
    for pid in teams: idx.setdefault(pid, len(idx))

    TK, SK = defaultdict(float), defaultdict(float)
    for w in weeks.values():
        if w['type'] == 'reg':
            for t, i, *v in w['ln']['def']: TK[i, t] += v[0]; SK[i, t] += v[2] if len(v) > 2 else 0

    def rusher(pid, t):  # listed as a linebacker, but plays on the edge: lots of snaps, few tackles, some sacks
        n = stint[pid, t]['sn']; k = (idx[pid], t); return n >= 150 and TK[k] / n < .075 and SK[k] >= 2

    def spot(pid, t, base, wt):
        q = stint[pid, t]; sd = dict(q['side'])
        if base in ('K', 'P', 'LS', 'QB'): return base
        best = max(sd, key=sd.get) if sd else None
        bf = {'OT': 'OL', 'OG': 'OL', 'HB': 'RB'}.get(base) or fam(base)
        if best and fam(best) != bf:
            same = [s for s in sd if fam(s) == bf]; best = max(same, key=sd.get) if same else (best if base in ('LB', 'DE') else None)
        s = best or base; heavy = wt >= 285
        if s in ('LE', 'RE', 'DE', 'EDGE') and heavy and (t in three4 or wt >= 300): return 'DT'
        if s in ('LE', 'LOLB', 'SLB') and (s == 'LE' or t in three4 or rusher(pid, t)): return '?EDGE<'
        if s in ('RE', 'ROLB', 'WLB') and (s == 'RE' or t in three4 or rusher(pid, t)): return '?EDGE>'
        if s in ('OLB', 'LB', 'ILB') and rusher(pid, t): return '?EDGE'
        if s in ('LT', 'LG', 'C', 'RG', 'RT', 'HB', 'FB', 'WR', 'TE', 'DT', 'CB', 'FS', 'SS'): return s
        if t in three4:
            if s == 'OLB': return '?EDGE'
            if s in ('ILB', 'LB', 'MLB'): return '?IN'
        else:
            if s in ('SLB', 'LOLB'): return 'SAM'
            if s in ('WLB', 'ROLB'): return 'WILL'
            if s in ('MLB', 'ILB'): return 'MIKE'
            if s in ('OLB', 'LB'): return '?OUT'
        return {'DE': '?EDGE', 'EDGE': '?EDGE', 'OT': '?OT', 'OG': '?OG', 'S': '?S'}.get(s, s)
    PAIR = {'?EDGE': ('LEDGE', 'REDGE'), '?IN': ('MIKE', 'WILL'), '?OUT': ('WILL', 'SAM'), '?OT': ('LT', 'RT'), '?OG': ('LG', 'RG'), '?S': ('FS', 'SS')}
    info = {}
    for pid, i in idx.items():
        r, b, nm = seen.get(pid), BIO.get(pid, {}), names.get(pid)
        pos = txt(r.depth_chart_position) if r is not None else ''; pos = pos if pos in BASE else (txt(r.position) if r is not None else ''); pos = BASE.get(pos) or BASE.get(nm[1] if nm else '', 'LB')
        wt = num(float(b['weight'])) if b.get('weight') else 0
        if b.get('birth_date'): bd = b['birth_date']; age = y - int(bd[:4]) - (bd[5:] > '09-01')
        else: age = ''
        ht = b.get('height', ''); ht = (int(ht.split('-')[0]) * 12 + int(ht.split('-')[1])) if '-' in ht else int(float(ht)) if ht else ''
        hs = (txt(r.headshot_url) if r is not None else '') or b.get('headshot_url', '') or txt(nm[2] if nm else ''); hs = ('u:' if '/upload/' in hs else '') + hs.split('/league/')[1] if '/league/' in hs else ''
        info[pid] = dict(i=i, name=(txt(r.full_name) if r is not None else '') or (nm[0] if nm else f'{txt(r.first_name)} {txt(r.last_name)}'), base=pos, wt=wt, age=age, ht=ht, hs=hs, col=b.get('college', '').split(';')[0], num=num(float(r.jersey_number)) if r is not None and txt(r.jersey_number) else '',
                         exp=num(float(r.years_exp)) if r is not None and txt(r.years_exp) else '')
    many = defaultdict(int)  # a photo shared by many players is a stand-in picture
    for o in info.values(): many[o['hs']] += 1
    for o in info.values(): o['hs'] = '' if many[o['hs']] > 2 else o['hs']
    out = [None] * len(idx); spots = {}
    for t in DIVOF:
        mem = [p for p in teams if t in teams[p]]
        sc = {p: stint[p, t]['sn'] + (stint[p, t]['one'] * 55 + stint[p, t]['on'] * 5 if y < 2013 else stint[p, t]['one'] * .5) + len(stint[p, t]['lg']) * .1 for p in mem}
        taken = defaultdict(float); later = []
        for p in sorted(mem, key=lambda p: -sc[p]):
            s = spot(p, t, info[p]['base'], info[p]['wt'])
            if s[0] == '?': later.append((p, s))
            else: spots[p, t] = s; taken[s] = max(taken[s], sc[p])
        for p, s in later:  # no side on the depth chart: the busiest goes where the starter is weakest
            a, b = PAIR[s.rstrip('<>')]; pre = {'<': a, '>': b}.get(s[-1])
            if pre and (not taken[pre] or (taken[a] and taken[b])): spots[p, t] = pre; taken[pre] = max(taken[pre], sc[p]); continue
            c = a if taken[a] <= taken[b] else b
            if taken[a] and taken[b]: n1 = sum(1 for k, v in spots.items() if k[1] == t and v == a); n2 = sum(1 for k, v in spots.items() if k[1] == t and v == b); c = (a if n1 <= n2 else b) if sc[p] < min(taken[a], taken[b]) else c
            spots[p, t] = c; taken[c] = max(taken[c], sc[p])
        for p in mem: stint[p, t]['score'] = round(sc[p])
    for pid, i in idx.items():
        o = info[pid]; last = seen[pid].team if pid in seen and seen[pid].team in teams[pid] else None
        ts0 = sorted(teams[pid], key=lambda t: (t != last, -stint[pid, t].get('score', 0)))
        out[i] = [pid.replace('00-00', ''), NAME.get(o['name'], o['name']), o['num'], o['hs'], o['age'], o['ht'], o['wt'] or '', o['col'], o['exp'],
                  [[t, spots[pid, t], len(stint[pid, t]['gp'] | stint[pid, t]['lg']) if y >= 2013 or spots[pid, t] not in ('LT', 'LG', 'C', 'RG', 'RT', 'LS') else -1, stint[pid, t]['sn'], stint[pid, t]['score'], kr[pid, t], pr[pid, t]] for t in ts0]]
    for w in weeks.values(): w['ln'] = {k: v for k, v in w['ln'].items() if v}
    order = sorted(weeks.values(), key=lambda w: (w['type'] == 'post', w['week']))
    return {'y': y, 'w': order, 'p': out, 'r': ranks(games)}


HG = {'pass': 5, 'rush': 4, 'rec': 3, 'def': 7, 'kick': 4, 'punt': 4}
MOST = [('pass', 2, 'Passing yards'), ('pass', 3, 'Passing touchdowns'), ('rush', 1, 'Rushing yards'), ('rec', 1, 'Receiving yards'), ('def', 2, 'Sacks'), ('def', 0, 'Tackles')]
if __name__ == '__main__':
    os.makedirs(OUT, exist_ok=True)
    H = {t: {'s': [], 'car': {g: defaultdict(lambda k=k: [0] * k) for g, k in HG.items()}, 'g': {}, 'y': {}} for t in DIVOF}; nm = {}
    for y in YEARS:
        D = build(y); json.dump(D, open(f'{OUT}/{y}.json', 'w'), separators=(',', ':'), ensure_ascii=False)
        rec = {t: [0, 0, 0, 0, 0] for t in DIVOF}; post = {}
        for w in D['w']:
            for g in w['games']:
                for t, a, b in ((g['h'], g['hs'], g['as']), (g['a'], g['as'], g['hs'])):
                    if w['type'] == 'post': post[t] = [w['week'], a > b]
                    else: r = rec[t]; r[0 if a > b else 1 if a < b else 2] += 1; r[3] += a; r[4] += b
        for t in DIVOF: H[t]['s'].append([y, *rec[t], *(post.get(t, [0, False])), D['r'][t]])
        season = defaultdict(lambda: [0] * 7)
        for w in D['w']:
            for g, l in w['ln'].items():
                for t, i, *v in l:
                    pid = D['p'][i][0]; nm[pid] = D['p'][i][1]; c = H[t]['car'][g][pid]
                    for k, x in enumerate(v[:HG[g]]): c[k] += x
                    if w['type'] == 'reg':
                        for k, x in enumerate(v[:HG[g]]): season[t, g, pid][k] += x
                    for q, k, _ in MOST:
                        if q == g and len(v) > k and v[k] > H[t]['g'].get((q, k), [0])[0]: H[t]['g'][q, k] = [v[k], pid, y, w['type'], w['week']]
        for (t, g, pid), v in season.items():
            for q, k, _ in MOST:
                if q == g and v[k] > H[t]['y'].get((q, k), [0])[0]: H[t]['y'][q, k] = [v[k], pid, y]
        print(y, os.path.getsize(f'{OUT}/{y}.json') // 1024, 'KB')
    key = {'pass': 2, 'rush': 1, 'rec': 1, 'def': 0, 'kick': 0, 'punt': 1}; J = {}
    for t, h in H.items():
        J[t] = {'s': h['s'], 'm': [[l, *[[x[0], nm[x[1]], *x[2:]] if x else None for x in (h['g'].get((g, k)), h['y'].get((g, k)))]] for g, k, l in MOST],
                'c': {g: [[nm[p], *[num(x) for x in v]] for p, v in sorted(c.items(), key=lambda q: -q[1][key[g]])[:10]] for g, c in h['car'].items()}}
    json.dump(J, open(f'{OUT}/history.json', 'w'), separators=(',', ':'), ensure_ascii=False)
