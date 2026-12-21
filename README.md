# Sean Yim’s homepage

[Open the site editor in GitHub Codespaces](https://codespaces.new/Seanyim/seanyim.github.io) or [resume an existing Codespace](https://github.com/codespaces).

The first link creates a GitHub-hosted workspace. After setup, open the **Site editor** browser tab. If it doesn’t open, select **Site editor** from the Codespace’s **Ports** panel. Keep access set to **Private**. Reuse the same Codespace for drafts you want to keep.

1. Edit a profile, post, project, or tweet and save the draft. Under **Tweets**, use the public media URL field to attach media and add a comment if you want one.
2. Use the editor’s **Preview** links. Select **Include when publishing** on the entries you want to publish, then save them again.
3. Choose **Prepare GitHub changes**. Open **Source Control** in Codespaces to review and commit the prepared files. Publish your branch and open a pull request to merge them when ready.

The public site stays on GitHub Pages. The editor prepares files in the current workspace. It keeps drafts and unprepared uploads in the ignored `.editor-drafts/` directory.

Run `python build.py` with `requirements.txt` installed to regenerate static pages from the repository’s approved content.

## Share an X post from your phone

Copy the link to a public post in X. Open [Share an X post](https://github.com/Seanyim/seanyim.github.io/actions/workflows/share-x-post.yml) in your phone’s browser while signed in to GitHub. Tap **Run workflow**, paste the link under **Public X post link**, and tap **Run workflow** again. For a repost, copy the original post’s link and tick the repost box. The optional comment is public.

The share appears as an embedded post on the homepage and in the Tweets archive once GitHub serves the updated feed. The workflow requires GitHub write access and uses the free public embeds.

## Embedded media

The editor supports public X posts, YouTube videos (including Shorts), Vimeo videos, Spotify media, and direct HTTPS links to supported images, audio, and video files.

In a blog post or project’s Markdown, paste each URL on its own line with a blank line above and below. Use regular Markdown link syntax for links you want to keep as text. Use Markdown image syntax if you want to supply alt text for an image.

## X sidebar sync

The **Sync public X feed** workflow reads @SeanYahn_X once daily. To activate it, create or select an app in the X Developer Console with API access, then add the app-only bearer token as the repository Actions secret `X_BEARER_TOKEN`. Only add the secret if you approve X API usage for the daily sync.

The workflow caches public post IDs and dates, including repost links, in `data/x-feed.json`. The live sidebar reads that file. It uses the existing curated posts while the cache is empty. Use **Actions → Sync public X feed → Run workflow** for the first refresh.
