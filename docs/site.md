# Landing page

Visit [marquee.nichtlegacy.com](https://marquee.nichtlegacy.com/) or open [site/index.html](../site/index.html) in a browser from a local checkout. The page works from disk and under a project subpath. The Discord conversation is a simulation. The poster opens at full size. The Plex links are visual examples only. Changing the language or third library uses local images and never contacts a server.

## Refresh the artwork

Install the [development dependencies and Chromium](../README.md#development) and put the WebP encoder `cwebp` on your PATH. From the repository root, run `python scripts/demo_art.py` in the project environment. This regenerates the four example PNGs in `.github/images/` and six WebP files in `site/assets/` from the fictional demo week. The script then captures the English Discord message from the local page at twice its display resolution for the [README preview](../.github/images/discord.png). Rerun it after changing the message layout. Keep live library captures out of both locations.

After changing the fixtures, try English and German with each third-library option. The Discord preview, full-size view and detail viewer should all show the same poster. Check the calendar crop with two and three rows. Try the radio controls with arrow keys, the full-size view with Escape and all three install tabs on a narrow screen. When editing the highlighted shell snippets, verify the copied text in Bash.

## GitHub Pages

After the public repository, Unraid template and image are available, verify the links and install commands. Choose **GitHub Actions** as the Pages source in the repository settings. Run **Landing page** manually from the Actions tab on main. The workflow uploads only `site/` and reports the deployment URL. Normal pushes do not publish the page.

Geist and Geist Mono come from [Vercel](https://github.com/vercel/geist-font). The Discord preview uses [Noto Sans](https://github.com/notofonts/latin-greek-cyrillic). Keep the [font license and copyright notices](../site/fonts/OFL.txt) with the fonts.
