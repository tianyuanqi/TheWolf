"""只用隔离目录校验 ETF 分页、挂牌日期与原子发布。"""
from datetime import date
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from pmi.market_data.etf_query.catalog import CATALOG_KEY, SH_STATS, build_catalog, publish_catalog
from pmi.market_data.stock_lookup.repository import StockRepository
from pmi.market_data.storage import Database


def workbook(path, headers, values):
    xml = ET.Element("worksheet")
    data = ET.SubElement(xml, "sheetData")
    for i, fields in enumerate([headers, *values], 1):
        row = ET.SubElement(data, "row")
        for j, value in enumerate(fields):
            cell = ET.SubElement(row, "c", r=f"{chr(65+j)}{i}", t="inlineStr")
            ET.SubElement(ET.SubElement(cell, "is"), "t").text = value
    with ZipFile(path, "w") as file:
        file.writestr("xl/worksheets/sheet1.xml", ET.tostring(xml, encoding="utf-8"))


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False))


def report(catalog, name, count=1, data=None, stamp="2026-12-03"):
    return [{"metadata": dict(catalogid=catalog, name=name, tabkey="tab1", recordcount=count,
                              subname=stamp), "data":data or []}]


class CatalogTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        self.raw = root / "raw"
        self.raw.mkdir()
        db = root / "testing"
        db.mkdir()
        self.repo = StockRepository(Database(db))
        self.repo.db.initialize()
        self.today = date(2026, 12, 3)
        dump(self.raw/"sh-count.json", dict(sqlId=SH_STATS, result=[dict(PRODUCT_CODE="13", TRADE_DATE="20261202", LIST_NUM="1")]))
        self.sh = dict(sqlId="FUND_LIST", pageHelp=dict(pageNo=1,pageCount=1,total=2),
                       result=[dict(fundCode=code,subClass="03",fundType="00",listingDate=listed,
                                    fundAbbr="沪合成ETF", secNameFull="沪合成ETF甲", INDEX_NAME="合成指数",
                                    INDEX_CODE="000123", companyName="合成管理人")
                               for code,listed in (("010001","20261202"),("010002","20261203"))])
        dump(self.raw/"sh-list.json",self.sh)
        dump(self.raw/"sz-count.json", report("1803_sczm","证券类别统计",stamp="2026-12-02",data=[dict(lbmc="&nbsp;ETF",zqsl="1")]))
        dump(self.raw/"sz-list-meta.json", report("fund_etf","ETF列表"))
        dump(self.raw/"sz-funds-meta.json", report("1000_lf","基金列表",2))
        workbook(self.raw/"sz-list.xlsx",["证券代码","证券简称","拟合指数","基金管理人"],[["020002","深合成ETF","970000","合成管理人"]])
        workbook(self.raw/"sz-funds.xlsx",["基金代码","基金简称","基金类别","投资类别","上市日期","基金管理人"],
                 [["020002","深合成ETF","ETF","股票基金","2026-11-20","合成管理人"],
                  ["020003","深合成LOF","LOF","股票基金","2026-11-19","合成管理人"]])

    def test_complete_offline_and_idempotent(self):
        saved=publish_catalog(self.repo,self.raw,self.today)
        self.assertEqual(saved["counts"], {"SH":1,"SZ":1})
        self.assertEqual(publish_catalog(self.repo,self.raw,self.today),saved)
        with self.repo.db.read() as c:
            funds=self.repo.read(c,CATALOG_KEY)["funds"]
        self.assertEqual([f["id"] for f in funds], ["010001.SH","020002.SZ"])
        self.assertEqual(funds[0]["aliases"],["沪合成ETF甲"])
        self.assertIsNone(funds[1]["tracking_index"])
        self.assertEqual(funds[1]["index_code"],"970000")

    def test_mismatch_or_missing_page_preserves_stored_directory(self):
        publish_catalog(self.repo,self.raw,self.today)
        self.sh["pageHelp"]["pageCount"]=2
        dump(self.raw/"sh-list.json",self.sh)
        with self.assertRaises((ValueError,OSError)):
            publish_catalog(self.repo,self.raw,self.today)
        self.sh["pageHelp"]["pageCount"]=1
        dump(self.raw/"sh-list.json",self.sh)
        dump(self.raw/"sz-count.json",report("1803_sczm","证券类别统计",stamp="2026-12-01",data=[dict(lbmc="ETF",zqsl="1")]))
        with self.assertRaisesRegex(ValueError,"日期"):
            publish_catalog(self.repo,self.raw,self.today)
        with self.repo.db.read() as c:
            self.assertEqual(self.repo.read(c,CATALOG_KEY)["as_of"],"2026-12-02")

    def test_duplicate_and_unproved_market_total(self):
        self.sh["result"][1]["fundCode"]="010001"
        dump(self.raw/"sh-list.json",self.sh)
        with self.assertRaisesRegex(ValueError,"重复"):
            build_catalog(self.raw,self.today)
        self.sh["result"][1]["fundCode"]="010002"
        dump(self.raw/"sh-list.json",self.sh)
        dump(self.raw/"sz-count.json",report("1803_sczm","证券类别统计",stamp="2026-12-02",data=[dict(lbmc="ETF",zqsl="2")]))
        with self.assertRaisesRegex(ValueError,"数量"):
            build_catalog(self.raw,self.today)
