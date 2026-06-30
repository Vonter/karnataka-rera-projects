# karnataka-rera-projects

The dataset is published in two variants, the default dataset and the full dataset. Both share the same rows and native column types (integer / float / date / boolean / string). Rows are sorted by `registration_date`, most recent first.

- Default: `rera-projects.parquet` / `rera-projects.csv.zip` (174 columns). The dataset limited to scalar columns populated in at least 10% of rows. Columns absent from here are marked "Full only" in the tables below.
- Full: `rera-projects-full.parquet` (229 columns). The dataset including all columns. Every non-document scalar field is kept as its own column. Whole per-document families (document / certificate / NOC names, their text and their `*_link` URLs) are folded into consolidated JSON columns (`documents`, `extension_documents`, `modification_documents`, `completion_certificates`, `extra_fields`).

Individual columns are documented below.

## Core Identifiers & Status

| # | Column | Source Field | Description | Populated | Variant |
|---|--------|-------------|-------------|-----------|---------|
| 1 | `project_id` | — | Unique project identifier from RERA website | 100.0% (8,791) | Both |
| 2 | `ack_number` | acknowledgement_number | Acknowledgement number assigned at application | 100.0% (8,791) | Both |
| 3 | `reg_number` | registration_number | RERA registration number | 100.0% (8,791) | Both |
| 4 | `project_name` | — | Project name from district listing | 100.0% (8,791) | Both |
| 5 | `promoter_name` | — | Promoter/developer name from district listing | 100.0% (8,791) | Both |
| 6 | `status` | — | Registration status (Registered, Revoked, etc.) | 100.0% (8,791) | Both |
| 7 | `district` | — | District from listing | 100.0% (8,791) | Both |
| 8 | `taluk` | — | Taluk from listing | 100.0% (8,791) | Both |
| 9 | `project_type` | — | Type (Apartments, Plotted Development, etc.) | 100.0% (8,791) | Both |
| 10 | `project_sub_type` | — | Project sub-type classification | 20.0% (1,757) | Both |

## Key Dates

| # | Column | Source Field | Description | Populated | Variant |
|---|--------|-------------|-------------|-----------|---------|
| 11 | `registration_date` | approved_on | Date of RERA registration/approval | 100.0% (8,791) | Both |
| 12 | `project_start_date` | — | Project commencement date | 100.0% (8,788) | Both |
| 13 | `proposed_completion_date` | — | Current proposed completion date | 100.0% (8,791) | Both |
| 14 | `project_completion_date` | proposed_completion_date_detail | Proposed completion date from detail page | 100.0% (8,788) | Both |
| 15 | `covid_19_extension_date` | — | Extended date due to COVID-19 | 22.1% (1,941) | Both |
| 16 | `section_6_extension_date` | — | Extended date under Section 6 | 10.9% (961) | Both |
| 17 | `further_extension_date` | — | Further extension date | 2.0% (179) | Full only |
| 18 | `plan_approval_date` | — | Date of plan/layout approval | 45.6% (4,007) | Both |

## Project Details

| # | Column | Source Field | Description | Populated | Variant |
|---|--------|-------------|-------------|-----------|---------|
| 19 | `project_name_full` | project_name_detail | Full project name from detail page | 100.0% (8,788) | Both |
| 20 | `project_description` | — | Project description text | 100.0% (8,788) | Both |
| 21 | `project_type_full` | project_type_detail | Detailed project type from detail page | 100.0% (8,788) | Both |
| 22 | `project_status` | project_status_detail | Detailed project status | 100.0% (8,788) | Both |
| 23 | `project_address` | — | Project site address | 100.0% (8,788) | Both |
| 24 | `project_district` | — | District of project site | 100.0% (8,788) | Both |
| 25 | `project_taluk` | — | Taluk of project site | 100.0% (8,788) | Both |
| 26 | `project_pin_code` | — | PIN code of project site | 45.6% (4,008) | Both |
| 27 | `approving_authority` | — | Plan approving authority name | 99.8% (8,775) | Both |
| 28 | `approved_plan_number` | — | Approved plan/layout number | 45.6% (4,007) | Both |

