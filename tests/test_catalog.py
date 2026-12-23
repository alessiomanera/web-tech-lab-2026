"""
test_catalog.py
---------------
Tests for the Experience & Museum Catalog Directory.
Verifies multi-criteria filtering, search keyword querying, and detail views.
"""
from unittest.mock import patch
from seed import seed_db
from tests.test_base import BaseTestCase


class CatalogTestCase(BaseTestCase):
    """Verifies catalog directory routes, dynamic SQL filters, and detail pages."""

    def test_home_page(self):
        """GET / renders the landing page with featured cultural packages."""
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Italy Experience', response.data)
        self.assertIn(b'Uffizi VIP Masterpieces Tour', response.data)

    def test_experiences_catalog_all(self):
        """GET /experiences renders the full catalog with all experiences."""
        response = self.client.get('/experiences')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Uffizi VIP Masterpieces Tour', response.data)
        self.assertIn(b'Colosseum &amp; Roman Forum Twilight Walk', response.data)

    def test_experiences_filter_by_city(self):
        """GET /experiences?city=Florence filters experiences strictly to Florence."""
        response = self.client.get('/experiences?city=Florence')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Uffizi VIP Masterpieces Tour', response.data)
        self.assertNotIn(b'Colosseum &amp; Roman Forum Twilight Walk', response.data)

    def test_experiences_filter_by_theme(self):
        """GET /experiences?theme=Ancient+Rome filters experiences strictly to Ancient Rome."""
        response = self.client.get('/experiences?theme=Ancient Rome')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Colosseum &amp; Roman Forum Twilight Walk', response.data)
        self.assertNotIn(b'Uffizi VIP Masterpieces Tour', response.data)

    def test_experiences_search_query(self):
        """GET /experiences?q=Botticelli performs keyword search across highlights/title/description."""
        response = self.client.get('/experiences?q=Botticelli')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Uffizi VIP Masterpieces Tour', response.data)
        self.assertNotIn(b'Colosseum & Roman Forum Twilight Walk', response.data)

    def test_experience_detail_valid(self):
        """GET /experiences/<id> renders detailed page with full itinerary and perks."""
        response = self.client.get('/experiences/1')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Uffizi VIP Masterpieces Tour', response.data)
        self.assertIn(b'Botticelli Birth of Venus', response.data)
        self.assertIn(b'Private Art Historian', response.data)

    def test_experience_detail_not_found(self):
        """GET /experiences/<invalid_id> returns 404."""
        response = self.client.get('/experiences/999')
        self.assertEqual(response.status_code, 404)

    def test_missing_experience_renders_custom_404_page(self):
        """A nonexistent experience id renders the branded 404 template."""
        response = self.client.get('/experiences/9999')
        self.assertEqual(response.status_code, 404)
        self.assertIn('Page Not Found', response.get_data(as_text=True))

    def test_experience_detail_outside_sqlite_integer_range_is_not_found(self):
        self.app.config['PROPAGATE_EXCEPTIONS'] = False
        self.assertEqual(self.client.get('/experiences/9223372036854775808').status_code, 404)

    def test_catalog_keeps_theme_in_search_and_city_links(self):
        html = self.client.get('/experiences?theme=Renaissance').get_data(as_text=True)
        self.assertIn('name="theme" value="Renaissance"', html)
        self.assertIn('city=Florence&amp;theme=Renaissance', html)
        self.assertIn('href="/experiences" class="cta-button cta-button-outline cta-button-reset"', html)

    def test_museums_directory(self):
        """GET /museums renders the list of baseline cultural institutions."""
        response = self.client.get('/museums')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Galleria degli Uffizi', response.data)

    def test_seed_catalog_search_covers_theme_highlights_and_museum(self):
        with patch('seed.create_app', return_value=self.app), patch('builtins.print'):
            seed_db()

        cases = (
            ({'q': 'Baroque', 'city': 'Rome', 'theme': 'High Baroque'}, b'Caravaggio in Private'),
            ({'q': 'Uffizi', 'city': 'Florence'}, b'Botticelli Immersion'),
            ({'q': 'Egizio', 'city': 'Turin'}, b'Golden Papyrus Quest'),
            ({'q': 'Arno River panorama', 'city': 'Florence'}, b'Botticelli Immersion'),
        )
        for params, title in cases:
            with self.subTest(params=params):
                response = self.client.get('/experiences', query_string=params)
                self.assertEqual(response.status_code, 200)
                self.assertIn(title, response.data)

        for filters in ({'city': 'Turin'}, {'theme': 'High Baroque'}):
            response = self.client.get('/experiences', query_string={'q': 'Uffizi', **filters})
            self.assertNotIn(b'Botticelli Immersion', response.data)
