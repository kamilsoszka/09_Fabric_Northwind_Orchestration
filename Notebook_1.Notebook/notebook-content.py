# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": {
# META     "name": "synapse_pyspark"
# META   },
# META   "dependencies": {}
# META }

# CELL ********************

import requests
import pandas as pd
from pyspark.sql import SparkSession

# Wymagane importy dla Fabric Warehouse w PySpark
import com.microsoft.spark.fabric
from com.microsoft.spark.fabric.Constants import Constants

spark = SparkSession.builder.getOrCreate()

tables = ["Categories", "Customers", "Employees", "Order_Details", "Orders", "Products", "Shippers", "Suppliers"]
base_url = "https://services.odata.org/v4/northwind/northwind.svc/"
warehouse_name = "NorthwindWarehouse"

for table in tables:
    print(f"Pobieranie danych dla tabeli: {table}...")
    url = f"{base_url}{table}"
    
    try:
        response = requests.get(url)
        response.raise_for_status()
        json_data = response.json()
        data = json_data.get('value', [])
        
        while '@odata.nextLink' in json_data:
            next_url = base_url + json_data['@odata.nextLink']
            response = requests.get(next_url)
            json_data = response.json()
            data.extend(json_data.get('value', []))
            
        if data:
            pdf = pd.DataFrame(data)
            for col in pdf.columns:
                if pdf[col].apply(type).eq(list).any() or pdf[col].apply(type).eq(dict).any():
                    pdf[col] = pdf[col].astype(str)
            
            sdf = spark.createDataFrame(pdf)
            
            target_table = f"{warehouse_name}.dbo.stg_{table}"
            
            # Poprawny zapis w PySpark
            sdf.write.mode("overwrite").synapsesql(target_table)
            print(f"Sukces: Załadowano {len(data)} wierszy do {target_table}")
        else:
            print(f"Brak danych dla tabeli {table}")
            
    except Exception as e:
        print(f"Błąd podczas przetwarzania {table}: {str(e)}")

print("Zakończono ładowanie wszystkich tabel stagingowych!")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

import requests
import pandas as pd
from pyspark.sql import SparkSession
from pyspark.sql.functions import lit

import com.microsoft.spark.fabric
from com.microsoft.spark.fabric.Constants import Constants

spark = SparkSession.builder.getOrCreate()

tables = ["Categories", "Customers", "Employees", "Order_Details", "Orders", "Products", "Shippers", "Suppliers"]
base_url = "https://services.odata.org/v4/northwind/northwind.svc/"
warehouse_name = "NorthwindWarehouse"

def fetch_odata_data(table_name: str) -> list:
    """Pobiera pełny zbiór danych z OData z obsługą paginacji."""
    url = f"{base_url}{table_name}"
    response = requests.get(url)
    response.raise_for_status()
    json_data = response.json()
    data = json_data.get('value', [])

    while '@odata.nextLink' in json_data:
        next_url = base_url + json_data['@odata.nextLink']
        response = requests.get(next_url)
        response.raise_for_status()
        json_data = response.json()
        data.extend(json_data.get('value', []))

    return data

for table in tables:
    print(f"--- Przetwarzanie tabeli: {table} ---")
    target_table = f"{warehouse_name}.dbo.stg_{table}"

    try:
        # 1. Pobierz dane z OData
        data = fetch_odata_data(table)
        if not data:
            print(f"Brak danych dla {table}, pomijam.")
            continue

        # 2. Konwersja do Spark DataFrame (bez wymuszania schematu)
        pdf = pd.DataFrame(data)
        # Usuń ewentualne zagnieżdżone listy/słowniki, które Spark może źle zinterpretować
        for col in pdf.columns:
            if pdf[col].apply(lambda x: isinstance(x, (list, dict))).any():
                pdf[col] = pdf[col].astype(str)
        sdf_source = spark.createDataFrame(pdf)

        # 3. Pobierz docelowy schemat z Warehouse
        #    (zakładamy, że tabele stg_* zostały utworzone wcześniej)
        sdf_target_schema = spark.read.synapsesql(target_table).schema

        # 4. Dostosuj kolumny źródłowe do schematu docelowego
        for field in sdf_target_schema.fields:
            if field.name in sdf_source.columns:
                # Rzutuj na właściwy typ
                sdf_source = sdf_source.withColumn(field.name, sdf_source[field.name].cast(field.dataType))
            else:
                # Dodaj brakującą kolumnę jako NULL o właściwym typie
                sdf_source = sdf_source.withColumn(field.name, lit(None).cast(field.dataType))

        # 5. Wybierz tylko kolumny z schematu docelowego, w odpowiedniej kolejności
        sdf_final = sdf_source.select([field.name for field in sdf_target_schema.fields])

        # 6. Zapisz do Warehouse (overwrite zastępuje tylko dane, nie schemat)
        sdf_final.write.mode("overwrite").synapsesql(target_table)
        print(f"Sukces: Załadowano {sdf_final.count()} wierszy do {target_table}")

    except Exception as e:
        print(f"Błąd podczas przetwarzania {table}: {str(e)}")

print("Zakończono ładowanie wszystkich tabel stagingowych!")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
