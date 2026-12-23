"""
test_booking.py
---------------
Tests for the 4-Step Ticketing & Reservation Engine.
Verifies booking wizard rendering, pre-selection query parameters,
server-side input validation, pricing calculations, and ticket creation.
"""
from datetime import datetime, timedelta
import json
import database
import sqlite3
from unittest.mock import patch
from routes import create_booking
from tests.test_base import BaseTestCase


class BookingTestCase(BaseTestCase):
    """Verifies booking wizard flow, RESTful API validation, and ticket persistence."""

    def setUp(self):
        super().setUp()
        # Log in default test user
        self.login('explorer@test.com', 'Password123!')

    def test_booking_page_get(self):
        """GET /booking renders the 4-step booking wizard."""
        response = self.client.get('/booking')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Book Your Experience', response.data)
        self.assertIn(b'Package &amp; Add-ons', response.data)

    def test_booking_page_preselected_exp(self):
        """GET /booking?exp_id=1 pre-selects the specified experience."""
        response = self.client.get('/booking?exp_id=1')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Uffizi VIP Masterpieces Tour', response.data)

    def test_api_book_successful(self):
        """POST /api/book successfully creates a ticket with calculated total price and booking code."""
        future_date = (datetime.now().date() + timedelta(days=7)).strftime('%Y-%m-%d')
        selected_addons = [
            {'id': 'docent', 'name': 'Private Art Historian', 'price': 40.0},
            {'id': 'audio', 'name': 'Digital Audio Guide', 'price': 8.0}
        ]

        payload = {
            'experience_id': 1,
            'visit_date': future_date,
            'time_slot': '09:30 - 11:00',
            'guests_count': 2,
            'selected_addons': selected_addons
        }

        response = self.client.post(
            '/api/book',
            data=json.dumps(payload),
            content_type='application/json'
        )

        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertTrue(data['success'])
        self.assertTrue(data['booking_code'].startswith('EXP-2026-'))

        # Pricing check: (base €65 + docent €40 + audio €8) * 2 guests = €226.00
        self.assertEqual(data['total_price'], '€226.00')

        # Verify record in database
        with self.app.app_context():
            db = database.get_db()
            ticket = db.execute(
                "SELECT * FROM tickets WHERE booking_code = ?",
                (data['booking_code'],)
            ).fetchone()
            self.assertIsNotNone(ticket)
            self.assertEqual(ticket['user_id'], 1)
            self.assertEqual(ticket['guests_count'], 2)
            self.assertEqual(ticket['total_price'], 226.0)
            self.assertEqual(ticket['status'], 'Confirmed')

    def test_api_book_ignores_client_supplied_addon_prices(self):
        """POST /api/book prices add-ons from the catalog, never from the request payload."""
        future_date = (datetime.now().date() + timedelta(days=7)).strftime('%Y-%m-%d')
        payload = {
            'experience_id': 1,
            'visit_date': future_date,
            'time_slot': '09:30 - 11:00',
            'guests_count': 2,
            # A crafted payload: the real docent add-on is €40, and a negative
            # price would drive the total below the base fare if it were trusted.
            'selected_addons': [
                {'id': 'docent', 'name': 'Free Private Art Historian', 'price': -100.0}
            ]
        }
        response = self.client.post(
            '/api/book',
            data=json.dumps(payload),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)

        # (base €65 + catalog docent €40) * 2 guests = €210.00, not €-70.00
        self.assertEqual(response.get_json()['total_price'], '€210.00')

        with self.app.app_context():
            db = database.get_db()
            ticket = db.execute(
                "SELECT * FROM tickets WHERE booking_code = ?",
                (response.get_json()['booking_code'],)
            ).fetchone()
            self.assertEqual(ticket['total_price'], 210.0)
            # The stored add-on carries the catalog name and price, not the payload's.
            stored = json.loads(ticket['selected_addons_json'])
            self.assertEqual(stored, [{'id': 'docent', 'name': 'Private Art Historian', 'price': 40.0}])

    def test_api_book_drops_unknown_addons(self):
        """POST /api/book discards add-ons that the chosen experience does not offer."""
        future_date = (datetime.now().date() + timedelta(days=7)).strftime('%Y-%m-%d')
        payload = {
            'experience_id': 1,
            'visit_date': future_date,
            'time_slot': '09:30 - 11:00',
            'guests_count': 1,
            'selected_addons': [
                {'id': 'vr', 'name': 'VR Gladiator Reconstruction', 'price': 15.0},
                {'id': 'not-a-real-addon', 'name': 'Helicopter Transfer', 'price': 500.0}
            ]
        }
        response = self.client.post(
            '/api/book',
            data=json.dumps(payload),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)

        # 'vr' belongs to experience 2, not experience 1, so neither add-on applies:
        # the total is the bare base price of €65.
        self.assertEqual(response.get_json()['total_price'], '€65.00')

        with self.app.app_context():
            db = database.get_db()
            ticket = db.execute(
                "SELECT * FROM tickets WHERE booking_code = ?",
                (response.get_json()['booking_code'],)
            ).fetchone()
            self.assertEqual(json.loads(ticket['selected_addons_json']), [])

    def test_api_book_past_date_rejected(self):
        """POST /api/book rejects visit dates in the past."""
        past_date = (datetime.now().date() - timedelta(days=1)).strftime('%Y-%m-%d')
        payload = {
            'experience_id': 1,
            'visit_date': past_date,
            'time_slot': '09:30 - 11:00',
            'guests_count': 1
        }
        response = self.client.post(
            '/api/book',
            data=json.dumps(payload),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 400)
        data = response.get_json()
        self.assertIn('Visit date cannot be in the past', data['error'])

    @patch('routes.datetime', wraps=datetime)
    def test_api_book_date_beyond_window_rejected(self, clock):
        """POST /api/book rejects a visit date past the 90-day booking window.

        The date picker caps itself at +90 days, but that is a browser
        convenience: a request can reach the API without it, so the bound has
        to hold server-side too.
        """
        now = datetime(2026, 8, 1, 23, 59)
        clock.now.return_value = now
        far_future = (now.date() + timedelta(days=91)).isoformat()
        payload = {
            'experience_id': 1,
            'visit_date': far_future,
            'time_slot': '09:30 - 11:00',
            'guests_count': 1
        }
        response = self.client.post(
            '/api/book',
            data=json.dumps(payload),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn('90', response.get_json()['error'])

    @patch('routes.datetime', wraps=datetime)
    def test_api_book_accepts_last_day_of_window(self, clock):
        """The 90th day is still bookable: the bound is inclusive, not off by one."""
        now = datetime(2026, 8, 1, 23, 59)
        clock.now.return_value = now
        edge = (now.date() + timedelta(days=90)).isoformat()
        payload = {
            'experience_id': 1,
            'visit_date': edge,
            'time_slot': '09:30 - 11:00',
            'guests_count': 1
        }
        response = self.client.post(
            '/api/book',
            data=json.dumps(payload),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)

    def test_api_book_fractional_guest_count_rejected(self):
        """A JSON float guest count is rejected, not silently truncated.

        int(1.9) is 1, so without an explicit check the booking would quietly
        succeed for a different party size than the one requested.
        """
        future_date = (datetime.now().date() + timedelta(days=7)).strftime('%Y-%m-%d')
        payload = {
            'experience_id': 1,
            'visit_date': future_date,
            'time_slot': '09:30 - 11:00',
            'guests_count': 1.9
        }
        response = self.client.post(
            '/api/book',
            data=json.dumps(payload),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn('whole number', response.get_json()['error'])

    def test_api_book_invalid_guest_count(self):
        """POST /api/book rejects guest counts below 1 or above 6."""
        future_date = (datetime.now().date() + timedelta(days=7)).strftime('%Y-%m-%d')
        for invalid_count in [0, 7, -1, 'invalid']:
            payload = {
                'experience_id': 1,
                'visit_date': future_date,
                'time_slot': '09:30 - 11:00',
                'guests_count': invalid_count
            }
            response = self.client.post(
                '/api/book',
                data=json.dumps(payload),
                content_type='application/json'
            )
            self.assertEqual(response.status_code, 400)

    def test_api_book_invalid_time_slot(self):
        """POST /api/book rejects time slots outside the standard schedule."""
        future_date = (datetime.now().date() + timedelta(days=7)).strftime('%Y-%m-%d')
        payload = {
            'experience_id': 1,
            'visit_date': future_date,
            'time_slot': '03:00 - 04:00',  # Invalid slot
            'guests_count': 1
        }
        response = self.client.post(
            '/api/book',
            data=json.dumps(payload),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 400)
        data = response.get_json()
        self.assertIn('Invalid time slot', data['error'])

    def test_api_book_nonexistent_experience(self):
        """POST /api/book returns 404 for invalid experience ID."""
        future_date = (datetime.now().date() + timedelta(days=7)).strftime('%Y-%m-%d')
        payload = {
            'experience_id': 9999,
            'visit_date': future_date,
            'time_slot': '09:30 - 11:00',
            'guests_count': 1
        }
        response = self.client.post(
            '/api/book',
            data=json.dumps(payload),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 404)

    def test_booking_post_redirects_to_owner_pass_without_rebooking_on_refresh(self):
        visit_date = (datetime.now().date() + timedelta(days=1)).isoformat()
        response = self.client.post('/booking', data={
            'experience_id': 1, 'visit_date': visit_date, 'time_slot': '09:30 - 11:00'
        }, follow_redirects=True)
        self.assertEqual([r.status_code for r in response.history], [302])
        self.assertEqual(response.request.method, 'GET')
        self.assertEqual(response.status_code, 200)

        with self.app.app_context():
            tickets = database.get_db().execute('SELECT booking_code FROM tickets').fetchall()
        self.assertEqual(len(tickets), 1)
        code = tickets[0]['booking_code']
        path = f'/booking/{code}'
        self.assertEqual(response.request.path, path)
        self.assertIn(code.encode(), response.data)
        self.assertIn(code.encode(), self.client.get(path).data)
        with self.app.app_context():
            self.assertEqual(database.get_db().execute('SELECT COUNT(*) FROM tickets').fetchone()[0], 1)

        self.assertEqual(self.client.get('/booking/unknown').status_code, 404)
        self.logout()
        self.assertEqual(self.client.get(path).status_code, 302)
        self.register()
        self.assertEqual(self.client.get(path).status_code, 404)

    def test_invalid_booking_form_shows_error_with_bad_request_status(self):
        response = self.client.post('/booking', data={'experience_id': 1})
        self.assertEqual(response.status_code, 400)
        self.assertIn(b'Please select an experience, visit date, and time slot.', response.data)
        self.assertIn(b'id="booking-form"', response.data)

    def test_rejected_booking_form_preserves_submitted_fields(self):
        with patch('routes.datetime', wraps=datetime) as clock:
            clock.now.return_value = datetime(2026, 8, 2, 8)
            response = self.client.post('/booking', data={
                'experience_id': 1, 'visit_date': '2026-08-01', 'time_slot': '11:30 - 13:00',
                'guests_count': 3, 'selected_addons_json': '[{"id": "audio", "price": 0}]',
            })
        self.assertEqual(response.status_code, 400)
        self.assertIn(b'Visit date cannot be in the past.', response.data)
        self.assertRegex(response.data, rb'id="visit-date"[^>]*value="2026-08-01"')
        self.assertRegex(response.data, rb'data-slot="11:30 - 13:00"\s+aria-pressed="true"')
        self.assertIn(b'<option value="3" selected>', response.data)
        self.assertIn(b"""data-selected-addons='["audio"]'""", response.data)

    def test_api_book_experience_id_requires_integer_or_digit_string(self):
        with patch('routes.datetime', wraps=datetime) as clock:
            clock.now.return_value = datetime(2026, 8, 1, 8)
            payload = {'visit_date': '2026-08-02', 'time_slot': '09:30 - 11:00'}
            for value, status in ((1.9, 400), (1.0, 400), (True, 400), ('+1', 400), ('1', 200)):
                with self.subTest(value=value, value_type=type(value)):
                    response = self.client.post('/api/book', json={**payload, 'experience_id': value})
                    self.assertEqual(response.status_code, status)
        with self.app.app_context():
            self.assertEqual(database.get_db().execute('SELECT COUNT(*) FROM tickets').fetchone()[0], 1)

    def test_api_book_ignores_unhashable_addon_id(self):
        visit_date = (datetime.now().date() + timedelta(days=1)).isoformat()
        self.app.config['PROPAGATE_EXCEPTIONS'] = False
        response = self.client.post('/api/book', json={
            'experience_id': 1, 'visit_date': visit_date, 'time_slot': '09:30 - 11:00',
            'selected_addons': [{'id': ['docent']}, {'id': 'audio'}],
        })
        self.assertEqual(response.status_code, 200)
        with self.app.app_context():
            ticket = database.get_db().execute('SELECT total_price FROM tickets').fetchone()
        self.assertEqual(ticket['total_price'], 73.0)

    def test_today_booking_rejects_started_slot_and_accepts_later_slot(self):
        now = datetime(2026, 8, 1, 11, 0)
        data = {'experience_id': 1, 'visit_date': '2026-08-01', 'time_slot': '09:30 - 11:00'}
        with patch('routes.datetime', wraps=datetime) as clock:
            clock.now.return_value = now
            response = self.client.post('/booking', data=data)
            self.assertEqual(response.status_code, 400)
            self.assertIn(b'has already started', response.data)
            data['time_slot'] = '11:30 - 13:00'
            self.assertEqual(self.client.post('/booking', data=data).status_code, 302)

    def test_booking_retries_only_booking_code_collisions(self):
        visit_date = (datetime.now().date() + timedelta(days=1)).isoformat()
        with self.app.app_context(), patch('routes.generate_booking_code') as generate_code:
            db = database.get_db()
            generate_code.return_value = 'EXP-2026-FIRST'
            with self.assertRaises(sqlite3.IntegrityError):
                create_booking(db, 999, 1, visit_date, '09:30 - 11:00')
            generate_code.assert_called_once()

            ticket, error = create_booking(db, 1, 1, visit_date, '09:30 - 11:00')
            self.assertIsNone(error)
            generate_code.side_effect = [ticket['booking_code'], 'EXP-2026-NEXT']
            ticket, error = create_booking(db, 1, 1, visit_date, '09:30 - 11:00')
            self.assertIsNone(error)
            self.assertEqual(ticket['booking_code'], 'EXP-2026-NEXT')
