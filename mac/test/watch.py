"""python3 watch.py OUT COMMAND...: runs the app and notes the most memory it and its WebKit processes held at one moment.
launchd owns those processes, so they are found by being new: any WebKit process that was not there before."""
import subprocess, sys, time
def ps(): return {int(a): (int(b), c) for a, b, c in (l.split(None, 2) for l in subprocess.run(['ps', '-axo', 'pid=,rss=,comm='], capture_output=True, text=True).stdout.splitlines() if len(l.split(None, 2)) == 3)}
before = set(ps()); app = subprocess.Popen(sys.argv[2:]); peak, looks = {}, 0
while app.poll() is None:
    for p, (rss, name) in ps().items():
        if p == app.pid or ('com.apple.WebKit' in name and p not in before):
            kind = 'app' if p == app.pid else name.split('.')[-1].strip(')'); peak[kind] = max(peak.get(kind, 0), rss)
    looks += 1; time.sleep(.2)
open(sys.argv[1], 'w').write(f'looked {looks} times: peak memory ' + ', '.join(f'{k} {v >> 10} MB' for k, v in sorted(peak.items())) + '\n')
sys.exit(app.returncode if app.returncode >= 0 else 1)
