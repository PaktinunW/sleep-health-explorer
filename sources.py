"""Frozen source contract. Review coverage and SQL before changing releases."""

import io
import zipfile
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile

YEAR = 2022
RELEASE = 2025
PERIOD = "2018-2022"
ROOT = Path(__file__).resolve().parent
BOUNDARY = ROOT / "data/bronze/us_counties_2022_337192bcf434.zip"
DIGEST = "337192bcf4348d278304ebfbe2fceaeb936b368cc476c2aba51b59bd9e0b2e13"
FIPS = dict(
    zip(
        "01 02 04 05 06 08 09 10 11 12 13 15 16 17 18 19 20 21 22 23 24 25 26 27 28 29 30 31 32 33 34 35 36 37 38 39 40 41 42 44 45 46 47 48 49 50 51 53 54 55 56".split(),
        "AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY".split(),
        strict=True,
    )
)
NAMES = dict(
    zip(
        FIPS.values(),
        "Alabama|Alaska|Arizona|Arkansas|California|Colorado|Connecticut|Delaware|District of Columbia|Florida|Georgia|Hawaii|Idaho|Illinois|Indiana|Iowa|Kansas|Kentucky|Louisiana|Maine|Maryland|Massachusetts|Michigan|Minnesota|Mississippi|Missouri|Montana|Nebraska|Nevada|New Hampshire|New Jersey|New Mexico|New York|North Carolina|North Dakota|Ohio|Oklahoma|Oregon|Pennsylvania|Rhode Island|South Carolina|South Dakota|Tennessee|Texas|Utah|Vermont|Virginia|Washington|West Virginia|Wisconsin|Wyoming".split(
            "|"
        ),
        strict=True,
    )
)


def atomic(path, content):
    path.parent.mkdir(exist_ok=True, parents=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(content)
    Path(tmp.name).replace(path)


def geometry(path=BOUNDARY):
    import shapefile

    if sha256(path.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("Boundary hash changed. Review vintage before use.")
    with zipfile.ZipFile(path) as z:
        parts = {
            ext: io.BytesIO(z.read(f"cb_{YEAR}_us_county_20m.{ext}"))
            for ext in ("shp", "shx", "dbf")
        }
    with shapefile.Reader(**parts) as reader:
        return {
            s.record["GEOID"]: s.shape.__geo_interface__
            for s in reader.iterShapeRecords()
            if s.record["STATEFP"] in FIPS
        }
