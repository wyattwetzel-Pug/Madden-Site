"""Adds each player's development trait to public/ea.json as a seventh value, its place in the page's DEV list.
Traits are from Madden School's Madden 27 player list. The file names everyone above Normal, and
under 0 the players that list doesn't have, who show no trait. Everybody else on it is Normal.
Run: python3 -I tools/build_dev.py tools/dev_traits.txt public/ea.json"""
import json, re, sys, unicodedata

def bare(x):
    x = re.sub(r'\s+(jr\.?|sr\.?|i{2,3}|iv|v)$', '', x.strip(), flags=re.I)
    return re.sub('[^a-z]', '', unicodedata.normalize('NFD', x).lower())

def group(p):
    for g, l in {'q': 'QB', 'r': 'HB FB', 'w': 'WR', 't': 'TE', 'k': 'K P', 'o': 'LT LG C RG RT LS'}.items():
        if p in l.split(): return g
    return 'd'

side = lambda p: 'back' if p in ('CB', 'FS', 'SS') else 'middle' if p == 'DT' else 'front'  # tells apart two defenders with the same name
traits, count = {}, 0
for line in open(sys.argv[1], encoding='utf8'):
    v, l = line.strip().split(':', 1)
    for x in l.split(','):
        name, pos = x.rsplit('/', 1)
        k = bare(name), group(pos)
        assert all(side(p) != side(pos) for p, _ in traits.get(k, [])), x
        traits.setdefault(k, []).append((pos, int(v))); count += 1
rows = json.load(open(sys.argv[2], encoding='utf8'))
same, used = {}, set()
for r in rows: same.setdefault((bare(r[0]), group(r[1])), []).append(r)
for k, l in same.items():
    for r in l:
        t = traits.get(k, [])
        hit = t if len(t) == 1 and len(l) == 1 else [x for x in t if side(x[0]) == side(r[1])]
        if len(l) > 1 and sum(side(x[1]) == side(r[1]) for x in l) > 1: hit = []; print('two of', r[0], r[1])
        r[6:] = [hit[0][1] if hit else 1]
        if hit: used.add((k, hit[0][0]))
json.dump(rows, open(sys.argv[2], 'w', encoding='utf8'), ensure_ascii=False, separators=(',', ':'))
print(count, 'traits, not on the EA list:', *[k[0] for k, l in traits.items() for p, _ in l if (k, p) not in used])
