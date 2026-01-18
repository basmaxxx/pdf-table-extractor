from fastapi import FastAPI, UploadFile, File, Header, HTTPException
import pdfplumber
import io
from typing import Optional

app = FastAPI()

API_KEY = "CAMBIAME_POR_UNA_KEY_LARGA"

def score_table(table):
    # table: list[list[str|None]]
    if not table:
        return 0
    rows = len(table)
    cols = max((len(r) for r in table), default=0)
    # preferimos tablas con mas celdas "con texto"
    filled = 0
    for r in table:
        for c in r:
            if c and str(c).strip():
                filled += 1
    return rows * cols * 10 + filled

def clean_cell(x):
    if x is None:
        return ""
    return " ".join(str(x).split())

@app.post("/extract")
async def extract_table(
    file: UploadFile = File(...),
    x_api_key: Optional[str] = Header(default=None)
):
    # Seguridad simple
    if x_api_key != API_KEY:
        raise HTTPException(status_code=401, detail="Unauthorized")

    data = await file.read()
    pdf_bytes = io.BytesIO(data)

    best = None
    best_score = -1

    with pdfplumber.open(pdf_bytes) as pdf:
        for page in pdf.pages:
            # extract_table() intenta detectar una tabla
            table = page.extract_table()
            if table:
                s = score_table(table)
                if s > best_score:
                    best_score = s
                    best = table

    if not best:
        return {"ok": False, "error": "No table found"}

    # Limpieza basica
    cleaned = [[clean_cell(c) for c in row] for row in best]

    return {"ok": True, "rows": cleaned}
