"""
test_auth.py
------------
Tests for user registration, authentication, password hashing, session state,
and @login_required route protection.
"""
import os
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch
from werkzeug.security import check_password_hash
import database
from app import create_app
from tests.test_base import BaseTestCase


class SecretKeyTestCase(BaseTestCase):
    def setUp(self):
        dotenv = patch('app.load_dotenv')
        dotenv.start()
        self.addCleanup(dotenv.stop)
        super().setUp()

    def test_missing_empty_and_placeholder_secret_keys_use_random_fallback(self):
        keys = []
        for value in (None, '', 'your_super_secret_key_here'):
            with self.subTest(value=value), patch.dict(os.environ):
                if value is None:
                    os.environ.pop('FLASK_SECRET_KEY', None)
                else:
                    os.environ['FLASK_SECRET_KEY'] = value
                key = create_app({'DATABASE': self.db_path}).secret_key
                self.assertRegex(key, r'^[0-9a-f]{64}$')
                keys.append(key)
        self.assertEqual(len(set(keys)), 1)

    def test_explicit_secret_key_and_test_override(self):
        with patch.dict(os.environ, {'FLASK_SECRET_KEY': 'configured key'}):
            self.assertEqual(create_app({'DATABASE': self.db_path}).secret_key, 'configured key')
            self.assertEqual(create_app({
                'DATABASE': self.db_path, 'SECRET_KEY': 'test override'
            }).secret_key, 'test override')


