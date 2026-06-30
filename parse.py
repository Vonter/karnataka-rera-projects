#!/usr/bin/env python3
"""Parse Karnataka RERA project HTML files into a clean Parquet dataset."""

import json
import logging
import re
import zipfile
from multiprocessing import Pool, cpu_count
from pathlib import Path
from typing import Optional

import polars as pl
from bs4 import BeautifulSoup, Tag
from tqdm import tqdm

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

WHITESPACE_RE = re.compile(r"\s+")
BASE_URL = "https://rera.karnataka.gov.in"

try:
    import lxml  # noqa: F401
    PARSER = "lxml"
except ImportError:
    PARSER = "html.parser"


def clean(text: str) -> str:
    if not text:
        return ""
    return WHITESPACE_RE.sub(" ", str(text)).strip()


def to_snake(label: str) -> str:
    s = label.lower().strip().rstrip(":")
    s = re.sub(r"[^\w\s]", "", s)
    s = re.sub(r"\s+", "_", s.strip())
    s = re.sub(r"_+", "_", s).strip("_")
    return s


def full_url(href: str) -> Optional[str]:
    if not href or href.endswith("DOC_ID="):
        return None
    if href.startswith("/"):
        return BASE_URL + href
    if href.startswith("http"):
        return href
    if href.startswith("www."):
        return "https://" + href
    return BASE_URL + "/" + href


# ---------------------------------------------------------------------------
# Label-value pair extraction (the universal pattern in these HTML files)
# ---------------------------------------------------------------------------

def extract_label_value_pairs(container: Tag) -> list[tuple[str, str, Optional[str]]]:
    """Extract (label, text_value, link_href) tuples from a container's row/col layout."""
    pairs = []
    if container is None:
        return pairs
    for row in container.find_all("div", class_="row", recursive=True):
        label_ps = row.find_all("p", class_="text-right")
        for label_p in label_ps:
            raw_label = clean(label_p.get_text()).rstrip(":").strip()
            if not raw_label:
                continue
            parent_col = label_p.parent
            next_col = parent_col.find_next_sibling("div") if parent_col else None
            if not next_col:
                continue
            link = next_col.find("a")
            href = full_url(link.get("href", "")) if link else None
            text_val = clean(next_col.get_text())
            pairs.append((raw_label, text_val, href))
    return pairs


class TabIndex:
    """Pre-computed index of h1 headers and rows for a tab, enabling fast section lookups.

    Uses DOM document order (via element position IDs) since sourceline is not
    available with the lxml parser.
    """

    __slots__ = ("_sections",)

    def __init__(self, tab: Tag):
        # Walk all descendants once in document order, recording h1 and row positions
        all_h1s = tab.find_all("h1")
        all_rows = tab.find_all("div", class_="row")

        # Assign ordinal positions by walking the tree once
        element_order: dict[int, int] = {}
        for ordinal, el in enumerate(tab.descendants):
            if isinstance(el, Tag):
                element_order[id(el)] = ordinal

        h1_entries = [(clean(h1.get_text()), element_order.get(id(h1), 0)) for h1 in all_h1s]
        row_entries = [(row, element_order.get(id(row), 0)) for row in all_rows]

        # Build section map: header_text -> list of (row, ordinal)
        self._sections: dict[str, list[Tag]] = {}
        for i, (text, pos) in enumerate(h1_entries):
            end_pos = h1_entries[i + 1][1] if i + 1 < len(h1_entries) else float("inf")
            section_rows = [row for row, rpos in row_entries if pos < rpos < end_pos]
            self._sections[text.lower()] = section_rows

    def section_pairs(self, header_text: str, exclude: str = "") -> list[tuple[str, str, Optional[str]]]:
        header_lower = header_text.lower()
        exclude_lower = exclude.lower() if exclude else ""
        rows = None
        for key, section_rows in self._sections.items():
            if header_lower in key:
                if exclude_lower and exclude_lower in key:
                    continue
                rows = section_rows
                break
        if rows is None:
            return []

        pairs = []
        for row in rows:
            for label_p in row.find_all("p", class_="text-right"):
                raw_label = clean(label_p.get_text()).rstrip(":").strip()
                if not raw_label:
                    continue
                parent_col = label_p.parent
                next_col = parent_col.find_next_sibling("div") if parent_col else None
                if not next_col:
                    continue
                link = next_col.find("a")
                href = full_url(link.get("href", "")) if link else None
                text_val = clean(next_col.get_text())
                pairs.append((raw_label, text_val, href))
        return pairs


def extract_section_between_headers(tab_or_index, header_text: str, exclude: str = "") -> list[tuple[str, str, Optional[str]]]:
    """Extract label-value pairs from the section starting at a given h1 header."""
    if tab_or_index is None:
        return []
    if isinstance(tab_or_index, TabIndex):
        return tab_or_index.section_pairs(header_text, exclude=exclude)
    # Fallback: build a one-off index
    return TabIndex(tab_or_index).section_pairs(header_text, exclude=exclude)


# ---------------------------------------------------------------------------
# Repeating-group extraction (members, architects, engineers, contractors)
# ---------------------------------------------------------------------------

def extract_repeating_groups(tab, header_text: str, field_names: list[str], exclude: str = "") -> list[dict]:
    """Extract repeating groups of fields under a section header.

    Returns a list of dicts, one per group occurrence.
    A new group starts when the first field_name is seen again.
    """
    pairs = extract_section_between_headers(tab, header_text, exclude=exclude)
    if not pairs:
        return []

    groups: list[dict] = []
    current: dict = {}
    first_field = field_names[0].lower()

    for raw_label, text_val, href in pairs:
        key = raw_label.lower().strip()
        if key == first_field and current:
            groups.append(current)
            current = {}
        snake = to_snake(raw_label)
        if href:
            current[snake + "_link"] = href
        if text_val:
            current[snake] = text_val

    if current:
        groups.append(current)

    return groups


# ---------------------------------------------------------------------------
# Table extraction
# ---------------------------------------------------------------------------

def extract_table_rows(tab: Tag, header_substring: str) -> list[dict]:
    """Find a table whose first header contains header_substring, return rows as dicts."""
    if tab is None:
        return []
    for table in tab.find_all("table", class_="table"):
        ths = [clean(th.get_text()) for th in table.find_all("th")]
        if not ths:
            continue
        if header_substring.lower() in " ".join(ths).lower():
            rows = []
            for tr in table.find_all("tr")[1:]:
                cells = tr.find_all("td")
                if len(cells) != len(ths):
                    continue
                row_dict = {}
                for i, th in enumerate(ths):
                    cell = cells[i]
                    link = cell.find("a")
                    val = clean(cell.get_text())
                    if link:
                        href = full_url(link.get("href", ""))
                        if href:
                            row_dict[to_snake(th) + "_link"] = href
                    if val:
                        row_dict[to_snake(th)] = val
                if row_dict:
                    rows.append(row_dict)
            return rows
    return []


# ---------------------------------------------------------------------------
# Per-project HTML extraction
# ---------------------------------------------------------------------------