## Areas & Costs

| # | Column | Source Field | Description | Populated | Variant |
|---|--------|-------------|-------------|-----------|---------|
| 29 | `land_area_sqm` | total_area_land_sqm | Total land area in sq meters | 78.3% (6,882) | Both |
| 30 | `covered_area_sqm` | total_covered_area_sqm | Total covered area in sq meters | 78.3% (6,882) | Both |
| 31 | `open_area_sqm` | total_open_area_sqm | Total open area in sq meters | 78.3% (6,882) | Both |
| 32 | `builtup_area_sqm` | total_builtup_area_sqm | Total built-up area in sq meters | 23.9% (2,101) | Both |
| 33 | `carpet_area_sqm` | total_carpet_area_sqm | Total carpet area in sq meters | 23.9% (2,101) | Both |
| 34 | `plinth_area_sqm` | total_plinth_area_sqm | Total plinth area in sq meters | 23.9% (2,101) | Both |
| 35 | `total_project_cost` | total_project_cost_inr | Total project cost in INR | 100.0% (8,788) | Both |
| 36 | `construction_cost_estimated` | estimated_construction_cost_inr | Estimated construction cost in INR | 54.4% (4,779) | Both |
| 37 | `construction_cost_actual` | total_construction_cost | Actual total construction cost | 44.9% (3,948) | Both |
| 38 | `land_cost` | cost_of_land_inr | Cost of land in INR | 100.0% (8,788) | Both |
| 39 | `cost_of_layout_development_inr` | — | Cost of layout development in INR | 45.6% (4,009) | Both |
| 40 | `approval_cost` | total_approval_cost | Total approval/sanction cost | 44.9% (3,950) | Both |
| 41 | `menu3_total_project_cost` | — | Total project cost from cost details tab | 44.9% (3,948) | Both |

## Inventory / Units

| # | Column | Source Field | Description | Populated | Variant |
|---|--------|-------------|-------------|-----------|---------|
| 42 | `development_details` | — | JSON array of inventory types with unit counts and areas | 80.3% (7,057) | Full only |
| 43 | `num_inventory_types` | inventory_types_count | Number of distinct inventory types (e.g. 1BHK, 2BHK) | 80.3% (7,057) | Both |
| 44 | `total_units` | total_no_of_inventory | Total number of units/flats/plots (sum of all inventory types) | 34.1% (2,999) | Both |
| 45 | `total_units_from_listing` | total_inventory_count | Total inventory count from listing page | 23.9% (2,101) | Both |
| 46 | `number_of_towers` | — | Number of towers/buildings | 23.8% (2,094) | Both |
| 47 | `number_of_plots` | — | Number of plots | 21.6% (1,903) | Both |
| 48 | `far_sanctioned` | — | Floor Area Ratio sanctioned | 23.8% (2,094) | Both |

## Parking & Garages

| # | Column | Source Field | Description | Populated | Variant |
|---|--------|-------------|-------------|-----------|---------|
| 49 | `garages_for_sale` | garage_for_sale_count | Number of garages for sale | 54.4% (4,779) | Both |
| 50 | `garage_area_sqm` | garage_for_sale_area_sqm | Total garage area in sq meters | 78.3% (6,882) | Both |
| 51 | `garage_count` | — | Number of garages | 23.9% (2,103) | Both |
| 52 | `parkings_for_sale` | parking_for_sale_count | Number of parking spaces for sale | 54.4% (4,779) | Both |
| 53 | `parking_area_sqm` | parking_for_sale_area_sqm | Total parking area in sq meters | 54.4% (4,779) | Both |
| 54 | `open_parking_count` | — | Number of open parking spaces | 23.9% (2,103) | Both |
| 55 | `open_parking_area_sqm` | — | Open parking area in sq meters | 23.9% (2,103) | Both |
| 56 | `covered_parking_count` | — | Number of covered parking spaces | 23.9% (2,103) | Both |
| 57 | `covered_parking_area_sqm` | — | Covered parking area in sq meters | 23.9% (2,103) | Both |

