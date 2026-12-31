// Makes the website: node website/build.mjs   (the result is website/dist, which goes on the gh-pages branch)
import fs from "node:fs"; import { scene } from "../phone/src/scenes.js";
const here = new URL(".", import.meta.url).pathname, out = here + "dist/", REPO = "https://github.com/TanmayPaul1202/PDFMitra", SITE = "https://tanmaypaul1202.github.io/PDFMitra/";
const get = f => `${REPO}/releases/latest/download/${f}`;
const TOOLS = [
  ["Turn files into PDF", [["photos", "Photos to PDF", "JPG, PNG and iPhone photos in one file"], ["scan", "Scan to PDF", "Straightens and cleans photos of pages"], ["word", "Word to PDF", "DOC and DOCX files"], ["slides", "PowerPoint to PDF", "PPT and PPTX files"], ["sheet", "Excel to PDF", "XLS and XLSX files"], ["html", "Web page to PDF", "Saved web pages"]]],
  ["Turn PDF into other files", [["to_word", "PDF to Word", "Edit the text in Word"], ["to_slides", "PDF to PowerPoint", "One slide for each page"], ["to_excel", "PDF to Excel", "Tables into a spreadsheet"], ["to_jpg", "PDF to JPG", "Pages, or the pictures inside"], ["to_md", "PDF to Markdown", "Plain text with headings"], ["to_pdfa", "PDF to PDF/A", "For long-term storage, on the laptop"]]],
  ["Put pages in order", [["merge", "Merge", "Join files into one"], ["split", "Split", "One file into several"], ["remove", "Remove pages", "Delete the ones you don't need"], ["extract", "Extract pages", "Keep only some pages"], ["organise", "Organise", "Move pages into a new order"], ["rotate", "Rotate", "Turn pages the right way up"], ["crop", "Crop", "Trim the edges"], ["compress", "Compress", "Make the file smaller"], ["repair", "Repair", "Recover a damaged file"]]],
  ["Write on it", [["edit", "Edit", "Add text, pictures and shapes"], ["sign", "Sign", "Draw your signature"], ["forms", "Forms", "Fill in a PDF form"], ["watermark", "Watermark", "Text or a logo on each page"], ["numbers", "Page numbers", "Number every page"]]],
  ["Keep it private", [["protect", "Protect", "Lock it with a password"], ["unlock", "Unlock", "Remove a password you know"], ["redact", "Redact", "Black out private details"]]],
  ["Read and study", [["translate", "Translate", "English, Hindi and Gujarati"], ["ocr", "Read scans", "Select and search text in scans"], ["compare", "Compare", "See what changed between two files"], ["points", "Summary", "The main points of a file"], ["workflow", "Workflow", "Run several tools in one go"]]],
];
const count = TOOLS.flatMap(g => g[1]).length; if (count !== 34) throw new Error("expected 34 tools, found " + count);
const film = (id, t = .8) => `<svg viewBox="0 0 320 200" aria-hidden="true" data-film="${id}">${scene(id, t)}</svg>`;
const DEMO = [["merge", "Merge"], ["to_word", "PDF to Word"], ["sign", "Sign"], ["compress", "Compress"], ["translate", "Translate"], ["protect", "Protect"]];
const TEXT = {
  en: ["Photosynthesis", "Green plants make food from sunlight, water and carbon dioxide. This process is called photosynthesis. It happens in the leaves of the plant."],
  hi: ["प्रकाश संश्लेषण", "हरे पौधे सूरज की रोशनी, पानी और कार्बन डाइऑक्साइड से भोजन बनाते हैं। इस प्रक्रिया को प्रकाश संश्लेषण कहा जाता है। यह पौधे की पत्तियों में होता है।"],
  gu: ["પ્રકાશસંશ્લેષણ", "લીલા છોડ સૂર્યપ્રકાશ, પાણી અને કાર્બન ડાયોક્સાઇડમાંથી ખોરાક બનાવે છે. આ પ્રક્રિયાને પ્રકાશસંશ્લેષણ કહેવામાં આવે છે. તે છોડના પાંદડામાં થાય છે."],
};
const mitra = fs.readFileSync(here + "../design/icons/mitra.svg", "utf8").replace("<svg ", '<svg aria-hidden="true" class="mitra" ');
const about = "Free PDF tools for students that work without internet, on Windows laptops and Android phones. Merge, convert, sign, scan, translate and more.";
const html = `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>PDFMitra: PDF tools that work without internet</title><meta name="description" content="${about}"><meta name="theme-color" content="#2340B8">
<link rel="canonical" href="${SITE}"><link rel="icon" href="img/logo.svg" type="image/svg+xml">
<meta property="og:type" content="website"><meta property="og:title" content="PDFMitra: your friend for every PDF job"><meta property="og:description" content="${about}"><meta property="og:url" content="${SITE}"><meta property="og:image" content="${SITE}img/share.png"><meta name="twitter:card" content="summary_large_image">
<link rel="preload" href="fonts/Baloo2-Bold.woff2" as="font" type="font/woff2" crossorigin><link rel="stylesheet" href="style.css"></head>
<body><a class="skip" href="#main">Skip to the page</a>
<header class="hero"><nav class="wrap" aria-label="Page"><a class="name" href="#main">PDFMitra</a><a href="#tools">Tools</a><a href="#install">How to install</a><a href="#questions">Questions</a></nav>
<div class="wrap first" id="main"><div class="say"><h1>Your friend for every PDF job</h1><p>${count} PDF tools for your laptop and phone. They work without internet, so your files stay with you.</p>
<div class="get"><a class="go" href="${get("PDFMitra-Setup.exe")}" data-get="win">Download for Windows</a><a class="go two" href="${get("PDFMitra-Android.apk")}" data-get="apk">Download for Android</a></div><p class="small" id="state" role="status">Free, with no account and no ads.</p></div>
<div class="show"><div class="paper">${film("merge", .4)}</div><div class="pick" role="group" aria-label="See a tool at work">${DEMO.map(([id, n], i) => `<button type="button" data-demo="${id}" aria-pressed="${!i}">${n}</button>`).join("")}</div></div></div></header>
<main>
<section class="wrap both"><div><h2>One app for the laptop, one for the phone</h2><p>Finish an assignment on the laptop, or scan your notes with the phone on the way home. Both apps look the same, so you only learn them once.</p></div>
<div class="shots"><img class="lap" src="img/laptop.webp" width="1770" height="1200" alt="PDFMitra on a laptop, showing the list of tools"><img class="pho" src="img/phone.webp" width="585" height="1200" alt="PDFMitra on a phone, showing the same tools"></div></section>
<section class="tools" id="tools"><div class="wrap"><h2>All ${count} tools</h2><p>Each one shows a small moving picture of what it does, here and in the app.</p>
${TOOLS.map(([g, ts]) => `<h3>${g}</h3><ul>${ts.map(([id, n, d]) => `<li>${film(id)}<b>${n}</b><span>${d}</span></li>`).join("")}</ul>`).join("\n")}</div></section>
<section class="wrap lang"><div><h2>Read it in your own language</h2><p>Translate a PDF between English, Hindi and Gujarati without internet. The new text goes where the old text was, so the page keeps its shape.</p><p class="small">This is a real translation from the app. Check names, numbers and important sentences before you use one.</p></div>
<div><div class="pick dark" role="group" aria-label="Language of the page">${[["en", "English"], ["hi", "Hindi"], ["gu", "Gujarati"]].map(([k, n]) => `<button type="button" data-lang="${k}" aria-pressed="${k === "en"}">${n}</button>`).join("")}</div>
<div class="sheet">${Object.entries(TEXT).map(([k, [t, p]]) => `<div lang="${k}"${k === "en" ? "" : " hidden"}><h3>${t}</h3><p>${p}</p></div>`).join("")}</div></div></section>
<section class="safe"><div class="wrap">${mitra}<div><h2>Your files never leave your device</h2><p>Most PDF websites ask you to upload your file first. PDFMitra does the work on your own laptop or phone. Turn off the internet and it still works.</p><p>The Android app doesn't even ask for permission to use the internet. The code is public, so <a href="${REPO}">anyone can check it on GitHub</a>.</p></div></div></section>
<section class="wrap inst" id="install"><h2>How to install</h2><div class="cols">
<div><h3>Windows laptop</h3><ol><li>Download <b>PDFMitra-Setup.exe</b> and open it.</li><li>If Windows shows a blue warning, press <b>More info</b>, then <b>Run anyway</b>. It appears because the app isn't signed with a paid certificate.</li><li>Follow the steps, then open PDFMitra from the Start menu.</li></ol><a class="go" href="${get("PDFMitra-Setup.exe")}" data-get="win">Download for Windows</a><p class="small" data-size="win">About 190 MB</p></div>
<div><h3>Android phone</h3><ol><li>Download <b>PDFMitra-Android.apk</b> on the phone and open it.</li><li>If Android asks, allow your browser to install apps.</li><li>Press <b>Install</b>, then open PDFMitra.</li></ol><a class="go" href="${get("PDFMitra-Android.apk")}" data-get="apk">Download for Android</a><p class="small" data-size="apk">About 73 MB, for Android 8 or newer</p></div></div></section>
<section class="wrap ask" id="questions"><h2>Questions</h2>
${[["Is it free?", "Yes. There is no account, no ads and no limit on the number of files."],
["Does everything work without internet?", "Yes, once the app is installed. The one exception is turning a web address into a PDF on the laptop, because the page has to be loaded first."],
["Do I need Microsoft Office?", "Only on the laptop, to turn Word, PowerPoint or Excel files into PDF. The free program LibreOffice works too. Everything else works by itself."],
["Is there a version for iPhone or Mac?", "Not at the moment. PDFMitra is for Windows laptops and Android phones."],
["Do the laptop and phone apps have the same tools?", "Almost. The laptop app has all 34. The phone app has 33, without PDF/A, and it can fill in forms but not make new ones."],
["Can I look at the code?", `Yes, it is <a href="${REPO}">on GitHub</a> under the AGPL v3 licence. You can use and change it, and share your version if you share its code too.`]]
.map(([q, a]) => `<details><summary>${q}</summary><p>${a}</p></details>`).join("\n")}</section>
</main>
<footer><div class="wrap"><b>PDFMitra</b><a href="${REPO}">Code on GitHub</a><a href="${REPO}/issues">Report a problem</a><a href="${REPO}/releases">All versions</a></div></footer>
<script type="module" src="site.js"></script></body></html>`;
fs.rmSync(out, { recursive: true, force: true }); fs.mkdirSync(out);
for (const d of ["img", "fonts"]) fs.cpSync(here + d, out + d, { recursive: true });
fs.copyFileSync(here + "../design/icons/logo.svg", out + "img/logo.svg"); fs.copyFileSync(here + "../phone/src/scenes.js", out + "scenes.js");
for (const f of ["style.css", "site.js"]) fs.copyFileSync(here + f, out + f);
fs.writeFileSync(out + "index.html", html); fs.writeFileSync(out + ".nojekyll", "");
fs.writeFileSync(out + "robots.txt", `User-agent: *\nAllow: /\nSitemap: ${SITE}sitemap.xml\n`); fs.writeFileSync(out + "sitemap.xml", `<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>${SITE}</loc></url></urlset>`);
fs.writeFileSync(out + "404.html", html.replace("<head>", '<head><base href="/PDFMitra/">')); console.log("website/dist is ready");