def parse_project_html(html_path: Path) -> Optional[dict]:
    """Parse one project HTML file and return a flat dict of extracted fields."""
    try:
        soup = BeautifulSoup(
            html_path.read_text(encoding="utf-8", errors="ignore"), PARSER
        )
    except Exception as e:
        logger.error(f"Failed to read {html_path}: {e}")
        return None

    data: dict = {"project_id": html_path.stem}

    # Provenance: when the source HTML was last fetched (file mtime)
    try:
        from datetime import datetime, timezone
        mtime = html_path.stat().st_mtime
        data["source_fetched_date"] = datetime.fromtimestamp(
            mtime, tz=timezone.utc
        ).strftime("%d/%m/%Y")
    except OSError:
        pass

    # Unmapped labels from explicitly-mapped sections are collected here so new
    # portal fields are never silently dropped (see #home / #menu1 / #menu3).
    extra_fields: dict = {}

    # -- Header --
    header = soup.find("div", id="header2") or soup.find("div", id="header")
    if header:
        for span in header.find_all("span", class_="pull-right"):
            text = clean(span.get_text())
            if "Project Name" in text:
                data["header_project_name"] = text.split(":", 1)[-1].strip()
            elif "Acknowledgement" in text:
                data["header_ack_number"] = text.split(":", 1)[-1].strip()
            elif "Registration" in text:
                data["header_reg_number"] = text.split(":", 1)[-1].strip()

    # -- Tab references and indexes --
    home = soup.find("div", id="home")
    menu1 = soup.find("div", id="menu1")
    menu2 = soup.find("div", id="menu2")
    menu4 = soup.find("div", id="menu4")
    menu5 = soup.find("div", id="menu5")
    mod_plan = soup.find("div", id="modPlan")
    ext_plan = soup.find("div", id="extPlan")
    completion = soup.find("div", id="completion")

    # Build indexes for tabs that get queried multiple times
    home_idx = TabIndex(home) if home else None
    menu1_idx = TabIndex(menu1) if menu1 else None
    menu2_idx = TabIndex(menu2) if menu2 else None
    menu4_idx = TabIndex(menu4) if menu4 else None

    # ===== TAB 1: Promoter Details (#home) =====

    # Promoter Details section (handles both old and new format field names)
    promoter_fields = {
        # Old format
        "Promoter Type": "promoter_type",
        "Name": "promoter_name_detail",
        "PAN Number": "promoter_pan",
        "Address": "promoter_address",
        "District": "promoter_district",
        "State/UT": "promoter_state",
        "PIN Code": "promoter_pin_code",
        "Company Registration No.": "promoter_company_reg_no",
        "Certificate": "promoter_certificate",
        # New format
        "Type of Firm": "promoter_type",
        "Promoter Name": "promoter_name_detail",
        "Main Objectives": "promoter_objectives",
        "Registration Number": "promoter_company_reg_no",
        "PAN": "promoter_pan",
        "GSTIN": "promoter_gstin",
        "Promoter Website": "promoter_website",
        "Promoter Address": "promoter_address",
        "Taluk": "promoter_taluk",
        "Legal Name": "promoter_legal_name",
        "Trade Name": "promoter_trade_name",
    }
    for raw_label, text_val, href in extract_section_between_headers(home_idx, "Promoter"):
        key = promoter_fields.get(raw_label)
        if key:
            if text_val and key not in data:
                data[key] = text_val
            if href:
                data[key + "_link"] = href
        elif href:
            data["promoter_" + to_snake(raw_label) + "_link"] = href
        elif text_val:
            extra_fields["promoter_" + to_snake(raw_label)] = text_val

    # Authorized Signatory (handles both formats)
    for raw_label, text_val, href in extract_section_between_headers(home_idx, "Authorized Signatory"):
        label_lower = raw_label.lower()
        if label_lower == "name" or "name of authorized" in label_lower:
            if text_val and "authorized_signatory_name" not in data:
                data["authorized_signatory_name"] = text_val
        elif label_lower == "address":
            data["authorized_signatory_address"] = text_val
        elif "photograph" in label_lower and href:
            data["authorized_signatory_photo_link"] = href
        elif href:
            data["signatory_" + to_snake(raw_label) + "_link"] = href

    # Project Members (repeating)
    members = extract_repeating_groups(home_idx,"Project Member", ["Name", "Type", "Address"])
    if members:
        data["project_members"] = json.dumps(members, ensure_ascii=False)
        data["project_members_count"] = str(len(members))

    # Project Land Owners (repeating)
    land_owners = extract_repeating_groups(home_idx,"Project Land Owner", ["Name", "Address"])
    if land_owners:
        data["land_owners"] = json.dumps(land_owners, ensure_ascii=False)

    # RERA Registration with other States
    for raw_label, text_val, href in extract_section_between_headers(home_idx, "RERA Registration"):
        snake = "rera_other_state_" + to_snake(raw_label)
        data[snake] = text_val

    # Previous Project Details (repeating) - handles both formats
    prev_projects = extract_repeating_groups(home_idx, "Previous Project", ["Project Name"])
    if not prev_projects:
        # New format uses "List of Projects Launched in Past 5 Years"
        prev_projects = extract_repeating_groups(home_idx, "Projects Launched", ["Project Name"])
    if prev_projects:
        data["previous_projects"] = json.dumps(prev_projects, ensure_ascii=False)
        data["previous_projects_count"] = str(len(prev_projects))

    # Partner Details (new format)
    partners = extract_repeating_groups(home_idx, "Partner Detail", ["Partner Name"])
    if not partners:
        partners = extract_repeating_groups(home_idx, "Partner Detail", ["Name"])
    if partners:
        data["partners"] = json.dumps(partners, ensure_ascii=False)
        data["partners_count"] = str(len(partners))
    # Also extract "Number of Partners" if present
    for raw_label, text_val, href in extract_section_between_headers(home_idx, "Partner Detail"):
        if "number of partner" in raw_label.lower() and text_val:
            data["number_of_partners"] = text_val
            break

    # ===== TAB 2: Project Details / Land Survey (#menu1) =====

    # Land Survey Details (newer format has this in menu1)
    land_survey_pairs = extract_section_between_headers(menu1_idx,"Land Survey")
    for raw_label, text_val, href in land_survey_pairs:
        snake = "land_" + to_snake(raw_label)
        if text_val:
            data[snake] = text_val
        if href:
            data[snake + "_link"] = href

    # Land Litigation Details (newer format)
    land_litigation_pairs = extract_section_between_headers(menu1_idx,"Land Litigation")
    for raw_label, text_val, href in land_litigation_pairs:
        snake = "land_litigation_" + to_snake(raw_label)
        if text_val:
            data[snake] = text_val
        if href:
            data[snake + "_link"] = href

    # Registration/Extensions table
    reg_table = []
    if menu1:
        for table in menu1.find_all("table", class_="table"):
            trs = table.find_all("tr")
            if len(trs) >= 2:
                first_row_text = clean(trs[0].get_text()).lower()
                if "registration" in first_row_text or "start date" in first_row_text:
                    headers = [clean(td.get_text()) for td in trs[0].find_all(["th", "td"])]
                    if not headers or "registration" not in " ".join(headers).lower():
                        continue
                    for tr in trs[1:]:
                        cells = [clean(td.get_text()) for td in tr.find_all("td")]
                        if len(cells) >= 3:
                            entry = {
                                "type": cells[0],
                                "start_date": cells[1],
                                "proposed_completion_date": cells[2],
                            }
                            if len(cells) >= 4:
                                link = tr.find_all("td")[3].find("a") if len(tr.find_all("td")) > 3 else None
                                if link:
                                    entry["certificate_link"] = full_url(link.get("href", ""))
                            reg_table.append(entry)
                    break
    if reg_table:
        data["registration_extensions"] = json.dumps(reg_table, ensure_ascii=False)

    # Project Details section
    project_detail_map = {
        "Project Name": "project_name_detail",
        "Project Description": "project_description",
        "Project Type": "project_type_detail",
        "Project Statu": "project_status_detail",
        "Project Status": "project_status_detail",
        "Project Start Date": "project_start_date",
        "Proposed Project Completion Date": "proposed_completion_date_detail",
        "Project End Date": "project_end_date",
        "Total Area Of Land (Sq Mtr)": "total_area_land_sqm",
        "Total Coverd Area (Sq Mtr)": "total_covered_area_sqm",
        "Total Covered Area (Sq Mtr)": "total_covered_area_sqm",
        "Total Open Area (Sq Mtr)": "total_open_area_sqm",
        "Estimated Cost of Construction (INR)": "estimated_construction_cost_inr",
        "Cost of Land (INR)": "cost_of_land_inr",
        "Total Project Cost (INR)": "total_project_cost_inr",
        "Project Addre": "project_address",
        "Project Address": "project_address",
        "District": "project_district",
        "Taluk": "project_taluk",
        "North Latitude": "north_latitude",
        "North Longitude": "north_longitude",
        "East Latitude": "east_latitude",
        "East Longitude": "east_longitude",
        "West Latitude": "west_latitude",
        "West Longitude": "west_longitude",
        "South Latitude": "south_latitude",
        "South Longitude": "south_longitude",
        "Approving Authority": "approving_authority",
        "No of Garage for Sale": "garage_for_sale_count",
        "Area of Garage for Sale (Sq Mtr)": "garage_for_sale_area_sqm",
        "No of Parking for Sale": "parking_for_sale_count",
        "Area of Parking for Sale (Sq Mtr)": "parking_for_sale_area_sqm",
    }
    for raw_label, text_val, href in extract_section_between_headers(menu1_idx,"ProjectDetails"):
        # h1 text is "ProjectDetails" (no space) due to span
        key = project_detail_map.get(raw_label)
        if key and text_val:
            data[key] = text_val
        elif not key and text_val and not href:
            extra_fields.setdefault("project_" + to_snake(raw_label), text_val)

    # Also try "Project Details" with space (for robustness)
    if "project_name_detail" not in data:
        for raw_label, text_val, href in extract_section_between_headers(menu1_idx,"Project Detail"):
            key = project_detail_map.get(raw_label)
            if key and text_val and key not in data:
                data[key] = text_val

    # Development Details (repeating inventory types)
    dev_details = extract_repeating_groups(menu1_idx,"Development", ["Type of Inventory"], exclude="transferable")
    if dev_details:
        data["development_details"] = json.dumps(dev_details, ensure_ascii=False)
        data["inventory_types_count"] = str(len(dev_details))
        total_units = 0
        for item in dev_details:
            val = item.get("no_of_inventory", "")
            try:
                total_units += int(val)
            except (ValueError, TypeError):
                pass
        if total_units > 0:
            data["total_no_of_inventory"] = str(total_units)

    # External Development Work
    ext_dev_map = {
        "Road System": "ext_road_system",
        "Water Supply": "ext_water_supply",
        "Sewege and Drainage System": "ext_sewage_drainage",
        "Sewage and Drainage System": "ext_sewage_drainage",
        "Electricity Supply Transformer And Sub Station": "ext_electricity",
        "Solid Waste Management And Disposal": "ext_solid_waste",
        "Fire Fighting facility": "ext_fire_fighting",
        "Drinking Water Facility": "ext_drinking_water",
        "Emergency Evacuation Services": "ext_emergency_evacuation",
        "Use of Renewable Energy": "ext_renewable_energy",
    }
    for raw_label, text_val, href in extract_section_between_headers(menu1_idx,"External Development"):
        key = ext_dev_map.get(raw_label)
        if key and text_val:
            data[key] = text_val

    # Bank / Escrow Account Details
    bank_map = {
        "Bank Name": "bank_name",
        "Branch": "bank_branch",
        "ifscCode": "bank_ifsc",
        "Account No.(70% Account)": "bank_account_no",
        "Account No.(30% Account)": "bank_account_no_30pct",
        "Account No.(100% Account)": "bank_account_no_100pct",
        "State": "bank_state",
        "District": "bank_district",
    }
    for raw_label, text_val, href in extract_section_between_headers(menu1_idx,"Bank"):
        key = bank_map.get(raw_label)
        if key and text_val:
            data[key] = text_val

    # Architects (repeating)
    architects = extract_repeating_groups(menu1_idx,"Architect", ["Name", "State"])
    if architects:
        data["architects"] = json.dumps(architects, ensure_ascii=False)
        data["architects_count"] = str(len(architects))

    # Structural Engineers (repeating)
    engineers = extract_repeating_groups(menu1_idx,"Structural", ["Name", "State"])
    if engineers:
        data["structural_engineers"] = json.dumps(engineers, ensure_ascii=False)
        data["structural_engineers_count"] = str(len(engineers))

    # Contractors (repeating)
    contractors = extract_repeating_groups(menu1_idx,"Contractor", ["Name", "State"])
    if contractors:
        data["contractors"] = json.dumps(contractors, ensure_ascii=False)
        data["contractors_count"] = str(len(contractors))

    # ===== TAB 3: Uploaded Documents / Project Details (#menu2) =====
    # Newer format files have project details in #menu2 instead of #menu1
    if menu2:
        # Check if this is the newer format (has "Project Details" h1 in menu2)
        menu2_has_project_details = any(
            "project" in key and "detail" in key
            for key in menu2_idx._sections
        ) if menu2_idx else False

        if menu2_has_project_details:
            # Newer format: extract project details from menu2 sections
            new_format_map = {
                "Project Name": "project_name_detail",
                "Project Description": "project_description",
                "Project Type": "project_type_detail",
                "Project Sub Type": "project_sub_type",
                "Project Status": "project_status_detail",
                "Project Statu": "project_status_detail",
                "Project Start Date": "project_start_date",
                "Proposed Completion Date": "proposed_completion_date_detail",
                "Project End Date": "project_end_date",
                "Project Address": "project_address",
                "District": "project_district",
                "Taluk": "project_taluk",
                "Pin Code": "project_pin_code",
                "Latitude": "latitude",
                "Longitude": "longitude",
                "North Schedule": "north_schedule",
                "South Schedule": "south_schedule",
                "East Schedule": "east_schedule",
                "West Schedule": "west_schedule",
                "Approving Authority": "approving_authority",
                "Approved Plan Number": "approved_plan_number",
                "Plan Approval Date": "plan_approval_date",
                "Have you applied for RERA Registration for the same Plan ?": "rera_same_plan_applied",
                "Total Area Of Land (Sq Mtr)": "total_area_land_sqm",
                "Total Area Of Land (Sq Mtr) (A1+A2)": "total_area_land_sqm",
                "Total Coverd Area (Sq Mtr)": "total_covered_area_sqm",
                "Total Coverd Area (Sq Mtr) (A2)": "total_covered_area_sqm",
                "Total Open Area (Sq Mtr)": "total_open_area_sqm",
                "Total Open Area (Sq Mtr) (A1)": "total_open_area_sqm",
                "Total Built-up Area of all the Floors (Sq Mtr)": "total_builtup_area_sqm",
                "Total Carpet Area of all the Floors (Sq Mtr)": "total_carpet_area_sqm",
                "Total Plinth Area (Sq Mtr)": "total_plinth_area_sqm",
                "Estimated Cost of Construction (INR)": "estimated_construction_cost_inr",
                "Cost of Land (INR)": "cost_of_land_inr",
                "Total Project Cost (INR)": "total_project_cost_inr",
                "Total Number of Inventories/Flats/Villas": "total_inventory_count",
                "Number of Plots": "number_of_plots",
                "Number of Towers": "number_of_towers",
                "No. of Open Parking": "open_parking_count",
                "No. of Covered Parking": "covered_parking_count",
                "No. of Garage": "garage_count",
                "Area Of Open Parking (Sq Mtr)": "open_parking_area_sqm",
                "Area Of Covered Parking (Sq Mtr)": "covered_parking_area_sqm",
                "Area of Garage (Sq Mtr)": "garage_area_sqm",
                "Source of Water": "source_of_water",
                "Local Authority": "water_local_authority",
                "Is TDR Applicable ?": "tdr_applicable",
                "FAR Sanctioned": "far_sanctioned",
                "Is there any RERA Registered Agents for this Projects ?": "has_rera_agents",
                # Ongoing status fields (appear in #menu2 in new format)
                "Extent of development carried till date": "ongoing_dev_completed",
                "Extent of development pending": "ongoing_dev_pending",
                "Total amount of money collected from allottee": "ongoing_amount_collected",
                "Total amount of money used for development of project": "ongoing_amount_used",
                "Total amount of balance maney lying with promoter": "ongoing_balance_amount",
                "Total amount of balance money lying with promoter": "ongoing_balance_amount",
                "Is Delay in the Project": "ongoing_is_delayed",
                "No of Month Delay": "ongoing_months_delay",
                "Reason For Delay": "ongoing_delay_reason",
                "Is Any Subsequent Modification in Plan": "ongoing_plan_modified",
                "Expected Completion Date": "ongoing_expected_completion",
                # Additional new format fields
                "Others": "water_source_others",
                "Sanctioning Authority": "tdr_sanctioning_authority",
                "TDR Purchase Amount (in INR)": "tdr_purchase_amount",
                "TDR Sanction Area(in Sq. M)": "tdr_sanction_area",
                "Final Release Order Number": "final_release_order_number",
                "Final Release Order Date": "final_release_order_date",
            }
            # Also handle cost fields with CA certification suffix
            cost_map = {
                "cost of land": "cost_of_land_inr",
                "cost of layout development": "cost_of_layout_development_inr",
                "total project cost": "total_project_cost_inr",
            }

            for raw_label, text_val, href in extract_label_value_pairs(menu2):
                key = new_format_map.get(raw_label)
                if key:
                    if text_val and key not in data:
                        data[key] = text_val
                    if href:
                        data[key + "_link"] = href
                    continue

                # Try cost field matching (labels have long CA suffixes)
                label_lower = raw_label.lower()
                matched_cost = False
                for cost_prefix, cost_key in cost_map.items():
                    if label_lower.startswith(cost_prefix):
                        if text_val and cost_key not in data:
                            data[cost_key] = text_val
                        matched_cost = True
                        break
                if matched_cost:
                    continue

                # Certificate/document links and remaining fields
                snake = "doc_" + to_snake(raw_label)
                if href:
                    data[snake + "_link"] = href
                if text_val and not href:
                    data[snake] = text_val

            # Extract development details from menu2 (newer format)
            if not data.get("development_details"):
                dev_details = extract_repeating_groups(menu2_idx,"Development", ["Type of Inventory"], exclude="transferable")
                if not dev_details:
                    # Newer format may use "Plot Dimension" section
                    dev_details = extract_repeating_groups(menu2_idx,"Plot Dimension", ["Plot No"])
                if dev_details:
                    data["development_details"] = json.dumps(dev_details, ensure_ascii=False)
                    data["inventory_types_count"] = str(len(dev_details))
                    total_units = 0
                    for item in dev_details:
                        val = item.get("no_of_inventory", "")
                        try:
                            total_units += int(val)
                        except (ValueError, TypeError):
                            pass
                    if total_units > 0:
                        data["total_no_of_inventory"] = str(total_units)

            # Extract professionals from menu2 sections (newer format)
            for section, field, group_start in [
                ("Architect", "architects", ["Name"]),
                ("Engineer", "structural_engineers", ["Name"]),
                ("Contractor", "contractors", ["Name"]),
                ("Chartered Accountant", "chartered_accountants", ["Name"]),
                ("Vendor", "vendors", ["Name"]),
                ("Agent", "agents", ["Name"]),
            ]:
                if not data.get(field):
                    groups = extract_repeating_groups(menu2_idx,section, group_start)
                    if groups:
                        data[field] = json.dumps(groups, ensure_ascii=False)
                        data[field + "_count"] = str(len(groups))

            # Civil Works section
            civil_pairs = extract_section_between_headers(menu2_idx,"Civil Works")
            for raw_label, text_val, href in civil_pairs:
                if text_val:
                    data["civil_" + to_snake(raw_label)] = text_val

            # Project Schedule section
            schedule_pairs = extract_section_between_headers(menu2_idx,"Project Schedule")
            for raw_label, text_val, href in schedule_pairs:
                if text_val:
                    data["schedule_" + to_snake(raw_label)] = text_val

        else:
            # Original format: #menu2 has only documents
            for raw_label, text_val, href in extract_label_value_pairs(menu2):
                snake = "doc_" + to_snake(raw_label)
                if href:
                    data[snake + "_link"] = href
                if text_val and not href:
                    data[snake] = text_val

        # Financial Documents table
        fin_tables = menu2.find_all("table", class_="table")
        for table in fin_tables:
            ths = [clean(th.get_text()) for th in table.find_all("th")]
            if any("financial" in t.lower() or "balance" in " ".join(ths).lower() for t in ths):
                fin_data = []
                for tr in table.find_all("tr")[1:]:
                    cells = tr.find_all("td")
                    if len(cells) >= 2:
                        row_label = clean(cells[0].get_text())
                        for i, cell in enumerate(cells[1:], 1):
                            year = ths[i] if i < len(ths) else f"year_{i}"
                            link = cell.find("a")
                            href_val = full_url(link.get("href", "")) if link else None
                            if href_val:
                                fin_data.append({
                                    "document": row_label,
                                    "year": year,
                                    "link": href_val,
                                })
                if fin_data:
                    data["financial_documents"] = json.dumps(fin_data, ensure_ascii=False)
                break

        # NOC table (if present)
        noc_rows = []
        for table in fin_tables:
            ths = [clean(th.get_text()) for th in table.find_all("th")]
            ths_lower = " ".join(ths).lower()
            if "noc name" in ths_lower or ("noc" in ths_lower and "validity" in ths_lower):
                for tr in table.find_all("tr")[1:]:
                    cells = tr.find_all("td")
                    if len(cells) >= len(ths):
                        row_dict = {}
                        for i, th in enumerate(ths):
                            val = clean(cells[i].get_text())
                            link = cells[i].find("a")
                            if val:
                                row_dict[to_snake(th)] = val
                            if link:
                                href_val = full_url(link.get("href", ""))
                                if href_val:
                                    row_dict[to_snake(th) + "_link"] = href_val
                        if row_dict:
                            noc_rows.append(row_dict)
                break
        if noc_rows:
            data["noc_table"] = json.dumps(noc_rows, ensure_ascii=False)

    # ===== #menu3: Cost Details / Source of Funds (new format only) =====
    menu3 = soup.find("div", id="menu3")
    if menu3:
        menu3_idx = TabIndex(menu3)
        cost_detail_map = {
            "Is TDR Applicable ?": "tdr_applicable",
            "Total Approval Cost": "total_approval_cost",
            "Amount withdrawn from the bank for the purpose of the project (INR)": "amount_withdrawn_from_bank",
            "Is there any Borrowing?": "has_borrowing",
            "Name of the Lender": "lender_name",
            "Amount Disbursed": "amount_disbursed",
            "Amount pending for disbursement from Lender": "amount_pending_disbursement",
            "Amount to be repaid to lender": "amount_to_repay_lender",
            "Is there Any Mortgage?": "has_mortgage",
            "Total Construction Cost": "total_construction_cost",
            "Total Project Cost": "menu3_total_project_cost",
        }
        for raw_label, text_val, href in extract_label_value_pairs(menu3):
            key = cost_detail_map.get(raw_label)
            if key:
                if text_val and key not in data:
                    data[key] = text_val
            elif href:
                data["cost_" + to_snake(raw_label) + "_link"] = href
            elif text_val:
                extra_fields.setdefault("cost_" + to_snake(raw_label), text_val)

        # Project Approvals table
        approval_rows = []
        for table in menu3.find_all("table", class_="table"):
            ths = [clean(th.get_text()) for th in table.find_all("th")]
            if any("particulars" in t.lower() for t in ths) and any("cost" in t.lower() for t in ths):
                for tr in table.find_all("tr")[1:]:
                    cells = [clean(td.get_text()) for td in tr.find_all("td")]
                    if len(cells) >= 3 and cells[1]:
                        approval_rows.append({
                            "item": cells[1],
                            "applicable": cells[2] if len(cells) > 2 else "",
                            "cost": cells[3] if len(cells) > 3 else "",
                        })
                break
        if approval_rows:
            data["project_approval_costs"] = json.dumps(approval_rows, ensure_ascii=False)

        # Construction Cost Details table
        construction_rows = []
        for table in menu3.find_all("table", class_="table"):
            ths = [clean(th.get_text()) for th in table.find_all("th")]
            if any("estimated" in t.lower() for t in ths) or (
                any("particulars" in t.lower() for t in ths) and "cost" not in " ".join(ths).lower()
            ):
                continue
            if any("particulars" in t.lower() for t in ths) and len(ths) == 3:
                for tr in table.find_all("tr")[1:]:
                    cells = [clean(td.get_text()) for td in tr.find_all("td")]
                    if len(cells) >= 3 and cells[1]:
                        construction_rows.append({
                            "item": cells[1],
                            "estimated_cost": cells[2] if len(cells) > 2 else "",
                        })
                if construction_rows:
                    break
        if construction_rows:
            data["construction_cost_details"] = json.dumps(construction_rows, ensure_ascii=False)

    # ===== #menu5: Documents/NOCs (new format) =====
    # In new format, #menu5 contains financial docs, project docs, NOCs, declarations
    # In old format, #menu5 has appeal/FNH details (handled later)
    if menu5:
        menu5_has_documents = any(
            "financial" in clean(h1.get_text()).lower() or "project document" in clean(h1.get_text()).lower()
            for h1 in menu5.find_all("h1")
        )
        if menu5_has_documents:
            # Extract document tables from #menu5
            for table in menu5.find_all("table", class_="table"):
                ths = [clean(th.get_text()) for th in table.find_all("th")]
                ths_lower = " ".join(ths).lower()

                # Financial documents table
                if "financial year" in ths_lower and "financial_documents" not in data:
                    fin_data = []
                    for tr in table.find_all("tr")[1:]:
                        cells = tr.find_all("td")
                        if len(cells) >= 2:
                            row_label = clean(cells[0].get_text())
                            for i, cell in enumerate(cells[1:], 1):
                                year = ths[i] if i < len(ths) else f"year_{i}"
                                link = cell.find("a")
                                href_val = full_url(link.get("href", "")) if link else None
                                if href_val:
                                    fin_data.append({
                                        "document": row_label,
                                        "year": year,
                                        "link": href_val,
                                    })
                    if fin_data:
                        data["financial_documents"] = json.dumps(fin_data, ensure_ascii=False)

                # Document tables (Project Documents, Declarations, NOCs, etc.)
                elif "document name" in ths_lower or "noc name" in ths_lower:
                    for tr in table.find_all("tr")[1:]:
                        cells = tr.find_all("td")
                        # Tables have paired columns: (name, doc, name, doc)
                        for j in range(0, len(cells) - 1, 2):
                            doc_name = clean(cells[j].get_text())
                            if not doc_name:
                                continue
                            doc_cell = cells[j + 1]
                            link = doc_cell.find("a")
                            href_val = full_url(link.get("href", "")) if link else None
                            snake = "doc_" + to_snake(doc_name)
                            if href_val:
                                data[snake + "_link"] = href_val
                            doc_text = clean(doc_cell.get_text())
                            if doc_text and not href_val:
                                data[snake] = doc_text

                # Other Documents table (SlNo, Document Name, Document)
                elif "slno" in ths_lower or "sl no" in ths_lower.replace(".", ""):
                    for tr in table.find_all("tr")[1:]:
                        cells = tr.find_all("td")
                        if len(cells) >= 3:
                            doc_name = clean(cells[1].get_text())
                            if not doc_name:
                                continue
                            link = cells[2].find("a") if len(cells) > 2 else None
                            href_val = full_url(link.get("href", "")) if link else None
                            if href_val:
                                data["doc_" + to_snake(doc_name) + "_link"] = href_val

    # ===== TAB 4: Enquired Documents / Bank Details (#menu4) =====
    # Newer format has bank details in menu4
    if menu4 and not data.get("bank_name"):
        bank_map_v2 = {
            "Bank Name": "bank_name",
            "Branch": "bank_branch",
            "IFSC Code": "bank_ifsc",
            "ifscCode": "bank_ifsc",
            "Account No.(70% Account)": "bank_account_no",
            "Account No.(30% Account)": "bank_account_no_30pct",
            "Account No.(100% Account)": "bank_account_no_100pct",
            "Pin Code": "bank_pin_code",
            "State": "bank_state",
            "District": "bank_district",
        }
        for raw_label, text_val, href in extract_section_between_headers(menu4_idx,"Bank"):
            key = bank_map_v2.get(raw_label)
            if key and text_val:
                data[key] = text_val

    enquired_rows = extract_table_rows(menu4, "Document Name") if menu4 else []
    if enquired_rows:
        data["enquired_documents"] = json.dumps(enquired_rows, ensure_ascii=False)
        data["enquired_documents_count"] = str(len(enquired_rows))

    # ===== Appeal / FNH Details (#menu5 in old format, or separate tab) =====
    # In new format, menu5 has documents (handled above), appeals are elsewhere
    appeal_tab = menu5 if menu5 and not any(
        "financial" in clean(h1.get_text()).lower() for h1 in menu5.find_all("h1")
    ) else soup.find("div", id="menu6")
    if appeal_tab:
        appeal_pairs = extract_label_value_pairs(appeal_tab)
        appeal_entries = []
        current_appeal: dict = {}
        for raw_label, text_val, href in appeal_pairs:
            if raw_label.lower() in ("appeal date", "name") and current_appeal:
                appeal_entries.append(current_appeal)
                current_appeal = {}
            snake = to_snake(raw_label)
            if text_val:
                current_appeal[snake] = text_val
            if href:
                current_appeal[snake + "_link"] = href
        if current_appeal:
            appeal_entries.append(current_appeal)
        if appeal_entries:
            data["appeals"] = json.dumps(appeal_entries, ensure_ascii=False)
            data["appeals_count"] = str(len(appeal_entries))

    # ===== Complaints (count only) =====
    for comp_tab_id in ["menu-comp", "menu-comp2"]:
        comp_tab = soup.find("div", id=comp_tab_id)
        if comp_tab:
            comp_tables = comp_tab.find_all("table")
            for table in comp_tables:
                rows = table.find_all("tr")[1:]  # skip header
                count = len(rows)
                if comp_tab_id == "menu-comp":
                    data["complaints_on_promoter_count"] = str(count)
                else:
                    data["complaints_on_project_count"] = str(count)

    # ===== Modification of Plan (#modPlan) =====
    if mod_plan:
        mod_pairs = extract_label_value_pairs(mod_plan)
        # Handle repeating inventory groups (Type of Inventory/No of Inventory/etc.)
        mod_inventory: list[dict] = []
        mod_inv_current: dict = {}
        inventory_fields = {"type of inventory", "no of inventory", "carpet area", "area of exclusive"}
        for raw_label, text_val, href in mod_pairs:
            label_lower = raw_label.lower()
            is_inventory = any(f in label_lower for f in inventory_fields)
            if is_inventory:
                if "type of inventory" in label_lower:
                    if mod_inv_current:
                        mod_inventory.append(mod_inv_current)
                    mod_inv_current = {}
                snake = to_snake(raw_label)
                if text_val:
                    mod_inv_current[snake] = text_val
            else:
                snake = "mod_" + to_snake(raw_label)
                if text_val:
                    data[snake] = text_val
                if href:
                    data[snake + "_link"] = href
        if mod_inv_current:
            mod_inventory.append(mod_inv_current)
        if mod_inventory:
            data["mod_development_details"] = json.dumps(mod_inventory, ensure_ascii=False)

        # Modification comparison table
        for table in mod_plan.find_all("table", class_="table"):
            ths = [clean(th.get_text()) for th in table.find_all("th")]
            if any("registered" in t.lower() for t in ths):
                mod_comparison = []
                for tr in table.find_all("tr")[1:]:
                    cells = [clean(td.get_text()) for td in tr.find_all("td")]
                    if len(cells) >= 2 and cells[0]:
                        mod_comparison.append({
                            "field": cells[0],
                            "registered_plan": cells[1] if len(cells) > 1 else "",
                            "modified_plan": cells[2] if len(cells) > 2 else "",
                        })
                if mod_comparison:
                    data["mod_comparison"] = json.dumps(mod_comparison, ensure_ascii=False)
                break

    # ===== Project Extension (#extPlan) =====
    if ext_plan:
        ext_map = {
            "Extension Applied On": "ext_applied_on",
            "Extension Approved On": "ext_approved_on",
            "Extension Registration Number": "ext_registration_number",
            "Proposed Project End Date at the time of registration": "ext_proposed_end_date_at_reg",
            "Project End Date provided under Section 6": "ext_end_date_section_6",
            "whether 2/3rd concern from the allottees has taken?": "ext_two_thirds_consent",
            "Whether any compensation is provided for the Buyer?": "ext_buyer_compensation",
        }
        ext_pairs = extract_label_value_pairs(ext_plan)
        for raw_label, text_val, href in ext_pairs:
            key = ext_map.get(raw_label)
            if key and text_val:
                data[key] = text_val
            elif text_val or href:
                snake = "ext_" + to_snake(raw_label)
                if text_val:
                    data[snake] = text_val
                if href:
                    data[snake + "_link"] = href

        # Extension delay reasons table
        delay_rows = extract_table_rows(ext_plan, "Delay Reason")
        if delay_rows:
            data["ext_delay_reasons"] = json.dumps(delay_rows, ensure_ascii=False)

    # ===== Completion Tab (#completion) =====
    if completion:
        # Check if promoter applied for completion
        for h1 in completion.find_all("h1"):
            h1_text = clean(h1.get_text())
            if "applied for completion" in h1_text.lower():
                data["completion_applied_text"] = h1_text
                break

        comp_map = {
            "Project Start Date": "comp_start_date",
            "Project End Date": "comp_end_date",
            "If any extension of time has been granted": "comp_extension_granted",
            "Cost of land": "comp_cost_of_land",
            "Cost of construction": "comp_cost_of_construction",
            "Total project cost": "comp_total_project_cost",
            "Total amount collected from buyers": "comp_amount_collected",
            "Total amount spent for completion of the project": "comp_amount_spent",
            "Balance amount with the promoter": "comp_balance_amount",
            "Whether any loan has been raised": "comp_loan_raised",
            "Total number of Flats/Apartments of the Project": "comp_total_units",
            "Total number of Flats/Apartments sold": "comp_units_sold",
            "Total number of Flats/Apartments Unsold": "comp_units_unsold",
            "Whether the project has been completed within the stipulated Period?": "comp_completed_on_time",
            "Whether there is any Change in inventory list or specification?": "comp_inventory_changed",
            "As built drawing approved by the planning Authority": "comp_as_built_drawing_approved",
            "Occupancy certificate received?": "comp_oc_received",
            "Occupancy certificate received date": "comp_oc_date",
        }
        comp_pairs = extract_label_value_pairs(completion)
        # Track repeating groups (Name/Approval Date/Document pattern)
        comp_repeating: list[dict] = []
        comp_current: dict = {}
        for raw_label, text_val, href in comp_pairs:
            key = comp_map.get(raw_label)
            if key:
                if text_val:
                    data[key] = text_val
                if href:
                    data[key + "_link"] = href
            elif raw_label == "Name":
                # Start of a repeating completion document group
                if comp_current:
                    comp_repeating.append(comp_current)
                comp_current = {"name": text_val}
            elif raw_label == "Approval Date" and comp_current:
                comp_current["approval_date"] = text_val
            elif raw_label == "Document" and comp_current:
                if text_val:
                    comp_current["document"] = text_val
                if href:
                    comp_current["document_link"] = href
            elif text_val or href:
                snake = "comp_" + to_snake(raw_label)
                if text_val:
                    data[snake] = text_val
                if href:
                    data[snake + "_link"] = href
        if comp_current:
            comp_repeating.append(comp_current)
        if comp_repeating:
            data["comp_documents"] = json.dumps(comp_repeating, ensure_ascii=False)

    # ===== Project Ongoing Status (sometimes present in #home or #menu1) =====
    ongoing_map = {
        "Extent of development carried till date": "ongoing_dev_completed",
        "Extent of development pending": "ongoing_dev_pending",
        "Expected Completion Date": "ongoing_expected_completion",
        "Is Delay in the Project": "ongoing_is_delayed",
        "No of Month Delay": "ongoing_months_delay",
        "Reason For Delay": "ongoing_delay_reason",
        "Is Any Subsequent Modification in Plan": "ongoing_plan_modified",
        "Total amount of money collected from allottee": "ongoing_amount_collected",
        "Total amount of money used for development of project": "ongoing_amount_used",
        "Total amount of balance maney lying with promoter": "ongoing_balance_amount",
    }
    # Search in #home and #menu1 (the two tabs where it appears)
    for search_tab in [home_idx, menu1_idx]:
        ongoing_pairs = extract_section_between_headers(search_tab, "Ongoing")
        if ongoing_pairs:
            for raw_label, text_val, href in ongoing_pairs:
                key = ongoing_map.get(raw_label)
                if key:
                    if text_val:
                        data[key] = text_val
                    if href:
                        data[key + "_link"] = href
                elif text_val:
                    data["ongoing_" + to_snake(raw_label)] = text_val
            break

    if extra_fields:
        data["extra_fields"] = json.dumps(extra_fields, ensure_ascii=False)

    return data


