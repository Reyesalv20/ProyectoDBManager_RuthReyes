import os, json, uuid
import keyring  

SERVICE = "DBManager-Firebird"
FILENAME = "connections.json"

class ConnStore:
    def __init__(self, base_dir=None):
        if base_dir is None:
            base_dir = os.path.dirname(os.path.abspath(__file__))
        self.path = os.path.join(base_dir, FILENAME)

    def load(self):
        if os.path.exists(self.path):
            try:
                with open(self.path, "r", encoding="utf-8") as f:
                    data = json.load(f)
            except Exception:
                data = []
        else:
            data = []

        conns = []
        for rec in data:
            rec = rec.copy()
            if keyring and rec.get("id"):
                pw = keyring.get_password(SERVICE, rec["id"])
                if pw is not None:
                    rec["password"] = pw
            if "password" not in rec:
                rec["password"] = None
            conns.append(rec)
        return conns

    def save(self, connections):
        data = []
        for c in connections:
            rec = {
                "id": c.get("id") or str(uuid.uuid4()),
                "host": c["host"],
                "port": int(c["port"]),
                "path": c["path"],
                "user": c["user"],
            }
            c["id"] = rec["id"]

            pw = c.get("password")
            if keyring and pw is not None:
                try:
                    keyring.set_password(SERVICE, rec["id"], pw)
                except Exception:
                    rec["password"] = pw
            else:
                rec["password"] = pw
            data.append(rec)

        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
