"""Reproducible screenshots from the running demo. Optional dev dependencies: playwright, Pillow.

Usage: python scripts/capture_demo.py [--chromium /path/to/chromium]
One browser, one page; no concurrent tests. Never uses real credentials or data.
"""
import argparse
import os
from pathlib import Path
import subprocess
import sys
from io import BytesIO
from PIL import Image
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--chromium');parser.add_argument('--check',action='store_true');args=parser.parse_args()
    out=ROOT/'docs'/'images';out.mkdir(parents=True,exist_ok=True)
    env={**os.environ,'PYTHONUTF8':'1'}
    proc=subprocess.Popen([sys.executable,str(ROOT/'apps/dashboard/monitor.py'),'--demo','--no-browser'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,env=env,encoding='utf-8')
    def save(name,png):
        if args.check:return
        with Image.open(BytesIO(png)) as img:img.convert('RGB').save(out/name,quality=88,optimize=True,progressive=True)
    try:
        url=proc.stdout.readline().strip().split('  |  ',1)[1]
        with sync_playwright() as pw:
            browser=pw.chromium.launch(headless=True,executable_path=args.chromium)
            try:
                page=browser.new_page(viewport={'width':1440,'height':1200},device_scale_factor=1,locale='es-CO',timezone_id='UTC')
                errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
                page.goto(url,wait_until='domcontentloaded')
                page.get_by_text('DEMO · no son datos reales',exact=True).wait_for()
                page.locator('#client_grid .client-card').nth(2).wait_for(timeout=8000)
                assert page.locator('#client_grid .client-card').count()==3
                assert page.locator('#graph polyline').count()>=3
                save('dashboard-overview.jpg',page.screenshot(full_page=True,animations='disabled'))
                page.get_by_role('tab',name='Operaciones').click()
                page.locator('#detail').get_by_text('worker_job_assignment_timeout',exact=True).wait_for()
                save('dashboard-operations.jpg',page.locator('section.panel').filter(has=page.get_by_role('tab',name='Operaciones')).screenshot(animations='disabled'))
                page.get_by_role('tab',name='Actividad MCP').click()
                page.get_by_text('rea_analysis_start',exact=True).first.wait_for()
                save('dashboard-mcp.jpg',page.locator('section.panel').filter(has=page.get_by_role('tab',name='Actividad MCP')).screenshot(animations='disabled'))
                # Verify search and narrow layout while reusing the same page.
                page.get_by_role('tab',name='Operaciones').click();page.get_by_role('textbox',name='Filtrar resultados').fill('interrupted')
                assert page.locator('#detail tbody tr').count()==1
                page.get_by_role('textbox',name='Filtrar resultados').fill('');page.set_viewport_size({'width':390,'height':844});page.get_by_role('tab',name='Procesos').click()
                assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth+1'), 'Unexpected horizontal page overflow'
                assert not errors, errors
            finally:browser.close()
    finally:
        proc.terminate();proc.communicate(timeout=5)
    if args.check:return print('Demo checks passed')
    print('Captured overview, operations and MCP activity from the running demo.')
if __name__=='__main__':main()