# ---------------------------------------------------------------------------
# District listing extraction
# ---------------------------------------------------------------------------

DISTRICT_HEADER_MAP = {
    "ACKNOWLEDGEMENT NO": "acknowledgement_number",
    "REGISTRATION NO": "registration_number",
    "PROMOTER NAME": "promoter_name",
    "PROJECT NAME": "project_name",
    "STATUS": "status",
    "DISTRICT": "district",
    "TALUK": "taluk",
    "PROJECT TYPE": "project_type",
    "APPROVED ON": "approved_on",
    "PROPOSED COMPLETION DATE": "proposed_completion_date",
    "PROPOSED COMPLETION DATE AT THE TIME OF REGISTRATION": "proposed_completion_date_at_registration",
    "PROPOSED COMPLETION DATE AT TIME OF REGISTRATION": "proposed_completion_date_at_registration",
    "COVID-19 EXTENSION DATE": "covid_19_extension_date",
    "SECTION 6 EXTENSION DATE": "section_6_extension_date",
    "FURTHER EXTENSION DATE": "further_extension_date",
    "FURTHER EXTENSION ORDER": "further_extension_order",
    "FURTHER EXTENSION ORDERS": "further_extension_order",
    "COMPLAINTS / LITIGATION": "complaints_litigation",
}

