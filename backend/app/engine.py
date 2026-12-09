"""Conversion worker. Every invocation runs in an isolated temporary job directory."""
from __future__ import annotations
import sys, json, os, subprocess, shutil, math, re, zipfile, html, time
from pathlib import Path
from PIL import Image, ImageOps, ImageChops
import fitz
Image.MAX_IMAGE_PIXELS=24_000_000
import warnings
warnings.simplefilter('error', Image.DecompressionBombWarning)

from .registry import SERVER_TOOLS, ACCEPT, MULTI
class ConversionError(Exception): pass

def number(o,k,default,lo,hi,integer=False):
    try: v=float(o.get(k,default))
    except (TypeError,ValueError): raise ConversionError(f'Invalid {k}.')
    if not math.isfinite(v) or not lo<=v<=hi or (integer and v!=int(v)): raise ConversionError(f'{k} must be between {lo} and {hi}.')
    return int(v) if integer else v

def choice(o,k,default,allowed):
    v=o.get(k,default)
    if not isinstance(v,str) or v not in allowed: raise ConversionError(f'Invalid {k}.')
    return v

def run(args, cwd=None,timeout=150):
    try:
        p=subprocess.run([str(a) for a in args],cwd=cwd,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=timeout,check=False)
    except FileNotFoundError: raise ConversionError(f'Processing engine not installed: {args[0]}.')
    except subprocess.TimeoutExpired: raise ConversionError('Conversion timed out. Try a smaller file.')
    if p.returncode:
        # Do not expose local paths or tool output to remote users.
        print(f'{args[0]} failed: {p.stderr[-1200:].decode(errors="replace")}',file=sys.stderr)
        raise ConversionError('Conversion failed. Check the file format, password, and selected options.')
    return p.stdout

def pdf_open(p):
    try: d=fitz.open(p)
    except Exception: raise ConversionError('Cannot open PDF. Try Repair PDF.')
    if not d.is_pdf or d.needs_pass or len(d)==0:
        d.close();raise ConversionError('A non-empty, unencrypted PDF is required.')
    if len(d)>200: d.close();raise ConversionError('Server jobs support up to 200 PDF pages.')
    return d

def gs_pdf(src,dst,preset,dpi=None,timeout=150):
    args=['gs','-q','-dSAFER','-dNOPAUSE','-dBATCH','-sDEVICE=pdfwrite','-dCompatibilityLevel=1.4',f'-dPDFSETTINGS=/{preset}','-dDetectDuplicateImages=true','-dNumRenderingThreads=1']
    if dpi is not None: args += ['-dDownsampleColorImages=true','-dDownsampleGrayImages=true','-dDownsampleMonoImages=true',f'-dColorImageResolution={dpi}',f'-dGrayImageResolution={dpi}',f'-dMonoImageResolution={max(36,dpi*2)}','-dColorImageDownsampleThreshold=1.0','-dGrayImageDownsampleThreshold=1.0','-dMonoImageDownsampleThreshold=1.0']
    run(args+[f'-sOutputFile={dst}',str(src)],timeout=timeout)
    with pdf_open(dst): pass

def raster_compress(src,dst,dpi,quality,gray,deadline):
    # Explicitly lossy: keeps visual pages and their sizes, not searchable text or interactive objects.
    with pdf_open(src) as original, fitz.open() as result:
        for page in original:
            if time.monotonic()>=deadline:raise ConversionError('Compression time budget reached.')
            rect=page.rect
            scale=min(dpi/72,math.sqrt(4_000_000/max(1,rect.width*rect.height)))
            pix=page.get_pixmap(matrix=fitz.Matrix(scale,scale),colorspace=fitz.csGRAY if gray else fitz.csRGB,alpha=False,annots=True)
            jpeg=pix.tobytes('jpg',jpg_quality=quality);del pix
            output=result.new_page(width=rect.width,height=rect.height)
            output.insert_image(output.rect,stream=jpeg,keep_proportion=False)
        result.save(dst,garbage=4,deflate=True,use_objstms=1)
    with pdf_open(dst) as check:
        if check.page_count!=original_count(src):raise ConversionError('Compressed PDF has a different page count.')

