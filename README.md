# Briefing diario de IA en español

Fork de [guo-yichen/news-summary](https://github.com/guo-yichen/news-summary) reducido a un solo flujo:
cada mañana recoge un artículo de tres blogs de IA, genera un briefing en español con Gemini
(nivel gratuito) y lo envía por correo. Se ejecuta en GitHub Actions.

## Cómo funciona

1. `src/briefing.py` lee de `sources.example.yaml` los feeds de OpenAI News, Anthropic Engineering
   y Google DeepMind, y toma de cada uno el primer artículo no visto con texto suficiente.
2. Envía el lote a Gemini con el prompt `prompts/briefing_es_v3.txt`, usando el cliente `openai`
   contra el endpoint compatible con OpenAI de Gemini. Si el modelo principal falla por un error
   transitorio (429, 5xx, timeout o conexión), lo intenta con el modelo de respaldo.
3. Guarda `runs/<fecha-hora>/{lote.json,prompt.txt,briefing.md,modelo.txt}`, envía el correo
   «Briefing AAAA-MM-DD» (al final indica «Generado con <modelo>») y solo entonces marca las
   noticias como vistas.

## Ejecutar en local

```bash
pip install -r requirements.txt
# .env (no se sube al repo):
#   GEMINI_API_KEY=...        EMAIL_USER=tu@gmail.com
#   EMAIL_PASSWORD=...        EMAIL_TO=destino@ejemplo.com   (opcional)
#   GEMINI_MODEL=...          (opcional, por defecto gemini-3.8-flash)
#   GEMINI_FALLBACK_MODEL=... (opcional, por defecto gemini-3.5-flash-lite)
python -m src.briefing                             # ejecución completa
python -m src.briefing --sin-correo                # sin enviar correo
python -m src.briefing --lote runs/<id>/lote.json  # reutiliza un lote, sin tocar el estado
python -m unittest discover -s tests -v
```

`EMAIL_PASSWORD` es una [contraseña de aplicación de Google](https://myaccount.google.com/apppasswords),
no la contraseña normal de la cuenta.

## GitHub Actions

`.github/workflows/daily-summary.yml` se ejecuta a las 07:10 (hora de Madrid) y también
manualmente con *Run workflow*. Necesita los secrets `GEMINI_API_KEY`, `EMAIL_USER`,
`EMAIL_PASSWORD` y `EMAIL_TO`, y opcionalmente las variables `GEMINI_MODEL` y
`GEMINI_FALLBACK_MODEL`.

Estado del proyecto y siguientes pasos: [docs/STATUS.md](docs/STATUS.md).
