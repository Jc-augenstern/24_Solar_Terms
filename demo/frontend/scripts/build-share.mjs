// Builds one self-contained HTML file from the current reports: npm run build:share
// Optional: node scripts/build-share.mjs <out.html> [<fragment.html>]
//   out.html       full document to open from disk or send (default ../share/节气讣告.html)
//   fragment.html  the same page without <html>/<head>/<body>, for hosts that add their own skeleton
// Read-only on project data: the snapshot comes from scripts/export_share_snapshot.py (throwaway database).
import {execFileSync} from 'node:child_process';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {build} from 'vite';
import react from '@vitejs/plugin-react';

const frontend=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const demo=path.dirname(frontend);
const out=path.resolve(process.argv[2]||path.join(demo,'share','节气讣告.html'));
const fragment=process.argv[3]&&path.resolve(process.argv[3]);
const work=await fs.mkdtemp(path.join(os.tmpdir(),'jieqi-share-'));
try{
  const snapshotFile=path.join(work,'snapshot.json');
  execFileSync(path.join(demo,'.venv','Scripts','python.exe'),['-X','utf8',path.join(demo,'scripts','export_share_snapshot.py'),snapshotFile],{cwd:demo,stdio:'inherit'});
  const moduleFile=path.join(work,'shareSnapshot.js');
  await fs.writeFile(moduleFile,`export default JSON.parse(${JSON.stringify(await fs.readFile(snapshotFile,'utf8'))});\n`);
  const outDir=path.join(work,'dist');
  await build({configFile:false,root:frontend,mode:'share',logLevel:'warn',plugins:[react()],
    resolve:{alias:[{find:/^\.\/shareSnapshot$/,replacement:moduleFile}]},
    build:{outDir,emptyOutDir:true,assetsInlineLimit:1e9,cssCodeSplit:false,modulePreload:false,chunkSizeWarningLimit:1e9,reportCompressedSize:false,rollupOptions:{output:{inlineDynamicImports:true}}}});
  let html=await fs.readFile(path.join(outDir,'index.html'),'utf8');
  const asset=async href=>fs.readFile(path.join(outDir,href.replace(/^\//,'')),'utf8');
  const scriptTag=html.match(/<script type="module"[^>]*src="([^"]+)"[^>]*><\/script>/);
  const styleTag=html.match(/<link rel="stylesheet"[^>]*href="([^"]+)"[^>]*>/);
  if(!scriptTag||!styleTag)throw new Error('Unexpected index.html from vite build');
  // Keep the inline script from closing early inside the HTML parser.
  const js=(await asset(scriptTag[1])).replace(/<\/script/gi,'<\\/script').replace(/<!--/g,'<\\!--');
  const css=(await asset(styleTag[1])).replace(/<\/style/gi,'<\\/style');
  const style=`<style>${css}</style>`,script=`<script type="module">${js}</script>`;
  html=html.replace(styleTag[0],()=>style).replace(scriptTag[0],()=>'').replace('</body>',()=>`${script}</body>`)
    .replace(/<title>[^<]*<\/title>/,'<title>节气讣告</title>');
  await fs.mkdir(path.dirname(out),{recursive:true});
  await fs.writeFile(out,html);
  console.log(`share page ${path.relative(process.cwd(),out)} ${(Buffer.byteLength(html)/1e6).toFixed(1)} MB`);
  if(fragment){
    const description=html.match(/<meta name="description"[^>]*>/)?.[0]??'';
    await fs.mkdir(path.dirname(fragment),{recursive:true});
    await fs.writeFile(fragment,`<title>节气讣告</title>\n${description}\n${style}\n<div id="root"></div>\n${script}\n`);
    console.log(`fragment ${fragment}`);
  }
}finally{await fs.rm(work,{recursive:true,force:true})}
