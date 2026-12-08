from pathlib import Path
import json, shutil, subprocess
import pytest, fitz
from PIL import Image, ImageDraw, ImageFont
from app.engine import convert, ConversionError, SERVER_TOOLS

@pytest.fixture(scope='module')
def fixtures(tmp_path_factory):
    p=tmp_path_factory.mktemp('fixtures')
    im=Image.new('RGB',(320,160),'white');ImageDraw.Draw(im).rectangle((10,10,100,100),fill='red');im.save(p/'red.png')
    Image.new('RGB',(120,200),'blue').save(p/'blue.png')
    doc=fitz.open();page=doc.new_page();page.insert_text((72,72),'PdfRiot test document');page.insert_image(fitz.Rect(72,100,200,160),filename=str(p/'red.png'));doc.new_page();doc.save(p/'document.pdf');doc.close()
    (p/'notes.txt').write_text('Hello PdfRiot.\nSecond line.');(p/'page.html').write_text('<h1>Local HTML</h1><p>Text</p>');(p/'notes.md').write_text('# Markdown\n\n- Example\n- Example 2')
    from docx import Document
    d=Document();d.add_paragraph('Word test');d.save(p/'word.docx')
    if shutil.which('libreoffice'):
        # Tiny OOXML fixtures produced by LibreOffice itself where available.
        try:
            import openpyxl
            w=openpyxl.Workbook();w.active['A1']='Excel test';w.save(p/'sheet.xlsx')
            from pptx import Presentation
            r=Presentation();slide=r.slides.add_slide(r.slide_layouts[0]);slide.shapes.title.text='PowerPoint test';r.save(p/'slides.pptx')
        except ImportError:pass
    if shutil.which('ffmpeg'):
        def ff(*args):subprocess.run(['ffmpeg','-y','-v','error',*map(str,args)],check=True)
        ff('-f','lavfi','-i','testsrc2=size=160x120:rate=12','-f','lavfi','-i','sine=frequency=440','-t','2','-c:v','libx264','-c:a','aac',p/'video.mp4')
        ff('-f','lavfi','-i','testsrc2=size=160x120:rate=12','-t','1','-c:v','libx264',p/'silent.mp4')
        ff('-f','lavfi','-i','sine=frequency=440','-t','2',p/'audio.wav');ff('-f','lavfi','-i','sine=frequency=880','-t','1',p/'audio2.wav')
    if shutil.which('tesseract'):
        scan=Image.new('RGB',(1200,360),'white');draw=ImageDraw.Draw(scan)
        font=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',48)
        draw.text((40,60),'PdfRiot searchable document',font=font,fill='black');scan.save(p/'scan.pdf','PDF',resolution=150)
    return p

CASES=[
 ('compress-pdf',['document.pdf'],{},'gs'),('target-pdf',['document.pdf'],{'target_kb':30},'gs'),('remove-blank',['document.pdf'],{},None),('repair-pdf',['document.pdf'],{},None),('word-pdf',['word.docx'],{},'libreoffice'),('excel-pdf',['sheet.xlsx'],{},'libreoffice'),('ppt-pdf',['slides.pptx'],{},'libreoffice'),('text-pdf',['notes.txt'],{},None),('html-pdf',['page.html'],{},None),('markdown-pdf',['notes.md'],{},None),('pdf-word',['document.pdf'],{'mode':'text'},None),('extract-images',['document.pdf'],{},None),('images-gif',['red.png','blue.png'],{},None),('png-ico',['red.png'],{},None),('ocr-pdf',['scan.pdf'],{},'tesseract'),('video-convert',['video.mp4'],{'format':'webm'},'ffmpeg'),('trim-video',['video.mp4'],{'start':0,'end':1},'ffmpeg'),('merge-video',['video.mp4','silent.mp4'],{},'ffmpeg'),('video-mp3',['video.mp4'],{},'ffmpeg'),('video-gif',['video.mp4'],{'start':0,'end':1,'width':128,'fps':5},'ffmpeg'),('audio-convert',['audio.wav'],{'format':'flac'},'ffmpeg'),('trim-audio',['audio.wav'],{'start':0,'end':1},'ffmpeg'),('merge-audio',['audio.wav','audio2.wav'],{},'ffmpeg')]
@pytest.mark.parametrize('tool,files,options,executable',CASES,ids=[c[0] for c in CASES])
def test_conversion(tool,files,options,executable,fixtures,tmp_path):
    if executable and not shutil.which(executable):pytest.skip(f'{executable} unavailable')
    if any(not (fixtures/f).exists() for f in files):pytest.skip('Fixture engine unavailable')
    results=convert(tool,[fixtures/f for f in files],tmp_path/'output',options)
    assert results and all(p.stat().st_size>0 for p in results)
    for p in results:
        if p.suffix=='.pdf':
            with fitz.open(p) as d:
                assert d.page_count>=1
                if tool=='remove-blank':assert d.page_count==1
                if tool=='ocr-pdf':assert 'searchable' in ''.join(x.get_text() for x in d).lower()
        if p.suffix=='.gif':
            with Image.open(p) as img:assert img.n_frames>1
        if p.suffix=='.ico':
            with Image.open(p) as img:assert (16,16) in img.ico.sizes()
    if tool=='target-pdf':assert results[0].stat().st_size<=30*1024
    if tool=='pdf-word':
        from docx import Document
        assert any('PdfRiot' in p.text for p in Document(results[0]).paragraphs)

def test_registry():assert SERVER_TOOLS=={c[0] for c in CASES}
def test_invalid_format(fixtures,tmp_path):
    with pytest.raises(ConversionError):convert('word-pdf',[fixtures/'red.png'],tmp_path/'out',{})
def test_impossible_target(fixtures,tmp_path):
    if not shutil.which('gs'):pytest.skip('gs unavailable')
    # Actual target-size search, not merely the early return path.
    with pytest.raises(ConversionError):convert('target-pdf',[fixtures/'document.pdf'],tmp_path/'out',{'target_kb':0})

def test_layout_mode(fixtures,tmp_path):
    pytest.importorskip('pdf2docx');out=convert('pdf-word',[fixtures/'document.pdf'],tmp_path/'out',{'mode':'layout'});assert out[0].stat().st_size>0
