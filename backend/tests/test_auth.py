from fastapi.testclient import TestClient
import app.main as auth

client = TestClient(auth.app)

def setup_function():
    auth._users.clear()
    auth._codes.clear()
    auth._attempts.clear()
    auth._login_codes.clear()
    auth._posts.clear()
    auth._post_comments.clear()
    auth._post_likes.clear()
    auth._follows.clear()
    auth._messages.clear()
    auth._saved_posts.clear()
    auth._user_settings.clear()
    auth._blocks.clear()
    auth._mutes.clear()
    auth._reports.clear()
    auth._notifications.clear()
    auth._report_alerted_users.clear()
    auth._report_seq = 0
    auth._notification_seq = 0
    auth._account_codes.clear()
    auth._message_seq = 0
    auth._post_seq = 0
    auth._comment_seq = 0
    auth._send_code = lambda email, code, purpose='': auth._codes.__setitem__("captured-test-code", {"code": code, "email": email})

def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"

def test_registration_verify_login_and_me(monkeypatch):
    sent = {}
    monkeypatch.setattr(auth, "_send_code", lambda email, code, purpose='': sent.update(email=email, code=code))
    payload = {"username": "runner_01", "email": "runner@example.com", "password": "StrongPass!123", "age_confirmed": True, "terms_accepted": True, "privacy_acknowledged": True}
    response = client.post("/api/auth/register", json=payload)
    assert response.status_code == 202
    assert "code" not in response.json()
    verified = client.post("/api/auth/verify", json={"email": payload["email"], "code": sent["code"]})
    assert verified.status_code == 200
    token = verified.json()["access_token"]
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).json()["user"]["username"] == "runner_01"
    login = client.post("/api/auth/login", json={"identifier": payload["email"], "password": payload["password"]})
    assert login.status_code == 202
    assert login.json()["email"] == payload["email"]
    login_code = sent["code"]
    completed = client.post("/api/auth/login/verify", json={"email": payload["email"], "code": login_code})
    assert completed.status_code == 200
    login_token = completed.json()["access_token"]
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {login_token}"}).status_code == 200

def test_posts_likes_comments_and_delete(monkeypatch):
    sent = {}
    monkeypatch.setattr(auth, "_send_code", lambda email, code, purpose='': sent.update(email=email, code=code))
    body = {"username":"poster_01","email":"poster@example.com","password":"StrongPass!123","age_confirmed":True,"terms_accepted":True,"privacy_acknowledged":True}
    client.post("/api/auth/register", json=body)
    verified = client.post("/api/auth/verify", json={"email":body["email"],"code":sent["code"]})
    token = verified.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    created = client.post("/api/posts", json={"title":"첫 FITNOVA 게시물","content":"오늘의 운동 기록","media_type":"image","media_data":"data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNgYGD4DwABBAEAX+XDSwAAAABJRU5ErkJggg==","hashtags":["#운동기록"],"weight":68.5,"sets_count":4,"exercise_name":"벤치프레스","reps":"10회 × 60kg","duration_minutes":45,"workout_notes":"마지막 세트까지 완료"}, headers=headers)
    assert created.status_code == 201
    post_id = created.json()["post"]["id"]
    listed_post = client.get("/api/posts", headers=headers).json()["posts"][0]
    assert listed_post["content"] == "오늘의 운동 기록"
    assert listed_post["media_type"] == "image"
    assert listed_post["title"] == "첫 FITNOVA 게시물"
    assert listed_post["weight"] == 68.5
    assert listed_post["sets_count"] == 4
    assert listed_post["hashtags"] == ["운동기록"]
    assert client.post(f"/api/posts/{post_id}/like", headers=headers).json()["liked"] is True
    comment = client.post(f"/api/posts/{post_id}/comments", json={"content":"멋져요!"}, headers=headers)
    assert comment.status_code == 201
    feed_post = client.get("/api/posts", headers=headers).json()["posts"][0]
    assert feed_post["like_count"] == 1
    assert feed_post["liked_by_me"] is True
    assert feed_post["comments"][0]["content"] == "멋져요!"
    assert client.delete(f"/api/posts/{post_id}", headers=headers).json()["deleted"] is True

def test_wrong_verification_code(monkeypatch):
    monkeypatch.setattr(auth, "_send_code", lambda email, code, purpose='': None)
    client.post("/api/auth/register", json={"username":"runner_02","email":"runner2@example.com","password":"StrongPass!123","age_confirmed":True,"terms_accepted":True,"privacy_acknowledged":True})
    response = client.post("/api/auth/verify", json={"email":"runner2@example.com","code":"111111"})
    assert response.status_code == 400

