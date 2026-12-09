export type Opt = {key:string;label:string;type:'number'|'text'|'select'|'check';value:string|number|boolean;min?:number;max?:number;step?:number;choices?:string[];hint?:string};
export type Tool = {id:string;name:string;desc:string;group:string;local:boolean;accept:string;multi:boolean;options:Opt[];icon:string;organize?:boolean};
const n=(key:string,label:string,value:number,min:number,max:number,step=1):Opt=>({key,label,type:'number',value,min,max,step});
const s=(key:string,label:string,value:string,choices:string[]):Opt=>({key,label,type:'select',value,choices});
const t=(key:string,label:string,value='',hint=''):Opt=>({key,label,type:'text',value,hint});
const b=(key:string,label:string,value=false):Opt=>({key,label,type:'check',value});
const pages=t('pages','Pages (blank = all)','','Example: 1,3-5');
const pdf='.pdf',img='.jpg,.jpeg,.png,.webp,.bmp,.gif,.tif,.tiff',localImg='.jpg,.jpeg,.png,.webp',video='.mp4,.mkv,.avi,.mov,.webm',audio='.mp3,.wav,.aac,.flac,.m4a,.ogg';
const margins=[n('left','Left margin %',0,0,90),n('top','Top margin %',0,0,90),n('right','Right margin %',0,0,90),n('bottom','Bottom margin %',0,0,90)];
const quality=n('quality','Quality %',85,1,100);
const imageOut=s('format','Output format','jpg',['jpg','png','webp']);
const trim=[n('start','Start (seconds)',0,0,86400,.1),n('end','End (seconds)',10,.1,86400,.1)];
const make=(group:string,id:string,name:string,desc:string,local:boolean,accept:string,multi=false,options:Opt[]=[],icon='file',organize=false):Tool=>({group,id,name,desc,local,accept,multi,options,icon,organize});
export const groups=['PDF management','Convert to PDF','Convert from PDF','PDF editing','Image conversion','Image editing','OCR','Audio & video'];
export const tools:Tool[]=[
make(groups[0],'merge-pdf','Merge PDF','Combine PDFs in your preferred order.',true,pdf,true,[],'merge'),
make(groups[0],'split-pdf','Split PDF','Split into ranges or individual pages.',true,pdf,false,[t('ranges','Ranges (blank = one file per page)','','Use 1-3;4-7 to create two PDFs.')],'scissors',true),
make(groups[0],'compress-pdf','Compress PDF','Reduce PDF size with adjustable quality.',false,pdf,true,[s('preset','Compression','ebook',['screen','ebook','printer','prepress','aggressive'])],'compress'),
make(groups[0],'target-pdf','PDF to target size','Aim for a file size; download the smallest result even if the target is missed.',false,pdf,false,[n('target_kb','Target size (KB)',500,1,50000),s('mode','Compression mode','aggressive',['aggressive','preserve'])],'compress'),
make(groups[0],'remove-pages','Remove PDF pages','Delete unwanted pages.',true,pdf,false,[pages],'trash',true),
make(groups[0],'extract-pages','Extract PDF pages','Save just the pages you need.',true,pdf,false,[pages],'extract',true),
make(groups[0],'reorder-pages','Reorder PDF pages','Drag pages into a new order.',true,pdf,false,[t('order','Page order','','Example: 3,1,2')],'sort',true),
make(groups[0],'rotate-pdf','Rotate PDF','Turn individual pages or the entire document.',true,pdf,false,[pages,s('degrees','Rotation','90',['90','180','270'])],'rotate',true),
make(groups[0],'crop-pdf','Crop PDF','Trim margins on selected pages.',true,pdf,false,[pages,...margins],'crop',true),
make(groups[0],'insert-pages','Insert PDF pages','Insert blank pages or another PDF.',true,pdf,true,[n('after','Insert after page (0 = beginning)',1,0,10000),n('blank_count','Blank pages (if only one PDF)',1,1,100)],'plus'),
make(groups[0],'remove-blank','Remove blank PDF pages','Detect and remove visually blank pages.',false,pdf,false,[n('threshold','Maximum non-white pixels %',0.03,0,5,.01)],'trash'),
make(groups[0],'repair-pdf','Repair PDF','Attempt to rebuild a damaged PDF.',false,pdf,false,[],'repair'),
make(groups[1],'images-pdf','Images to PDF','Turn photos and scans into one PDF.',true,localImg,true,[s('page_size','Page size','A4',['A4','Letter','Original']),n('margin','Margin (points)',18,0,100)],'image'),
make(groups[1],'word-pdf','Word to PDF','Convert DOC and DOCX documents.',false,'.doc,.docx',true,[],'word'),
make(groups[1],'excel-pdf','Excel to PDF','Convert spreadsheets to printable PDF.',false,'.xls,.xlsx',true,[],'sheet'),
make(groups[1],'ppt-pdf','PowerPoint to PDF','Convert PPT and PPTX slides.',false,'.ppt,.pptx',true,[],'slide'),
make(groups[1],'text-pdf','Text to PDF','Create a PDF from a plain text file.',false,'.txt',true,[],'text'),
make(groups[1],'html-pdf','HTML to PDF','Print a local HTML file (offline assets only).',false,'.html,.htm',false,[],'code'),
make(groups[1],'markdown-pdf','Markdown to PDF','Render Markdown with printable formatting.',false,'.md,.markdown',true,[],'code'),
make(groups[2],'pdf-word','PDF to Word','Convert to editable DOCX. Layout may change.',false,pdf,false,[s('mode','Conversion mode','layout',['layout','text'])],'word'),
make(groups[2],'pdf-images','PDF to JPG / PNG','Render PDF pages as sharp, high-quality images.',true,pdf,false,[pages,s('format','Format','png',['png','jpg']),s('render_quality','Image quality','High (recommended)',['High (recommended)','Standard','Maximum'])],'image',true),
make(groups[2],'pdf-text','PDF to Text','Extract selectable text as TXT.',true,pdf,false,[],'text'),
make(groups[2],'extract-images','Extract PDF images','Download embedded images at their original pixel dimensions, without downsampling.',false,pdf,false,[],'extract'),
make(groups[3],'edit-pdf','Edit PDF','Add text, rectangles or images as overlays.',true,pdf,true,[n('page','Page',1,1,10000),s('kind','Overlay','text',['text','rectangle','image']),t('text','Text','Your text'),n('x','Left position %',10,0,99),n('y','Top position %',10,0,99),n('width','Width %',35,1,100),n('height','Height %',12,1,100),n('font_size','Font size (points)',20,6,100),t('color','Color (hex)','#111111')],'edit',true),
make(groups[4],'jpg-png','JPG to PNG','Convert JPEG images to PNG.',true,'.jpg,.jpeg',true,[],'image'),
make(groups[4],'png-jpg','PNG to JPG','Convert PNG to JPEG with a white background.',true,'.png',true,[quality],'image'),
make(groups[4],'webp-image','WebP to JPG / PNG','Convert WebP to popular image formats.',true,'.webp',true,[s('format','Format','png',['png','jpg']),quality],'image'),
make(groups[4],'image-webp','JPG / PNG to WebP','Create lightweight WebP files.',true,'.jpg,.jpeg,.png',true,[quality],'image'),
make(groups[4],'images-gif','Images to GIF','Create an animated GIF from ordered images.',false,img,true,[n('delay','Frame duration (ms)',300,20,10000),n('max_width','Maximum width (px)',800,16,1600),b('loop','Loop forever',true)],'film'),
make(groups[4],'png-ico','PNG to ICO','Create multi-resolution Windows icons.',false,'.png',true,[],'image'),
make(groups[5],'compress-image','Compress image','Optimize images with adjustable quality.',true,localImg,true,[imageOut,quality],'compress'),
make(groups[5],'target-image','Image to target size','Compress to a maximum size in KB.',true,localImg,true,[n('target_kb','Maximum size (KB)',50,1,50000),s('format','Output format','jpg',['jpg','webp'])],'compress'),
make(groups[5],'crop-image','Crop image','Trim the image using percentage margins.',true,localImg,true,margins,'crop'),
make(groups[5],'rotate-image','Rotate / flip image','Rotate or mirror your photos.',true,localImg,true,[s('degrees','Rotation','90',['0','90','180','270']),b('flip_h','Flip horizontally'),b('flip_v','Flip vertically')],'rotate'),
make(groups[5],'merge-images','Merge images','Join images in a horizontal or vertical strip.',true,localImg,true,[s('direction','Direction','vertical',['vertical','horizontal']),n('gap','Gap (px)',0,0,100),imageOut],'merge'),
make(groups[5],'collage','Photo collage','Arrange images in a clean grid.',true,localImg,true,[n('columns','Columns',2,1,8),n('cell','Cell size (px)',400,64,1200),n('gap','Gap (px)',8,0,100),imageOut],'sort'),
make(groups[5],'grayscale','Black & white image','Convert color images to grayscale.',true,localImg,true,[imageOut],'image'),
make(groups[6],'ocr-pdf','Searchable PDF (OCR)','Add selectable text to scanned pages.',false,pdf,false,[s('language','Language','eng',['eng','hin','eng+hin'])],'scan'),
make(groups[7],'video-convert','Video converter','Convert between MP4, MKV, AVI, MOV and WebM.',false,video,true,[s('format','Format','mp4',['mp4','mkv','avi','mov','webm'])],'film'),
make(groups[7],'trim-video','Trim video','Keep a selected time range.',false,video,false,trim,'scissors'),
make(groups[7],'merge-video','Merge videos','Join clips in order (normalizes resolution).',false,video,true,[],'merge'),
make(groups[7],'video-mp3','Video to MP3','Extract audio from video.',false,video,true,[],'music'),
make(groups[7],'video-gif','Video to GIF','Create a short animated GIF.',false,video,false,[...trim,n('width','Width (px)',480,64,800),n('fps','Frames per second',10,2,20)],'film'),
make(groups[7],'audio-convert','Audio converter','Convert audio formats.',false,audio,true,[s('format','Format','mp3',['mp3','wav','aac','flac'])],'music'),
make(groups[7],'trim-audio','Trim audio','Keep part of an audio file.',false,audio,false,trim,'scissors'),
make(groups[7],'merge-audio','Merge audio','Join audio tracks in order.',false,audio,true,[],'merge')
];
export type Settings=Record<string,string|number|boolean>;
export const initial=(tool:Tool):Settings=>Object.fromEntries(tool.options.map(o=>[o.key,o.value]));
