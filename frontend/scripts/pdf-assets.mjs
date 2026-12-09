import {cpSync,mkdirSync} from 'node:fs';
for(const name of ['cmaps','standard_fonts']){mkdirSync(`public/pdfjs/${name}`,{recursive:true});cpSync(`node_modules/pdfjs-dist/${name}`,`public/pdfjs/${name}`,{recursive:true});}
