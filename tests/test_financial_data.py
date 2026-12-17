import os
import unittest
from unittest.mock import patch

from src.utils import financial_data


class ValidateTickerTests(unittest.TestCase):
    def test_trims_and_uppercases_ticker(self):
        self.assertEqual(financial_data.validate_ticker("  aapl "), "AAPL")

    def test_rejects_empty_or_path_like_symbols(self):
        for ticker in ("", "AAPL/..", "AAPL;DROP", "TOOLONGSYMBOL123"):
            with self.subTest(ticker=ticker), self.assertRaises(ValueError):
                financial_data.validate_ticker(ticker)


class SummarizePricesTests(unittest.TestCase):
    def test_calculates_return_and_annualized_volatility(self):
        summary = financial_data.summarize_prices([float(value) for value in range(100, 122)])

        self.assertEqual(summary["return_1m_pct"], 21.0)
        self.assertIsNone(summary["return_3m_pct"])
        self.assertIsNone(summary["return_6m_pct"])
        self.assertGreater(summary["volatility_20d_pct"], 0)
        self.assertAlmostEqual(summary["sma_20"], 111.5)
        self.assertEqual(summary["rsi_14"], 100.0)
        self.assertIsNone(summary["sma_50"])

    def test_summarizes_sma_rsi_and_macd_for_longer_history(self):
        prices = [100.0 + index for index in range(210)]
        summary = financial_data.summarize_prices(prices)

        self.assertEqual(summary["sma_20"], 299.5)
        self.assertEqual(summary["sma_50"], 284.5)
        self.assertEqual(summary["sma_200"], 209.5)
        self.assertEqual(summary["rsi_14"], 100.0)
        self.assertGreater(summary["macd_12_26"], 0)

    def test_ignores_invalid_values_and_handles_empty_history(self):
        summary = financial_data.summarize_prices([float("nan"), -1, 0])

        self.assertIsNone(summary["return_1m_pct"])
        self.assertIsNone(summary["volatility_20d_pct"])


class ProviderFallbackTests(unittest.TestCase):
    def test_falls_back_and_reports_primary_provider_failure(self):
        with (
            patch.dict(
                os.environ,
                {"DATA_PROVIDER": "yahoo", "DATA_FALLBACK_PROVIDER": "fmp"},
                clear=False,
            ),
            patch.dict(
                financial_data.PROVIDERS,
                {
                    "yahoo": lambda _: (_ for _ in ()).throw(RuntimeError("rate limited")),
                    "fmp": lambda ticker: {"ticker": ticker, "provider": "Financial Modeling Prep"},
                },
            ),
        ):
            snapshot, warnings = financial_data.get_market_snapshot("msft")

        self.assertEqual(snapshot["ticker"], "MSFT")
        self.assertEqual(snapshot["provider"], "Financial Modeling Prep")
        self.assertIn("rate limited", warnings[0])


if __name__ == "__main__":
    unittest.main()
