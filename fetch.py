#!/usr/bin/env python3
"""Fetch script to download RERA project data from the Karnataka RERA portal."""

import argparse
import logging
import requests
import time
from pathlib import Path
from bs4 import BeautifulSoup
from typing import Callable, Optional, Set, List

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)

# Constants
BASE_URL = "https://rera.karnataka.gov.in"
DEFAULT_HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/149.0.0.0 Safari/537.36'
}
REQUEST_TIMEOUT = 30
MAX_RETRIES = 3
RETRY_BACKOFF = 2


class RERAFetcher:
    """Handles fetching RERA project data from the portal."""
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)
    
    def _make_request(self, method: str, url: str,
                      validate: Optional[Callable[[bytes], bool]] = None,
                      **kwargs) -> Optional[bytes]:
        """Make HTTP request with retries and return content or None.

        A `validate` callable rejects bodies that are HTTP 200 but not usable,
        so they are retried instead of being saved as if they were good.
        """
        for attempt in range(1, MAX_RETRIES + 1):
            try:
                response = self.session.request(method, url, timeout=REQUEST_TIMEOUT, **kwargs)
                if response.status_code == 200 and response.content:
                    if validate is None or validate(response.content):
                        return response.content
                    logger.warning(f"Incomplete response: {url} "
                                   f"({len(response.content):,} bytes) "
                                   f"[attempt {attempt}/{MAX_RETRIES}]")
                else:
                    logger.warning(f"Request failed: {url} (HTTP {response.status_code}) "
                                   f"[attempt {attempt}/{MAX_RETRIES}]")
            except requests.exceptions.RequestException as e:
                logger.error(f"Request error for {url}: {e} [attempt {attempt}/{MAX_RETRIES}]")
            except Exception as e:
                logger.error(f"Unexpected error for {url}: {e} [attempt {attempt}/{MAX_RETRIES}]")
            if attempt < MAX_RETRIES:
                time.sleep(RETRY_BACKOFF * attempt)
        return None
    
    def establish_session(self) -> bool:
        """Establish session by visiting the portal."""
        try:
            self._make_request('GET', f"{BASE_URL}/projectViewDetails")
            logger.info("Session established")
            return True
        except Exception as e:
            logger.warning(f"Failed to establish session: {e}")
            return False
    
    def fetch_projects_page(self) -> Optional[bytes]:
        """Fetch the main projects listing page."""
        logger.info("Fetching main projects page...")
        return self._make_request('GET', f"{BASE_URL}/viewAllProjects")
    
    def fetch_district_projects(self, district: str) -> Optional[bytes]:
        """Fetch projects for a specific district."""
        logger.info(f"Fetching projects for district: {district}...")
        form_data = {
            'project': '', 'firm': '', 'appNo': '', 'regNo': '',
            'district': district, 'subdistrict': '0', 'btn1': 'Search'
        }
        headers = {
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Content-Type': 'application/x-www-form-urlencoded'
        }
        return self._make_request('POST', f"{BASE_URL}/projectViewDetails", 
                                 data=form_data, headers=headers)
    
    def fetch_project_details(self, project_id: str) -> Optional[bytes]:
        """Fetch detailed information for a specific project."""
        form_data = {'action': project_id}
        headers = {
            'Accept': '*/*',
            'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
            'X-Requested-With': 'XMLHttpRequest',
            'Origin': BASE_URL,
            'Referer': f"{BASE_URL}/projectViewDetails"
        }
        return self._make_request('POST', f"{BASE_URL}/projectDetails",
                                 data=form_data, headers=headers,
                                 validate=is_complete_project_page)


def is_complete_project_page(content: bytes) -> bool:
    """Reject the two bodies the portal serves with HTTP 200 instead of an error:
    an "Invalid Request!" stub, and a detail page truncated mid-tag."""
    return b"Invalid Request" not in content and b"</html>" in content[-300:]


def save_file(content: bytes, file_path: Path) -> None:
    """Save content to file, creating parent directories if needed."""
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_bytes(content)
    logger.info(f"Saved to {file_path}")


def extract_districts(html_path: Path) -> List[str]:
    """Extract district names from HTML file."""
    if not html_path.exists():
        logger.error(f"HTML file not found: {html_path}")
        return []
    
    try:
        soup = BeautifulSoup(html_path.read_bytes(), 'html.parser')
        select = soup.find('select', {'name': 'district', 'id': 'projectDist'})
        
        if not select:
            logger.warning("Could not find district select element")
            return []
        
        districts = [opt.get('value', '').strip() 
                     for opt in select.find_all('option')
                     if opt.get('value', '').strip() and opt.get('value') != '0']
        
        logger.info(f"Extracted {len(districts)} districts")
        return districts
    except Exception as e:
        logger.error(f"Error extracting districts: {e}")
        return []


