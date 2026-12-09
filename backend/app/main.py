from __future__ import annotations
import asyncio, json, logging, os, re, secrets, shutil, signal, sys, tempfile, time, hmac
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from starlette.background import BackgroundTask
from .registry import ACCEPT, MULTI, SERVER_TOOLS

LOG=logging.getLogger('pdfriot')
MAX_MB=int(os.getenv('MAX_UPLOAD_MB','30')); MAX_BYTES=MAX_MB*1024**2
MAX_FILES=12; MAX_JOBS=4; MAX_RETAINED=8; TIMEOUT=int(os.getenv('JOB_TIMEOUT_SECONDS','240')); TTL=900
ROOT=Path(tempfile.mkdtemp(prefix='pdfriot-')); ROOT.chmod(0o700)
ORIGINS=[s.strip().rstrip('/') for s in os.getenv('ALLOWED_ORIGINS','http://localhost:5173,http://127.0.0.1:5173').split(',') if s.strip()]
ACCESS_KEY=os.getenv('ACCESS_KEY','')

@dataclass
class Job:
    id:str; directory:Path; state:str='queued'; message:str='Waiting for available worker'; created:float=field(default_factory=time.monotonic); updated:float=field(default_factory=time.monotonic); process:Any=None; cancel:bool=False; result:dict|None=None; downloads:int=0

jobs:dict[str,Job]={}; queue:asyncio.Queue[str]=asyncio.Queue(); rates:dict[str,deque]=defaultdict(deque); submit_lock=asyncio.Lock(); reserved=0

def mark(job,state,message):job.state=state;job.message=message;job.updated=time.monotonic()
def remove(job):shutil.rmtree(job.directory,ignore_errors=True);jobs.pop(job.id,None)
def clear_payload(job):
    for p in job.directory.iterdir():
        if p.is_dir():shutil.rmtree(p,ignore_errors=True)
        else:p.unlink(missing_ok=True)
def kill(proc):
    if proc and proc.returncode is None:
        try:
            if os.name=='posix':os.killpg(proc.pid,signal.SIGKILL)
            else:proc.kill()
        except ProcessLookupError:pass

async def worker():
    while True:
        jid=await queue.get();job=jobs.get(jid)
        try:
            if not job or job.cancel:continue
            mark(job,'running','Processing on the server')
            env={**os.environ,'OMP_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1','MKL_NUM_THREADS':'1','HOME':str(job.directory),'TMPDIR':str(job.directory)}
            # Avoid exposing optional application credentials to conversion subprocesses.
            env.pop('ACCESS_KEY',None);env.pop('RENDER_API_KEY',None)
            with (job.directory/'worker.log').open('wb') as log:
                job.process=await asyncio.create_subprocess_exec(sys.executable,'-m','app.engine',str(job.directory/'manifest.json'),stdout=log,stderr=log,env=env,start_new_session=(os.name=='posix'))
                if job.cancel:kill(job.process)
                try:await asyncio.wait_for(job.process.wait(),TIMEOUT)
                except asyncio.TimeoutError:kill(job.process);await job.process.wait();mark(job,'error','Processing timed out. Try smaller files.');clear_payload(job);continue
            if job.cancel:mark(job,'cancelled','Cancelled');clear_payload(job);continue
            result=job.directory/'result.json'
            if job.process.returncode or not result.exists():
                error=job.directory/'error.txt';message=error.read_text()[:500] if error.exists() else 'Processing stopped unexpectedly. The free server may have run out of memory.'
                mark(job,'error',message);clear_payload(job);continue
            job.result=json.loads(result.read_text());path=job.directory/job.result['path']
            if not path.is_file():raise RuntimeError('Missing result')
            job.result['size']=path.stat().st_size
            # Retain only the final downloadable file, not the source uploads.
            for p in job.directory.iterdir():
                if p==path or p in path.parents:continue
                if p.is_dir():shutil.rmtree(p,ignore_errors=True)
                else:p.unlink(missing_ok=True)
            mark(job,'done','Ready to download')
        except asyncio.CancelledError:
            if job:kill(job.process)
            raise
        except Exception:
            LOG.exception('Worker failed')
            if job:mark(job,'error','Server conversion failed. Please retry.');clear_payload(job)
        finally:
            if job:job.process=None
            queue.task_done()

