# Layout and libraries

The right side follows the order of `libraries`, followed by the upcoming calendar. This example assumes [Arr instances](configuration.md#arr-optional) named `radarr` and `sonarr`. Omit the `arr` fields if you do not use them.

```yaml
libraries:
  - plex: Movies                  # Plex library title or section key
    label: Movies                 # heading on the poster
    arr: radarr
  - plex: Shows
    label: Shows
    arr: sonarr
  - plex: Kids           # any movie or show library works
    label: Kids
    arr: sonarr
    hero: false                  # rows can stay out of the large spot
```

Choose one to five movie or show libraries. At least one must allow featured titles. With `display.library_totals` enabled, the lower left shows a total for each configured library, in order.

## Next week fills the free space

`display.next_week_rows: auto` (the default) gives the room of missing library rows to the "next week" cards:

| Library rows | Next week rows | Cards (at `next_week_cards: 4`) |
|---|---|---|
| 0–1 | 3 | up to 12 |
| 2 | 2 | up to 8 |
| 3 | 1 | up to 4 |
| 4–5 | 1 | up to 4, the poster grows taller |

Only rows with at least one selected card count. A library can disappear when its only title takes the featured spot, or remain visible through returning shows. Automatic capacity is `min(3, max(1, 4 − visible rows)) × next_week_cards`. See [selection](selection.md#rows) for the filling rules.

Set `next_week_rows` to 1, 2 or 3 for a fixed limit. With enough cards for multiple rows, each card is 170 px tall and the last row can be partly empty. A single row uses 140 px cards sharing the full width. With no calendar entries or `next_week: false`, the section disappears.

<table>
  <tr>
    <td width="50%"><img src="../.github/images/layout-two-libraries.png" alt="Demo poster with two library rows, movies and shows, followed by two rows of four next-week cards."></td>
    <td width="50%"><img src="../.github/images/layout-kids.png" alt="Demo poster with three library rows: movies, shows and kids' shows, followed by one row of next-week cards."></td>
  </tr>
  <tr>
    <td align="center"><sub>Movies and shows only: next week gets two rows</sub></td>
    <td align="center"><sub>Kids' shows instead of anime</sub></td>
  </tr>
</table>

Try any combination without a server:

```bash
marquee demo --libraries movies,shows --locale en --out two.png
marquee demo --libraries movies,shows,kids --out kids.png
```

## Size

The poster is 1600 px wide and at least 1000 px high. The English demo with three libraries is 1600 × 1010 px. Height depends on the content. Changing `display.posters_per_row` (3–8) adjusts the size of each card while the overall width stays fixed.
