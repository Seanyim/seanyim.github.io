import unittest
from unittest.mock import patch

import update_x_feed as sync


class FeedTests(unittest.TestCase):
    def test_includes_authored_posts_and_available_reposts(self):
        response = {
            "data": [
                {"id": "100", "created_at": "2026-12-19T12:00:00Z"},
                {"id": "101", "created_at": "2026-12-18T12:00:00Z",
                 "referenced_posts": [{"id": "90", "type": "retweeted"}]},
                {"id": "102", "created_at": "2026-12-17T12:00:00Z",
                 "referenced_posts": [{"id": "91", "type": "retweeted"}]},
            ],
            "includes": {"posts": [{"id": "90"}]},
        }
        self.assertEqual(sync.recent_posts(response), [
            {"id": "100", "date": "2026-12-19", "kind": "post"},
            {"id": "90", "date": "2026-12-18", "kind": "repost"},
        ])

    @patch.object(sync, "read_x")
    def test_protected_account_never_requests_a_timeline(self, read):
        read.return_value = {"data": {"id": "123", "username": sync.HANDLE, "protected": True}}
        self.assertEqual(sync.fetch_feed("stand-in"), {"handle": sync.HANDLE, "posts": []})
        self.assertEqual(read.call_count, 1)

    @patch.object(sync, "read_x")
    def test_timeline_request_keeps_reposts(self, read):
        read.side_effect = [
            {"data": {"id": "123", "username": sync.HANDLE, "protected": False}},
            {"data": []},
        ]
        sync.fetch_feed("stand-in")
        query = read.call_args.args[2]
        self.assertEqual(query["exclude"], "replies")
        self.assertEqual(query["expansions"], "referenced_posts")


if __name__ == "__main__":
    unittest.main()
