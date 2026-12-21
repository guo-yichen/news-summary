# Estado del proyecto

Última actualización: 2026-12-21.

## Arquitectura

RSS (3 feeds de IA, `sources.example.yaml`) → `src/briefing.py` → Gemini
(cliente `openai`, endpoint compatible con OpenAI) → `runs/<id>/briefing.md` → correo
(`src/email_sender.py`, Gmail SMTP) → `state.json` (deduplicación).
En Actions: `.github/workflows/daily-summary.yml`, todos los días a las 07:10 Europe/Madrid
y con lanzamiento manual.

## Cómo ejecutar

Consulta el [README](../README.md). Resumen: `pip install -r requirements.txt`, rellenar `.env`
y ejecutar `python -m src.briefing` (`--sin-correo`, `--lote runs/<id>/lote.json`).

## Secrets de GitHub

| Nombre | Tipo | Contenido |
|---|---|---|
| `GEMINI_API_KEY` | secret | Clave de Google AI Studio (nivel gratuito) |
| `EMAIL_USER` | secret | Cuenta de Gmail que envía |
| `EMAIL_PASSWORD` | secret | Contraseña de aplicación de esa cuenta |
| `EMAIL_TO` | secret | Destinatarios, separados por comas |
| `GEMINI_MODEL` | variable (opcional) | Por defecto `gemini-3.8-flash` |

## Verificado

- Documentación de Gemini, consultada el 2026-12-21 en `aistudio.google.com/docs/*`, adonde
  redirige `ai.google.dev`; las páginas no muestran fecha de actualización:
  - endpoint `https://generativelanguage.googleapis.com/v1beta/openai/` (página `openai`, "beta");
  - `gemini-3.8-flash` es "Stable" (página `models`) y aparece como gratuito (página `pricing`),
    con "Used to improve our products: Yes".
  - No se han podido confirmar en la documentación los límites RPM/RPD gratuitos de los
    modelos Flash.
- `models.list()` con la clave real incluye `gemini-3.8-flash`, y una llamada mínima respondió
  bien, aunque tardó más de 2 minutos.
- Documentación de GitHub (`workflow-syntax`, `on.schedule`): admite
  `timezone: "<IANA>"`; por defecto usa UTC.
- La recogida real de RSS funciona: `runs/20261221-165809-405477/lote.json`, con 3 artículos.
- Tests: `python -m unittest discover -s tests -v` → 12 tests OK.
- Si la generación falla, el estado de deduplicación no cambia (visto en los fallos reales).
- **Briefing completo y correo** (2026-12-21, verificado por el usuario): con
  `GEMINI_MODEL=gemini-3.5-flash-lite` y `--lote runs/20261221-165809-405477/lote.json` se generó
  `runs/20261221-172013-270428/briefing.md` y llegó el correo. Estructura: una sección con los
  3 artículos como destacados, «Para el café» y «Registro de prueba» con una fila por artículo.
  Observación: el modelo tituló la primera sección «IA Aplicada y Consultoría Tecnológica»
  en lugar de usar el nombre de la categoría; el prompt v3 no lo exige. Falta comparar con
  `gemini-3.8-flash`.

## Pendiente de verificar

- **Generación con `gemini-3.8-flash`**: las 4 ejecuciones reales del 2026-12-21 (~17:00 hora de
  Madrid) fallaron con `503 UNAVAILABLE`, *"This model is currently experiencing high demand"*,
  tanto en `gemini-3.8-flash` como en `gemini-3.6-flash`, también con 5 reintentos.
  `gemini-3.5-flash-lite` sí respondía.
- La primera ejecución en Actions (secrets, caché y horario real de llegada).

## Siguiente prueba

1. `python -m src.briefing --lote runs/20261221-165809-405477/lote.json` con `gemini-3.8-flash`
   y comparar el `briefing.md` con el generado por `gemini-3.5-flash-lite`.
2. Crear los secrets, lanzar `workflow_dispatch` y revisar el log y el artifact `briefing-<run_id>`.
3. Al día siguiente, anotar a qué hora llegó el correo programado.
