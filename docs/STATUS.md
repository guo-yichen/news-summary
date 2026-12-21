# Estado del proyecto

Última actualización: 2026-12-21.

## Arquitectura

RSS (3 feeds de IA, `sources.example.yaml`) → `src/briefing.py` → Gemini
(cliente `openai`, endpoint compatible con OpenAI) → `runs/<id>/briefing.md` → correo
(`src/email_sender.py`, Gmail SMTP) → `state.json` (deduplicación).
Gemini: modelo principal `GEMINI_MODEL` y, solo con errores transitorios (429, 5xx, timeout,
conexión), modelo de respaldo `GEMINI_FALLBACK_MODEL`.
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
| `GEMINI_FALLBACK_MODEL` | variable (opcional) | Por defecto `gemini-3.5-flash-lite` |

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
- Tests: `python -m unittest discover -s tests -v` → 17 tests OK, incluidos los del respaldo:
  el principal responde y no se usa el respaldo; 503/429/timeout/conexión pasan al respaldo y
  lo registran; 400/401/403/404 fallan sin respaldo; si fallan los dos, no hay correo y el
  estado no cambia.
- Si la generación falla, el estado de deduplicación no cambia (visto en los fallos reales).
- **Briefing completo y correo** (2026-12-21, verificado por el usuario): con
  `GEMINI_MODEL=gemini-3.5-flash-lite` y `--lote runs/20261221-165809-405477/lote.json` se generó
  `runs/20261221-172013-270428/briefing.md` y llegó el correo. Estructura: una sección con los
  3 artículos como destacados, «Para el café» y «Registro de prueba» con una fila por artículo.
  Observación: el modelo tituló la primera sección «IA Aplicada y Consultoría Tecnológica»
  en lugar de usar el nombre de la categoría; el prompt v3 no lo exige. Falta comparar con
  `gemini-3.8-flash`.
- **Respaldo en una ejecución real** (2026-12-21, 17:26–17:37 hora de Madrid):
  `--lote runs/20261221-165809-405477/lote.json` sin `GEMINI_MODEL` en el entorno →
  `gemini-3.8-flash falló (InternalServerError, 503). Probando gemini-3.5-flash-lite.` →
  `Modelo usado: gemini-3.5-flash-lite`, `Correo enviado.` Artefactos en
  `runs/20261221-172633-701330/` (`modelo.txt` = `gemini-3.5-flash-lite`). Esta vez el
  briefing usa secciones con nombres de categoría (Destacado, En una línea, Para el café)
  y numera el registro desde 0 (la ejecución anterior, desde 1): el prompt v3 no fija la base.
  El 503 del principal tardó ~10 min en llegar (antes llegaba en 1 s).
  El usuario confirmó que el correo llegó con «Generado con gemini-3.5-flash-lite» al final.

## Pendiente de verificar

- **Generación con `gemini-3.8-flash`**: las 4 ejecuciones reales del 2026-12-21 (~17:00 hora de
  Madrid) fallaron con `503 UNAVAILABLE`, *"This model is currently experiencing high demand"*,
  tanto en `gemini-3.8-flash` como en `gemini-3.6-flash`, también con 5 reintentos.
  `gemini-3.5-flash-lite` sí respondía.
- La primera ejecución en Actions (secrets, caché y horario real de llegada).

## Propuestas (sin aplicar)

- `OPENAI_LOG=info` en el workflow: los reintentos y timeouts del SDK no aparecen en el log
  hasta que se agotan; con esta variable se verían en Actions.
- Precisar en el prompt si el «número en el JSON» empieza en 0 o en 1.

## Siguiente prueba

1. `python -m src.briefing --lote runs/20261221-165809-405477/lote.json` con `gemini-3.8-flash`
   y comparar el `briefing.md` con el generado por `gemini-3.5-flash-lite`.
2. Crear los secrets, lanzar `workflow_dispatch` y revisar el log y el artifact `briefing-<run_id>`.
3. Al día siguiente, anotar a qué hora llegó el correo programado.
