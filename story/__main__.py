"""Render the story without running the whole pipeline.

    python -m story --data-json S.json --out story.html
    python -m story --fixture inputs.pkl [--parquet messages.parquet] --out story.html

--only total,guess renders just those cards. Skipped cards are listed on stderr.
"""
import argparse
import json
import pickle
import sys
from pathlib import Path


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m story", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--fixture", help="pickled kwargs of report.generate_report")
    src.add_argument("--data-json", help="story data (the S dict) as JSON")
    p.add_argument("--parquet", help="messages.parquet with every year, used with --fixture")
    p.add_argument("--report-href", help="link to the long scrolling report")
    p.add_argument("--only", help="comma separated card ids")
    p.add_argument("--out", required=True)
    a = p.parse_args(argv)

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from story.shell import render_story

    if a.data_json:
        S = json.loads(Path(a.data_json).read_text(encoding="utf-8"))
    else:
        import pandas as pd
        from story.data import build_story_data
        with open(a.fixture, "rb") as f:
            kw = pickle.load(f)
        df_all = pd.read_parquet(a.parquet) if a.parquet else None
        rows = kw.get("df_2025")
        if df_all is not None and rows is not None and len(rows):
            # The parquet may be newer than the pickle: stop both at the same message
            df_all = df_all[df_all["datetime"] <= rows["datetime"].max()]
        S = build_story_data(kw, df_all=df_all)

    only = [x.strip() for x in a.only.split(",") if x.strip()] if a.only else None
    html = render_story(S, report_href=a.report_href, only=only, debug=True)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    print(f"Wrote {out} ({len(html) // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
