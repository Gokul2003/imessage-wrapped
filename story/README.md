# Story

A click-through version of the Wrapped report: up to 17 full-screen cards with progress bars, in one offline HTML file.
Tap right for next, left for back; swipe, arrow keys, space (pause) and press-and-hold also work.

- `data.py` turns the report's inputs into one plain dict, `S`. Anything it cannot work out is `None`.
  - Totals, days, hours, words, emoji and phrases cover every message, one-on-one and group.
  - Everything about a person (ranking, share, months, streak, newcomer, replies) covers one-on-one chats only.
    A person's share is a share of `S['direct']['total']`.
  - `S['groups']` covers group chats only. `members` does not count you.
  - Emoji are ranked by the number of texts you sent that contain them.
- Faces: `S['photos']` holds a picture for the people who have one in Contacts, `S['initials']` the letters for
  everybody. In a card, write `avatar(S, name, "my-class")`, and for a group
  `avatar(S, g["name"], photo=g["photo"])`. The busiest day has its own `top_photo`, because it can be a group.
  `add_photos(report_kwargs, df_all)` gives the long report its faces.
- `cards_people.py` and `cards_habits.py` turn `S` into cards. `shell.py` is the player around them.

From code, right after `output_path = save_report(...)`, so the "Full report" button opens the file just written
(leave `report_href` out and there is no button). `df_all` holds the messages of every year:

    save_story(generate_story(report_kwargs, df_all=df_all, report_href=output_path.name), "story.html")

Without the pipeline, from the repo root (`output/` is ignored by git, so keep everything personal in there;
`messages.parquet` comes from a run without `--year`):

    WRAPPED_DUMP_INPUTS=output/inputs.pkl python main.py --year 2026     # saves the report's inputs once
    python -m story --fixture output/inputs.pkl --parquet output/data/messages.parquet --out output/story.html
    python -m story --data-json output/S.json --only total,guess --out output/test.html

`--no-photos`, or `generate_story(..., photos=False)`, leaves every picture out of the page. Without it, a story made from
an invented Mac still looks in the real Contacts: point `WRAPPED_ADDRESSBOOK` and `WRAPPED_DB` at the invented one.

To add a card: write `fn(S)` in a cards module and return `{'html', 'bg', 'ink', 'accent', 'duration', 'label'}`, or `None`
when its data is missing. Add it to that module's `CARDS` and its id to `CARD_ORDER` in `shell.py`. Scope the CSS under
`#c-<id>`, size everything in `cqw`/`cqh`, and key entrance animations on `.card.is-active`. `'hold': True` waits for a tap
on a `data-stop` control, `'bare': True` is for art that runs up behind the header. Open the page with `?static=1#<id>` to see a card's final state, and check 320x568 and 1440x900.
