"""
tests/test_feed.py - Mixtape

Regression tests for the friends listening-now feed.
"""

from datetime import datetime, timezone
from unittest.mock import patch

import pytest

from app import create_app, db
from models import ListeningEvent, Song, User, friendships
from services.feed_service import get_activity_feed, get_friends_listening_now


@pytest.fixture
def app():
    app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:"})
    with app.app_context():
        db.create_all()
        yield app
        db.drop_all()


@pytest.fixture
def feed_data(app):
    with app.app_context():
        viewer = User(username="nova", email="nova@example.com")
        friend = User(username="darius", email="darius@example.com")
        db.session.add_all([viewer, friend])
        db.session.flush()

        db.session.execute(friendships.insert().values(user_id=viewer.id, friend_id=friend.id))

        yesterday_song = Song(title="Late Night Song", artist="Night Owl", shared_by=viewer.id)
        today_song = Song(title="Morning Song", artist="Early Bird", shared_by=viewer.id)
        db.session.add_all([yesterday_song, today_song])
        db.session.flush()

        db.session.add(
            ListeningEvent(
                user_id=friend.id,
                song_id=yesterday_song.id,
                listened_at=datetime(2026, 7, 9, 23, 0, tzinfo=timezone.utc),
            )
        )
        db.session.add(
            ListeningEvent(
                user_id=friend.id,
                song_id=today_song.id,
                listened_at=datetime(2026, 7, 10, 8, 30, tzinfo=timezone.utc),
            )
        )
        db.session.commit()

        yield {"viewer_id": viewer.id}


def test_listening_now_only_includes_friends_who_listened_today(app, feed_data):
    """Yesterday evening should not count as listening now the next morning."""
    with app.app_context():
        with patch("services.feed_service.datetime") as mock_datetime:
            mock_datetime.now.return_value = datetime(2026, 7, 10, 9, 0, tzinfo=timezone.utc)
            feed = get_friends_listening_now(feed_data["viewer_id"])

        assert len(feed) == 1
        assert feed[0]["friend"]["username"] == "darius"
        assert feed[0]["song"]["title"] == "Morning Song"


def test_activity_feed_still_returns_recent_friend_history(app, feed_data):
    """The broader activity feed should still include older friend events."""
    with app.app_context():
        activity = get_activity_feed(feed_data["viewer_id"])
        titles = [item["song"]["title"] for item in activity]

        assert "Late Night Song" in titles
        assert "Morning Song" in titles
