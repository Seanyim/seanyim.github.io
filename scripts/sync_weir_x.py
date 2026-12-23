"""Collect verified public X embeds from Weir's free allowance."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import os
import re
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from media import x_post_url
from scripts.share_x_post import share_post

ACCOUNT_ID = "928422242496651264"
SYNC_START = datetime(2026, 12, 23, tzinfo=timezone.utc)
LIMIT = 20
MAX_CREDITS = LIMIT + 3
API = "https://api.weirapp.io/v1"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        return None


def request_json(url, token=None, payload=None):
    headers = {"Accept": "application/json", "User-Agent": "seanyim-homepage-feed"}
    if token:
        headers["Authorization"] = "Bearer " + token
    raw = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        raw = json.dumps(payload).encode()
    try:
        with build_opener(NoRedirect).open(Request(url, headers=headers, data=raw), timeout=14) as response:
            return json.load(response), response.headers
    except HTTPError as error:
        if not token:
            raise
        reason = ""
        try:
            parsed = json.load(error)
            error_info = parsed.get("error")
            labels = error_info if isinstance(error_info, dict) else parsed
            details = labels.get("details") or {}
            codes = [labels.get("code"), details.get("reason")]
            reason = ", ".join(v for v in codes if isinstance(v, str) and re.fullmatch(r"[a-zA-Z0-9_-]{1,55}", v))
        except (ValueError, AttributeError, TypeError):
            pass
        route = url.removeprefix(API).split("?", 1)[0]
        retry = error.headers.get("Retry-After", "")
        delay = f"; Retry-After {retry} seconds" if retry.isdecimal() else ""
        raise RuntimeError(f"Weir {route}: HTTP {error.code}" + (f" ({reason})" if reason else "") + delay) from None


def free_budget(token):
    usage, _ = request_json(API + "/usage", token)
    data = usage["data"]
    grant = data.get("freeGrant") or {}
    allowed = grant.get("remaining", 0)
    available = data.get("available")
    balance = data.get("balance")
    referral = (data.get("referralCredits") or {}).get("remaining", 0)
    if data.get("tier") != "free" or data.get("spendingPaused") is not False:
        raise RuntimeError("Weir is not on an active Free plan.")
    if any(type(amount) is not int or amount < 0 for amount in (allowed, available, balance, referral)):
        raise RuntimeError("Weir did not report a verifiable free credit balance.")
    if balance > allowed + referral:
        raise RuntimeError("The reported balance may include purchased credits.")
    if min(available, allowed) < MAX_CREDITS:
        # Weir applies a new workspace's first monthly grant on its first call.
        if not (not grant and balance == available == 0):
            raise RuntimeError(f"Fewer than {MAX_CREDITS} free credits are available for the timeline request.")
    return allowed


def collect_timeline(token):
    free_budget(token)
    timeline_url = f"{API}/x/users/{ACCOUNT_ID}/posts?limit={LIMIT}"
    response, headers = request_json(timeline_url, token)
    charged = headers.get("x-credits-charged", "")
    if not charged.isdecimal() or not 1 <= int(charged) <= MAX_CREDITS:
        raise RuntimeError("Weir did not confirm a charge within the expected free-credit range.")
    return normalized_posts(response["data"]), int(charged)


def normalized_posts(rows):
    entries = []
    seen = set()
    for row in rows[:LIMIT]:
        if str((row.get("author") or {}).get("id")) != ACCOUNT_ID:
            continue
        if row.get("inReplyToId"):
            continue
        repost = row.get("retweetedPost")
        if not repost and re.match(r"^RT @[\w]+:", row.get("text") or ""):
            continue
        original = repost or row
        post_id = original.get("id")
        url = x_post_url(original.get("url"))
        if not url or url.rsplit("/", 1)[-1] != post_id or post_id in seen:
            continue
        try:
            created = datetime.fromisoformat(row["createdAt"].replace("Z", "+00:00"))
            if created.tzinfo is None:
                continue
        except (KeyError, AttributeError, ValueError):
            continue
        seen.add(post_id)
        entries.append({"url": url, "repost": bool(repost), "activity": created.isoformat()})
    return sorted(entries, key=lambda item: datetime.fromisoformat(item["activity"]), reverse=True)


def has_full_embed(url):
    query = urlencode({"url": url, "omit_script": "true", "dnt": "true"})
    try:
        data, _ = request_json("https://publish.x.com/oembed?" + query)
    except (OSError, ValueError):
        return False
    html = data.get("html") or ""
    return "twitter-tweet" in html and url.rsplit("/", 1)[-1] in html


def previous_ids():
    shares = json.loads((ROOT / "data/shared-x-posts.json").read_text(encoding="utf-8"))
    tweets = json.loads((ROOT / "data/tweets.json").read_text(encoding="utf-8"))
    urls = [item["url"] for item in shares] + [
        item.get("media_url") or item.get("x_post_url") for item in tweets if item.get("status") != "draft"
    ]
    return {url.rsplit("/", 1)[-1] for value in urls if (url := x_post_url(value))}


def apply_embeds(entries):
    shared_at = datetime.now(timezone.utc)
    added = 0
    for item in reversed(entries):
        if share_post(ROOT / "data", item["url"], "", item["repost"], shared_at):
            added += 1
    return added


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("collect", "apply"))
    parser.add_argument("batch", type=Path)
    args = parser.parse_args()
    try:
        if args.operation == "apply":
            entries = json.loads(args.batch.read_text(encoding="utf-8"))
            print(f"Added {apply_embeds(entries)} new public embeds.")
            return
        token = os.environ.get("WEIR_X_API_KEY", "")
        if not re.fullmatch(r"weir_live_[A-Za-z0-9_-]+", token):
            raise RuntimeError("The scoped Weir Actions secret is missing.")
        rows, charged = collect_timeline(token)
        published = previous_ids()
        entries = [
            item for item in rows
            if item["url"].rsplit("/", 1)[-1] not in published
            and datetime.fromisoformat(item["activity"]) >= SYNC_START
            and has_full_embed(item["url"])
        ]
        args.batch.write_text(json.dumps(entries, indent=2) + "\n", encoding="utf-8")
        print(f"One Free plan timeline read used {charged} credits. {len(entries)} new public embeds verified.")
    except HTTPError as exc:
        sys.exit(f"Weir timeline check stopped at HTTP {exc.code}. No feed changes were published.")
    except RuntimeError as exc:
        if args.operation == "collect" and os.environ.get("GITHUB_EVENT_NAME") == "schedule":
            args.batch.write_text("[]\n", encoding="utf-8")
            print(f"Scheduled read skipped: {exc}")
            return
        sys.exit(str(exc))
    except (URLError, ValueError, OSError, KeyError, TypeError, AttributeError):
        sys.exit("Timeline validation could not complete. No feed changes were published.")


if __name__ == "__main__":
    main()
