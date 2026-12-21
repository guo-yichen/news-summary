import argparse
import json
import os
from datetime import datetime
from pathlib import Path

import trafilatura
from dotenv import load_dotenv
from openai import OpenAI

from src import state
from src.fetchers import fetch_rss
from src.runner import load_sources


ROOT = Path(__file__).resolve().parents[1]
PROMPT = ROOT / "prompts" / "briefing_es_v3.txt"
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
MODELO_POR_DEFECTO = "gemini-3.8-flash"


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


def generar(prompt, lote):
    cliente = OpenAI(
        api_key=os.environ["GEMINI_API_KEY"],
        base_url=GEMINI_BASE_URL,
        timeout=600,
    )
    respuesta = cliente.chat.completions.create(
        model=os.environ.get("GEMINI_MODEL") or MODELO_POR_DEFECTO,
        messages=[
            {"role": "system", "content": prompt},
            {"role": "user", "content": f"Artículos en JSON:\n{lote}"},
        ],
    )
    eleccion = respuesta.choices[0]
    texto = (eleccion.message.content or "").strip()
    if eleccion.finish_reason != "stop":
        raise SystemExit(f"Gemini no terminó la respuesta (finish_reason={eleccion.finish_reason}).")
    if not texto:
        raise SystemExit("Gemini no generó un briefing con contenido.")
    return texto + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--lote", type=Path, help="Reutiliza un lote JSON guardado")
    args = parser.parse_args()
    load_dotenv(ROOT / ".env")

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
    salida.write_text(generar(prompt, lote), encoding="utf-8")

    if not args.lote:
        historial = state.load()
        for noticia in noticias:
            state.mark_seen(historial, "seenArticles", noticia["url"])
        state.save(historial)

    print(f"\nBriefing guardado en {salida}")


if __name__ == "__main__":
    main()
