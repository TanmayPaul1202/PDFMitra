# PDFMitra

**Your friend for every PDF job.** PDFMitra is a set of PDF tools for students that works without internet, on Windows laptops and Android phones. Your files stay on your device.

![Short films of the tools at work: merge, PDF to Word, compress, sign, protect, read scanned pages](docs/tools.gif)

## Download

The website is https://tanmaypaul1202.github.io/PDFMitra/ (source in `website/`, built with `node website/build.mjs`).

Get the newest version from the [Releases page](../../releases/latest).

| Device | File | How to install |
| --- | --- | --- |
| Windows laptop | `PDFMitra-Setup.exe` | Open it and follow the steps. Windows may warn about an unknown publisher, because the app is not signed with a paid certificate. |
| Android 8 or newer | `PDFMitra-Android.apk` | Open it on the phone and allow installing from that app when Android asks. |

## What it can do

| Group | Tools |
| --- | --- |
| Convert to PDF | Photos, scans, Word, PowerPoint, Excel, web pages |
| Convert from PDF | Word, PowerPoint, Excel, JPG, Markdown, PDF/A |
| Organise pages | Merge, split, remove, extract, organise, rotate, crop, compress, repair |
| Edit | Edit, sign, forms, watermark, page numbers |
| Security | Protect with a password, unlock, redact |
| Read and study | Read scanned pages (English, Hindi, Gujarati), translate (English, Hindi, Gujarati), compare, summary, workflow |

The laptop app has 34 tools and the phone app has 33. Every tool shows a small moving picture of what it is doing, with live progress.

![The laptop app's home screen](docs/laptop.png)

<details>
<summary>More pictures</summary>

![Working and finished screens on the laptop and the phone](docs/animations.png)

</details>

## Good to know

- On the laptop, Word, PowerPoint and Excel to PDF need Microsoft Office or [LibreOffice](https://www.libreoffice.org/download/). Web page to PDF needs Microsoft Edge or Chrome.
- Translation runs on your device, with the same engine and models as Firefox. Check names, numbers and important sentences.
- On the laptop, Scan to PDF can use your phone's camera over the same Wi-Fi or a hotspot.
- The laptop's Summary tool picks the main sentences. If [Ollama](https://ollama.com/) is installed, it can also write the summary with an AI model that runs on the laptop.
- Turning a web address into a PDF is the one thing that needs internet.
- PDF/A, old `.doc`, `.xls` and `.ppt` files, web addresses and making new form fields are only in the laptop app.
- The phone app doesn't ask for permission to use the internet.

## Build it yourself

First download the translation models, about 60 MB: `python get-models.py`

### Laptop (`laptop/`)

Needs Python 3.12.

```sh
cd laptop
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

Two folders are too large for this repository, so add them yourself:

- `laptop/tessdata/`: `eng`, `hin` and `guj` `.traineddata` from [tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast), and `pdf.ttf` from [Tesseract](https://github.com/tesseract-ocr/tesseract/tree/main/tessdata)
- `laptop/gs/`: `gswin64c.exe` and `gsdll64.dll` from [Ghostscript](https://ghostscript.com/), used for PDF/A

To make the installer, run `pip install pyinstaller`, then `pyinstaller PDFMitra.spec`, then `makensis installer.nsi` ([NSIS](https://nsis.sourceforge.io/)). To run the tests, run `pip install pytest`, then `python -m pytest`.

### Phone (`phone/`)

Needs Node.js, JDK 17, Gradle and the Android SDK.

```sh
cd phone
npm install
npm test
npx vite build
cd android
gradle assembleRelease
```

To sign your build, put your own key in `phone/android/` and write a `keystore.properties` file there with `storeFile`, `storePassword`, `keyAlias` and `keyPassword`. Never commit either of them.

### Moving pictures

Both apps play the same drawings, from `phone/src/scenes.js`. After a change, update the laptop's copy:

```sh
cd phone
node test/frames.mjs ../laptop/art/scenes.json.gz
```

## Built with

[MuPDF and PyMuPDF](https://mupdf.com/), [Tesseract](https://github.com/tesseract-ocr/tesseract), [Tesseract.js](https://github.com/naptha/tesseract.js), [Qt for Python](https://doc.qt.io/qtforpython-6/), [pikepdf](https://github.com/pikepdf/pikepdf), [pdf2docx](https://github.com/ArtifexSoftware/pdf2docx), [Ghostscript](https://ghostscript.com/), [Bergamot](https://browser.mt/) with [Mozilla's translation models](https://github.com/mozilla/translations), [PyMiniRacer](https://github.com/bpcreech/PyMiniRacer), [mammoth](https://github.com/mwilliamson/mammoth.js) and [PptxGenJS](https://github.com/gitbrent/PptxGenJS). The fonts are Baloo 2 and Mukta, under the SIL Open Font License.

## Licence

[GNU AGPL v3](LICENSE) or later. MuPDF and Ghostscript, which PDFMitra is built on, use this licence, so anyone who shares a changed version must share its source code too.

PDFMitra is an independent project and is not connected to iLovePDF.
