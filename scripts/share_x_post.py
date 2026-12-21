"""Add a selected public X post to the homepage feed without calling the X API."""
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from media import x_post_url


def share_post(data_dir, url, note, repost, now):
    post_url = x_post_url(url)
    if not post_url:
        raise ValueError("Paste the full link to a public X post, including /status/ and its number.")
    if len(note) > 280:
        raise ValueError("Keep the optional comment to 280 characters or fewer.")

    feed_path = data_dir / "shared-x-posts.json"
    shared = json.loads(feed_path.read_text(encoding="utf-8"))
    tweets = json.loads((data_dir / "tweets.json").read_text(encoding="utf-8"))
    post_id = post_url.rsplit("/", 1)[1]
    existing_urls = [item["url"] for item in shared]
    existing_urls += [item.get("media_url") or item.get("x_post_url") for item in tweets
                      if item.get("status") != "draft"]
    if any(x_post_url(link).rsplit("/", 1)[-1] == post_id for link in existing_urls):
        return False

    shared.insert(0, {
        "url": post_url,
        "date": now.isoformat(timespec="minutes"),
        "note": note,
        "repost": repost,
    })
    feed_path.write_text(json.dumps(shared, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return True


def main():
    try:
        added = share_post(
            ROOT / "data",
            os.environ.get("POST_URL", ""),
            os.environ.get("POST_NOTE", "").strip(),
            os.environ.get("POST_REPOST") == "true",
            datetime.now(timezone.utc),
        )
    except ValueError as error:
        sys.exit(str(error))
    print("Added a public X embed." if added else "This X post is already shared.")


if __name__ == "__main__":
    main()
