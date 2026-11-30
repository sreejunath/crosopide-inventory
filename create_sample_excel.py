"""
Generate sample Excel template for Crosop Inventory
"""
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment

wb = openpyxl.Workbook()
ws = wb.active
ws.title = "Inventory Template"

headers = [
    "Item Code", "Item Name", "Category", "Unit Price", "Cost Price", "Stock Quantity", "Min Alert Stock", "Unit"
]
ws.append(headers)

header_font = Font(name="Segoe UI", size=11, bold=True, color="FFFFFF")
header_fill = PatternFill(start_color="0D3B66", end_color="0D3B66", fill_type="solid")

for col_idx in range(1, len(headers) + 1):
    c = ws.cell(row=1, column=col_idx)
    c.font = header_font
    c.fill = header_fill
    c.alignment = Alignment(horizontal="center", vertical="center")

sample_data = [
    ["PEN-BLU-01", "Reynolds 045 Fine Carbure Ball Pen", "Stationery", 10.0, 6.0, 200, 25, "Pcs"],
    ["PEN-BLK-01", "Reynolds 045 Fine Carbure Black", "Stationery", 10.0, 6.0, 150, 20, "Pcs"],
    ["NBK-LNG-01", "Classmate Long Notebook Ruled 160 pgs", "Notebooks", 70.0, 48.0, 90, 15, "Pcs"],
    ["NBK-UNR-01", "Classmate Long Notebook Unruled 160 pgs", "Notebooks", 70.0, 48.0, 60, 15, "Pcs"],
    ["PPR-A4-75", "JK Copier Paper A4 75GSM (500 Sheets)", "Paper", 320.0, 245.0, 45, 10, "Ream"],
    ["PPR-A4-80", "Century Copier Paper A4 80GSM", "Paper", 350.0, 275.0, 25, 5, "Ream"],
    ["CALC-SCI-01", "Casio FX-991CW ClassWiz Scientific Calculator", "Electronics", 1395.0, 1150.0, 15, 3, "Pcs"],
    ["DRW-SET-01", "Engineering Drawing Sheet Pack (20 sheets)", "Drawing", 120.0, 80.0, 30, 8, "Pack"],
    ["DRW-MDR-01", "Omega Mini Drafter with Cover", "Drawing", 420.0, 310.0, 10, 3, "Set"],
    ["LAB-REC-01", "Engineering Physics Practical Record Book", "Notebooks", 85.0, 58.0, 50, 12, "Pcs"],
    ["LAB-REC-02", "Data Structures Lab Manual & Record", "Notebooks", 95.0, 65.0, 40, 10, "Pcs"],
    ["STP-SML-01", "Kangaro Stapler No. 10 with Pins Box", "Stationery", 65.0, 42.0, 20, 5, "Set"],
    ["SCIS-MED-01", "Stainless Steel Craft Scissors 6 Inch", "Stationery", 45.0, 28.0, 15, 5, "Pcs"],
    ["GLU-STK-01", "Fevistik Super Glue Stick 15g", "Stationery", 25.0, 16.0, 40, 10, "Pcs"],
    ["HLT-SET-01", "Faber-Castell Textliner 4-Color Set", "Stationery", 110.0, 75.0, 25, 6, "Set"]
]

for row in sample_data:
    ws.append(row)

for col in ws.columns:
    max_len = max(len(str(cell.value or '')) for cell in col)
    col_letter = openpyxl.utils.get_column_letter(col[0].column)
    ws.column_dimensions[col_letter].width = max(max_len + 4, 14)

wb.save("sample_inventory_template.xlsx")
print("Sample inventory Excel generated: sample_inventory_template.xlsx")

