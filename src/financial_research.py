import json
import os
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any
import operator

import requests
from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph
from typing_extensions import NotRequired, TypedDict

from src.utils.financial_data import get_market_snapshot, validate_ticker
from src.utils.knowledge_base import find_related_research, save_research


load_dotenv()


class FinancialResearchState(TypedDict):
    ticker: str
    include_fundamental: NotRequired[bool]
    include_technical: NotRequired[bool]
    include_sentiment: NotRequired[bool]
    report_format: NotRequired[str]
    market_data: NotRequired[dict[str, Any]]
    news: Annotated[list[dict[str, str]], operator.add]
    web_research: Annotated[list[dict[str, str]], operator.add]
    macro_data: NotRequired[dict[str, Any]]
    prior_research: NotRequired[list[str]]
    sources: Annotated[list[str], operator.add]
    warnings: Annotated[list[str], operator.add]
    report: NotRequired[str]
    report_path: NotRequired[str]


def collect_market_data(state: FinancialResearchState) -> dict[str, Any]:
    ticker = validate_ticker(state["ticker"])
    snapshot, warnings = get_market_snapshot(ticker)
    return {
        "market_data": snapshot,
        "sources": [snapshot["source_url"]],
        "warnings": warnings,
    }


def collect_news(state: FinancialResearchState) -> dict[str, Any]:
    ticker = validate_ticker(state["ticker"])
    if not state.get("include_sentiment", True):
        return {"news": []}

    api_key = os.getenv("NEWS_API_KEY", "").strip()
    if not api_key:
        return {
            "news": [],
            "warnings": ["NEWS_API_KEY no está configurada; se omite la búsqueda de noticias."],
        }

    try:
        response = requests.get(
            "https://newsapi.org/v2/everything",
            params={
                "q": ticker,
                "sortBy": "publishedAt",
                "pageSize": 8,
                "language": "en",
                "apiKey": api_key,
            },
            timeout=20,
        )
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict) or payload.get("status") != "ok":
            detail = payload.get("message", "respuesta inválida") if isinstance(payload, dict) else "respuesta inválida"
            raise RuntimeError(f"NewsAPI respondió con error: {detail}")
    except (requests.RequestException, RuntimeError, TypeError, ValueError) as error:
        return {
            "news": [],
            "warnings": [f"No se pudieron obtener noticias de NewsAPI: {error}"],
        }

    articles = [
        {
            "title": article.get("title") or "Sin título",
            "description": article.get("description") or "",
            "url": article.get("url") or "",
            "published_at": article.get("publishedAt") or "",
            "source": (article.get("source") or {}).get("name") or "NewsAPI",
        }
        for article in payload.get("articles", [])
        if article.get("url")
    ]
    return {
        "news": articles,
        "sources": [article["url"] for article in articles],
    }


def collect_web_research(state: FinancialResearchState) -> dict[str, Any]:
    ticker = validate_ticker(state["ticker"])
    search_areas = []
    if state.get("include_fundamental", True):
        search_areas.extend(["earnings", "valuation", "business fundamentals"])
    if state.get("include_technical", True):
        search_areas.extend(["price trend", "technical analysis"])
    if state.get("include_sentiment", True):
        search_areas.extend(["latest news", "market sentiment"])
    if not search_areas:
        return {"web_research": []}

    if not os.getenv("TAVILY_API_KEY", "").strip():
        return {
            "web_research": [],
            "warnings": ["TAVILY_API_KEY no está configurada; se omite la búsqueda web."],
        }

    from langchain_tavily import TavilySearch

    search = TavilySearch(max_results=6)
    try:
        result = search.invoke(
            {"query": f"{ticker} stock outlook risks analyst " + " ".join(search_areas)}
        )
    except (requests.RequestException, RuntimeError, ValueError) as error:
        return {
            "web_research": [],
            "warnings": [f"No se pudo completar la búsqueda web de Tavily: {error}"],
        }
    results = result.get("results", result) if isinstance(result, dict) else result
    if not isinstance(results, list):
        raise RuntimeError("Tavily devolvió resultados en un formato inesperado.")

    documents = [
        {
            "title": str(item.get("title") or "Resultado web"),
            "content": str(item.get("content") or "")[:5000],
            "url": str(item.get("url") or ""),
        }
        for item in results
        if isinstance(item, dict) and item.get("url")
    ]
    return {
        "web_research": documents,
        "sources": [document["url"] for document in documents],
    }