def extract_project_ids(district_html_path: Path) -> Set[str]:
    """Extract project IDs from district HTML file."""
    if not district_html_path.exists():
        return set()
    
    try:
        soup = BeautifulSoup(district_html_path.read_bytes(), 'html.parser')
        anchors = soup.find_all('a', {'onclick': lambda x: x and 'showFileApplicationPreview' in x})
        project_ids = {a.get('id', '').strip() 
                      for a in anchors 
                      if a.get('id', '').strip().isdigit()}
        return project_ids
    except Exception as e:
        logger.error(f"Error extracting project IDs from {district_html_path}: {e}")
        return set()


def is_stale(file_path: Path, max_age_days: int) -> bool:
    """Return True if the file should be re-fetched given a staleness window.

    max_age_days <= 0 disables re-fetching (existing files are always kept).
    """
    if max_age_days <= 0:
        return False
    age_days = (time.time() - file_path.stat().st_mtime) / 86400
    return age_days >= max_age_days


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--no-refresh-listings", action="store_true",
        help="Use cached district listings instead of re-fetching them. "
             "By default listings are always re-fetched so newly registered "
             "projects are discovered.",
    )
    parser.add_argument(
        "--refresh-details", type=int, default=0, metavar="DAYS",
        help="Re-fetch project detail pages older than DAYS so existing "
             "projects' evolving data (status, extensions, completion) stays "
             "current. Default 0 fetches only missing projects.",
    )
    return parser.parse_args()


def main():
    """Main function to fetch RERA project data."""
    args = parse_args()
    logger.info("Starting fetch of Karnataka RERA projects...")
    fetcher = RERAFetcher()

    # Establish session
    fetcher.establish_session()

    # Fetch main projects page (refresh unless using cached listings)
    projects_html = Path("raw") / "projects.html"
    if not projects_html.exists() or not args.no_refresh_listings:
        content = fetcher.fetch_projects_page()
        if content:
            save_file(content, projects_html)
        elif not projects_html.exists():
            logger.error("Failed to fetch main projects page and no cache exists")
            return 1
        else:
            logger.warning("Failed to refresh main projects page; using cache")

    # Extract districts
    districts = extract_districts(projects_html)
    if not districts:
        logger.error("Failed to extract districts. Cannot proceed.")
        return 1

    logger.info(f"Found {len(districts)} districts")

    # Fetch district-wise project lists. Listings are the source of project IDs,
    # so they must be re-fetched to discover newly registered projects.
    district_dir = Path("raw") / "district"
    district_dir.mkdir(parents=True, exist_ok=True)

    stats = {'successful': 0, 'failed': 0, 'cached': 0}
    for district in districts:
        district_file = district_dir / f"{district}.html"
        if args.no_refresh_listings and district_file.exists():
            stats['cached'] += 1
            continue

        content = fetcher.fetch_district_projects(district)
        if content:
            save_file(content, district_file)
            stats['successful'] += 1
        else:
            stats['failed'] += 1

        time.sleep(2)  # Rate limiting

    logger.info(f"District fetch: {stats['successful']} fetched, "
                f"{stats['cached']} cached, {stats['failed']} failed")

    # Extract project IDs and fetch details
    logger.info("Extracting project IDs and fetching project details...")
    projects_dir = Path("raw") / "projects"
    projects_dir.mkdir(parents=True, exist_ok=True)

    all_project_ids = set()
    for district_file in district_dir.glob("*.html"):
        all_project_ids.update(extract_project_ids(district_file))

    existing_ids = {p.stem for p in projects_dir.glob("*.html")}
    new_ids = all_project_ids - existing_ids
    logger.info(f"Found {len(all_project_ids)} unique project IDs "
                f"({len(new_ids)} new, {len(existing_ids)} already fetched)")

    # Fetch project details
    project_stats = {'successful': 0, 'failed': 0, 'skipped': 0, 'refreshed': 0}
    for project_id in sorted(all_project_ids):
        project_file = projects_dir / f"{project_id}.html"

        if project_file.exists():
            if is_stale(project_file, args.refresh_details):
                project_stats['refreshed'] += 1
            else:
                project_stats['skipped'] += 1
                if project_stats['skipped'] % 100 == 0:
                    logger.info(f"Skipped {project_stats['skipped']} up-to-date files...")
                continue

        content = fetcher.fetch_project_details(project_id)
        if content:
            save_file(content, project_file)
            project_stats['successful'] += 1
        else:
            project_stats['failed'] += 1

        time.sleep(1)  # Rate limiting

        if (project_stats['successful'] + project_stats['failed']) % 50 == 0:
            logger.info(f"Progress: {project_stats['successful']} fetched, "
                       f"{project_stats['failed']} failed, {project_stats['skipped']} skipped")

    logger.info(f"Project fetch: {project_stats['successful']} fetched "
               f"({project_stats['refreshed']} refreshed), "
               f"{project_stats['failed']} failed, {project_stats['skipped']} skipped")
    logger.info("Fetch complete!")

    return 0 if (stats['failed'] == 0 and project_stats['failed'] == 0) else 1


if __name__ == "__main__":
    exit(main())