## Location / Coordinates

| # | Column | Source Field | Description | Populated | Variant |
|---|--------|-------------|-------------|-----------|---------|
| 58 | `latitude` | — | Project latitude coordinate | 45.6% (4,007) | Both |
| 59 | `longitude` | — | Project longitude coordinate | 45.6% (4,007) | Both |
| 60 | `north_latitude` | — | Northern boundary latitude | 45.5% (3,998) | Both |
| 61 | `north_longitude` | — | Northern boundary longitude | 45.5% (3,998) | Both |
| 62 | `east_latitude` | — | Eastern boundary latitude | 45.5% (3,998) | Both |
| 63 | `east_longitude` | — | Eastern boundary longitude | 45.5% (3,998) | Both |
| 64 | `south_latitude` | — | Southern boundary latitude | 45.5% (3,998) | Both |
| 65 | `south_longitude` | — | Southern boundary longitude | 45.5% (3,998) | Both |
| 66 | `west_latitude` | — | Western boundary latitude | 45.5% (3,998) | Both |
| 67 | `west_longitude` | — | Western boundary longitude | 45.5% (3,998) | Both |
| 68 | `north_schedule` | — | Northern boundary schedule description | 23.9% (2,101) | Both |
| 69 | `east_schedule` | — | Eastern boundary schedule description | 23.9% (2,101) | Both |
| 70 | `south_schedule` | — | Southern boundary schedule description | 23.9% (2,101) | Both |
| 71 | `west_schedule` | — | Western boundary schedule description | 23.9% (2,101) | Both |

## Land Details

| # | Column | Source Field | Description | Populated | Variant |
|---|--------|-------------|-------------|-----------|---------|
| 72 | `land_number_of_survey_nocmc_nocts_nopid_no` | — | Survey number / CMC No / CTS No / PID No | 45.6% (4,009) | Both |
| 73 | `land_litigation_is_there_any_litigations_on_landpropertykhatha` | — | Whether litigation exists on land/property/khatha | 45.6% (4,007) | Both |
| 74 | `land_litigation_affidavit_annexure_49` | — | Land litigation affidavit document | 44.5% (3,913) | Both |
| 75 | `land_litigation_affidavit_annexure_49_link` | — | Download link: land litigation affidavit annexure 49 | 44.5% (3,913) | Both |
| 76 | `source_of_water` | — | Source of water supply | 45.6% (4,007) | Both |
| 77 | `water_source_others` | — | Other water source details | 4.4% (386) | Full only |
| 78 | `water_local_authority` | — | Local water authority | 23.1% (2,031) | Both |

## TDR

| # | Column | Source Field | Description | Populated | Variant |
|---|--------|-------------|-------------|-----------|---------|
| 79 | `tdr_applicable` | — | Whether TDR is applicable | 39.0% (3,426) | Both |
| 80 | `tdr_purchase_amount` | — | TDR purchase amount | 0.8% (68) | Full only |
| 81 | `tdr_sanction_area` | — | TDR sanctioned area | 0.7% (61) | Full only |
| 82 | `tdr_sanctioning_authority` | — | TDR sanctioning authority | 0.8% (68) | Full only |

## Promoter

