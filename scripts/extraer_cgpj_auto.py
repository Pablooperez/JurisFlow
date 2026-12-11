"""Ejecuta scripts/extraer_cgpj_navegador.js de forma desatendida mediante Playwright."""
from __future__ import annotations

import asyncio
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

import pandas as pd
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
JS_PATH = ROOT / "scripts" / "extraer_cgpj_navegador.js"
OUT_DIR = ROOT / "data" / "extraccion"
RAW_CGPJ = ROOT / "data" / "raw" / "cgpj"
MANIFEST_CGPJ = ROOT / "data" / "raw" / "manifest_cgpj.csv"

URL_CGPJ = (
    "https://www.poderjudicial.es/cgpj/es/Temas/Estadistica-Judicial/"
    "Estadistica-por-temas/Actividad-de-los-organos-judiciales/"
    "Juzgados-y-Tribunales/Informes-por-territorios-sobre-la-actividad-de-los-organos-judiciales/"
)


async def descargar_lote(desde: int, hasta: int) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for f in OUT_DIR.glob("jurisflow_*.csv"):
        f.unlink()

    descargas: list[asyncio.Task] = []

    async def guardar_descarga(download) -> None:
        destino = OUT_DIR / download.suggested_filename
        await download.save_as(str(destino))
        print(f"Descargado: {destino.name}", flush=True)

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
        page.on("console", lambda msg: print(f"[CGPJ] {msg.text}", flush=True))
        page.on("pageerror", lambda err: print(f"[CGPJ ERROR] {err}", flush=True))
        page.on("dialog", lambda d: asyncio.create_task(d.accept()))
        page.on("download", lambda d: descargas.append(asyncio.create_task(guardar_descarga(d))))

        print(f"Abriendo portal del CGPJ ({desde}-{hasta})...", flush=True)
        await page.goto(URL_CGPJ, wait_until="networkidle", timeout=60_000)

        for selector in ("button:has-text('Aceptar')", "a:has-text('Aceptar')"):
            btn = page.locator(selector).first
            if await btn.count() > 0 and await btn.is_visible():
                await btn.click()
                break

        await page.add_script_tag(path=str(JS_PATH))
        resumen = await page.evaluate(
            f"async () => await jurisflowExtraer({{ desde: {desde}, hasta: {hasta}, paralelo: 8 }})"
        )
        print(f"Resumen navegador: {resumen}", flush=True)

        for _ in range(30):
            if len(descargas) >= 4:
                break
            await page.wait_for_timeout(500)
        if descargas:
            await asyncio.gather(*descargas)

        await browser.close()


def fusionar_historico(backup_dir: Path, desde: int) -> None:
    archivos = list(RAW_CGPJ.glob("*.csv"))
    if MANIFEST_CGPJ.exists():
        archivos.append(MANIFEST_CGPJ)

    for actual in archivos:
        previo = backup_dir / actual.name
        if not previo.exists():
            continue
        df_old = pd.read_csv(previo, dtype=str)
        df_new = pd.read_csv(actual, dtype=str)
        if "periodo" not in df_old.columns or "periodo" not in df_new.columns:
            continue

        hist = df_old[df_old["periodo"].str[:4].astype(int) < desde]
        combinado = pd.concat([hist, df_new[df_old.columns]], ignore_index=True)
        orden = [c for c in ("provincia", "periodo", "jurisdiccion", "fila") if c in combinado.columns]
        if orden:
            combinado = combinado.sort_values(orden)
        combinado.to_csv(actual, index=False)
        print(f"Fusionado {actual.name}: {len(combinado)} filas totales", flush=True)


def main() -> None:
    completo = "--completo" in sys.argv
    anio_actual = datetime.now().year
    desde = 2013 if completo else anio_actual - 1

    with tempfile.TemporaryDirectory() as tmp:
        backup_dir = Path(tmp)
        if not completo and RAW_CGPJ.exists():
            for f in RAW_CGPJ.glob("*.csv"):
                shutil.copy2(f, backup_dir / f.name)
            if MANIFEST_CGPJ.exists():
                shutil.copy2(MANIFEST_CGPJ, backup_dir / MANIFEST_CGPJ.name)

        asyncio.run(descargar_lote(desde, anio_actual))

        subprocess.run([sys.executable, str(ROOT / "scripts" / "preparar_extraccion.py")], check=True)
        if not completo:
            fusionar_historico(backup_dir, desde)
        subprocess.run([sys.executable, str(ROOT / "scripts" / "verificar_extraccion.py")], check=True)


if __name__ == "__main__":
    main()