from fastapi import FastAPI, File, UploadFile, HTTPException, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
import pypdf
from pypdf import PdfWriter, PdfReader
import io
import os

app = FastAPI(title="PDF Tools API")

# ── CORS — WordPress domain allow karein ──
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Production mein apna domain daalein
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def root():
    return {"status": "PDF Tools API running", "version": "1.0"}

# ── 1. MERGE PDFs ──
@app.post("/merge")
async def merge_pdfs(files: list[UploadFile] = File(...)):
    if len(files) < 2:
        raise HTTPException(400, "At least 2 PDF files required")
    writer = PdfWriter()
    for f in files:
        content = await f.read()
        reader = PdfReader(io.BytesIO(content))
        for page in reader.pages:
            writer.add_page(page)
    buf = io.BytesIO()
    writer.write(buf)
    buf.seek(0)
    return Response(
        content=buf.getvalue(),
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=merged.pdf"}
    )

# ── 2. SPLIT PDF ──
@app.post("/split")
async def split_pdf(
    file: UploadFile = File(...),
    pages: str = Form(...)  # e.g. "1,3,5" ya "1-3"
):
    content = await file.read()
    reader = PdfReader(io.BytesIO(content))
    total = len(reader.pages)
    
    # Parse page numbers
    page_nums = set()
    for part in pages.split(","):
        part = part.strip()
        if "-" in part:
            a, b = part.split("-")
            page_nums.update(range(int(a)-1, min(int(b), total)))
        else:
            n = int(part) - 1
            if 0 <= n < total:
                page_nums.add(n)
    
    writer = PdfWriter()
    for i in sorted(page_nums):
        writer.add_page(reader.pages[i])
    
    buf = io.BytesIO()
    writer.write(buf)
    buf.seek(0)
    return Response(
        content=buf.getvalue(),
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=split.pdf"}
    )

# ── 3. DELETE PAGES ──
@app.post("/delete-pages")
async def delete_pages(
    file: UploadFile = File(...),
    pages: str = Form(...)  # e.g. "2,4" — pages to DELETE
):
    content = await file.read()
    reader = PdfReader(io.BytesIO(content))
    total = len(reader.pages)
    
    to_delete = set()
    for p in pages.split(","):
        p = p.strip()
        if p.isdigit():
            to_delete.add(int(p) - 1)
    
    writer = PdfWriter()
    for i, page in enumerate(reader.pages):
        if i not in to_delete:
            writer.add_page(page)
    
    buf = io.BytesIO()
    writer.write(buf)
    buf.seek(0)
    return Response(
        content=buf.getvalue(),
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=pages_deleted.pdf"}
    )

# ── 4. ROTATE PAGES ──
@app.post("/rotate")
async def rotate_pdf(
    file: UploadFile = File(...),
    degrees: int = Form(90)  # 90, 180, 270
):
    if degrees not in [90, 180, 270]:
        raise HTTPException(400, "Degrees must be 90, 180, or 270")
    content = await file.read()
    reader = PdfReader(io.BytesIO(content))
    writer = PdfWriter()
    for page in reader.pages:
        page.rotate(degrees)
        writer.add_page(page)
    buf = io.BytesIO()
    writer.write(buf)
    buf.seek(0)
    return Response(
        content=buf.getvalue(),
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=rotated.pdf"}
    )

# ── 5. COMPRESS PDF ──
@app.post("/compress")
async def compress_pdf(file: UploadFile = File(...)):
    content = await file.read()
    reader = PdfReader(io.BytesIO(content))
    writer = PdfWriter()
    for page in reader.pages:
        page.compress_content_streams()
        writer.add_page(page)
    writer.compress_identical_objects(remove_identicals=True, remove_orphans=True)
    buf = io.BytesIO()
    writer.write(buf)
    buf.seek(0)
    return Response(
        content=buf.getvalue(),
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=compressed.pdf"}
    )

# ── 6. PDF INFO ──
@app.post("/info")
async def pdf_info(file: UploadFile = File(...)):
    content = await file.read()
    reader = PdfReader(io.BytesIO(content))
    meta = reader.metadata or {}
    return {
        "pages": len(reader.pages),
        "title": meta.get("/Title", ""),
        "author": meta.get("/Author", ""),
        "size_kb": round(len(content) / 1024, 1),
        "encrypted": reader.is_encrypted,
    }

# ── 7. PROTECT PDF (add password) ──
@app.post("/protect")
async def protect_pdf(
    file: UploadFile = File(...),
    password: str = Form(...)
):
    content = await file.read()
    reader = PdfReader(io.BytesIO(content))
    writer = PdfWriter()
    for page in reader.pages:
        writer.add_page(page)
    writer.encrypt(password)
    buf = io.BytesIO()
    writer.write(buf)
    buf.seek(0)
    return Response(
        content=buf.getvalue(),
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=protected.pdf"}
    )

# ── 8. WATERMARK ──
@app.post("/watermark")
async def watermark_pdf(
    file: UploadFile = File(...),
    watermark_text: str = Form("CONFIDENTIAL")
):
    from reportlab.pdfgen import canvas as rl_canvas
    from reportlab.lib.pagesizes import A4
    
    content = await file.read()
    reader = PdfReader(io.BytesIO(content))
    
    # Create watermark page
    wm_buf = io.BytesIO()
    c = rl_canvas.Canvas(wm_buf, pagesize=A4)
    c.setFont("Helvetica-Bold", 48)
    c.setFillColorRGB(0.7, 0.7, 0.7, alpha=0.35)
    c.saveState()
    c.translate(300, 400)
    c.rotate(45)
    c.drawCentredString(0, 0, watermark_text)
    c.restoreState()
    c.save()
    wm_buf.seek(0)
    wm_reader = PdfReader(wm_buf)
    wm_page = wm_reader.pages[0]
    
    writer = PdfWriter()
    for page in reader.pages:
        page.merge_page(wm_page)
        writer.add_page(page)
    
    buf = io.BytesIO()
    writer.write(buf)
    buf.seek(0)
    return Response(
        content=buf.getvalue(),
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=watermarked.pdf"}
    )
