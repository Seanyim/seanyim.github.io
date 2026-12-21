"""Cache public X post identifiers for the homepage."""
import json
import os
import re
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

HANDLE = "SeanYahn_X"
OUTPUT = Path(__file__).resolve().parents[1] / "data" / "x-feed.json"
ID = re.compile(r"^[0-9]{1,22}$")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def read_x(path, token, params):
    url = f"https://api.x.com{path}?{urlencode(params)}"
    request = Request(url, headers={"Authorization": f"Bearer {token}", "Accept": "application/json"})
    with build_opener(NoRedirect()).open(request, timeout=20) as response:
        return json.load(response)


def recent_posts(response):
    includes = response.get("includes") or {}
    referenced = includes.get("posts") or includes.get("tweets") or []
    public_references = {str(post.get("id")) for post in referenced if not post.get("withheld")}
    seen = set()
    items = []
    for row in response.get("data") or []:
        if row.get("withheld"):
            continue
        refs = row.get("referenced_posts") or row.get("referenced_tweets") or []
        original = next((ref for ref in refs if ref.get("type") == "retweeted"), None)
        post_id = str(original.get("id") if original else row.get("id"))
        if not ID.fullmatch(post_id) or post_id in seen:
            continue
        if original and post_id not in public_references:
            continue
        timestamp = row.get("created_at") or ""
        try:
            day = datetime.fromisoformat(timestamp.replace("Z", "+00:00")).date().isoformat()
        except ValueError:
            continue
        seen.add(post_id)
        items.append({"id": post_id, "date": day, "kind": "repost" if original else "post"})
    shown = items[:6]
    if shown and len({item["kind"] for item in shown}) == 1:
        other = next((item for item in items[6:] if item["kind"] != shown[0]["kind"]), None)
        if other:
            shown[-1] = other
    return shown


def fetch_feed(token):
    user_result = read_x(f"/2/users/by/username/{HANDLE}", token, {"user.fields": "protected"})
    user = user_result.get("data") or {}
    uid = str(user.get("id"))
    if not ID.fullmatch(uid) or user.get("username", "").casefold() != HANDLE.casefold():
        raise ValueError("The X lookup did not identify the expected account.")
    if user.get("protected"):
        return {"handle": HANDLE, "posts": []}
    response = read_x(f"/2/users/{uid}/tweets", token, {
        "max_results": 12,
        "exclude": "replies",
        "post.fields": "created_at",
        "expansions": "referenced_posts",
    })
    if response.get("errors") and "data" not in response:
        raise ValueError("The X timeline returned an error.")
    return {"handle": HANDLE, "posts": recent_posts(response)}


def main():
    token = os.environ.get("X_BEARER_TOKEN", "").strip()
    if not token:
        print("X sync awaiting the repository X_BEARER_TOKEN secret.")
        return

    try:
        feed = fetch_feed(token)
    except HTTPError as error:
        print(f"X API returned HTTP {error.code}. Kept the previous public feed.")
        return
    except (ValueError, URLError, TimeoutError):
        print("The X timeline could not be read. Kept the previous public feed.")
        return

    text = json.dumps(feed, indent=2) + "\n"
    if not OUTPUT.exists() or OUTPUT.read_text(encoding="utf-8") != text:
        OUTPUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"Cached {len(feed['posts'])} public post links for @{HANDLE}.")


if __name__ == "__main__":
    main()
