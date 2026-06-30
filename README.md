# karnataka-rera-projects

Dataset of RERA projects in Karnataka. Sourced from the [Karnataka RERA portal](https://rera.karnataka.gov.in/).

View the raw dataset [here](https://hyparam.github.io/demos/hyparquet/?key=https%3A%2F%2Fraw.githubusercontent.com%2FVonter%2Fkarnataka-rera-projects%2Fmain%2Fdata%2Frera-projects.parquet).

Explore the data on [https://karnataka-rera-projects.pages.dev](https://karnataka-rera-projects.pages.dev).

## Data

* [rera-projects.parquet](data/rera-projects.parquet): RERA projects in Karnataka as Parquet file.
* [rera-projects.csv.zip](data/rera-projects.csv.zip): RERA projects in Karnataka as zipped CSV file.
* [rera-projects-full.parquet](data/rera-projects-full.parquet): Full details of RERA projects in Karnataka as Parquet file, keeping every scalar field as its own column, with whole document families folded into JSON columns.

For more details, refer to the [DATA.md](DATA.md).

## Scripts

- [fetch.py](fetch.py) Fetches the raw data from the Karnataka RERA portal
- [parse.py](parse.py): Parses the raw data to generate the Parquet and CSV datasets

## License

This karnataka-rera-projects dataset is made available under the Open Database License: http://opendatacommons.org/licenses/odbl/1.0/. 
Some individual contents of the database are under copyright by Karnataka RERA.

You are free:

* **To share**: To copy, distribute and use the database.
* **To create**: To produce works from the database.
* **To adapt**: To modify, transform and build upon the database.

As long as you:

* **Attribute**: You must attribute any public use of the database, or works produced from the database, in the manner specified in the ODbL. For any use or redistribution of the database, or works produced from it, you must make clear to others the license of the database and keep intact any notices on the original database.
* **Share-Alike**: If you publicly use any adapted version of this database, or works produced from an adapted database, you must also offer that adapted database under the ODbL.
* **Keep open**: If you redistribute the database, or an adapted version of it, then you may use technological measures that restrict the work (such as DRM) as long as you also redistribute a version without such measures.

## Generating

Ensure that `python` and the required dependencies in `requirements.txt` are installed.

```
# Fetch the raw data
python fetch.py

# Parse the raw data
python parse.py
```

## Credits

- [Karnataka RERA portal](https://rera.karnataka.gov.in/)

## AI Declaration

Components of this repository, including code and documentation, were written with assistance from Claude AI.
