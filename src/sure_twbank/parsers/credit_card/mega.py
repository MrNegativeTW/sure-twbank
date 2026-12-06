from .layout import Layout

LAYOUT = Layout(
    headers=("消費日", "入帳起息日", "原幣金額", "台幣金額"), width=595,
    purchase=(74, 110), booked=(110, 146), description=(146, 299), amount=(436, 477),
    foreign=(403, 436), foreign_currency=(380, 403), optional_booked=True,
    payment_in_description=True, end=r"本期總應繳款",
    skip=(r"上期待繳總額", r"本期交易明細", r"分期未到期金額", r"^小計", r"其他交易明細"),
    subtotal=r"^小計", opening=r"^上期待繳總額",
)