DISTRICT_LINK_HEADERS = {"Certificate", "Covid Certificate", "Renewed Certificate"}


def extract_district_data(raw_dir: Path) -> dict[str, dict]:
    district_dir = raw_dir / "district"
    if not district_dir.exists():
        return {}

    district_data: dict[str, dict] = {}
    for district_file in sorted(district_dir.glob("*.html")):
        try:
            soup = BeautifulSoup(
                district_file.read_text(encoding="utf-8", errors="ignore"), PARSER
            )
            table = soup.find("table")
            if not table:
                continue

            header_row = table.find("tr")
            if not header_row:
                continue

            headers = [clean(th.get_text()) for th in header_row.find_all(["th", "td"])]

            col_map: dict[int, tuple[str, bool]] = {}
            view_idx = None

            for i, h in enumerate(headers):
                h_upper = h.upper().strip()
                if "VIEW" in h_upper:
                    view_idx = i
                    continue
                if h.strip() in DISTRICT_LINK_HEADERS:
                    field = to_snake(h.strip()) + "_link"
                    col_map[i] = (field, True)
                    continue
                for key, field_name in DISTRICT_HEADER_MAP.items():
                    if key == h_upper or key in h_upper:
                        col_map[i] = (field_name, False)
                        break

            for row in table.find_all("tr")[1:]:
                cells = row.find_all(["td", "th"])
                if len(cells) < 3:
                    continue

                project_id = None
                if view_idx is not None and view_idx < len(cells):
                    link = cells[view_idx].find(
                        "a", {"onclick": lambda x: x and "showFileApplicationPreview" in x}
                    )
                    if link:
                        project_id = link.get("id", "").strip()

                if not project_id or not project_id.isdigit():
                    continue

                project_data: dict = {}
                for col_idx, (field_name, is_link) in col_map.items():
                    if col_idx >= len(cells):
                        continue
                    cell = cells[col_idx]
                    if is_link:
                        a = cell.find("a")
                        if a:
                            href = a.get("href", "")
                            if href:
                                project_data[field_name] = full_url(href)
                    else:
                        val = clean(cell.get_text())
                        if val:
                            project_data[field_name] = val

                district_data[project_id] = project_data

        except Exception as e:
            logger.error(f"Error processing {district_file}: {e}")

    logger.info(f"Extracted district data for {len(district_data)} projects")
    return district_data


# ---------------------------------------------------------------------------
# Column ordering and output
# ---------------------------------------------------------------------------

