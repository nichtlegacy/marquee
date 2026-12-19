# Localization

The built-in locales are English (`en`) and German (`de`). The shipped configuration defaults to German. The standalone demo defaults to English.

```yaml
locale: en
```

The locale sets the poster and card wording, date and number formats, `tmdb.language`, `tmdb.image_languages` and the default `discord.headline`. Explicit settings override those defaults. Discord formats relative timestamps in the reader’s client.

Library labels come from your YAML. Plex supplies the main titles and existing descriptions. TMDb can localize genres, missing descriptions and calendar titles. Changing the locale does not translate existing Plex text.

Preview a locale without connecting to a server.

```bash
marquee demo --locale en --out demo-en.png
```

## Locale files

Locales are YAML files in [`src/marquee/locales/`](../src/marquee/locales). [`en.yml`](../src/marquee/locales/en.yml) is the reference: it defines every key, and any key another locale leaves out falls back to English. A partial translation therefore still renders.

| Key | Used for |
|---|---|
| `name` | Display name of the language |
| `tmdb_language` | Default for `tmdb.language` |
| `number.decimal`, `number.thousands` | `8,2` / `8.2`, `6.306` / `6,306` |
| `percent` | `87 %` / `87%` |
| `weekdays`, `months`, `months_short` | Monday first, January first |
| `formats.card_date` | Date on the "next week" cards |
| `formats.as_of` | Time in the corner |
| `formats.span_same_month`, `formats.span` | The week, `December 7–13` / `December 28 – January 3` |
| `text.*` | Phrases with `{placeholders}` filled in by marquee |
| `text.episodes.one` / `.other` | Plural forms |

Date formats can use `{weekday}`, `{day}`, `{month}`, `{month_name}`, `{month_short}`, `{year}`, `{hour}`, `{minute}` and Python format specs such as `{hour:02d}`. The span formats get the same fields with a `start_` and `end_` prefix.

Plurals know two forms, `one` (exactly 1) and `other`. That covers German, English and most western languages. Languages with more forms would need a small extension of `Locale.plural`.

## Adding a language

Create a UTF-8 YAML file in a directory mounted into the container. Start with a copy of [en.yml](../src/marquee/locales/en.yml), translate the values and preserve all placeholders. Use the filename stem as your locale code. For example, for a file named `fr.yml` use the following configuration.

```yaml
locale: fr
locale_dir: /config/locales
```

You can also override selected keys in a built-in locale. For example, save this as `/config/locales/en.yml` and set `locale: en` with the same `locale_dir`.

```yaml
text:
  headline: "New on {brand} · Week {week}"
  next_week: "Coming up"
```

Try `marquee demo --locale en --locale-dir /config/locales --out /data/example.png` for the poster. Use [render with message output](api.md#preview-a-discord-payload) to inspect the headline. Locale files are cached in memory. Restart the service after editing them. The file contents do not enter the [change fingerprint](architecture.md#change-detection).

To contribute a built-in language, add `src/marquee/locales/<code>.yml` in a pull request. The test suite checks that every built-in locale defines exactly the keys of `en.yml`, that it has 7 weekdays and 12 months, and CI renders a demo poster for every locale it finds.
