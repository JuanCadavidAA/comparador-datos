# =========================
# IMPORTS
# =========================

from fastapi.responses import FileResponse, StreamingResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi import FastAPI, UploadFile, File, Form, Request
from src.orchestrator import execute_request
from typing import Optional
import pandas as pd
import io
import traceback

# =========================
# CREAR APP
# =========================
app = FastAPI()

# Middleware para evitar cache en navegadores (siempre pide la versión fresca de JS/CSS/HTML)
@app.middleware("http")
async def no_cache_middleware(request: Request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response

app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/")
async def root():
    return FileResponse("static/index.html")

# =========================
# ENDPOINT PREVIEW
# =========================
@app.post("/process-preview")
async def process_preview(
    modo: str = Form("completo"),
    ciencuadras: Optional[UploadFile] = File(None),
    fincaraiz: Optional[UploadFile] = File(None),
    metro: Optional[UploadFile] = File(None),
    web: Optional[UploadFile] = File(None),
    palomma: UploadFile = File(...),
    bitrix: UploadFile = File(...),
    bitrix_contactos: Optional[UploadFile] = File(None)
):
    try:
        result, metrics = execute_request(
            modo, palomma, bitrix, bitrix_contactos, ciencuadras, fincaraiz, metro, web
        )

        preview = result.head(20)
        return {
            "success": True,
            "data": preview.to_dict(orient="records"),
            "metrics": metrics
        }

    except Exception as e:
        print(traceback.format_exc())
        return {
            "success": False,
            "error": str(e)
        }

# =========================
# ENDPOINT DESCARGA EXCEL
# =========================
@app.post("/process-excel")
async def process_excel(
    modo: str = Form("completo"),
    ciencuadras: Optional[UploadFile] = File(None),
    fincaraiz: Optional[UploadFile] = File(None),
    metro: Optional[UploadFile] = File(None),
    web: Optional[UploadFile] = File(None),
    palomma: UploadFile = File(...),
    bitrix: UploadFile = File(...),
    bitrix_contactos: Optional[UploadFile] = File(None)
):
    try:
        result, _ = execute_request(
            modo, palomma, bitrix, bitrix_contactos, ciencuadras, fincaraiz, metro, web
        )

        output = io.BytesIO()
        with pd.ExcelWriter(output, engine="openpyxl") as writer:
            result.to_excel(writer, index=False)
        output.seek(0)

        return StreamingResponse(
            output,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={
                "Content-Disposition": "attachment; filename=resultado.xlsx"
            }
        )

    except Exception as e:
        print(traceback.format_exc())
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": str(e)}
        )

# =========================
# ENDPOINT DESCARGA EXCEL FILTRADO
# =========================
@app.post("/process-excel-filtered")
async def process_excel_filtered(
    modo: str = Form("completo"),
    ciencuadras: Optional[UploadFile] = File(None),
    fincaraiz: Optional[UploadFile] = File(None),
    metro: Optional[UploadFile] = File(None),
    web: Optional[UploadFile] = File(None),
    palomma: UploadFile = File(...),
    bitrix: UploadFile = File(...),
    bitrix_contactos: Optional[UploadFile] = File(None)
):
    try:
        result, _ = execute_request(
            modo, palomma, bitrix, bitrix_contactos, ciencuadras, fincaraiz, metro, web
        )

        # Filtrar datos usando match de minúsculas e ignorando espacios vacíos
        # asumiendo que tiene la columna "estado" (completo) o "Estado Palomma" (pb)
        col_estado = "estado" if "estado" in result.columns else "Estado Palomma" if "Estado Palomma" in result.columns else None
        
        if col_estado:
            estados_deseados = ["pre-cita", "redirección humano", "redireccion humano", "inactivo"]
            result = result[result[col_estado].fillna("").str.lower().str.strip().isin(estados_deseados)]

        output = io.BytesIO()
        with pd.ExcelWriter(output, engine="openpyxl") as writer:
            result.to_excel(writer, index=False)
        output.seek(0)

        return StreamingResponse(
            output,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={
                "Content-Disposition": "attachment; filename=resultado_filtrado.xlsx"
            }
        )

    except Exception as e:
        print(traceback.format_exc())
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": str(e)}
        )