def test_duplicate_email_rejected(monkeypatch):
    sent = {}
    monkeypatch.setattr(auth, "_send_code", lambda email, code, purpose='': sent.update(code=code))
    body = {"username":"runner_03","email":"runner3@example.com","password":"StrongPass!123","age_confirmed":True,"terms_accepted":True,"privacy_acknowledged":True}
    client.post("/api/auth/register", json=body)
    client.post("/api/auth/verify", json={"email":body["email"],"code":sent["code"]})
    response = client.post("/api/auth/register", json={"username":"runner_04","email":body["email"],"password":"StrongPass!123","age_confirmed":True,"terms_accepted":True,"privacy_acknowledged":True})
    assert response.status_code == 409


def _verified_user(username, email, sent):
    body = {"username": username, "email": email, "password": "StrongPass!123", "age_confirmed": True, "terms_accepted": True, "privacy_acknowledged": True}
    registered = client.post("/api/auth/register", json=body)
    assert registered.status_code == 202
    verified = client.post("/api/auth/verify", json={"email": email, "code": sent["code"]})
    assert verified.status_code == 200
    return verified.json()["access_token"]

def test_post_owner_comment_moderation_and_verified_master_actions(monkeypatch):
    monkeypatch.setattr(auth, "_MASTER_EMAIL", "fitnova@naver.com")
    sent = {}
    monkeypatch.setattr(auth, "_send_code", lambda email, code, purpose='': sent.update(email=email, code=code))
    owner = _verified_user("owner_user", "owner@example.com", sent)
    commenter = _verified_user("comment_user", "commenter@example.com", sent)
    master = _verified_user("master_user", "FITNOVA@NAVER.COM", sent)
    owner_headers = {"Authorization": f"Bearer {owner}"}
    commenter_headers = {"Authorization": f"Bearer {commenter}"}
    master_headers = {"Authorization": f"Bearer {master}"}
    post = client.post("/api/posts", headers=owner_headers, json={
        "title": "Owner post", "content": "Workout", "media_type": "image",
        "media_data": "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNgYGD4DwABBAEAX+XDSwAAAABJRU5ErkJggg==", "hashtags": []
    }).json()["post"]
    comment = client.post(f"/api/posts/{post['id']}/comments", headers=commenter_headers, json={"content": "Nice work"}).json()["comment"]
    assert client.delete(f"/api/posts/{post['id']}/comments/{comment['id']}", headers=owner_headers).status_code == 200

    assert client.get("/api/auth/me", headers=master_headers).json()["user"]["is_master"] is True
    assert client.post(f"/api/posts/{post['id']}/pin", headers=owner_headers).status_code == 403
    assert client.post(f"/api/posts/{post['id']}/pin", headers=master_headers).json()["pinned"] is True
    feed = client.get("/api/posts", headers=owner_headers).json()["posts"]
    assert feed[0]["id"] == post["id"] and feed[0]["pinned"] is True
    assert client.delete(f"/api/posts/{post['id']}", headers=master_headers).json()["deleted"] is True

    assert client.post("/api/users/comment_user/suspend", headers=master_headers).json()["suspended"] is True
    assert client.get("/api/auth/me", headers=commenter_headers).status_code == 403
    assert client.post("/api/users/comment_user/suspend", headers=master_headers).json()["suspended"] is False

def test_hashtag_search_follow_profile_and_direct_messages(monkeypatch):
    sent = {}
    monkeypatch.setattr(auth, "_send_code", lambda email, code, purpose='': sent.update(email=email, code=code))
    token_a = _verified_user("member_a", "membera@example.com", sent)
    token_b = _verified_user("member_b", "memberb@example.com", sent)
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    created = client.post("/api/posts", headers=headers_b, json={
        "title": "오늘의 하체 운동", "content": "스쿼트 기록", "media_type": "image",
        "media_data": "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNgYGD4DwABBAEAX+XDSwAAAABJRU5ErkJggg==", "hashtags": ["#하체", "#스쿼트"]
    })
    assert created.status_code == 201
    searched = client.get("/api/posts?hashtag=%23%ED%95%98%EC%B2%B4", headers=headers_a)
    assert searched.status_code == 200
    assert len(searched.json()["posts"]) == 1
    assert searched.json()["posts"][0]["author_username"] == "member_b"

    profile = client.get("/api/users/member_b", headers=headers_a)
    assert profile.status_code == 200
    assert profile.json()["profile"]["following_by_me"] is False
    followed = client.post("/api/users/member_b/follow", headers=headers_a)
    assert followed.status_code == 200
    assert followed.json()["following"] is True
    assert followed.json()["profile"]["follower_count"] == 1
    unfollowed = client.post("/api/users/member_b/follow", headers=headers_a)
    assert unfollowed.json()["following"] is False

    sent_message = client.post("/api/messages/member_b", headers=headers_a, json={"content": "오늘 운동 멋져요!"})
    assert sent_message.status_code == 201
    assert sent_message.json()["message"]["content"] == "오늘 운동 멋져요!"
    conversation = client.get("/api/messages/member_a", headers=headers_b)
    assert conversation.status_code == 200
    assert conversation.json()["messages"][0]["sender_username"] == "member_a"
    threads = client.get("/api/messages", headers=headers_b)
    assert threads.status_code == 200
    assert threads.json()["threads"][0]["username"] == "member_a"