COLUMN_ORDER = [
    # === 1. Core identifiers & status ===
    "project_id",
    "source_fetched_date",
    "ack_number",
    "reg_number",
    "project_name",
    "promoter_name",
    "status",
    "district",
    "taluk",
    "project_type",
    "project_sub_type",

    # === 2. Key dates ===
    "registration_date",
    "project_start_date",
    "proposed_completion_date",
    "original_completion_date",
    "project_completion_date",
    "project_end_date",
    "covid_19_extension_date",
    "section_6_extension_date",
    "further_extension_date",
    "plan_approval_date",

    # === 3. Project details ===
    "project_name_full",
    "project_description",
    "project_type_full",
    "project_status",
    "project_address",
    "project_district",
    "project_taluk",
    "project_pin_code",
    "approving_authority",
    "approved_plan_number",

    # === 4. Areas & costs ===
    "land_area_sqm",
    "covered_area_sqm",
    "open_area_sqm",
    "builtup_area_sqm",
    "carpet_area_sqm",
    "plinth_area_sqm",
    "total_project_cost",
    "construction_cost_estimated",
    "construction_cost_actual",
    "land_cost",
    "cost_of_layout_development_inr",
    "approval_cost",
    "menu3_total_project_cost",

    # === 5. Inventory / units ===
    "development_details",
    "num_inventory_types",
    "total_units",
    "total_units_from_listing",
    "number_of_towers",
    "number_of_plots",
    "far_sanctioned",

    # === 6. Parking & garages ===
    "garages_for_sale",
    "garage_area_sqm",
    "garage_count",
    "parkings_for_sale",
    "parking_area_sqm",
    "open_parking_count",
    "open_parking_area_sqm",
    "covered_parking_count",
    "covered_parking_area_sqm",

    # === 7. Location / coordinates ===
    "latitude",
    "longitude",
    "north_latitude",
    "north_longitude",
    "east_latitude",
    "east_longitude",
    "south_latitude",
    "south_longitude",
    "west_latitude",
    "west_longitude",
    "north_schedule",
    "east_schedule",
    "south_schedule",
    "west_schedule",

    # === 8. Land details ===
    "land_number_of_survey_nocmc_nocts_nopid_no",
    "land_litigation_is_there_any_litigations_on_landpropertykhatha",
    "land_litigation_affidavit_annexure_49",
    "land_litigation_affidavit_annexure_49_link",
    "source_of_water",
    "water_source_others",
    "water_local_authority",

    # === 9. TDR ===
    "tdr_applicable",
    "tdr_purchase_amount",
    "tdr_sanction_area",
    "tdr_sanctioning_authority",

    # === 10. Promoter ===
    "promoter_name_detail",
    "promoter_type",
    "promoter_legal_name",
    "promoter_trade_name",
    "promoter_pan",
    "promoter_gstin",
    "promoter_company_reg_number",
    "promoter_address",
    "promoter_district",
    "promoter_taluk",
    "promoter_state",
    "promoter_pin_code",
    "promoter_objectives",
    "promoter_website",
    "promoter_website_link",
    "promoter_certificate",
    "promoter_certificate_link",
    "promoter_photograph_link",
    "promoter_registration_certificate_annexure_1_link",
    "promoter_pan_card_annexure_2_link",
    "promoter_gst_certificate_annexure_3_link",
    "promoter_address_proof_annexure_4_link",
    "promoter_memorandum_of_association_annexure_15_link",
    "promoter_article_of_association_annexure_16_link",

    # === 11. Authorized signatory ===
    "signatory_name",
    "signatory_address",
    "signatory_photo_link",
    "signatory_board_resolution_link",
    "signatory_pan_card_link",

    # === 12. Stakeholders (JSON arrays) ===
    "project_members",
    "project_members_count",
    "partners",
    "partners_count",
    "number_of_partners",
    "land_owners",
    "previous_projects",
    "previous_projects_count",

    # === 13. Professionals (JSON arrays) ===
    "architects",
    "architects_count",
    "structural_engineers",
    "structural_engineers_count",
    "contractors",
    "contractors_count",
    "chartered_accountants",
    "chartered_accountants_count",
    "agents",
    "agents_count",
    "has_rera_agents",

    # === 14. External infrastructure ===
    "infra_road",
    "infra_water_supply",
    "infra_sewage_drainage",
    "infra_electricity",
    "infra_solid_waste",
    "infra_fire_fighting",
    "infra_drinking_water",
    "infra_emergency_evacuation",
    "infra_renewable_energy",

    # === 15. Bank / escrow ===
    "bank_name",
    "bank_branch",
    "bank_ifsc",
    "bank_account_number",
    "bank_account_no_30pct",
    "bank_account_no_100pct",
    "bank_state",
    "bank_district",
    "bank_pin_code",

    # === 16. Finance / borrowing ===
    "has_borrowing",
    "has_mortgage",
    "lender_name",
    "amount_disbursed",
    "amount_pending_disbursement",
    "amount_to_repay_lender",
    "amount_withdrawn_from_bank",
    "source_of_funds",
    "project_approval_costs",
    "financial_documents",

    # === 17. Registration history ===
    "registration_extensions",
    "certificate_link",
    "covid_certificate_link",
    "renewed_certificate_link",
    "further_extension_order_link",

    # === 18. RERA cross-state ===
    "rera_other_state_registered",
    "rera_other_state_revoked",
    "rera_other_state_cert_number",
    "rera_other_state_revoke_reason",
    "rera_same_plan_applied_elsewhere",

    # === 19. Complaints & appeals ===
    "has_complaints",
    "complaints_against_promoter",
    "complaints_against_project",
    "appeals",
    "appeals_count",

    # === 20. Ongoing project status ===
    "ongoing_work_completed_pct",
    "ongoing_work_pending_pct",
    "ongoing_expected_completion_date",
    "ongoing_delayed",
    "ongoing_delay_months",
    "ongoing_delay_reason",
    "ongoing_plan_modified",
    "ongoing_total_collected",
    "ongoing_total_spent",
    "ongoing_balance",
    "ongoing_professional_cert",

    # === 21. Modification of plan ===
    "modification_comparison",
    "modification_inventory",
    "mod_plan_description",
    "mod_ongoing_details",
    "mod_ongoing_details_link",
    "mod_work_carried_out",
    "mod_elevation_changes",
    "mod_elevation_changes_link",
    "mod_amount_collected",
    "mod_amount_spent",
    "mod_balance_amount",
    "mod_modification_applied_on",
    "mod_modification_approved_on",
    "mod_modified_plan_applied_date",
    "mod_modified_plan_approved_date",
    "mod_approved_plan",
    "mod_approved_plan_link",
    "mod_modified_plan_details_site_plan_floor_plans_plan_licence_letter",
    "mod_modified_plan_details_site_plan_floor_plans_plan_licence_letter_link",
    "mod_architect_certificate",
    "mod_architect_certificate_link",
    "mod_engineer_certificate",
    "mod_engineer_certificate_link",
    "mod_chartered_accountant_certificate",
    "mod_chartered_accountant_certificate_link",
    "mod_structural_engineer_certificate_for_stability_of_structure",
    "mod_structural_engineer_certificate_for_stability_of_structure_link",
    "mod_consent_letter",
    "mod_consent_letter_link",
    "mod_notarized_affidavit",
    "mod_notarized_affidavit_link",
    "mod_list_of_allottees",
    "mod_list_of_allottees_link",
    "mod_list_of_complaints",
    "mod_list_of_complaints_link",
    "mod_list_of_pending_litigations",
    "mod_list_of_pending_litigations_link",
    "mod_extend_of_the_work_pending_of_registered_project",
    "mod_noc",
    "mod_document_1",
    "mod_document_1_link",
    "mod_document_2",
    "mod_document_2_link",
    "mod_document_3",
    "mod_document_3_link",
    "mod_document_4",
    "mod_document_4_link",
    "mod_document_5",
    "mod_document_5_link",
    "mod_document_6",
    "mod_document_6_link",
    "mod_document_7",
    "mod_document_7_link",
    "mod_document_8",
    "mod_document_8_link",
    "mod_document_9",
    "mod_document_9_link",
    "mod_document_10",
    "mod_document_10_link",

    # === 22. Extension details ===
    "ext_applied_on",
    "ext_approved_on",
    "ext_registration_number",
    "ext_proposed_end_date_at_reg",
    "ext_end_date_section_6",
    "ext_two_thirds_consent",
    "ext_buyer_compensation",
    "ext_sold_unsold_details",
    "ext_sold_unsold_details_link",
    "ext_architect_completed_work_cert",
    "ext_architect_completed_work_cert_link",
    "ext_architect_pending_work_cert",
    "ext_architect_pending_work_cert_link",
    "ext_engineer_certificate_for_pending_work_completion_schedule",
    "ext_engineer_certificate_for_pending_work_completion_schedule_link",
    "ext_ca_funds_utilization_cert",
    "ext_ca_funds_utilization_cert_link",
    "ext_ca_funds_required_cert",
    "ext_ca_funds_required_cert_link",
    "ext_affidavit",
    "ext_affidavit_link",
    "ext_allottee_consent_letter",
    "ext_allottee_consent_letter_link",
    "ext_latest_encumbrance_certificate",
    "ext_latest_encumbrance_certificate_link",
    "ext_project_photograph",
    "ext_project_photograph_link",
    "ext_relevant_documents",
    "ext_relevant_documents_link",
    "ext_document_name",
    "ext_document_1",
    "ext_document_1_link",
    "ext_document_2",
    "ext_document_2_link",
    "ext_document_3",
    "ext_document_3_link",
    "ext_document_4",
    "ext_document_4_link",
    "ext_document_5",
    "ext_document_5_link",
    "ext_document_6",
    "ext_document_6_link",
    "ext_document_7",
    "ext_document_7_link",
    "ext_document_8",
    "ext_document_8_link",
    "ext_document_9",
    "ext_document_9_link",
    "ext_document_10",
    "ext_document_10_link",
    "ext_document_11",
    "ext_document_11_link",
    "ext_document_12",
    "ext_document_12_link",
    "ext_document_13",
    "ext_document_13_link",
    "ext_document_14",
    "ext_document_14_link",
    "ext_document_15",
    "ext_document_15_link",
    "ext_document_16",
    "ext_document_16_link",
    "ext_document_17",
    "ext_document_17_link",
    "ext_document_18",
    "ext_document_18_link",
    "ext_document_19",
    "ext_document_19_link",
    "ext_document_20",
    "ext_document_20_link",
    "ext_document_21",
    "ext_document_21_link",
    "ext_document_22",
    "ext_document_22_link",
    "ext_document_23",
    "ext_document_23_link",
    "ext_document_24",
    "ext_document_24_link",
    "ext_document_25",
    "ext_document_25_link",
    "ext_document_26",
    "ext_document_26_link",
    "ext_document_27",
    "ext_document_27_link",
    "ext_document_28",
    "ext_document_28_link",
    "ext_document_29",
    "ext_document_29_link",
    "ext_document_30",
    "ext_document_30_link",
    "ext_document_31",
    "ext_document_31_link",
    "ext_document_32",
    "ext_document_32_link",
    "ext_document_33",
    "ext_document_33_link",
    "ext_document_34",
    "ext_document_34_link",

    # === 23. Completion ===
    "completion_applied_text",
    "completion_total_units",
    "completion_units_sold",
    "completion_units_unsold",
    "completion_amount_collected",
    "completion_amount_spent",
    "completion_balance_amount",
    "completion_inventory_changed",
    "completion_inventory_has_changes",
    "completion_inventory_change_details",
    "completion_inventory_change_details_link",
    "completion_inventory_change_copy",
    "completion_inventory_change_copy_link",
    "completion_as_built_approved",
    "completion_documents",
    "comp_completed_on_time",
    "comp_start_date",
    "comp_end_date",
    "comp_extended_from_date",
    "comp_extended_end_date",
    "comp_extension_granted",
    "comp_oc_received",
    "comp_oc_date",
    "comp_occupancy_certificate",
    "comp_occupancy_certificate_link",
    "comp_completion_certificate",
    "comp_completion_certificate_link",
    "comp_total_cost",
    "comp_total_project_cost",
    "comp_cost_of_construction",
    "comp_cost_of_land",
    "comp_total_amount_collected_from_buyers",
    "comp_total_amount_spent_on_project_for_completion_of_the_project",
    "comp_total_no_of_sites_of_project",
    "comp_total_no_of_sites_sold",
    "comp_total_no_of_sites_unsold",
    "comp_loan_raised",
    "comp_loan_raised_document",
    "comp_loan_raised_document_link",
    "comp_delay_reason",
    "comp_delay_reason_link",
    "completion_promoter_affidavit",
    "completion_promoter_affidavit_link",
    "completion_promoter_declaration",
    "completion_promoter_declaration_link",
    "completion_architect_cert_form5",
    "completion_architect_cert_form5_link",
    "completion_architect_cert_form5_alt",
    "completion_architect_cert_form5_alt_link",
    "completion_ca_cert_form4",
    "completion_ca_cert_form4_link",
    "completion_ca_cert_form4_alt",
    "completion_ca_cert_form4_alt_link",
    "comp_engineers_certificate_form6",
    "comp_engineers_certificate_form6_link",
    "comp_final_plan_technical_sanction_letter",
    "comp_final_plan_technical_sanction_letter_link",
    "comp_final_layout_plan_sanctioned",
    "comp_final_layout_plan_sanctioned_link",
    "comp_stability_certificate",
    "comp_stability_certificate_link",
    "comp_consent_for_operation_issued_by_kspcb",
    "comp_consent_for_operation_issued_by_kspcb_link",
    "completion_power_supply_cert",
    "completion_power_supply_cert_link",
    "completion_water_supply_cert",
    "completion_water_supply_cert_link",
    "completion_road_cert",
    "completion_road_cert_link",
    "completion_escom_power_sanction",
    "completion_escom_power_sanction_link",
    "completion_kspcb_stp_cert",
    "completion_kspcb_stp_cert_link",
    "completion_lift_operation_cert",
    "completion_lift_operation_cert_link",
    "completion_horticulture_cert",
    "completion_horticulture_cert_link",
    "completion_transformer_erected",
    "completion_transformer_erected_link",
    "completion_water_drainage_desc",
    "completion_water_drainage_desc_link",
    "completion_water_sanitary_sanction",
    "completion_water_sanitary_sanction_link",
    "completion_road_cutting_permission",
    "completion_road_cutting_permission_link",
    "completion_external_infra_details",
    "completion_external_infra_details_link",
    "completion_common_area_handover",
    "completion_common_area_handover_link",
    "completion_civic_handover",
    "completion_civic_handover_link",
    "completion_land_share_handover",
    "completion_land_share_handover_link",
    "comp_relinquishment_deed_executed_handed_over_details",
    "comp_relinquishment_deed_executed_handed_over_details_link",
    "comp_site_release_order_copies1st2nd_phase_and_final_release_order",
    "comp_site_release_order_copies1st2nd_phase_and_final_release_order_link",
    "comp_noc_issued_by_the_fire_force_department_after_completion_of_work",
    "comp_noc_issued_by_the_fire_force_department_after_completion_of_work_link",
    "comp_photo_1",
    "comp_photo_1_link",
    "comp_photo_2",
    "comp_photo_2_link",
    "comp_photo_3",
    "comp_photo_3_link",
    "comp_photo_4",
    "comp_photo_4_link",
    "final_release_order_date",
    "final_release_order_number",

    # === 24. Cost certificates ===
    "cost_certificate_issued_by_architect_annexure_58_link",
    "cost_certificate_issued_by_ca_annexure_59_link",
    "cost_certificate_issued_by_engineer_annexure_57_link",
    "cost_certificate_from_chartered_account_annexure_55_link",
    "cost_certificate_from_chartered_account_annexure_56_link",
    "cost_tdr_purchase_deed_sale_deed_annexure_54_link",

    # === 25. Enquired documents ===
    "enquired_documents",
    "enquired_documents_count",

    # === 26. Header cross-check fields ===
    "page_project_name",
    "page_ack_number",
    "page_reg_number",

    # === 27. Consolidated document buckets (JSON) ===
    "documents",
    "extension_documents",
    "modification_documents",
    "completion_certificates",
    "extra_fields",

    # === 27b. Uploaded documents (named, legacy — folded into `documents`) ===
    "doc_pan_card_link",
    "doc_title_deed_link",
    "doc_approved_layout_plan_link",
    "doc_approved_layout_plan_annexure_70_link",
    "doc_approved_buildingplotting_plan_link",
    "doc_approved_buildingplotting_plan_annexure_71_link",
    "doc_approved_section_of_buildinginfrastructure_plan_of_plotting_link",
    "doc_approved_section_of_buildinginfrastructure_plan_of_plotting_annexure_76_link",
    "doc_area_development_plan_of_project_area_link",
    "doc_area_development_plan_of_project_area_annexure_77_link",
    "doc_existing_layout_plan_link",
    "doc_existing_layout_plan_annexure_72_link",
    "doc_existing_section_plan_and_specification_link",
    "doc_existing_section_plan_and_specification_annexure_73_link",
    "doc_sectional_drawing_link",
    "doc_sectional_drawing_74_link",
    "doc_sectional_drawing_82_link",
    "doc_structural_safety_cert_link",
    "doc_structural_safety_78_link",
    "doc_structural_safety_83_link",
    "doc_brochure_of_current_project_link",
    "doc_brochure_annexure_89_link",
    "doc_brochure_annexure_85_link",
    "doc_project_specification_link",
    "doc_project_specifications_annexure_75_link",
    "doc_project_specifications_annexure_84_link",
    "doc_project_photo_uploaded_link",
    "doc_commencement_certificate_link",
    "doc_commencement_certificate_annexure_67_link",
    "doc_commencement_certificate_annexure_80_link",
    "doc_encumbrance_certificate_link",
    "doc_land_documents_and_location_link",
    "doc_joint_development_agreement_link",
    "doc_collaboration_agreement_link",
    "doc_proforma_of_agreement_for_sale_link",
    "doc_proforma_of_agreement_for_sale_annexure_86_link",
    "doc_proforma_of_agreement_for_sale_annexure_87_link",
    "doc_performa_of_allotment_letter_link",
    "doc_proforma_of_allotment_letter_annexure_87_link",
    "doc_proforma_of_allotment_letter_annexure_88_link",
    "doc_proforma_for_sale_deed_link",
    "doc_proforma_for_sale_deed_annexure_88_link",
    "doc_declaration_form_b_link",
    "doc_declaration_form_b_annexure_89_link",
    "doc_declaration_form_b_annexure_90_link",
    "doc_section_31_notarized_affidavit_link",
    "doc_section_31_notarized_affidavit_annexure_90_link",
    "doc_section_31_notarized_affidavit_annexure_91_link",
    "doc_jd_affidavit_cum_declaration_link",
    "doc_jd_affidavit_cum_declaration_annexure_91_link",
    "doc_jd_affidavit_cum_declaration_annexure_92_link",
    "doc_relinquishment_deed_link",
    "doc_relinquishment_deed_annexure_110_link",
    "doc_relinquishment_deed_annexure_86_link",
    "doc_advocate_search_report_link",
    "doc_advocate_search_report_annexure_79_link",
    "doc_advocate_search_report_annexure_92_link",
    "doc_any_other_document_rightstitleinterestname_link",
    "doc_any_other_document_rightstitleinterestname_annexure_85_link",
    "doc_self_attested_pan_card_annexure_66_link",
    "doc_change_of_land_use_link",
    "doc_change_of_land_use_annexure_82_link",
    "doc_conversion_certificate_under_sec_95_of_the_klr_act_1961_link",
    "doc_conversion_certificate_under_section_95_of_the_klr_act_1964_annexure_84_link",
    "doc_urban_land_ceiling_link",
    "doc_urban_land_ceiling_annexure_80_link",
    "doc_utilisation_certificate_link",
    "doc_utilisation_certificate_annexure_108_link",
    "doc_transfer_of_development_rights_certificate_link",
    "doc_transfer_of_development_rights_certificate_annexure_109_link",
    "doc_tdr_purchase_deed_sale_deed_annexure_54_link",
    "doc_approval_layout_order_technical_sanction_letter_annexure_76_link",
    "doc_approved_layout_plandemarcation_plan_annexure_77_link",
    "doc_approved_building_plan_annexure_81_link",
    "doc_electricity_permission_letter_annexure_68_link",
    "doc_water_permission_letter_annexure_69_link",
    "doc_certificate_issued_by_ca_form_1_annexure_59_link",
    "doc_certificate_issued_by_architect_form_2_annexure_60_link",
    "doc_certificate_issued_by_engineer_form_3_annexure_60_link",
    "doc_certificate_issued_by_engineer_form_3_annexure_61_link",
    "doc_form_4cc_issued_by_ca_annexure_93_link",
    "doc_form_6cc_issued_by_engineer_annexure_94_link",
    "doc_final_approved_layout_plan_annexure_79_link",
    "doc_final_release_order_annexure_78_link",
    "doc_final_release_orderannexure78_link",
    # NOCs
    "doc_approvalnoc_under_sec_14_of_the_ktcp_act_link",
    "doc_approvalnoc_under_section_14_of_the_ktcp_act_annexure_96_link",
    "doc_approvalnoc_under_section_109_of_klr_act_1961_annexure_95_link",
    "doc_all_nocs_from_authority_link",
    "doc_bescom_link",
    "doc_bwssb_link",
    "doc_airport_authority_of_india_link",
    "doc_airport_authority_of_india_annexure_98_link",
    "doc_airport_authority_of_india_annexure_100_link",
    "doc_bangalore_urban_arts_commission_link",
    "doc_bangalore_urban_arts_commission_annexure_105_link",
    "doc_bmrcl_link",
    "doc_bmrcl_annexure_103_link",
    "doc_bsnl_link",
    "doc_bsnl_annexure_101_link",
    "doc_coastal_regulation_zone_authority_link",
    "doc_coastal_regulation_zone_authority_annexure_107_link",
    "doc_dist_magistrate_link",
    "doc_district_magistrate_annexure_83_link",
    "doc_escomelectricity_annexure_93_link",
    "doc_escomelectricity_annexure_95_link",
    "doc_fire_force_department_link",
    "doc_fire_force_department_annexure_97_link",
    "doc_fire_force_department_annexure_99_link",
    "doc_inspector_of_factories_controller_of_explosives_railways_link",
    "doc_inspector_of_factories_controller_of_explosives_railways_annexure_106_link",
    "doc_kspcb_link",
    "doc_kspcb_annexure_97_link",
    "doc_kspcb_annexure_99_link",
    "doc_kwssbwater_annexure_94_link",
    "doc_kwssbwater_annexure_96_link",
    "doc_lift_authorities_link",
    "doc_lift_authorities_annexure_102_link",
    "doc_noc_in_case_of_building_proposals_abutting_to_neighbouring_properties_link",
    "doc_noc_neighbouring_properties_link",
    "doc_noc_for_water_annexure_96_link",
    "doc_noc_from_escoms_annexure_95_link",
    "doc_seiaa_link",
    "doc_seiaa_annexure_100_link",
    "doc_seiaa_annexure_98_link",
    "doc_seiaa_if_applicable_annexure_98_link",
    "doc_kspcb_if_applicable_annexure_97_link",
    # Misc docs
    "doc_reason",
    "doc_further_extension_date",
    "doc_approved_dwg_link",
    "doc_biappa_link",
    "doc_final_bescom_noc_link",
    "doc_kspcb_consent_letter_link",
    "doc_letter_of_undertaking_link",
    "doc_non_litigation_affidavit_link",
    "doc_supplemenatry_agreement_draft_link",
    "doc_water_noc_link",

    # === 28. Numbered documents (doc_1 to doc_234) ===
    *[f"doc_{i}" for i in range(1, 235)],
    "doc_20_agreement_for_sale_2_link",
    "doc_20_allotment_letter_2_link",
    # Project-specific named doc links
    "doc_itr_aravind_link",
    "doc_itr_prabhu_link",
    "doc_prabhanjan_kumar_noc_link",
    "doc_rakesh_kumar_noc_link",
    "doc_satyajeet_chaini_noc_link",
    "doc_veerendra_patil_noc_link",
    "doc_vishal_sinha_noc_link",
    "doc_vistar_white_pearl_brochure_link",
    "doc_title_report_sy_no_5_link",
    "doc_title_report_sy_no_6_link",
    "doc_title_report_sy_no_7_1_link",
    "doc_title_report_sy_no_8_102_1_link",
    "doc_title_report_sy_no_106_link",
    "doc_title_report_sy_no_107_link",
    "doc_title_report_sy_no_121_1_link",
]

