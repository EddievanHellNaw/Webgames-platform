"""Small CSV helpers shared by the teacher-facing game reports."""

import csv

from django.http import HttpResponse


def csv_safe(value):
    """Keep student-controlled text from being interpreted as a spreadsheet formula."""
    string = str(value) if value is not None else ""
    if string.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + string
    return string


def report_csv(game, join_code, headings):
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{game}_{join_code}.csv"'
    response.write("\ufeff")  # Excel-compatible UTF-8 BOM.
    writer = csv.writer(response)
    writer.writerow([csv_safe(heading) for heading in headings])
    return response, writer


def write_report_row(writer, values):
    writer.writerow([csv_safe(value) for value in values])
