"""Focused checks for the free-only feed and X repost attribution."""
from datetime import datetime, timezone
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
            usage.update(balance=22, available=22, freeGrant={"remaining": 22})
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


if __name__ == "__main__":
    unittest.main()
