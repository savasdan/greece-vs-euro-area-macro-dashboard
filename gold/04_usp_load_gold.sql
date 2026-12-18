/* =============================================================================
   gold.usp_load_gold: single entry point (call it from the Data Pipeline after
   nb_02_silver_transform). Full rebuild: safe to run any number of times.
   ============================================================================= */
CREATE OR ALTER PROCEDURE gold.usp_load_gold
AS
BEGIN
    SET NOCOUNT ON;
    EXEC gold.usp_load_dims;
    EXEC gold.usp_load_facts;
END;
GO
