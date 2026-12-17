import os
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv
import requests
from openai import APIError
from yfinance.exceptions import YFException

load_dotenv()

from src.financial_research import graph
from src.utils.financial_data import validate_ticker


st.set_page_config(
    page_title="Analista de investigación financiera",
    page_icon="📈",
    layout="wide",
)

st.title("Analista de investigación financiera")
st.caption(
    "Investigación de mercado con LangGraph, LangChain y datos de proveedores financieros. "
    "La aplicación se ejecuta localmente."
)

actions = {
    "Apple (AAPL)": "AAPL",
    "Microsoft (MSFT)": "MSFT",
    "Alphabet / Google (GOOGL)": "GOOGL",
    "Amazon (AMZN)": "AMZN",
    "NVIDIA (NVDA)": "NVDA",
    "Tesla (TSLA)": "TSLA",
    "Meta (META)": "META",
    "Berkshire Hathaway (BRK-B)": "BRK-B",
    "JPMorgan Chase (JPM)": "JPM",
    "Otra acción (escribir ticker)": "",
}
selected_action = st.selectbox("Selecciona una acción", list(actions))
ticker_input = (
    st.text_input("Ticker / símbolo bursátil", placeholder="Ejemplo: ORCL")
    if not actions[selected_action]
    else actions[selected_action]
)

with st.sidebar:
    st.header("Configuración")
    st.write(f"Proveedor principal: **{os.getenv('DATA_PROVIDER', 'yfinance')}**")
    st.write(f"Proveedor alternativo: **{os.getenv('DATA_FALLBACK_PROVIDER', 'fmp')}**")
    st.write(f"Modelo OpenAI: **{os.getenv('OPENAI_MODEL', 'gpt-4o')}**")
    st.caption("Las claves API se leen del archivo local `.env` y nunca se muestran.")

with st.form("research_form"):
    st.subheader("Análisis que quieres incluir")
    fundamental_col, technical_col, sentiment_col = st.columns(3)
    include_fundamental = fundamental_col.checkbox("Análisis fundamental", value=True)
    include_technical = technical_col.checkbox("Análisis técnico", value=True)
    include_sentiment = sentiment_col.checkbox("Análisis de sentimiento", value=True)
    report_format = st.selectbox("Formato de informe", ["PDF", "Markdown"])
    submitted = st.form_submit_button("Investigar y generar informe", type="primary")

if submitted:
    st.session_state.pop("financial_research_result", None)
    try:
        ticker = validate_ticker(ticker_input)
        if not any((include_fundamental, include_technical, include_sentiment)):
            st.error("Activa al menos un tipo de análisis para continuar.")
        elif not os.getenv("OPENAI_API_KEY", "").strip():
            st.error("Falta OPENAI_API_KEY. Configúrala en el archivo .env y vuelve a intentar.")
        else:
            with st.spinner(
                f"Investigando {ticker}: recopilando mercado, noticias y contexto en paralelo..."
            ):
                result = graph.invoke(
                    {
                        "ticker": ticker,
                        "include_fundamental": include_fundamental,
                        "include_technical": include_technical,
                        "include_sentiment": include_sentiment,
                        "report_format": report_format.lower(),
                    }
                )
            st.session_state["financial_research_result"] = result
    except ValueError as error:
        st.error(str(error))
    except (OSError, RuntimeError, requests.RequestException, APIError, YFException) as error:
        st.error(f"No se pudo completar la investigación: {error}")

result = st.session_state.get("financial_research_result")
if result:
    market = result.get("market_data", {})
    st.subheader(
        f"{market.get('name', result['ticker'])} ({result['ticker']})"
    )

    include_fundamental = result.get("include_fundamental", True)
    include_technical = result.get("include_technical", True)
    metric_labels = ["Último precio"]
    if include_technical:
        metric_labels.extend(
            ["Variación diaria", "Retorno 1 mes", "Retorno 6 meses", "RSI (14 días)"]
        )
    if include_fundamental:
        metric_labels.append("Capitalización")
    metrics = st.columns(len(metric_labels))
    price = market.get("price")
    currency = market.get("currency") or ""
    metrics[0].metric(
        "Último precio",
        f"{currency} {price:,.2f}" if isinstance(price, (int, float)) else "No disponible",
    )
    next_metric = 1
    if include_technical:
        technical_metrics = [
            ("Variación diaria", "day_change_pct"),
            ("Retorno 1 mes", "return_1m_pct"),
            ("Retorno 6 meses", "return_6m_pct"),
            ("RSI (14 días)", "rsi_14"),
        ]
        for label, field in technical_metrics:
            value = market.get(field)
            suffix = "%" if field != "rsi_14" else ""
            metrics[next_metric].metric(
                label,
                f"{value:+.2f}{suffix}"
                if isinstance(value, (int, float))
                else "No disponible",
            )
            next_metric += 1
    if include_fundamental:
        market_cap = market.get("market_cap")
        metrics[next_metric].metric(
            "Capitalización",
            (
                f"{currency} {market_cap:,.0f}"
                if isinstance(market_cap, (int, float))
                else "No disponible"
            ),
        )

    warnings = result.get("warnings", [])
    if warnings:
        with st.expander("Avisos sobre datos y proveedores", expanded=True):
            for warning in warnings:
                st.warning(warning)

    report = result.get("report", "")
    st.markdown(report)
    report_path = Path(result["report_path"])
    report_is_pdf = report_path.suffix.lower() == ".pdf"
    st.download_button(
        f"Descargar informe {'PDF' if report_is_pdf else 'Markdown'}",
        data=report_path.read_bytes(),
        file_name=report_path.name,
        mime="application/pdf" if report_is_pdf else "text/markdown",
    )
    st.caption(f"Informe guardado localmente en: `{result.get('report_path', '')}`")
