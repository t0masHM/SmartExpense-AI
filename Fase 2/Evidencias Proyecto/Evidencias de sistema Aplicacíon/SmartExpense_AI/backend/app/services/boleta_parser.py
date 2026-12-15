import re
from datetime import date

AMOUNT_RE = re.compile(
    r"(?P<amt>\$?\s?(?:\d{1,3}(?:\.\d{3})+(?:,\d{2})?|\d+(?:,\d{2})?))\s*$"
)
RUT_RE = re.compile(r"\b(\d{1,2}(?:\.?\d{3}){2})-([\dkK])\b")
DATE_RE = re.compile(r"\b(\d{1,2})[\/\-.](\d{1,2})[\/\-.](\d{2,4})\b")
FOLIO_RE = re.compile(r"(?:FOLIO|N[°ºo])\s*[:.\-]?\s*(\d{3,})", re.IGNORECASE)
LETTERS_RE = re.compile(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]")


def rut_dv(body: str) -> str:
    total = 0
    multiplier = 2
    for char in reversed(body):
        total += int(char) * multiplier
        multiplier = 2 if multiplier == 7 else multiplier + 1
    remainder = 11 - (total % 11)
    if remainder == 11:
        return "0"
    if remainder == 10:
        return "K"
    return str(remainder)


def format_rut_body(body: str) -> str:
    parts: list[str] = []
    rest = body
    while rest:
        parts.append(rest[-3:])
        rest = rest[:-3]
    return ".".join(reversed(parts))


def normalize_rut(raw_body: str, raw_dv: str) -> tuple[str, bool]:
    body = raw_body.replace(".", "")
    expected = rut_dv(body)
    observed = raw_dv.upper()
    inferred = expected != observed
    return f"{format_rut_body(body)}-{expected}", inferred


def parse_money(token: str) -> float | None:
    cleaned = token.strip().replace("$", "").replace(" ", "")
    if not re.fullmatch(r"\d{1,3}(?:\.\d{3})+(?:,\d{2})?|\d+(?:,\d{2})?", cleaned):
        return None
    if "," in cleaned:
        whole, fraction = cleaned.split(",", 1)
        return float(f"{whole.replace('.', '')}.{fraction}")
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", cleaned):
        return float(cleaned.replace(".", ""))
    return float(cleaned)


def _amount_at_end(line: str) -> tuple[str, float] | None:
    match = AMOUNT_RE.search(line.strip())
    if not match:
        return None
    if match.start() > 0 and line.strip()[match.start() - 1] in "/-.:":
        return None
    amount = parse_money(match.group("amt"))
    if amount is None:
        return None
    description = line.strip()[: match.start()].strip(" .-:")
    return description, amount


def _parse_date(line: str) -> date | None:
    match = DATE_RE.search(line)
    if not match:
        return None
    day, month, year = (int(part) for part in match.groups())
    if year < 100:
        year += 2000
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _keyword(line: str, *words: str) -> bool:
    upper = line.upper()
    return any(word in upper for word in words)


def parse_boleta(lines: list[dict]) -> dict:
    merchant = None
    rut = None
    rut_inferred = False
    folio = None
    issued_on = None
    net = None
    tax = None
    total = None
    net_inferred = False
    tax_inferred = False
    total_inferred = False
    items: list[dict] = []
    inferred_fields: list[str] = []

    items_inferred = False
    for index, line in enumerate(lines):
        text = " ".join((line.get("text") or "").split())
        if not text or re.fullmatch(r"[-=*.\s]+", text):
            continue
        line_inferred = bool(line.get("inferred"))
        upper = text.upper()

        rut_match = RUT_RE.search(text)
        if rut_match and rut is None:
            rut, rut_inferred = normalize_rut(rut_match.group(1), rut_match.group(2))
            if rut_inferred:
                inferred_fields.append("rut")

        found_date = _parse_date(text)
        if found_date and issued_on is None and (index < 12 or _keyword(upper, "FECHA", "EMISION", "EMISIÓN")):
            issued_on = found_date
            if line_inferred and _keyword(upper, "FECHA", "EMISION", "EMISIÓN"):
                inferred_fields.append("fecha")

        folio_match = FOLIO_RE.search(text)
        if folio_match and folio is None:
            folio = folio_match.group(1)
            if line_inferred:
                inferred_fields.append("folio")

        money = _amount_at_end(text)
        if money and _keyword(upper, "TOTAL") and "SUBTOTAL" not in upper:
            total = money[1]
            total_inferred = line_inferred
            continue
        if money and re.search(r"\bI\.?\s*V\.?\s*A\.?\b", upper):
            tax = money[1]
            tax_inferred = line_inferred
            continue
        if money and _keyword(upper, "NETO", "AFECTO", "SUBTOTAL"):
            net = money[1]
            net_inferred = line_inferred
            continue

        structural = bool(rut_match or folio_match or _keyword(upper, "FECHA", "EMISION", "EMISIÓN", "RUT", "FOLIO"))
        if structural:
            continue

        if money and LETTERS_RE.search(money[0]) and len(money[0]) >= 2:
            if not _keyword(upper, "DIRECCION", "DIRECCIÓN", "GIRO", "HORA", "GRACIAS", "EJEMPLO", "DOCUMENTO"):
                items.append({"description": money[0], "amount": money[1]})
                if line_inferred:
                    items_inferred = True
            continue

        if merchant is None and index < 8 and LETTERS_RE.search(text) and money is None:
            if not _keyword(
                upper,
                "BOLETA",
                "DIRECCION",
                "DIRECCIÓN",
                "GIRO",
                "COMUNA",
                "HORA",
                "GRACIAS",
                "EJEMPLO",
                "DOCUMENTO",
            ):
                if len(text) > 3:
                    merchant = text[:180]

    if issued_on is None:
        for line in lines[:12]:
            found = _parse_date(line.get("text") or "")
            if found:
                issued_on = found
                break

    if total is None and items:
        total = round(sum(item["amount"] or 0 for item in items), 2)
        total_inferred = True
        inferred_fields.append("total")
    elif total_inferred:
        inferred_fields.append("total")

    if net is None and total is not None and tax is not None:
        net = round(total - tax, 2)
        net_inferred = True
    if tax is None and total is not None and net is not None:
        tax = round(total - net, 2)
        tax_inferred = True
    if total is None and net is not None and tax is not None:
        total = round(net + tax, 2)
        total_inferred = True
    if net_inferred and "neto" not in inferred_fields:
        inferred_fields.append("neto")
    if tax_inferred and "iva" not in inferred_fields:
        inferred_fields.append("iva")
    if total_inferred and "total" not in inferred_fields:
        inferred_fields.append("total")
    if items_inferred:
        inferred_fields.append("items")

    unique_fields: list[str] = []
    for name in inferred_fields:
        if name not in unique_fields:
            unique_fields.append(name)

    return {
        "merchant": merchant,
        "rut": rut,
        "rut_inferred": rut_inferred,
        "folio": folio,
        "issued_on": issued_on,
        "net": net,
        "tax": tax,
        "total": total,
        "items": items,
        "inferred_fields": unique_fields,
    }
