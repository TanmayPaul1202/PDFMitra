const LANGS = [["eng", "English"], ["hin", "Hindi and English"], ["guj", "Gujarati and English"]];
const lang = when => ({ key: "lang", label: "Language in the pages", type: "choice", def: "eng", list: LANGS, when });
const pages = { key: "pages", label: "Pages", type: "text", def: "", hint: "Empty means all pages. Example: 1-3, 5" };
export const GROUPS = [["to", "Convert to PDF"], ["from", "Convert from PDF"], ["org", "Organise pages"], ["edit", "Edit"], ["safe", "Security"], ["read", "Read and study"]];
const T = (id, group, name, blurb, kind, button, more = {}) => ({ id, group, name, blurb, kind, button, opts: [], ...more });
export const TOOLS = [
  T("photos", "to", "Photos to PDF", "JPG, PNG and iPhone photos", "image", "Make PDF", { together: true, camera: true, opts: [{ key: "size", label: "Page size", type: "choice", def: "a4", list: [["a4", "A4"], ["same", "Same as the photo"]] }] }),
  T("scan", "to", "Scan to PDF", "Use the camera as a scanner", "image", "Make scan", { together: true, camera: true, opts: [{ key: "look", label: "Look", type: "choice", def: "colour", list: [["colour", "Clean, in colour"], ["bw", "Black and white"], ["photo", "Keep as photo"]] }, { key: "read", label: "Make the text searchable", type: "check", def: false }, lang(o => o.read)] }),
  T("word", "to", "Word to PDF", "DOCX files", "docx", "Convert"), T("slides", "to", "PowerPoint to PDF", "PPTX files", "pptx", "Convert"),
  T("sheet", "to", "Excel to PDF", "XLSX files", "xlsx", "Convert"), T("html", "to", "Web page to PDF", "Saved web pages", "html", "Convert"),
  T("to_word", "from", "PDF to Word", "Edit the text in Word", "pdf", "Convert", { opts: [{ key: "read", label: "Read text in scanned pages", type: "check", def: true }, lang(o => o.read)] }),
  T("to_slides", "from", "PDF to PowerPoint", "One slide for each page", "pdf", "Convert"), T("to_excel", "from", "PDF to Excel", "Tables into a spreadsheet", "pdf", "Convert"),
  T("to_jpg", "from", "PDF to JPG", "Pages or pictures inside", "pdf", "Convert", { opts: [{ key: "what", label: "Save", type: "choice", def: "pages", list: [["pages", "Each page as a picture"], ["inside", "Pictures inside the PDF"]] }, { key: "dpi", label: "Quality", type: "choice", def: "150", list: [["150", "Normal"], ["300", "High, for printing"]], when: o => o.what === "pages" }, { ...pages, when: o => o.what === "pages" }] }),
  T("to_md", "from", "PDF to Markdown", "Plain text with headings", "pdf", "Convert"),
  T("merge", "org", "Merge PDF", "Join files into one", "pdf", "Merge", { together: true, need: 2 }),
  T("split", "org", "Split PDF", "One file into several", "pdf", "Split", { opts: [{ key: "how", label: "Split", type: "choice", def: "each", list: [["each", "Every page on its own"], ["every", "After a number of pages"], ["ranges", "By page ranges"]] }, { key: "every", label: "Pages in each file", type: "number", def: 2, min: 1, max: 999, when: o => o.how === "every" }, { key: "pages", label: "Ranges", type: "text", def: "", hint: "One file for each range. Example: 1-3, 4-6", when: o => o.how === "ranges" }] }),
  T("remove", "org", "Remove pages", "Delete pages you don't need", "pdf", "Remove pages", { one: true, grid: "pick", help: "Tap the pages to remove." }),
  T("extract", "org", "Extract pages", "Keep only some pages", "pdf", "Extract", { one: true, grid: "pick", help: "Tap the pages to keep." }),
  T("organise", "org", "Organise PDF", "Change the order of pages", "pdf", "Save PDF", { one: true, grid: "order", help: "Tap a page, then move, turn or delete it." }),
  T("rotate", "org", "Rotate PDF", "Turn pages the right way", "pdf", "Rotate", { one: true, grid: "turn", help: "Tap a page to turn it." }),
  T("crop", "org", "Crop PDF", "Trim the edges", "pdf", "Crop", { one: true, editor: ["crop"], opts: [{ key: "all", label: "Crop every page the same way", type: "check", def: true }] }),
  T("compress", "org", "Compress PDF", "Make the file smaller", "pdf", "Compress", { opts: [{ key: "level", label: "Size", type: "choice", def: "normal", list: [["light", "Best quality"], ["normal", "Good for sharing"], ["strong", "Smallest file"]] }] }),
  T("repair", "org", "Repair PDF", "Recover a damaged file", "pdf", "Repair", { raw: true }),
  T("edit", "edit", "Edit PDF", "Add text, pictures and shapes", "pdf", "Save PDF", { one: true, editor: ["text", "highlight", "draw", "image", "box", "oval", "line", "cover"] }),
  T("sign", "edit", "Sign PDF", "Draw your signature", "pdf", "Save PDF", { one: true, editor: ["sign", "text", "date"] }),
  T("forms", "edit", "Fill a form", "Type into a PDF form", "pdf", "Save PDF", { one: true, form: true, editor: ["text", "tick", "sign"] }),
  T("watermark", "edit", "Watermark", "Text or a logo on each page", "pdf", "Add watermark", { opts: [{ key: "kind", label: "Use", type: "choice", def: "text", list: [["text", "Text"], ["image", "A picture"]] }, { key: "text", label: "Text", type: "text", def: "", hint: "Example: Draft", when: o => o.kind === "text" }, { key: "color", label: "Colour", type: "color", def: "#8A1F1F", when: o => o.kind === "text" }, { key: "image", label: "Picture", type: "file", def: null, when: o => o.kind === "image" }, { key: "place", label: "Position", type: "choice", def: "middle", list: [["middle", "Middle"], ["tile", "Repeated"], ["top", "Top right"], ["bottom", "Bottom right"]] }, { key: "angle", label: "Angle", type: "choice", def: "45", list: [["45", "Diagonal"], ["0", "Straight"]] }, { key: "strength", label: "Strength (%)", type: "number", def: 25, min: 5, max: 100 }, pages] }),
  T("numbers", "edit", "Page numbers", "Number every page", "pdf", "Add numbers", { opts: [{ key: "style", label: "Style", type: "choice", def: "1", list: [["1", "1"], ["p", "Page 1"], ["of", "Page 1 of 9"], ["-", "- 1 -"]] }, { key: "place", label: "Position", type: "select", def: "bottom middle", list: [["bottom middle", "Bottom middle"], ["bottom right", "Bottom right"], ["bottom left", "Bottom left"], ["top middle", "Top middle"], ["top right", "Top right"], ["top left", "Top left"]] }, { key: "start", label: "Start at", type: "number", def: 1, min: 0, max: 9999 }, { key: "size", label: "Text size", type: "number", def: 11, min: 6, max: 40 }, pages] }),
  T("protect", "safe", "Protect PDF", "Lock with a password", "pdf", "Protect", { opts: [{ key: "new", label: "New password", type: "password", def: "" }, { key: "again", label: "Type it again", type: "password", def: "" }] }),
  T("unlock", "safe", "Unlock PDF", "Remove a password you know", "pdf", "Unlock"),
  T("redact", "safe", "Redact PDF", "Black out private details", "pdf", "Save PDF", { one: true, editor: ["redact"], opts: [{ key: "find", label: "Also remove these words", type: "text", def: "", hint: "Separate with commas" }] }),
  T("ocr", "read", "Read scanned PDF", "Make scans searchable (OCR)", "pdf", "Read text", { opts: [lang(), { key: "all", label: "Read every page again", type: "check", def: false }] }),
  T("compare", "read", "Compare PDF", "See what changed", "pdf", "Compare", { together: true, need: 2, max: 2 }),
  T("translate", "read", "Translate PDF", "English, Hindi and Gujarati", "pdf", "Translate", { opts: [{ key: "to", label: "Translate into", type: "choice", def: "hi", list: [["hi", "Hindi"], ["gu", "Gujarati"], ["en", "English"]] }, { key: "read", label: "Read text in scanned pages", type: "check", def: true }, lang(o => o.read), pages] }),
  T("points", "read", "Summary", "Main points of a file", "pdf", "Make summary", { opts: [{ key: "count", label: "How many", type: "choice", def: "10", list: [["5", "5"], ["10", "10"], ["20", "20"]] }] }),
  T("workflow", "read", "Workflow", "Run several tools in one go", "pdf", "Run steps", { steps: ["ocr", "translate", "numbers", "watermark", "compress", "protect", "to_word", "to_slides", "to_excel", "to_jpg", "to_md"] }),
];
export const TOOL = Object.fromEntries(TOOLS.map(t => [t.id, t]));
export const KINDS = {
  pdf: { name: "PDF", ext: /\.pdf$/i, accept: ".pdf,application/pdf" }, image: { name: "photo", ext: /\.(jpe?g|png|webp|heic|heif|gif|bmp|avif)$/i, accept: "image/*" },
  docx: { name: "Word file", ext: /\.docx?$/i, accept: ".docx,.doc,application/vnd.openxmlformats-officedocument.wordprocessingml.document,application/msword" },
  pptx: { name: "PowerPoint file", ext: /\.pptx?$/i, accept: ".pptx,.ppt,application/vnd.openxmlformats-officedocument.presentationml.presentation,application/vnd.ms-powerpoint" },
  xlsx: { name: "Excel file", ext: /\.xlsx?$/i, accept: ".xlsx,.xls,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,application/vnd.ms-excel" },
  html: { name: "web page", ext: /\.(x?html?|mht|mhtml)$/i, accept: ".html,.htm,.mhtml,.mht,text/html,multipart/related,message/rfc822" },
};
export const kindOf = (name, type = "") => Object.keys(KINDS).find(k => KINDS[k].ext.test(name)) || (type.startsWith("image/") ? "image" : type === "application/pdf" ? "pdf" : null);
export const NEXT = ["compress", "merge", "sign", "protect", "numbers", "to_jpg"];