COLUMN_RENAMES: dict[str, str] = {
    # Key identifiers
    "acknowledgement_number": "ack_number",
    "registration_number": "reg_number",
    # District listing
    "approved_on": "registration_date",
    "complaints_litigation": "has_complaints",
    "further_extension_order": "further_extension_order_link",
    # Header (from project page)
    "header_project_name": "page_project_name",
    "header_ack_number": "page_ack_number",
    "header_reg_number": "page_reg_number",
    # Promoter
    "promoter_company_reg_no": "promoter_company_reg_number",
    # Authorized signatory
    "authorized_signatory_name": "signatory_name",
    "authorized_signatory_address": "signatory_address",
    "authorized_signatory_photo_link": "signatory_photo_link",
    # RERA other states
    "rera_other_state_have_your_said_registration_been_revoked": "rera_other_state_revoked",
    "rera_other_state_certificate_number": "rera_other_state_cert_number",
    "rera_other_state_reason_for_revoked": "rera_other_state_revoke_reason",
    "rera_other_state_is_there_any_rera_registrations_in_other_state_ut": "rera_other_state_registered",
    "rera_same_plan_applied": "rera_same_plan_applied_elsewhere",
    # Project details
    "project_name_detail": "project_name_full",
    "project_type_detail": "project_type_full",
    "project_status_detail": "project_status",
    "proposed_completion_date_detail": "project_completion_date",
    "proposed_completion_date_at_registration": "original_completion_date",
    "estimated_construction_cost_inr": "construction_cost_estimated",
    "total_project_cost_inr": "total_project_cost",
    "cost_of_land_inr": "land_cost",
    "total_area_land_sqm": "land_area_sqm",
    "total_covered_area_sqm": "covered_area_sqm",
    "total_open_area_sqm": "open_area_sqm",
    # Development details
    "inventory_types_count": "num_inventory_types",
    "total_no_of_inventory": "total_units",
    "total_inventory_count": "total_units_from_listing",
    # External development
    "ext_road_system": "infra_road",
    "ext_water_supply": "infra_water_supply",
    "ext_sewage_drainage": "infra_sewage_drainage",
    "ext_electricity": "infra_electricity",
    "ext_solid_waste": "infra_solid_waste",
    "ext_fire_fighting": "infra_fire_fighting",
    "ext_drinking_water": "infra_drinking_water",
    "ext_emergency_evacuation": "infra_emergency_evacuation",
    "ext_renewable_energy": "infra_renewable_energy",
    # Bank
    "bank_account_no": "bank_account_number",
    # Complaints
    "complaints_on_promoter_count": "complaints_against_promoter",
    "complaints_on_project_count": "complaints_against_project",
    # Ongoing status
    "ongoing_dev_completed": "ongoing_work_completed_pct",
    "ongoing_dev_pending": "ongoing_work_pending_pct",
    "ongoing_expected_completion": "ongoing_expected_completion_date",
    "ongoing_is_delayed": "ongoing_delayed",
    "ongoing_months_delay": "ongoing_delay_months",
    "ongoing_amount_collected": "ongoing_total_collected",
    "ongoing_amount_used": "ongoing_total_spent",
    "ongoing_balance_amount": "ongoing_balance",
    # Completion
    "comp_total_units": "completion_total_units",
    "comp_units_sold": "completion_units_sold",
    "comp_units_unsold": "completion_units_unsold",
    "comp_amount_collected": "completion_amount_collected",
    "comp_amount_spent": "completion_amount_spent",
    "comp_balance_amount": "completion_balance_amount",
    "comp_documents": "completion_documents",
    "comp_inventory_changed": "completion_inventory_changed",
    "comp_as_built_drawing_approved": "completion_as_built_approved",
    # Modification
    "mod_comparison": "modification_comparison",
    "mod_development_details": "modification_inventory",
    # Misc long names (shorten)
    "garage_for_sale_count": "garages_for_sale",
    "garage_for_sale_area_sqm": "garage_area_sqm",
    "parking_for_sale_count": "parkings_for_sale",
    "parking_for_sale_area_sqm": "parking_area_sqm",
    "total_builtup_area_sqm": "builtup_area_sqm",
    "total_carpet_area_sqm": "carpet_area_sqm",
    "total_plinth_area_sqm": "plinth_area_sqm",
    "total_approval_cost": "approval_cost",
    "total_construction_cost": "construction_cost_actual",
    "plan_approval_date": "plan_approval_date",
    # Very long comp_ names → shorter
    "comp_affidavit_cum_declaration_from_promoter_for_having_completed_the_project_as_per_specification_and_as_per_advertisement_published_in_brochure_of_the_project": "completion_promoter_affidavit",
    "comp_affidavit_cum_declaration_from_promoter_for_having_completed_the_project_as_per_specification_and_as_per_advertisement_published_in_brochure_of_the_project_link": "completion_promoter_affidavit_link",
    "comp_affidavit_from_promoter_for_completing_project_as_per_advertisement_published_in_brochure_and_as_per_project_specification_declared_at_registration_time": "completion_promoter_declaration",
    "comp_affidavit_from_promoter_for_completing_project_as_per_advertisement_published_in_brochure_and_as_per_project_specification_declared_at_registration_time_link": "completion_promoter_declaration_link",
    "comp_architect_certificate_for_having_completed_the_workin_format_no_5": "completion_architect_cert_form5",
    "comp_architect_certificate_for_having_completed_the_workin_format_no_5_link": "completion_architect_cert_form5_link",
    "comp_chartered_accountant_certificate_for_having_completed_the_workin_format_no_4": "completion_ca_cert_form4",
    "comp_chartered_accountant_certificate_for_having_completed_the_workin_format_no_4_link": "completion_ca_cert_form4_link",
    "comp_architects_certificate_form5": "completion_architect_cert_form5_alt",
    "comp_architects_certificate_form5_link": "completion_architect_cert_form5_alt_link",
    "comp_chartered_accountant_certificate_form4": "completion_ca_cert_form4_alt",
    "comp_chartered_accountant_certificate_form4_link": "completion_ca_cert_form4_alt_link",
    "comp_certificate_of_operation_for_lifts_issued_by_the_chief_of_department_of_electrical_inspectorate_government_of_karnataka": "completion_lift_operation_cert",
    "comp_certificate_of_operation_for_lifts_issued_by_the_chief_of_department_of_electrical_inspectorate_government_of_karnataka_link": "completion_lift_operation_cert_link",
    "comp_certificate_issued_by_horticultureforest_department": "completion_horticulture_cert",
    "comp_certificate_issued_by_horticultureforest_department_link": "completion_horticulture_cert_link",
    "comp_certificate_issued_by_kspcb_consent_for_operation_of_stp_plant": "completion_kspcb_stp_cert",
    "comp_certificate_issued_by_kspcb_consent_for_operation_of_stp_plant_link": "completion_kspcb_stp_cert_link",
    "comp_certificate_issued_by_pwd_panchayath_rajurban_local_bodies_for_completion_of_road": "completion_road_cert",
    "comp_certificate_issued_by_pwd_panchayath_rajurban_local_bodies_for_completion_of_road_link": "completion_road_cert_link",
    "comp_certificate_issued_by_the_concerned_power_supplyescoms": "completion_power_supply_cert",
    "comp_certificate_issued_by_the_concerned_power_supplyescoms_link": "completion_power_supply_cert_link",
    "comp_certificate_issued_by_the_karnataka_urban_water_supply": "completion_water_supply_cert",
    "comp_certificate_issued_by_the_karnataka_urban_water_supply_link": "completion_water_supply_cert_link",
    "comp_common_area_and_other_amenities_facilities_are_completed_or_not_and_details_of_handling_over_of_the_same_to_association_of_allotees": "completion_common_area_handover",
    "comp_common_area_and_other_amenities_facilities_are_completed_or_not_and_details_of_handling_over_of_the_same_to_association_of_allotees_link": "completion_common_area_handover_link",
    "comp_sanctioned_letter_issued_by_concerned_escom_of_power_sanction_and_details_of_transformer_installed_and_whether_the_same_has_been_charged_or_not": "completion_escom_power_sanction",
    "comp_sanctioned_letter_issued_by_concerned_escom_of_power_sanction_and_details_of_transformer_installed_and_whether_the_same_has_been_charged_or_not_link": "completion_escom_power_sanction_link",
    "comp_details_of_external_infrastructure_work_such_as_drive_way_play_area_park_stp_and_water_treatment_plant_whether_the_above_works_are_completed": "completion_external_infra_details",
    "comp_details_of_external_infrastructure_work_such_as_drive_way_play_area_park_stp_and_water_treatment_plant_whether_the_above_works_are_completed_link": "completion_external_infra_details_link",
    "comp_road_cutting_permission_letter_issued_by_the_planning_authority_for_laying_water_supply_line_sanitary_line_under_ground_electrical_cable": "completion_road_cutting_permission",
    "comp_road_cutting_permission_letter_issued_by_the_planning_authority_for_laying_water_supply_line_sanitary_line_under_ground_electrical_cable_link": "completion_road_cutting_permission_link",
    "comp_whether_the_transformer_has_been_erected_within_layout_and_copy_of_power_sanctioned_to_the_layout_issued_by_escoms": "completion_transformer_erected",
    "comp_whether_the_transformer_has_been_erected_within_layout_and_copy_of_power_sanctioned_to_the_layout_issued_by_escoms_link": "completion_transformer_erected_link",
    "comp_whether_the_structurescivic_amenities_and_other_services_handed_over_to_local_authority_for_maintenance": "completion_civic_handover",
    "comp_whether_the_structurescivic_amenities_and_other_services_handed_over_to_local_authority_for_maintenance_link": "completion_civic_handover_link",
    "comp_brief_description_of_water_supply_and_underground_drainage_works": "completion_water_drainage_desc",
    "comp_brief_description_of_water_supply_and_underground_drainage_works_link": "completion_water_drainage_desc_link",
    "comp_change_in_inventoryspecification_details": "completion_inventory_change_details",
    "comp_change_in_inventoryspecification_details_link": "completion_inventory_change_details_link",
    "comp_changed_inventory_details_copy": "completion_inventory_change_copy",
    "comp_changed_inventory_details_copy_link": "completion_inventory_change_copy_link",
    "comp_whether_there_is_any_changes_in_inventory_details": "completion_inventory_has_changes",
    # Long doc_ names
    "doc_certificate_from_registered_engineer_indicating_the_structural_safety_of_the_building_for_apartments_link": "doc_structural_safety_cert_link",
    "doc_collaboration_agreementdevelopment_agreementjoint_development_agreementother_agreement_annexure_81_link": "doc_collaboration_agreement_link",
    "doc_sectional_drawing_of_the_apartments_annexure_74_link": "doc_sectional_drawing_74_link",
    "doc_sectional_drawing_of_the_apartments_annexure_82_link": "doc_sectional_drawing_82_link",
    "doc_sectional_drawing_of_the_apartments_link": "doc_sectional_drawing_link",
    # Long ext_ names
    "ext_architect_certificate_for_pending_work_completion_schedule": "ext_architect_pending_work_cert",
    "ext_architect_certificate_for_pending_work_completion_schedule_link": "ext_architect_pending_work_cert_link",
    "ext_architect_certificate_for_work_completion_schedule_till_date": "ext_architect_completed_work_cert",
    "ext_architect_certificate_for_work_completion_schedule_till_date_link": "ext_architect_completed_work_cert_link",
    "ext_ca_certificate_for_funds_required_for_project_completion": "ext_ca_funds_required_cert",
    "ext_ca_certificate_for_funds_required_for_project_completion_link": "ext_ca_funds_required_cert_link",
    "ext_ca_certificate_for_funds_utilization": "ext_ca_funds_utilization_cert",
    "ext_ca_certificate_for_funds_utilization_link": "ext_ca_funds_utilization_cert_link",
    "ext_consent_letter_from_23rd_of_allottees": "ext_allottee_consent_letter",
    "ext_consent_letter_from_23rd_of_allottees_link": "ext_allottee_consent_letter_link",
    "ext_details_of_sold_unsold_units": "ext_sold_unsold_details",
    "ext_details_of_sold_unsold_units_link": "ext_sold_unsold_details_link",
    # Long mod_ names
    "mod_already_registered_project_ongoing_details": "mod_ongoing_details",
    "mod_already_registered_project_ongoing_details_link": "mod_ongoing_details_link",
    "mod_details_of_modification_of_plan_sanction_layout_brief_description": "mod_plan_description",
    "mod_details_of_modification_of_plan_sanction_layout_brief_description_link": "mod_plan_description_link",
    "mod_elevation_sections_specifications_if_changes_are_there": "mod_elevation_changes",
    "mod_elevation_sections_specifications_if_changes_are_there_link": "mod_elevation_changes_link",
    "mod_extend_of_the_work_carried_out_till_date_of_registered_project": "mod_work_carried_out",
    "mod_extend_of_the_work_carried_out_till_date_of_registered_project_link": "mod_work_carried_out_link",
    "mod_modified_plan_layout_building_plan_approved_by_competent_authority": "mod_approved_plan",
    "mod_modified_plan_layout_building_plan_approved_by_competent_authority_link": "mod_approved_plan_link",
    "mod_total_amount_collected_in_respect_of_registered_project_inr": "mod_amount_collected",
    "mod_total_amount_spent_for_the_project_inr": "mod_amount_spent",
    "mod_total_balance_amount_lying_with_the_promoter_inr": "mod_balance_amount",
    # Misc
    "ongoing_certificate_form_architectengineerca_etc": "ongoing_professional_cert",
    "ongoing_certificate_form_architectengineerca_etc_link": "ongoing_professional_cert_link",
    "signatory_board_resolution_for_authorized_signatorycertificate_of_authorization_annexure_5_link": "signatory_board_resolution_link",
    "signatory_pan_card_annexure_7_link": "signatory_pan_card_link",
    # Remaining long comp_ names
    "comp_details_of_undivided_share_of_land_handed_over_to_the_association_of_allottees": "completion_land_share_handover",
    "comp_details_of_undivided_share_of_land_handed_over_to_the_association_of_allottees_link": "completion_land_share_handover_link",
    "comp_sanctioned_letter_issued_by_concerned_water_supply_and_sanitary_board_for_the_project": "completion_water_sanitary_sanction",
    "comp_sanctioned_letter_issued_by_concerned_water_supply_and_sanitary_board_for_the_project_link": "completion_water_sanitary_sanction_link",
    # Remaining long doc_ names
    "doc_certificate_from_registered_engineer_indicating_the_structural_safety_of_the_building_annexure_78_link": "doc_structural_safety_78_link",
    "doc_certificate_from_registered_engineer_indicating_the_structural_safety_of_the_building_annexure_83_link": "doc_structural_safety_83_link",
    "doc_noc_in_case_of_building_proposals_abutting_to_neighbouring_properties_annexure_104_link": "doc_noc_neighbouring_properties_link",
}


