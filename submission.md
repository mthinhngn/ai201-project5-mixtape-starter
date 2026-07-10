# Project 5: Mixtape Bug Hunt Submission

## AI Usage

I used Codex as a code-reading and debugging partner. Before changing code, I asked it to read the assignment brief, inspect the repository structure, summarize the main files, and trace the routes-to-services pattern described in the README. During debugging, I used it to run the existing tests, build small service-level reproduction scripts, and compare similar code paths such as playlist-add notifications versus rating behavior.

I verified the AI-assisted conclusions by reading the service functions myself and running targeted checks before and after each fix. One important course-correction was Issue #3: the unnecessary tag join clearly multiplies underlying SQL rows for multi-tag songs, but the installed SQLAlchemy ORM identity map returned one `Song` object in the local test environment. I still removed the join because search does not filter by tag and the join is the logic that creates duplicate rows in the query path the issue describes.

## Codebase Map

Mixtape is a small Flask app organized around a route layer and a service layer. `app.py` creates the Flask app, configures SQLAlchemy, registers four blueprints, and creates database tables when the app starts. `models.py` defines the database entities: users, songs, tags, listening events, ratings, playlists, notifications, and the association tables for friendships, song tags, and playlist entries.

The `routes/` files parse HTTP requests and format JSON responses. `routes/songs.py` handles search, song detail, rating, and listening events. `routes/playlists.py` handles playlist creation, playlist lookup, playlist song retrieval, and adding songs to playlists. `routes/users.py` handles profile lookup, streak lookup, notification listing, and marking notifications read. `routes/feed.py` exposes the friends listening-now feed and the general activity feed.

The `services/` files contain the business logic. `streak_service.py` records listening events and updates a user's listening streak. `feed_service.py` queries friends' listening events for the listening-now and activity feeds. `search_service.py` searches songs by title or artist and returns each song with its tags. `notification_service.py` creates notifications, adds songs to playlists, rates songs, and retrieves notifications. `playlist_service.py` creates playlists and returns playlist metadata or ordered playlist songs.

The tests in `tests/` exercise the service layer directly with in-memory SQLite databases. `seed_data.py` creates realistic demo data with users, friendships, songs, tags, playlists, listening events, ratings, and example notifications.

Data flow example - rating a song: a client sends `POST /songs/<song_id>/rate` with `user_id` and `score`. `routes/songs.py` validates the JSON fields and calls `notification_service.rate_song(user_id, song_id, score)`. The service checks the score range, loads the song and rater, updates an existing `Rating` row or creates a new one, and commits the change. Notifications are also part of this feature because ratings are an interaction with a shared song: if the rater is not the song's original sharer, the sharer should receive a notification that the song was rated.

Data flow example - viewing a playlist's songs: a client sends `GET /playlists/<playlist_id>/songs`. `routes/playlists.py` calls `playlist_service.get_playlist_songs(playlist_id)`. The service verifies the playlist exists, joins `Song` through the `playlist_entries` association table, orders by `playlist_entries.position`, converts each song to a dictionary, and returns the ordered list to the route.

## Root Cause Analysis Entries

To be completed after each fix commit.

## Commit History Evidence

To be completed after final verification.
