# Sean Yim’s homepage

[Open the site editor in GitHub Codespaces](https://codespaces.new/Seanyim/seanyim.github.io) or [resume an existing Codespace](https://github.com/codespaces).

The first link creates a GitHub-hosted workspace. After setup, open the **Site editor** browser tab. If it doesn’t open, select **Site editor** from the Codespace’s **Ports** panel. Keep access set to **Private**. Reuse the same Codespace for drafts you want to keep.

1. Edit a profile, post, project, or tweet and save the draft. Under **Tweets**, use the public media URL field to attach media and add a comment if you want one.
2. Use the editor’s **Preview** links. Select **Include when publishing** on the entries you want to publish, then save them again.
3. Choose **Prepare GitHub changes**. Open **Source Control** in Codespaces to review and commit the prepared files. Publish your branch and open a pull request to merge them when ready.

The public site stays on GitHub Pages. The editor prepares files in the current workspace. It keeps drafts and unprepared uploads in the ignored `.editor-drafts/` directory.

Run `python build.py` with `requirements.txt` installed to regenerate static pages from the repository’s approved content.

## Share an X post from your phone

On iPhone, [set up Share to Homepage](https://seanyim.github.io/iphone-share.html) to publish directly from the iOS Share menu. The steps below also work from a browser.

Copy the link to a public post in X. Open [Share an X post](https://github.com/Seanyim/seanyim.github.io/actions/workflows/share-x-post.yml) in your phone’s browser while signed in to GitHub. Tap **Run workflow**, paste the link under **Public X post link**, and tap **Run workflow** again. For a repost, copy the original post’s link and tick the repost box. The optional comment is public.

The share appears as an embedded post on the homepage and in the Tweets archive once GitHub serves the updated feed. The workflow requires GitHub write access and uses the free public embeds.

## Embedded media

The editor supports public X posts, YouTube videos (including Shorts), Vimeo videos, Spotify media, and direct HTTPS links to supported images, audio, and video files.

In a blog post or project’s Markdown, paste each URL on its own line with a blank line above and below. Use regular Markdown link syntax for links you want to keep as text. Use Markdown image syntax if you want to supply alt text for an image.

## X sidebar sync

**Sync free Weir X embeds** checks the public timeline at 02:37, 10:37 and 18:37 UTC. Each check reads up to 18 posts and uses at most 21 credits. The recurring maximum is 1,953 credits in a 31-day month. It uses the scoped `WEIR_X_API_KEY` Actions secret and skips updates when the free balance or provider capacity is unavailable.

Run the workflow with **backfill** enabled to look for older public posts and reposts. Leave **preview** enabled to check the results without publishing. The backfill reserves enough free credits for the remaining scheduled reads that month. Verified posts and reposts keep their X activity dates, merge with the existing archive and preserve manual shares.
