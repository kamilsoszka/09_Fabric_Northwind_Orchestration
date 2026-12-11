CREATE   PROCEDURE dbo.usp_promote_northwind_staging
AS
BEGIN
    BEGIN TRANSACTION;
    BEGIN TRY
        -- 1. Czyszczenie głównych tabel (w odpowiedniej kolejności dla kluczy obcych)
        TRUNCATE TABLE dbo.Order_Details;
        TRUNCATE TABLE dbo.Orders;
        TRUNCATE TABLE dbo.Products;
        TRUNCATE TABLE dbo.Categories;
        TRUNCATE TABLE dbo.Customers;
        TRUNCATE TABLE dbo.Employees;
        TRUNCATE TABLE dbo.Shippers;
        TRUNCATE TABLE dbo.Suppliers;
        
        -- 2. Wstawianie danych ze stagingu do tabel głównych
        INSERT INTO dbo.Categories SELECT * FROM dbo.stg_Categories;
        INSERT INTO dbo.Customers SELECT * FROM dbo.stg_Customers;
        INSERT INTO dbo.Employees SELECT * FROM dbo.stg_Employees;
        INSERT INTO dbo.Shippers SELECT * FROM dbo.stg_Shippers;
        INSERT INTO dbo.Suppliers SELECT * FROM dbo.stg_Suppliers;
        INSERT INTO dbo.Products SELECT * FROM dbo.stg_Products;
        INSERT INTO dbo.Orders SELECT * FROM dbo.stg_Orders;
        INSERT INTO dbo.Order_Details SELECT * FROM dbo.stg_Order_Details;
        
        COMMIT TRANSACTION;
        PRINT 'Promocja danych zakończona sukcesem.';
    END TRY
    BEGIN CATCH
        ROLLBACK TRANSACTION;
        PRINT 'Błąd podczas promocji danych. Zmiany zostały wycofane.';
        THROW;
    END CATCH
END;

GO