async def janitor():
    while True:
        await asyncio.sleep(20);now=time.monotonic()
        for j in list(jobs.values()):
            if j.state in {'done','error','cancelled'} and j.downloads==0 and now-j.updated>TTL:remove(j)
        for ip,values in list(rates.items()):
            while values and now-values[0]>600:values.popleft()
            if not values:rates.pop(ip,None)

@asynccontextmanager
async def lifespan(app):
    ROOT.mkdir(mode=0o700,exist_ok=True)
    tasks=[asyncio.create_task(worker()),asyncio.create_task(janitor())]
    yield
    for j in jobs.values():kill(j.process)
    for t in tasks:t.cancel()
    await asyncio.gather(*tasks,return_exceptions=True)
    for j in list(jobs.values()):remove(j)
    shutil.rmtree(ROOT,ignore_errors=True)

class UploadLimit:
    """Reject oversized request bodies before multipart parser can spool them."""
    def __init__(self,app):self.app=app
    async def __call__(self,scope,receive,send):
        if scope['type']!='http' or scope['method']!='POST' or scope['path']!='/jobs':return await self.app(scope,receive,send)
        limit=MAX_BYTES+1024**2;headers=dict(scope['headers']);cl=headers.get(b'content-length')
        if cl is not None:
            try:
                if int(cl)>limit:return await JSONResponse({'detail':f'Upload limit: {MAX_MB} MB.'},413)(scope,receive,send)
            except ValueError:return await JSONResponse({'detail':'Invalid content length.'},400)(scope,receive,send)
        size=0
        async def counted():
            nonlocal size
            message=await receive();size+=len(message.get('body',b''))
            if size>limit:raise HTTPException(413,f'Upload limit: {MAX_MB} MB.')
            return message
        await self.app(scope,counted,send)

app=FastAPI(title='PdfRiot',version='1.0.0',docs_url=None,redoc_url=None,openapi_url=None,lifespan=lifespan)
app.add_middleware(UploadLimit)
app.add_middleware(CORSMiddleware,allow_origins=ORIGINS,allow_credentials=False,allow_methods=['GET','POST','DELETE','OPTIONS'],allow_headers=['Content-Type','X-PdfRiot-Key'],expose_headers=['Content-Disposition'])

@app.middleware('http')
async def security(request:Request,call_next):
    origin=request.headers.get('origin')
    if request.method!='OPTIONS' and request.url.path.startswith('/jobs'):
        if origin and origin not in ORIGINS:return JSONResponse({'detail':'Origin not allowed.'},403)
        if ACCESS_KEY and not hmac.compare_digest(request.headers.get('x-pdfriot-key',''),ACCESS_KEY):return JSONResponse({'detail':'Server access key required.'},401)
    response=await call_next(request)
    response.headers['X-Content-Type-Options']='nosniff';response.headers['Cache-Control']='no-store';response.headers['Referrer-Policy']='no-referrer'
    return response

@app.get('/health')
async def health():return {'status':'ok','version':'1.0.0','queue':sum(j.state=='queued' for j in jobs.values()),'max_upload_mb':MAX_MB,'max_files':MAX_FILES,'access_key_required':bool(ACCESS_KEY)}

