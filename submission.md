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

### Issue #1 - My listening streak keeps resetting

How I reproduced it: I ran the existing streak tests and reproduced the failure in `test_streak_increments_on_sunday`. The test listens on Saturday, June 15, 2024, then again on Sunday, June 16, 2024. The expected streak is 2 because the listens are on consecutive calendar days, but the buggy code left the streak at 1.

How I found the root cause: I started from the reported endpoint, `GET /users/<user_id>/streak`, and followed `routes/users.py` to `services/streak_service.get_streak()`. Because the endpoint only reads the stored streak, I traced where streaks are written: `routes/songs.py` calls `record_listening_event()` for `POST /songs/<song_id>/listen`, and that calls `update_listening_streak()`. The moment I was confident was when `update_listening_streak()` calculated `days_since_last == 1` but also required `today.weekday() != 6`, which excludes Sundays even though Sunday is a valid consecutive day after Saturday.

The root cause: Python's `date.weekday()` returns `6` for Sunday. The streak rule should increment whenever `days_since_last == 1`, regardless of the weekday. The extra Sunday check turned every Saturday-to-Sunday listen into the reset path, so a user with a 12-day streak on Saturday would become 1 on Sunday morning even though they had not skipped a day.

Your fix and side-effect check: I removed the weekday condition and let any one-day gap increment the streak. I checked the full streak test file, which covers new-user streak start, same-day double listening, normal consecutive weekdays, skipped-day reset, and the Sunday boundary. This is sufficient because the changed branch only decides what happens when the date difference is exactly one day; the zero-day and skipped-day branches are separate and still pass.

### Issue #2 - Friends Listening Now shows people from yesterday

How I reproduced it: I created a viewer/friend pair in an in-memory database, inserted a friendship row, and added a listening event for the friend at 2026-07-09 23:00 UTC. Then I patched the service's current time to 2026-07-10 09:00 UTC and called `get_friends_listening_now()`. The buggy service returned that friend even though the event was from the previous calendar day.

How I found the root cause: I started from `GET /feed/<user_id>/listening-now` in `routes/feed.py`, which delegates directly to `services/feed_service.get_friends_listening_now()`. In that function I followed the query filters and found that the code calculated `cutoff = datetime.now(timezone.utc) - RECENT_THRESHOLD`, where `RECENT_THRESHOLD` was 24 hours. The moment I was confident was matching the report's exact timing: an 11pm event is still newer than the rolling 24-hour cutoff at 9am the next morning, so the query was doing what it said, but not what the feature required.

The root cause: The function used a rolling 24-hour window instead of the current calendar day. "Played today" and "played in the last 24 hours" are different around midnight. Because the condition was `ListeningEvent.listened_at >= cutoff`, yesterday evening stayed visible until the same time the next day.

Your fix and side-effect check: I changed the cutoff to the start of the current UTC day by replacing the current time's hour, minute, second, and microsecond with zero. I added a regression test where a friend has both a previous-night event and a same-morning event; the listening-now feed returns only the same-day event. I also checked `get_activity_feed()` in the same test file to confirm the general history feed still returns older events, because that feature is intentionally not filtered to today.

### Issue #3 - The same song keeps showing up twice in search

How I reproduced it: I used a controlled search setup with "Crown Heights Anthem" assigned three tags. The underlying SQL join path produced three rows for the one matching song, one per tag. In this local SQLAlchemy version, `query(Song).all()` identity-deduplicated the final ORM objects, so the public service returned one item during my run; however, the query path still reproduced the duplicate-producing condition described in the report.

How I found the root cause: I started at `GET /songs/search?q=Anthem` in `routes/songs.py`, which calls `services/search_service.search_songs()`. I read the search function and noticed it only filters on `Song.title` and `Song.artist`, but it still performs an `outerjoin()` to the `song_tags` association table. The moment I was confident was when I queried `Song.id` through that same join and saw three underlying rows for the multi-tag song.

