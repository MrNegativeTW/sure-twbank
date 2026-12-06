from .layout import Layout

LAYOUT = Layout(
    headers=("消費日", "帳單說明", "臺幣金額"), width=595,
    purchase=(35, 77), booked=(77, 115), description=(149, 327), amount=(327, 378),
    card=(115, 149), foreign=(418, 468), end=r"本期應繳金額合計",
    billing_month=r"(\d{4})年\s*(\d{1,2})月\s*信用卡電子帳單",
    skip=(r"起息日.*末四碼", r"入帳卡號"),
    subtotal=r"本期應繳金額合計",
)