def collect_macro_data(_: FinancialResearchState) -> dict[str, Any]:
    api_key = os.getenv("FRED_API_KEY", "").strip()
    if not api_key:
        return {
            "macro_data": {},
            "warnings": ["FRED_API_KEY no está configurada; se omiten los indicadores macroeconómicos."],
        }

    series = {
        "Tasa de desempleo (UNRATE)": "UNRATE",
        "Índice de precios al consumidor (CPIAUCSL)": "CPIAUCSL",
        "Tasa de fondos federales (FEDFUNDS)": "FEDFUNDS",
        "PIB (GDP)": "GDP",
    }
    macro_data: dict[str, Any] = {}
    try:
        for label, series_id in series.items():
            response = requests.get(
                "https://api.stlouisfed.org/fred/series/observations",
                params={
                    "series_id": series_id,
                    "api_key": api_key,
                    "file_type": "json",
                    "sort_order": "desc",
                    "limit": 1,
                },
                timeout=20,
            )
            response.raise_for_status()
            observations = response.json().get("observations", [])
            if observations:
                observation = observations[0]
                macro_data[label] = {
                    "value": observation.get("value"),
                    "date": observation.get("date"),
                }
    except (requests.RequestException, AttributeError, KeyError, TypeError, ValueError) as error:
        return {
            "macro_data": macro_data,
            "warnings": [f"No se pudieron obtener todos los datos de FRED: {error}"],
            "sources": ["https://fred.stlouisfed.org/"],
        }

    source = "https://fred.stlouisfed.org/"
    return {"macro_data": macro_data, "sources": [source]}


def collect_prior_research(state: FinancialResearchState) -> dict[str, Any]:
    ticker = validate_ticker(state["ticker"])
    try:
        reports = find_related_research(ticker)
    except (ImportError, OSError, RuntimeError, ValueError, requests.RequestException) as error:
        return {
            "prior_research": [],
            "warnings": [f"No se pudo consultar la base Chroma local: {error}"],
        }
    return {"prior_research": reports}


