"""Brings public/ea.json and the Washington list in public/index.html up to TeamCrafters' Madden 27 roster of 12/23/26.
CHANGES holds the traits that moved since the list in dev_traits.txt. Everyone that list was missing is Normal there.
free_agents.txt holds that roster's free agents rated 65 and up, since a fantasy draft can put them on a team.
Run after build_dev.py: python3 -I tools/update_traits.py"""
import json, re

CHANGES = """Jeffery Simmons/DT 4, Trent McDuffie/CB 4, Derrick Brown/DT 4, Kenneth Walker/HB 4, Will Anderson Jr/EDGE 4, Aaron Donald/DT 2, Darnell Wright/RT 3, Kolton Miller/LT 3, Chris Olave/WR 3, Kyle Hamilton/FS 4, Sam Cosmi/RG 3, Kevin Dotson/RG 3, Zay Flowers/WR 3, Demario Davis/MIKE 3, Isaiah Likely/TE 3, Budda Baker/SS 3, Isaiah Rodgers/CB 2, Terry McLaurin/WR 3, Trevor Lawrence/QB 3, Drake Maye/QB 3, Harrison Smith/FS 3, Ryan Neuzil/C 2, Courtland Sutton/WR 2, Mark Andrews/TE 2, DK Metcalf/WR 2, Jalen Hurts/QB 3, Rico Dowdle/HB 2, L'Jarius Sneed/CB 2, Rueben Bain Jr/EDGE 2, Jake Ferguson/TE 2, Justin Herbert/QB 2, Za'Darius Smith/EDGE 2, Terrion Arnold/CB 2, Baker Mayfield/QB 2, Kenny Clark/DT 2"""
SPOT = {'RE': 'REDGE', 'LE': 'LEDGE', 'ROLB': 'WILL', 'LOLB': 'SAM', 'MLB': 'MIKE'}

rows = [r for r in json.load(open('public/ea.json', encoding='utf8')) if r[5]]
for c in CHANGES.split(', '):
    who, v = c.rsplit(' ', 1)
    name, pos = who.split('/')
    hit = [r for r in rows if r[0].replace('.', '') == name.replace('.', '') and pos in r[1]]
    assert len(hit) == 1, (c, hit)
    hit[0][6] = int(v)
for r in rows: r[6] = r[6] or 1
team = {(r[0], r[1]): r[6] for r in rows if r[5] == 'WAS'}
for line in open('tools/free_agents.txt', encoding='utf8'):
    pos, rest = line.strip().split(' ', 1)
    for part in rest.split(' | '):
        ovr, l = part.split(': ', 1)
        for x in l.split(', '):
            name, num, dev = re.fullmatch(r'(.+) (\d+)(?:\*(\d))?', x).groups()
            rows.append([name, SPOT.get(pos, pos), int(num), int(ovr), '', '', int(dev or 1)])
json.dump(rows, open('public/ea.json', 'w', encoding='utf8'), ensure_ascii=False, separators=(',', ':'))

page = open('public/index.html', encoding='utf8').read()
a = page.index('const EA={WAS:`') + len('const EA={WAS:`')
b = page.index('`', a)
out = []
for l in page[a:b].split('\n'):
    f = l.split('|')
    f[7] = str(team.get((f[0], f[1]), f[7] or 1))
    out.append('|'.join(f))
open('public/index.html', 'w', encoding='utf8').write(page[:a] + '\n'.join(out) + page[b:])
print(len(rows), 'players')
