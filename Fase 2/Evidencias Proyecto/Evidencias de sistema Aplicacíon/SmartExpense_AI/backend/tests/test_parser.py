from datetime import date

from app.services.boleta_parser import parse_boleta, parse_money, rut_dv
from app.services.charfix import fix_numeric_token


def line(text, inferred=False):
    return {"text": text, "inferred": inferred}


def test_money_chilean_formats():
    assert parse_money("1.990") == 1990
    assert parse_money("$2.756") == 2756
    assert parse_money("3.280,50") == 3280.50
    assert parse_money("524") == 524
    assert parse_money("1,50") == 1.50


def test_rut_checksum_repairs_damaged_digit():
    assert rut_dv("12345678") == "5"
    parsed = parse_boleta([line("RUT: 12.345.678-9")])
    assert parsed["rut"] == "12.345.678-5"
    assert "rut" in parsed["inferred_fields"]


def test_full_boleta_lines():
    body = "76123445"
    dv = rut_dv(body)
    parsed = parse_boleta(
        [
            line("BOLETA ELECTRONICA"),
            line("COMERCIAL ANDES SPA"),
            line("Av. Providencia 1234, Santiago"),
            line("Giro: minimarket"),
            line(f"RUT: 76.123.445-{dv} FOLIO 004582"),
            line("FECHA: 03/10/2026 HORA 14:22"),
            line("Cafe molido 250g 4.990"),
            line("Azucar 1kg 1.290"),
            line("Pan integral 1.890", inferred=True),
            line("Leche entera 1L 1.150"),
            line("NETO 7.832"),
            line("IVA 19% 1.488"),
            line("TOTAL 9.320"),
            line("Gracias por su compra"),
        ]
    )
    assert parsed["merchant"] == "COMERCIAL ANDES SPA"
    assert parsed["rut"] == f"76.123.445-{dv}"
    assert parsed["folio"] == "004582"
    assert parsed["issued_on"] == date(2026, 10, 3)
    assert parsed["net"] == 7832
    assert parsed["tax"] == 1488
    assert parsed["total"] == 9320
    assert [item["description"] for item in parsed["items"]] == [
        "Cafe molido 250g",
        "Azucar 1kg",
        "Pan integral",
        "Leche entera 1L",
    ]
    assert "items" in parsed["inferred_fields"]
    assert "rut" not in parsed["inferred_fields"]


def test_total_is_inferred_from_items_when_missing():
    parsed = parse_boleta([line("PAN 1.000"), line("LECHE 2.000")])
    assert parsed["total"] == 3000
    assert "total" in parsed["inferred_fields"]


def test_charfix_only_repairs_numeric_tokens():
    assert fix_numeric_token("1O.990") == ("10.990", True)
    assert fix_numeric_token("TOTAL") == ("TOTAL", False)
    assert fix_numeric_token("COMERCIAL") == ("COMERCIAL", False)


def test_total_is_inferred_from_net_and_tax():
    parsed = parse_boleta([line("NETO 7.832"), line("IVA 1.488")])
    assert parsed["net"] == 7832
    assert parsed["tax"] == 1488
    assert parsed["total"] == 9320
    assert "total" in parsed["inferred_fields"]