| # | Column | Source Field | Description | Populated | Variant |
|---|--------|-------------|-------------|-----------|---------|
| 83 | `promoter_name_detail` | — | Promoter name from detail page | 100.0% (8,790) | Both |
| 84 | `promoter_type` | — | Promoter entity type (Company, Individual, etc.) | 91.1% (8,006) | Both |
| 85 | `promoter_legal_name` | — | Legal name of promoter entity | 2.7% (240) | Full only |
| 86 | `promoter_trade_name` | — | Trade/brand name of promoter | 9.7% (851) | Full only |
| 87 | `promoter_pan` | — | PAN of the promoter | 100.0% (8,790) | Both |
| 88 | `promoter_gstin` | — | GST identification number | 40.8% (3,590) | Both |
| 89 | `promoter_company_reg_number` | promoter_company_reg_no | Company registration number | 89.1% (7,832) | Both |
| 90 | `promoter_address` | — | Registered address of promoter | 100.0% (8,790) | Both |
| 91 | `promoter_district` | — | District of promoter's address | 91.1% (8,008) | Both |
| 92 | `promoter_taluk` | — | Taluk of promoter's address | 45.6% (4,010) | Both |
| 93 | `promoter_state` | — | State of promoter's address | 54.4% (4,779) | Both |
| 94 | `promoter_pin_code` | — | PIN code of promoter's address | 100.0% (8,790) | Both |
| 95 | `promoter_objectives` | — | Promoter company objectives | 45.6% (4,009) | Both |
| 96 | `promoter_website` | — | Promoter website URL text | 13.9% (1,218) | Both |
| 97 | `promoter_certificate` | — | Promoter registration/incorporation certificate reference | 44.3% (3,896) | Both |

## Authorized Signatory

| # | Column | Source Field | Description | Populated | Variant |
|---|--------|-------------|-------------|-----------|---------|
| 98 | `signatory_name` | authorized_signatory_name | Name of authorized signatory | 91.1% (8,005) | Both |
| 99 | `signatory_address` | authorized_signatory_address | Address of authorized signatory | 45.5% (3,997) | Both |
| 100 | `signatory_photo_link` | authorized_signatory_photo_link | Link to signatory photograph | 45.4% (3,994) | Both |

## Stakeholders (JSON Arrays)

| # | Column | Source Field | Description | Populated | Variant |
|---|--------|-------------|-------------|-----------|---------|
| 101 | `project_members` | — | JSON array of project member details | 23.2% (2,043) | Full only |
| 102 | `project_members_count` | — | Number of project members | 23.2% (2,043) | Both |
| 103 | `partners` | — | JSON array of partner details | 20.4% (1,797) | Full only |
| 104 | `partners_count` | — | Number of partners | 20.4% (1,797) | Both |
| 105 | `number_of_partners` | — | Number of business partners | 20.4% (1,797) | Both |
| 106 | `previous_projects` | — | JSON array of promoter's previous projects | 57.0% (5,009) | Full only |
| 107 | `previous_projects_count` | — | Number of previous projects by promoter | 57.0% (5,009) | Both |

## Professionals (JSON Arrays)

| # | Column | Source Field | Description | Populated | Variant |
|---|--------|-------------|-------------|-----------|---------|
| 108 | `architects` | — | JSON array of architect details | 27.7% (2,432) | Full only |
| 109 | `architects_count` | — | Number of architects | 27.7% (2,432) | Both |
| 110 | `structural_engineers` | — | JSON array of structural engineer details | 29.3% (2,575) | Full only |
| 111 | `structural_engineers_count` | — | Number of structural engineers | 29.3% (2,575) | Both |
| 112 | `contractors` | — | JSON array of contractor details | 26.8% (2,352) | Full only |
| 113 | `contractors_count` | — | Number of contractors | 26.8% (2,352) | Both |
| 114 | `agents` | — | JSON array of real estate agent details | 45.6% (4,009) | Full only |
| 115 | `agents_count` | — | Number of registered agents | 45.6% (4,009) | Both |
| 116 | `has_rera_agents` | — | Whether project has RERA registered agents | 45.6% (4,009) | Both |

## External Infrastructure

