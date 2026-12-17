# Asistente de investigación financiera

## Ejecutar

En PowerShell, desde la carpeta del proyecto:

```powershell
uv sync
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
uv run streamlit run streamlit_app.py
```

Completa las claves en `.env`; la aplicación se abre en `http://localhost:8501`.
Las variables principales son:

```env
OPENAI_API_KEY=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
OPENAI_MODEL=gpt-4o
TAVILY_API_KEY=tvly-rJQ8w-9GiNLoYstwZkO6V4IDMhcHPR3WKd0hqnlnRnxHY67Q
FRED_API_KEY=fd4703cbb23115045520af72a526a9b9
DATA_PROVIDER=yfinance
```

NewsAPI (`NEWS_API_KEY`) y los proveedores alternativos (FMP o Alpha Vantage) son
opcionales. No incluyas valores reales de claves en este README ni los compartas;
`.env` está excluido del control de versiones. `.env.example` contiene solo marcadores
de posición.

## Decisiones técnicas

- LangGraph coordina en paralelo la obtención de datos y la generación del informe.
- LangChain con OpenAI (`OPENAI_MODEL`, por defecto `gpt-4o`) redacta el análisis.
- Streamlit ofrece selección de ticker y controles para activar análisis fundamental,
  técnico y de sentimiento; el informe se descarga como PDF o Markdown.
- Yahoo Finance es el proveedor de mercado por defecto; FMP puede utilizarse como
  alternativa. Noticias y datos macroeconómicos usan NewsAPI y FRED si están configurados.
- Chroma guarda informes localmente para investigación posterior. La aplicación y
  estos datos corren en la computadora; no se necesita Docker.

## Supuestos

- Se proporciona un ticker bursátil válido; el menú ofrece acciones conocidas y permite
  introducir otro símbolo.
- OpenAI es necesario para redactar informes. Otras claves son opcionales: si un
  proveedor secundario no está configurado o falla, sus datos se indican como no disponibles.
- Se solicita el informe en español. Los precios, noticias y métricas dependen de la
  disponibilidad y actualidad de las API externas.
- PDF y Markdown son formatos de exportación; los informes se guardan bajo `data/reports/`.
- El informe es informativo, no asesoría financiera personalizada.
