"""Collect verified public X embeds from Weir's free allowance."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import os
import re
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from media import x_post_url

ACCOUNT_ID = "928422242496651264"
SYNC_START = datetime(2026, 12, 23, tzinfo=timezone.utc)
LIMIT = 18
BACKFILL_LIMIT = 20
MAX_CREDITS = LIMIT + 3
SYNC_HOURS = (2, 10, 18)
SYNC_MINUTE = 37
API = "https://api.weirapp.io/v1"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        return None


class WeirRequestError(RuntimeError):
    def __init__(self, message, status, retry_after):
        super().__init__(message)
        self.status = status
        self.retry_after = retry_after


def request_json(url, token=None):
    headers = {"Accept": "application/json", "User-Agent": "seanyim-homepage-feed"}
    if token:
        headers["Authorization"] = "Bearer " + token
    try:
        with build_opener(NoRedirect).open(Request(url, headers=headers), timeout=14) as response:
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
        retry_after = int(retry) if retry.isdecimal() else None
        label = f" ({reason})" if reason else ""
        delay = f"; Retry-After {retry_after} seconds" if retry_after is not None else ""
        raise WeirRequestError(f"Weir {route}: HTTP {error.code}{label}{delay}",
                               error.code, retry_after) from None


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
    return min(available, allowed)


def read_timeline_page(token, limit, cursor=None):
    params = {"limit": limit}
    if cursor:
        params["cursor"] = cursor
    response, headers = request_json(f"{API}/x/users/{ACCOUNT_ID}/posts?{urlencode(params)}", token)
    charged = headers.get("x-credits-charged", "")
    maximum = limit + (1 if cursor else 3)
    if not charged.isdecimal() or not 1 <= int(charged) <= maximum:
        raise RuntimeError("Weir did not confirm a charge within the expected free-credit range.")
    rows = response["data"]
    if not isinstance(rows, list) or len(rows) > limit:
        raise RuntimeError("Weir returned an unexpected timeline page.")
    following = (response.get("meta") or {}).get("nextCursor")
    if following is not None and (not isinstance(following, str) or not 1 <= len(following) <= 4096):
        raise RuntimeError("Weir returned an invalid timeline cursor.")
    return normalized_posts(rows), len(rows), int(charged), following


def collect_timeline(token):
    free_budget(token)
    posts, _, charged, _ = read_timeline_page(token, LIMIT)
    return posts, charged


def scheduled_reserve(now):
    next_month = (now.replace(day=28) + timedelta(days=4)).replace(day=1)
    remaining_days = (next_month.date() - now.date()).days - 1
    today = sum(now <= now.replace(hour=hour, minute=SYNC_MINUTE, second=0, microsecond=0)
                for hour in SYNC_HOURS)
    return (remaining_days * len(SYNC_HOURS) + today) * MAX_CREDITS


def collect_backfill(token):
    reserve = scheduled_reserve(datetime.now(timezone.utc))
    published = previous_ids()
    candidates = []
    pages = records = spent = 0
    cursor = None
    seen_cursors = set()
    retry_used = False
    transport_retry_used = False
    stop = "Reached the backfill page limit."
    while pages < 45:
        try:
            required = BACKFILL_LIMIT + (1 if cursor else 3)
            if free_budget(token) < reserve + required:
                stop = f"Stopped to reserve {reserve} free credits for the remaining scheduled reads."
                break
            posts, count, charge, following = read_timeline_page(token, BACKFILL_LIMIT, cursor)
        except WeirRequestError as exc:
            if exc.status == 429 and exc.retry_after is not None and exc.retry_after <= 900 and not retry_used:
                retry_used = True
                print(f"Weir asked for a {exc.retry_after}-second pause. Retrying this page once.", flush=True)
                time.sleep(max(1, exc.retry_after) + 1)
                continue
            if not pages:
                raise
            stop = f"Paused history collection after {exc}."
            break
        except (TimeoutError, URLError, ConnectionError) as exc:
            issue = type(exc).__name__
            if not transport_retry_used:
                transport_retry_used = True
                print(f"Weir page {pages + 1} had a temporary {issue}. Retrying once.", flush=True)
                time.sleep(8)
                continue
            stop = f"Paused at Weir page {pages + 1} after a {issue}."
            if not pages:
                raise RuntimeError(stop) from None
            break
        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            stop = f"Weir page {pages + 1} could not be validated ({type(exc).__name__})."
            if not pages:
                raise RuntimeError(stop) from None
            break
        except RuntimeError as exc:
            if not pages:
                raise
            stop = str(exc)
            break
        pages += 1
        records += count
        spent += charge
        print(f"Read timeline page {pages}: {count} rows, {charge} free credits.", flush=True)
        for item in posts:
            post_id = item["url"].rsplit("/", 1)[-1]
            if post_id not in published:
                published.add(post_id)
                candidates.append(item)
        if following is None:
            stop = "Reached the end of the Weir timeline."
            break
        if following in seen_cursors:
            stop = "Stopped after Weir returned a repeated cursor."
            break
        seen_cursors.add(following)
        cursor = following
        # A continuation and its usage check cost three requests on the Free rate limit.
        time.sleep(6)

    with ThreadPoolExecutor(max_workers=3) as pool:
        checks = pool.map(has_full_embed, (item["url"] for item in candidates))
        entries = [item for item, confirmed in zip(candidates, checks) if confirmed]
    originals = sum(not item["repost"] for item in entries)
    print(f"{stop} Backfill read {records} rows across {pages} pages and used {spent} free credits. "
          f"Verified {originals} original posts and {len(entries) - originals} reposts; "
          f"{len(candidates) - len(entries)} candidates could not be embedded.", flush=True)
    return entries


def x_image_url(value):
    if not isinstance(value, str):
        return ""
    try:
        parsed = urlsplit(value)
    except ValueError:
        return ""
    if parsed.scheme == "https" and parsed.netloc == "pbs.twimg.com" and parsed.path.startswith(("/media/", "/profile_images/", "/ext_tw_video_thumb/", "/amplify_video_thumb/", "/tweet_video_thumb/")):
        return value
    return ""


def presentation_metadata(post):
    result = {}
    author = post.get("author")
    if isinstance(author, dict) and (avatar := x_image_url(author.get("profileImageUrl"))):
        result["avatar"] = avatar
    attachments = post.get("media")
    if not isinstance(attachments, list):
        return result
    media = []
    for attachment in attachments:
        if not isinstance(attachment, dict):
            continue
        kind = attachment.get("type")
        if kind not in ("photo", "video", "animated_gif"):
            continue
        thumb = attachment.get("url") if kind == "photo" else attachment.get("previewImageUrl")
        if src := x_image_url(thumb):
            media.append({"kind": kind, "src": src})
    if media:
        result["media"] = media[:4]
    return result


def normalized_posts(rows):
    entries = []
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            continue
        author = row.get("author")
        if not isinstance(author, dict) or str(author.get("id")) != ACCOUNT_ID:
            continue
        if row.get("inReplyToId"):
            continue
        repost = row.get("retweetedPost")
        if repost is not None and not isinstance(repost, dict):
            continue
        text = row.get("text")
        if not repost and isinstance(text, str) and re.match(r"^RT @[\w]+:", text):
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
        entries.append({"url": url, "repost": bool(repost), "activity": created.isoformat(),
                        **presentation_metadata(original)})
    return sorted(entries, key=lambda item: datetime.fromisoformat(item["activity"]), reverse=True)


def has_full_embed(url):
    query = urlencode({"url": url, "omit_script": "true", "dnt": "true"})
    try:
        data, _ = request_json("https://publish.x.com/oembed?" + query)
    except (OSError, ValueError):
        return False
    html = data.get("html") if isinstance(data, dict) else None
    return isinstance(html, str) and "twitter-tweet" in html and url.rsplit("/", 1)[-1] in html


def previous_ids():
    shares = json.loads((ROOT / "data/shared-x-posts.json").read_text(encoding="utf-8"))
    tweets = json.loads((ROOT / "data/tweets.json").read_text(encoding="utf-8"))
    urls = [item["url"] for item in shares] + [
        item.get("media_url") or item.get("x_post_url") for item in tweets if item.get("status") != "draft"
    ]
    return {url.rsplit("/", 1)[-1] for value in urls if (url := x_post_url(value))}


def feed_timestamp(entry):
    day = datetime.fromisoformat(entry["date"])
    return day if day.tzinfo else day.replace(tzinfo=timezone.utc)


def apply_embeds(entries):
    seen = previous_ids()
    feed = ROOT / "data/shared-x-posts.json"
    existing = json.loads(feed.read_text(encoding="utf-8"))
    by_id = {item["url"].rsplit("/", 1)[-1]: item for item in existing}
    additions = []
    updated = False
    for item in entries:
        url = x_post_url(item["url"])
        if not url:
            continue
        post_id = url.rsplit("/", 1)[-1]
        meta = {key: item[key] for key in ("avatar", "media") if item.get(key)}
        if post_id in seen:
            if post_id in by_id:
                current = by_id[post_id]
                for key, value in meta.items():
                    if current.get(key) != value:
                        current[key] = value
                        updated = True
            continue
        activity = datetime.fromisoformat(item["activity"]).astimezone(timezone.utc)
        additions.append({"url": url, "date": activity.isoformat(timespec="minutes"), "note": "",
                          "repost": item["repost"], **meta})
        seen.add(post_id)
    if additions or updated:
        combined = sorted(existing + additions, key=feed_timestamp, reverse=True)
        feed.write_text(json.dumps(combined, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return len(additions)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("collect", "apply"))
    parser.add_argument("batch", type=Path)
    parser.add_argument("--backfill", action="store_true", help="Read older public timeline pages")
    args = parser.parse_args()
    try:
        if args.operation == "apply":
            entries = json.loads(args.batch.read_text(encoding="utf-8"))
            print(f"Added {apply_embeds(entries)} new public embeds.")
            return
        token = os.environ.get("WEIR_X_API_KEY", "")
        if not re.fullmatch(r"weir_live_[A-Za-z0-9_-]+", token):
            raise RuntimeError("The scoped Weir Actions secret is missing.")
        if args.backfill:
            entries = collect_backfill(token)
            args.batch.write_text(json.dumps(entries, indent=2) + "\n", encoding="utf-8")
            return
        rows, charged = collect_timeline(token)
        published = previous_ids()
        new = [
            item for item in rows
            if item["url"].rsplit("/", 1)[-1] not in published
            and datetime.fromisoformat(item["activity"]) >= SYNC_START
            and has_full_embed(item["url"])
        ]
        updates = [item for item in rows if item["url"].rsplit("/", 1)[-1] in published
                   and (item.get("avatar") or item.get("media"))]
        args.batch.write_text(json.dumps(new + updates, indent=2) + "\n", encoding="utf-8")
        print(f"One Free plan timeline read used {charged} credits. {len(new)} new public posts verified. "
              f"{len(updates)} existing posts supplied optional X media metadata.")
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
