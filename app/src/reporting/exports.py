"""
reporting/exports.py — Exports PDF / Excel des rapports, sans dépendance Streamlit.

Partagé entre le dashboard (dashboard_bi/utils/exports.py, qui y ajoute la date de dernière
mise à jour lue en session) et la génération planifiée (reporting/generate.py).
"""
import io
import pandas as pd
from fpdf import FPDF
from openpyxl.styles import Font
import datetime


def _format_numeric_cols(df: pd.DataFrame) -> pd.DataFrame:
    """Round and format all numeric columns to 2 decimal places for export."""
    df = df.copy()
    for col in df.columns:
        if pd.api.types.is_float_dtype(df[col]) or pd.api.types.is_integer_dtype(df[col]):
            # Keep numeric but rounded to 2 decimals
            df[col] = df[col].apply(lambda x: round(float(x), 2) if pd.notnull(x) else x)
    return df


def _write_sheet(writer, df: pd.DataFrame, sheet_name: str) -> None:
    """Écrit une feuille en gardant de vrais nombres, format '#,##0.00' : Excel affiche
    les séparateurs des réglages régionaux du poste (Excel FR → '2 919 412,09')."""
    df_export = _format_numeric_cols(df)
    df_export.to_excel(writer, index=False, sheet_name=sheet_name)
    ws = writer.sheets[sheet_name]
    for col_idx, col_name in enumerate(df_export.columns, start=1):
        if pd.api.types.is_float_dtype(df_export[col_name]) or pd.api.types.is_integer_dtype(df_export[col_name]):
            for row_idx in range(2, len(df_export) + 2):
                ws.cell(row=row_idx, column=col_idx).number_format = '#,##0.00'
    if _est_total(df_export, len(df_export) - 1):
        for cell in ws[len(df_export) + 1]:
            cell.font = Font(bold=True)


def export_df_to_excel(df: pd.DataFrame) -> bytes:
    """Export a DataFrame to Excel with numeric columns formatted to 2 decimal places."""
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        _write_sheet(writer, df, 'Report')
    return output.getvalue()


def export_sections_to_excel(sections: list) -> bytes:
    """Excel multi-feuilles : une feuille par (libellé, DataFrame) non vide."""
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        for label, df in sections:
            if df is not None and not df.empty:
                _write_sheet(writer, df, label[:31])
    return output.getvalue()


def _est_total(df: pd.DataFrame, position: int) -> bool:
    """Dernière ligne « Total » ajoutée par reporting/rapports.py (Rapport._sections_avec_total) : mise en gras."""
    return position == len(df) - 1 and position >= 0 and df.iloc[position, 0] == "Total"


def _safe_pdf_text(value) -> str:
    """Convertit une valeur en texte PDF propre et sans caractères parasites."""
    text = "" if value is None else str(value)
    return text.replace("?", "").replace("\n", " ").strip()


_PLAIN_INT_COLS = frozenset({"Nb Factures", "Code", "Code Collab."})


def format_nombre_fr(value: float) -> str:
    """1234567.891 → '1 234 567,89' (espace pour les milliers, virgule décimale)."""
    return f"{value:,.2f}".replace(",", " ").replace(".", ",")


def _format_cell(item, col_name: str = None, plain_int_cols: frozenset = frozenset()) -> str:
    """Formate une valeur de cellule PDF : floats et ints au format FR à 2 décimales, sauf
    les colonnes de `plain_int_cols` où un int reste affiché tel quel. Valeur absente → cellule vide."""
    if item is None or (isinstance(item, float) and pd.isna(item)):
        return ""
    if isinstance(item, float):
        return format_nombre_fr(item)
    if isinstance(item, int) and col_name not in plain_int_cols:
        return format_nombre_fr(item)
    return str(item)


def _compute_col_widths(df: pd.DataFrame, page_width: float, plain_int_cols: frozenset = frozenset()) -> list:
    """Calcule des largeurs de colonnes PDF proportionnelles au contenu max
    (avec un minimum de 10mm), normalisées pour occuper exactement `page_width`."""
    col_names = df.columns.tolist()
    col_max_lens = []
    for col in col_names:
        max_len = len(str(col))
        for item in df[col]:
            max_len = max(max_len, len(_format_cell(item, col, plain_int_cols)))
        col_max_lens.append(max_len)

    total_len = sum(col_max_lens) or 1
    col_widths = [max((w / total_len) * page_width, 10.0) for w in col_max_lens]
    current_total = sum(col_widths)
    return [(w / current_total) * page_width for w in col_widths]