def test_auth_token_has_no_expiry_until_logout(monkeypatch):
    sent = {}
    monkeypatch.setattr(auth, "_send_code", lambda email, code, purpose='': sent.update(email=email, code=code))
    token = _verified_user("long_session", "longsession@example.com", sent)
    payload = auth.jwt.decode(token, auth._SECRET, algorithms=["HS256"])
    assert "exp" not in payload
    assert payload["sub"] == "long_session"


def test_saved_posts_account_settings_email_password_and_message_privacy(monkeypatch):
    sent = {}
    monkeypatch.setattr(auth, "_send_code", lambda email, code, purpose='': sent.update(email=email, code=code))
    token_a = _verified_user("settings_a", "settingsa@example.com", sent)
    token_b = _verified_user("settings_b", "settingsb@example.com", sent)
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}
    post = client.post("/api/posts", headers=headers_a, json={
        "title":"저장 테스트", "content":"저장할 게시물", "media_type":"image",
        "media_data":"data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNgYGD4DwABBAEAX+XDSwAAAABJRU5ErkJggg==", "hashtags":["#저장"]
    })
    assert post.status_code == 201
    pid = post.json()["post"]["id"]
    assert client.post(f"/api/posts/{pid}/save", headers=headers_b).json()["saved"] is True
    assert client.get("/api/saved-posts", headers=headers_b).json()["posts"][0]["id"] == pid
    prefs = client.patch("/api/account/settings", headers=headers_b, json={
        "private_account": True, "allow_messages_from": "following",
        "show_activity": False, "show_workout_details": False
    })
    assert prefs.status_code == 200
    assert prefs.json()["settings"]["allow_messages_from"] == "following"
    blocked = client.post("/api/messages/settings_b", headers=headers_a, json={"content":"안녕하세요"})
    assert blocked.status_code == 403
    client.post("/api/users/settings_a/follow", headers=headers_b)
    allowed = client.post("/api/messages/settings_b", headers=headers_a, json={"content":"이제 보낼 수 있나요?"})
    assert allowed.status_code == 201

    requested = client.post("/api/account/password/request-code", headers=headers_a)
    assert requested.status_code == 202
    changed = client.post("/api/account/password/confirm", headers=headers_a, json={
        "code": sent["code"], "new_password":"NewStrongPass!456"
    })
    assert changed.status_code == 200
    assert auth._password_hash.verify("NewStrongPass!456", auth._users["settings_a"]["password_hash"])
    assert client.get("/api/account/settings", headers=headers_a).status_code == 401
    relogin = client.post("/api/auth/login", json={"identifier":"settings_a", "password":"NewStrongPass!456"})
    assert relogin.status_code == 202
    relogin_verified = client.post("/api/auth/login/verify", json={"email":"settingsa@example.com", "code":sent["code"]})
    assert relogin_verified.status_code == 200
    headers_a = {"Authorization": f"Bearer {relogin_verified.json()['access_token']}"}

    requested_email = client.post("/api/account/email/request-code", headers=headers_a, json={"email":"newsettingsa@example.com"})
    assert requested_email.status_code == 202
    changed_email = client.post("/api/account/email/confirm", headers=headers_a, json={
        "email":"newsettingsa@example.com", "code":sent["code"]
    })
    assert changed_email.status_code == 200
    assert client.get("/api/account/settings", headers=headers_a).json()["email"] == "newsettingsa@example.com"


def test_account_deletion_deactivates_account_for_grace_period(monkeypatch):
    sent = {}
    monkeypatch.setattr(auth, "_send_code", lambda email, code, purpose='': sent.update(email=email, code=code))
    token = _verified_user("delete_me", "deleteme@example.com", sent)
    headers = {"Authorization": f"Bearer {token}"}
    response = client.delete("/api/account", headers=headers)
    assert response.status_code == 200
    assert response.json()["deleted"] is False
    assert client.get("/api/account/settings", headers=headers).status_code == 401
    assert "delete_me" in auth._users
    auth._users["delete_me"]["deletion_requested_at"] = (auth.datetime.now(auth.timezone.utc) - auth.timedelta(days=31)).isoformat()
    auth._purge_expired_accounts()
    assert "delete_me" not in auth._users


def test_branded_security_email_template():
    html = auth._verification_email_html("482913")
    plain = auth._verification_email_text("482913")
    assert "FITNOVA" in html
    assert "#b7ff36" in html
    assert "482913" in html
    assert "10분 동안" in html
    assert "482913" in plain
    assert "10분 동안 유효합니다." in plain


