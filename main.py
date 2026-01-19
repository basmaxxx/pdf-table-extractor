from fastapi import FastAPI, UploadFile, File, Header, HTTPException
import pdfplumber
import io
import re
from typing import Optional, Dict, Any

app = FastAPI()

API_KEY = "PERFILES-SECRET"


def ar_money_to_float(s: str):
    """
    Convierte montos estilo AR: '29.469,60' -> 29469.60
    Soporta con o sin '$', y con espacios.
    """
    if not s:
        return None
    t = str(s).strip()
    t = t.replace("$", "").replace(" ", "")
    t = t.replace(".", "").replace(",", ".")
    try:
        return float(t)
    except Exception:
        return None


def find_first(pattern: str, text: str, flags=0):
    m = re.search(pattern, text, flags)
    return m.group(1) if m else None


@app.post("/extract")
async def extract(
    file: UploadFile = File(...),
    x_api_key: Optional[str] = Header(default=None)
):
    # Seguridad simple
    if x_api_key != API_KEY:
        raise HTTPException(status_code=401, detail="Unauthorized")

    data = await file.read()
    pdf_bytes = io.BytesIO(data)

    # 1) Extraer texto de todas las páginas
    parts = []
    with pdfplumber.open(pdf_bytes) as pdf:
        for page in pdf.pages:
            txt = page.extract_text()
            if txt:
                parts.append(txt)

    full_text = "\n".join(parts)

    if not full_text.strip():
        return {"ok": False, "error": "No text found in PDF"}

    # 2) Extraer campos dirigidos (lo que vos llamás “cuadro”)
    # Fecha del comprobante (primera fecha completa que aparezca)
    fecha_comprobante = find_first(r"(\d{2}/\d{2}/\d{4})", full_text)

    # Fecha de pago (ej: 'FECHA DE PAGO 13/01')
    fecha_pago = find_first(r"FECHA DE PAGO\s+(\d{2}/\d{2})", full_text, flags=re.IGNORECASE)

    # Línea "Total del día  $ 29.469,60  $ 503,91  $ 28.965,69"
    # Captura: presentado, descuentos, neto
    total_match = re.search(
        r"Total del día\s+\$?\s*([\d\.,]+)\s+\$?\s*([\d\.,]+)\s+\$?\s*([\d\.,]+)",
        full_text,
        flags=re.IGNORECASE
    )

    if not total_match:
        return {
            "ok": False,
            "error": "No se encontró la línea 'Total del día' con 3 montos"
        }

    monto_presentado = ar_money_to_float(total_match.group(1))
    total_descuentos = ar_money_to_float(total_match.group(2))
    neto_percibido = ar_money_to_float(total_match.group(3))

    # Validación básica
    if monto_presentado is None or total_descuentos is None or neto_percibido is None:
        return {
            "ok": False,
            "error": "Se encontró 'Total del día' pero no se pudieron parsear los montos"
        }

    # Este PDF en tu ejemplo es débito (aparece 'Venta Tj.Débito').
    # Si en el futuro hay crédito, podemos detectarlo por texto.
    tipo = "debito"
    if re.search(r"cr[eé]dito", full_text, flags=re.IGNORECASE):
        tipo = "credito"

    # 3) Respuesta final: SOLO lo necesario para Sheets
    payload: Dict[str, Any] = {
        "ok": True,
        "fecha": fecha_comprobante,          # DD/MM/YYYY
        "tipo": tipo,                        # debito/credito
        "monto_presentado": monto_presentado,
        "total_descuentos": total_descuentos,
        "neto_percibido": neto_percibido,
        "fecha_pago": fecha_pago             # DD/MM (tal como figura)
    }

    return payload