def original_count(src):
    with pdf_open(src) as doc:return len(doc)

def compress(src,dst,o,target=False,deadline=None):
    with pdf_open(src) as original:page_count=len(original)
    preset=choice(o,'preset','ebook',{'screen','ebook','printer','prepress','aggressive'})
    if not target and preset!='aggressive':
        gs_pdf(src,dst,preset,timeout=max(1,min(150,deadline-time.monotonic())) if deadline else 150)
        if dst.stat().st_size>=src.stat().st_size: shutil.copyfile(src,dst)
        return
    limit=number(o,'target_kb',500,1,50000,True)*1024 if target else 0
    mode=choice(o,'mode','aggressive',{'aggressive','preserve'}) if target else 'aggressive'
    # Always retain the best valid candidate, including the unchanged original.
    shutil.copyfile(src,dst)
    if target and dst.stat().st_size<=limit:return
    deadline=deadline if deadline is not None else time.monotonic()+max(1,int(os.getenv('JOB_TIMEOUT_SECONDS','240'))-15)
    candidate=dst.with_name(dst.stem+'.candidate.pdf')
    def consider():
        if not candidate.is_file():return
        with pdf_open(candidate) as d:
            if len(d)!=page_count:return
        if candidate.stat().st_size<dst.stat().st_size:os.replace(candidate,dst)
    try:
        # Lossless structure cleanup first; never increase size.
        if time.monotonic()<deadline:
            try:
                with pdf_open(src) as d:d.save(candidate,garbage=4,deflate=True,use_objstms=1)
                consider()
            except (ConversionError,RuntimeError,ValueError):pass
            finally:candidate.unlink(missing_ok=True)
        if target and dst.stat().st_size<=limit:return
        stages=[('ebook',150),('screen',96),('screen',60),('screen',36)] if target else [('screen',96),('screen',48)]
        for profile,dpi in stages:
            remaining=deadline-time.monotonic()
            if remaining<2:break
            # Bound each pass so a slow document cannot consume the entire job budget.
            timeout=min(45,remaining/2 if mode=='aggressive' else remaining)
            try:
                gs_pdf(src,candidate,profile,dpi,timeout=timeout);consider()
            except ConversionError:pass
            finally:candidate.unlink(missing_ok=True)
            if target and dst.stat().st_size<=limit:return
        if mode=='aggressive':
            for dpi,quality,gray in [(72,35,False),(48,20,False),(36,12,True),(24,8,True)]:
                if time.monotonic()>=deadline:break
                try:raster_compress(src,candidate,dpi,quality,gray,deadline);consider()
                except (ConversionError,RuntimeError,ValueError):pass
                finally:candidate.unlink(missing_ok=True)
                if target and dst.stat().st_size<=limit:return
    finally:candidate.unlink(missing_ok=True)

def remove_blank(src,dst,o):
    threshold=number(o,'threshold',.03,0,5)/100
    with pdf_open(src) as d:
        out=fitz.open()
        for i,p in enumerate(d):
            pix=p.get_pixmap(matrix=fitz.Matrix(.5,.5),colorspace=fitz.csGRAY,alpha=False)
            im=Image.frombytes('L',(pix.width,pix.height),pix.samples)
            hist=im.histogram();ratio=sum(hist[:245])/(pix.width*pix.height)
            if ratio>threshold:out.insert_pdf(d,from_page=i,to_page=i)
        if not len(out):raise ConversionError('All pages were detected as blank; no PDF was created.')
        out.save(dst,garbage=3,deflate=True);out.close()

def repair(src,dst):
    try:
        with pdf_open(src) as d:d.save(dst,garbage=4,deflate=True)
    except Exception:
        if shutil.which('qpdf'):
            p=subprocess.run(['qpdf',str(src),str(dst)],capture_output=True,timeout=60)
            if p.returncode not in (0,3):raise ConversionError('PDF is too damaged to repair.')
        else:raise ConversionError('PDF is too damaged to repair.')
    with pdf_open(dst):pass

