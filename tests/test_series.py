import unittest
from datetime import date
from unittest import mock

from engine import playlists, series

S = {"series": {"name": "Tech Samjho", "start": "2027-01-13", "end": "2027-02-09"}}
D = date(2027, 1, 14)


def video(vid, day, **extra):
    return {"video_id": vid, "publish_at": f"{day}T12:30:00Z", **extra}


class SeriesTest(unittest.TestCase):
    def test_every_other_upload_is_the_next_episode(self):
        videos, got = [], []
        for n in range(5):
            ep = series.next_episode(S, videos, D)
            got.append(ep and ep["episode"])
            videos.append(video(str(n), "2027-01-14", **({"series": ep} if ep else {})))
        self.assertEqual(got, [1, None, 2, None, 3])
        self.assertEqual(series.arms(S, videos), {"series": ["0", "2", "4"], "standalone": ["1", "3"]})

    def test_nothing_outside_the_dates_or_without_settings(self):
        self.assertIsNone(series.next_episode(S, [], date(2027, 1, 12)))
        self.assertIsNone(series.next_episode(S, [], date(2027, 2, 10)))
        self.assertIsNone(series.next_episode({}, [], D))

    def test_held_rejected_and_dry_run_videos_do_not_count(self):
        ep1 = {"name": "Tech Samjho", "episode": 1}
        videos = [video("a", "2027-01-13", series=ep1),
                  video("b", "2027-01-14", publish_mode="held"),
                  video("c", "2027-01-14", dry_run=True)]
        self.assertIsNone(series.next_episode(S, videos, D))  # "a" is still the newest that counts
        videos[0]["rejected"] = True
        self.assertEqual(series.next_episode(S, videos, D)["episode"], 1)

    def test_day_is_the_ist_day_it_goes_public(self):
        self.assertEqual(series.public_day({"publish_at": "2027-01-12T19:00:00Z"}), date(2027, 1, 13))

    def test_title_keeps_the_tag_within_youtubes_limit(self):
        ep = {"name": "Tech Samjho", "episode": 12}
        self.assertEqual(series.title("UPI kaise kaam karta hai?", ep), "UPI kaise kaam karta hai? | Tech Samjho Part 12")
        long = series.title("word " * 40, ep)
        self.assertLessEqual(len(long), 100)
        self.assertTrue(long.endswith(" | Tech Samjho Part 12"))

    def test_episode_goes_to_its_own_playlist_not_a_similar_one(self):
        others = [{"id": "x", "title": "Tech Explained in Hindi (Shorts)"}]
        with mock.patch.object(playlists, "list_playlists", return_value=others), \
                mock.patch.object(playlists, "create", return_value={"id": "n", "title": "Tech Samjho"}) as create, \
                mock.patch.object(playlists, "add", return_value="item"):
            got = playlists.add_named(None, "vid", "Tech Samjho")
        create.assert_called_once()
        self.assertEqual((got["playlist_id"], got["created"]), ("n", True))


if __name__ == "__main__":
    unittest.main()
