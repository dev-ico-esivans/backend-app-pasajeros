"""Los enlaces del consentimiento deben servir los documentos de la APP."""
import unittest

from fastapi.testclient import TestClient

from app.main import app


class LegalDocumentsTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def _fetch(self, path):
        response = self.client.get(path)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.headers["content-type"], "application/pdf")
        self.assertTrue(response.content.startswith(b"%PDF"))
        return response

    def test_terms_are_public_and_are_the_app_document(self):
        response = self._fetch("/api/legal/terms/")
        self.assertIn("inline", response.headers["content-disposition"])
        self.assertIn(
            "Terminos_y_Condiciones_APP_ESIVANS",
            response.headers["content-disposition"],
        )

    def test_privacy_is_public_and_is_the_app_document(self):
        response = self._fetch("/api/legal/privacy/")
        self.assertIn(
            "Politica_de_Privacidad_APP_ESIVANS",
            response.headers["content-disposition"],
        )

    def test_documents_are_different_files(self):
        terms = self._fetch("/api/legal/terms/").content
        privacy = self._fetch("/api/legal/privacy/").content
        self.assertNotEqual(terms, privacy)

    def test_no_authentication_required(self):
        # El usuario los lee ANTES de registrarse: sin sesión, sin cabeceras.
        for path in ("/api/legal/terms/", "/api/legal/privacy/"):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)


if __name__ == "__main__":
    unittest.main()
