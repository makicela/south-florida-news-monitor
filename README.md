# South Florida Monitor | GitHub Pages edition

An internet-hosted newsroom watchdesk for 14 sources across websites, Facebook,
Instagram, YouTube and TikTok. All dates and times display in Eastern time.
This repository is a deployment package, not an already-published website.

## Deploy using GitHub's website (no Python install required)

1. Extract the ZIP. Create a repository at https://github.com/new named
   `south-florida-monitor`. Use an organization-approved repository and hosting
   policy. Choose `main` as the default branch. GitHub Pages visibility and
   repository visibility are separate: a private repository does not by itself
   guarantee a private website. Do not publish internal or restricted data.
2. In the repository, choose Add file > Upload files. Upload the extracted
   files and directories into the repository ROOT (not inside another folder).
   Ensure `collect.py`, `sources.json`, `site/index.html`, `README.md`, and
   `.github/workflows/monitor.yml` are present. If the upload skips the hidden
   `.github` folder, use Add file > Create new file, enter the exact filename
   `.github/workflows/monitor.yml`, and paste the supplied workflow file contents.
   Commit all files to `main`. The bundled `site/data.json` is an empty seed,
   optional to upload because the collector generates a new copy.
3. Go to Settings > Pages. Under Build and deployment, select **GitHub Actions**
   as Source. If your organization disables Pages or Actions, ask its admin.
   Do not select Deploy from a branch for automatic collection.
4. Go to Actions > Collect and publish newsroom monitor > Run workflow. Select
   main. Wait for both build and deploy jobs to succeed. An initial failure
   before Pages was enabled can be rerun. The workflow is already included;
   don't add a second Pages workflow.
5. Visit the published URL from Settings > Pages, or the deploy job's environment
   link. Typically https://YOUR-USERNAME.github.io/south-florida-monitor/.
   That is an example pattern; GitHub will provide the actual URL.

## Updates

The workflow checks available feeds every 15 minutes by default, at minutes
7, 22, 37 and 52 past the hour (UTC). It also runs on push to main and by manual
Run workflow. Your computer does not need to be on.

To change the actual collector cadence, edit the single `cron` value in
`.github/workflows/monitor.yml` (commit to main):

| Schedule | cron value |
| --- | --- |
| 15 minutes | `7,22,37,52 * * * *` |
| 30 minutes | `7,37 * * * *` |
| 1 hour | `7 * * * *` |
| 6 hours | `7 */6 * * *` |
| 12 hours | `7 */12 * * *` |
| 24 hours | `7 0 * * *` |

The dashboard has independent time-window filters and reload choices with the
same six intervals. Reload feed fetches the most recently deployed JSON; it
cannot trigger a server-side scan. For a new scan, use Run workflow in GitHub.
GitHub can delay or drop scheduled runs, and inactive public repositories can
have scheduled workflows disabled after 60 days. Private repositories may
consume Actions minutes. Check Actions logs/quotas, latest scan time and source
health. Do not rely on this tool as the sole breaking-news alert source.

## Source coverage and feed configuration

All 14 requested sources are listed. The collector tries configured publisher
RSS/Atom candidates, publisher-advertised feeds and five preconfigured YouTube
channel upload feeds. The inherited URLs and channel IDs have not been live
reverified for this package; check the original account links and source health.
YouTube upload feeds do not include all community posts. Website RSS may cover
only a subset of stories or include nonlocal material. A failed feed never means
no new posts. Sources with no machine-readable feed are marked Needs feed.

Facebook, Instagram and TikTok profiles do not provide unrestricted public
account feeds. To automatically collect them, obtain approved account-specific
RSS/Atom feeds from an authorized provider, permitted for redistribution at the
site's visibility. Account/profile links in the dashboard are for manual review
and do not collect posts. No social data vendor or API is included.

To configure a provider feed (or override a website/YouTube feed), go to
Settings > Secrets and variables > Actions > New repository secret. Name it
`SOCIAL_FEEDS_JSON` and paste a JSON mapping using the exact source name and
platform. Example structure (replace the placeholders, don't use them as-is):

```json
{
  "Only in Dade": {
    "Instagram": "https://provider.example/authorized-account-feed.xml"
  },
  "WSVN": {
    "YouTube": "https://www.youtube.com/feeds/videos.xml?channel_id=REPLACE_WITH_VERIFIED_ID"
  }
}
```

Only HTTPS RSS/Atom URLs are accepted for overrides. No credentials should be
committed to the repo or inserted in the HTML. The secret is passed only to the
collector; feed URL overrides are not exported. Use providers whose returned
item URLs are public, original post permalinks without authentication parameters;
check title, timestamps and URL mapping before publication. The collector rejects
obvious authentication query keys and strips exception details, but it cannot
validate that a provider's content or all returned links are safe to publish.
Never put confidential, licensed-for-internal-use-only or personal data in this
public dashboard. Use an approved authenticated hosting alternative for that.

## What appears on the page

Original publication time (when supplied), source, platform, headline or caption,
short social excerpt when supplied, original link, status of each source/platform
pair and CSV export. Undated items are only shown under All collected. Same URL
within one source/platform is deduplicated. The rolling archive retains up to
4,000 posts from the last seven days via Actions cache; older caches may be
expired or evicted, so this is not a permanent archive. An initial empty feed is
not demonstration data. No API credentials or actual posts are bundled.

Only `site/` is deployed. The Python script runs in GitHub Actions and builds
`site/data.json`. The page loads it through a relative URL, so project subpaths
work. There is no local server or browser-to-social-platform scraping.

## Troubleshooting

- First scan pending: run the workflow and check both jobs succeeded.
- Unable to load published data: ensure the Pages source is GitHub Actions and
  the latest deployment includes site/data.json.
- Needs feed or Unavailable: verify the feed URL, account ownership, permissions
  and provider access. A profile URL is not a feed.
- Data stale: check Actions schedules, quotas, runner delays and workflow state.
- If a public URL is not permitted by your employer, do not deploy this package
  publicly; obtain approval for an authenticated internal site.

Official setup: https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages
