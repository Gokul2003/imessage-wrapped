"""Run the project's own pipeline natively and save what the browser run is compared with.

    python test/native_run.py CODE_DIR DB ADDRESSBOOK OUT_DIR YEAR|all [NOW] [TIMEZONE]
"""
import json, os, resource, sys, time
code, db, book, out, year = sys.argv[1:6]
now = sys.argv[6] if len(sys.argv) > 6 else None
zone = sys.argv[7] if len(sys.argv) > 7 else None
os.environ.update(WRAPPED_DB=db, WRAPPED_ADDRESSBOOK=book, WRAPPED_OUTPUT_DIR=out,
                  WRAPPED_CONTACT_OVERRIDES='/nonexistent.json')
if now: os.environ['WRAPPED_NOW'] = now
if zone: os.environ['WRAPPED_TIMEZONE'] = zone
sys.path.insert(0, code)
t0 = time.time()
import main
from analysis.report_inputs import build_report_inputs
from story.data import build_story_data
from story.shell import render_story
t1 = time.time()
df_all, log = main.load_messages()
t2 = time.time()
yr = None if year == 'all' else int(year)
kw = build_report_inputs(df_all, log, yr)
t3 = time.time()
S = build_story_data(kw, df=None if yr is None else df_all[df_all['year'] == yr], df_all=df_all)
html = render_story(S)
t4 = time.time()
json.dump({'S': S, 'stats': kw['stats'],
           'phrases': kw['phrases_df'].to_dict('records'),
           'emojis': kw['emojis_df'].to_dict('records'),
           'top_contacts': [[str(v) for v in r] for r in kw['top_contacts'].itertuples(index=False)],
           'reasons': {f'{r}/{"group" if g else "direct"}': int(n) for (r, g), n in log.groupby(['reason', 'is_group']).size().items()}},
          open(os.path.join(out, f'native_{year}.json'), 'w'), default=str)
open(os.path.join(out, f'native_{year}.html'), 'w').write(html)
print('TIMES import %.1f load %.1f inputs %.1f story %.1f' % (t1-t0, t2-t1, t3-t2, t4-t3), 'peak MB', resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 2**20)