def test_hashtag_search_matches_visible_caption_and_video_and_normalizes_case(monkeypatch):
    sent = {}
    monkeypatch.setattr(auth, "_send_code", lambda email, code, purpose='': sent.update(email=email, code=code))
    token_a = _verified_user("search_viewer", "searchviewer@example.com", sent)
    token_b = _verified_user("search_creator", "searchcreator@example.com", sent)
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    created = client.post("/api/posts", headers=headers_b, json={
        "title": "저녁 러닝",
        "content": "오늘은 #러닝 기록! 다음에는 #하체운동, 도 할 예정.",
        "media_type": "video",
        "media_data": "data:video/mp4;base64,AAAAGGZ0eXBpc29tAAACAGlzb21pc28y",
        "media_duration_seconds": 60,
        "hashtags": []
    })
    assert created.status_code == 201
    post = created.json()["post"]
    assert "러닝" in post["hashtags"]
    assert "하체운동" in post["hashtags"]

    search_caption = client.get("/api/posts?hashtag=%23%EB%9F%AC%EB%8B%9D", headers=headers_a)
    assert search_caption.status_code == 200
    assert any(p["id"] == post["id"] and p["media_type"] == "video" for p in search_caption.json()["posts"])

    search_tag = client.get("/api/posts?hashtag=%23%ED%95%98%EC%B2%B4%EC%9A%B4%EB%8F%99", headers=headers_a)
    assert search_tag.status_code == 200
    assert any(p["id"] == post["id"] for p in search_tag.json()["posts"])


def test_video_post_requires_duration_and_rejects_over_one_minute(monkeypatch):
    sent = {}
    monkeypatch.setattr(auth, "_send_code", lambda email, code, purpose='': sent.update(email=email, code=code))
    token = _verified_user("video_user", "videouser@example.com", sent)
    headers = {"Authorization": f"Bearer {token}"}
    base = {"title": "운동 영상", "content": "오늘 운동", "media_type": "video", "media_data": "data:video/mp4;base64,AAAAGGZ0eXBpc29tAAACAGlzb21pc28y"}
    missing = client.post("/api/posts", headers=headers, json=base)
    assert missing.status_code == 422
    too_long = client.post("/api/posts", headers=headers, json={**base, "media_duration_seconds": 61})
    assert too_long.status_code == 422
    valid = client.post("/api/posts", headers=headers, json={**base, "media_duration_seconds": 60})
    assert valid.status_code == 201
    assert valid.json()["post"]["media_duration_seconds"] == 60



def test_in_memory_hashtag_search_paginates_after_filtering(monkeypatch):
    sent = {}
    monkeypatch.setattr(auth, "_send_code", lambda email, code, purpose='': sent.update(email=email, code=code))
    token = _verified_user("search_page_user", "searchpage@example.com", sent)
    headers = {"Authorization": f"Bearer {token}"}
    # Put the matching post behind a full page of newer, unrelated posts.
    matching = client.post("/api/posts", headers=headers, json={
        "title": "오래된 러닝 기록", "content": "아침 #러닝", "media_type": "image",
        "media_data": "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNgYGD4DwABBAEAX+XDSwAAAABJRU5ErkJggg==", "hashtags": ["러닝"]
    })
    assert matching.status_code == 201
    matching_id = matching.json()["post"]["id"]
    for index in range(18):
        created = client.post("/api/posts", headers=headers, json={
            "title": f"일반 기록 {index}", "content": "일반 운동 기록", "media_type": "image",
            "media_data": "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNgYGD4DwABBAEAX+XDSwAAAABJRU5ErkJggg==", "hashtags": []
        })
        assert created.status_code == 201
    first_page = client.get("/api/posts?hashtag=러닝&limit=15&offset=0", headers=headers)
    assert first_page.status_code == 200
    assert any(post["id"] == matching_id for post in first_page.json()["posts"])


def test_post_owner_can_delete_comments_and_other_users_cannot(monkeypatch):
    sent = {}
    monkeypatch.setattr(auth, "_send_code", lambda email, code, purpose='': sent.update(email=email, code=code))
    token_a = _verified_user("comment_owner", "commentowner@example.com", sent)
    token_b = _verified_user("comment_other", "commentother@example.com", sent)
    token_c = _verified_user("comment_outsider", "commentoutsider@example.com", sent)
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}
    headers_c = {"Authorization": f"Bearer {token_c}"}
    post = client.post("/api/posts", headers=headers_a, json={
        "title": "운동 기록", "content": "오늘 운동 완료", "media_type": "image",
        "media_data": "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNgYGD4DwABBAEAX+XDSwAAAABJRU5ErkJggg==", "hashtags": []
    }).json()["post"]
    comment = client.post(f"/api/posts/{post['id']}/comments", headers=headers_b, json={"content": "좋은 기록!"}).json()["comment"]
    forbidden = client.delete(f"/api/posts/{post['id']}/comments/{comment['id']}", headers=headers_c)
    assert forbidden.status_code == 403
    deleted = client.delete(f"/api/posts/{post['id']}/comments/{comment['id']}", headers=headers_a)
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True
    comments = client.get("/api/posts", headers=headers_a).json()["posts"][0]["comments"]
    assert all(item["id"] != comment["id"] for item in comments)


