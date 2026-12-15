import csv
import io


def export_csv(records, columns):
    destination = io.StringIO(newline="")
    writer = csv.DictWriter(destination, fieldnames=columns)
    if records:
        writer.writeheader()
        writer.writerows(records)
    return destination.getvalue()
