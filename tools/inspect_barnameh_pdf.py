from pathlib import Path
import json
from pypdf import PdfReader
p=Path("Barnameh.pdf")
r=PdfReader(str(p), strict=True)
info={"file":str(p),"bytes":p.stat().st_size,"pages":[]}
for i,page in enumerate(r.pages):
    box=page.mediabox
    info["pages"].append({"index":i,"width_pt":float(box.width),"height_pt":float(box.height),"rotation":page.get("/Rotate",0),"text":page.extract_text() or ""})
Path("pdf-inspection.json").write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding="utf-8")
try:
    import fitz
    doc=fitz.open(p)
    for i in range(min(3,len(doc))):
        pix=doc[i].get_pixmap(matrix=fitz.Matrix(2,2),alpha=False)
        pix.save(f"Barnameh-page-{i+1}.png")
except Exception as exc:
    Path("render-error.txt").write_text(repr(exc),encoding="utf-8")
print(json.dumps(info,ensure_ascii=False,indent=2))
