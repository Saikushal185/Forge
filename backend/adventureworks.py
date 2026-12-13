"""Read the Microsoft OLTP release directly without installing SQL Server."""
import hashlib
from pathlib import Path
import urllib.request
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "data" / "adventureworks.zip"
URL = ("https://github.com/microsoft/sql-server-samples/releases/download/"
       "adventureworks/AdventureWorks-oltp-install-script.zip")
SHA256 = "58962e94ea386ef7cd3d8a08211bfd42a79d9b81bdd68fd4b6b0051de6c5bd42"
MODELS = (980, 981, 982, 983, 984)
PEDAL = 935
SUPPLIER = 1506


def verify(path):
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != SHA256:
            raise ValueError("Unexpected AdventureWorks checksum. Check the release before use.")


def catalog():
    verify(ARCHIVE)
    with ZipFile(ARCHIVE) as archive:
        def rows(table):
            for line in archive.read(table + ".csv").decode("cp1252").splitlines():
                yield line.split("\t")

        names = {int(r[0]): r[1] for r in rows("Product")}
        vendors = {int(r[0]): r[2] for r in rows("Vendor")}
        suppliers = [
            dict(vendor=int(r[1]), name=vendors[int(r[1])], lead_days=int(r[2]),
                 price=r[3], minimum=int(r[6]), maximum=int(r[7]))
            for r in rows("ProductVendor") if int(r[0]) == PEDAL
        ]
        bom = {model: {} for model in MODELS}
        for r in rows("BillOfMaterials"):
            parent = int(r[1] or 0)
            if parent in bom and not r[4]:
                quantity = float(r[7])
                if r[5].strip() != "EA" or not quantity.is_integer() or quantity <= 0:
                    raise ValueError("Expected whole units in the assembly")
                bom[parent][int(r[2])] = int(quantity)
    return names, bom, suppliers


if __name__ == "__main__":
    if not ARCHIVE.exists():
        ARCHIVE.parent.mkdir(exist_ok=True)
        temp = ARCHIVE.with_suffix(".part")
        urllib.request.urlretrieve(URL, temp)
        verify(temp)
        temp.replace(ARCHIVE)
    names, bom, suppliers = catalog()
    print("Verified", ARCHIVE)
    print(len(bom), "models,", len(set().union(*bom.values())), "parts,", len(suppliers), "pedal vendors")
