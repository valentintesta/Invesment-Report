import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from src.financial_research import draft_report


class FinancialReportOptionsTests(unittest.TestCase):
    @patch("src.financial_research.ChatOpenAI")
    def test_prompt_only_includes_selected_analysis_types(self, chat_openai):
        chat_openai.return_value.invoke.return_value = SimpleNamespace(content="Informe de prueba")
        state = {
            "ticker": "AAPL",
            "include_fundamental": False,
            "include_technical": False,
            "include_sentiment": False,
            "market_data": {
                "ticker": "AAPL",
                "price": 200.0,
                "pe_ratio": 30.0,
                "return_1m_pct": 5.0,
            },
            "news": [{"title": "Noticia que no debe incluirse"}],
            "web_research": [],
            "macro_data": {},
            "prior_research": [],
            "sources": [],
            "warnings": [],
        }

        with patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"}, clear=False):
            report = draft_report(state)

        system_prompt, research_prompt = chat_openai.return_value.invoke.call_args.args[0]
        self.assertEqual(report["report"], "Informe de prueba")
        self.assertNotIn("Análisis fundamental:", system_prompt.content)
        self.assertNotIn("Análisis técnico", system_prompt.content)
        self.assertNotIn("sentimiento", system_prompt.content.lower())
        self.assertNotIn("pe_ratio", research_prompt.content)
        self.assertNotIn("return_1m_pct", research_prompt.content)
        self.assertNotIn("Noticia que no debe incluirse", research_prompt.content)


if __name__ == "__main__":
    unittest.main()
