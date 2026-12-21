import argparse
import json
import os
from datetime import date, datetime
from pathlib import Path

import trafilatura
import yaml
from dotenv import load_dotenv
from openai import APIConnectionError, InternalServerError, OpenAI, RateLimitError

from src import state
from src.email_sender import send_email
from src.fetchers import fetch_rss


ROOT = Path(__file__).resolve().parents[1]
PROMPT = ROOT / "prompts" / "briefing_es_v3.txt"
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
MODELO_POR_DEFECTO = "gemini-3.8-flash"
RESPALDO_POR_DEFECTO = "gemini-3.5-flash-lite"
# Errores transitorios: solo con ellos se prueba el modelo de respaldo.
# APIConnectionError incluye APITimeoutError; InternalServerError, cualquier 5xx.
TRANSITORIOS = (RateLimitError, InternalServerError, APIConnectionError)


def load_sources(config_path):
    with open(config_path, encoding="utf-8") as f:
        return (yaml.safe_load(f) or {}).get("sources", [])


def recoger_noticias():
    fuentes = load_sources(str(ROOT / "sources.example.yaml"))
    seleccion = {"OpenAI News", "Anthropic Engineering Blog", "Google DeepMind Blog"}
    noticias = []
    vistos = set()

    for fuente in fuentes:
        if fuente.get("type") != "rss" or fuente.get("name") not in seleccion:
            continue

        nombre = fuente["name"]
        entradas = fetch_rss(
            fuente["url"], nombre, max_entries=5,
            max_age_days=30, fetch_fulltext=False,
            record_seen=False,
        )

        for entrada in entradas:
            if not entrada.link or entrada.link in vistos:
                continue

            html = trafilatura.fetch_url(entrada.link)
            texto = trafilatura.extract(html, include_comments=False) if html else None
            if texto and len(texto) >= 400:
                noticias.append({
                    "fuente": nombre, "titulo": entrada.title,
                    "url": entrada.link, "texto": texto,
                })
                vistos.add(entrada.link)
                print(f"{nombre}: {entrada.title}")
                break
        else:
            print(f"{nombre}: sin artículo utilizable en esta ejecución.")

    return noticias


def pedir(cliente, modelo, prompt, lote):
    respuesta = cliente.chat.completions.create(
        model=modelo,
        messages=[
            {"role": "system", "content": prompt},
            {"role": "user", "content": f"Artículos en JSON:\n{lote}"},
        ],
    )
    eleccion = respuesta.choices[0]
    texto = (eleccion.message.content or "").strip()
    if eleccion.finish_reason != "stop":
        raise SystemExit(f"{modelo} no terminó la respuesta (finish_reason={eleccion.finish_reason}).")
    if not texto:
        raise SystemExit(f"{modelo} no generó un briefing con contenido.")
    return texto + "\n"


def generar(prompt, lote):
    """Devuelve (briefing, modelo usado). Pasa al respaldo solo con errores transitorios."""
    principal = os.environ.get("GEMINI_MODEL") or MODELO_POR_DEFECTO
    respaldo = os.environ.get("GEMINI_FALLBACK_MODEL") or RESPALDO_POR_DEFECTO
    cliente = OpenAI(
        api_key=os.environ["GEMINI_API_KEY"],
        base_url=GEMINI_BASE_URL,
        timeout=300,
        max_retries=3,
    )
    try:
        return pedir(cliente, principal, prompt, lote), principal
    except TRANSITORIOS as error:
        codigo = getattr(error, "status_code", "sin respuesta")
        print(f"{principal} falló ({type(error).__name__}, {codigo}). Probando {respaldo}.", flush=True)
    return pedir(cliente.with_options(max_retries=1), respaldo, prompt, lote), respaldo


def datos_correo():
    usuario = os.environ.get("EMAIL_USER")
    clave = os.environ.get("EMAIL_PASSWORD")
    if not usuario or not clave:
        raise SystemExit("Faltan EMAIL_USER o EMAIL_PASSWORD. Usa --sin-correo para no enviar.")
    return usuario, clave, os.environ.get("EMAIL_TO") or usuario


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--lote", type=Path, help="Reutiliza un lote JSON guardado")
    parser.add_argument("--sin-correo", action="store_true", help="Genera el briefing sin enviarlo")
    args = parser.parse_args()
    load_dotenv(ROOT / ".env")
    correo = None if args.sin_correo else datos_correo()

    if args.lote:
        noticias = json.loads(args.lote.read_text(encoding="utf-8"))
    else:
        noticias = recoger_noticias()

    if not noticias:
        raise SystemExit("El lote está vacío. Se omite la llamada a Gemini.")

    ejecucion = ROOT / "runs" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    ejecucion.mkdir(parents=True)
    lote = json.dumps(noticias, ensure_ascii=False, indent=2)
    prompt = PROMPT.read_text(encoding="utf-8")
    (ejecucion / "lote.json").write_text(lote, encoding="utf-8")
    (ejecucion / "prompt.txt").write_text(prompt, encoding="utf-8")

    salida = ejecucion / "briefing.md"
    print(f"\n{len(noticias)} artículos. Ejecución: {ejecucion}", flush=True)
    briefing, modelo = generar(prompt, lote)
    salida.write_text(briefing, encoding="utf-8")
    (ejecucion / "modelo.txt").write_text(modelo + "\n", encoding="utf-8")
    print(f"\nModelo usado: {modelo}")
    print(f"Briefing guardado en {salida}")

    if correo:
        usuario, clave, destino = correo
        send_email(f"{briefing}\n---\nGenerado con {modelo}\n", date=date.today().isoformat(), smtp_user=usuario,
                   smtp_password=clave, to_address=destino, language="es")
        print("Correo enviado.")

    if not args.lote:
        historial = state.load()
        for noticia in noticias:
            state.mark_seen(historial, "seenArticles", noticia["url"])
        state.save(historial)


if __name__ == "__main__":
    main()
