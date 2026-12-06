from .layout import Layout

LAYOUT = Layout(
    headers=("消費日期", "消費說明", "入帳日期", "台幣金額"), width=595,
    purchase=(20, 75), booked=(282, 340), description=(75, 282), amount=(508, 582),
    foreign=(423, 509), foreign_currency=(337, 422),
    end=r"^本期應繳金額", skip=(r"前期應繳總額", r"正卡末|附卡末"),
    opening=r"^前期應繳總額",
)