# ---------------------------------------------------------------------------
# Schema consolidation: fold sparse per-document columns into JSON buckets
# ---------------------------------------------------------------------------

# High-value scalars in the extension/modification/completion families that are
# kept as their own columns; every other column in those families (certificates,
# affidavits, NOCs, photos, download links) is folded into a JSON bucket.
_EXT_KEEP = {
    "ext_applied_on", "ext_approved_on", "ext_registration_number",
    "ext_proposed_end_date_at_reg", "ext_end_date_section_6",
    "ext_two_thirds_consent", "ext_buyer_compensation",
}
_MOD_KEEP = {
    "mod_modification_applied_on", "mod_modification_approved_on",
    "mod_modified_plan_applied_date", "mod_modified_plan_approved_date",
    "mod_amount_collected", "mod_amount_spent", "mod_balance_amount",
    "mod_work_carried_out", "mod_extend_of_the_work_pending_of_registered_project",
    "mod_plan_description", "mod_ongoing_details",
}
_COMP_KEEP = {
    "completion_applied_text", "completion_documents",
    "completion_total_units", "completion_units_sold", "completion_units_unsold",
    "completion_amount_collected", "completion_amount_spent", "completion_balance_amount",
    "completion_as_built_approved", "completion_inventory_changed",
    "completion_inventory_has_changes",
    "comp_completed_on_time", "comp_start_date", "comp_end_date",
    "comp_extended_from_date", "comp_extended_end_date", "comp_extension_granted",
    "comp_oc_received", "comp_oc_date",
    "comp_total_project_cost", "comp_total_cost", "comp_cost_of_construction",
    "comp_cost_of_land", "comp_total_amount_collected_from_buyers",
    "comp_total_amount_spent_on_project_for_completion_of_the_project",
    "comp_total_no_of_sites_of_project", "comp_total_no_of_sites_sold",
    "comp_total_no_of_sites_unsold", "comp_loan_raised",
}
_FOLD_KEEP = _EXT_KEEP | _MOD_KEEP | _COMP_KEEP
# Important links kept as standalone columns rather than folded away.
_KEEP_LINKS = {
    "certificate_link", "covid_certificate_link", "renewed_certificate_link",
    "further_extension_order_link", "signatory_photo_link",
}