The root cause: `song_tags` is a many-to-many association table, so joining it creates one result row for each tag attached to a song. Search does not use tag fields in its filter, so the join cannot improve matching; it only changes the row cardinality. A song with three tags can therefore appear three times in a query result path that does not deduplicate by song id.

Your fix and side-effect check: I removed the tag join and the unused imports from `search_service.py`, leaving search as a direct query against `Song` title and artist. The existing search tests check matching by title/artist, empty results for no match, and no duplicate output for songs with zero, one, or multiple tags. Those tests are sufficient because tag names are still loaded by `Song.to_dict()` through the model relationship; the search query itself does not need to join tags.

### Issue #4 - I got notified when a friend added my song to a playlist but not when they rated it

How I reproduced it: I created an owner, a friend, and a song shared by the owner in an in-memory database. Then I called `rate_song(friend_id, song_id, 5)` and counted notifications for the owner. The rating was saved, but the owner had zero notifications afterward.

How I found the root cause: I started at `POST /songs/<song_id>/rate` in `routes/songs.py`, which calls `services.notification_service.rate_song()`. I compared that function with `add_to_playlist()` in the same service because playlist-add notifications were reported as working. The moment I was confident was the structural mismatch: `add_to_playlist()` checks `song.shared_by != added_by_user_id` and calls `create_notification()`, while `rate_song()` commits the rating and returns without any notification branch.

The root cause: Rating persistence and rating notification were not wired together. The service imported `Notification` and had a reusable `create_notification()` helper, but `rate_song()` never called it. Because the route delegates all business logic to the service, there was no later step that could create the missing `song_rated` notification.

Your fix and side-effect check: After the rating is created or updated and committed, I added the same ownership guard used by playlist adds: if the rater is not the original sharer, create a `song_rated` notification for `song.shared_by`. I added regression tests confirming that a friend's rating creates a notification with the expected body and that rating your own song does not notify yourself. The self-rating check is the related behavior most likely to be affected by adding a notification branch.

### Issue #5 - The last song in a playlist never shows up

How I reproduced it: I ran the existing playlist tests. `test_playlist_returns_all_songs` created a playlist with five ordered songs and expected five results, but `get_playlist_songs()` returned four. `test_playlist_returns_songs_in_order` also showed the returned titles ended at "Track 4" instead of including "Track 5".

How I found the root cause: I started from `GET /playlists/<playlist_id>/songs` in `routes/playlists.py`, which calls `services.playlist_service.get_playlist_songs()`. I followed the query and saw that it correctly joined `Song` through `playlist_entries`, filtered by playlist id, and ordered by `playlist_entries.position`. The moment I was confident was the final return line: it converted `songs[:-1]` to dictionaries, which intentionally excludes the last element of the already-correct query result.

The root cause: The function had an off-by-one slicing error at the return step. `songs[:-1]` means "all songs except the final song", so no matter how many songs the playlist contained, the most recently positioned song was dropped after the database query had already fetched it correctly.

Your fix and side-effect check: I changed the return line to iterate over `songs` instead of `songs[:-1]`. I checked the playlist test file, which confirms all songs are returned, the order remains `Track 1` through `Track 5`, and an empty playlist still returns an empty list. That side-effect check matters because removing the slice should not disturb ordering or empty-list behavior.

## Commit History Evidence

`git log --oneline --decorate -10` on `bugfix/mixtape` after the five fixes:

```text
a6a5037 (HEAD -> bugfix/mixtape) fix: return final playlist song
9f8ffbb fix: notify sharers when songs are rated
3f73cba fix: deduplicate song search results
9a3eddc fix: limit listening now feed to today
49f69ca fix: preserve listening streak across Sunday
384afd6 docs: add submission map and AI usage draft
2dfdeaa (origin/main) Add .gitignore file and update README with setup instructions
7b64551 initial commit
```

Regression test added: `tests/test_feed.py` would have caught Issue #2 because it verifies that a previous-night listening event is excluded from the next morning's listening-now feed while same-day listening remains visible. `tests/test_notifications.py` also covers Issue #4 by verifying that rating another user's song creates a `song_rated` notification and self-rating does not.
