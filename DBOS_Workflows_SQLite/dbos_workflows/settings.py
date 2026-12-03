import os
from pathlib import Path

DATA = Path(os.environ.get("LAB_DATA", Path(__file__).parent / "data")).resolve()
SYSTEM_DB = DATA / "dbos.sqlite"
DESK_DB = DATA / "desk.sqlite"

# Standalone teaching scenarios. The offline responder is scripted for these inputs.
CHAIN_TICKET = "دیروز برای یک سفارش دو بار از حسابم پول کم شد. لطفاً پیگیری کنید."
HANDOFF_TICKET = "Customer cus_88121 was charged twice. Refund the duplicate and send confirmation."
SUPERVISOR_TICKET = ("Customer cus_88121 reports a double charge, a broken Safari export "
                     "and asks for pricing for 50 seats.")