| # | Column | Source Field | Description | Populated | Variant |
|---|--------|-------------|-------------|-----------|---------|
| 117 | `infra_road` | ext_road_system | External infrastructure: road system status | 54.4% (4,779) | Both |
| 118 | `infra_water_supply` | ext_water_supply | External infrastructure: water supply status | 54.4% (4,779) | Both |
| 119 | `infra_sewage_drainage` | ext_sewage_drainage | External infrastructure: sewage/drainage status | 54.4% (4,779) | Both |
| 120 | `infra_electricity` | ext_electricity | External infrastructure: electricity supply status | 54.4% (4,779) | Both |
| 121 | `infra_solid_waste` | ext_solid_waste | External infrastructure: solid waste management status | 54.4% (4,779) | Both |
| 122 | `infra_fire_fighting` | ext_fire_fighting | External infrastructure: fire fighting facility status | 49.8% (4,376) | Both |
| 123 | `infra_drinking_water` | ext_drinking_water | External infrastructure: drinking water facility status | 49.8% (4,376) | Both |
| 124 | `infra_emergency_evacuation` | ext_emergency_evacuation | External infrastructure: emergency evacuation status | 49.8% (4,376) | Both |
| 125 | `infra_renewable_energy` | ext_renewable_energy | External infrastructure: renewable energy status | 49.8% (4,376) | Both |

## Bank / Escrow

| # | Column | Source Field | Description | Populated | Variant |
|---|--------|-------------|-------------|-----------|---------|
| 126 | `bank_name` | — | Escrow account bank name | 99.4% (8,739) | Both |
| 127 | `bank_branch` | — | Escrow account bank branch | 99.4% (8,739) | Both |
| 128 | `bank_ifsc` | — | Escrow account IFSC code | 99.4% (8,739) | Both |
| 129 | `bank_account_number` | bank_account_no | Escrow bank account number | 99.4% (8,739) | Both |
| 130 | `bank_account_no_30pct` | — | Escrow 30% account number | 28.2% (2,475) | Both |
| 131 | `bank_account_no_100pct` | — | Escrow 100% account number | 28.2% (2,475) | Both |
| 132 | `bank_state` | — | Escrow account bank state | 99.4% (8,739) | Both |
| 133 | `bank_district` | — | Escrow account bank district | 99.4% (8,739) | Both |
| 134 | `bank_pin_code` | — | Escrow account bank PIN code | 45.0% (3,960) | Both |

## Finance / Borrowing

| # | Column | Source Field | Description | Populated | Variant |
|---|--------|-------------|-------------|-----------|---------|
| 135 | `has_borrowing` | — | Whether project has borrowings (YES/NO) | 44.8% (3,940) | Both |
| 136 | `has_mortgage` | — | Whether land/property is mortgaged (YES/NO) | 15.2% (1,336) | Both |
| 137 | `lender_name` | — | Name of the lending institution | 3.8% (331) | Full only |
| 138 | `amount_disbursed` | — | Amount disbursed by lender | 4.1% (364) | Full only |
| 139 | `amount_pending_disbursement` | — | Amount pending disbursement from lender | 3.8% (331) | Full only |
| 140 | `amount_to_repay_lender` | — | Amount to be repaid to lender | 1.4% (126) | Full only |
| 141 | `amount_withdrawn_from_bank` | — | Amount withdrawn from escrow bank account | 31.0% (2,728) | Both |
| 142 | `project_approval_costs` | — | JSON array of project approval cost breakdown | 44.9% (3,950) | Full only |
| 143 | `financial_documents` | — | JSON array of financial document details | 99.8% (8,774) | Full only |

## Registration History

| # | Column | Source Field | Description | Populated | Variant |
|---|--------|-------------|-------------|-----------|---------|
| 144 | `registration_extensions` | — | JSON array of registration/extension history | 54.4% (4,779) | Full only |
| 145 | `certificate_link` | — | Link to registration certificate PDF | 100.0% (8,791) | Both |
| 146 | `covid_certificate_link` | — | Link to COVID extension certificate | 22.1% (1,941) | Both |
| 147 | `renewed_certificate_link` | — | Link to renewed certificate | 10.9% (961) | Both |

