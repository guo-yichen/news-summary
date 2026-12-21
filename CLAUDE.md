# CLAUDE.md

Briefing diario de IA en español: RSS → Gemini → correo, en GitHub Actions.
Proyecto de aprendizaje: explica las decisiones y cita los archivos que las respaldan.

## Arquitectura

- `src/briefing.py`: punto de entrada (`python -m src.briefing`). Funciones `load_sources`,
  `recoger_noticias` (RSS + texto completo con trafilatura), `pedir` (una llamada a un modelo),
  `generar` (principal + respaldo; devuelve `(texto, modelo)`) y `main`.
- `src/fetchers/rss.py`: lectura de feeds. briefing.py la llama con `record_seen=False`:
  solo `main` marca noticias como vistas, y solo tras generar y enviar.
- `src/state.py`: estado de deduplicación (JSON, 7 días de retención). La ruta sale de
  `NEWS_SUMMARY_STATE` o, por defecto, `~/.news-summary/state.json`.
- `src/email_sender.py`: Gmail SMTP (SSL, puerto 465), asunto «Briefing <fecha>».
- `prompts/briefing_es_v3.txt`: prompt del sistema. Define secciones y el «Registro de prueba».
- `sources.example.yaml`: feeds; briefing.py filtra tres por nombre.
- `.github/workflows/daily-summary.yml`: cron 07:10 Europe/Madrid + workflow_dispatch;
  caché de `state.json`; artifact con `runs/`.

## Gemini

Cliente `openai` con `base_url=https://generativelanguage.googleapis.com/v1beta/openai/`,
clave en `GEMINI_API_KEY`.

- Principal: `GEMINI_MODEL` (por defecto `gemini-3.8-flash`), timeout 300 s, 3 reintentos.
- Respaldo: `GEMINI_FALLBACK_MODEL` (por defecto `gemini-3.5-flash-lite`), 1 reintento.
  Solo se usa con errores transitorios (`TRANSITORIOS`: `RateLimitError`, `InternalServerError`
  = 5xx, `APIConnectionError` ⊃ `APITimeoutError`) después de los reintentos del SDK.
  400/401/403/404 y respuestas vacías o truncadas fallan sin respaldo.
- El modelo usado se registra en el log, en `runs/<id>/modelo.txt` y en «Generado con <modelo>»
  al final del correo (no en `briefing.md`).
- Nivel gratuito: Google puede usar el contenido para mejorar sus productos; aquí solo se
  envían artículos públicos. Los modelos Flash han dado 503 por saturación en horas punta.
- `openai` 3.x usa `httpx2`; los tests importan `httpx2` con `httpx` como alternativa.

## Reglas

- Invariante: un fallo en la generación o el envío no debe modificar el estado; `--lote`
  nunca lo modifica. Los tests de `tests/test_briefing.py` lo cubren.
- Nunca imprimas ni registres secretos ni direcciones de correo.
- Tests: `python -m unittest discover -s tests -v` (Python ≥ 3.11 por `enterContext`).
- Cambios pequeños y revisables por separado; no hagas push sin que se pida.
