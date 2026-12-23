"""python3 same.py NATIVE.json APP.json LABEL: is every number the same? Two settings the engine does not hand out are left aside,
and pictures are only counted: other programs shrink them, and without Pillow the native run has none."""
import json, sys
a, b = (json.load(open(f)) for f in sys.argv[1:3]); diff, n, pictures = [], 0, 0
def walk(x, y, at):
    global n, pictures
    if isinstance(x, dict) and isinstance(y, dict):
        for k in x.keys() | y.keys(): walk(x.get(k, '(absent)'), y.get(k, '(absent)'), f'{at}/{k}')
    elif isinstance(x, list) and isinstance(y, list) and len(x) == len(y):
        for i, (p, q) in enumerate(zip(x, y)): walk(p, q, f'{at}/{i}')
    else:
        if any(isinstance(v, str) and v.startswith('data:image') for v in (x, y)): pictures += 1; return
        n += 1
        if x != y and str(x) != str(y): diff.append(at)
for part in ('S', 'stats', 'reasons'):
    x = {k: v for k, v in a[part].items() if (part, k) not in {('stats', 'deep_dive_year'), ('stats', 'insight_window')}}
    walk(x, b[part], part)
print(('WRONG  ' if diff else 'ok     ') + f'{sys.argv[3]}: {n} values, {len(diff)} not the same as outside the app; {pictures} pictures not compared', *diff[:8])
sys.exit(bool(diff))