def test_profanity_and_sexual_content_blocked_server_side(monkeypatch):
    sent = {}
    monkeypatch.setattr(auth, "_send_code", lambda email, code, purpose='': sent.update(email=email, code=code))
    token = _verified_user("safe_user", "safeuser@example.com", sent)
    headers = {"Authorization": f"Bearer {token}"}
    base = {"title": "운동 기록", "content": "오늘 운동 완료", "media_type": "image",
            "media_data": "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNgYGD4DwABBAEAX+XDSwAAAABJRU5ErkJggg==", "hashtags": []}
    bad_post = client.post("/api/posts", headers=headers, json={**base, "content": "씨 발 진짜"})
    assert bad_post.status_code == 422
    post = client.post("/api/posts", headers=headers, json=base)
    assert post.status_code == 201
    bad_comment = client.post(f"/api/posts/{post.json()['post']['id']}/comments", headers=headers, json={"content": "야동 보고 싶다"})
    assert bad_comment.status_code == 422
    assert auth._moderation_normalize("씨 발") == "씨발"


def test_post_feed_defers_media_payload_until_media_endpoint(monkeypatch):
    sent = {}
    monkeypatch.setattr(auth, "_send_code", lambda email, code, purpose='': sent.update(email=email, code=code))
    token = _verified_user("media_user", "mediauser@example.com", sent)
    headers = {"Authorization": f"Bearer {token}"}
    created = client.post("/api/posts", headers=headers, json={
        "title": "미디어 지연 로딩", "content": "게시물 본문", "media_type": "image",
        "media_data": "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNgYGD4DwABBAEAX+XDSwAAAABJRU5ErkJggg==", "hashtags": []
    })
    pid = created.json()["post"]["id"]
    feed = client.get("/api/posts", headers=headers).json()["posts"][0]
    assert "media_data" not in feed
    assert client.get(f"/api/posts/{pid}/media", headers=headers).json()["media_data"].startswith("data:image/png")

def test_duplicate_display_names_are_allowed_but_usernames_are_unique(monkeypatch):
    sent = {}
    monkeypatch.setattr(auth, "_send_code", lambda email, code, purpose='': sent.update(email=email, code=code))

    first = {"name": "민준", "username": "minjun_01", "email": "minjun01@example.com", "password": "StrongPass!123", "age_confirmed": True, "terms_accepted": True, "privacy_acknowledged": True}
    first_response = client.post("/api/auth/register", json=first)
    assert first_response.status_code == 202
    first_verified = client.post("/api/auth/verify", json={"email": first["email"], "code": sent["code"]})
    assert first_verified.status_code == 200
    assert first_verified.json()["user"]["name"] == "민준"

    second = {"name": "민준", "username": "minjun_02", "email": "minjun02@example.com", "password": "StrongPass!123", "age_confirmed": True, "terms_accepted": True, "privacy_acknowledged": True}
    second_response = client.post("/api/auth/register", json=second)
    assert second_response.status_code == 202
    second_verified = client.post("/api/auth/verify", json={"email": second["email"], "code": sent["code"]})
    assert second_verified.status_code == 200
    assert second_verified.json()["user"]["name"] == "민준"

    duplicate_username = client.post("/api/auth/register", json={
        "name": "다른 이름", "username": "minjun_01", "email": "minjun03@example.com",
        "password": "StrongPass!123", "age_confirmed": True, "terms_accepted": True, "privacy_acknowledged": True
    })
    assert duplicate_username.status_code == 409



