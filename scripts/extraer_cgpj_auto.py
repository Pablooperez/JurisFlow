"""Ejecuta scripts/extraer_cgpj_navegador.js de forma desatendida mediante Playwright."""
from __future__ import annotations

import asyncio
from pathlib import Path
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
JS_PATH = ROOT / "scripts" / "extraer_cgpj_navegador.js"
OUT_DIR = ROOT / "data" / "extraccion"

# Sustituye por la URL exacta de informes por territorios que abre tu script
URL_CGPJ = (
    "https://www.poderjudicial.es/cgpj/es/Temas/Estadistica-Judicial/"
    "Estadistica-por-temas/Actividad-de-los-organos-judiciales/"
    "Juzgados-y-Tribunales/Informes-por-territorios-sobre-la-actividad-de-los-organos-judiciales/"
)


async def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    descargas_pendientes: list[asyncio.Task] = []

    async def guardar_descarga(download) -> None:
        destino = OUT_DIR / download.suggested_filename
        await download.save_as(str(destino))
        print(f"Descargado: {destino.name}")

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=["--disable-blink-features=AutomationControlled"],
        )
        context = await browser.new_context(
            accept_downloads=True,
            locale="es-ES",
            timezone_id="Europe/Madrid",
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            ),
        )
        page = await context.new_page()
        page.on("download", lambda d: descargas_pendientes.append(asyncio.create_task(guardar_descarga(d))))

        await page.goto(URL_CGPJ, wait_until="networkidle", timeout=60_000)
        await page.add_script_tag(path=str(JS_PATH))
        await page.evaluate("async () => { await jurisflowExtraer(); }")

        # Esperar a que terminen de escribirse todos los CSV en disco
        await page.wait_for_timeout(3_000)
        if descargas_pendientes:
            await asyncio.gather(*descargas_pendientes)

        await browser.close()


if __name__ == "__main__":
    asyncio.run(main())