"""Focused checks for the free-only feed and X repost attribution."""
from datetime import datetime, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import sync_weir_x as sync


class WeirFeedTests(unittest.TestCase):
    def test_free_budget_stops_before_using_purchased_credits(self):
        usage = {
            "tier": "free", "spendingPaused": False, "balance": 30,
            "available": 30, "freeGrant": {"remaining": 30}, "referralCredits": None,
        }
        with patch.object(sync, "request_json", return_value=({"data": usage}, {})):
            self.assertEqual(sync.free_budget("fixture"), 30)
            usage["balance"] = 31
            with self.assertRaises(RuntimeError):
                sync.free_budget("fixture")
            short = sync.MAX_CREDITS - 1
            usage.update(balance=short, available=short, freeGrant={"remaining": short})
            with self.assertRaises(RuntimeError):
                sync.free_budget("fixture")
            usage.update(tier="t1", balance=30, available=30, freeGrant={"remaining": 30})
            with self.assertRaises(RuntimeError):
                sync.free_budget("fixture")

    def test_only_the_requested_account_and_canonical_original_repost_are_accepted(self):
        own = {
            "id": "12345", "author": {"id": sync.ACCOUNT_ID, "username": "SeanYim_X"},
            "url": "https://x.com/SeanYim_X/status/12345",
            "createdAt": "2026-12-22T00:10:00Z", "text": "Public post",
        }
        repost = {
            **own, "id": "12450", "url": "https://x.com/SeanYim_X/status/12450",
            "createdAt": "2026-12-22T01:20:00Z", "text": "RT @source: a public post",
            "retweetedPost": {"id": "920", "url": "https://x.com/source/status/920?s=46"},
        }
        mismatched = {**repost, "retweetedPost": {"id": "999", "url": "https://x.com/source/status/77"}}
        false_repost = {key: value for key, value in repost.items() if key != "retweetedPost"}
        rows = [own, repost, repost, mismatched, false_repost,
                {**own, "author": {"id": "987654321", "username": "SeanYim_X"}},
                {**own, "inReplyToId": "20"}]
        self.assertEqual(
            sync.normalized_posts(rows),
            [
                {"url": "https://x.com/source/status/920", "repost": True,
                 "activity": datetime(2026, 12, 22, 1, 20, tzinfo=timezone.utc).isoformat()},
                {"url": "https://x.com/SeanYim_X/status/12345", "repost": False,
                 "activity": datetime(2026, 12, 22, 0, 10, tzinfo=timezone.utc).isoformat()},
            ],
        )

    def test_one_timeline_read_and_a_verified_charge_are_required(self):
        with patch.object(sync, "free_budget") as budget:
            with patch.object(sync, "request_json", return_value=({"data": []}, {"x-credits-charged": "21"})) as read:
                self.assertEqual(sync.collect_timeline("fixture"), ([], 21))
                budget.assert_called_once_with("fixture")
                self.assertEqual(read.call_count, 1)
                read.assert_called_once_with(
                    f"{sync.API}/x/users/{sync.ACCOUNT_ID}/posts?limit={sync.LIMIT}", "fixture"
                )
                read.return_value = ({"data": []}, {"x-credits-charged": "24"})
                with self.assertRaises(RuntimeError):
                    sync.collect_timeline("fixture")


    def test_schedule_reserves_the_remaining_free_reads(self):
        self.assertEqual(sync.scheduled_reserve(datetime(2026, 12, 1, tzinfo=timezone.utc)), 1953)
        self.assertEqual(sync.scheduled_reserve(datetime(2026, 12, 31, 14, tzinfo=timezone.utc)), 21)
        self.assertEqual(sync.scheduled_reserve(datetime(2026, 12, 31, 22, tzinfo=timezone.utc)), 0)

    def test_backfill_stops_on_partial_rate_limit_and_keeps_verified_history(self):
        older = {"url": "https://x.com/SeanYim_X/status/14", "repost": False, "activity": "2024-02-01T00:00:00+00:00"}
        repost = {"url": "https://x.com/source/status/12", "repost": True, "activity": "2023-06-01T00:00:00+00:00"}
        limited = sync.WeirRequestError("HTTP 429", 429, 0)
        with patch.object(sync, "scheduled_reserve", return_value=800), \
             patch.object(sync, "free_budget", return_value=1700), \
             patch.object(sync, "previous_ids", return_value=set()), \
             patch.object(sync, "has_full_embed", return_value=True), \
             patch.object(sync.time, "sleep"), \
             patch.object(sync, "read_timeline_page", side_effect=[
                 ([older], 1, 4, "page-two"), ([older, repost], 2, 3, "page-three"), limited, limited
             ]) as reads:
            self.assertEqual(sync.collect_backfill("fixture"), [older, repost])
            self.assertEqual([call.args[2] for call in reads.call_args_list],
                             [None, "page-two", "page-three", "page-three"])

    def test_backfill_keeps_verified_rows_after_a_network_timeout(self):
        item = {"url": "https://x.com/SeanYim_X/status/14", "repost": False, "activity": "2024-02-01T00:00:00+00:00"}
        with patch.object(sync, "scheduled_reserve", return_value=800), \
             patch.object(sync, "free_budget", return_value=1700), \
             patch.object(sync, "previous_ids", return_value=set()), \
             patch.object(sync, "has_full_embed", return_value=True), \
             patch.object(sync.time, "sleep"), \
             patch.object(sync, "read_timeline_page", side_effect=[
                 ([item], 1, 4, "page-two"), TimeoutError(), TimeoutError()
             ]):
            self.assertEqual(sync.collect_backfill("fixture"), [item])

    def test_backfill_cannot_use_reserved_credits(self):
        with patch.object(sync, "scheduled_reserve", return_value=500), \
             patch.object(sync, "free_budget", return_value=522), \
             patch.object(sync, "previous_ids", return_value=set()), \
             patch.object(sync, "read_timeline_page") as reads:
            self.assertEqual(sync.collect_backfill("fixture"), [])
            reads.assert_not_called()

    def test_historic_embeds_keep_activity_dates_and_do_not_duplicate_existing_shares(self):
        existing = {"url": "https://x.com/source/status/25", "date": "2026-12-21T07:10+00:00",
                    "note": "Keep the user's note", "repost": True}
        with TemporaryDirectory() as checkout:
            data = Path(checkout) / "data"
            data.mkdir()
            feed = data / "shared-x-posts.json"
            feed.write_text(json.dumps([existing]), encoding="utf-8")
            (data / "tweets.json").write_text("[]", encoding="utf-8")
            older = {"url": "https://x.com/SeanYim_X/status/14", "repost": False,
                     "activity": "2024-02-01T07:32:00+00:00"}
            duplicate = {**older, "url": existing["url"], "repost": True}
            with patch.object(sync, "ROOT", Path(checkout)):
                self.assertEqual(sync.apply_embeds([older, duplicate, older]), 1)
                self.assertEqual(sync.apply_embeds([older]), 0)
                media = [{"kind": "photo", "src": "https://pbs.twimg.com/media/photo"}]
                self.assertEqual(sync.apply_embeds([{**duplicate, "media": media}]), 0)
            rows = json.loads(feed.read_text(encoding="utf-8"))
            self.assertEqual(rows[0], {**existing, "media": media})
            self.assertEqual(rows[1]["date"], "2024-02-01T07:32+00:00")
            self.assertEqual(len(rows), 2)


    def test_media_uses_only_the_x_image_cdn(self):
        avatar = "https://pbs.twimg.com/profile_images/1/photo.jpg"
        still = "https://pbs.twimg.com/ext_tw_video_thumb/9/image/screen.jpg"
        data = {"author": {"profileImageUrl": avatar}, "media": [
            {"type": "video", "url": "https://video.twimg.com/9.mp4", "previewImageUrl": still},
            {"type": "photo", "url": "https://pbs.twimg.com.evil.example/media/not-x.jpg"},
            {"type": "photo", "url": "https://not-x.example@pbs.twimg.com/media/not-x.jpg"},
        ]}
        self.assertEqual(sync.presentation_metadata(data), {
            "avatar": avatar, "media": [{"kind": "video", "src": still, "video": "https://video.twimg.com/9.mp4"}]
        })


    def test_archive_media_batch_reserves_scheduled_credits(self):
        first = {"url": "https://x.com/source/status/25", "date": "2024-02-01T12:00:00+00:00",
                 "note": "", "repost": True}
        second = {**first, "url": "https://x.com/source/status/26", "date": "2024-01-01T12:00:00+00:00"}
        playable = "https://video.twimg.com/ext_tw_video/9/pu/vid/1/v.mp4?tag=12"
        with TemporaryDirectory() as checkout:
            data = Path(checkout) / "data"
            data.mkdir()
            (data / "shared-x-posts.json").write_text(json.dumps([first, second]), encoding="utf-8")
            (data / "tweets.json").write_text("[]", encoding="utf-8")
            with patch.object(sync, "ROOT", Path(checkout)), \
                 patch.object(sync, "scheduled_reserve", return_value=30), \
                 patch.object(sync, "free_budget", side_effect=[32, 32, 30]), \
                 patch.object(sync, "public_embed_markup", return_value="<a>pic.twitter.com/video</a>"), \
                 patch.object(sync, "request_json", return_value=({"data": [
                     {"id": "25", "media": [{"type": "video", "url": playable}]}
                 ]}, {"x-credits-charged": "2"})) as reads:
                updates = sync.collect_media("fixture")
        reads.assert_called_once_with(sync.API + "/x/posts?ids=25", "fixture")
        self.assertEqual(updates, [{"url": first["url"], "media_checked": True,
                                   "media": [{"kind": "video", "video": playable}]}])

    def test_media_lookup_skips_posts_already_checked_or_with_direct_photos(self):
        with patch.object(sync, "public_embed_markup") as lookup:
            self.assertFalse(sync.needs_media_lookup({"url": "https://x.com/source/status/25",
                                                      "media_checked": True}))
            self.assertFalse(sync.needs_media_lookup({
                "url": "https://x.com/source/status/25",
                "media": [{"kind": "photo", "src": "https://pbs.twimg.com/media/photo"}]
            }))
            self.assertTrue(sync.needs_media_lookup({
                "url": "https://x.com/source/status/25",
                "media": [{"kind": "video", "src": "https://pbs.twimg.com/tweet_video_thumb/video"}]
            }))
            lookup.assert_not_called()

    def test_media_enrichment_promotes_only_public_local_x_notes(self):
        shared = {"x_post_url": "https://x.com/source/status/25", "date": "2025-09-14 22:46",
                  "content": "Existing note", "category": "Repost"}
        with TemporaryDirectory() as checkout:
            data = Path(checkout) / "data"
            data.mkdir()
            archive = data / "shared-x-posts.json"
            archive.write_text("[]", encoding="utf-8")
            (data / "tweets.json").write_text(json.dumps([shared, {
                **shared, "x_post_url": "https://x.com/source/status/26", "status": "draft"
            }]), encoding="utf-8")
            media = [{"kind": "photo", "src": "https://pbs.twimg.com/media/photo"}]
            with patch.object(sync, "ROOT", Path(checkout)):
                self.assertEqual(sync.previous_ids(), {"25"})
                sync.apply_embeds([{"url": shared["x_post_url"], "media_checked": True, "media": media}])
                published = json.loads(archive.read_text(encoding="utf-8"))
                self.assertEqual(len(published), 1)
                self.assertTrue(published[0]["manual"])
                self.assertTrue(published[0]["repost"])
                self.assertEqual(published[0]["note"], shared["content"])


if __name__ == "__main__":
    unittest.main()
