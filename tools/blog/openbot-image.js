// GTM-262: featured image of «Antes de instalar OpenBot», same method and style as n8n.js (aviso-a-n8n).
// Texts: vigil docs/research/guia-openbot/imagen.md. Run from this folder: node openbot.js (needs logo.svg here).
const { chromium } = require('playwright'); const fs=require('fs');
let logo=fs.readFileSync('logo.svg','utf8').replace(/fill="#?[0-9A-Fa-f]{3,6}"/g,'fill="#F5F4F0"').replace(/stroke="#?[0-9A-Fa-f]{3,6}"/g,'stroke="#F5F4F0"');
const RISK='#A3361F', SAGE='#3F5E49';
const T={es:{tag:"Guía · OpenBot",h:"Qué hace sin preguntarte",a:["sin preguntar",["leer","cambios corrientes","comandos en su ordenador"]],b:["te pregunta antes",["borrar","enviar","pagar"]],f:"antes-de-instalar-openbot-es"},
 en:{tag:"Guide · OpenBot",h:"What it does without asking",a:["without asking",["read","ordinary changes","commands on its computer"]],b:["asks you first",["delete","send","pay"]],f:"before-you-install-openbot-en"},
 ca:{tag:"Guia · OpenBot",h:"Què fa sense preguntar-te",a:["sense preguntar",["llegir","canvis corrents","ordres al seu ordinador"]],b:["et pregunta abans",["esborrar","enviar","pagar"]],f:"abans-dinstallar-openbot-ca"}};
const css=`*{box-sizing:border-box;margin:0}body{width:1280px;height:720px;background:#1A1A18;color:#F5F4F0;font-family:Inter,sans-serif;position:relative;overflow:hidden}
.glow{position:absolute;right:-180px;top:-160px;width:820px;height:820px;border-radius:50%;background:radial-gradient(circle,rgba(200,135,43,.30),rgba(200,135,43,0) 62%)}
.l{position:absolute;left:64px;top:56px;width:520px}.logo svg{height:34px;width:auto}
.tag{display:inline-block;margin-top:58px;background:#C8872B;color:#1A1A18;font-weight:800;font-size:26px;padding:10px 20px;border-radius:10px}
h1{font-size:70px;line-height:1.04;font-weight:800;letter-spacing:-.03em;margin-top:30px}
svg.g{position:absolute;left:0;top:0}
.bot{position:absolute;left:600px;top:315px;width:110px;height:90px;border-radius:18px;background:#F5F4F0;color:#1A1A18;font-weight:800;font-size:32px;display:flex;align-items:center;justify-content:center}
.grp{position:absolute;left:820px;font-weight:800;font-size:22px;letter-spacing:.06em;text-transform:uppercase;padding:6px 14px;border-radius:8px;color:#F5F4F0}
.it{position:absolute;left:836px;font-size:28px;font-weight:800;line-height:1}`;
(async()=>{const b=await chromium.launch();const p=await b.newPage({viewport:{width:1280,height:720},deviceScaleFactor:1});
 for(const l of['es','en','ca']){const t=T[l];
  // three solid lines (risk) up, three dashed lines (sage) down, from the Bot's right edge
  const ya=[150,212,274], yb=[446,508,570], x0=710, y0=360, x1=820;
  let svg=`<svg class="g" width="1280" height="720">`;
  for(const y of ya) svg+=`<line x1="${x0}" y1="${y0-14}" x2="${x1}" y2="${y}" stroke="${RISK}" stroke-width="5" stroke-linecap="round"/><circle cx="${x1}" cy="${y}" r="7" fill="${RISK}"/>`;
  for(const y of yb) svg+=`<line x1="${x0}" y1="${y0+14}" x2="${x1}" y2="${y}" stroke="${SAGE}" stroke-width="5" stroke-dasharray="14 10" stroke-linecap="round"/><circle cx="${x1}" cy="${y}" r="7" fill="${SAGE}"/>`;
  svg+=`</svg>`;
  const items=(ys,arr)=>arr.map((s,i)=>`<div class="it" style="top:${ys[i]-14}px">${s}</div>`).join('');
  const html=`<html><head><style>${css}</style></head><body><div class="glow"></div><div class="l"><div class="logo">${logo}</div><div class="tag">${t.tag}</div><h1>${t.h}</h1></div>${svg}<div class="bot">Bot</div>`+
   `<div class="grp" style="top:86px;background:${RISK}">${t.a[0]}</div>${items(ya,t.a[1])}`+
   `<div class="grp" style="top:614px;background:${SAGE}">${t.b[0]}</div>${items(yb,t.b[1])}</body></html>`;
  await p.setContent(html);
  await p.waitForTimeout(100);await p.screenshot({path:`${t.f}.jpg`,type:'jpeg',quality:92});}
 await b.close();console.log('ok')})();
