export interface Field {
	key: string;
	label: string;
}

export interface ScalarSection {
	kind: 'scalar';
	title: string;
	fields: Field[];
}

/** JSON array of objects, rendered as its own sub-table. */
export interface ArraySection {
	kind: 'array';
	title: string;
	key: string;
}

/** JSON object mapping document labels to download links, rendered as a link list. */
export interface DocSection {
	kind: 'docs';
	title: string;
	key: string;
}

export type Section = ScalarSection | ArraySection | DocSection;

const f = (key: string, label: string): Field => ({ key, label });

/** Fields shown as the "key facts" grid at the top of the details page. */
export const HEADER_FIELDS: Field[] = [
	f('status', 'Status'),
	f('project_type', 'Type'),
	f('district', 'District'),
	f('taluk', 'Taluk'),
	f('registration_date', 'Registered'),
	f('proposed_completion_date', 'Proposed Completion'),
	f('total_project_cost', 'Total Cost'),
	f('promoter_type', 'Promoter Type')
];

export const SECTIONS: Section[] = [
	{
		kind: 'scalar',
		title: 'Core Identifiers & Status',
		fields: [
			f('project_id', 'Project ID'),
			f('ack_number', 'Acknowledgement Number'),
			f('reg_number', 'Registration Number'),
			f('project_name', 'Project Name'),
			f('project_name_full', 'Full Project Name'),
			f('promoter_name', 'Promoter'),
			f('status', 'Status'),
			f('project_status', 'Detailed Status'),
			f('district', 'District'),
			f('taluk', 'Taluk'),
			f('project_type', 'Project Type'),
			f('project_type_full', 'Detailed Project Type'),
			f('project_sub_type', 'Sub Type'),
			f('project_description', 'Description')
		]
	},
	{
		kind: 'scalar',
		title: 'Key Dates',
		fields: [
			f('registration_date', 'Registration Date'),
			f('project_start_date', 'Start Date'),
			f('proposed_completion_date', 'Proposed Completion'),
			f('project_completion_date', 'Completion (Detail)'),
			f('covid_19_extension_date', 'COVID-19 Extension'),
			f('section_6_extension_date', 'Section 6 Extension'),
			f('further_extension_date', 'Further Extension'),
			f('plan_approval_date', 'Plan Approval Date')
		]
	},
	{
		kind: 'scalar',
		title: 'Project Location',
		fields: [
			f('project_address', 'Address'),
			f('project_district', 'District'),
			f('project_taluk', 'Taluk'),
			f('project_pin_code', 'PIN Code'),
			f('latitude', 'Latitude'),
			f('longitude', 'Longitude'),
			f('approving_authority', 'Approving Authority'),
			f('approved_plan_number', 'Approved Plan Number')
		]
	},
	{
		kind: 'scalar',
		title: 'Areas & Costs',
		fields: [
			f('land_area_sqm', 'Land Area'),
			f('covered_area_sqm', 'Covered Area'),
			f('open_area_sqm', 'Open Area'),
			f('builtup_area_sqm', 'Built-up Area'),
			f('carpet_area_sqm', 'Carpet Area'),
			f('plinth_area_sqm', 'Plinth Area'),
			f('total_project_cost', 'Total Project Cost'),
			f('construction_cost_estimated', 'Estimated Construction Cost'),
			f('construction_cost_actual', 'Actual Construction Cost'),
			f('land_cost', 'Land Cost'),
			f('cost_of_layout_development_inr', 'Layout Development Cost'),
			f('approval_cost', 'Approval Cost')
		]
	},
	{
		kind: 'scalar',
		title: 'Inventory / Units',
		fields: [
			f('num_inventory_types', 'Inventory Types'),
			f('total_units', 'Total Units'),
			f('total_units_from_listing', 'Total Units (Listing)'),
			f('number_of_towers', 'Towers'),
			f('number_of_plots', 'Plots'),
			f('far_sanctioned', 'FAR Sanctioned')
		]
	},
	{ kind: 'array', title: 'Development Details', key: 'development_details' },
	{ kind: 'array', title: 'Modified Inventory', key: 'modification_inventory' },
	{
		kind: 'scalar',
		title: 'Parking & Garages',
		fields: [
			f('garages_for_sale', 'Garages for Sale'),
			f('garage_area_sqm', 'Garage Area'),
			f('garage_count', 'Garage Count'),
			f('parkings_for_sale', 'Parkings for Sale'),
			f('parking_area_sqm', 'Parking Area'),
			f('open_parking_count', 'Open Parking'),
			f('open_parking_area_sqm', 'Open Parking Area'),
			f('covered_parking_count', 'Covered Parking'),
			f('covered_parking_area_sqm', 'Covered Parking Area')
		]
	},
	{
		kind: 'scalar',
		title: 'Land Details',
		fields: [
			f('land_number_of_survey_nocmc_nocts_nopid_no', 'Survey / CTS / PID No.'),
			f('land_litigation_is_there_any_litigations_on_landpropertykhatha', 'Litigation on Land'),
			f('land_litigation_affidavit_annexure_49_link', 'Litigation Affidavit'),
			f('source_of_water', 'Source of Water'),
			f('water_source_others', 'Other Water Source'),
			f('water_local_authority', 'Local Water Authority'),
			f('tdr_applicable', 'TDR Applicable'),
			f('tdr_purchase_amount', 'TDR Purchase Amount'),
			f('tdr_sanction_area', 'TDR Sanction Area'),
			f('tdr_sanctioning_authority', 'TDR Sanctioning Authority')
		]
	},
	{
		kind: 'scalar',
		title: 'Promoter',
		fields: [
			f('promoter_name_detail', 'Name'),
			f('promoter_type', 'Type'),
			f('promoter_legal_name', 'Legal Name'),
			f('promoter_trade_name', 'Trade Name'),
			f('promoter_pan', 'PAN'),
			f('promoter_gstin', 'GSTIN'),
			f('promoter_company_reg_number', 'Company Reg. Number'),
			f('promoter_address', 'Address'),
			f('promoter_district', 'District'),
			f('promoter_taluk', 'Taluk'),
			f('promoter_state', 'State'),
			f('promoter_pin_code', 'PIN Code'),
			f('promoter_objectives', 'Objectives'),
			f('promoter_website', 'Website')
		]
	},
	{
		kind: 'scalar',
		title: 'Authorized Signatory',
		fields: [
			f('signatory_name', 'Name'),
			f('signatory_address', 'Address'),
			f('signatory_photo_link', 'Photograph')
		]
	},
	{ kind: 'array', title: 'Project Members', key: 'project_members' },
	{ kind: 'array', title: 'Partners', key: 'partners' },
	{ kind: 'array', title: 'Previous Projects', key: 'previous_projects' },
	{ kind: 'array', title: 'Architects', key: 'architects' },
	{ kind: 'array', title: 'Structural Engineers', key: 'structural_engineers' },
	{ kind: 'array', title: 'Contractors', key: 'contractors' },
	{ kind: 'array', title: 'Real Estate Agents', key: 'agents' },
	{
		kind: 'scalar',
		title: 'External Infrastructure',
		fields: [
			f('infra_road', 'Road System'),
			f('infra_water_supply', 'Water Supply'),
			f('infra_sewage_drainage', 'Sewage / Drainage'),
			f('infra_electricity', 'Electricity'),
			f('infra_solid_waste', 'Solid Waste'),
			f('infra_fire_fighting', 'Fire Fighting'),
			f('infra_drinking_water', 'Drinking Water'),
			f('infra_emergency_evacuation', 'Emergency Evacuation'),
			f('infra_renewable_energy', 'Renewable Energy')
		]
	},
	{
		kind: 'scalar',
		title: 'Bank / Escrow',
		fields: [
			f('bank_name', 'Bank'),
			f('bank_branch', 'Branch'),
			f('bank_ifsc', 'IFSC'),
			f('bank_account_number', 'Account Number'),
			f('bank_account_no_30pct', '30% Account'),
			f('bank_account_no_100pct', '100% Account'),
			f('bank_state', 'State'),
			f('bank_district', 'District'),
			f('bank_pin_code', 'PIN Code')
		]
	},
	{
		kind: 'scalar',
		title: 'Finance / Borrowing',
		fields: [
			f('has_borrowing', 'Has Borrowing'),
			f('has_mortgage', 'Has Mortgage'),
			f('lender_name', 'Lender'),
			f('amount_disbursed', 'Amount Disbursed'),
			f('amount_pending_disbursement', 'Pending Disbursement'),
			f('amount_to_repay_lender', 'Amount to Repay'),
			f('amount_withdrawn_from_bank', 'Withdrawn from Bank')
		]
	},
	{ kind: 'array', title: 'Approval Cost Breakdown', key: 'project_approval_costs' },
	{ kind: 'array', title: 'Financial Documents', key: 'financial_documents' },
	{ kind: 'array', title: 'Registration & Extension History', key: 'registration_extensions' },
	{
		kind: 'scalar',
		title: 'RERA Cross-state & Complaints',
		fields: [
			f('rera_other_state_registered', 'Registered in Other State'),
			f('rera_other_state_revoked', 'Revoked in Other State'),
			f('rera_other_state_cert_number', 'Other State Certificate'),
			f('rera_other_state_revoke_reason', 'Revocation Reason'),
			f('rera_same_plan_applied_elsewhere', 'Same Plan Applied Elsewhere'),
			f('complaints_against_promoter', 'Complaints vs Promoter'),
			f('complaints_against_project', 'Complaints vs Project')
		]
	},
	{ kind: 'array', title: 'Appeals', key: 'appeals' },
	{
		kind: 'scalar',
		title: 'Ongoing Project Status',
		fields: [
			f('ongoing_work_completed_pct', 'Work Completed'),
			f('ongoing_work_pending_pct', 'Work Pending'),
			f('ongoing_expected_completion_date', 'Expected Completion'),
			f('ongoing_delayed', 'Delayed'),
			f('ongoing_delay_months', 'Delay (Months)'),
			f('ongoing_delay_reason', 'Delay Reason'),
			f('ongoing_plan_modified', 'Plan Modified'),
			f('ongoing_total_collected', 'Total Collected'),
			f('ongoing_total_spent', 'Total Spent'),
			f('ongoing_balance', 'Balance')
		]
	},
	{
		kind: 'scalar',
		title: 'Plan Modification',
		fields: [
			f('mod_plan_description', 'Plan Description'),
			f('mod_ongoing_details', 'Ongoing Details'),
			f('mod_work_carried_out', 'Work Carried Out'),
			f('mod_extend_of_the_work_pending_of_registered_project', 'Work Pending'),
			f('mod_amount_collected', 'Amount Collected'),
			f('mod_amount_spent', 'Amount Spent'),
			f('mod_balance_amount', 'Balance Amount'),
			f('mod_modification_applied_on', 'Applied On'),
			f('mod_modification_approved_on', 'Approved On'),
			f('mod_modified_plan_applied_date', 'Modified Plan Applied'),
			f('mod_modified_plan_approved_date', 'Modified Plan Approved')
		]
	},
	{ kind: 'array', title: 'Plan Modification Comparison', key: 'modification_comparison' },
	{
		kind: 'scalar',
		title: 'Extension Details',
		fields: [
			f('ext_applied_on', 'Applied On'),
			f('ext_approved_on', 'Approved On'),
			f('ext_registration_number', 'Registration Number'),
			f('ext_proposed_end_date_at_reg', 'Proposed End Date at Reg.'),
			f('ext_end_date_section_6', 'End Date (Section 6)'),
			f('ext_two_thirds_consent', 'Two-thirds Consent'),
			f('ext_buyer_compensation', 'Buyer Compensation')
		]
	},
	{
		kind: 'scalar',
		title: 'Completion',
		fields: [
			f('completion_applied_text', 'Application Status'),
			f('completion_total_units', 'Total Units'),
			f('completion_units_sold', 'Units Sold'),
			f('completion_units_unsold', 'Units Unsold'),
			f('completion_amount_collected', 'Amount Collected'),
			f('completion_amount_spent', 'Amount Spent'),
			f('completion_balance_amount', 'Balance Amount'),
			f('completion_inventory_changed', 'Inventory Changed'),
			f('completion_as_built_approved', 'As-built Approved'),
			f('comp_completed_on_time', 'Completed on Time'),
			f('comp_start_date', 'Start Date'),
			f('comp_end_date', 'End Date'),
			f('comp_extension_granted', 'Extension Granted'),
			f('comp_oc_received', 'OC Received'),
			f('comp_oc_date', 'OC Date'),
			f('comp_total_project_cost', 'Total Project Cost'),
			f('comp_cost_of_construction', 'Cost of Construction'),
			f('comp_cost_of_land', 'Cost of Land'),
			f('comp_loan_raised', 'Loan Raised'),
			f('final_release_order_number', 'Final Release Order No.'),
			f('final_release_order_date', 'Final Release Order Date')
		]
	},
	{ kind: 'array', title: 'Enquired Documents', key: 'enquired_documents' },
	{
		kind: 'scalar',
		title: 'Certificates',
		fields: [
			f('certificate_link', 'Registration Certificate'),
			f('covid_certificate_link', 'COVID Extension Certificate'),
			f('renewed_certificate_link', 'Renewed Certificate')
		]
	},
	{ kind: 'docs', title: 'Documents', key: 'documents' },
	{ kind: 'docs', title: 'Extension Documents', key: 'extension_documents' },
	{ kind: 'docs', title: 'Modification Documents', key: 'modification_documents' },
	{ kind: 'docs', title: 'Completion Certificates', key: 'completion_certificates' },
	{ kind: 'docs', title: 'Other Fields', key: 'extra_fields' }
];
