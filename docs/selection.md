# Selection and scoring

The poster has three independent selections. A featured title competes across libraries, each library fills its own row, and a separate calendar ranks upcoming releases. The implementation is in [collect.py](../src/marquee/collect.py), [rank.py](../src/marquee/rank.py) and [the renderer](../src/marquee/render/__init__.py).

## Which week counts?

An ISO week starts at local midnight on Monday and ends at the next Monday midnight in `timezone`. Plex receives those boundaries as Unix seconds. The choice of *live* week shifts by `schedule.rollover_hour`. With the default of 3, Monday at 02:00 still updates the previous week. A movie added at 01:00 belongs to the new week and can appear on the first cycle at or after 03:00.

The reference date for age calculations is the local date of the earlier of the evaluation time and the window end. A historical render uses current source metadata and current rotation history. It cannot reproduce a past snapshot exactly.

## What counts as new?

- **Movies** enter through their Plex `addedAt` timestamp.
- **Shows** enter through episodes added during the window, grouped by parent show. The parent’s `addedAt` determines whether the show itself is new. A newly added series can include old episodes.
- **Returning shows** need at least one episode with a known air date no more than `episode_max_age_days` before the reference date. This is a rolling cutoff. A Monday addition can age out later in the week. Matching upgraded episodes are removed before counting.

The `+N` figure counts new titles after detected upgrades are excluded, before rating filters, row limits and featured-title selection. A new show counts once regardless of episode count. Returning shows can fill a row without increasing `+N`. The library total comes directly from Plex.

## Upgrades

With `filters.hide_upgrades: true`, map each movie library to Radarr and each show library to Sonarr. For newly added titles, a previous import before the week began marks a re-import. Radarr matches by TMDb ID and Sonarr by TVDB ID. For returning shows, Sonarr history identifies season and episode pairs replaced for reason `Upgrade` during the window.

Detected upgrades are excluded even when filling a short row. Missing IDs, missing history or a failed lookup can let a replacement through. See [history requests](api.md#radarr-and-sonarr).

## Quality and eligibility

Use the IMDb audience rating supplied by Plex when present. Otherwise, compute a weighted TMDb average with 30 prior votes at 6.5. Missing votes or average default to zero.

```text
quality = (votes × average + 30 × 6.5) / (votes + 30)
```

Round quality to two decimals before filtering and scoring. Eight votes at 9.6 give 7.15. Three thousand votes at 8.2 give 8.18. With no votes the fallback is 6.5.

Strict eligibility requires a Plex thumbnail or TMDb ID, no detected upgrade, quality at least `min_rating` and enough **TMDb** votes even when IMDb supplies quality. The defaults are 6.0 and 50 votes for movies or 10 for shows.

## Rows

```text
row score = quality² / 10 × freshness × log10(popularity + 10)
```

Popularity comes from TMDb and defaults to zero. A release age of at most 183 days gives freshness 1.0, up to 730 days gives 0.85, and older or undated titles get 0.7. For rows only, a show with a latest air date within 30 days gets 1.0 regardless of its original release.

A recent movie with quality 8.0 and popularity 90 scores `8² / 10 × 1 × log10(100) = 12.8`. An older release with factor 0.7 scores 8.96. Row scores are rounded to three decimals. Equal scores retain collection order.

Each row excludes the featured title by Plex rating key. Eligible new titles take the first slots in descending score order. With `fill_rows: false`, selection stops here. Otherwise each pass appends the highest-scoring remaining matches until the row is full.

| Pass | Additional candidates |
|---|---|
| 1 | New titles meeting the rating threshold with at least 10 votes |
| 2 | New titles meeting the rating threshold regardless of votes |
| 3 | New titles within 0.5 points below the threshold or better |
| 4 | Returning shows meeting the original rating threshold if `fill_with_new_episodes` is enabled |
| 5 | Any remaining new titles |

Earlier passes keep their positions. All passes require a thumbnail or TMDb ID. To enforce strict minimums, disable row filling.

## The large spot

A featured title must be new, strictly eligible, have a TMDb ID and belong to a library with `hero: true`. The baseline is the median quality of **all new, non-upgrade titles in that library this week**, including titles that miss the eligibility thresholds.

```text
adjusted quality = quality − library median + 7
hero score = adjusted quality² / 10 × release freshness × log10(popularity + 10) × request bonus
```

Release freshness ignores the 30-day airing exception. With `hero.seerr_bonus` enabled, one distinct requester gives a factor of 1.25, two or more give 1.40, and no requests give 1.0. The bonus affects only this selection.

For quality 8.0, median 7.5, freshness 1 and popularity 90, the score is 11.25 before requests and 15.75 with two requesters. Selection compares unrounded scores. Logs show two decimal places at most.

The best candidate from each library competes. Exact ties favor the first collected title within a library and then the first configured library. If the last `hero.max_same_library_in_row` recorded winners came from the same library, it sits out unless it is the only contender. Zero disables rotation. State keeps up to 12 winners. Weeks without a featured title add no entry. If no candidate qualifies, rows can still appear.

## Artwork of the large spot

The renderer prefers a text-free TMDb backdrop, then configured languages, then TMDb’s main backdrop if no candidates are listed. If artwork is unavailable it tries Plex background art and finally a blurred poster. Title logos must match `tmdb.image_languages`. Without a logo the text shrinks from 64 to 38 px to fit two lines before truncation.

See [poster sources](configuration.md#posters) for the row fallback order. The displayed rating marks use Plex metadata. The calculated quality is for ranking.

## Next week

With `display.next_week` enabled, each linked Arr instance contributes its monitored calendar for the following week. Entries are keyed by media type and TMDb ID. Entries without an ID are skipped.

- **Sonarr** groups episodes by series and sorts them by season and episode. The first episode supplies the displayed date. Episode 1 marks a premiere. Other episodes can mark a season or series finale. The last matching event in that order wins.
- **Radarr** requires a digital release within the following week, no existing file and a cinema date. The digital date may be at most 365 days after the cinema date.

```text
calendar score = log10(popularity + 10) × (0.6 + min(TMDb average, 9) / 20)
                 + event bonus − long-running penalty
```

| Event | Bonus |
|---|---:|
| Series premiere | 1.6 |
| Series finale | 1.4 |
| Season premiere or finale | 1.2 |
| Other | 0 |

The penalty is 0.6 for shows starting at season 10 or later. A season 12 finale with popularity 90 and average 8 scores `2 × (0.6 + 8 / 20) + 1.2 − 0.6 = 2.6`.

The highest scores fill the [available slots](layout.md#next-week-fills-the-free-space). Only then are those cards sorted by release time. Calendar entries alone cannot start a Discord post.