## RERA Cross-state

| # | Column | Source Field | Description | Populated | Variant |
|---|--------|-------------|-------------|-----------|---------|
| 148 | `rera_other_state_registered` | rera_other_state_is_there_any_rera_registrations_in_other_state_ut | Whether registered in other states/UTs | 45.6% (4,010) | Both |
| 149 | `rera_other_state_revoked` | rera_other_state_have_your_said_registration_been_revoked | Whether RERA registration revoked in other states | 1.3% (113) | Full only |
| 150 | `rera_other_state_cert_number` | rera_other_state_certificate_number | RERA certificate number from other state | 1.3% (113) | Full only |
| 151 | `rera_other_state_revoke_reason` | rera_other_state_reason_for_revoked | Reason for revocation in other state | 0.1% (10) | Full only |
| 152 | `rera_same_plan_applied_elsewhere` | rera_same_plan_applied | Whether same plan applied elsewhere | 40.1% (3,526) | Both |

## Complaints & Appeals

| # | Column | Source Field | Description | Populated | Variant |
|---|--------|-------------|-------------|-----------|---------|
| 153 | `has_complaints` | complaints_litigation | Whether complaints/litigation exist | 0.0% (2) | Full only |
| 154 | `complaints_against_promoter` | complaints_on_promoter_count | Number of complaints filed against promoter | 24.7% (2,167) | Both |
| 155 | `complaints_against_project` | complaints_on_project_count | Number of complaints filed against project | 12.7% (1,115) | Both |
| 156 | `appeals` | — | JSON array of appeal/FNH details | 3.0% (263) | Full only |
| 157 | `appeals_count` | — | Number of appeals | 3.0% (263) | Full only |

## Ongoing Project Status

| # | Column | Source Field | Description | Populated | Variant |
|---|--------|-------------|-------------|-----------|---------|
| 158 | `ongoing_work_completed_pct` | ongoing_dev_completed | Percentage of development work completed | 34.9% (3,065) | Both |
| 159 | `ongoing_work_pending_pct` | ongoing_dev_pending | Percentage of development work pending | 34.9% (3,065) | Both |
| 160 | `ongoing_expected_completion_date` | ongoing_expected_completion | Expected completion date for ongoing work | 1.1% (101) | Full only |
| 161 | `ongoing_delayed` | ongoing_is_delayed | Whether project is delayed (YES/NO) | 14.8% (1,297) | Both |
| 162 | `ongoing_delay_months` | ongoing_months_delay | Number of months delayed | 15.5% (1,367) | Both |
| 163 | `ongoing_delay_reason` | — | Reason for delay | 2.3% (199) | Full only |
| 164 | `ongoing_plan_modified` | — | Whether plan has been modified | 14.8% (1,297) | Both |
| 165 | `ongoing_total_collected` | ongoing_amount_collected | Total amount collected from allottees | 15.2% (1,337) | Both |
| 166 | `ongoing_total_spent` | ongoing_amount_used | Total amount used for development | 34.5% (3,035) | Both |
| 167 | `ongoing_balance` | ongoing_balance_amount | Balance amount with promoter | 15.2% (1,337) | Both |
| 168 | `ongoing_professional_cert` | ongoing_certificate_form_architectengineerca_etc | Certificate from architect/engineer/CA for ongoing status | 1.3% (112) | Full only |

## Modification of Plan