@app.post('/jobs',status_code=202)
async def create_job(request:Request,tool:str=Form(...),options:str=Form('{}'),files:list[UploadFile]=File(...)):
    global reserved
    if tool not in SERVER_TOOLS:raise HTTPException(400,'Unknown server tool.')
    if not 1<=len(files)<=MAX_FILES or (tool not in MULTI and len(files)!=1):raise HTTPException(400,'Invalid file count.')
    if len(options)>8192:raise HTTPException(400,'Options too large.')
    try:o=json.loads(options)
    except ValueError:raise HTTPException(400,'Invalid options.')
    if not isinstance(o,dict):raise HTTPException(400,'Invalid options.')
    # ASGI server trust proxy configuration determines request.client. Never trust arbitrary X-Forwarded-For directly.
    ip=request.client.host if request.client else 'unknown';now=time.monotonic()
    async with submit_lock:
        values=rates[ip]
        while values and now-values[0]>600:values.popleft()
        if len(values)>=12:raise HTTPException(429,'Too many conversions. Try again in a few minutes.')
        if reserved+sum(j.state in {'queued','running'} for j in jobs.values())>=MAX_JOBS:raise HTTPException(429,'Server is busy. Retry shortly.')
        retained=sorted((j for j in jobs.values() if j.state in {'done','error','cancelled'} and j.downloads==0),key=lambda j:j.updated)
        while len(jobs)+reserved>=MAX_RETAINED and retained:remove(retained.pop(0))
        if len(jobs)+reserved>=MAX_RETAINED:raise HTTPException(429,'Server storage is busy. Retry shortly.')
        if shutil.disk_usage(ROOT).free<512*1024**2:raise HTTPException(503,'Temporary storage is full. Try again later.')
        values.append(now);reserved+=1
    jid=secrets.token_urlsafe(24);directory=ROOT/jid
    try:
        directory.mkdir(mode=0o700);incoming=directory/'input';incoming.mkdir();names=[];size=0
        for i,f in enumerate(files):
            ext=Path(f.filename or '').suffix.lower().lstrip('.')
            if ext not in ACCEPT[tool]:raise HTTPException(400,'Unsupported file extension.')
            original=re.sub(r'[^a-zA-Z0-9._-]+','_',Path(f.filename or 'file').stem).strip('._')[:65] or 'file'
            name=f'{i+1:02d}-{original}.{ext}';names.append(name)
            with (incoming/name).open('wb') as w:
                while chunk:=await f.read(1024*1024):
                    size+=len(chunk)
                    if size>MAX_BYTES:raise HTTPException(413,f'Total upload limit: {MAX_MB} MB.')
                    w.write(chunk)
            if (incoming/name).stat().st_size==0:raise HTTPException(400,'Empty files are not supported.')
        (directory/'manifest.json').write_text(json.dumps({'tool':tool,'files':names,'options':o}));job=Job(jid,directory);jobs[jid]=job;queue.put_nowait(jid)
        return {'id':jid,'state':'queued'}
    except BaseException:shutil.rmtree(directory,ignore_errors=True);raise
    finally:
        reserved-=1
        for f in files:await f.close()

def get_job(jid):
    job=jobs.get(jid)
    if not job:raise HTTPException(404,'Job expired or was lost during a server restart. Submit it again.')
    return job

@app.get('/jobs/{jid}')
async def status(jid:str):
    j=get_job(jid);return {'id':j.id,'state':j.state,'message':j.message,'result':{'name':j.result['name'],'size':j.result['size']} if j.result and j.state=='done' else None}

@app.get('/jobs/{jid}/download')
async def download(jid:str):
    j=get_job(jid)
    if j.state!='done' or not j.result:raise HTTPException(409,'Result not ready.')
    j.downloads+=1
    def finish():j.downloads=max(0,j.downloads-1)
    return FileResponse(j.directory/j.result['path'],filename=j.result['name'],media_type='application/octet-stream',background=BackgroundTask(finish))

@app.delete('/jobs/{jid}')
async def cancel(jid:str):
    j=get_job(jid)
    if j.downloads:raise HTTPException(409,'Download in progress.')
    if j.state=='running':j.cancel=True;kill(j.process);mark(j,'running','Cancelling')
    elif j.state=='queued':j.cancel=True;mark(j,'cancelled','Cancelled');clear_payload(j)
    else:remove(j)
    return {'status':'ok'}