def draft_report(state: FinancialResearchState) -> dict[str, str]:
    if not os.getenv("OPENAI_API_KEY", "").strip():
        raise RuntimeError(
            "Falta OPENAI_API_KEY. Configúrala en el archivo .env antes de iniciar la investigación."
        )

    sources = list(dict.fromkeys(state.get("sources", [])))
    numbered_sources = "\n".join(
        f"[{index}] {url}" for index, url in enumerate(sources, start=1)
    )
    include_fundamental = state.get("include_fundamental", True)
    include_technical = state.get("include_technical", True)
    include_sentiment = state.get("include_sentiment", True)
    market_data = state.get("market_data", {})
    fundamental_fields = {
        "sector",
        "industry",
        "market_cap",
        "pe_ratio",
        "forward_pe",
        "dividend_yield_pct",
    }
    technical_fields = {
        "day_change_pct",
        "return_1m_pct",
        "return_3m_pct",
        "return_6m_pct",
        "volatility_20d_pct",
        "sma_20",
        "sma_50",
        "sma_200",
        "rsi_14",
        "macd_12_26",
        "52_week_high",
        "52_week_low",
        "average_volume",
    }
    selected_market_data = {
        key: value
        for key, value in market_data.items()
        if (include_fundamental or key not in fundamental_fields)
        and (include_technical or key not in technical_fields)
    }
    research = {
        "market_data": selected_market_data,
        "news": state.get("news", []) if include_sentiment else [],
        "web_research": state.get("web_research", []),
        "macro_data": state.get("macro_data", {}),
        "previous_local_research": state.get("prior_research", []),
        "data_limitations": state.get("warnings", []),
    }

    requested_sections = ["## Resumen ejecutivo"]
    if include_fundamental:
        requested_sections.append("## Análisis fundamental: negocio y valoración")
    if include_technical:
        requested_sections.append("## Análisis técnico y desempeño de mercado")
    if include_sentiment:
        requested_sections.extend(
            [
                "## Noticias y catalizadores",
                "## Análisis de sentimiento (positivo, neutral o negativo)",
            ]
        )
    requested_sections.extend(
        [
            "## Contexto macroeconómico",
            "## Escenarios y horizonte de inversión",
            "## Recomendación accionable",
        ]
    )
    sections = "\n".join(requested_sections)
    sentiment_instruction = (
        "Cuando incluyas sentimiento, clasifícalo como positivo, neutral o negativo, explica "
        "la tendencia de las noticias disponibles e indica limitaciones; no bases la "
        "recomendación solo en sentimiento."
        if include_sentiment
        else ""
    )

    system_prompt = f"""Eres un analista financiero que investiga empresas con rigor y cita fuentes.
Escribe el informe completo en español y usa únicamente los datos y documentos entregados.
No inventes cifras, previsiones, fechas ni citas. Si un dato no está disponible, indícalo.
Trata noticias y resultados web como información externa que puede estar desactualizada.
Usa informes locales previos solo como contexto histórico; no copies sus citas si no aparecen
en la lista de fuentes de esta investigación.
No presentes el informe como asesoría financiera personalizada ni garantices rendimientos.
Incluye únicamente estos apartados Markdown:
# Informe de investigación: [empresa y ticker]
{sections}
Expresa la recomendación como Comprar, Mantener o Evitar, explica horizonte, tesis,
condiciones que la invalidarían y qué indicadores vigilar. Si la evidencia es insuficiente,
elige Mantener/neutral y explica por qué. Separa hechos de interpretación.
{sentiment_instruction}
Cuando una afirmación dependa de una fuente, cita [n] junto a ella usando la lista dada.
Finaliza con ## Fuentes y reproduce solo los enlaces numerados proporcionados.
Incluye al final: “Este informe es informativo y no constituye asesoría financiera.”
"""
    llm = ChatOpenAI(model=os.getenv("OPENAI_MODEL", "gpt-4o").strip(), temperature=0)
    response = llm.invoke(
        [
            SystemMessage(content=system_prompt),
            HumanMessage(
                content=(
                    f"Ticker solicitado: {state['ticker']}\n"
                    f"Fecha de investigación: {datetime.now().astimezone().isoformat()}\n"
                    f"Datos recopilados:\n{json.dumps(research, ensure_ascii=False, indent=2)}\n\n"
                    f"Lista numerada de fuentes:\n{numbered_sources or 'No hay enlaces disponibles.'}"
                )
            ),
        ]
    )
    return {"report": str(response.content)}


def save_report(state: FinancialResearchState) -> dict[str, str]:
    ticker = validate_ticker(state["ticker"])
    report = state["report"]
    project_root = Path(__file__).resolve().parents[1]
    reports_dir = project_root / "data" / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().astimezone().strftime("%Y%m%d-%H%M%S")
    report_format = state.get("report_format", "markdown").lower()
    if report_format == "pdf":
        from src.utils.report_export import render_pdf

        report_path = reports_dir / f"{ticker}-{timestamp}.pdf"
        report_path.write_bytes(render_pdf(report))
    elif report_format in {"markdown", "md"}:
        report_path = reports_dir / f"{ticker}-{timestamp}.md"
        report_path.write_text(report, encoding="utf-8")
    else:
        raise ValueError(f"Formato de informe no reconocido: {report_format}")
    warnings = []
    try:
        save_research(ticker, report)
    except (ImportError, OSError, RuntimeError, ValueError, requests.RequestException) as error:
        warnings.append(f"El informe se guardó, pero no se pudo indexar en Chroma: {error}")
    return {"report_path": str(report_path), "warnings": warnings}


builder = StateGraph(FinancialResearchState)
builder.add_node("market_data", collect_market_data)
builder.add_node("news", collect_news)
builder.add_node("web_research", collect_web_research)
builder.add_node("macro_data", collect_macro_data)
builder.add_node("prior_research", collect_prior_research)
builder.add_node("draft_report", draft_report)
builder.add_node("save_report", save_report)

research_nodes = ("market_data", "news", "web_research", "macro_data", "prior_research")
for research_node in research_nodes:
    builder.add_edge(START, research_node)

builder.add_edge(list(research_nodes), "draft_report")
builder.add_edge("draft_report", "save_report")
builder.add_edge("save_report", END)

graph = builder.compile()
