"""Builds public/draft.json: when and where every player on EA's Madden 27 list was drafted.
Data: nflverse players.csv and draft_picks.csv (CC BY 4.0).
Usage: python3 -I tools/build_draft.py <folder with both files> public/ea.json public/draft.json
Out: {"name|group": [year, round, pick in the round, pick overall, team]}, or [year] for an undrafted player."""
import json, re, sys
import pandas as pd

SRC, EA, OUT = sys.argv[1:4]
CODE = {'KAN': 'KC', 'NOR': 'NO', 'SFO': 'SF', 'NWE': 'NE', 'TAM': 'TB', 'GNB': 'GB', 'OAK': 'LV', 'RAI': 'LV', 'LVR': 'LV', 'SDG': 'LAC', 'SD': 'LAC', 'STL': 'LAR', 'RAM': 'LAR', 'LA': 'LAR', 'PHO': 'ARI', 'ARZ': 'ARI', 'BLT': 'BAL', 'CLV': 'CLE', 'HST': 'HOU'}
bare = lambda x: re.sub(r'[^\w]|[\d_]', '', re.sub(r'\s+(jr\.?|sr\.?|i{2,3}|iv|v)$', '', str(x).lower().strip()))
group = lambda p: 'q' if p == 'QB' else 'r' if p in ('HB', 'FB', 'RB') else 'w' if p == 'WR' else 't' if p == 'TE' else 'k' if p in ('K', 'P') else 'o' if p in ('LT', 'LG', 'C', 'RG', 'RT', 'OL', 'T', 'G', 'OT', 'OG', 'LS') else 'd'

picks = pd.read_csv(f'{SRC}/draft_picks.csv')
first = picks.groupby(['season', 'round']).pick.min().to_dict()
where = {(int(r.season), int(r.pick)): (int(r.round), int(r.pick) - int(first[r.season, r.round]) + 1, CODE.get(r.team, r.team)) for r in picks.itertuples()}
men = pd.read_csv(f'{SRC}/players.csv', low_memory=False)
men = men[men.last_season >= 2025]
by = {}
for r in men.itertuples():
    for nm in {bare(r.display_name), bare(f'{r.common_first_name} {r.last_name}'), bare(f'{r.football_name} {r.last_name}')}:
        by.setdefault(nm, {})[r.gsis_id] = r
out, lost, twice = {}, [], []
for name, pos, num, ovr, por, team in json.load(open(EA)):
    l = list(by.get(bare(name), {}).values())
    if len(l) > 1: l = [r for r in l if group(r.position) == group(pos)] or l
    if len(l) > 1: l = [r for r in l if CODE.get(r.latest_team, r.latest_team) == team] or l
    if len(l) != 1:
        (twice if l else lost).append(name); continue
    r = l[0]; k = bare(name) + '|' + ('o' if pos == 'LS' else group(pos))
    if pd.notna(r.draft_year) and pd.notna(r.draft_pick):
        w = where.get((int(r.draft_year), int(r.draft_pick)))
        if w: v = [int(r.draft_year), w[0], w[1], int(r.draft_pick), w[2]]
        else: lost.append(name); continue
    elif pd.notna(r.rookie_season): v = [int(r.rookie_season)]
    else: continue
    if k in out and out[k] != v: out[k] = None  # two players share a name and a position group
    else: out[k] = v
out = {k: v for k, v in sorted(out.items()) if v}
json.dump(out, open(OUT, 'w'), separators=(',', ':'), ensure_ascii=False)
print(len(out), 'players;', len(lost), 'not found;', twice, lost[:25])
