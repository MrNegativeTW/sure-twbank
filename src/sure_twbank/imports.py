import csv
import io


def import_payload(entries, account_id):
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["date", "amount", "name", "currency", "notes"])
    for row in entries:
        writer.writerow([row["booked"] or row["date"], row["amount"], row["name"],
                         row["currency"], row["notes"]])
    return {
        "raw_file_content": output.getvalue(), "account_id": account_id, "type": "TransactionImport",
        "date_col_label": "date", "amount_col_label": "amount", "name_col_label": "name",
        "currency_col_label": "currency", "notes_col_label": "notes", "date_format": "%Y-%m-%d",
        "number_format": "1,234.56", "amount_type_strategy": "signed_amount",
        "signage_convention": "inflows_positive", "col_sep": ",",
    }
