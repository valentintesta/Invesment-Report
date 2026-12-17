import math
import os
from typing import Any
from urllib.parse import quote

import requests
import yfinance as yf
from curl_cffi.requests.exceptions import RequestException as CurlRequestException
from yfinance.exceptions import YFException


PROVIDER_ERRORS = (
    CurlRequestException,
    IndexError,
    KeyError,
    RuntimeError,
    TypeError,
    ValueError,
    requests.RequestException,
    YFException,
)


def validate_ticker(ticker: str) -> str:
    symbol = ticker.strip().upper()
    if not symbol or len(symbol) > 15 or any(
        character not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.^=_-" for character in symbol
    ):
        raise ValueError("Ingresa un símbolo bursátil válido, por ejemplo AAPL o MSFT.")
    return symbol


def _number(value: Any) -> float | None:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def summarize_prices(closes: list[float]) -> dict[str, float | None]:
    prices = [price for value in closes if (price := _number(value)) is not None and price > 0]
    if not prices:
        return {
            "return_1m_pct": None,
            "return_3m_pct": None,
            "return_6m_pct": None,
            "volatility_20d_pct": None,
            "sma_20": None,
            "sma_50": None,
            "sma_200": None,
            "rsi_14": None,
            "macd_12_26": None,
        }

    def period_return(days: int) -> float | None:
        if len(prices) <= days:
            return None
        return round((prices[-1] / prices[-days - 1] - 1) * 100, 2)

    daily_returns = [
        prices[index] / prices[index - 1] - 1
        for index in range(max(1, len(prices) - 20), len(prices))
        if prices[index - 1] > 0
    ]
    volatility = None
    if len(daily_returns) > 1:
        average = sum(daily_returns) / len(daily_returns)
        variance = sum((value - average) ** 2 for value in daily_returns) / (len(daily_returns) - 1)
        volatility = round(math.sqrt(variance) * math.sqrt(252) * 100, 2)

    def moving_average(days: int) -> float | None:
        if len(prices) < days:
            return None
        return round(sum(prices[-days:]) / days, 4)

    rsi = None
    if len(prices) > 14:
        recent_changes = [
            prices[index] - prices[index - 1]
            for index in range(len(prices) - 14, len(prices))
        ]
        average_gain = sum(max(change, 0) for change in recent_changes) / 14
        average_loss = sum(max(-change, 0) for change in recent_changes) / 14
        if average_loss == 0:
            rsi = 100.0 if average_gain > 0 else None
        else:
            rsi = round(100 - 100 / (1 + average_gain / average_loss), 2)

    def exponential_average(values: list[float], period: int) -> float:
        average = sum(values[:period]) / period
        multiplier = 2 / (period + 1)
        for value in values[period:]:
            average = (value - average) * multiplier + average
        return average

    macd = None
    if len(prices) >= 26:
        macd = round(
            exponential_average(prices, 12) - exponential_average(prices, 26),
            4,
        )

    return {
        "return_1m_pct": period_return(21),
        "return_3m_pct": period_return(63),
        "return_6m_pct": period_return(126),
        "volatility_20d_pct": volatility,
        "sma_20": moving_average(20),
        "sma_50": moving_average(50),
        "sma_200": moving_average(200),
        "rsi_14": rsi,
        "macd_12_26": macd,
    }


def _yahoo_snapshot(ticker: str) -> dict[str, Any]:
    instrument = yf.Ticker(ticker)
    history = instrument.history(period="1y", auto_adjust=True)
    if history.empty or "Close" not in history:
        raise RuntimeError(f"Yahoo Finance no devolvió precios para {ticker}.")

    info = instrument.get_info()
    closes = [_number(value) for value in history["Close"].dropna().tolist()]
    closes = [value for value in closes if value is not None]
    if not closes:
        raise RuntimeError(f"Yahoo Finance no devolvió precios de cierre válidos para {ticker}.")

    latest = closes[-1]
    previous = closes[-2] if len(closes) > 1 else None
    dividend_yield = _number(info.get("dividendYield"))
    return {
        "ticker": ticker,
        "provider": "Yahoo Finance",
        "name": info.get("shortName") or info.get("longName") or ticker,
        "exchange": info.get("exchange") or info.get("fullExchangeName"),
        "currency": info.get("currency"),
        "sector": info.get("sector"),
        "industry": info.get("industry"),
        "price": latest,
        "day_change_pct": round((latest / previous - 1) * 100, 2) if previous else None,
        "market_cap": _number(info.get("marketCap")),
        "pe_ratio": _number(info.get("trailingPE")),
        "forward_pe": _number(info.get("forwardPE")),
        "dividend_yield_pct": round(dividend_yield * 100, 2) if dividend_yield is not None else None,
        "52_week_high": _number(info.get("fiftyTwoWeekHigh")),
        "52_week_low": _number(info.get("fiftyTwoWeekLow")),
        "average_volume": _number(info.get("averageVolume")),
        **summarize_prices(closes),
        "source_url": f"https://finance.yahoo.com/quote/{quote(ticker, safe='')}/",
    }


