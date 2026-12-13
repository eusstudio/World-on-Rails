# World on Rails: hands-off daily Shorts and twice-weekly long videos

Free tools only: GitHub Actions renders each Short in 4K from Wikimedia Commons footage
(Kokoro voice, original music) and posts it with YouTube's own API.

## What runs by itself
| When | What |
|---|---|
| Daily: render 20:00 UTC, goes public 22:00 UTC (5 PM New York, 2 PM Los Angeles) | Renders the next unposted folder in `episodes/` and uploads it scheduled for the slot: public, not made for kids, AI label on, custom thumbnail |
| Tuesday and Sunday: render 11:00 UTC, goes public 15:00 UTC (10 AM New York) | Renders the next unposted folder in `episodes-long/` (10 to 15 minute 4K video, 6 parallel parts) and uploads it the same way |
| After each post | Records the video in `state/posted.json` |

The schedule does nothing until the repository variable `POSTING_ENABLED` is `true`.
Each run keeps the rendered video for 7 days under Actions > the run > Artifacts.

## One-time setup (account owner only)
1. GitHub: create an empty private repository `world-on-rails`, then give the Claude GitHub app access to it
   (github.com/apps/claude > Configure > Repository access > add world-on-rails).
2. Google Cloud (console.cloud.google.com, signed in as the account that owns World on Rails):
   - Create a project, e.g. "World on Rails uploader".
   - APIs & Services > Library > "YouTube Data API v3" > Enable.
   - Google Auth Platform > Branding: app name "World on Rails uploader", your email as support and developer contact.
     Audience: External. Then press "Publish app" so it is "In production" (in "Testing" the sign-in expires after 7 days).
   - Clients > Create client > Web application. Authorised redirect URI:
     https://developers.google.com/oauthplayground . Copy the Client ID and Client secret.
3. Get the refresh token at https://developers.google.com/oauthplayground :
   - Gear icon > tick "Use your own OAuth credentials" > paste Client ID and secret.
   - In "Input your own scopes" paste:
     `https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly`
   - Authorize APIs > pick the World on Rails channel. Google warns the app isn't verified: Advanced > Go to (your app).
   - Exchange authorization code for tokens > copy the Refresh token.
4. GitHub repository > Settings > Secrets and variables > Actions > New repository secret, three times:
   `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN`. Never paste these anywhere else.
5. Test: Actions > Daily Short > Run workflow, mode `dry-run`, episode `ep001-shinkansen`.
   Green means the sign-in points at World on Rails and the 4K render works. Nothing is posted.
   Actions > Long videos > Run workflow, mode `publish`, episode `lf01-albula` renders and posts the Albula video.
6. Turn on: Settings > Secrets and variables > Actions > Variables > `POSTING_ENABLED` = `true`.

## Adding episodes
`episodes/<NNN-name>/` with `episode.json` (scenes), `media.txt` (Commons clips and photos), `title.txt`,
`description.txt` (sources and every credit), `tags.txt`, `thumbnail.png` (1080x1920). Folders post in name order.

## Limits
- Upload quota: about 100 units per upload, 10,000 a day by default. One a day is far inside it.
- A custom thumbnail needs the channel's phone verification (done in Studio).
- GitHub's scheduler can start a run up to an hour late at busy times.
- Private repo: 2,000 free Actions minutes a month; one 4K Short takes roughly 10 to 20, one long video roughly 300.
  A public repository gets unlimited free minutes; the YouTube keys stay hidden in Secrets either way.

## Look

`pipeline/look.py` is the house look for every video: each shot is measured, hazy or dark footage gets
its black and white points stretched and its midtones lifted, then a contrast and colour grade, a
clarity pass and sharpening. Photos get the same treatment.

## Home page and privacy policy

`site/` is a free static site (home, privacy policy, terms) for the Google sign-in's branding page.
It is live on GitHub Pages at https://eusnaur.github.io/world-on-rails/, served from the gh-pages branch of
the old repository eusnaur/world-on-rails, where posting started. It stays there because Google's branding
page points to it. Posting moved to eusstudio/World-on-Rails on 13 Dec 2026; the Website workflow here only
runs by hand.

## No double posts

Before picking an episode, both posting workflows run `tools/sync_posted.py`: any episode whose title is
already on the channel is marked as posted in `state/posted.json`, so a video is never uploaded twice.
