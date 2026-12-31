# Mineral Watch

A phone page that tracks 12 critical minerals. Education only. Not advice to buy or sell.

About once an hour, GitHub runs `tools/hourly.py`. It reads public price pages and news feeds, saves the results in `data/`, and puts the page online again. If a page fails or a price jumps more than 25%, the old figure and its date stay.

- `tools/sync.py` copies in the written parts (brief, compared stories, dates).
- `tools/make_profile.py` makes the iPhone install file.
- To pause the updates, open the Actions tab, pick "Hourly refresh" and choose "Disable workflow".

Flags: flag-icons (MIT). Logos belong to their owners. Map: Natural Earth.
