# Story

A click-through version of the Wrapped report: up to 16 full-screen cards with progress bars, in one offline HTML file.
Tap right for next, left for back; swipe, arrow keys, space (pause) and press-and-hold also work.

- `data.py` turns the report's inputs into one plain dict, `S`. Anything it cannot work out is `None`. All counts are
  one-on-one chats with saved contacts, like the report's; group chats appear only as a number on the total card.
- `cards_people.py` and `cards_habits.py` turn `S` into cards. `shell.py` is the player around them.

From code, right after `output_path = save_report(...)`, so the "Full report" button opens the file just written
(leave `report_href` out and there is no button):

    save_story(generate_story(report_kwargs, df=df, df_all=df_all, report_href=output_path.name), "story.html")

Without the pipeline, from the repo root (`output/` is ignored by git, so keep everything personal in there;
`messages.parquet` comes from a run without `--year`):

    WRAPPED_DUMP_INPUTS=output/inputs.pkl python main.py --year 2026     # saves the report's inputs once
    python -m story --fixture output/inputs.pkl --parquet output/data/messages.parquet --out output/story.html
    python -m story --data-json output/S.json --only total,guess --out output/test.html

To add a card: write `fn(S)` in a cards module and return `{'html', 'bg', 'ink', 'accent', 'duration', 'label'}`, or `None`
when its data is missing. Add it to that module's `CARDS` and its id to `CARD_ORDER` in `shell.py`. Scope the CSS under
`#c-<id>`, size everything in `cqw`/`cqh`, and key entrance animations on `.card.is-active`. `'hold': True` waits for a tap
on a `data-stop` control, `'bare': True` is for art that runs up behind the header. Open the page with `?static=1#<id>` to see a card's final state, and check 320x568 and 1440x900.