def test_binary_video_upload_and_raw_media_delivery(monkeypatch, tmp_path):
    import imageio_ffmpeg
    import subprocess

    sent = {}
    monkeypatch.setattr(auth, "_send_code", lambda email, code, purpose='': sent.update(email=email, code=code))
    # Generate a real, short MP4 fixture. The old fixture was only an ftyp header,
    # so the newly-added transcoder correctly rejected it as malformed.
    sample_path = tmp_path / "sample.mp4"
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    generated = subprocess.run(
        [
            ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", "color=c=black:s=160x120:d=1",
            "-frames:v", "8", "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", str(sample_path),
        ],
        capture_output=True,
        check=False,
        timeout=30,
    )
    assert generated.returncode == 0, generated.stderr.decode("utf-8", "ignore")
    sample_video = sample_path.read_bytes()
    body = {"username":"video_user","email":"video@example.com","password":"StrongPass!123","age_confirmed":True,"terms_accepted":True,"privacy_acknowledged":True}
    registered = client.post("/api/auth/register", json=body)
    assert registered.status_code == 202
    verified = client.post("/api/auth/verify", json={"email":body["email"],"code":sent["code"]})
    assert verified.status_code == 200
    headers = {"Authorization": f"Bearer {verified.json()['access_token']}"}
    created = client.post(
        "/api/posts/upload",
        headers=headers,
        data={
            "title":"테스트 영상",
            "content":"바이너리 업로드 확인",
            "media_type":"video",
            "media_duration_seconds":"5",
            "hashtags":"[\"운동\"]",
        },
        files={"media":("sample.mp4", sample_video, "video/mp4")},
    )
    assert created.status_code == 201, created.text
    post_id = created.json()["post"]["id"]
    raw = client.get(f"/api/posts/{post_id}/media/file", headers=headers)
    assert raw.status_code == 200
    assert raw.headers["content-type"].startswith("video/mp4")
    assert raw.content != sample_video
    assert raw.content[4:8] == b"ftyp"
    playback = client.get(f"/api/posts/{post_id}/media/playback", headers=headers)
    assert playback.status_code == 200
    stream = client.get(playback.json()["url"], headers={"Range":"bytes=0-4"})
    assert stream.status_code == 206
    assert stream.content == raw.content[:5]
    assert stream.headers["content-range"].startswith("bytes 0-4/")
    assert stream.headers["accept-ranges"] == "bytes"


def test_account_safety_lists_can_unblock_and_unmute(monkeypatch):
    sent = {}
    monkeypatch.setattr(auth, "_send_code", lambda email, code, purpose='': sent.update(email=email, code=code))

    def create_verified_user(username, email):
        payload = {"username": username, "email": email, "password": "StrongPass!123", "age_confirmed": True, "terms_accepted": True, "privacy_acknowledged": True}
        response = client.post("/api/auth/register", json=payload)
        assert response.status_code == 202
        verified = client.post("/api/auth/verify", json={"email": email, "code": sent["code"]})
        assert verified.status_code == 200
        return {"Authorization": f"Bearer {verified.json()['access_token']}"}

    owner_headers = create_verified_user("safety_owner", "safety_owner@example.com")
    create_verified_user("safety_target", "safety_target@example.com")
    assert client.post("/api/users/safety_target/block", headers=owner_headers).status_code == 200
    assert client.post("/api/users/safety_target/mute", headers=owner_headers).status_code == 200

    lists = client.get("/api/account/safety", headers=owner_headers)
    assert lists.status_code == 200
    assert lists.json()["blocked_users"] == ["safety_target"]
    assert lists.json()["muted_users"] == ["safety_target"]

    assert client.post("/api/users/safety_target/block", headers=owner_headers).json()["blocked"] is False
    assert client.post("/api/users/safety_target/mute", headers=owner_headers).json()["muted"] is False
    lists = client.get("/api/account/safety", headers=owner_headers).json()
    assert lists["blocked_users"] == []
    assert lists["muted_users"] == []


def test_registration_requires_minimum_age_confirmation(monkeypatch):
    monkeypatch.setattr(auth, "_send_code", lambda email, code, purpose='': None)
    base = {"username": "agecheck_01", "email": "agecheck@example.com", "password": "StrongPass!123"}
    missing = client.post("/api/auth/register", json=base)
    assert missing.status_code == 422
    assert "14세 이상" in missing.json()["detail"]
    under_confirmed = client.post("/api/auth/register", json={**base, "age_confirmed": False})
    assert under_confirmed.status_code == 422
    missing_legal = client.post("/api/auth/register", json={**base, "age_confirmed": True})
    assert missing_legal.status_code == 422
    accepted = client.post("/api/auth/register", json={**base, "age_confirmed": True, "terms_accepted": True, "privacy_acknowledged": True})
    assert accepted.status_code == 202