| # | Column | Source Field | Description | Populated | Variant |
|---|--------|-------------|-------------|-----------|---------|
| 169 | `modification_comparison` | mod_comparison | Comparison text for plan modifications | 99.9% (8,779) | Full only |
| 170 | `modification_inventory` | mod_development_details | JSON array of modified inventory details | 80.4% (7,071) | Full only |
| 171 | `mod_plan_description` | mod_details_of_modification_of_plan_sanction_layout_brief_description | Modification: plan description | 2.5% (216) | Full only |
| 172 | `mod_ongoing_details` | mod_already_registered_project_ongoing_details | Modification: ongoing details | 2.5% (216) | Full only |
| 173 | `mod_work_carried_out` | mod_extend_of_the_work_carried_out_till_date_of_registered_project | Modification: work carried out | 2.5% (216) | Full only |
| 174 | `mod_amount_collected` | mod_total_amount_collected_in_respect_of_registered_project_inr | Modification: amount collected | 2.5% (216) | Full only |
| 175 | `mod_amount_spent` | mod_total_amount_spent_for_the_project_inr | Modification: amount spent | 2.5% (216) | Full only |
| 176 | `mod_balance_amount` | mod_total_balance_amount_lying_with_the_promoter_inr | Modification: balance amount | 2.5% (216) | Full only |
| 177 | `mod_modification_applied_on` | — | Modification: modification applied on | 2.5% (216) | Full only |
| 178 | `mod_modification_approved_on` | — | Modification: modification approved on | 1.9% (171) | Full only |
| 179 | `mod_modified_plan_applied_date` | — | Modification: modified plan applied date | 2.5% (216) | Full only |
| 180 | `mod_modified_plan_approved_date` | — | Modification: modified plan approved date | 2.5% (216) | Full only |
| 181 | `mod_extend_of_the_work_pending_of_registered_project` | — | Modification: extend of the work pending of registered project | 2.5% (216) | Full only |

## Extension Details

| # | Column | Source Field | Description | Populated | Variant |
|---|--------|-------------|-------------|-----------|---------|
| 182 | `ext_applied_on` | — | Extension: applied on | 13.1% (1,156) | Both |
| 183 | `ext_approved_on` | — | Extension: approved on | 10.2% (900) | Both |
| 184 | `ext_registration_number` | — | Extension: registration number | 10.2% (900) | Both |
| 185 | `ext_proposed_end_date_at_reg` | — | Extension: proposed end date at reg | 13.1% (1,156) | Both |
| 186 | `ext_end_date_section_6` | — | Extension: end date section 6 | 13.1% (1,156) | Both |
| 187 | `ext_two_thirds_consent` | — | Extension: two thirds consent | 13.1% (1,155) | Both |
| 188 | `ext_buyer_compensation` | — | Extension: buyer compensation | 13.1% (1,155) | Both |

## Completion