def office(src,dst,work):
    folder=work/'office';folder.mkdir(exist_ok=True)
    profile=work/'lo-profile';profile.mkdir(exist_ok=True)
    # Macro execution disabled through LibreOffice user policy; external links are not intentionally refreshed.
    user=profile/'user';user.mkdir(exist_ok=True)
    (user/'registrymodifications.xcu').write_text('''<?xml version="1.0"?><oor:items xmlns:oor="http://openoffice.org/2001/registry"><item oor:path="/org.openoffice.Office.Common/Security/Scripting"><prop oor:name="MacroSecurityLevel" oor:op="fuse"><value>3</value></prop></item><item oor:path="/org.openoffice.Office.Common/Security/Scripting"><prop oor:name="DisableMacrosExecution" oor:op="fuse"><value>true</value></prop></item></oor:items>''')
    # Reject obvious macro-enabled / external OOXML packages and zip bombs before opening.
    if zipfile.is_zipfile(src):
        with zipfile.ZipFile(src) as z:
            info=z.infolist()
            if len(info)>10000 or sum(x.file_size for x in info)>150*1024**2:raise ConversionError('Office archive exceeds safe expansion limits.')
            for x in info:
                if 'vbaproject' in x.filename.lower() or 'externallinks/' in x.filename.lower():raise ConversionError('Documents containing macros or external workbook links are not supported.')
                if x.filename.endswith('.rels') and re.search(rb'TargetMode\s*=\s*[\"\']External[\"\']', z.read(x),re.I):raise ConversionError('Documents containing external relationships are not supported. Remove external links first.')
    run(['libreoffice',f'-env:UserInstallation={profile.as_uri()}','--headless','--nologo','--nodefault','--nolockcheck','--norestore','--convert-to','pdf','--outdir',folder,src],timeout=120)
    actual=folder/(src.stem+'.pdf')
    if not actual.is_file():raise ConversionError('Office conversion did not produce a PDF.')
    shutil.move(actual,dst)
    with pdf_open(dst):pass

def html_pdf(src,dst,kind):
    from weasyprint import HTML,CSS
    from urllib.parse import urlparse
    from weasyprint.urls import default_url_fetcher
    def deny_external(url,*args,**kwargs):
        if url.startswith('data:image/') and len(url)<8_000_000:return default_url_fetcher(url,*args,**kwargs)
        raise ValueError('External and local resources are blocked.')
    if src.stat().st_size>3*1024**2:raise ConversionError('Text/HTML files must be smaller than 3 MB.')
    text=src.read_text(encoding='utf-8-sig',errors='replace')
    if kind=='text-pdf':text='<pre>'+html.escape(text)+'</pre>'
    elif kind=='markdown-pdf':
        from markdown_it import MarkdownIt
        text=MarkdownIt('commonmark',{'html':False}).enable('table').render(text)
    css='@page {size:A4;margin:18mm} body{font-family: sans-serif;font-size:11pt;line-height:1.45;overflow-wrap:anywhere} pre{white-space:pre-wrap;font-family:monospace} img{max-width:100%} table{border-collapse:collapse}td,th{border:1px solid #aaa;padding:5px}'
    HTML(string=text,url_fetcher=deny_external).write_pdf(dst,stylesheets=[CSS(string=css,url_fetcher=deny_external)])
    with pdf_open(dst):pass

def pdf_word(src,dst,o):
    mode=choice(o,'mode','layout',{'layout','text'})
    with pdf_open(src) as d:
        if mode=='text':
            from docx import Document
            doc=Document();found=False
            for i,p in enumerate(d):
                if i:doc.add_page_break()
                for line in p.get_text().splitlines():doc.add_paragraph(line);found|=bool(line.strip())
            if not found:raise ConversionError('No selectable text found. Run OCR first.')
            doc.save(dst);return
        if len(d)>30:raise ConversionError('Layout conversion is limited to 30 pages on the free server. Split the PDF or choose text mode.')
        if not any(p.get_text().strip() for p in d):raise ConversionError('No selectable text found. Run OCR first.')
    try:from pdf2docx import Converter
    except ImportError:raise ConversionError('Layout conversion engine is not installed. Choose text mode.')
    cv=Converter(str(src))
    try:cv.convert(str(dst),multi_processing=False)
    finally:cv.close()

