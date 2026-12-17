import unittest

from src.utils.report_export import render_pdf


class ReportExportTests(unittest.TestCase):
    def test_renders_a_pdf_document(self):
        pdf = render_pdf("# Informe AAPL\n\n## Resumen\n\nAnálisis de prueba.")

        self.assertTrue(pdf.startswith(b"%PDF-"))


if __name__ == "__main__":
    unittest.main()
