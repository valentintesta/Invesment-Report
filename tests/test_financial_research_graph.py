import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from src.financial_research import graph


class FinancialResearchGraphTests(unittest.TestCase):
    @patch("src.financial_research.Path.write_text")
    @patch("src.financial_research.save_research")
    @patch("src.financial_research.ChatOpenAI")
    @patch("src.financial_research.get_market_snapshot")
    def test_runs_selected_analysis_and_generates_one_complete_report(
        self, get_snapshot, chat_openai, save_research, write_text
    ):
        get_snapshot.return_value = (
            {
                "ticker": "AAPL",
                "name": "Apple",
                "price": 200.0,
                "pe_ratio": 30.0,
                "return_1m_pct": 5.0,
                "source_url": "https://finance.yahoo.com/quote/AAPL/",
            },
            [],
        )
        chat_openai.return_value.invoke.return_value = SimpleNamespace(
            content="# Informe de prueba"
        )
        state = {
            "ticker": "AAPL",
            "include_fundamental": True,
            "include_technical": True,
            "include_sentiment": False,
            "report_format": "markdown",
        }

        with patch.dict(
            os.environ,
            {
                "OPENAI_API_KEY": "test-key",
                "NEWS_API_KEY": "",
                "TAVILY_API_KEY": "",
                "FRED_API_KEY": "",
                "VECTOR_STORE_PROVIDER": "none",
            },
            clear=False,
        ):
            result = graph.invoke(state)

        chat_openai.return_value.invoke.assert_called_once()
        write_text.assert_called_once_with("# Informe de prueba", encoding="utf-8")
        save_research.assert_called_once_with("AAPL", "# Informe de prueba")
        self.assertIn("Análisis fundamental:", chat_openai.return_value.invoke.call_args.args[0][0].content)
        self.assertIn("Análisis técnico", chat_openai.return_value.invoke.call_args.args[0][0].content)
        self.assertNotIn("sentimiento", chat_openai.return_value.invoke.call_args.args[0][0].content.lower())
        self.assertNotIn("Noticia", chat_openai.return_value.invoke.call_args.args[0][1].content)
        self.assertEqual(result["report"], "# Informe de prueba")
        self.assertTrue(result["report_path"].endswith(".md"))


if __name__ == "__main__":
    unittest.main()