| # | Column | Source Field | Description | Populated | Variant |
|---|--------|-------------|-------------|-----------|---------|
| 189 | `completion_applied_text` | — | Completion application status text | 99.8% (8,776) | Both |
| 190 | `completion_total_units` | comp_total_units | Total units at completion | 12.7% (1,113) | Both |
| 191 | `completion_units_sold` | comp_units_sold | Units sold at completion | 12.7% (1,113) | Both |
| 192 | `completion_units_unsold` | comp_units_unsold | Unsold units at completion | 12.7% (1,113) | Both |
| 193 | `completion_amount_collected` | comp_amount_collected | Amount collected at completion | 12.7% (1,113) | Both |
| 194 | `completion_amount_spent` | comp_amount_spent | Amount spent at completion | 12.7% (1,113) | Both |
| 195 | `completion_balance_amount` | comp_balance_amount | Balance amount at completion | 12.7% (1,113) | Both |
| 196 | `completion_inventory_changed` | comp_inventory_changed | Whether inventory changed during project | 12.7% (1,113) | Both |
| 197 | `completion_inventory_has_changes` | comp_whether_there_is_any_changes_in_inventory_details | Completion: inventory has changes | 12.6% (1,111) | Both |
| 198 | `completion_as_built_approved` | comp_as_built_drawing_approved | Whether as-built drawing was approved | 12.7% (1,113) | Both |
| 199 | `completion_documents` | comp_documents | JSON array of completion certificates/documents | 12.4% (1,090) | Full only |
| 200 | `comp_completed_on_time` | — | Completion: completed on time | 12.7% (1,113) | Both |
| 201 | `comp_start_date` | — | Completion: start date | 25.3% (2,224) | Both |
| 202 | `comp_end_date` | — | Completion: end date | 25.3% (2,224) | Both |
| 203 | `comp_extended_from_date` | — | Completion: extended from date | 2.9% (252) | Full only |
| 204 | `comp_extended_end_date` | — | Completion: extended end date | 2.9% (252) | Full only |
| 205 | `comp_extension_granted` | — | Completion: extension granted | 25.3% (2,224) | Both |
| 206 | `comp_oc_received` | — | Completion: oc received | 12.7% (1,113) | Both |
| 207 | `comp_oc_date` | — | Completion: oc date | 12.2% (1,074) | Both |
| 208 | `comp_total_cost` | — | Completion: total cost | 12.6% (1,111) | Both |
| 209 | `comp_total_project_cost` | — | Completion: total project cost | 12.7% (1,113) | Both |
| 210 | `comp_cost_of_construction` | — | Completion: cost of construction | 25.3% (2,224) | Both |
| 211 | `comp_cost_of_land` | — | Completion: cost of land | 25.3% (2,224) | Both |
| 212 | `comp_total_amount_collected_from_buyers` | — | Completion: total amount collected from buyers | 12.6% (1,111) | Both |
| 213 | `comp_total_amount_spent_on_project_for_completion_of_the_project` | — | Completion: total amount spent on project for completion of the project | 12.6% (1,111) | Both |
| 214 | `comp_total_no_of_sites_of_project` | — | Completion: total no of sites of project | 12.6% (1,111) | Both |
| 215 | `comp_total_no_of_sites_sold` | — | Completion: total no of sites sold | 12.6% (1,111) | Both |
| 216 | `comp_total_no_of_sites_unsold` | — | Completion: total no of sites unsold | 12.6% (1,111) | Both |
| 217 | `comp_loan_raised` | — | Completion: loan raised | 25.3% (2,224) | Both |
| 218 | `final_release_order_date` | — | Date of final release order | 0.8% (66) | Full only |
| 219 | `final_release_order_number` | — | Final release order number | 0.8% (66) | Full only |

## Enquired Documents

| # | Column | Source Field | Description | Populated | Variant |
|---|--------|-------------|-------------|-----------|---------|
| 220 | `enquired_documents` | — | JSON array of enquired/requested documents | 16.4% (1,445) | Full only |
| 221 | `enquired_documents_count` | — | Number of enquired documents | 16.4% (1,445) | Both |

## Header Cross-check Fields

| # | Column | Source Field | Description | Populated | Variant |
|---|--------|-------------|-------------|-----------|---------|
| 222 | `page_project_name` | header_project_name | Project name from project detail page header | 100.0% (8,790) | Both |
| 223 | `page_ack_number` | header_ack_number | Ack number from project detail page header | 100.0% (8,790) | Both |
| 224 | `page_reg_number` | header_reg_number | Reg number from project detail page header | 100.0% (8,790) | Both |

## Consolidated Document Buckets (JSON)

| # | Column | Source Field | Description | Populated | Variant |
|---|--------|-------------|-------------|-----------|---------|
| 225 | `documents` | — | JSON object of all uploaded document / annexure / NOC download links (consolidated) | 100.0% (8,788) | Full only |
| 226 | `extension_documents` | — | JSON object of extension-related documents and download links (consolidated) | 13.1% (1,156) | Full only |
| 227 | `modification_documents` | — | JSON object of plan-modification documents and download links (consolidated) | 2.5% (216) | Full only |
| 228 | `completion_certificates` | — | JSON object of completion certificates, NOCs, photos and download links (consolidated) | 25.3% (2,224) | Full only |
| 229 | `extra_fields` | — | JSON object of any source labels not mapped to a dedicated column (future-proofing catch-all) | 10.7% (938) | Full only |
