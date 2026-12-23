"""
test_concierge.py
-----------------
Tests for the Grounded AI Cultural Concierge.
Verifies interactive chat interface rendering, heuristic fallback matcher,
actionable booking recommendation tags, dynamic taste memory extraction,
and taste profile resets.
"""
import json
from unittest.mock import patch
import database
import re
from types import SimpleNamespace
from unittest.mock import patch
from tests.test_base import BaseTestCase


class ConciergeTestCase(BaseTestCase):
    """Verifies AI Concierge conversational discovery, grounded RAG parsing, and memory lifecycle."""

    def setUp(self):
        super().setUp()
        self.login('explorer@test.com', 'Password123!')

    def test_concierge_page_loads(self):
        """GET /concierge renders the AI guide interface for authenticated users."""
        response = self.client.get('/concierge')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'AI Cultural Concierge', response.data)
        self.assertIn(b'Taste Memory', response.data)

    def test_concierge_heuristic_fallback_matching_city(self):
        """POST /api/chat without Gemini API key uses grounded local heuristic matcher for Florence."""
        with patch.dict('os.environ', {'GEMINI_API_KEY': ''}):
            payload = {'message': 'I want to visit Florence and see Renaissance art.'}
            response = self.client.post(
                '/api/chat',
                data=json.dumps(payload),
                content_type='application/json'
            )
            self.assertEqual(response.status_code, 200)
            data = response.get_json()
            self.assertIn('response', data)
            self.assertIn('Uffizi VIP Masterpieces Tour', data['response'])
            # Verify recommendation card trigger tag
            self.assertIn('[RECOMMEND:', data['response'])
            self.assertIn('id=1', data['response'])

    def test_concierge_heuristic_fallback_matching_theme(self):
        """POST /api/chat matches Ancient Rome theme accurately."""
        with patch.dict('os.environ', {'GEMINI_API_KEY': ''}):
            payload = {'message': 'Tell me about Ancient Rome gladiators.'}
            response = self.client.post(
                '/api/chat',
                data=json.dumps(payload),
                content_type='application/json'
            )
            self.assertEqual(response.status_code, 200)
            data = response.get_json()
            self.assertIn('Colosseum & Roman Forum Twilight Walk', data['response'])
            self.assertIn('id=2', data['response'])

    def test_concierge_fallback_flags_offline_mode(self):
        """The heuristic fallback response is flagged offline=True for the UI banner."""
        with patch.dict('os.environ', {'GEMINI_API_KEY': ''}):
            response = self.client.post(
                '/api/chat',
                data=json.dumps({'message': 'Something about Venice'}),
                content_type='application/json'
            )
            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.get_json()['offline'])

    def test_concierge_empty_message_rejected(self):
        """POST /api/chat rejects empty or whitespace-only messages."""
        payload = {'message': '   '}
        response = self.client.post(
            '/api/chat',
            data=json.dumps(payload),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 400)

    @patch('routes._call_gemini_concierge')
    def test_concierge_gemini_rag_and_taste_memory_update(self, mock_gemini):
        """POST /api/chat with Gemini RAG extracts updated taste profile and persists it to SQLite."""
        mock_response_text = (
            "Benvenuto! For an extraordinary visit, I recommend the Uffizi VIP tour.\n\n"
            "[RECOMMEND: id=1, title=\"Uffizi VIP Masterpieces Tour\", city=\"Florence\", price=65.00]"
        )
        mock_updated_profile = (
            "### Cultural Taste Profile\n"
            "- **Primary Interests:** Botticelli, Renaissance Painting\n"
            "- **Visit Pacing:** Unrushed & Curated\n"
            "- **Favorite Cities:** Florence"
        )
        mock_gemini.return_value = (mock_response_text, mock_updated_profile)

        with patch.dict('os.environ', {'GEMINI_API_KEY': 'mock_valid_key'}):
            payload = {'message': 'I love Botticelli and want an unrushed pace in Florence.'}
            response = self.client.post(
                '/api/chat',
                data=json.dumps(payload),
                content_type='application/json'
            )
            self.assertEqual(response.status_code, 200)
            data = response.get_json()
            self.assertIn('Uffizi VIP Masterpieces Tour', data['response'])
            self.assertEqual(data['updated_profile'], mock_updated_profile)
            self.assertFalse(data['offline'])

            # Verify SQLite database updated
            with self.app.app_context():
                db = database.get_db()
                user = db.execute("SELECT preferences FROM users WHERE id = 1").fetchone()
                self.assertEqual(user['preferences'], mock_updated_profile)

    def test_pending_gemini_reply_does_not_restore_reset_profile(self):
        def finish_reply(**kwargs):
            self.assertIsNotNone(kwargs['current_profile'])
            with self.app.app_context():
                self.assertEqual(self.client.post('/api/profile/reset-memory').status_code, 200)
            return 'Benvenuto!', 'Stale profile'

        with patch.dict('os.environ', {'GEMINI_API_KEY': 'mock_valid_key'}), \
                patch('routes._call_gemini_concierge', side_effect=finish_reply):
            response = self.client.post('/api/chat', json={'message': 'Florence'})
        self.assertFalse(response.get_json()['offline'])
        self.assertIsNone(response.get_json()['updated_profile'])
        with self.app.app_context():
            row = database.get_db().execute('SELECT preferences FROM users WHERE id = 1').fetchone()
            self.assertIsNone(row['preferences'])

    def test_stored_taste_profile_is_escaped_in_page(self):
        """A taste profile containing markup is rendered as text, never as HTML."""
        with self.app.app_context():
            db = database.get_db()
            db.execute(
                "UPDATE users SET preferences = ? WHERE id = 1",
                ("<script>alert('xss')</script>",)
            )
            db.commit()
        res = self.client.get('/concierge')
        body = res.get_data(as_text=True)
        self.assertNotIn("<script>alert('xss')</script>", body)
        self.assertIn("&lt;script&gt;", body)

    def test_reset_taste_memory(self):
        """POST /api/profile/reset-memory clears user's cultural taste profile."""
        response = self.client.post('/api/profile/reset-memory')
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertTrue(data['success'])

        with self.app.app_context():
            db = database.get_db()
            user = db.execute("SELECT preferences FROM users WHERE id = 1").fetchone()
            self.assertIsNone(user['preferences'])

    def test_json_endpoints_reject_bad_bodies_with_json_errors(self):
        self.app.config['PROPAGATE_EXCEPTIONS'] = False
        for path in ('/api/chat', '/api/book', '/api/feedback'):
            for body, content_type in (
                ('[1]', 'application/json'), ('null', 'application/json'),
                ('"message"', 'application/json'), ('42', 'application/json'),
                ('{', 'application/json'), ('{}', 'text/plain'),
            ):
                with self.subTest(path=path, body=body, content_type=content_type):
                    with patch.dict('os.environ', {'GEMINI_API_KEY': ''}):
                        response = self.client.post(path, data=body, content_type=content_type)
                    self.assertEqual(response.status_code, 400)
                    self.assertTrue(response.is_json)
                    self.assertIn('error', response.get_json())

    def test_chat_validates_type_and_message_length(self):
        self.app.config['PROPAGATE_EXCEPTIONS'] = False
        with patch.dict('os.environ', {'GEMINI_API_KEY': ''}):
            for message in (['Florence'], None, 'x' * 1001, ' ' + 'x' * 1000):
                with self.subTest(type=type(message).__name__):
                    response = self.client.post('/api/chat', json={'message': message})
                    self.assertEqual(response.status_code, 400)
                    self.assertIn('error', response.get_json())
            self.assertEqual(self.client.post('/api/chat', json={'message': 'x' * 1000}).status_code, 200)
        page = self.client.get('/concierge')
        self.assertRegex(page.get_data(as_text=True), r'<input[^>]+id="chat-input"[^>]+maxlength="1000"')

    @patch('routes._call_gemini_concierge')
    def test_gemini_recommendation_tags_use_only_catalog_data(self, call_gemini):
        call_gemini.return_value = (
            'Start [RECOMMEND: id=1, title="Invented", city="Venice", price=0.01] '
            '[RECOMMEND: price=1, id=2] [RECOMMEND: id=999] '
            '[RECOMMEND: title="Unknown, id=1, place"] End', None,
        )
        with patch.dict('os.environ', {'GEMINI_API_KEY': 'mock_valid_key'}):
            response = self.client.post('/api/chat', json={'message': 'Any suggestions?'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()['response'], (
            'Start [RECOMMEND: id=1, title="Uffizi VIP Masterpieces Tour", city="Florence", price=65.00] '
            '[RECOMMEND: id=2, title="Colosseum & Roman Forum Twilight Walk", city="Rome", price=55.00] '
            '  End'
        ))

    @patch('google.genai.Client', autospec=True)
    def test_genai_client_prompt_timeout_profile_split_and_model_fallback(self, client):
        with self.app.app_context():
            db = database.get_db()
            db.execute("UPDATE experiences SET title = 'Renaissance Immersion' WHERE id = 1")
            db.commit()
        generate = client.return_value.__enter__.return_value.models.generate_content
        generate.side_effect = [
            RuntimeError('Model unavailable'),
            SimpleNamespace(text='Welcome! ---TASTE_PROFILE--- ### Cultural Taste Profile'),
        ]
        with patch.dict('os.environ', {'GEMINI_API_KEY': 'mock_valid_key', 'GEMINI_MODEL': 'mock-primary'}):
            response = self.client.post('/api/chat', json={'message': 'Florence'})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.get_json()['offline'])
        self.assertEqual(response.get_json()['response'], 'Welcome!')
        self.assertEqual(response.get_json()['updated_profile'], '### Cultural Taste Profile')
        self.assertEqual(client.call_args.kwargs['api_key'], 'mock_valid_key')
        self.assertEqual(client.call_args.kwargs['http_options'].timeout, 30000)
        self.assertEqual(client.call_args.kwargs['http_options'].api_version, 'v1beta')

        attempts = [call.kwargs for call in generate.call_args_list]
        self.assertEqual([attempt['model'] for attempt in attempts], ['mock-primary', 'gemini-flash-lite-latest'])
        for attempt in attempts:
            self.assertEqual(attempt['contents'], 'Florence')
            prompt = attempt['config'].system_instruction
            self.assertIn('GROUNDED CATALOG', prompt)
            self.assertIn('ID: 1 | Title: "Renaissance Immersion" | City: Florence', prompt)
            self.assertIn('For example: [RECOMMEND: id=1, title="Renaissance Immersion"', prompt)

    def test_recommendation_card_title_class_has_bold_weight(self):
        page = self.client.get('/concierge').get_data(as_text=True)
        stylesheets = re.findall(r'<link rel="stylesheet" href="(/static/[^"]+)"', page)
        css = []
        for path in stylesheets:
            with self.client.get(path) as response:
                css.append(response.get_data(as_text=True))
        self.assertIsNotNone(re.search(r'\.font-bold\s*\{[^}]*font-weight:\s*(?:bold|[7-9]00)\s*;', '\n'.join(css)))
