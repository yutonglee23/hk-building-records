"""The Buildings Department datasets this project loads.

All of them are published on data.gov.hk and updated monthly (building
information is updated yearly). Each order/notice dataset has one row per
building (block) with a cumulative count, not one row per order.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime

CKAN = "https://data.gov.hk/en-data/api/3/action/package_show?id={package}"
CSDI_WFS = (
    "https://portal.csdi.gov.hk/server/services/common/{service}/MapServer/WFSServer"
    "?service=wfs&request=GetFeature&typename={typename}&outputFormat=CSV"
)


@dataclass(frozen=True)
class Source:
    key: str                 # short name used for files and in raw.source_file
    package: str             # data.gov.hk package id (metadata comes from here)
    url: str                 # file URL
    kind: str                # "building" or "order"
    order_type: str | None = None   # s24, s26, s26a, s28, s30b, s30c
    status: str | None = None       # "issued" or "closed"
    zipped: bool = False


def _order(order_type: str, status: str, package: str, service: str, typename: str) -> Source:
    return Source(
        key=f"{order_type}_{status}",
        package=package,
        url=CSDI_WFS.format(service=service, typename=typename),
        kind="order",
        order_type=order_type,
        status=status,
    )


ORDER_TYPES = {
    "s24": "Removal orders, unauthorised building works (BO s.24)",
    "s26": "Orders on dangerous buildings (BO s.26)",
    "s26a": "Investigation orders, building defects (BO s.26A)",
    "s28": "Orders on defective drains (BO s.28)",
    "s30b": "Mandatory Building Inspection Scheme notices (BO s.30B)",
    "s30c": "Mandatory Window Inspection Scheme notices (BO s.30C)",
}

SOURCES: list[Source] = [
    Source(
        key="building_info",
        package="hk-bd-opendata-building-information",
        url="https://static.csdi.gov.hk/csdi-webpage/download/0e55c533715b5da3ae0ca6e6024e90b4/csv",
        kind="building",
        zipped=True,
    ),
    _order("s24", "issued", "hk-bd-opendata-s24-order-1", "bd_rcd_1631167624557_40796", "BDS24"),
    _order("s24", "closed", "hk-bd-opendata-s24-order-2", "bd_rcd_1696921855975_82997", "BDS24_CWS"),
    _order("s26", "issued", "hk-bd-opendata-s26-order-1", "bd_rcd_1631167799285_82457", "BDS26"),
    _order("s26", "closed", "hk-bd-opendata-s26-order-2", "bd_rcd_1696920940144_71128", "BDS26_CWS"),
    _order("s26a", "issued", "hk-bd-opendata-s26a-order-1", "bd_rcd_1631167860731_77754", "BDS26A"),
    _order("s26a", "closed", "hk-bd-opendata-s26a-order-2", "bd_rcd_1696921786982_81556", "BDS26A_CWS"),
    _order("s28", "issued", "hk-bd-opendata-s28-order-1", "bd_rcd_1631167940706_97689", "BDS28"),
    _order("s28", "closed", "hk-bd-opendata-s28-order-2", "bd_rcd_1696921699103_14859", "BDS28_CWS"),
    _order("s30b", "issued", "hk-bd-opendata-mbis-s30b-notice-1", "bd_rcd_1631168029910_44937", "BDMBIS"),
    _order("s30b", "closed", "hk-bd-opendata-mbis-s30b-notice-2", "bd_rcd_1696920579106_13347", "BDMBIS_CWS"),
    _order("s30c", "issued", "hk-bd-opendata-mwis-s30c-notice-1", "bd_rcd_1631168094734_86276", "BDMWIS"),
    _order("s30c", "closed", "hk-bd-opendata-mwis-s30c-notice-2", "bd_rcd_1696920722705_8117", "BDMWIS_CWS"),
]

BY_KEY = {s.key: s for s in SOURCES}

_WINDOW = re.compile(r"\bafter\s+(\d{1,2}\s+[A-Z][a-z]+\s+\d{4})")


def window_start(notes: str | None) -> date | None:
    """The date a dataset starts counting from, read from its data.gov.hk description.

    "...Removal Order(s) ... issued after 1 May 2023 under Section 24..." -> 2023-05-01.
    Issued and closed datasets start on different dates, so their counts cannot
    simply be subtracted. Returns None when the description states no date.
    """
    if not notes:
        return None
    m = _WINDOW.search(notes)
    if not m:
        return None
    return datetime.strptime(" ".join(m.group(1).split()), "%d %B %Y").date()
