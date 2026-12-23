"""
test_feedback.py
----------------
Tests for the post-visit rating and feedback submission loop.
Verifies validation, user ownership constraints, and database updates.
"""
import json
import database
from datetime import datetime
from unittest.mock import patch
from tests.test_base import BaseTestCase


class FeedbackTestCase(BaseTestCase):
    """Verifies feedback API endpoints, user ownership enforcement, and database updates."""

    def setUp(self):
        super().setUp()
        self.login('explorer@test.com', 'Password123!')

        # Create a confirmed ticket for test user 1
        with self.app.app_context():
            db = database.get_db()
            db.execute(
                """INSERT INTO tickets (id, booking_code, user_id, experience_id, visit_date, time_slot, total_price, status)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (10, 'EXP-2026-FDBK', 1, 1, '2026-08-01', '09:30 - 11:00', 65.0, 'Confirmed')
            )
            # Create a ticket belonging to user 2
            db.execute(
                """INSERT INTO users (id, name, email, password_hash)
                   VALUES (?, ?, ?, ?)""",
                (2, 'Other User', 'other@test.com', 'dummyhash')
            )
            db.execute(
                """INSERT INTO tickets (id, booking_code, user_id, experience_id, visit_date, time_slot, total_price, status)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (11, 'EXP-2026-OTH1', 2, 1, '2026-08-01', '09:30 - 11:00', 65.0, 'Confirmed')
            )
            db.commit()

    def test_feedback_successful(self):
        """POST /api/feedback saves rating and review comment for the user's booking."""
        payload = {
            'booking_id': 10,
            'rating': 5,
            'comment': 'Outstanding docent tour! The Botticelli room was breathtaking.'
        }
        with patch('routes.datetime', wraps=datetime) as clock:
            clock.now.side_effect = lambda tz=None: datetime(2026, 8, 1, 9, 30, tzinfo=tz)
            response = self.client.post('/api/feedback', json=payload)
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertTrue(data['success'])

        # Verify in SQLite database
        with self.app.app_context():
            db = database.get_db()
            ticket = db.execute("SELECT * FROM tickets WHERE id = 10").fetchone()
            self.assertEqual(ticket['feedback_rating'], 5)
            self.assertEqual(ticket['feedback_text'], 'Outstanding docent tour! The Botticelli room was breathtaking.')
            self.assertIsNotNone(ticket['feedback_date'])

    def test_feedback_missing_rating_or_id(self):
        """POST /api/feedback rejects payload missing booking_id or rating."""
        payload = {'booking_id': 10}  # Missing rating
        response = self.client.post(
            '/api/feedback',
            data=json.dumps(payload),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 400)

    def test_feedback_ownership_security(self):
        """POST /api/feedback rejects review attempt on another user's booking (404 Not Found)."""
        payload = {
            'booking_id': 11,  # Belongs to user 2
            'rating': 5,
            'comment': 'Unauthorized review attempt'
        }
        response = self.client.post(
            '/api/feedback',
            data=json.dumps(payload),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 404)

    def test_feedback_rejects_non_numeric_rating(self):
        """POST /api/feedback returns 400, not 500, when rating is not a number."""
        response = self.client.post('/api/feedback', json={
            'booking_id': 10, 'rating': 'five', 'comment': 'Lovely'
        })
        self.assertEqual(response.status_code, 400)
        self.assertIn('error', response.get_json())

    def test_feedback_rejects_out_of_range_rating(self):
        """POST /api/feedback rejects a rating above the 1-5 star scale."""
        response = self.client.post('/api/feedback', json={
            'booking_id': 10, 'rating': 999, 'comment': 'Lovely'
        })
        self.assertEqual(response.status_code, 400)

    def test_feedback_rejects_zero_rating(self):
        """POST /api/feedback rejects a rating below the 1-5 star scale."""
        response = self.client.post('/api/feedback', json={
            'booking_id': 10, 'rating': 0, 'comment': 'Lovely'
        })
        self.assertEqual(response.status_code, 400)

    def test_feedback_requires_integer_ids_and_ratings_and_string_comments(self):
        self.app.config['PROPAGATE_EXCEPTIONS'] = False
        for key, value in (
            ('comment', ['great']), ('comment', None), ('booking_id', [10]),
            ('booking_id', '10'), ('booking_id', 10.5), ('booking_id', True),
            ('booking_id', 2**64), ('rating', True), ('rating', 4.5),
        ):
            with self.subTest(key=key, value=value):
                payload = {'booking_id': 10, 'rating': 5, 'comment': 'Lovely'}
                payload[key] = value
                response = self.client.post('/api/feedback', json=payload)
                self.assertEqual(response.status_code, 400)
                self.assertIn('error', response.get_json())

    def test_feedback_rejects_visit_that_has_yet_to_start(self):
        with patch('routes.datetime', wraps=datetime) as clock:
            clock.now.return_value = datetime(2026, 8, 1, 9, 29)
            response = self.client.post('/api/feedback', json={'booking_id': 10, 'rating': 5})
        self.assertEqual(response.status_code, 400)
        self.assertIn('after', response.get_json()['error'])

    def test_profile_shows_feedback_form_only_from_visit_start(self):
        with patch('routes.datetime', wraps=datetime) as clock:
            clock.now.return_value = datetime(2026, 8, 1, 9, 29)
            upcoming = self.client.get('/profile')
            self.assertNotIn(b'class="feedback-form ', upcoming.data)
            self.assertIn(b'Reviews open after the visit', upcoming.data)

            clock.now.return_value = datetime(2026, 8, 1, 9, 30)
            started = self.client.get('/profile')
            self.assertIn(b'class="feedback-form ', started.data)

            with self.app.app_context():
                db = database.get_db()
                db.execute("UPDATE tickets SET feedback_rating = 5, feedback_text = 'Lovely' WHERE id = 10")
                db.commit()

            clock.now.return_value = datetime(2026, 8, 1, 9, 29)
            upcoming_with_review = self.client.get('/profile')
            self.assertIn(b'Reviews open after the visit', upcoming_with_review.data)

            clock.now.return_value = datetime(2026, 8, 1, 9, 30)
            started_with_review = self.client.get('/profile')
            self.assertIn(b'Lovely', started_with_review.data)
            self.assertNotIn(b'class="feedback-form ', started_with_review.data)
