from pathlib import Path
import subprocess
p = Path(subprocess.check_output(["west", "list", "zmk", "-f", "{abspath}"], text=True).strip()) / "app/src/main.c"
s = p.read_text()
old = "    settings_load();"
new = '    int behavior_ret = settings_load_subtree("behavior");\n    LOG_INF("BEHAVIOR preload ret=%d", behavior_ret);\n    settings_load();'
if s.count(old) != 1:
    raise RuntimeError("Unexpected ZMK settings initialization")
p.write_text(s.replace(old, new, 1))
