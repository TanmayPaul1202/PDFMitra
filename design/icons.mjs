import fs from "fs";
export const COLORS={to:"#E4512F",from:"#2563D9",org:"#12835A",edit:"#8A3FC7",safe:"#33415E",read:"#0A7C93"};
const M="#FFC02E",W="#FFFFFF";
const page=(x,y,w,h,f=W,c=6)=>`<path d="M${x+2} ${y}h${w-c-2}l${c} ${c}v${h-c-2}a2 2 0 0 1-2 2h${-(w-4)}a2 2 0 0 1-2-2v${-(h-4)}a2 2 0 0 1 2-2z" fill="${f}"/><path d="M${x+w-c} ${y}v${c-1.5}a1.5 1.5 0 0 0 1.5 1.5h${c-1.5}z" fill="#000" fill-opacity=".22"/>`;
const ln=(d,c=M,w=3)=>`<path d="${d}" fill="none" stroke="${c}" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round"/>`;
const dot=(x,y,r,f=M)=>`<circle cx="${x}" cy="${y}" r="${r}" fill="${f}"/>`;
const box=(x,y,w,h,f=M,r=2)=>`<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${r}" fill="${f}"/>`;
const text=(x,y,n,w,c="#C9D1E3")=>Array.from({length:n},(_,i)=>ln(`M${x} ${y+i*5}h${i==n-1?w*.6:w}`,c,2)).join("");
const badge=(inner,k)=>dot(33,33,9.5,M)+inner;                       // round mark at the lower right
const B=(d,w=2.6)=>ln(d,"#1D2547",w);
const letter={W:"M16 21l2.5 9 3-7 3 7 2.5-9",P:"M18 31V21h4a3 3 0 0 1 0 6h-4",X:"M17.5 21l7 10M24.5 21l-7 10",J:"M23 21v7a3 3 0 0 1-6 0",H:"M17 21v10M25 21v10M17 26h8",M:"M16 31V21l5 6 5-6v10",A:"M16.5 31L21 21l4.5 10M18 28h6"};
const conv=(l,c,into)=>page(11,8,21,29)+ln(letter[l],c,2.8)+badge(into?B("M33 28.5v8M29.5 33.5l3.5 3.5 3.5-3.5"):B("M28.8 33h8M33.5 29.5l3.5 3.5-3.5 3.5"));
const t=COLORS;
const G={
 photos:["to",box(9,12,24,20,W,3)+dot(16,18.5,2.6,M)+ln("M12 29l7-7 5 5 3-3 4 4",t.to,2.6)+badge(B("M33 28.5v8M29.5 33.5l3.5 3.5 3.5-3.5"))],
 scan:["to",ln("M10 17v-5a2 2 0 0 1 2-2h5M31 10h5a2 2 0 0 1 2 2v5M38 31v5a2 2 0 0 1-2 2h-5M17 38h-5a2 2 0 0 1-2-2v-5",W,3)+page(16,14,16,20,W,5)+ln("M10 24h28",M,3)],
 word:["to",conv("W",t.to,1)],slides:["to",conv("P",t.to,1)],sheet:["to",conv("X",t.to,1)],html:["to",conv("H",t.to,1)],
 to_word:["from",conv("W",t.from)],to_slides:["from",conv("P",t.from)],to_excel:["from",conv("X",t.from)],to_jpg:["from",conv("J",t.from)],to_md:["from",conv("M",t.from)],to_pdfa:["from",conv("A",t.from)],
 merge:["org",page(8,9,17,22,"#BFE3D3")+page(23,17,17,22)+ln("M12 36h5M14.5 33.5l2.8 2.5-2.8 2.5",M)],
 split:["org",page(8,13,14,22)+page(26,13,14,22)+ln("M24 9v5M24 18v4M24 26v4M24 34v5",M,2.6)],
 remove:["org",page(11,8,21,29)+text(16,20,3,11)+badge(B("M29 33h8"))],
 extract:["org",page(8,13,18,25,"#BFE3D3")+page(20,8,18,25)+ln("M29 27v-9M25.5 21l3.5-3.5 3.5 3.5",M)],
 organise:["org",page(8,9,13,14,W,4)+page(27,9,13,14,"#BFE3D3",4)+page(8,26,13,14,"#BFE3D3",4)+page(27,26,13,14,W,4)+dot(24,24.5,5.5,M)+B("M21.6 24.5h4.8M24 22.1v4.8",2)],
 rotate:["org",page(16,16,17,22)+ln("M11 24a14 14 0 0 1 24-11M35.5 7.5V13.5H29.5",M)],
 crop:["org",box(16,16,16,16,W,1)+ln("M16 8v24h24M8 16h24v24",M)],
 compress:["org",page(15,14,18,20)+ln("M8 8l6 6M14 9.5V14H9.5M40 8l-6 6M34 9.5V14h4.5M8 40l6-6M14 38.5V34H9.5M40 40l-6-6M34 38.5V34h4.5",M,2.6)],
 repair:["org",page(11,8,21,29)+ln("M20 9l-3 7 6 4-4 6",t.org,2.4)+badge(B("M29.5 33h7M33 29.5v7"))],
 edit:["edit",page(10,8,21,29)+text(15,20,3,10)+`<path d="M24 37l1.5-6L36 20.5a2 2 0 0 1 2.8 0l1.7 1.7a2 2 0 0 1 0 2.8L30 35.5z" fill="${M}"/>`],
 sign:["edit",page(9,8,24,30)+ln("M14 28c3-9 6-9 5-3s2 5 4 1 3-1 6 0",t.edit,2.4)+ln("M14 33.5h13",M,2.4)],
 forms:["edit",page(12,8,24,31)+box(16,17,5,5,M,1)+ln("M24 19.5h8","#C9D1E3",2.4)+box(16,26,5,5,M,1)+ln("M24 28.5h8","#C9D1E3",2.4)],
 watermark:["edit",page(12,8,24,31)+`<path d="M24 16c4 5 6 7.500 6 10.500a6 6 0 0 1-12 0c0-3 2-5.500 6-10.500z" fill="${M}"/>`],
 numbers:["edit",page(12,8,24,31)+text(17,19,2,13)+box(18,28,12,8,M,2)+B("M22.500 30.500l1.700-1v5",1.8)],
 protect:["safe",page(9,7,21,28)+text(14,18,3,10)+box(24,26,16,13,M,3)+ln("M28 26v-3a4 4 0 0 1 8 0v3",M,3)+dot(32,32.500,2,"#1D2547")],
 unlock:["safe",page(9,7,21,28)+text(14,18,3,10)+box(24,26,16,13,M,3)+ln("M28 26v-6a4 4 0 0 1 7.500-2",M,3)+dot(32,32.500,2,"#1D2547")],
 redact:["safe",page(12,8,24,31)+text(17,19,1,18)+box(16,22,16,5,M,1)+box(16,30,10,5,"#1D2547",1)],
 ocr:["read",page(8,8,22,30)+text(13,19,3,11)+`<circle cx="30" cy="28" r="7.500" fill="#DDF3F7" stroke="${M}" stroke-width="3"/>`+ln("M35.500 33.500l5 5",M,3.6)],
 compare:["read",page(7,11,16,25)+page(25,11,16,25)+text(11,21,3,8)+ln("M29 21h8","#C9D1E3",2)+ln("M29 26h8",M,3)+ln("M29 31h5","#C9D1E3",2)],
 points:["read",page(11,8,25,32)+dot(17,20,2)+dot(17,27,2)+dot(17,34,2)+ln("M22 20h9M22 27h9M22 34h6","#0A7C93",2.4)],
 translate:["read",box(7,8,21,22,"#BFE1E8",4)+box(20,18,21,22,W,4)+`<path transform="translate(15 17.5)" d="M0.1 -3.1H-0.1Q-0.2 -2.6 -0.5 -1.9Q-0.7 -1.2 -1.0 -0.4Q-1.2 0.3 -1.4 1.0L-1.7 2.6Q-1.8 3.0 -1.9 3.3Q-2.0 3.7 -2.1 4.1Q-2.3 4.4 -2.3 4.7Q-2.4 5.0 -2.5 5.3Q-2.7 5.4 -3.0 5.4Q-3.2 5.5 -3.5 5.5Q-4.3 5.5 -4.7 5.2Q-5.1 5.0 -5.1 4.5Q-5.1 4.3 -5.0 4.0Q-4.9 3.8 -4.8 3.5Q-4.7 2.9 -4.4 2.0Q-4.1 1.2 -3.8 0.1Q-3.4 -0.9 -3.1 -1.9Q-2.7 -2.9 -2.4 -3.8Q-2.1 -4.6 -1.9 -5.1Q-1.6 -5.2 -1.1 -5.4Q-0.6 -5.5 -0.0 -5.5Q0.7 -5.5 1.3 -5.3Q1.9 -5.1 2.1 -4.6Q2.4 -3.7 2.8 -2.4Q3.2 -1.2 3.6 0.1Q4.0 1.5 4.4 2.7Q4.8 4.0 5.1 5.0Q4.9 5.2 4.5 5.4Q4.1 5.5 3.6 5.5Q2.9 5.5 2.6 5.2Q2.3 5.0 2.1 4.4L1.6 2.5L1.3 1.0Q1.1 0.2 0.8 -0.6Q0.6 -1.3 0.4 -2.0Q0.2 -2.6 0.1 -3.1ZM-2.9 2.9 -1.9 0.9H2.2L2.6 2.9Z" fill="#0A7C93"/><path transform="translate(30.5 29)" d="M2.6 -4.8H5.3V5.8Q5.1 5.9 4.8 5.9Q4.5 6.0 4.1 6.0Q3.3 6.0 2.9 5.7Q2.6 5.4 2.6 4.8ZM7.1 -3.9H1.7Q1.3 -3.9 1.1 -4.1Q0.9 -4.4 0.9 -4.9Q0.9 -5.1 0.9 -5.4Q1.0 -5.7 1.1 -5.8H6.5Q7.3 -5.8 7.3 -4.9Q7.3 -4.6 7.2 -4.3Q7.1 -4.0 7.1 -3.9ZM-5.4 0.8Q-5.5 0.6 -5.6 0.4Q-5.7 0.1 -5.7 -0.2Q-5.7 -0.6 -5.6 -0.8Q-5.5 -1.1 -5.4 -1.3H-3.9Q-3.2 -1.3 -2.8 -1.6Q-2.5 -2.0 -2.5 -2.6Q-2.5 -3.1 -2.8 -3.5Q-3.2 -3.9 -4.0 -3.9Q-4.5 -3.9 -5.0 -3.7Q-5.4 -3.5 -5.7 -3.2Q-6.2 -3.3 -6.4 -3.7Q-6.7 -4.0 -6.7 -4.4Q-6.7 -4.9 -6.3 -5.2Q-6.0 -5.6 -5.3 -5.8Q-4.6 -6.0 -3.7 -6.0Q-2.5 -6.0 -1.6 -5.6Q-0.7 -5.2 -0.2 -4.5Q0.3 -3.8 0.3 -2.9Q0.3 -2.3 -0.0 -1.7Q-0.3 -1.2 -0.7 -0.9Q-0.5 -0.8 -0.3 -0.8Q-0.0 -0.7 0.2 -0.7Q0.5 -0.7 0.7 -0.7Q1.8 -0.7 2.7 -1.0L2.9 1.3Q2.7 1.3 2.4 1.4Q2.2 1.4 1.8 1.4Q1.3 1.4 0.7 1.3Q0.2 1.1 -0.2 1.0L-0.3 1.0Q0.1 1.3 0.3 1.8Q0.5 2.2 0.5 2.7Q0.5 4.0 -0.6 4.8Q-1.7 5.6 -3.7 5.6Q-4.3 5.6 -4.9 5.5Q-5.6 5.4 -6.1 5.2Q-6.6 4.9 -6.9 4.6Q-7.3 4.3 -7.3 3.8Q-7.3 3.3 -7.0 2.9Q-6.7 2.6 -6.3 2.5Q-5.9 2.9 -5.3 3.2Q-4.7 3.4 -4.0 3.4Q-3.2 3.4 -2.7 3.1Q-2.3 2.7 -2.3 2.1Q-2.3 1.5 -2.6 1.2Q-3.0 0.8 -3.6 0.8Z" fill="#1D2547"/>`+ln("M32 9h4a3 3 0 0 1 3 3v2",M,2.6)],
 workflow:["read",ln("M15 14h14a5 5 0 0 1 0 10H19a5 5 0 0 0 0 10h13",W,3)+dot(13,14,5,M)+dot(35,34,5,M)+dot(24,24,4,W)],
};
const mascot=(w=120,wave=true)=>`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 130" width="${w}">
<path d="M22 14h54l24 24v72a10 10 0 0 1-10 10H22a10 10 0 0 1-10-10V24a10 10 0 0 1 10-10z" fill="#FFFFFF"/>
<path d="M76 14v16a8 8 0 0 0 8 8h16z" fill="#FFC02E"/>
<path d="M28 34h32M28 100h46" stroke="#D5DDF3" stroke-width="5" stroke-linecap="round"/>
<circle cx="40" cy="63" r="5.500" fill="#1D2547"/><circle cx="72" cy="63" r="5.500" fill="#1D2547"/>
<circle cx="42" cy="61" r="1.800" fill="#fff"/><circle cx="74" cy="61" r="1.800" fill="#fff"/>
<path d="M44 76c5 8 19 8 24 0" fill="none" stroke="#1D2547" stroke-width="4.500" stroke-linecap="round"/>
<circle cx="29" cy="74" r="5" fill="#FF9D86"/><circle cx="83" cy="74" r="5" fill="#FF9D86"/></svg>`;
fs.mkdirSync("icons",{recursive:true});
for(const [k,[c,g]] of Object.entries(G)) fs.writeFileSync(`icons/${k}.svg`,`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48" width="48" height="48"><rect width="48" height="48" rx="11" fill="${COLORS[c]}"/>${g}</svg>`);
fs.writeFileSync("icons/mitra.svg",mascot());
const logo=`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120" width="512" height="512"><rect width="120" height="120" rx="26" fill="#2340B8"/><g transform="translate(23,18) scale(.64)">${mascot().replace(/^<svg[^>]*>|<\/svg>$/g,"")}</g></svg>`;
fs.writeFileSync("icons/logo.svg",logo);
fs.writeFileSync("sheet.html",`<body style="background:#EEF2FC;font:14px sans-serif">${Object.keys(G).map(k=>`<div style="display:inline-block;width:110px;text-align:center;margin:8px"><img src="icons/${k}.svg" width=72><br>${k}</div>`).join("")}<br><img src="icons/logo.svg" width=120> <span style="background:#2340B8;display:inline-block"><img src="icons/mitra.svg" width=160></span>`);
