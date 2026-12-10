"""Write clean tables to .xlsx.  usage: python write_xlsx.py <tables.json> <out.xlsx>

tables.json:
{
  "source_file": "A101-page4-schedules.png",
  "tables": [
    {"name": "Fixture Schedule",                    # sheet tab (max 31 chars)
     "title": "Fixture Schedule - Retail Space 108", # as printed
     "source": "Sheet A101, PDF page 4",            # goes in the Source column of every row
     "headers": ["Type Mark", "Family and Type", "Category", "Count", "Comments"],
     "rows": [["FX-00", "Checkout - Cash Wrap: 144\" x 96\"", "Specialty Equipment", "1", ""]],
     "number_columns": ["Count"],                   # whole column becomes numbers
     "unit_columns": {"Area": "SF"},                # "915 SF" -> 915, header "Area (SF)"
     "totals_on_source": {"Count": "60"},           # printed totals, checked here, not written as a row
     "notes": ["anything worth saying"]}
  ]
}
Rules kept here: empty stays empty, "?" stays "?" (and is highlighted), text that is not a
clean number stays text. One row per item. Header bold and frozen. A Notes sheet lists checks.
"""
import json, re, sys
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

HEAD_FILL = PatternFill("solid", fgColor="F2F2F2")
Q_FILL = PatternFill("solid", fgColor="FFF2CC")
BOTTOM = Border(bottom=Side(style="medium", color="404040"))
NUM_RE = re.compile(r"^[-+]?\d{1,3}(,\d{3})+(\.\d+)?$|^[-+]?\d+(\.\d+)?$")


def to_number(v, unit=None):
    s = str(v).strip()
    if unit and s.upper().endswith(unit.upper()):
        s = s[: -len(unit)].strip()
    if NUM_RE.match(s):
        s = s.replace(",", "")
        f = float(s)
        return int(f) if f.is_integer() and "." not in s else f
    return None


def safe_name(n, used):
    n = re.sub(r"[\[\]\*\?/\\:]", "-", n)[:31] or "Table"
    base, k = n, 2
    while n.lower() in used:
        n = f"{base[:28]} {k}"; k += 1
    used.add(n.lower())
    return n


def main(src, out):
    D = json.load(open(src, encoding="utf-8"))
    wb = Workbook()
    wb.remove(wb.active)
    used, report = set(), []
    for t in D["tables"]:
        ws = wb.create_sheet(safe_name(t.get("name") or t.get("title") or "Table", used))
        heads = list(t["headers"])
        numc = set(t.get("number_columns", []))
        units = t.get("unit_columns", {})
        shown = [f"{h} ({units[h]})" if h in units else h for h in heads] + ["Source"]
        ws.append(shown)
        for c in range(1, len(shown) + 1):
            cell = ws.cell(row=1, column=c)
            cell.font = Font(bold=True)
            cell.fill = HEAD_FILL
            cell.border = BOTTOM
            cell.alignment = Alignment(vertical="center", wrap_text=False)
        sums = {h: 0 for h in heads if h in numc or h in units}
        not_num, qs = [], []
        for r_i, row in enumerate(t["rows"], start=2):
            row = list(row) + [""] * (len(heads) - len(row))
            vals = []
            for c_i, (h, v) in enumerate(zip(heads, row)):
                v = "" if v is None else v
                if isinstance(v, str):
                    v = v.strip()
                if v == "":
                    vals.append(None); continue
                if v == "?":
                    vals.append("?"); qs.append(f"{get_column_letter(c_i + 1)}{r_i}"); continue
                if h in numc or h in units:
                    n = to_number(v, units.get(h))
                    if n is not None:
                        vals.append(n); sums[h] += n; continue
                    not_num.append(f"{get_column_letter(c_i + 1)}{r_i}={v!r}")
                vals.append(v)
            vals.append(t.get("source", ""))
            ws.append(vals)
            for c_i, v in enumerate(vals, start=1):
                if v == "?":
                    ws.cell(row=r_i, column=c_i).fill = Q_FILL
        # widths, freeze, filter
        for c in range(1, len(shown) + 1):
            col = get_column_letter(c)
            longest = max(len(str(ws.cell(row=r, column=c).value or "")) for r in range(1, ws.max_row + 1))
            ws.column_dimensions[col].width = min(60, max(8, longest + 2))
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        # checks
        checks = []
        for h, printed in (t.get("totals_on_source") or {}).items():
            p = to_number(printed, units.get(h))
            got = sums.get(h)
            if p is None or got is None:
                checks.append(f"{h}: printed total {printed!r}, could not compare")
            else:
                checks.append(f"{h}: printed total {printed} vs sum of rows {got:g} -> {'OK' if abs(p - got) < 1e-6 else 'DIFFERENT'}")
        report.append((ws.title, t, len(t["rows"]), checks, not_num, qs))
        print(f"sheet '{ws.title}': {len(t['rows'])} rows x {len(shown)} columns" +
              (f"; checks: {'; '.join(checks)}" if checks else "") +
              (f"; '?' cells: {', '.join(qs)}" if qs else "") +
              (f"; kept as text in number columns: {', '.join(not_num)}" if not_num else ""))
    ns = wb.create_sheet("Notes")
    ns.append(["Source file", D.get("source_file", "")])
    ns.cell(row=1, column=1).font = Font(bold=True)
    for name, t, n, checks, not_num, qs in report:
        ns.append([])
        ns.append([name, t.get("title", "")]); ns.cell(row=ns.max_row, column=1).font = Font(bold=True)
        ns.append(["Source", t.get("source", "")])
        ns.append(["Rows", n])
        for c in checks:
            ns.append(["Check", c])
        ns.append(["Cells marked ?", ", ".join(qs) if qs else "none"])
        if not_num:
            ns.append(["Kept as text", ", ".join(not_num)])
        for note in t.get("notes", []):
            ns.append(["Note", note])
    ns.column_dimensions["A"].width = 18
    ns.column_dimensions["B"].width = 90
    wb.save(out)
    print(f"saved {out}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
