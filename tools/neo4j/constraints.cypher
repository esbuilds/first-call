// Run on the Neo4j before relate push: push creates no schema, and merges a label only on a key.
// Nine unique constraints (one per node label, the store's own keys) and the three fulltext indexes find_start uses.
CREATE CONSTRAINT facility_uin IF NOT EXISTS FOR (n:Facility) REQUIRE n.uin IS UNIQUE;
CREATE CONSTRAINT gauge_site IF NOT EXISTS FOR (n:Gauge) REQUIRE n.site IS UNIQUE;
CREATE CONSTRAINT intake_id IF NOT EXISTS FOR (n:Intake) REQUIRE n.id IS UNIQUE;
CREATE CONSTRAINT notice_id IF NOT EXISTS FOR (n:Notice) REQUIRE n.id IS UNIQUE;
CREATE CONSTRAINT outfall_id IF NOT EXISTS FOR (n:Outfall) REQUIRE n.id IS UNIQUE;
CREATE CONSTRAINT permit_npdes_id IF NOT EXISTS FOR (n:Permit) REQUIRE n.npdes_id IS UNIQUE;
CREATE CONSTRAINT reading_id IF NOT EXISTS FOR (n:Reading) REQUIRE n.id IS UNIQUE;
CREATE CONSTRAINT seg_id IF NOT EXISTS FOR (n:Seg) REQUIRE n.id IS UNIQUE;
CREATE CONSTRAINT utility_pwsid IF NOT EXISTS FOR (n:Utility) REQUIRE n.pwsid IS UNIQUE;
CREATE FULLTEXT INDEX outfall_name_ft IF NOT EXISTS FOR (n:Outfall) ON EACH [n.name];
CREATE FULLTEXT INDEX facility_name_ft IF NOT EXISTS FOR (n:Facility) ON EACH [n.name];
CREATE FULLTEXT INDEX utility_name_ft IF NOT EXISTS FOR (n:Utility) ON EACH [n.name];
