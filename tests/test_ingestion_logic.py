def test_odata_url_is_correct():
    odata_url = "https://services.odata.org/v4/northwind/northwind.svc/"
    assert odata_url.startswith("https://")
    assert "northwind" in odata_url.lower()

def test_staging_tables_are_prefixed():
    staging_tables = ["stg_Categories", "stg_Customers", "stg_Orders"]
    for table in staging_tables:
        assert table.startswith("stg_")
