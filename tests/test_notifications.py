"""
tests/test_notifications.py - Mixtape

Regression tests for notifications created by song ratings.
"""

import pytest

from app import create_app, db
from models import Notification, Song, User
from services.notification_service import rate_song


@pytest.fixture
def app():
    app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:"})
    with app.app_context():
        db.create_all()
        yield app
        db.drop_all()


@pytest.fixture
def shared_song(app):
    with app.app_context():
        owner = User(username="aaliya", email="aaliya@example.com")
        rater = User(username="kenji", email="kenji@example.com")
        db.session.add_all([owner, rater])
        db.session.flush()

        song = Song(title="Shared Favorite", artist="Mixtape Band", shared_by=owner.id)
        db.session.add(song)
        db.session.commit()

        yield {"owner_id": owner.id, "rater_id": rater.id, "song_id": song.id}


def test_rating_someone_elses_song_notifies_original_sharer(app, shared_song):
    """A non-owner rating should create a song_rated notification for the sharer."""
    with app.app_context():
        rating = rate_song(shared_song["rater_id"], shared_song["song_id"], 5)
        notification = db.session.query(Notification).filter_by(
            user_id=shared_song["owner_id"],
            notification_type="song_rated",
        ).one()

        assert rating.score == 5
        assert "kenji rated your song 'Shared Favorite' 5 stars." == notification.body


def test_rating_your_own_song_does_not_notify_yourself(app, shared_song):
    """Self-ratings should not create notifications, matching playlist-add behavior."""
    with app.app_context():
        rate_song(shared_song["owner_id"], shared_song["song_id"], 4)

        owner_notifications = db.session.query(Notification).filter_by(
            user_id=shared_song["owner_id"]
        ).all()
        assert owner_notifications == []
