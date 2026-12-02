"""Exportaciones locales: CSV, PDF (ReportLab) y QR (qrcode + Pillow)."""
from __future__ import annotations

import csv
import io
from datetime import datetime

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def soles(centimos):
    if centimos in (None, ""):
        return "sin costo"
    return "S/ {:,.2f}".format(int(centimos) / 100.0)


def csv_bytes(filas, encabezados):
    buffer = io.StringIO()
    escritor = csv.DictWriter(buffer, fieldnames=encabezados, extrasaction="ignore")
    escritor.writeheader()
    for fila in filas:
        escritor.writerow(fila)
    return ("\ufeff" + buffer.getvalue()).encode("utf-8")


def csv_dashboard(metricas, optica_nombre):
    filas = []
    for fila in metricas.get("serie", []):
        filas.append({
            "optica": optica_nombre,
            "fecha": fila["fecha"],
            "recomendaciones": fila.get("recomendacion", 0),
            "pruebas": fila.get("prueba", 0),
            "ventas": fila.get("venta", 0),
        })
    return csv_bytes(
        filas,
        ["optica", "fecha", "recomendaciones", "pruebas", "ventas"],
    )


def pdf_sugerencias(optica_nombre, metricas, sugerencias, umbral):
    buffer = io.BytesIO()
    documento = SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
        topMargin=18 * mm, bottomMargin=18 * mm,
        title="Sugerencias de reposición - OptiVision IA",
    )
    estilos = getSampleStyleSheet()
    historia = [
        Paragraph("OptiVision IA · Sugerencias de reposición", estilos["Title"]),
        Paragraph(
            "Óptica: <b>{}</b> · Generado: {} · Umbral de baja rotación: {} días".format(
                optica_nombre, datetime.now().strftime("%Y-%m-%d %H:%M"), umbral
            ),
            estilos["Normal"],
        ),
        Spacer(1, 6 * mm),
        Paragraph("Resumen del periodo", estilos["Heading2"]),
    ]
    tarjetas = metricas.get("tarjetas", {})
    resumen = [
        ["Recomendaciones", "Pruebas", "Ventas", "Stock", "Capital inmovilizado"],
        [
            str(tarjetas.get("recomendaciones", 0)),
            str(tarjetas.get("pruebas", 0)),
            str(tarjetas.get("ventas", 0)),
            str(tarjetas.get("unidades_stock", 0)),
            soles(tarjetas.get("capital_inmovilizado", 0)),
        ],
    ]
    tabla_resumen = Table(resumen, hAlign="LEFT")
    tabla_resumen.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#66E1CE")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#101417")),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#A1AFB2")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("PADDING", (0, 0), (-1, -1), 4),
    ]))
    historia.append(tabla_resumen)
    historia.append(Spacer(1, 6 * mm))

    historia.append(Paragraph("Qué reponer", estilos["Heading2"]))
    reponer = sugerencias.get("reponer") or []
    if reponer:
        filas = [["Dimensión", "Valor", "Demanda", "Stock actual", "Regla"]]
        for item in reponer:
            filas.append([
                item.get("dimension", ""),
                str(item.get("valor", "")),
                str(item.get("demanda", "")),
                str(item.get("stock_actual", "—")),
                Paragraph(str(item.get("regla", "")), estilos["BodyText"]),
            ])
        tabla = Table(filas, colWidths=[24 * mm, 32 * mm, 18 * mm, 24 * mm, 62 * mm])
        tabla.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1D3537")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTSIZE", (0, 0), (-1, -1), 7.5),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#A1AFB2")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        historia.append(tabla)
    else:
        historia.append(Paragraph("Sin demanda registrada suficiente.", estilos["Normal"]))

    historia.append(Spacer(1, 6 * mm))
    historia.append(Paragraph("Qué evitar reponer", estilos["Heading2"]))
    evitar = sugerencias.get("evitar") or []
    if evitar:
        filas = [["Montura", "Forma", "Días sin venta", "Stock"]]
        for item in evitar:
            filas.append([
                "{} {}".format(item.get("marca", ""), item.get("modelo", "")),
                str(item.get("forma", "")),
                str(item.get("dias", "")),
                str(item.get("stock", "")),
            ])
        tabla = Table(filas, colWidths=[62 * mm, 30 * mm, 36 * mm, 24 * mm])
        tabla.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1D3537")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#A1AFB2")),
        ]))
        historia.append(tabla)
    else:
        historia.append(Paragraph("Sin monturas marcadas con el umbral actual.", estilos["Normal"]))

    historia.append(Spacer(1, 8 * mm))
    historia.append(Paragraph(
        "Documento generado desde datos ficticios de la demo local. Las reglas de "
        "reposición son heurísticas explicadas y no una recomendación comercial validada.",
        estilos["Italic"],
    ))
    documento.build(historia)
    return buffer.getvalue()


def qr_png(texto):
    import qrcode

    imagen = qrcode.make(texto, box_size=8, border=2)
    buffer = io.BytesIO()
    imagen.save(buffer, format="PNG")
    return buffer.getvalue()