def extract_images(src,folder):
    results=[];seen=set()
    with pdf_open(src) as d:
        for p in d:
            for im in p.get_images(full=True):
                x=im[0]
                if x in seen:continue
                seen.add(x);data=d.extract_image(x)
                if not data:continue
                if len(results)>=200:raise ConversionError('More than 200 embedded images. Split the PDF first.')
                dest=folder/f'image-{len(results)+1:03d}.{data["ext"]}';dest.write_bytes(data['image']);results.append(dest)
    if not results:raise ConversionError('No embedded images found. Use PDF to JPG/PNG for rendered pages.')
    return results

def image_open(p):
    with Image.open(p) as im:
        if im.width*im.height>24_000_000:raise ConversionError('Image exceeds 24 megapixels.')
        return ImageOps.exif_transpose(im).convert('RGBA')

def gif(files,dst,o):
    delay=number(o,'delay',300,20,10000,True);maxw=number(o,'max_width',800,16,1600,True)
    frames=[]
    for f in files:
        im=image_open(f);im.thumbnail((maxw,maxw),Image.Resampling.LANCZOS);frames.append(im)
    w=max(f.width for f in frames);h=max(f.height for f in frames)
    if w*h*len(frames)>24_000_000:raise ConversionError('GIF frames exceed memory budget. Reduce width or file count.')
    canvases=[]
    for im in frames:
        c=Image.new('RGB',(w,h),'white');c.paste(im,((w-im.width)//2,(h-im.height)//2),im);canvases.append(c)
    kwargs={'save_all':True,'append_images':canvases[1:],'duration':delay,'disposal':2}
    if o.get('loop',True) is True:kwargs['loop']=0
    canvases[0].save(dst,**kwargs)

def ico(src,dst):
    im=image_open(src);im.thumbnail((256,256));c=Image.new('RGBA',(256,256));c.paste(im,((256-im.width)//2,(256-im.height)//2));c.save(dst,format='ICO',sizes=[(16,16),(32,32),(48,48),(64,64),(128,128),(256,256)])

def ocr(src,dst,o,work):
    language=choice(o,'language','eng',{'eng','hin','eng+hin'})
    # OCR only pages without selectable text. Original pages retained by OCRmyPDF.
    with pdf_open(src) as d:
        if len(d)>40:raise ConversionError('OCR is limited to 40 pages per server job. Split the PDF first.')
    if shutil.which('ocrmypdf'):
        run(['ocrmypdf','--jobs','1','--skip-text','--optimize','0','--output-type','pdf','--tesseract-timeout','45','-l',language,src,dst],timeout=220)
    else:
        # Local/test fallback: render and recognize image-only pages, preserve pages containing text.
        with pdf_open(src) as d:
            out=fitz.open()
            for i,p in enumerate(d):
                if p.get_text().strip():out.insert_pdf(d,from_page=i,to_page=i);continue
                scale=min(200/72,math.sqrt(12_000_000/(p.rect.width*p.rect.height)))
                pix=p.get_pixmap(matrix=fitz.Matrix(scale,scale),alpha=False);base=work/f'ocr-{i}';img=base.with_suffix('.png');pix.save(img)
                run(['tesseract',img,base,'-l',language,'pdf'],timeout=45)
                with fitz.open(base.with_suffix('.pdf')) as recognized:out.insert_pdf(recognized)
                img.unlink();base.with_suffix('.pdf').unlink()
            out.save(dst,garbage=3,deflate=True);out.close()

MEDIA_FORMATS='mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi,mp3,wav,aac,flac,ogg'
def probe(src):
    raw=run(['ffprobe','-v','error','-protocol_whitelist','file,pipe','-format_whitelist',MEDIA_FORMATS,'-show_streams','-show_format','-of','json',src],timeout=15)
    try:return json.loads(raw)
    except ValueError:raise ConversionError('Cannot read media file.')

def duration(info):
    try:d=float(info['format']['duration'])
    except (KeyError,ValueError,TypeError):raise ConversionError('Cannot determine media duration.')
    if not math.isfinite(d) or d<=0:raise ConversionError('Invalid media duration.')
    return d

def media_args(fmt,video=True):
    if not video:return {'mp3':['-c:a','libmp3lame','-b:a','160k'],'wav':['-c:a','pcm_s16le'],'aac':['-c:a','aac','-b:a','160k'],'flac':['-c:a','flac']}[fmt]
    if fmt=='webm':return ['-c:v','libvpx-vp9','-deadline','realtime','-cpu-used','6','-b:v','900k','-c:a','libopus','-b:a','96k']
    if fmt=='avi':return ['-c:v','mpeg4','-q:v','5','-c:a','libmp3lame','-b:a','128k']
    return ['-c:v','libx264','-preset','ultrafast','-crf','25','-pix_fmt','yuv420p','-c:a','aac','-b:a','128k']+(['-movflags','+faststart'] if fmt in {'mp4','mov'} else [])

def ffmpeg(args,dst,timeout=190):
    # Only known media containers; prevent playlists/remote protocols in uploaded files.
    guarded=[]
    for i,a in enumerate(args):
        if a=='-i':
            fmt='lavfi' if i>=2 and args[i-2:i]==['-f','lavfi'] else 'concat,'+MEDIA_FORMATS if args[:2]==['-f','concat'] else MEDIA_FORMATS
            guarded+=['-protocol_whitelist','file,pipe','-format_whitelist',fmt]
        guarded.append(a)
    run(['ffmpeg','-hide_banner','-loglevel','error','-nostdin','-y','-threads','1','-filter_threads','1','-filter_complex_threads','1',*guarded,'-threads','1',dst],timeout=timeout)
    if not dst.is_file() or not dst.stat().st_size:raise ConversionError('No media output produced.')

def media(id,files,folder,o):
    info=[probe(f) for f in files];ds=[duration(x) for x in info];is_video=id.startswith('video') or id in {'trim-video','merge-video'}
    for x in info:
        required='video' if is_video else 'audio'
        if not any(s.get('codec_type')==required for s in x.get('streams',[])):raise ConversionError(f'Missing {required} stream.')
        for stream in x.get('streams',[]):
            if stream.get('codec_type')=='video' and int(stream.get('width',0))*int(stream.get('height',0))>3840*2160:raise ConversionError('Video exceeds the 4K input safety limit.')
    if sum(ds)>(300 if is_video else 1800):raise ConversionError('Free server media limit: 5 minutes of video or 30 minutes of audio per job.')
    if id in {'merge-video','merge-audio'}:
        if len(files)<2:raise ConversionError('Select at least two files.')
        parts=[]
        for i,(f,meta,d) in enumerate(zip(files,info,ds)):
            part=folder.parent/f'part-{i}.{"mp4" if is_video else "wav"}'
            if is_video:
                has_audio=any(s.get('codec_type')=='audio' for s in meta['streams']);args=['-i',f]
                if not has_audio:args+=['-f','lavfi','-i','anullsrc=r=44100:cl=stereo']
                args+=['-map','0:v:0','-map','0:a:0' if has_audio else '1:a:0','-t',str(d),'-vf','scale=854:480:force_original_aspect_ratio=decrease:force_divisible_by=2,pad=854:480:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=24','-ar','44100','-ac','2',*media_args('mp4')]
            else:args=['-i',f,'-map','0:a:0','-vn','-ar','44100','-ac','2','-c:a','pcm_s16le']
            ffmpeg(args,part);parts.append(part)
        manifest=folder.parent/'concat.txt';manifest.write_text(''.join(f"file '{p.name}'\n" for p in parts));dst=folder/('merged.mp4' if is_video else 'merged.wav')
        ffmpeg(['-f','concat','-safe','1','-i',manifest,'-c','copy'],dst);return [dst]
    out=[]
    for i,(f,meta,d) in enumerate(zip(files,info,ds)):
        trim=id in {'trim-video','trim-audio','video-gif'};args=[]
        if trim:
            start=number(o,'start',0,0,d);end=number(o,'end',10,0,d)
            if end<=start:raise ConversionError('End must be after start and within the file duration.')
            if id=='video-gif' and end-start>20:raise ConversionError('GIF clips are limited to 20 seconds.')
            args+=['-ss',str(start),'-i',f,'-t',str(end-start)]
        else:args+=['-i',f]
        if id=='video-gif':
            fmt='gif';width=number(o,'width',480,64,800,True);fps=number(o,'fps',10,2,20,True)
            args+=['-an','-vf',f'fps={fps},scale={width}:-1:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse','-loop','0']
        elif id in {'video-mp3','audio-convert','trim-audio'}:
            fmt='mp3' if id!='audio-convert' else choice(o,'format','mp3',{'mp3','wav','aac','flac'})
            if not any(s.get('codec_type')=='audio' for s in meta['streams']):raise ConversionError('No audio stream found.')
            args+=['-map','0:a:0','-vn',*media_args(fmt,False)]
        else:
            fmt='mp4' if id=='trim-video' else choice(o,'format','mp4',{'mp4','mkv','avi','mov','webm'})
            args+=['-map','0:v:0','-map','0:a:0?','-vf',"scale='min(1280,iw)':-2,fps=30",*media_args(fmt)]
        dst=folder/f'{f.stem}-{id}.{fmt}';ffmpeg(args,dst);out.append(dst)
    return out

def convert(id,files,folder,o):
    folder.mkdir(exist_ok=True);work=folder.parent
    if id not in SERVER_TOOLS:raise ConversionError('Unknown tool.')
    if not files or (len(files)>1 and id not in MULTI):raise ConversionError('Invalid file count.')
    if any(f.suffix.lower().lstrip('.') not in ACCEPT[id] for f in files):raise ConversionError('Unsupported file extension.')
    if id.startswith(('video-','audio-')) or id in {'trim-video','merge-video','trim-audio','merge-audio'}:return media(id,files,folder,o)
    if id=='extract-images':return extract_images(files[0],folder)
    if id=='images-gif':dst=folder/'animation.gif';gif(files,dst,o);return [dst]
    outputs=[]
    compression_deadline=time.monotonic()+max(1,int(os.getenv('JOB_TIMEOUT_SECONDS','240'))-15)
    for i,src in enumerate(files):
        dst=folder/f'{src.stem}-{id}.{ "docx" if id=="pdf-word" else "ico" if id=="png-ico" else "pdf"}'
        if id in {'compress-pdf','target-pdf'}:
            deadline=time.monotonic()+max(1,(compression_deadline-time.monotonic())/(len(files)-i))
            compress(src,dst,o,id=='target-pdf',deadline)
        elif id=='remove-blank':remove_blank(src,dst,o)
        elif id=='repair-pdf':repair(src,dst)
        elif id in {'word-pdf','excel-pdf','ppt-pdf'}:office(src,dst,work)
        elif id in {'text-pdf','html-pdf','markdown-pdf'}:html_pdf(src,dst,id)
        elif id=='pdf-word':pdf_word(src,dst,o)
        elif id=='png-ico':ico(src,dst)
        elif id=='ocr-pdf':ocr(src,dst,o,work)
        else:raise ConversionError('Unknown conversion.')
        outputs.append(dst)
    return outputs

def main():
    manifest=Path(sys.argv[1]);m=json.loads(manifest.read_text());work=manifest.parent
    try:
        out=convert(m['tool'],[work/'input'/x for x in m['files']],work/'output',m['options'])
        if sum(x.stat().st_size for x in out)>100*1024**2:raise ConversionError('Output exceeds 100 MB. Process smaller batches.')
        if len(out)>1:
            dest=work/'result.zip'
            with zipfile.ZipFile(dest,'w',compression=zipfile.ZIP_STORED) as z:
                for p in out:z.write(p,p.name)
            result={'path':dest.name,'name':f"{m['tool']}-results.zip"}
        else:result={'path':str(out[0].relative_to(work)),'name':out[0].name}
        (work/'result.json').write_text(json.dumps(result))
    except ConversionError as e:(work/'error.txt').write_text(str(e));sys.exit(1)
    except Exception as e:
        print(type(e).__name__,str(e)[:500],file=sys.stderr);(work/'error.txt').write_text('Conversion failed. Check your file and options, or try a smaller batch.');sys.exit(1)
if __name__=='__main__':main()