def _fmp_snapshot(ticker: str) -> dict[str, Any]:
    api_key = os.getenv("FMP_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("FMP_API_KEY no está configurada.")

    base = "https://financialmodelingprep.com/stable"
    quote_response = requests.get(
        f"{base}/quote",
        params={"symbol": ticker, "apikey": api_key},
        timeout=20,
    )
    quote_response.raise_for_status()
    quote_rows = quote_response.json()
    if not isinstance(quote_rows, list) or not quote_rows:
        raise RuntimeError(f"FMP no devolvió una cotización para {ticker}.")
    row = quote_rows[0]

    profile_response = requests.get(
        f"{base}/profile",
        params={"symbol": ticker, "apikey": api_key},
        timeout=20,
    )
    profile_response.raise_for_status()
    profile_rows = profile_response.json()
    profile = profile_rows[0] if isinstance(profile_rows, list) and profile_rows else {}

    price = _number(row.get("price"))
    if price is None:
        raise RuntimeError(f"FMP no devolvió un precio válido para {ticker}.")

    return {
        "ticker": ticker,
        "provider": "Financial Modeling Prep",
        "name": profile.get("companyName") or ticker,
        "exchange": profile.get("exchangeShortName") or row.get("exchange"),
        "currency": profile.get("currency"),
        "sector": profile.get("sector"),
        "industry": profile.get("industry"),
        "price": price,
        "day_change_pct": _number(row.get("changePercentage")),
        "market_cap": _number(profile.get("marketCap") or row.get("marketCap")),
        "pe_ratio": _number(row.get("pe")),
        "forward_pe": None,
        "dividend_yield_pct": _number(row.get("dividendYield")),
        "52_week_high": _number(row.get("yearHigh")),
        "52_week_low": _number(row.get("yearLow")),
        "average_volume": _number(row.get("volume")),
        "return_1m_pct": None,
        "return_3m_pct": None,
        "return_6m_pct": None,
        "volatility_20d_pct": None,
        "source_url": "https://financialmodelingprep.com/",
    }


def _alphavantage_snapshot(ticker: str) -> dict[str, Any]:
    api_key = os.getenv("ALPHA_VANTAGE_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("ALPHA_VANTAGE_API_KEY no está configurada.")

    overview_response = requests.get(
        "https://www.alphavantage.co/query",
        params={"function": "OVERVIEW", "symbol": ticker, "apikey": api_key},
        timeout=20,
    )
    overview_response.raise_for_status()
    overview = overview_response.json()
    if not overview.get("Symbol"):
        detail = overview.get("Note") or overview.get("Information") or "símbolo no disponible"
        raise RuntimeError(f"Alpha Vantage no devolvió datos de la empresa: {detail}")

    prices_response = requests.get(
        "https://www.alphavantage.co/query",
        params={
            "function": "TIME_SERIES_DAILY",
            "symbol": ticker,
            "outputsize": "full",
            "apikey": api_key,
        },
        timeout=20,
    )
    prices_response.raise_for_status()
    payload = prices_response.json()
    series = payload.get("Time Series (Daily)")
    if not isinstance(series, dict) or not series:
        detail = payload.get("Note") or payload.get("Information") or "historial no disponible"
        raise RuntimeError(f"Alpha Vantage no devolvió precios diarios: {detail}")

    dates = sorted(series, reverse=True)
    closes = [_number(series[date].get("4. close")) for date in dates]
    closes = [value for value in closes if value is not None]
    if not closes:
        raise RuntimeError(f"Alpha Vantage no devolvió precios de cierre válidos para {ticker}.")
    latest = closes[0]
    previous = closes[1] if len(closes) > 1 else None
    dividend_yield = _number(overview.get("DividendYield"))

    return {
        "ticker": ticker,
        "provider": "Alpha Vantage",
        "name": overview.get("Name") or ticker,
        "exchange": overview.get("Exchange"),
        "currency": overview.get("Currency"),
        "sector": overview.get("Sector"),
        "industry": overview.get("Industry"),
        "price": latest,
        "day_change_pct": round((latest / previous - 1) * 100, 2) if previous else None,
        "market_cap": _number(overview.get("MarketCapitalization")),
        "pe_ratio": _number(overview.get("PERatio")),
        "forward_pe": _number(overview.get("ForwardPE")),
        "dividend_yield_pct": round(dividend_yield * 100, 2) if dividend_yield is not None else None,
        "52_week_high": _number(overview.get("52WeekHigh")),
        "52_week_low": _number(overview.get("52WeekLow")),
        "average_volume": None,
        **summarize_prices(list(reversed(closes))),
        "source_url": (
            "https://www.alphavantage.co/query?function=OVERVIEW"
            f"&symbol={quote(ticker, safe='')}"
        ),
    }


PROVIDERS = {
    "yahoo": _yahoo_snapshot,
    "yfinance": _yahoo_snapshot,
    "fmp": _fmp_snapshot,
    "alphavantage": _alphavantage_snapshot,
    "alpha_vantage": _alphavantage_snapshot,
}


def get_market_snapshot(ticker: str) -> tuple[dict[str, Any], list[str]]:
    symbol = validate_ticker(ticker)
    primary = os.getenv("DATA_PROVIDER", "yfinance").strip().lower()
    fallback = os.getenv("DATA_FALLBACK_PROVIDER", "fmp").strip().lower()
    if primary not in PROVIDERS:
        raise ValueError(f"DATA_PROVIDER no reconocido: {primary}")
    if fallback not in PROVIDERS:
        raise ValueError(f"DATA_FALLBACK_PROVIDER no reconocido: {fallback}")

    try:
        return PROVIDERS[primary](symbol), []
    except PROVIDER_ERRORS as primary_error:
        if fallback == primary:
            raise RuntimeError(f"Falló el proveedor {primary}: {primary_error}") from primary_error
        try:
            snapshot = PROVIDERS[fallback](symbol)
        except PROVIDER_ERRORS as fallback_error:
            raise RuntimeError(
                f"Fallaron los proveedores {primary} ({primary_error}) y "
                f"{fallback} ({fallback_error}). Revisa las claves y los límites de las API."
            ) from fallback_error
        warning = (
            f"El proveedor principal {primary} falló; se usó {fallback}. "
            f"Detalle del proveedor principal: {primary_error}"
        )
        return snapshot, [warning]
