"""Existing Chromium headless, independent profile; no install or unsafe flags."""
import subprocess,json,argparse,re,html,time,os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def capture(view,browser):
    target=ROOT/'viewer/geometry_depthbuffer.html';png=ROOT/'figures'/f'geometry_corrected_{view}.png'
    profile=ROOT/'browser_profiles'/f'{browser.stem}_{view}';profile.mkdir(parents=True,exist_ok=True)
    args=[str(browser),'--headless=new','--no-first-run','--no-default-browser-check','--disable-background-networking','--disable-component-update','--disable-sync','--disable-extensions','--hide-scrollbars','--force-device-scale-factor=1','--window-size=1600,1050',f'--user-data-dir={profile}',f'--screenshot={png}','--dump-dom','--virtual-time-budget=2500',target.as_uri()+'#view='+view]
    start=time.perf_counter();p=subprocess.run(args,capture_output=True,timeout=45,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    out=p.stdout.decode('utf-8',errors='replace');err=p.stderr.decode('utf-8',errors='replace')
    (ROOT/'results'/f'capture_{browser.stem}_{view}.stderr.log').write_text(err,encoding='utf-8')
    m=re.search(r'<pre id="qa-data">(.*?)</pre>',out,re.S)
    qa=json.loads(html.unescape(m.group(1))) if m else {'error':'No QA data in browser DOM'}
    result={'view':view,'browser':str(browser),'exit_code':p.returncode,'elapsed_s':time.perf_counter()-start,'png_exists':png.exists(),'QA':qa}
    (ROOT/'results'/f'capture_{browser.stem}_{view}.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result),flush=True)
    if p.returncode or not png.exists() or 'error' in qa:raise RuntimeError('Capture failed; see saved log')
    return result
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--views',nargs='+',default=['default']);ap.add_argument('--browser',type=Path,default=Path('C:/Program Files/Google/Chrome/Application/chrome.exe'));a=ap.parse_args()
    for v in a.views:capture(v,a.browser)
if __name__=='__main__':main()