def export_df_to_pdf(df: pd.DataFrame, title: str, subtitle: str = "", recap_rows: int = 0, derniere_maj: str = "") -> bytes:
    """Export a DataFrame to a simple PDF table with numeric values at 2 decimal places.

    `recap_rows` : nombre de lignes finales de récapitulatif. Sur ces lignes, les cellules
    qui précèdent la première valeur renseignée sont tracées sans bordure.
    `derniere_maj` : ligne 'Derniere mise a jour: ...' affichée sous la date de génération (vide → omise).
    """
    pdf = FPDF(orientation='L', unit='mm', format='A4')
    pdf.add_page()

    clean_title = _safe_pdf_text(title) or "Rapport"
    clean_subtitle = _safe_pdf_text(subtitle)

    pdf.set_font("Arial", style='B', size=16)
    pdf.cell(0, 10, txt=clean_title.encode('latin-1', 'replace').decode('latin-1'), ln=True, align='C')
    pdf.ln(2)

    if clean_subtitle:
        pdf.set_font("Arial", style='I', size=11)
        pdf.cell(0, 8, txt=clean_subtitle.encode('latin-1', 'replace').decode('latin-1'), ln=True, align='C')
        pdf.ln(2)

    pdf.set_font("Arial", size=9)
    pdf.cell(0, 8, txt=f"Genere le: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", ln=True, align='L')
    if derniere_maj:
        pdf.cell(0, 8, txt=derniere_maj, ln=True, align='L')
    pdf.ln(4)

    if not df.empty:
        col_names = df.columns.tolist()
        page_width = pdf.w - 2 * pdf.l_margin
        col_widths = _compute_col_widths(df, page_width, _PLAIN_INT_COLS)

        pdf.set_fill_color(41, 128, 185)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font("Arial", style='B', size=8)
        for col, width in zip(col_names, col_widths):
            header_text = str(col).encode('latin-1', 'replace').decode('latin-1')[:40]
            pdf.cell(width, 8, header_text, border=1, align='C', fill=True)
        pdf.ln()
        pdf.set_text_color(0, 0, 0)

        pdf.set_font("Arial", size=7)
        premiere_ligne_recap = len(df) - recap_rows
        for position, (_, row) in enumerate(df.iterrows()):
            pdf.set_font("Arial", style='B' if _est_total(df, position) else '', size=7)
            sans_bordure_jusqua = 0
            if position >= premiere_ligne_recap:
                sans_bordure_jusqua = next(
                    (i for i, val in enumerate(row) if str(val).strip()), len(row)
                )
            for index, (col_name, width, item) in enumerate(zip(col_names, col_widths, row)):
                formatted = _format_cell(item, col_name, _PLAIN_INT_COLS)
                cell_text = formatted.encode('latin-1', 'replace').decode('latin-1')[:50]
                pdf.cell(width, 7, cell_text, border=0 if index < sans_bordure_jusqua else 1, align='C')
            pdf.ln()

    pdf_string = pdf.output(dest='S').encode('latin-1', 'replace')
    return pdf_string


def export_visite_to_pdf(sections: list, title: str, subtitle: str = "", derniere_maj: str = "") -> bytes:
    """
    Export multi-section rapport to PDF — one table per section with title separator.
    sections: list of (section_title, DataFrame)
    `derniere_maj` : ligne 'Derniere mise a jour: ...' affichée sous la date de génération (vide → omise).
    """
    pdf = FPDF(orientation='L', unit='mm', format='A4')
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    # Main title
    pdf.set_font("Arial", style='B', size=16)
    pdf.cell(0, 10, txt=_safe_pdf_text(title).encode('latin-1', 'replace').decode('latin-1'), ln=True, align='C')
    pdf.ln(2)

    if subtitle:
        pdf.set_font("Arial", style='I', size=11)
        pdf.cell(0, 8, txt=_safe_pdf_text(subtitle).encode('latin-1', 'replace').decode('latin-1'), ln=True, align='C')
        pdf.ln(2)

    pdf.set_font("Arial", size=9)
    pdf.cell(0, 8, txt=f"Genere le: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", ln=True, align='L')
    if derniere_maj:
        pdf.cell(0, 8, txt=derniere_maj, ln=True, align='L')
    pdf.ln(4)

    page_width = pdf.w - 2 * pdf.l_margin

    for section_title, df in sections:
        # Check if we need a new page (at least 40mm needed for title + header + 1 row)
        if pdf.get_y() > pdf.h - 50:
            pdf.add_page()

        # Section title with colored background
        pdf.set_fill_color(41, 128, 185)  # blue
        pdf.set_text_color(255, 255, 255)
        pdf.set_font("Arial", style='B', size=11)
        pdf.cell(page_width, 9, txt=_safe_pdf_text(section_title).encode('latin-1', 'replace').decode('latin-1'), border=0, ln=True, align='L', fill=True)
        pdf.set_text_color(0, 0, 0)
        pdf.ln(2)

        if df is None or df.empty:
            pdf.set_font("Arial", style='I', size=9)
            pdf.cell(page_width, 8, txt="Aucune donnee.", ln=True, align='L')
            pdf.ln(6)
            continue

        col_names = df.columns.tolist()
        col_widths = _compute_col_widths(df, page_width)

        # Header row
        pdf.set_font("Arial", style='B', size=8)
        pdf.set_fill_color(220, 220, 220)
        for col, width in zip(col_names, col_widths):
            pdf.cell(width, 8, _safe_pdf_text(str(col))[:40].encode('latin-1', 'replace').decode('latin-1'), border=1, align='C', fill=True)
        pdf.ln()

        # Data rows
        pdf.set_font("Arial", size=7)
        for position, (_, row) in enumerate(df.iterrows()):
            # Page break check per row
            if pdf.get_y() > pdf.h - 20:
                pdf.add_page()
                # Re-print header on new page
                pdf.set_font("Arial", style='B', size=8)
                pdf.set_fill_color(220, 220, 220)
                for col, width in zip(col_names, col_widths):
                    pdf.cell(width, 8, _safe_pdf_text(str(col))[:40].encode('latin-1', 'replace').decode('latin-1'), border=1, align='C', fill=True)
                pdf.ln()
                pdf.set_font("Arial", size=7)

            pdf.set_font("Arial", style='B' if _est_total(df, position) else '', size=7)
            for col_name, width, item in zip(col_names, col_widths, row):
                formatted = _format_cell(item, col_name)
                pdf.cell(width, 7, _safe_pdf_text(formatted)[:50].encode('latin-1', 'replace').decode('latin-1'), border=1, align='C')
            pdf.ln()

        pdf.ln(6)

    return pdf.output(dest='S').encode('latin-1', 'replace')
