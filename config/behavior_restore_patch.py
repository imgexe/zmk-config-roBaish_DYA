from pathlib import Path
import subprocess
p = Path(subprocess.check_output(["west", "list", "zmk", "-f", "{abspath}"], text=True).strip()) / "app/src/main.c"
s = p.read_text()
old = "    settings_load();"
new = '    int behavior_ret = settings_load_subtree("behavior");\n    LOG_INF("BEHAVIOR preload ret=%d", behavior_ret);\n    settings_load();'
if s.count(old) != 1:
    raise RuntimeError("Unexpected ZMK settings initialization")
p.write_text(s.replace(old, new, 1))

p = p.parent / "split/bluetooth/central.c"
s = p.read_text()
old = 'static void split_central_disconnected(struct bt_conn *conn, uint8_t reason) {\n    char addr'
new = 'static void split_central_disconnected(struct bt_conn *conn, uint8_t reason) {\n    if (peripheral_slot_index_for_conn(conn) < 0) {\n        return;\n    }\n    char addr'
if s.count(old) != 1:
    raise RuntimeError("Unexpected split disconnect handler")
p.write_text(s.replace(old, new, 1))
