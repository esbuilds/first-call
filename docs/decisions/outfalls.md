# Outfall comids come from NLDI, not NPDES_CATCHMENTS

The brief proposed ECHO's NPDES_CATCHMENTS.csv (column NHDPLUSID) as the permit-to-comid
source. Checked on 2026-11-13 against the NC rows (29,557) and the NLDI `npdes` feature set
walked upstream from the Cape Fear outlet (comid 8832748, 1,557 features):

- NHDPLUSID is a V2 COMID, not an HR id. NC values are seven digits (8874822) and sit in
  the loaded Cape Fear reaches.
- The values are often wrong for our purpose. For NC0026123 (Asheboro) the file gives
  8874822 at 35.46, -79.47 (Tysons Creek-Deep River, near Ramseur), about 40 km from the
  plant. ICIS puts the plant at 35.765, -79.787, and NLDI gives comid 8869804 (Hasketts
  Creek), which the spec expects. Across the 1,476 NLDI features whose permit is in the
  catchments file, only 466 agree with NLDI's comid.
- The file also has one best-pick point per permit (SUB_ID BESTPICK or 001), not one per
  outfall, so it cannot give outfall-level links.

So the NC mapping uses NLDI: `fetch_nldi_npdes(comid)` calls
`/comid/{comid}/navigation/UT/npdes?distance=9999` once and caches the GeoJSON in data/raw/.
One call from the basin outlet covers the basin (3 s, 0.77 MB). ICIS_PERMITS and
ICIS_FACILITIES supply names and permit types only. NPDES_CATCHMENTS.csv is not fetched.
Outfalls outside the outlet's upstream tree are out of scope until another outlet is walked.

## Stormwater families (ICIS NGP master permit titles, NC rows, 2026-11-13)

Latest non-blank title per master permit. Rule: flagged if the title contains "Stormwater" and not "Wastewater". Mixed titles stay unflagged so wastewater dischargers remain in the picker. NCG25's title ("Consruction SW - Not Subject to NCSPS-1973") clearly means construction stormwater, so it is flagged by hand. NCC and NCS are always flagged: NCC coverages are the construction family (NCG01 has only its master permit, NCG010000), NCS are individual stormwater permits.

| Family | Master | Title | Decision |
|---|---|---|---|
| NCG01 | NCG010000 | Construction Stormwater - GENERAL | flagged |
| NCG02 | NCG020000 | Mining Activities Stormwater Discharge | flagged |
| NCG03 | NCG030000 | Metal Fabrication Stormwater Discharge | flagged |
| NCG05 | NCG050000 | Apparel/Printing/Paper/Leather/Rubber Stormwater Discharge | flagged |
| NCG06 | NCG060000 | Food/Tobacco/Soaps/Cosmetics/Public Warehousing Stormwater Discharge | flagged |
| NCG07 | NCG070000 | Stone, Clay, Glass, and Concrete Products Stormwater Discharge | flagged |
| NCG08 | NCG080000 | Transportation w/Vehicle Maintenance/Petroleum Bulk/Oil Water Separator Stormwater Discharge | flagged |
| NCG09 | NCG090000 | Paints, Varnishes, Lacquers Stormwater Discharge | flagged |
| NCG10 | NCG100000 | Used Motor Vehicle Parts Stormwater Discharge | flagged |
| NCG11 | NCG110000 | Municipal WWTP > 1MGD, Stormwater Discharge | flagged |
| NCG12 | NCG120000 | Landfill Stormwater Discharge | flagged |
| NCG13 | NCG130000 | Wholesale Trade of Non-metal Waste and Scrap Stormwater Discharge | flagged |
| NCG14 | NCG140000 | Ready Mix Concrete Stormwater/Wastewater Discharge | not flagged (mixed) |
| NCG15 | NCG150000 | Air Transportation Stormwater Discharge | flagged |
| NCG16 | NCG160000 | Asphalt Paving Mixture Stormwater Discharge | flagged |
| NCG17 | NCG170000 | Textile Mill Products Stormwater Discharge | flagged |
| NCG18 | NCG180000 | Furniture and Fixtures Stormwater Discharge | flagged |
| NCG19 | NCG190000 | Ship and Boat Building Stormwater Discharge | flagged |
| NCG20 | NCG200000 | Wholesale Trade of Metal Waste and Scrap Stormwater Discharge | flagged |
| NCG21 | NCG210000 | Timber Products Stormwater Discharge | flagged |
| NCG22 | | (blank title) | not flagged |
| NCG23 | NCG230000 | Small Municipal Storm Sewer System General Permit | not flagged |
| NCG24 | NCG240000 | Compost Operations Stormwater/Wastewater Discharge | not flagged (mixed) |
| NCG25 | NCG250000 | Consruction SW  - Not Subject to NCSPS-1973 | flagged (construction SW, by hand) |
| NCG50 | NCG500000 | Non-contact Cooling, Boiler Blowdown Wastewater Discharge | not flagged |
| NCG51 | NCG510000 | Groundwater Remediation Wastewater Discharge | not flagged |
| NCG52 | NCG520000 | Sand Dredging Operations Wastewater Discharge | not flagged |
| NCG53 | NCG530000 | Fish Farms, Packing and Rinsing Wastewater Discharge | not flagged |
| NCG54 | | (blank title) | not flagged |
| NCG55 | NCG550000 | Single Family Domestic Wastewater Discharge | not flagged |
| NCG56 | NCG560000 | Pesticide General Permit | not flagged |
| NCG57 | NCG570000 | Single-Family Residences, Falls Lake Area | not flagged |
| NCG59 | NCG590000 | Water Treatment Plant Dischargers - Backwash Wastewater from Green Sand & Conventional Systems | not flagged |
| NCG60 | NCG600000 | Aquatic Animal Operations, Packing and Rinsing Wastewater Discharge | not flagged |
| NCG87 | NCG87000E | Pesticide General Permit | not flagged |

NCG22 and NCG54 have blank titles and NCG23 (small MS4) has no "Stormwater" word, so they stay unflagged.

## Other rules

- Duplicate ICIS rows per permit: latest EFFECTIVE_DATE wins, ties by higher VERSION_NMBR. VERSION_NMBR alone is wrong because version 0 is the newest in the NGP masters.
- Outfall.major is MAJOR_MINOR_STATUS_FLAG == "M". ICIS_FACILITIES has FACILITY_UIN and no FRS id, so Task 6's Facility node keys on facility_uin.
- Cape Fear counts, stormwater and default picker out of 1,557 outfalls: NCG01/NCG08/NCS only 207 and 1,350; title rule with mixed families flagged 880 and 677; final rule (mixed unflagged, NCG25 flagged) 798 and 759.