def test_master_is_alerted_once_after_five_reports_for_same_account(monkeypatch):
    monkeypatch.setattr(auth, "_MASTER_EMAIL", "fitnova@naver.com")
    sent = {}
    pushes = []
    monkeypatch.setattr(auth, "_send_code", lambda email, code, purpose='': sent.update(email=email, code=code))
    monkeypatch.setattr(auth, "_rate_limit", lambda key, limit=8, window=900: None)
    monkeypatch.setattr(auth, "_send_push", lambda username, title, body, data=None: pushes.append({
        "username": username, "title": title, "body": body, "data": data or {}
    }))
    auth._reports.clear()
    auth._notifications.clear()
    auth._report_alerted_users.clear()

    master_token = _verified_user("master_user", "fitnova@naver.com", sent)
    _verified_user("flagged_user", "flagged@example.com", sent)
    master_headers = {"Authorization": f"Bearer {master_token}"}

    for index in range(5):
        token = _verified_user(f"reporter_{index}", f"reporter{index}@example.com", sent)
        response = client.post(
            "/api/reports",
            headers={"Authorization": f"Bearer {token}"},
            json={"target_type": "user", "target_id": "flagged_user", "reason": "부적절한 계정"},
        )
        assert response.status_code == 201

    alerts = [
        item for item in auth._notifications
        if item["recipient_username"] == "master_user" and item["kind"] == "report_threshold"
    ]
    assert len(alerts) == 1
    assert "@flagged_user" in alerts[0]["message"]
    assert len(pushes) == 1
    assert pushes[0]["username"] == "master_user"
    assert pushes[0]["data"]["username"] == "flagged_user"

    master_reports = client.get("/api/admin/reports?status=open", headers=master_headers)
    assert master_reports.status_code == 200
    assert len(master_reports.json()["reports"]) == 5
    report_id = master_reports.json()["reports"][0]["id"]
    reviewed = client.patch(
        f"/api/admin/reports/{report_id}",
        headers=master_headers,
        json={"status": "reviewed"},
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["report"]["status"] == "reviewed"

    sixth_token = _verified_user("reporter_5", "reporter5@example.com", sent)
    sixth = client.post(
        "/api/reports",
        headers={"Authorization": f"Bearer {sixth_token}"},
        json={"target_type": "user", "target_id": "flagged_user", "reason": "부적절한 계정"},
    )
    assert sixth.status_code == 201
    assert len([
        item for item in auth._notifications
        if item["recipient_username"] == "master_user" and item["kind"] == "report_threshold"
    ]) == 1
    assert len(pushes) == 1


def test_english_locale_support():
    import re
    from fastapi import HTTPException

    # Locale header reaches request handlers.
    @auth.app.get("/_locale_probe")
    def _locale_probe():
        return {"locale": auth._request_locale.get()}

    assert client.get("/_locale_probe").json()["locale"] == "ko"
    assert client.get("/_locale_probe", headers={"X-App-Locale": "en-US"}).json()["locale"] == "en"

    # English verification mail leaves no Korean text behind.
    for ko, en in auth._EN_PURPOSE.items():
        html = auth._en_email_html(auth._verification_email_html("123456", en))
        assert not re.search(r"[가-힣]", html), ko
        assert "123456" in html and en in html

    # Push templates translate for English devices only.
    assert auth._push_text("새 좋아요", "@kim님이 게시물에 좋아요를 눌렀습니다.", "en") == ("New like", "@kim liked your post.")
    assert auth._push_text("새 좋아요", "@kim님이 게시물에 좋아요를 눌렀습니다.", "ko")[0] == "새 좋아요"
    assert auth._push_text("새 메시지", "@kim: hello", "en") == ("New message", "@kim: hello")

    # English profanity is filtered; ordinary text and similar words are not.
    for bad in ("this is bullshit", "F.U.C.K you", "what a bitch"):
        try:
            auth._validate_community_text(bad)
        except HTTPException as exc:
            assert exc.status_code == 422
        else:
            raise AssertionError(bad)
    auth._validate_community_text("Great leg day, new class record!", "Scunthorpe assassin")


def test_media_upload_rejects_mime_spoofing_and_svg(monkeypatch):
    sent = {}
    monkeypatch.setattr(auth, "_send_code", lambda email, code, purpose='': sent.update(email=email, code=code))
    token = _verified_user("media_guard", "mediaguard@example.com", sent)
    headers = {"Authorization": f"Bearer {token}"}

    spoofed = client.post(
        "/api/posts/upload",
        headers=headers,
        data={"title":"spoof", "content":"test", "media_type":"image", "hashtags":"[]"},
        files={"media":("photo.png", b"<html>not an image</html>", "image/png")},
    )
    assert spoofed.status_code == 415

    svg = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
    svg_response = client.post(
        "/api/posts/upload",
        headers=headers,
        data={"title":"svg", "content":"test", "media_type":"image", "hashtags":"[]"},
        files={"media":("photo.svg", svg, "image/svg+xml")},
    )
    assert svg_response.status_code == 415

    direct_spoof = client.post("/api/posts", headers=headers, json={
        "title":"spoof", "content":"test", "media_type":"image",
        "media_data":"data:image/png;base64," + __import__("base64").b64encode(b"not a png").decode(),
        "hashtags":[]
    })
    assert direct_spoof.status_code == 415


def test_dm_push_notification_does_not_expose_message_text(monkeypatch):
    sent = {}
    pushes = []
    monkeypatch.setattr(auth, "_send_code", lambda email, code, purpose='': sent.update(email=email, code=code))
    monkeypatch.setattr(auth, "_send_push", lambda username, title, body, data=None: pushes.append((username, title, body, data or {})))
    sender = _verified_user("privacy_sender", "privacysender@example.com", sent)
    receiver = _verified_user("privacy_receiver", "privacyreceiver@example.com", sent)
    headers = {"Authorization": f"Bearer {sender}"}
    secret_message = "THIS IS A PRIVATE MESSAGE 834921"
    response = client.post("/api/messages/privacy_receiver", headers=headers, json={"content":secret_message})
    assert response.status_code == 201
    assert len(pushes) == 1
    assert secret_message not in pushes[0][2]
    assert pushes[0][2] == "새 메시지가 도착했습니다."


def test_admin_access_is_disabled_without_server_master_email(monkeypatch):
    monkeypatch.setattr(auth, "_MASTER_EMAIL", "")
    assert auth._is_master({"verified": True, "email": "fitnova@naver.com"}) is False
    monkeypatch.setattr(auth, "_MASTER_EMAIL", "fitnova@naver.com")
    assert auth._is_master({"verified": True, "email": "fitnova@naver.com"}) is True
    assert auth._is_master({"verified": False, "email": "fitnova@naver.com"}) is False
    assert auth._is_master({"verified": True, "email": "attacker@example.com"}) is False


def test_explicit_logout_revokes_server_session(monkeypatch):
    sent = {}
    monkeypatch.setattr(auth, "_send_code", lambda email, code, purpose='': sent.update(email=email, code=code))
    token = _verified_user("logout_guard", "logoutguard@example.com", sent)
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/auth/me", headers=headers).status_code == 200
    logged_out = client.post("/api/auth/logout", headers=headers)
    assert logged_out.status_code == 200
    assert logged_out.json()["logged_out"] is True
    assert client.get("/api/auth/me", headers=headers).status_code == 401


def test_private_post_and_media_are_not_visible_to_non_followers(monkeypatch):
    sent = {}
    monkeypatch.setattr(auth, "_send_code", lambda email, code, purpose='': sent.update(email=email, code=code))
    owner_token = _verified_user("private_owner", "privateowner@example.com", sent)
    owner_headers = {"Authorization": f"Bearer {owner_token}"}
    viewer_token = _verified_user("private_viewer", "privateviewer@example.com", sent)
    viewer_headers = {"Authorization": f"Bearer {viewer_token}"}
    settings = client.patch("/api/account/settings", headers=owner_headers, json={"private_account": True})
    assert settings.status_code == 200
    created = client.post("/api/posts", headers=owner_headers, json={
        "title":"Private workout", "content":"Only followers should see this",
        "media_type":"image",
        "media_data":"data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNgYGD4DwABBAEAX+XDSwAAAABJRU5ErkJggg==",
        "hashtags":[]
    })
    assert created.status_code == 201
    post_id = created.json()["post"]["id"]
    assert all(p["id"] != post_id for p in client.get("/api/posts", headers=viewer_headers).json()["posts"])
    assert client.get(f"/api/users/private_owner/posts", headers=viewer_headers).status_code == 404
    assert client.get(f"/api/posts/{post_id}/media", headers=viewer_headers).status_code == 404
    assert client.get(f"/api/posts/{post_id}/media/file", headers=viewer_headers).status_code == 404
    assert client.post(f"/api/users/private_owner/follow", headers=viewer_headers).status_code == 200
    assert any(p["id"] == post_id for p in client.get("/api/posts", headers=viewer_headers).json()["posts"])
    assert client.get(f"/api/posts/{post_id}/media", headers=viewer_headers).status_code == 200


def test_direct_messages_are_isolated_between_accounts(monkeypatch):
    sent = {}
    monkeypatch.setattr(auth, "_send_code", lambda email, code, purpose='': sent.update(email=email, code=code))
    a_token = _verified_user("dm_owner_a", "dmownera@example.com", sent)
    a_headers = {"Authorization": f"Bearer {a_token}"}
    b_token = _verified_user("dm_owner_b", "dmownerb@example.com", sent)
    b_headers = {"Authorization": f"Bearer {b_token}"}
    c_token = _verified_user("dm_unrelated_c", "dmunrelatedc@example.com", sent)
    c_headers = {"Authorization": f"Bearer {c_token}"}
    secret = "DM PRIVATE DATA 918273"
    sent_message = client.post("/api/messages/dm_owner_b", headers=a_headers, json={"content":secret})
    assert sent_message.status_code == 201
    assert secret in [m["content"] for m in client.get("/api/messages/dm_owner_a", headers=b_headers).json()["messages"]]
    assert secret not in [m["content"] for m in client.get("/api/messages/dm_owner_a", headers=c_headers).json()["messages"]]
    assert all(t["username"] != "dm_owner_a" for t in client.get("/api/messages", headers=c_headers).json()["threads"])
