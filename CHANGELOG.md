# Changelog

## 4.5.5

- The first artwork search uses the complete "Artist - Title".
- Search by album, by artist only, or with your own words at any point.
- Album search first identifies which album contains the song (Apple, then MusicBrainz).
- Any chosen image can be remembered for the artist; a remembered image is offered for later tracks and applied only when picked.

## 4.5.4 — Artwork search update

- Removed the previous album-art catalogue and image-search integrations that were returning service errors.
- Identify the matching track and album through Apple's public iTunes Search catalogue when available.
- Search DuckDuckGo Images first, then use Openverse and Wikimedia Commons to fill missing candidate slots.
- Request and display up to six distinct album-cover candidates in a 3×2 in-app grid.
- Broaden the album-cover query first; clearly labelled artist photos fill any remaining slots only after album sources have been tried.
- Keep artist-photo confirmation and per-artist cache; preserve source and licence metadata when provided.
- Handle unavailable providers independently so one upstream error does not stop the remaining searches.
