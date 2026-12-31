from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import unittest
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import TypeDecorator, create_engine, select
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

API_ROOT = Path(__file__).resolve().parents[1]
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

# Allow PostgreSQL UUID columns to compile and round-trip cleanly in in-memory SQLite tests.
@compiles(PG_UUID, "sqlite")
def _compile_pg_uuid_sqlite(_type, _compiler, **_kw) -> str:
    return "CHAR(36)"


_orig_uuid_bind = PG_UUID.bind_processor
_orig_uuid_result = PG_UUID.result_processor


def _sqlite_bind_processor(self, dialect):
    if dialect.name == "sqlite":
        def process(value):
            if value is None:
                return None
            return str(value)
        return process
    return _orig_uuid_bind(self, dialect)


def _sqlite_result_processor(self, dialect, coltype):
    if dialect.name == "sqlite":
        def process(value):
            if value is None:
                return None
            return UUID(value) if not isinstance(value, UUID) else value
        return process
    return _orig_uuid_result(self, dialect, coltype)


PG_UUID.bind_processor = _sqlite_bind_processor  # type: ignore[method-assign]
PG_UUID.result_processor = _sqlite_result_processor  # type: ignore[method-assign]

from app.core.config import Settings, get_settings
from app.core.database import Base, get_db
from app.core.security import (
    TokenValidationError,
    auth_rate_limiter,
    create_access_token,
    decode_access_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from app.main import create_app
from app.core.errors import ApiError
from app.modules.auth.models import AuthSession, User
from app.modules.auth.service import promote_user_to_platform_admin
from app.modules.clips import models as _clips_models  # noqa: F401
from app.modules.highlights import models as _highlights_models  # noqa: F401
from app.modules.media.models import Media
from app.modules.workspaces.models import Workspace, WorkspaceMembership


def _make_test_settings(**overrides) -> Settings:
    defaults = dict(
        app_env="development",
        allow_dev_identity=False,
        dev_workspace_id=None,
        dev_user_id=None,
        jwt_secret_key="test-secret-key-at-least-32-bytes-long",
        access_token_expire_minutes=15,
        refresh_token_expire_days=14,
        auth_rate_limit_max_attempts=100,
        auth_rate_limit_window_seconds=60,
    )
    defaults.update(overrides)
    return Settings(**defaults)


class AuthWorkspacesRbacTests(unittest.TestCase):
    def setUp(self) -> None:
        auth_rate_limiter.reset()
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.SessionLocal = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)
        self.settings = _make_test_settings()

        self.app = create_app()

        def override_get_db():
            db = self.SessionLocal()
            try:
                yield db
            finally:
                db.close()

        self.app.dependency_overrides[get_db] = override_get_db
        self.app.dependency_overrides[get_settings] = lambda: self.settings
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        self.app.dependency_overrides.clear()
        Base.metadata.drop_all(self.engine)
        self.engine.dispose()

    def test_password_hashing_and_jwt_validation(self) -> None:
        pw_hash = hash_password("SuperSecret123!")
        self.assertTrue(verify_password("SuperSecret123!", pw_hash))
        self.assertFalse(verify_password("WrongPassword", pw_hash))
        self.assertFalse(verify_password("", pw_hash))

        uid, wid = uuid4(), uuid4()
        token = create_access_token(
            user_id=uid,
            workspace_id=wid,
            platform_role="creator",
            workspace_role="owner",
            settings=self.settings,
        )
        claims = decode_access_token(token, self.settings)
        self.assertEqual(claims["sub"], str(uid))
        self.assertEqual(claims["wid"], str(wid))
        self.assertEqual(claims["type"], "access")

        expired = create_access_token(
            user_id=uid,
            workspace_id=wid,
            platform_role="creator",
            workspace_role="owner",
            settings=self.settings,
            expires_minutes=-1,
        )
        with self.assertRaises(TokenValidationError) as exp_ctx:
            decode_access_token(expired, self.settings)
        self.assertEqual(exp_ctx.exception.code, "TOKEN_EXPIRED")

        with self.assertRaises(TokenValidationError) as mal_ctx:
            decode_access_token("not.a.valid.jwt", self.settings)
        self.assertEqual(mal_ctx.exception.code, "INVALID_TOKEN")

        wrong_secret = _make_test_settings(jwt_secret_key="different-secret-key-32-bytes-long!!")
        with self.assertRaises(TokenValidationError):
            decode_access_token(token, wrong_secret)

    def test_register_creates_user_workspace_membership_atomically_and_rejects_duplicate(self) -> None:
        res = self.client.post(
            "/api/v1/auth/register",
            json={
                "email": "  Creator@Example.COM ",
                "password": "StrongPassword123",
                "display_name": "Alex Creator",
                "workspace_name": "Alex Studio",
            },
        )
        self.assertEqual(res.status_code, 201)
        body = res.json()
        self.assertEqual(body["user"]["email"], "creator@example.com")
        self.assertEqual(body["user"]["platform_role"], "creator")
        self.assertEqual(body["workspace"]["name"], "Alex Studio")
        self.assertEqual(body["workspace"]["workspace_role"], "owner")
        self.assertNotIn("password_hash", body["user"])
        self.assertIn("kureator_access_token", res.cookies)
        self.assertIn("kureator_refresh_token", res.cookies)
        self.assertIn("kureator_csrf_token", res.cookies)

        with self.SessionLocal() as db:
            user = db.execute(select(User)).scalar_one()
            ws = db.execute(select(Workspace)).scalar_one()
            mem = db.execute(select(WorkspaceMembership)).scalar_one()
            sess = db.execute(select(AuthSession)).scalar_one()
            self.assertEqual(ws.owner_user_id, user.id)
            self.assertEqual(mem.workspace_id, ws.id)
            self.assertEqual(mem.user_id, user.id)
            self.assertEqual(mem.workspace_role, "owner")
            self.assertEqual(
                sess.refresh_token_hash,
                hash_refresh_token(res.cookies["kureator_refresh_token"]),
            )

        dup = self.client.post(
            "/api/v1/auth/register",
            json={
                "email": "creator@example.com",
                "password": "StrongPassword123",
                "display_name": "Duplicate",
            },
        )
        self.assertEqual(dup.status_code, 409)
        self.assertEqual(dup.json()["error"]["code"], "EMAIL_ALREADY_REGISTERED")

    def test_login_generic_errors_and_disabled_user(self) -> None:
        self.client.post(
            "/api/v1/auth/register",
            json={
                "email": "user@example.com",
                "password": "ValidPassword123",
                "display_name": "User One",
            },
        )
        self.client.cookies.clear()

        bad_pw = self.client.post(
            "/api/v1/auth/login",
            json={"email": "user@example.com", "password": "WrongPassword"},
        )
        bad_email = self.client.post(
            "/api/v1/auth/login",
            json={"email": "nobody@example.com", "password": "ValidPassword123"},
        )
        self.assertEqual(bad_pw.status_code, 401)
        self.assertEqual(bad_email.status_code, 401)
        self.assertEqual(bad_pw.json()["error"]["code"], bad_email.json()["error"]["code"])
        self.assertEqual(bad_pw.json()["error"]["message"], bad_email.json()["error"]["message"])

        with self.SessionLocal() as db:
            user = db.execute(select(User)).scalar_one()
            user.is_active = False
            db.commit()

        disabled_res = self.client.post(
            "/api/v1/auth/login",
            json={"email": "user@example.com", "password": "ValidPassword123"},
        )
        self.assertEqual(disabled_res.status_code, 401)
        self.assertEqual(disabled_res.json()["error"]["code"], "USER_INACTIVE")

    def test_refresh_rotation_replay_revokes_family_and_logout(self) -> None:
        reg = self.client.post(
            "/api/v1/auth/register",
            json={
                "email": "rotate@example.com",
                "password": "ValidPassword123",
                "display_name": "Rotate User",
            },
        )
        self.assertEqual(reg.status_code, 201)
        old_refresh = reg.cookies["kureator_refresh_token"]
        csrf_1 = reg.json()["csrf_token"]

        # Missing CSRF header must be rejected
        no_csrf = self.client.post("/api/v1/auth/refresh")
        self.assertEqual(no_csrf.status_code, 403)
        self.assertEqual(no_csrf.json()["error"]["code"], "CSRF_VALIDATION_FAILED")

        # Valid refresh rotates token
        ref = self.client.post(
            "/api/v1/auth/refresh",
            headers={"X-CSRF-Token": csrf_1},
        )
        self.assertEqual(ref.status_code, 200)
        new_refresh = ref.cookies["kureator_refresh_token"]
        csrf_2 = ref.json()["csrf_token"]
        self.assertNotEqual(old_refresh, new_refresh)

        # Replaying old refresh token revokes the entire token family
        self.client.cookies.set("kureator_refresh_token", old_refresh)
        replay = self.client.post(
            "/api/v1/auth/refresh",
            headers={"X-CSRF-Token": csrf_2},
        )
        self.assertEqual(replay.status_code, 401)
        self.assertEqual(replay.json()["error"]["code"], "REFRESH_TOKEN_REUSED")

        # Even the rotated token is now revoked because family was revoked
        self.client.cookies.set("kureator_refresh_token", new_refresh)
        after_reuse = self.client.post(
            "/api/v1/auth/refresh",
            headers={"X-CSRF-Token": csrf_2},
        )
        self.assertEqual(after_reuse.status_code, 401)
        self.assertEqual(after_reuse.json()["error"]["code"], "REFRESH_TOKEN_REUSED")

        # Fresh login + logout
        self.client.cookies.clear()
        login_res = self.client.post(
            "/api/v1/auth/login",
            json={"email": "rotate@example.com", "password": "ValidPassword123"},
        )
        self.assertEqual(login_res.status_code, 200)
        logout_res = self.client.post(
            "/api/v1/auth/logout",
            headers={"X-CSRF-Token": login_res.json()["csrf_token"]},
        )
        self.assertEqual(logout_res.status_code, 200)

    def test_invalid_token_never_falls_back_to_dev_identity_and_spoofed_workspace_rejected(self) -> None:
        self.settings = _make_test_settings(
            app_env="development",
            allow_dev_identity=True,
            dev_workspace_id=uuid4(),
            dev_user_id=uuid4(),
        )
        # Invalid Bearer token must return 401, NOT fall back to dev identity
        bad_auth = self.client.get(
            "/api/v1/auth/me",
            headers={"Authorization": "Bearer invalid.jwt.token"},
        )
        self.assertEqual(bad_auth.status_code, 401)
        self.assertEqual(bad_auth.json()["error"]["code"], "INVALID_TOKEN")

        # No token in dev mode with allow_dev_identity=True works
        dev_ok = self.client.get("/api/v1/auth/me")
        self.assertEqual(dev_ok.status_code, 200)
        self.assertEqual(dev_ok.json()["auth_method"], "development")

        # Spoofed X-Workspace-Id in session mode is rejected
        reg = self.client.post(
            "/api/v1/auth/register",
            json={
                "email": "spoof@example.com",
                "password": "ValidPassword123",
                "display_name": "Spoof Test",
            },
        )
        self.assertEqual(reg.status_code, 201)
        spoofed = self.client.get(
            "/api/v1/workspaces/current",
            headers={"X-Workspace-Id": str(uuid4())},
        )
        self.assertEqual(spoofed.status_code, 403)
        self.assertEqual(spoofed.json()["error"]["code"], "WORKSPACE_ACCESS_DENIED")

    def test_rbac_admin_and_cross_workspace_isolation(self) -> None:
        # Creator 1
        c1 = self.client.post(
            "/api/v1/auth/register",
            json={
                "email": "c1@example.com",
                "password": "ValidPassword123",
                "display_name": "Creator One",
            },
        ).json()
        ws1_id = UUID(c1["workspace"]["id"])
        u1_id = UUID(c1["user"]["id"])

        # Creator cannot access admin endpoint
        forbidden_admin = self.client.get("/api/v1/admin/users")
        self.assertEqual(forbidden_admin.status_code, 403)
        self.assertEqual(forbidden_admin.json()["error"]["code"], "ADMIN_REQUIRED")

        # Seed a media asset in Creator 1's workspace
        media_id = uuid4()
        with self.SessionLocal() as db:
            db.add(
                Media(
                    id=media_id,
                    workspace_id=ws1_id,
                    owner_user_id=u1_id,
                    title="Private Stream",
                    source_type="upload",
                    original_filename="private.mp4",
                    storage_key=f"{ws1_id}/{media_id}/private.mp4",
                    mime_type="video/mp4",
                    file_size_bytes=1024,
                    status="ready",
                )
            )
            db.commit()

        # Creator 1 can see their media
        self.assertEqual(self.client.get(f"/api/v1/media/{media_id}").status_code, 200)

        # Register Creator 2 and promote to platform_admin
        self.client.cookies.clear()
        c2 = self.client.post(
            "/api/v1/auth/register",
            json={
                "email": "admin@example.com",
                "password": "ValidPassword123",
                "display_name": "Platform Admin",
            },
        ).json()
        u2_id = UUID(c2["user"]["id"])
        with self.SessionLocal() as db:
            u2 = db.execute(select(User).where(User.id == u2_id)).scalar_one()
            u2.platform_role = "platform_admin"
            db.commit()

        # Admin CAN list users via explicit admin endpoint
        admin_res = self.client.get("/api/v1/admin/users")
        self.assertEqual(admin_res.status_code, 200)
        self.assertEqual(admin_res.json()["pagination"]["total_items"], 2)

        # Admin CANNOT bypass workspace isolation in ordinary creator-facing media API
        cross_ws = self.client.get(f"/api/v1/media/{media_id}")
        self.assertEqual(cross_ws.status_code, 404)

    def test_profile_and_workspace_updates_and_member_restriction(self) -> None:
        reg = self.client.post(
            "/api/v1/auth/register",
            json={
                "email": "owner@example.com",
                "password": "ValidPassword123",
                "display_name": "Owner Name",
                "workspace_name": "Initial WS",
            },
        ).json()
        csrf = reg["csrf_token"]

        prof = self.client.patch(
            "/api/v1/users/me",
            json={"display_name": "Updated Name"},
            headers={"X-CSRF-Token": csrf},
        )
        self.assertEqual(prof.status_code, 200)
        self.assertEqual(prof.json()["display_name"], "Updated Name")

        ws_ok = self.client.patch(
            "/api/v1/workspaces/current",
            json={"name": "Renamed WS"},
            headers={"X-CSRF-Token": csrf},
        )
        self.assertEqual(ws_ok.status_code, 200)
        self.assertEqual(ws_ok.json()["name"], "Renamed WS")

        # Downgrade membership to 'member' and verify workspace mutation is forbidden
        with self.SessionLocal() as db:
            mem = db.execute(select(WorkspaceMembership)).scalar_one()
            mem.workspace_role = "member"
            db.commit()

        ws_denied = self.client.patch(
            "/api/v1/workspaces/current",
            json={"name": "Should Fail"},
            headers={"X-CSRF-Token": csrf},
        )
        self.assertEqual(ws_denied.status_code, 403)
        self.assertEqual(ws_denied.json()["error"]["code"], "WORKSPACE_OWNER_REQUIRED")

    def test_explicit_platform_admin_promotion_and_admin_portal_access(self) -> None:
        # Unauthenticated requests to /auth/me and /admin/* are rejected with 401
        self.assertEqual(self.client.get("/api/v1/auth/me").status_code, 401)
        self.assertEqual(self.client.get("/api/v1/admin/users").status_code, 401)
        self.assertEqual(self.client.get("/api/v1/admin/billing/plans").status_code, 401)

        # Register user A (workspace owner, but platform_role='creator')
        reg_a = self.client.post(
            "/api/v1/auth/register",
            json={
                "email": "creator-owner@example.com",
                "password": "ValidPassword123",
                "display_name": "Creator Owner",
            },
        )
        self.assertEqual(reg_a.status_code, 201)

        # Workspace owner is NOT a platform_admin
        me_before = self.client.get("/api/v1/auth/me")
        self.assertEqual(me_before.status_code, 200)
        self.assertEqual(me_before.json()["platform_role"], "creator")
        self.assertEqual(me_before.json()["workspace_role"], "owner")
        self.assertEqual(self.client.get("/api/v1/admin/users").status_code, 403)
        self.assertEqual(self.client.get("/api/v1/admin/billing/plans").status_code, 403)

        # Register user B (remains creator)
        self.client.cookies.clear()
        reg_b = self.client.post(
            "/api/v1/auth/register",
            json={
                "email": "other-creator@example.com",
                "password": "ValidPassword123",
                "display_name": "Other Creator",
            },
        )
        self.assertEqual(reg_b.status_code, 201)

        # Explicitly promote user A only
        with self.SessionLocal() as db:
            promoted = promote_user_to_platform_admin(
                db=db, email="CREATOR-OWNER@example.com"
            )
            self.assertEqual(promoted.platform_role, "platform_admin")

            # Missing or inactive users cannot be promoted
            with self.assertRaises(ApiError) as missing_exc:
                promote_user_to_platform_admin(db=db, email="missing@example.com")
            self.assertEqual(missing_exc.exception.code, "USER_NOT_FOUND")

            user_b = db.execute(
                select(User).where(User.email == "other-creator@example.com")
            ).scalar_one()
            self.assertEqual(user_b.platform_role, "creator")
            user_b.is_active = False
            db.commit()
            with self.assertRaises(ApiError) as inactive_exc:
                promote_user_to_platform_admin(db=db, email="other-creator@example.com")
            self.assertEqual(inactive_exc.exception.code, "USER_INACTIVE")

        # User A logs in and /auth/me + /admin/* reflect platform_admin
        self.client.cookies.clear()
        login_a = self.client.post(
            "/api/v1/auth/login",
            json={
                "email": "creator-owner@example.com",
                "password": "ValidPassword123",
            },
        )
        self.assertEqual(login_a.status_code, 200)
        me_after = self.client.get("/api/v1/auth/me")
        self.assertEqual(me_after.status_code, 200)
        self.assertEqual(me_after.json()["platform_role"], "platform_admin")
        self.assertEqual(me_after.json()["user"]["platform_role"], "platform_admin")
        self.assertEqual(me_after.json()["workspace_role"], "owner")
        self.assertEqual(self.client.get("/api/v1/admin/users").status_code, 200)
        self.assertEqual(self.client.get("/api/v1/admin/billing/plans").status_code, 200)

    def test_dev_identity_never_grants_platform_admin(self) -> None:
        self.settings = _make_test_settings(
            allow_dev_identity=True,
            dev_workspace_id=uuid4(),
            dev_user_id=uuid4(),
        )
        me = self.client.get("/api/v1/auth/me")
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()["auth_method"], "development")
        self.assertEqual(me.json()["platform_role"], "creator")
        self.assertEqual(self.client.get("/api/v1/admin/users").status_code, 403)
        self.assertEqual(self.client.get("/api/v1/admin/billing/plans").status_code, 403)

    def test_logout_revokes_session_clears_cookies_and_blocks_refresh(self) -> None:
        reg = self.client.post(
            "/api/v1/auth/register",
            json={
                "email": "logout-audit@example.com",
                "password": "ValidPassword123",
                "display_name": "Logout Audit",
            },
        )
        self.assertEqual(reg.status_code, 201)
        refresh_token = reg.cookies["kureator_refresh_token"]
        csrf_token = reg.json()["csrf_token"]

        # Logout with valid CSRF token
        logout_res = self.client.post(
            "/api/v1/auth/logout",
            headers={"X-CSRF-Token": csrf_token},
        )
        self.assertEqual(logout_res.status_code, 200)

        # Verify Set-Cookie headers clear all 3 cookies with matching attributes
        set_cookie_headers = logout_res.headers.get_list("set-cookie")
        access_clear = next(h for h in set_cookie_headers if "kureator_access_token=" in h)
        refresh_clear = next(h for h in set_cookie_headers if "kureator_refresh_token=" in h)
        csrf_clear = next(h for h in set_cookie_headers if "kureator_csrf_token=" in h)
        self.assertIn("Max-Age=0", access_clear)
        self.assertIn("Path=/", access_clear)
        self.assertIn("HttpOnly", access_clear)
        self.assertIn("Max-Age=0", refresh_clear)
        self.assertIn("Path=/api/v1/auth", refresh_clear)
        self.assertIn("HttpOnly", refresh_clear)
        self.assertIn("Max-Age=0", csrf_clear)
        self.assertIn("Path=/", csrf_clear)
        self.assertNotIn("HttpOnly", csrf_clear)

        # Refresh session row is revoked in DB
        with self.SessionLocal() as db:
            sess = db.execute(
                select(AuthSession).where(
                    AuthSession.refresh_token_hash == hash_refresh_token(refresh_token)
                )
            ).scalar_one()
            self.assertIsNotNone(sess.revoked_at)

        # Subsequent /auth/me and protected routes are rejected
        self.assertEqual(self.client.get("/api/v1/auth/me").status_code, 401)
        self.assertEqual(self.client.get("/api/v1/workspaces/current").status_code, 401)

        # Replaying the revoked refresh token cannot restore the session
        self.client.cookies.set("kureator_refresh_token", refresh_token)
        self.client.cookies.set("kureator_csrf_token", csrf_token)
        replay = self.client.post(
            "/api/v1/auth/refresh",
            headers={"X-CSRF-Token": csrf_token},
        )
        self.assertEqual(replay.status_code, 401)
        self.assertEqual(replay.json()["error"]["code"], "REFRESH_TOKEN_REUSED")

    def test_logout_with_expired_access_token_still_revokes_and_clears(self) -> None:
        reg = self.client.post(
            "/api/v1/auth/register",
            json={
                "email": "expired-logout@example.com",
                "password": "ValidPassword123",
                "display_name": "Expired Logout",
            },
        )
        self.assertEqual(reg.status_code, 201)
        body = reg.json()
        refresh_token = reg.cookies["kureator_refresh_token"]
        csrf_token = body["csrf_token"]

        expired_access = create_access_token(
            user_id=UUID(body["user"]["id"]),
            workspace_id=UUID(body["workspace"]["id"]),
            platform_role="creator",
            workspace_role="owner",
            settings=self.settings,
            expires_minutes=-1,
        )
        self.client.cookies.clear()
        self.client.cookies.set("kureator_access_token", expired_access)
        self.client.cookies.set("kureator_refresh_token", refresh_token)
        self.client.cookies.set("kureator_csrf_token", csrf_token)

        # Protected endpoint rejects expired access token
        me_expired = self.client.get("/api/v1/auth/me")
        self.assertEqual(me_expired.status_code, 401)
        self.assertEqual(me_expired.json()["error"]["code"], "TOKEN_EXPIRED")

        # Logout with missing CSRF header is still rejected
        bad_logout = self.client.post("/api/v1/auth/logout")
        self.assertEqual(bad_logout.status_code, 403)
        self.assertEqual(bad_logout.json()["error"]["code"], "CSRF_VALIDATION_FAILED")

        # Logout with valid CSRF header succeeds despite expired access token
        ok_logout = self.client.post(
            "/api/v1/auth/logout",
            headers={"X-CSRF-Token": csrf_token},
        )
        self.assertEqual(ok_logout.status_code, 200)

        with self.SessionLocal() as db:
            sess = db.execute(
                select(AuthSession).where(
                    AuthSession.refresh_token_hash == hash_refresh_token(refresh_token)
                )
            ).scalar_one()
            self.assertIsNotNone(sess.revoked_at)

    def test_expired_refresh_token_is_rejected_and_marked_revoked(self) -> None:
        reg = self.client.post(
            "/api/v1/auth/register",
            json={
                "email": "expired-refresh@example.com",
                "password": "ValidPassword123",
                "display_name": "Expired Refresh",
            },
        )
        self.assertEqual(reg.status_code, 201)
        refresh_token = reg.cookies["kureator_refresh_token"]
        csrf_token = reg.json()["csrf_token"]

        with self.SessionLocal() as db:
            sess = db.execute(
                select(AuthSession).where(
                    AuthSession.refresh_token_hash == hash_refresh_token(refresh_token)
                )
            ).scalar_one()
            sess.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
            db.commit()

        res = self.client.post(
            "/api/v1/auth/refresh",
            headers={"X-CSRF-Token": csrf_token},
        )
        self.assertEqual(res.status_code, 401)
        self.assertEqual(res.json()["error"]["code"], "REFRESH_TOKEN_EXPIRED")


if __name__ == "__main__":
    unittest.main()