DOC_BUCKETS = ["documents", "extension_documents", "modification_documents",
               "completion_certificates"]


def _doc_bucket(col: str, links_only: bool = False) -> Optional[str]:
    """Return the JSON bucket a document/link column folds into, or None to keep.

    ``links_only`` (used for the full dataset) folds only the sparse ``*_link``
    URL columns, leaving every human-readable scalar column (document names,
    certificate text, etc.) in place. The compact dataset folds whole document
    families -- both the text and the link columns -- into the JSON buckets.
    """
    if col in _FOLD_KEEP or col in _KEEP_LINKS:
        return None
    if links_only and not col.endswith("_link"):
        return None
    if col.startswith("doc_"):
        return "documents"
    if col.startswith("promoter_") and col.endswith("_link"):
        return "documents"
    if col.startswith("signatory_") and col.endswith("_link"):
        return "documents"
    if col.startswith("cost_") and col.endswith("_link"):
        return "documents"
    if col.startswith("ext_"):
        return "extension_documents"
    if col.startswith("mod_"):
        return "modification_documents"
    if col.startswith("comp_") or col.startswith("completion_"):
        return "completion_certificates"
    return None


def consolidate_document_columns(df: pl.DataFrame, links_only: bool = False) -> pl.DataFrame:
    """Fold sparse per-document columns into a handful of JSON bucket columns.

    ``links_only=True`` folds only the ``*_link`` URL columns (the full dataset);
    the default folds whole document families (the compact dataset).
    """
    buckets: dict[str, list[str]] = {b: [] for b in DOC_BUCKETS}
    for col in df.columns:
        bucket = _doc_bucket(col, links_only=links_only)
        if bucket:
            buckets[bucket].append(col)

    for bucket, cols in buckets.items():
        if not cols:
            continue

        def to_json(row: dict, _cols=cols) -> Optional[str]:
            d = {c: row[c] for c in _cols if row[c] is not None}
            return json.dumps(d, ensure_ascii=False) if d else None

        ser = pl.struct(cols).map_elements(to_json, return_dtype=pl.Utf8)
        df = df.with_columns(ser.alias(bucket))
        df = df.drop([c for c in cols if c != bucket])

    return df


# ---------------------------------------------------------------------------
# Type casting: strings -> numeric / date / boolean (with a safety threshold)
# ---------------------------------------------------------------------------

_BOOL_COLS = {
    "has_borrowing", "has_mortgage", "has_rera_agents", "has_complaints",
    "tdr_applicable", "ongoing_delayed", "ongoing_plan_modified",
    "rera_other_state_registered", "rera_other_state_revoked",
    "rera_same_plan_applied_elsewhere", "completion_as_built_approved",
    "completion_inventory_changed", "completion_inventory_has_changes",
    "comp_oc_received", "comp_completed_on_time", "comp_loan_raised",
    "comp_extension_granted", "ext_two_thirds_consent", "ext_buyer_compensation",
}
_INT_COLS = {
    "number_of_towers", "number_of_plots", "number_of_partners",
    "garages_for_sale", "parkings_for_sale", "garage_count",
    "open_parking_count", "covered_parking_count", "total_units",
    "total_units_from_listing", "ongoing_delay_months",
    "complaints_against_promoter", "complaints_against_project",
}


def _classify_columns(cols: list[str]) -> dict[str, str]:
    """Assign each string column a target kind: date / float / int / bool."""
    kinds: dict[str, str] = {}
    for c in cols:
        if c in DOC_BUCKETS or c == "extra_fields":
            continue
        if c in _BOOL_COLS or c.startswith("is_"):
            kinds[c] = "bool"
        elif c.endswith("_date") or c.endswith("_on"):
            kinds[c] = "date"
        elif c in _INT_COLS or c.endswith("_count") or c.startswith("number_of_") \
                or "_no_of_sites" in c or "delay_months" in c:
            kinds[c] = "int"
        elif c.endswith("_sqm") or c.endswith("_inr") or "latitude" in c \
                or "longitude" in c or "cost" in c or "amount" in c \
                or c == "far_sanctioned":
            kinds[c] = "float"
    return kinds


def apply_column_types(df: pl.DataFrame) -> pl.DataFrame:
    """Cast string columns to their natural types, keeping the original string
    when a cast would null out more than 2% of the existing (non-null) values."""
    kinds = _classify_columns(df.columns)
    for col, kind in kinds.items():
        if df.schema[col] != pl.Utf8:
            continue
        s = df[col]
        non_null = s.len() - s.null_count()
        if non_null == 0:
            continue

        if kind == "date":
            # Source uses several single-date formats (slash, dash, ISO, and a
            # Java Date.toString style). Range-valued columns won't match any and
            # are left as strings by the threshold guard below.
            casted = s.str.strptime(pl.Date, "%d/%m/%Y", strict=False)
            for fmt in ("%d-%m-%Y", "%Y-%m-%d"):
                casted = casted.fill_null(s.str.strptime(pl.Date, fmt, strict=False))
            java_dt = s.str.strptime(pl.Datetime, "%a %b %d %H:%M:%S IST %Y", strict=False)
            casted = casted.fill_null(java_dt.dt.date())
        elif kind == "float":
            casted = s.str.replace_all(",", "").str.strip_chars().cast(pl.Float64, strict=False)
        elif kind == "int":
            casted = (s.str.replace_all(",", "").str.strip_chars()
                      .cast(pl.Float64, strict=False).cast(pl.Int64, strict=False))
        elif kind == "bool":
            low = pl.col(col).str.strip_chars().str.to_lowercase()
            expr = (pl.when(low.is_in(["yes", "true", "y", "1"])).then(pl.lit(True))
                    .when(low.is_in(["no", "false", "n", "0"])).then(pl.lit(False))
                    .otherwise(pl.lit(None, dtype=pl.Boolean)))
            casted = df.select(expr.alias(col)).to_series()
        else:
            continue

        new_non_null = casted.len() - casted.null_count()
        if new_non_null >= non_null * 0.98:
            df = df.with_columns(casted.alias(col))
        else:
            logger.info(
                f"Keeping '{col}' as string: {kind} cast would null "
                f"{non_null - new_non_null}/{non_null} values"
            )
    return df


def prepare_records(
    all_data: list[dict], district_data: dict[str, dict]
) -> pl.DataFrame:
    """Merge district data, apply renames and whitespace cleaning, and return a
    string-typed DataFrame holding every extracted column (the full structure)."""
    for record in all_data:
        pid = record.get("project_id")
        if pid and pid in district_data:
            dd = district_data[pid]
            for k, v in dd.items():
                if k not in record or not record[k]:
                    record[k] = v

    # Rename keys in records before DataFrame creation
    active_renames = {k: v for k, v in COLUMN_RENAMES.items()
                      if any(k in rec for rec in all_data[:100])}
    if active_renames:
        for record in all_data:
            for old_key, new_key in active_renames.items():
                if old_key in record:
                    record[new_key] = record.pop(old_key)

    df = pl.DataFrame(all_data, infer_schema_length=None)
    df = df.unique(subset=["project_id"], keep="first")

    # Apply remaining renames (for columns generated from district data or edge cases)
    df_renames = {k: v for k, v in COLUMN_RENAMES.items() if k in df.columns and v not in df.columns}
    if df_renames:
        df = df.rename(df_renames)

    # Clean whitespace in string columns
    str_cols = [c for c in df.columns if df[c].dtype == pl.Utf8]
    if str_cols:
        df = df.with_columns([
            pl.col(c).str.strip_chars().str.replace_all(r"\s+", " ")
            for c in str_cols
        ])

    # Replace empty strings with null
    df = df.with_columns([
        pl.when(pl.col(c).str.strip_chars() == "")
        .then(None)
        .otherwise(pl.col(c))
        .alias(c)
        for c in str_cols
        if c in df.columns
    ])

    return df


def finalize_dataframe(df: pl.DataFrame, fold: str) -> pl.DataFrame:
    """Fold document columns into JSON buckets, type the columns, and order them.

    ``fold="compact"`` folds whole document families (text + links) into the JSON
    buckets, yielding the curated compact structure. ``fold="full"`` folds only
    the sparse ``*_link`` URL columns, keeping every scalar field as its own
    column (the wider full structure)."""
    if fold == "compact":
        df = consolidate_document_columns(df, links_only=False)
    elif fold == "full":
        df = consolidate_document_columns(df, links_only=True)
    df = apply_column_types(df)

    # Order columns: known columns first, then remaining sorted alphabetically
    known = [c for c in COLUMN_ORDER if c in df.columns]
    remaining = sorted(c for c in df.columns if c not in set(COLUMN_ORDER))
    df = df.select(known + remaining)

    df = df.sort("registration_date", descending=True, nulls_last=True)
    return df


def filter_populated_columns(df: pl.DataFrame, threshold: float = 0.10) -> pl.DataFrame:
    """Keep only columns populated (non-null) in at least ``threshold`` of rows."""
    n = len(df)
    if n == 0:
        return df
    kept = [c for c in df.columns
            if (df[c].len() - df[c].null_count()) / n >= threshold]
    return df.select(kept)


def _is_json_column(s: pl.Series, samples: int = 20) -> bool:
    """True if a string column holds JSON objects/arrays (checks a few values)."""
    vals = s.drop_nulls().head(samples).to_list()
    if not vals:
        return False
    for v in vals:
        v = v.strip()
        if not v or v[0] not in "{[":
            return False
        try:
            if not isinstance(json.loads(v), (dict, list)):
                return False
        except (ValueError, TypeError):
            return False
    return True


def drop_json_columns(df: pl.DataFrame) -> pl.DataFrame:
    """Drop columns whose string values are JSON objects/arrays (document buckets,
    stakeholder/professional arrays, consolidated link buckets, etc.)."""
    drop = [c for c in df.columns
            if df[c].dtype == pl.Utf8 and _is_json_column(df[c])]
    return df.drop(drop)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    raw_dir = Path("raw")
    data_dir = Path("data")

    if not raw_dir.exists():
        logger.error(f"Raw directory {raw_dir} does not exist")
        return

    logger.info("Step 1: Extracting district listing data...")
    district_data = extract_district_data(raw_dir)

    logger.info("Step 2: Parsing project HTML files...")
    projects_dir = raw_dir / "projects"
    html_files = sorted(projects_dir.glob("*.html"))
    logger.info(f"Found {len(html_files)} HTML files")

    num_workers = min(cpu_count(), len(html_files), 8)
    if num_workers > 1:
        with Pool(processes=num_workers) as pool:
            results = list(
                tqdm(
                    pool.imap(parse_project_html, html_files),
                    total=len(html_files),
                    desc="Parsing projects",
                    unit="file",
                )
            )
    else:
        results = [parse_project_html(f) for f in tqdm(html_files, desc="Parsing projects")]

    all_data = [r for r in results if r is not None]
    logger.info(f"Successfully parsed {len(all_data)} / {len(html_files)} files")

    logger.info("Step 3: Building and cleaning DataFrame...")
    base = prepare_records(all_data, district_data)

    # Full: whole document families folded into JSON buckets (widest published variant)
    full_df = finalize_dataframe(base, fold="compact")
    if "source_fetched_date" in full_df.columns:
        full_df = full_df.drop("source_fetched_date")
    logger.info(f"Full dataset: {len(full_df)} rows x {len(full_df.columns)} columns")

    # Compact: the full dataset limited to columns populated in >=10% of rows,
    # with the JSON (document-bucket / array) columns dropped
    compact_df = drop_json_columns(filter_populated_columns(full_df, threshold=0.10))
    logger.info(f"Compact dataset: {len(compact_df)} rows x {len(compact_df.columns)} columns")

    data_dir.mkdir(exist_ok=True)
    parquet_path = data_dir / "rera-projects.parquet"
    csv_path = data_dir / "rera-projects.csv"
    csv_zip_path = data_dir / "rera-projects.csv.zip"
    full_parquet_path = data_dir / "rera-projects-full.parquet"

    compact_df.write_parquet(parquet_path, compression="zstd")
    logger.info(f"Saved {parquet_path}")

    # Write the compact CSV, then ship it zipped (the raw CSV is large)
    compact_df.write_csv(csv_path)
    with zipfile.ZipFile(csv_zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(csv_path, arcname=csv_path.name)
    csv_path.unlink()
    logger.info(f"Saved {csv_zip_path}")

    full_df.write_parquet(full_parquet_path, compression="zstd")
    logger.info(f"Saved {full_parquet_path}")


if __name__ == "__main__":
    main()
