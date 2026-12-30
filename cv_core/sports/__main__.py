import json
import sys

from cv_core.sports.table import table

json.dump(table(), sys.stdout, indent=1, ensure_ascii=False)
sys.stdout.write("\n")
