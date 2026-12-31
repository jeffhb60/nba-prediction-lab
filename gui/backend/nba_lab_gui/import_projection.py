"""Copy only checksummed display files from an explicit read-only bind into a private volume."""
import os
from pathlib import Path
import tempfile
from .research import read_document, SEASONS, MAX_BYTES

source=Path("/run/gui-import")
destination=Path("/var/lib/nba-lab")
if __name__=="__main__":
    names=["snapshot.json","research.json",*(f"season-{s}.json" for s in SEASONS)]
    count=0
    for name in names:
        path=source/name
        if not path.exists():
            continue
        if read_document(path,private=False) is None:
            raise SystemExit("Invalid projection: "+name)
        # Read a second time then verify the private copy before atomic replace.
        fd,temp=tempfile.mkstemp(dir=destination,prefix=".projection-")
        try:
            with os.fdopen(fd,"wb") as f:
                with path.open("rb") as original:
                    body = original.read(MAX_BYTES + 1)
                if len(body)>MAX_BYTES:
                    raise SystemExit("Projection exceeds limit")
                f.write(body)
            if read_document(Path(temp)) is None:
                raise SystemExit("Projection changed while copying")
            os.replace(temp,destination/name)
        finally:
            Path(temp).unlink(missing_ok=True)
        count+=1
    if not count:
        raise SystemExit("No projections found")
    print("Imported private projections:",count)