class AuthTestCase(BaseTestCase):
    """Verifies authentication logic, password security, and session management."""

    def test_register_page_loads(self):
        """GET /register should return 200 OK."""
        response = self.client.get('/register')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Create Account', response.data)

    def test_register_successful(self):
        """POST /register creates a user with a verifiable hash and establishes a signed-cookie session."""
        response = self.register('Marco Polo', 'marco@venice.it', 'Secret123!')
        self.assertEqual(response.status_code, 200)

        # Verify in database that password was hashed
        with self.app.app_context():
            db = database.get_db()
            user = db.execute("SELECT * FROM users WHERE email = 'marco@venice.it'").fetchone()
            self.assertIsNotNone(user)
            self.assertEqual(user['name'], 'Marco Polo')
            self.assertNotEqual(user['password_hash'], 'Secret123!')
            self.assertTrue(check_password_hash(user['password_hash'], 'Secret123!'))

    def test_register_duplicate_email(self):
        """POST /register with existing email flashes an error and does not duplicate."""
        response = self.register('Duplicate', 'explorer@test.com', 'Pass123!')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Email address already exists', response.data)

    def test_register_missing_fields(self):
        """POST /register with missing required fields fails validation."""
        response = self.client.post('/register', data={
            'name': '',
            'email': 'incomplete@test.com',
            'password': ''
        }, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Please fill in all required fields', response.data)

    def test_login_page_loads(self):
        """GET /login should return 200 OK."""
        response = self.client.get('/login')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Log In', response.data)

    def test_login_successful(self):
        """POST /login with valid credentials logs the user in."""
        response = self.login('explorer@test.com', 'Password123!')
        self.assertEqual(response.status_code, 200)
        with self.client.session_transaction() as sess:
            self.assertEqual(sess.get('user_id'), 1)

    def test_login_wrong_password(self):
        """POST /login with incorrect password fails with error message."""
        response = self.login('explorer@test.com', 'WrongPassword!')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Please check your login details', response.data)
        with self.client.session_transaction() as sess:
            self.assertIsNone(sess.get('user_id'))

    def test_login_nonexistent_email(self):
        """POST /login with unregistered email fails."""
        response = self.login('nobody@nowhere.com', 'Password123!')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Please check your login details', response.data)

    def test_logout_rejects_get(self):
        """GET /logout is refused, so it cannot be fired cross-site.

        A GET logout can be triggered by anything that loads a URL, including
        an <img> tag on a third-party page, which would end a visitor's
        session without their consent. Only POST is accepted, which puts it
        behind the CSRF hook.
        """
        self.login()
        response = self.client.get('/logout')
        self.assertEqual(response.status_code, 405)
        # The session must survive the refused request.
        self.assertEqual(self.client.get('/profile').status_code, 200)

    def test_logout(self):
        """POST /logout clears user session."""
        self.login('explorer@test.com', 'Password123!')
        response = self.logout()
        self.assertEqual(response.status_code, 200)
        with self.client.session_transaction() as sess:
            self.assertIsNone(sess.get('user_id'))

    def test_login_required_protection(self):
        """Protected routes redirect unauthenticated users to /login."""
        protected_routes = ['/booking', '/concierge', '/profile']
        for route in protected_routes:
            response = self.client.get(route)
            self.assertEqual(response.status_code, 302)
            self.assertIn('/login', response.headers['Location'])

    def test_login_honours_relative_next_parameter(self):
        """After login the user lands on the page they originally requested."""
        response = self.client.post(
            '/login?next=/profile',
            data={'email': 'explorer@test.com', 'password': 'Password123!'}
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.headers['Location'].endswith('/profile'))

    def test_login_rejects_absolute_next_parameter(self):
        """An off-site next target is ignored (open-redirect protection)."""
        response = self.client.post(
            '/login?next=https://evil.example.com/steal',
            data={'email': 'explorer@test.com', 'password': 'Password123!'}
        )
        self.assertEqual(response.status_code, 302)
        self.assertNotIn('evil.example.com', response.headers['Location'])

    def test_login_redirect_keeps_get_query_and_uses_safe_page_for_post(self):
        for response, target in (
            (self.client.get('/booking?exp_id=8'), '/booking?exp_id=8'),
            (self.client.get('/booking'), '/booking'),
            (self.client.post('/booking?exp_id=8'), '/booking'),
        ):
            self.assertEqual(parse_qs(urlsplit(response.location).query).get('next'), [target])

    def test_failed_login_keeps_validated_next_target(self):
        target = '/booking?exp_id=8'
        for data in ({}, {'email': 'explorer@test.com', 'password': 'wrong'}):
            with self.subTest(data=data):
                response = self.client.post('/login', data={**data, 'next': target})
                self.assertEqual(parse_qs(urlsplit(response.location).query).get('next'), [target])
                self.assertIn(b'name="next" value="/booking?exp_id=8"', self.client.get(response.location).data)

    def test_login_rejects_next_targets_with_backslashes_or_controls(self):
        for target in ('/booking\\details', '/booking\t', '/booking\x7f'):
            with self.subTest(target=target):
                response = self.client.post('/login', data={
                    'email': 'explorer@test.com', 'password': 'Password123!', 'next': target
                })
                self.assertEqual(response.location, '/')

    # ------------------------------------------------------------------
    # CSRF protection
    #
    # These use `self.raw_post` (the unwrapped test client) so the request
    # arrives without a token, which is exactly what a cross-site forgery
    # looks like, since another origin can make the browser send our session
    # cookie but cannot read the token out of our HTML.
    # ------------------------------------------------------------------

    def test_csrf_token_is_rendered_for_the_client(self):
        """Every page exposes the session token for forms and fetch calls."""
        html = self.client.get('/login').get_data(as_text=True)
        self.assertIn('name="csrf-token"', html)
        self.assertIn('name="csrf_token"', html)
        self.assertTrue(self.csrf_token())

    def test_csrf_blocks_form_post_without_token(self):
        """A form POST carrying no CSRF token is rejected."""
        response = self.raw_post(
            '/login', data={'email': 'explorer@test.com', 'password': 'Password123!'}
        )
        self.assertEqual(response.status_code, 400)

    def test_csrf_blocks_form_post_with_wrong_token(self):
        """A forged token does not pass the constant-time comparison."""
        self.csrf_token()  # establish a session token first
        response = self.raw_post(
            '/login',
            data={'email': 'explorer@test.com',
                  'password': 'Password123!',
                  'csrf_token': 'not-the-real-token'}
        )
        self.assertEqual(response.status_code, 400)

    def test_csrf_blocks_booking_post_without_token(self):
        """The booking wizard's POST is protected too, not just auth."""
        self.login()
        response = self.raw_post('/booking', data={'experience_id': 1})
        self.assertEqual(response.status_code, 400)

    def test_csrf_blocks_json_api_and_answers_in_json(self):
        """A JSON endpoint refuses an untokened POST and replies with JSON, not HTML."""
        self.login()
        response = self.raw_post(
            '/api/feedback', json={'booking_id': 1, 'rating': 5}
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn('security token', response.get_json()['error'])

    def test_csrf_allows_post_with_valid_token(self):
        """The same request succeeds once the token is presented."""
        response = self.raw_post(
            '/login',
            data={'email': 'explorer@test.com',
                  'password': 'Password123!',
                  'csrf_token': self.csrf_token()}
        )
        self.assertEqual(response.status_code, 302)
        with self.client.session_transaction() as sess:
            self.assertIn('user_id', sess)

    def test_csrf_does_not_interfere_with_get_requests(self):
        """Read-only requests are never blocked."""
        for path in ('/', '/experiences', '/museums', '/login', '/register'):
            self.assertEqual(self.client.get(path).status_code, 200, path)

    def test_register_stores_email_in_lowercase(self):
        self.register(email='Alessio@Example.com')
        with self.app.app_context():
            row = database.get_db().execute('SELECT email FROM users WHERE id = 2').fetchone()
        self.assertEqual(row['email'], 'alessio@example.com')

    def test_login_accepts_lowercase_email_for_legacy_account(self):
        with self.app.app_context():
            db = database.get_db()
            db.execute("UPDATE users SET email = 'Explorer@Test.com' WHERE id = 1")
            db.commit()
        self.login()
        with self.client.session_transaction() as sess:
            self.assertEqual(sess.get('user_id'), 1)

    def test_registration_rejects_case_variant_of_legacy_email(self):
        with self.app.app_context():
            db = database.get_db()
            db.execute("UPDATE users SET email = 'Explorer@Test.com' WHERE id = 1")
            db.commit()
        response = self.register(email='explorer@test.com')
        self.assertIn(b'Email address already exists', response.data)

    def test_stale_session_is_cleared_on_protected_pages(self):
        self.login()
        with self.app.app_context():
            db = database.get_db()
            db.execute('DELETE FROM users WHERE id = 1')
            db.commit()
        response = self.client.get('/profile')
        self.assertEqual(response.status_code, 302)
        self.assertIn('/login?next=/profile', response.location)
        with self.client.session_transaction() as sess:
            self.assertNotIn('user_id', sess)

    def test_protected_api_returns_json_unauthorized_for_stale_or_missing_session(self):
        for user_id in (999, None):
            with self.subTest(user_id=user_id):
                with self.client.session_transaction() as sess:
                    if user_id is None:
                        sess.pop('user_id', None)
                    else:
                        sess['user_id'] = user_id
                response = self.client.post('/api/profile/reset-memory')
                self.assertEqual(response.status_code, 401)
                self.assertIn('log in', response.get_json()['error'].lower())
                with self.client.session_transaction() as sess:
                    self.assertNotIn('user_id', sess)
