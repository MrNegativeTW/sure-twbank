from .layout import Layout

LAYOUT = Layout(
    headers=("消費日", "交易說明", "新臺幣金額"), width=612,
    purchase=(30, 78), booked=(78, 115), description=(115, 286), amount=(286, 337),
    card=(337, 372), foreign=(493, 548), foreign_currency=(438, 483),
    end=r"本期應繳總額", billing_month=r"信用卡帳單\s*(\d{3,4})年\s*(\d{1,2})月",
    skip=(r"起息日後四碼", r"上期帳單總額", r"繳款小計", r"卡本期消費", r"正卡|附卡"),
    subtotal=r"卡本期消費", opening=r"^上期帳單總額",
)
